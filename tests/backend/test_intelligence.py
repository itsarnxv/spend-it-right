"""All synthetic observations stay inside a disposable test DB or graph namespace."""

import asyncio
import os
import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.config import IntelligenceSettings
from backend.app.graph import Edge, repository
from backend.app.graph.projection import project
from backend.app.models import CreatorProfile, Platform, Post, Role, SocialAccount, Source, User
from backend.app.models.intelligence import GraphEdge, GraphNode, PredictionDelta
from backend.app.models.scoping import scoped_session
from backend.app.schemas.auth import NewAccount
from backend.app.services.ad_intelligence import PublicAd, import_snapshot
from backend.app.services.ripple_detector import Observation, detect_ripples
from backend.scripts.create_admin import provision
from backend.scripts.import_intelligence import import_events
from workers.tasks.intelligence_cycle import run_cycle


def post(at, caption, creator=None, source=Source.OAUTH_VERIFIED):
    return Post(
        id=uuid4(),
        creator_id=creator or uuid4(),
        platform=Platform.INSTAGRAM,
        external_post_id=uuid4().hex,
        published_at=at,
        caption=caption,
        media_format="video",
        data_source_type=source,
    )


def tracking(p, **kwargs):
    return Observation(
        event_id=uuid4().hex,
        post_id=p.id,
        occurred_at=p.published_at,
        campaign_id="launch",
        brand_id="fixture",
        brand_name="Test",
        **kwargs,
    )


def samples(now):
    a = post(now - timedelta(days=4), "#launch test")
    b = post(now - timedelta(days=2), "#LAUNCH")
    c = post(now - timedelta(days=1), "@second thanks")
    events = [
        tracking(
            a,
            original=True,
            hashtags=["#launch"],
            creator_handle="@first",
            tracked_links=["https://example.invalid/run"],
            product="Test",
            audience="test audience",
            competitor_ids=["other"],
        ),
        tracking(b, creator_handle="@second", converted_from_post_id=a.id),
    ]
    return [a, b, c], events


def snapshot(now):
    return dict(
        advertiser_name="Test",
        platform="META",
        brand_id="fixture",
        ad_external_id="test-only",
        last_seen_at=now,
        first_seen_at=now,
    )


def check_chain(posts, edges):
    a, b, c = posts
    assert {(e.source, e.target, e.evidence_source) for e in edges if e.kind == "RIPPLED_FROM"} == {
        (f"Content:{b.id}", f"Content:{a.id}", "HASHTAG"),
        (f"Content:{c.id}", f"Content:{b.id}", "MENTION"),
    }
    assert all(0 < e.confidence <= 1 for e in edges if e.kind == "RIPPLED_FROM")


def test_ripple_chain_and_evidence_boundaries():
    posts, events = samples(datetime.now(UTC))
    check_chain(posts, detect_ripples(posts[::-1], events)[0])
    start = posts[0].published_at
    boundary = start + timedelta(days=14)
    link = post(boundary, "https://example.invalid/run")
    submitted = post(boundary, "")
    similar = post(boundary, "")
    events[0] = tracking(
        posts[0],
        original=True,
        hashtags=["#launch"],
        encoder="test",
        embedding=[0, 1],
        tracked_links=["https://example.invalid/run"],
    )
    events.extend(
        [
            tracking(submitted, submitted_parent_id=posts[1].id),
            tracking(similar, encoder="test", embedding=[0.01, 1]),
        ]
    )
    edges, reviews = detect_ripples(
        [
            *posts,
            link,
            submitted,
            similar,
            post(start, "#launch"),
            post(boundary + timedelta(seconds=1), "@second #launch"),
            post(boundary, "#launchpad @secondx https://example.invalid/run2"),
        ],
        events,
    )
    assert len(edges) == 4
    assert {e.evidence_source for e in edges} == {"HASHTAG", "MENTION", "LINK", "CREATOR_SUBMITTED"}
    assert len(reviews) == 1 and reviews[0]["post_id"] == str(similar.id)
    with pytest.raises(ValidationError):
        Edge(source="a", target="b", kind="RIPPLED_FROM")


@pytest.mark.parametrize(
    "field",
    [
        "spend",
        "impressions",
        "conversions",
        "private_spend_available",
        "targeting",
        "data_source_type",
    ],
)
def test_private_ad_metrics_rejected(field):
    with pytest.raises(ValidationError):
        PublicAd(**snapshot(datetime.now(UTC)), **{field: 1})


@pytest.mark.skipif(os.getenv("RUN_NEO4J") != "1", reason="Requires optional graph profile")
def test_neo4j():
    async def exercise():
        cfg = IntelligenceSettings(graph_backend="neo4j", graph_namespace="test-" + uuid4().hex)
        now = datetime.now(UTC)
        posts, events = samples(now)
        g = project(posts, events, [PublicAd(**snapshot(now))])
        async with repository(None, cfg) as graph:
            try:
                for _ in range(2):
                    await graph.upsert(list(g.nodes.values()), list(g.edges.values()), replace=True)
                result = await graph.explore("Brand:fixture", depth=4)
                assert len(result.nodes) == len(g.nodes)
                assert len(result.edges) == len(g.edges)
                check_chain(posts, result.edges)
                async with graph.driver.session() as session:
                    counts = await session.run(
                        "MATCH (n:Marketing {space:$space}) "
                        "OPTIONAL MATCH (n)-[r]->() RETURN count(DISTINCT n),count(r)",
                        space=cfg.graph_namespace,
                    )
                    assert (await counts.single()).values() == [len(g.nodes), len(g.edges)]
            finally:
                await graph.upsert([], [], replace=True)

    asyncio.run(exercise())


def login(client):
    keys = dict(email=f"{uuid4().hex}@example.com", password=secrets.token_urlsafe(24))
    asyncio.run(provision(NewAccount(**keys)))
    return {
        "Authorization": "Bearer "
        + client.post("/api/v1/auth/login", json=keys).json()["access_token"]
    }


@pytest.mark.integration
def test_cycle_api_and_removal(client, migrated_url, monkeypatch):
    monkeypatch.setenv("GRAPH_BACKEND", "postgres")
    cfg = IntelligenceSettings(meta_ad_library_token="", recalibration_threshold=0.3)
    now = datetime.now(UTC)
    posts, events = samples(now)
    a, b, c = posts
    # Use an arithmetic historical median for this test forecast.
    prior = [post(a.published_at - timedelta(days=i), "", a.creator_id) for i in (1, 2, 3)]
    for p in prior:
        p.performance_value = 10
    a.performance_value = 60
    events[0] = events[0].model_copy(update=dict(predicted=10, predicted_at=prior[0].published_at))

    async def exercise():
        engine = create_async_engine(migrated_url, hide_parameters=True)
        try:
            async with scoped_session(engine, Source.OAUTH_VERIFIED) as db:
                for p in posts:
                    db.add(
                        User(
                            id=p.creator_id,
                            email=f"{uuid4().hex}@example.com",
                            password_hash="!",
                            role=Role.INFLUENCER,
                        )
                    )
                    await db.flush()
                    db.add(CreatorProfile(id=p.creator_id, visibility="PUBLIC"))
                    await db.flush()
                    db.add(
                        SocialAccount(
                            creator_id=p.creator_id,
                            platform=p.platform,
                            external_account_id=uuid4().hex,
                            scopes=["read_insights"],
                            sync_status="SYNCED",
                        )
                    )
                db.add_all([*posts, *prior])
                await db.flush()
                for _ in range(2):
                    await import_events(db, [e.model_dump() for e in events])
                    await import_snapshot(db, [snapshot(now), snapshot(now - timedelta(hours=2))])
                await db.commit()
            for source in (Source.DEMO_SEED, Source.BENCHMARK_CSV):
                async with scoped_session(engine, source) as db:
                    offline = post(now, "#launch #offline", b.creator_id, source)
                    db.add(offline)
                    await db.commit()
                    with pytest.raises(ValueError):
                        await import_events(db, [tracking(offline).model_dump()])
            counts = []
            for _ in range(2):
                assert await run_cycle(engine, cfg, now) == "PARTIAL"
                async with scoped_session(engine, Source.OAUTH_VERIFIED) as db:
                    graph = await repository_read(db, cfg)
                    assert all(n.id != "Trend:#offline" for n in graph.nodes)
                    check_chain(posts, graph.edges)
                    assert (await db.scalars(select(PredictionDelta.delta))).all() == [50]
                    counts.append(
                        [
                            await db.scalar(select(func.count()).select_from(t))
                            for t in (GraphNode, GraphEdge)
                        ]
                    )
            assert counts[0] == counts[1] == [len(graph.nodes), len(graph.edges)]
        finally:
            await engine.dispose()

    async def repository_read(db, cfg):
        async with repository(db, cfg) as repo:
            return await repo.explore()

    asyncio.run(exercise())
    for path in ["graph/explore", "intelligence/status", "intelligence/opportunities"]:
        assert client.get("/api/v1/" + path).status_code == 401
    admin = login(client)
    url = "/api/v1/graph/explore"
    graph = client.get(url, headers=admin, params={"node_id": "Brand:fixture"}).json()
    assert {"Creator", "Trend", "Campaign", "Advertisement", "Product", "Audience"} <= {
        n["kind"] for n in graph["nodes"]
    }
    full = client.get(url, headers=admin).json()
    check_chain(posts, [Edge.model_validate(e) for e in full["edges"]])
    assert client.get(url, params={"depth": 5}, headers=admin).status_code == 422
    status = client.get("/api/v1/intelligence/status", headers=admin).json()
    assert status["cycle"]["status"] == "PARTIAL"
    assert a.caption in [p["caption"] for p in status["posts"]]
    assert not any("offline" in (p["caption"] or "") or "views" in p for p in status["posts"])
    assert "META" in client.get("/api/v1/ads/filters", headers=admin).json()["platforms"]
    assert client.get("/api/v1/ads?search=absent", headers=admin).json() == []
    assert len(client.get("/api/v1/ads?search=TeSt", headers=admin).json()) == 1
    assert status["last_sync_at"] and status["restricted_connectors"] == ["meta_ad_library"]
    assert [s["stage"] for s in status["runs"][0]["stages"]] == [
        "observe",
        "understand",
        "remember",
        "compare",
        "learn",
        "recommend",
    ]
    feed = client.get("/api/v1/intelligence/opportunities", headers=admin).json()
    assert {item["kind"] for item in feed} == {
        "TREND_EARLY_WARNING",
        "COMPETITOR_MARKETING_WATCH",
        "HIDDEN_CREATOR_RELATIONSHIP",
        "MARKETING_OPPORTUNITY",
        "RECALIBRATION_ALERT",
        "CREATOR_ANOMALY",
    }
    for path in ["ads", "ads/competitor-comparison"]:
        assert client.get("/api/v1/" + path).status_code == 401
        rows = client.get("/api/v1/" + path, headers=admin).json()
        assert len(rows) == 1 and rows[0]["private_spend_available"] is False
        assert not {"spend", "impressions", "conversions", "targeting"} & rows[0].keys()
    assert rows[0]["observed_ads"] == 1

    async def revoke():
        engine = create_async_engine(migrated_url, hide_parameters=True)
        try:
            async with scoped_session(engine, Source.OAUTH_VERIFIED) as db:
                await db.execute(
                    update(SocialAccount)
                    .where(SocialAccount.creator_id == a.creator_id)
                    .values(revoked_at=now)
                )
                await db.commit()
            await run_cycle(engine, cfg, now + timedelta(seconds=1))
            async with scoped_session(engine, Source.OAUTH_VERIFIED) as db:
                result = await repository_read(db, cfg)
                assert all(n.id != f"Creator:{a.creator_id}" for n in result.nodes)
                assert all(e.kind != "RIPPLED_FROM" for e in result.edges)
        finally:
            await engine.dispose()

    asyncio.run(revoke())


@pytest.mark.integration
def test_failed_stage_is_logged_without_input_values(migrated_url, monkeypatch):
    from backend.app.models.intelligence import IntelligenceRun
    from workers.tasks import intelligence_cycle as cycle

    def broken_projection(*args):
        raise ValueError("internal exception detail")

    monkeypatch.setattr(cycle, "project", broken_projection)

    async def exercise():
        engine = create_async_engine(migrated_url, hide_parameters=True)
        try:
            cfg = IntelligenceSettings(graph_backend="postgres", meta_ad_library_token="")
            with pytest.raises(RuntimeError, match="failed during understand") as exc:
                await run_cycle(engine, cfg)
            assert "internal exception detail" not in str(exc.value)
            async with scoped_session(engine, Source.OAUTH_VERIFIED) as db:
                run = await db.scalar(
                    select(IntelligenceRun).order_by(IntelligenceRun.started_at.desc()).limit(1)
                )
                assert run.status == "FAILED" and run.last_sync_at is None
                assert run.stages[-1] == {"stage": "understand", "status": "FAILED"}
                assert "internal exception detail" not in str(run.sources)
        finally:
            await engine.dispose()

    asyncio.run(exercise())
