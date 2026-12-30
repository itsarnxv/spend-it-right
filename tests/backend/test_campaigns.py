"""Synthetic histories, graph and forecasts are confined to temporary stores."""

import asyncio
import hmac
import json
import secrets
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import numpy as np
import pytest
from catboost import CatBoostRegressor
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from backend.app.config import EncryptionSettings, IntelligenceSettings
from backend.app.connectors.base import Tokens
from backend.app.models import Platform, Post, SocialAccount, Source
from backend.app.models.campaigns import Campaign, ConversionEvent, TrackingLink
from backend.app.models.intelligence import PredictionDelta
from backend.app.schemas.auth import NewAccount
from backend.app.schemas.campaigns import (
    Autopsy,
    Collaborations,
    Fatigue,
    Regret,
    Report,
    Scenario,
    TimeMachine,
)
from backend.app.services import campaigns, creator_passport
from backend.app.services.creator_passport import LiveForecast
from backend.app.services.social import store_tokens
from backend.scripts.create_admin import provision
from ml_engine.agents.influencer_intel.model import adjustment, consistency
from ml_engine.counterfactual.engine import budget_regret_score, fatigue, hindsight
from ml_engine.planner.optimizer import Candidate
from tests.backend.accounts import create_officer
from workers.tasks.intelligence_cycle import run_cycle


def test_regret_realized_ilp():
    pool = [Candidate(str(i), 100, 5000, 10, 20, 30, 0, 0) for i in range(5)]
    outcomes = {str(i): [100 - i * 10] for i in range(5)}

    def regret(keys):
        return hindsight(pool, 20000, {k: 1 for k in keys}, outcomes)["regret_score"]

    assert regret("0123") == 0.0
    assert 0 < regret("0124") < regret("1234")
    assert regret("1234") == pytest.approx(40 / 340)
    assert budget_regret_score(0, 0) is None
    del outcomes["4"]
    assert (
        hindsight(pool, 20000, {k: 1 for k in "0123"}, outcomes)["status"] == "INSUFFICIENT_HISTORY"
    )


def test_rolling_fatigue():
    now = datetime.now(UTC)
    history = [
        (now - timedelta(days=d), "a", v, str(d)) for d, v in [(61, 900), (60, 100), (0, 35)]
    ]
    points = fatigue(history, {})
    assert points[-1]["prior_median_views"] == 100 and points[-1]["diminishing_returns"]


def test_cross_creator_fatigue_requires_comparable_authorized_cohorts():
    now = datetime.now(UTC)
    records = [(now - timedelta(days=22), "a", 100, "p1"), (now, "b", 40, "p2")]
    accounts = {"p1": "first", "p2": "second"}
    bins = {"first": ("IG", {"25-34": 1.0})}
    assert not fatigue(records, bins, accounts)
    bins["second"] = ("YT", {"25-34": 1.0})
    assert not fatigue(records, bins, accounts)
    bins["second"] = ("IG", {"25-34": 0.75, "35-44": 0.25})
    assert fatigue(records, bins, accounts)[0]["change"] == pytest.approx(-0.6)


@pytest.fixture
def migrated_url(campaign_database):
    return campaign_database


@pytest.fixture
def signed_key(monkeypatch):
    key = secrets.token_hex(32)
    monkeypatch.setenv("CONVERSION_WEBHOOK_SECRET", key)
    monkeypatch.setenv("GRAPH_BACKEND", "postgres")
    return key


def actor(client, role):
    fields = {"email": uuid4().hex + "@example.com", "password": secrets.token_urlsafe(24)}
    if role == "AGENCY":
        assert create_officer(client, fields).status_code == 201
    elif role == "ADMIN":
        asyncio.run(provision(NewAccount(**fields)))
    else:
        assert (
            client.post("/api/v1/auth/register", json={**fields, "role": role}).status_code == 201
        )
    result = client.post("/api/v1/auth/login", json=fields)
    auth = {"Authorization": "Bearer " + result.json()["access_token"]}
    return client.get("/api/v1/users/me", headers=auth).json()["id"], auth


def database(url, operation):
    async def run():
        engine = create_async_engine(url, hide_parameters=True)
        try:
            async with AsyncSession(engine, expire_on_commit=False) as db:
                return await operation(db, engine)
        finally:
            await engine.dispose()

    return asyncio.run(run())


def publish_test_forecasts(folder, people, histories):
    # Fit actual quantiles on prior synthetic months. Keep calibration months separate.
    x, y = [], []
    for _, _, values in histories:
        for i in range(1, len(values)):
            x.append([values[i - 1]])
            y.append(values[i])
    train = [i for i in range(len(x)) if i % 14 < 10]
    tune = [i for i in range(len(x)) if i % 14 >= 10]
    points = np.array(x)
    predictions = []
    for q in (0.10, 0.50, 0.90):
        model = CatBoostRegressor(
            loss_function=f"Quantile:alpha={q}",
            iterations=20,
            random_seed=42,
            thread_count=1,
            verbose=False,
            allow_writing_files=False,
        )
        model.fit(points[train], np.array(y)[train])
        predictions.append(
            model.predict(np.vstack((points[tune], [[v[-1]] for _, _, v in histories])))
        )
    bounds = np.sort(np.array(predictions).T, axis=1)
    calibration = adjustment(np.array(y)[tune], bounds[: len(tune)])
    for (key, _, _), (account, last, values), (low, mid, high) in zip(
        people, histories, bounds[len(tune) :], strict=True
    ):
        low = max(0, min(low - calibration, mid))
        high = max(high + calibration, mid)
        width = (high - low) / max(mid, 1)
        growth = np.log(values[-1] / values[-2])
        row = LiveForecast(
            data_source_type="OAUTH_VERIFIED",
            model="CatBoost-CQR",
            target_coverage=0.8,
            metric="views",
            as_of=datetime.now(UTC),
            creator_id=key,
            account_id=account,
            last_post_id=last,
            usual_result=np.median(values[-10:]),
            pred_low=low,
            pred_median=mid,
            pred_high=high,
            width_ratio=width,
            growth_slope_4w=growth,
            consistency=consistency(width, growth),
            drivers=[
                dict(feature="previous_views", contribution=float(model.feature_importances_[0]))
            ],
        )
        (folder / f"{account}.json").write_text(row.model_dump_json())


@pytest.mark.integration
def test_execution_and_analytics(signed_key, client, migrated_url, tmp_path, monkeypatch):
    monkeypatch.setenv("GRAPH_BACKEND", "postgres")
    monkeypatch.setattr(campaigns, "POOLS", tmp_path)
    monkeypatch.setattr(creator_passport, "LIVE", tmp_path)
    brand, owner = actor(client, "BRAND")
    _, admin = actor(client, "ADMIN")
    _, stranger = actor(client, "BRAND")
    people = [(*actor(client, "INFLUENCER"), uuid4()) for _ in range(5)]

    def call(path, data=None, auth=owner, method="POST", status=200):
        response = client.request(method, "/api/v1" + path, headers=auth, json=data)
        assert response.status_code == status, (path, response.status_code, response.text[:200])
        return response.json() if response.content else None

    def get(path, auth=owner, status=200):
        return call(path, auth=auth, method="GET", status=status)

    item = call(
        "/products",
        {
            "name": "Test",
            "category": "test",
            "description": "test",
            "purchase_url": "https://shop.example.invalid/item",
            "evidence_documents": [
                {"doc_type": "BUSINESS_ID", "content_base64": "YQ=="},
                {"doc_type": "PRODUCT_DOC", "content_base64": "Yg=="},
            ],
        },
        status=201,
    )
    pid = item["id"]
    gate = "/trustgate/" + pid

    def review():
        for kind, doc in zip(
            ["BRAND_IDENTITY", "PRODUCT_DOCS"], item["evidence_documents"], strict=True
        ):
            call(
                gate + "/checks/" + kind,
                {
                    "status": "VERIFIED",
                    "reviewer_notes": "test only",
                    "evidence_refs_json": [doc["id"]],
                },
                admin,
                "PATCH",
            )
        call(
            gate + "/decision",
            {
                "decision": "VERIFIED_WITH_LIMITATIONS",
                "review_due_at": (datetime.now(UTC) + timedelta(days=20)).isoformat(),
                "reviewer_notes": "test only",
            },
            admin,
        )

    review()
    permissions = {}
    for index, (key, user, _) in enumerate(people):
        call(
            "/users/me/onboarding",
            {"visibility": "PUBLIC", "niche": f"test {index}"},
            user,
            "PATCH",
        )
        call(f"/marketplace/opportunities/{pid}/apply", {}, user, status=201)
        for scope in ["PRIVATE_ANALYTICS", "AUDIENCE_DEMOGRAPHICS"]:
            grant = call(
                "/privacy/consents", {"grantee_org_id": brand, "scope": scope}, user, status=201
            )
            permissions[key, scope] = grant["id"]
    now = datetime.now(UTC)
    campaign = call(
        "/campaigns",
        {
            "product_id": pid,
            "name": "Test",
            "brief": "Test history",
            "budget_inr": 1000000,
            "target_audience_json": {"interest": "tech"},
            "topics_json": ["tech"],
            "platforms_json": ["INSTAGRAM"],
            "start_date": now.date().isoformat(),
            "end_date": (now.date() + timedelta(days=10)).isoformat(),
        },
        status=201,
    )
    cid = campaign["id"]
    base = "/campaigns/" + cid
    get(base, stranger, 404)
    call(base + "/activate", status=409)
    call(base + "/plan", status=503)

    def post(uid, account, at, views):
        return Post(
            id=uuid4(),
            creator_id=UUID(uid),
            social_account_id=account,
            external_post_id=uuid4().hex,
            platform=Platform.INSTAGRAM,
            published_at=at,
            data_source_type=Source.OAUTH_VERIFIED,
            media_format="VIDEO",
            caption="#tech",
            views=views,
            performance_value=views,
            likes=5,
            comments=2,
            shares=1,
        )

    async def seed(db, engine):
        result = []
        for i, (key, _, aid) in enumerate(people):
            account = SocialAccount(
                id=aid,
                creator_id=UUID(key),
                platform=Platform.INSTAGRAM,
                external_account_id=uuid4().hex,
                sync_status="SYNCED",
                scopes=["read_insights"],
                follower_count=5000,
                connected_at=now - timedelta(days=480),
                last_synced_at=now,
                audience_json={"segments": [{"age_group": f"group{i}", "followers": 100}]},
            )
            store_tokens(account, Tokens(secrets.token_hex(16)), EncryptionSettings())
            db.add(account)
            await db.flush()
            values = [100 * (i + 1) + j for j in range(15)]
            for j, value in enumerate(values):
                rec = post(key, aid, now - timedelta(days=450 - 30 * j), value)
                db.add(rec)
            result.append((aid, rec.id, values))
        await db.commit()
        return result

    history = database(migrated_url, seed)
    publish_test_forecasts(tmp_path, people, history)
    manifest = {
        "campaign_id": cid,
        "split": "TUNING",
        "data_source_type": "OAUTH_VERIFIED",
        "as_of": datetime.now(UTC).isoformat(),
        "weights": {"risk": 0, "trust": 0, "growth": 0},
        "signals": [
            dict(
                account_id=str(aid),
                topic="tech",
                topic_growth=0,
                trust_risk=0,
                fit=1,
                flags=[],
                avoid_conflict=False,
                critical=False,
            )
            for _, _, aid in people
        ],
    }
    for source in ("DEMO_SEED", "BENCHMARK_CSV"):
        (tmp_path / f"{cid}.json").write_text(json.dumps({**manifest, "data_source_type": source}))
        call(base + "/plan", status=503)
    (tmp_path / f"{cid}.json").write_text(json.dumps(manifest))
    preview = base + "/preview"
    call(preview, {"budgets": [20000]}, stranger, status=403)
    call(preview, {"budgets": [20000]}, people[0][1], status=403)
    comparison = call(preview, {"budgets": [1000000, 600000, 19999]})["scenarios"]
    assert comparison[2]["minimum_budget"] == 20000
    assert comparison[0]["unspent_reserve"] - comparison[1]["unspent_reserve"] == 400000
    assert call(preview, {"budgets": [30000]}, admin)["scenarios"][0]["restricted"]
    proposal = call(preview, {"budgets": [30000]})["scenarios"][0]
    assert proposal["allocations"][0]["usual_views"] is not None
    assert get(base)["allocations"] == []
    call(base + "/plan", {"budget": 25000, "revision": proposal["revision"]}, status=409)
    assert get(base)["campaign"]["status"] == "DRAFT"
    plan = call(base + "/plan", {"budget": 30000, "revision": proposal["revision"]})
    assert get(base + "/recommendation")["allocations"] == proposal["allocations"]
    assert plan["status"] == "PLANNED"
    assert plan["budget_inr"] == 30000
    call(f"/planner/plans/{plan['plan_id']}/approve", {"confirm": True}, status=409)
    call(base + "/submit")
    call(base + "/activate", status=409)
    call(base + "/approve", {"confirm": False}, status=422)
    call(base + "/approve", {"confirm": True}, stranger, status=404)
    call(base + "/approve", {"confirm": True})
    call(
        gate + "/checks/PRODUCT_DOCS",
        {"status": "IN_REVIEW", "reviewer_notes": "review"},
        admin,
        "PATCH",
    )
    call(base + "/activate", status=409)

    async def bypass(db, engine):
        with pytest.raises(IntegrityError, match="TrustGate"):
            await db.execute(
                update(Campaign).where(Campaign.id == UUID(cid)).values(status="ACTIVE")
            )

    database(migrated_url, bypass)
    review()
    assert call(base + "/activate")["status"] == "ACTIVE"
    info = get(base)
    assert get("/overview")["totals"]["allocated"] == 30000
    assert get("/overview", stranger)["totals"]["allocated"] == 0
    get("/screens/21?object_id=" + cid, stranger, 403)
    get("/screens/20?object_id=" + cid, owner)
    get("/screens/20?object_id=" + cid, people[0][1], 403)
    assert sum(a["allocated_budget_inr"] for a in info["allocations"]) == 30000
    link = info["tracking"][0]
    assert link["attribution_type"] == "TRACKED_DIRECT"
    response = client.get("/t/" + link["short_code"], follow_redirects=False)
    assert (
        response.status_code == 302
        and response.headers["location"] == "https://shop.example.invalid/item"
    )

    def webhook(payload, status=200):
        raw = json.dumps(payload).encode()
        stamp = str(int(time.time()))
        sig = hmac.digest(signed_key.encode(), stamp.encode() + b"." + raw, "sha256").hex()
        response = client.post(
            "/api/v1/webhooks/conversions",
            content=raw,
            headers={"X-Timestamp": stamp, "X-Signature": sig},
        )
        assert response.status_code == status
        return response.json()

    sale = {
        "event_id": "test-order",
        "event_type": "PURCHASE",
        "revenue_inr": "1234.56",
        "promo_code": link["promo_code"],
        "occurred_at": datetime.now(UTC).isoformat(),
    }
    call("/webhooks/conversions", sale, status=401)
    assert webhook(sale)["attribution_type"] == "TRACKED_DIRECT"
    assert webhook(sale)["duplicate"]
    webhook({**sale, "revenue_inr": "1234.57"}, 409)
    webhook({**sale, "attribution_type": "MODEL_ESTIMATED"}, 422)

    async def outcomes(db, engine):
        ids = {}
        for key, _, aid in people:
            for slot, value in enumerate((120, 40, 10), 1):
                rec = post(key, aid, datetime.now(UTC), value)
                db.add(rec)
                ids[key, slot] = str(rec.id)
        record = await db.get(TrackingLink, UUID(link["id"]))
        assert record.clicks_count == record.conversions_count == 1
        assert record.tracked_revenue_inr == Decimal("1234.56")
        db.add(
            ConversionEvent(
                tracking_id=record.id,
                event_type="PURCHASE",
                revenue_inr=Decimal("80.01"),
                attribution_type="MODEL_ESTIMATED",
            )
        )
        await db.commit()
        return ids

    posts = database(migrated_url, outcomes)
    paid = "/marketplace/paid-posts?product_id=" + pid
    assert get(paid) == []
    owners = {uid: user for uid, user, _ in people}
    participant = owners[link["creator_id"]]
    assert get("/campaigns/assigned/me", participant)[0]["id"] == cid
    assert len(get(base, participant)["available_posts"]) == 3
    for d in info["deliverables"]:
        uid = d["creator_id"]
        url = base + "/deliverables/" + d["id"]
        call(
            url + "/submit",
            {
                "post_id": posts[uid, d["slot"]],
                "published_post_url": "https://example.invalid/p/" + d["id"],
            },
            owners[uid],
        )
        call(url + "/publish", {"ad_disclosure_verified": False}, status=409)
        call(url + "/publish", {"ad_disclosure_verified": True})
        call(url + "/verify")

    assert {p["id"] for p in get(paid)} == {d["id"] for d in info["deliverables"]}
    assert get(paid, stranger) == []
    for uid, credentials in owners.items():
        assert {p["id"] for p in get(paid, credentials)} == {
            d["id"] for d in info["deliverables"] if d["creator_id"] == uid
        }

    async def learn(db, engine):
        await run_cycle(
            engine, IntelligenceSettings(graph_backend="postgres", meta_ad_library_token="")
        )
        assert len(list(await db.scalars(select(PredictionDelta)))) == 6

    database(migrated_url, learn)
    analysis = base + "/analytics"
    report = Report.model_validate(get(analysis))
    assert get("/overview")["totals"]["purchases"] == 1
    nodes = get("/graph/explore")["nodes"]
    assert [n["properties"]["purchases"] for n in nodes if n["kind"] == "Conversion"] == [1]
    assert not any(n["kind"] == "Conversion" for n in get("/graph/explore", stranger)["nodes"])
    for kind in ("Conversion", "Campaign"):
        route = f"/graph/explore?depth=1&node_id={kind}:{cid}"
        assert {f"Campaign:{cid}", f"Conversion:{cid}"} <= {n["id"] for n in get(route)["nodes"]}
        assert get(route, stranger)["nodes"] == []
    for creator in info["allocations"]:
        key = creator["creator_id"]
        get("/screens/22?object_id=" + cid, owners[key])
        personal = get(analysis, owners[key])
        assert personal["personal"]["tracked_direct"]["purchases"] == int(key == link["creator_id"])
        assert "by_creator" not in personal
    assert get(analysis, admin)["tracked_direct"]["purchases"] == 1
    assert report.total.verified_posts == 6 and report.total.tracked_direct.purchases == 1
    assert report.total.tracked_direct.revenue_inr == Decimal("1234.56")
    assert report.total.model_estimated.revenue_inr == Decimal("80.01")
    assert report.total.tracked_direct.clicks == 1 and report.total.engagement == 48
    assert report.by_platform["INSTAGRAM"].views == report.total.views
    assert report.alerts
    assert (
        report.total.measured_low <= report.total.measured_prediction <= report.total.measured_high
    )
    assert get(analysis + "/ripples")["links"] == []
    assert sum(len(item.post_comparisons) for item in report.by_creator.values()) == 6

    async def graph_chain(db, engine):
        from backend.app.graph import Edge, PostgresGraphRepository

        source = "Content:" + posts[link["creator_id"], 1]
        others = [key for key in owners if key != link["creator_id"]]
        reply, follow, unrelated = ["Content:" + posts[key, 3] for key in others[:3]]
        edges = [
            Edge(
                source=child,
                target=parent,
                kind="RIPPLED_FROM",
                evidence_source=kind,
                confidence=0.9,
                properties={"campaign_id": campaign_id},
            )
            for child, parent, kind, campaign_id in [
                (reply, source, "HASHTAG", cid),
                (follow, reply, "MENTION", cid),
                (unrelated, source, "LINK", str(uuid4())),
            ]
        ]
        await PostgresGraphRepository(db).upsert([], edges)
        await db.commit()

    database(migrated_url, graph_chain)
    chain = get(analysis + "/ripples")["links"]
    assert [e["evidence_source"] for e in chain] == ["HASHTAG", "MENTION"]
    assert chain[0]["responding_creator"] == chain[1]["parent_creator"]
    get(analysis + "/ripples", stranger, 403)
    get(analysis + "/ripples", participant, 403)
    response = client.get(link["utm_path"], follow_redirects=False)
    assert "utm_campaign=" + cid in response.headers["location"]
    assert "utm_content=" + link["short_code"] in response.headers["location"]
    call(base + "/complete")
    assert client.get(link["path"], follow_redirects=False).status_code == 410
    uid = link["creator_id"]
    assert TimeMachine.model_validate(get(analysis + "/time-machine/" + uid)).full_year
    assert Autopsy.model_validate(get(analysis + "/autopsy")).creator_evidence
    assert Fatigue.model_validate(get(analysis + "/fatigue")).placements
    assert Collaborations.model_validate(get(analysis + "/collaborations")).pairs
    assert Regret.model_validate(get(analysis + "/budget-regret")).regret_score is not None
    scenario = Scenario.model_validate(get(analysis + "/counterfactual/" + uid))
    assert uid not in scenario.alternative_posts and scenario.spend_inr <= 30000
    call(
        "/privacy/consents/" + permissions[uid, "PRIVATE_ANALYTICS"],
        auth=owners[uid],
        method="DELETE",
        status=204,
    )
    get(analysis, status=403)
    assert get(base + "/recommendation")["restricted"]
    hidden = next(a for a in get(base)["allocations"] if a["creator_id"] == uid)
    assert "predicted_median" not in hidden
