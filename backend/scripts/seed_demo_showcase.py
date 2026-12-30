"""Rehearse only in the dedicated, provisioned spend_it_right_demo database."""

import argparse
import asyncio
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("HF_HUB_OFFLINE", "1")

import httpx
from sqlalchemy import select, text
from sqlalchemy.engine import make_url

from backend.app.config import IntelligenceSettings, Settings
from backend.app.database import DEMO_DATABASE, database_engine
from backend.app.graph import PostgresGraphRepository, repository
from backend.app.models import Post, Role, SecurityAuditLog, SocialAccount, Source, User
from backend.app.models.intelligence import CampaignEvent, IntelligenceRun, PublicAdvertisement
from backend.app.models.scoping import scoped_session
from backend.app.services.ad_intelligence import PublicAd
from backend.app.services.ripple_detector import Observation
from backend.app.services.showcase import PREFIX, demo, key
from backend.scripts.seed_demo_accounts import CAMPAIGN, EMAILS, local_url
from backend.scripts.showcase_ml import PEOPLE, Snapshot, report, score
from backend.scripts.showcase_workspace import (
    WINTER,
    account_id,
    ads,
    campaigns_and_events,
    creators,
    products,
    samples,
    slot_id,
)
from workers.tasks import intelligence_cycle as cycle

CHANNELS = [
    "UCBJycsmduvYEL83R_U4JriQ",
    "UCXuqSBlHAE6Xw-yeJA0Tunw",
    "UCsTcErHg8oDvUnTzoqsYeNw",
    "UCiDJtJKMICpb9B1qf7qjEOA",
    "UC0vBXGSyV14uvJ4hECDOl0Q",
]
NS = {
    "a": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "m": "http://search.yahoo.com/mrss/",
}


def parse(data, channel):
    if b"\x00" in data or len(data) > 1000000 or b"<!DOCTYPE" in data.upper():
        return []
    root = ET.fromstring(data)
    if root.findtext("yt:channelId", namespaces=NS) not in {channel, channel.removeprefix("UC")}:
        return []
    output = []
    for entry in root.findall("a:entry", NS):
        vid = entry.findtext("yt:videoId", "", NS)
        title = entry.findtext("a:title", "", NS).strip()
        try:
            published = datetime.fromisoformat(entry.findtext("a:published", "", NS))
        except ValueError:
            continue
        if (
            not re.fullmatch(r"[\w-]{11}", vid, re.ASCII)
            or not title
            or not published.tzinfo
            or published > datetime.now(UTC)
        ):
            continue
        stats = entry.find("m:group/m:community/m:statistics", NS)
        views = stats.get("views", "") if stats is not None else ""
        thumb = entry.find("m:group/m:thumbnail", NS)
        url = thumb.get("url", "") if thumb is not None else ""
        output.append(
            dict(
                kind="PUBLIC_SNAPSHOT",
                title=title[:250],
                channel=channel,
                video_id=vid,
                published_at=published.astimezone(UTC).isoformat(),
                link="https://www.youtube.com/watch?v=" + vid,
                thumbnail=url if url.startswith("https://i.ytimg.com/") else None,
                views=int(views)
                if views.isascii() and views.isdigit() and len(views) < 20
                else None,
            )
        )
    return output


async def fetch():
    async with httpx.AsyncClient(timeout=5) as client:

        async def one(channel):
            try:
                async with asyncio.timeout(5):
                    r = await client.get(
                        "https://www.youtube.com/feeds/videos.xml", params={"channel_id": channel}
                    )
                    r.raise_for_status()
                    return parse(r.content, channel)
            except (httpx.HTTPError, TimeoutError, ET.ParseError, ValueError):
                return []

        results = await asyncio.gather(*(one(channel) for channel in CHANNELS))
    unique = {p["video_id"]: p for group in results for p in group}
    return sorted(unique.values(), key=lambda p: p["published_at"], reverse=True)


async def identify(db):
    if not demo(db) or await db.scalar(text("select current_database()")) != DEMO_DATABASE:
        raise ValueError("Dedicated local demo database only")
    roles = {}
    for role, email in EMAILS.items():
        uid = await db.scalar(
            select(User.id)
            .join(SecurityAuditLog, SecurityAuditLog.resource_id == User.id)
            .where(
                User.email == email,
                User.role == role,
                User.is_active,
                SecurityAuditLog.action == "demo.provisioned",
                SecurityAuditLog.resource_type == "user",
            )
        )
        if not uid:
            raise ValueError("Provision all four demo identities first")
        roles[role] = uid
    return roles


async def refresh(db, now, ids, roles, items, live, run):
    scout = report(Snapshot, "trend_scout")
    if scout.metadata.data_source_type != "DEMO_SEED":
        raise ValueError("Synthetic report required")
    c = cycle.Cycle(db, IntelligenceSettings(graph_backend="postgres"), datetime.now(UTC))
    stages = []

    def stage(name, count):
        stages.append(dict(stage=name, status="OK", count=count))

    # Observe only marked rehearsal records. Public feeds never become Post or OAuth rows.
    c.posts = list(
        await db.scalars(
            select(Post)
            .join(SocialAccount, Post.social_account_id == SocialAccount.id)
            .where(
                Post.external_post_id.startswith(PREFIX),
                SocialAccount.revoked_at.is_(None),
                Post.creator_id.in_(ids),
                Post.id.in_([slot_id(i, j) for i in range(len(ids)) for j in range(3)]),
            )
            .order_by(Post.published_at)
        )
    )
    c.actuals = {p.id: p.views for p in c.posts}
    # Rebuild observations in publication order.
    c.events = [
        Observation(event_id=e.event_id, post_id=e.post_id, occurred_at=e.occurred_at, **e.payload)
        for e in await db.scalars(
            select(CampaignEvent).where(
                CampaignEvent.event_id.startswith(PREFIX), CampaignEvent.post_id.in_(c.actuals)
            )
        )
    ]
    # Bound the projection to one campaign hashtag source plus actual responses.
    c.events.sort(key=lambda e: e.occurred_at)
    for event in c.events[1:]:
        event.hashtags = []
    if c.events:
        originals = {e.post_id for e in c.events}
        replies = [
            p
            for p in c.posts
            if p.id not in originals
            and c.events[0].occurred_at
            < p.published_at
            <= c.events[0].occurred_at + timedelta(days=14)
        ]
        if len(replies) > 1:
            reply = replies[1]
            c.events.append(
                Observation(
                    event_id=PREFIX + "reply",
                    post_id=reply.id,
                    occurred_at=reply.published_at,
                    brand_name="EchoForge Audio · Demo",
                    brand_id=str(roles[Role.BRAND]),
                    campaign_id=str(WINTER),
                    submitted_parent_id=replies[0].id,
                )
            )
    c.ads = [
        PublicAd.model_validate(a)
        for a in await db.scalars(
            select(PublicAdvertisement).where(PublicAdvertisement.ad_external_id.startswith(PREFIX))
        )
    ]
    c.source("posts", len(c.posts))
    c.source("analytics", len(c.actuals))
    c.source("campaign_tracking", len(c.events))
    c.source("demo_ads", len(c.ads))
    old = [x for x in run.feed if x["kind"] == "PUBLIC_SNAPSHOT"] if run else []
    videos = live or old
    c.source(
        "public_snapshots",
        len(videos),
        "OK" if live else "RESTRICTED" if live is not None else "EMPTY",
    )
    stage("observe", len(c.posts) + len(c.events) + len(c.ads) + len(videos))
    if live:
        from backend.scripts.showcase_ml import Audits
        from ml_engine.agents.campaign_auditor.alignment import embedding

        idf = report(Audits, "campaign_auditor").idf
        for v in live:
            words = embedding(v["title"], idf)
            matches = [
                (sum(words.get(k, 0) * w for k, w in embedding(t.label, idf).items()), t.label)
                for t in scout.topics
            ]
            value, label = max(matches)
            v["topic"] = label if value > 0 else None
    await cycle.understand(c)
    g = c.graph
    brand = g.node("Brand", roles[Role.BRAND], "EchoForge Audio · Demo")
    for i, uid in enumerate(ids):
        g.node("Creator", uid, PEOPLE[i][0] + " · Demo")
    for p in c.posts:
        g.node(
            "Content",
            p.id,
            p.caption[12:66],
            platform=p.platform.value,
            published_at=p.published_at.isoformat(),
        )
    for p in items:
        node = g.node("Product", p.name.casefold(), p.name)
        g.link(
            brand,
            "PROMOTES_PRODUCT" if p.verified_at else "SHARES_TOPIC_WITH",
            node,
            basis="DEMO_SEED · catalog owner",
        )
        g.link(node, "DISCUSSES_TREND", g.node("Trend", p.specifications_json["Context"]))
    for cid, title, p in [
        (CAMPAIGN, "Q1 Gaming Audio", items[0]),
        (WINTER, "Winter Push", items[2]),
    ]:
        campaign = g.node("Campaign", cid, title)
        g.link(campaign, "MENTIONS_BRAND", brand)
        g.link(campaign, "PROMOTES_PRODUCT", "Product:" + p.name.casefold())
    for ad in c.ads:
        product = next(p for p in items if p.name in ad.ad_copy)
        g.link(
            "Advertisement:" + ad.platform + ":" + ad.ad_external_id,
            "PROMOTES_PRODUCT",
            "Product:" + product.name.casefold(),
        )
    stage("understand", len(g.nodes))
    nodes, edges = list(g.nodes.values()), list(g.edges.values())
    from sqlalchemy import delete

    from backend.app.models.intelligence import GraphEdge

    # Remove only stale, attributable ripple edges from the demo campaign.
    await db.execute(
        delete(GraphEdge).where(
            GraphEdge.kind == "RIPPLED_FROM",
            GraphEdge.properties["campaign_id"].astext == str(WINTER),
            GraphEdge.id.not_in(g.edges.keys()),
        )
    )
    await PostgresGraphRepository(db).upsert(nodes, edges)
    stage("remember", len(edges))
    stage("compare", await cycle.compare(c))
    stage("learn", await cycle.learn(c))
    stage("recommend", await cycle.recommend(c))
    forecast = [
        dict(
            kind="TREND_EARLY_WARNING",
            topic=t.label,
            previous_week=sum(t.history[-4:]),
            current_week=round(sum(t.forecast), 2),
            basis="Trend Scout · DEMO_SEED · 4-week forecast",
        )
        for t in scout.topics
        if t.eligible and t.growth_delta > 0
    ][:5]
    if not run:
        run = IntelligenceRun(id=key("cycle"))
        db.add(run)
    run.started_at = c.now
    run.last_sync_at = datetime.now(UTC)
    run.status = "PARTIAL" if live == [] else "SUCCESS"
    run.stages = stages
    run.sources = c.sources
    # Public title matches are observations, never inputs to the benchmark forecast.
    counts = Counter(v["topic"] for v in videos if v.get("topic"))
    public_topics = [
        dict(
            kind="MARKETING_OPPORTUNITY",
            topic=topic,
            basis=f"YouTube snapshot · {count} matching title{'s' if count != 1 else ''}",
        )
        for topic, count in counts.most_common(5)
    ]
    run.feed = forecast + public_topics + c.feed + videos
    print(
        f"Graph {len(nodes)} nodes / {len(edges)} edges. "
        f"RSS {len(live or [])} fresh, {len(videos)} available. {run.status}"
    )
    return nodes, edges


def showcase_url():
    if os.getenv("SIR_CLOUD_DEMO") != "1":
        return local_url()
    target = make_url(Settings().database_url)
    if not (
        target.database == DEMO_DATABASE
        and target.drivername == "postgresql+asyncpg"
        and (target.host or "").endswith(".neon.tech")
        and target.query.get("ssl") == "verify-full"
        and set(target.query) <= {"ssl", "prepared_statement_cache_size"}
    ):
        raise ValueError("Cloud seeding requires a dedicated Neon demo database")
    return target


async def mirror(nodes, edges):
    from urllib.parse import urlsplit

    config = IntelligenceSettings(
        graph_backend="neo4j", graph_namespace="spend-it-right-showcase-v1"
    )
    addr = urlsplit(config.neo4j_url)
    if os.getenv("SIR_CLOUD_DEMO") == "1":
        if addr.scheme != "neo4j+s" or not (addr.hostname or "").endswith(".neo4j.io"):
            raise ValueError("Expected encrypted Aura demo connection")
        async with asyncio.timeout(90), repository(None, config) as graph:
            await graph.upsert(nodes, edges)
        return
    if addr.hostname not in {"localhost", "127.0.0.1", "::1"}:
        return
    try:
        async with asyncio.timeout(6), repository(None, config) as graph:
            await graph.upsert(nodes, edges)
        print("Neo4j demo namespace updated.")
    except Exception as exc:
        print("Optional Neo4j skipped:", type(exc).__name__)


async def main(args):
    if os.getenv("SIR_CLOUD_DEMO") == "1" and not os.getenv("AES_256_TOKEN_KEY"):
        raise ValueError("Supply the deployed encryption key in the cloud seed process")
    engine = database_engine(showcase_url())
    try:
        async with scoped_session(engine, Source.DEMO_SEED) as db, db.begin():
            roles = await identify(db)
            ids = [roles[Role.INFLUENCER]] + [key(f"creator:{i}") for i in range(1, len(PEOPLE))]
            existing = await db.get(SocialAccount, account_id(0))
            baseline = await db.get(Post, slot_id(0, 0))
            now = (
                baseline.published_at + timedelta(days=23, hours=12)
                if baseline
                else datetime.now(UTC)
            )
        signals = score(ids, now) if not existing or args.reset_demo else {}
        live = await fetch() if args.live_fetch else None
        async with scoped_session(engine, Source.DEMO_SEED) as db, db.begin():
            await db.execute(text("SELECT pg_advisory_xact_lock(501743820)"))
            await db.execute(text("SELECT pg_advisory_xact_lock(70107001)"))
            if await identify(db) != roles:
                raise ValueError("Account state changed")
            run = await db.get(IntelligenceRun, key("cycle"))
            items = await products(db, roles, now, args.reset_demo)
            await creators(db, roles, ids, now, signals, args.reset_demo)
            await samples(db, roles, ids, args.reset_demo)
            await campaigns_and_events(db, roles, ids, now, args.reset_demo)
            await ads(db, roles[Role.BRAND], now)
            nodes, edges = await refresh(db, now, ids, roles, items, live, run)
        await mirror(nodes, edges)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-fetch", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--reset-demo", action="store_true")
    asyncio.run(main(parser.parse_args()))
