"""Scheduled refresh of the live, consent-filtered marketing graph."""

import asyncio
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from statistics import median

import httpx
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import load_only

from backend.app.config import IntelligenceSettings, Settings
from backend.app.graph import repository
from backend.app.graph.projection import Projection, project
from backend.app.models import CreatorProfile, Post, SocialAccount, Source, User
from backend.app.models.intelligence import (
    CampaignEvent,
    IntelligenceRun,
    PredictionDelta,
    PublicAdvertisement,
)
from backend.app.models.scoping import scoped_session
from backend.app.services.ad_intelligence import PublicAd, RestrictedConnector, meta_ads, store_ads
from backend.app.services.ripple_detector import Observation


@dataclass
class Cycle:
    db: AsyncSession
    settings: IntelligenceSettings
    now: datetime
    posts: list[Post] = field(default_factory=list)
    actuals: dict = field(default_factory=dict)
    ads: list[PublicAd] = field(default_factory=list)
    incoming: list[PublicAd] = field(default_factory=list)
    events: list[Observation] = field(default_factory=list)
    sources: dict = field(default_factory=dict)
    graph: Projection = field(default_factory=Projection)
    feed: list = field(default_factory=list)

    def source(self, name, count=0, status=None):
        self.sources[name] = {"status": status or ("OK" if count else "EMPTY"), "count": count}

    def emit(self, kind, **details):
        self.feed.append(dict(kind=kind, **details))


async def observe(c: Cycle):
    # Read authorized local connector output. Full re-projection also removes revoked rows.
    accounts = (
        await c.db.execute(
            select(
                SocialAccount.creator_id,
                SocialAccount.platform,
                SocialAccount.scopes,
                SocialAccount.id,
                SocialAccount.connected_at,
            ).where(
                SocialAccount.creator_id.is_not(None),
                SocialAccount.revoked_at.is_(None),
                SocialAccount.sync_status.in_(["ACTIVE", "SYNCED", "OK"]),
            )
        )
    ).all()
    authorized = defaultdict(set)
    for creator, platform, scopes, account_id, connected_at in accounts:
        authorized[creator, platform, account_id].update(scopes)
        if connected_at is None:
            # Legacy observations predate explicit account IDs.
            authorized[creator, platform, None].update(scopes)
    query = (
        select(Post)
        .options(
            load_only(
                Post.id,
                Post.creator_id,
                Post.platform,
                Post.external_post_id,
                Post.social_account_id,
                Post.media_format,
                Post.topic_id,
                Post.caption,
                Post.published_at,
                raiseload=True,
            )
        )
        .join(CreatorProfile, Post.creator_id == CreatorProfile.id)
        .join(User, User.id == Post.creator_id)
        .where(
            User.is_active,
            CreatorProfile.visibility == "PUBLIC",
            Post.data_source_type == Source.OAUTH_VERIFIED,
            Post.published_at <= c.now,
        )
        .order_by(Post.published_at, Post.id)
    )
    for post in await c.db.scalars(query):
        key = post.creator_id, post.platform, post.social_account_id
        if key not in authorized:
            continue
        c.posts.append(post)
    c.source("posts", len(c.posts), None if accounts else "RESTRICTED")
    insights = any("read_insights" in scopes for scopes in authorized.values())
    allowed = [
        p.id
        for p in c.posts
        if "read_insights" in authorized[p.creator_id, p.platform, p.social_account_id]
    ]
    for offset in range(0, len(allowed), 1000):
        metrics = select(Post.id, Post.performance_value).where(
            Post.id.in_(allowed[offset : offset + 1000]),
            Post.data_source_type == Source.OAUTH_VERIFIED,
            Post.performance_value.is_not(None),
        )
        c.actuals.update({i: float(v) for i, v in await c.db.execute(metrics)})
    c.source("analytics", len(c.actuals), None if insights else "RESTRICTED")
    ids = {p.id for p in c.posts}
    for row in await c.db.scalars(
        select(CampaignEvent)
        .where(CampaignEvent.occurred_at <= c.now)
        .order_by(CampaignEvent.occurred_at, CampaignEvent.event_id)
    ):
        if row.post_id in ids:
            c.events.append(
                Observation(
                    event_id=row.event_id,
                    post_id=row.post_id,
                    occurred_at=row.occurred_at,
                    **row.payload,
                )
            )
    c.source("campaign_tracking", len(c.events))
    try:
        c.incoming = await meta_ads(c.settings, c.now)
        c.source("meta_ad_library", len(c.incoming))
    except RestrictedConnector:
        c.source("meta_ad_library", status="RESTRICTED")
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        c.source("meta_ad_library", status="FAILED")
    stored = {
        (ad.platform, ad.ad_external_id): PublicAd.model_validate(ad)
        for ad in await c.db.scalars(
            select(PublicAdvertisement).where(PublicAdvertisement.first_seen_at <= c.now)
        )
    }
    c.source(
        "public_snapshots", sum(a.data_source_label == "PUBLIC_SNAPSHOT" for a in stored.values())
    )
    for ad in c.incoming:
        key = ad.platform, ad.ad_external_id
        if key in stored:
            ad = ad.model_copy(update={"first_seen_at": stored[key].first_seen_at})
        stored[key] = ad
    c.ads = list(stored.values())
    return len(c.posts) + len(c.ads) + len(c.events)


async def understand(c: Cycle):
    c.graph = await asyncio.to_thread(project, c.posts, c.events, c.ads)
    return len(c.graph.nodes)


async def remember(c: Cycle):
    await store_ads(c.db, c.incoming)
    async with repository(c.db, c.settings) as graph:
        await graph.upsert(list(c.graph.nodes.values()), list(c.graph.edges.values()), replace=True)
    return len(c.graph.edges)


async def compare(c: Cycle):
    cutoff = c.now - timedelta(days=7)
    start = cutoff - timedelta(days=7)
    topics = (Counter(), Counter())
    ads = (Counter(), Counter())
    history = defaultdict(list)
    for post in c.posts:
        if post.published_at > start:
            topics[int(post.published_at > cutoff)].update(c.graph.topics[post.id])
        if post.id in c.actuals:
            past = history[post.creator_id, post.platform]
            if post.published_at > cutoff:
                earlier = [v for when, v in past if when < post.published_at][-10:]
                if (
                    len(earlier) >= 3
                    and median(earlier) > 0
                    and c.actuals[post.id] >= 5 * median(earlier)
                ):
                    c.emit(
                        "CREATOR_ANOMALY",
                        creator_id=str(post.creator_id),
                        post_id=str(post.id),
                        basis="At least five times the prior median",
                        prior_count=len(earlier),
                    )
            past.append((post.published_at, c.actuals[post.id]))
    for ad in c.ads:
        if ad.first_seen_at > start:
            ads[int(ad.first_seen_at > cutoff)][ad.advertiser_name, ad.platform] += 1
    for topic, count in topics[1].items():
        previous = topics[0][topic]
        if count >= max(2, previous * 2):
            c.emit("TREND_EARLY_WARNING", topic=topic, previous_week=previous, current_week=count)
    for key, count in ads[1].items():
        if count > ads[0][key]:
            c.emit(
                "COMPETITOR_MARKETING_WATCH",
                advertiser=key[0],
                platform=key[1],
                previous_week=ads[0][key],
                current_week=count,
                metric="ads_first_seen",
                private_spend_available=False,
            )
    return len(c.feed)


async def learn(c: Cycle):
    dates = {p.id: p.published_at for p in c.posts}
    count = 0
    for event in c.events:
        if (
            event.predicted is None
            or event.post_id not in c.actuals
            or event.predicted_at >= dates[event.post_id]
        ):
            continue
        actual = c.actuals[event.post_id]
        delta = actual - event.predicted
        values = dict(actual=actual, predicted=event.predicted, delta=delta, observed_at=c.now)
        await c.db.execute(
            insert(PredictionDelta)
            .values(event_id=event.event_id, **values)
            .on_conflict_do_update(index_elements=["event_id"], set_=values)
        )
        count += 1
        if abs(delta) / max(1, event.predicted) > c.settings.recalibration_threshold:
            c.emit(
                "RECALIBRATION_ALERT",
                event_id=event.event_id,
                threshold=c.settings.recalibration_threshold,
            )
    return count


async def recommend(c: Cycle):
    for warning in list(c.feed):
        if warning["kind"] == "TREND_EARLY_WARNING":
            topic = warning["topic"]
            c.emit(
                "MARKETING_OPPORTUNITY",
                topic=topic,
                creators=sorted(c.graph.creators[topic])[:10],
                basis="weekly volume surge",
            )
    for edge in c.graph.edges.values():
        if edge.kind == "SHARES_TOPIC_WITH" and "topic" in edge.properties:
            c.emit(
                "HIDDEN_CREATOR_RELATIONSHIP",
                creators=[edge.source, edge.target],
                topic=edge.properties["topic"],
            )
    c.feed.extend(c.graph.reviews)
    return len(c.feed)


STAGES = (observe, understand, remember, compare, learn, recommend)


async def run_cycle(engine, settings: IntelligenceSettings, now: datetime | None = None):
    from backend.app.database import DEMO_DATABASE
    from backend.app.services.showcase import key

    async with scoped_session(engine, Source.OAUTH_VERIFIED) as db:
        if engine.url.database == DEMO_DATABASE and await db.get(IntelligenceRun, key("cycle")):
            # The live projection replaces all edges. The rehearsal owns a separate snapshot.
            return "SKIPPED"
        c = Cycle(db, settings, now or datetime.now(UTC))
        run = IntelligenceRun(status="RUNNING", stages=[], sources={}, feed=[])
        db.add(run)
        await db.commit()
        run_id = run.id
        stages = []
        try:
            if not await db.scalar(select(func.pg_try_advisory_xact_lock(70107001))):
                run.status = "SKIPPED"
                await db.commit()
                return run.status
            for stage in STAGES:
                size = await stage(c)
                stages.append({"stage": stage.__name__, "status": "OK", "count": size})
            run.stages = stages
            run.sources = c.sources
            run.feed = c.feed
            run.last_sync_at = c.now
            run.status = (
                "PARTIAL"
                if any(s["status"] in {"FAILED", "RESTRICTED"} for s in c.sources.values())
                else "SUCCESS"
            )
            await db.commit()
            return run.status
        except (Exception, asyncio.CancelledError) as exc:
            await db.rollback()
            run = await db.get(IntelligenceRun, run_id)
            failed = STAGES[len(stages)].__name__ if len(stages) < len(STAGES) else "commit"
            run.stages = [*stages, {"stage": failed, "status": "FAILED"}]
            run.sources = {**c.sources, failed: {"status": "FAILED", "count": 0}}
            run.status = "FAILED"
            await db.commit()
            # No connector exceptions, request bodies or database values in ARQ logs.
            if isinstance(exc, asyncio.CancelledError):
                raise
            raise RuntimeError(f"Intelligence cycle failed during {failed}") from None


async def intelligence_cycle(ctx):
    engine = create_async_engine(Settings().database_url, hide_parameters=True)
    try:
        return await run_cycle(engine, IntelligenceSettings())
    finally:
        await engine.dispose()


if __name__ == "__main__":
    print(asyncio.run(intelligence_cycle({})))
