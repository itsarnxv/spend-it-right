"""Isolated campaign rehearsal. Never reads or publishes DEMO_SEED, CSV or live files."""

import hmac
import json
import secrets
import time
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import numpy as np
import pytest
from sqlalchemy import select
from test_campaigns import actor, database, publish_test_forecasts

from backend.app.config import EncryptionSettings, IntelligenceSettings
from backend.app.connectors.base import Tokens
from backend.app.models import Platform, Post, SocialAccount, Source
from backend.app.models.intelligence import CampaignEvent
from backend.app.models.trustgate import CheckType
from backend.app.services import campaigns, creator_passport
from backend.app.services.social import store_tokens
from ml_engine.agents.campaign_auditor import detectors as detector
from ml_engine.agents.campaign_auditor.alignment import BriefScorer, content_vector
from ml_engine.agents.campaign_auditor.schemas import Brief, Profile
from ml_engine.agents.trend_scout.forecaster import Autoregression, eligible, growth, weekly_counts
from ml_engine.data.splits import Split, SplitRow
from ml_engine.planner.optimizer import DECAY, Candidate, Weights, solve
from ml_engine.planner.pricing import PricingMode, price_per_post
from workers.tasks.intelligence_cycle import run_cycle

DAY = timedelta(days=1)
FOLLOWERS = [8500, 24000, 89000, 1400000, 360000, 1100000, 300000, 1500000]


@pytest.fixture
def migrated_url(campaign_database):
    return campaign_database


@dataclass(frozen=True)
class Observation:
    """Local test fixture for the connected-account contract, never an offline CSV row."""

    published_at: datetime
    performance: int
    followers: int
    caption: str = "gaming headset"
    data_source_type: str = "OAUTH_VERIFIED"


def score(now, people, histories):
    # Single known brief topic, variable posting cadence and a paired fivefold jump for D.
    token_weights = {"gaming": 1.0, "headset": 1.0}

    def post(r):
        return detector.Post(
            r, 0, np.array(list(content_vector([r.caption], token_weights).values()))
        )

    def observations(i, values):
        return tuple(
            post(Observation(now - (1 + (14 - j) * 8 + i % 3) * DAY, v, FOLLOWERS[i]))
            for j, v in enumerate(values)
        )

    train = []
    for i, f in enumerate(FOLLOWERS):
        train.append(
            tuple(
                post(
                    Observation(
                        now - (130 + (19 - j) * 8 + i % 3) * DAY, 1000 * (i + 1) + j % 7 * 20, f
                    )
                )
                for j in range(20)
            )
        )
    rows = tuple(SplitRow(p.record, now) for h in train for p in h)
    engine = detector.Detectors().fit(rows, train)
    altered = [
        h[:-2]
        + tuple(post(replace(p.record, performance=p.record.performance * 5)) for p in h[-2:])
        for h in train
    ]
    calibration = detector.RiskCalibration().fit(
        engine.signals(train + altered), [0] * len(train) + [1] * len(train)
    )
    groups = [observations(i, v) for i, (_, _, v) in enumerate(histories)]
    signals = engine.signals(groups)
    risks = calibration.predict(signals)
    brief = BriefScorer(
        Brief(target_topics=["gaming headset"], target_audience="gaming"), token_weights
    )
    series = weekly_counts(sorted(p.time for h in train for p in h), now - 120 * DAY, 25)
    recent = weekly_counts(sorted(p.time for h in groups for p in h), now, 15)
    assert eligible(recent)
    forecast = Autoregression(series).predict(recent, now)
    delta = growth(forecast.total, sum(recent[-4:]))
    # Select a risk weight only on pre-campaign tuning observations.
    candidates = []
    outcomes = {}
    for i, h in enumerate(train):
        sample = [p.record.performance for p in h]
        price = price_per_post(FOLLOWERS[i], PricingMode.COMPETITION_RATE_CARD, {})
        candidates.append(
            Candidate(
                str(i), FOLLOWERS[i], price, min(sample), np.median(sample), max(sample), 0, 0
            )
        )
        outcomes[str(i)] = [
            p.record.performance for p in groups[i] if SplitRow(p.record, now).split == Split.TUNING
        ][:3]

    def quality(w):
        result = solve(candidates, 600000, w)
        return (
            sum(DECAY[k] * outcomes[key][k] for key, n in result.posts.items() for k in range(n))
            / result.spend
        )

    best = max([Weights(risk=x, trust=0, growth=0) for x in (0, 0.25, 0.5)], key=quality)
    measured = []
    for (key, _, aid), h, s, risk in zip(people, groups, signals, risks, strict=True):
        captions = [p.record.caption for p in h]
        audit = brief.audit(
            key,
            Profile(
                integrity=s.explain(risk),
                vector=content_vector(captions, token_weights),
                captions=captions,
            ),
        )
        measured.append(
            dict(
                account_id=str(aid),
                topic="gaming headset",
                topic_growth=delta,
                trust_risk=audit.trust_risk_score,
                fit=audit.brief_fit_score,
                flags=[f.code for f in audit.integrity_flags],
                avoid_conflict=bool(audit.hard_violation_score),
                critical=audit.trust_status == "HIGH_RISK",
            )
        )
    assert "ABNORMAL_SPIKE" in measured[3]["flags"] and measured[3]["critical"]
    return measured, best.model_dump()


@pytest.mark.integration
def test_gaming_headset(client, migrated_url, tmp_path, monkeypatch):
    secret = secrets.token_hex(32)
    # Only scratch database credentials and temporary publisher directories.
    monkeypatch.setenv("GRAPH_BACKEND", "postgres")
    monkeypatch.setattr(campaigns, "POOLS", tmp_path)
    monkeypatch.setattr(creator_passport, "LIVE", tmp_path)
    from pydantic import SecretStr

    monkeypatch.setattr(
        client.app_state["security"], "conversion_webhook_secret", SecretStr(secret)
    )
    brand, owner = actor(client, "BRAND")
    _, admin = actor(client, "ADMIN")
    people = [(*actor(client, "INFLUENCER"), uuid4()) for f in FOLLOWERS]

    def call(path, body=None, auth=owner, method="POST"):
        response = client.request(method, "/api/v1" + path, json=body, headers=auth)
        assert response.is_success, (path, response.status_code, response.text[:200])
        return response.json() if response.content else None

    def get(path):
        return call(path, method="GET")

    item = call(
        "/products",
        dict(
            name="Gaming Headset",
            category="Gaming",
            description="Integration fixture only",
            purchase_url="https://shop.example.invalid/headset",
            sample_available=True,
            evidence_documents=[
                {"doc_type": "BUSINESS_ID", "content_base64": "YQ=="},
                {"doc_type": "PRODUCT_DOC", "content_base64": "Yg=="},
            ],
        ),
    )
    pid = item["id"]
    gate = "/trustgate/" + pid
    for i, kind in enumerate(CheckType):
        refs = [item["evidence_documents"][i]["id"]] if i < 2 else []
        call(
            gate + "/checks/" + kind,
            dict(
                status="VERIFIED" if refs else "NOT_COMPLETED",
                reviewer_notes="Test fixture only",
                evidence_refs_json=refs,
            ),
            admin,
            "PATCH",
        )
    call(
        gate + "/decision",
        dict(
            decision="VERIFIED_WITH_LIMITATIONS",
            review_due_at=(datetime.now(UTC) + 20 * DAY).isoformat(),
            reviewer_notes="Test fixture only",
        ),
        admin,
    )
    passport = get("/products/" + pid + "/trust-passport")
    assert len(passport["checks"]) == 7 and passport["verification_limitations"]
    now = datetime.now(UTC)
    draft = call(
        "/campaigns",
        dict(
            product_id=pid,
            name="Gaming Headset",
            brief="Gaming headset",
            target_audience_json={"interest": "gaming"},
            topics_json=["gaming headset"],
            budget_inr=1000000,
            platforms_json=["INSTAGRAM"],
            start_date=now.date().isoformat(),
            end_date=(now + 10 * DAY).date().isoformat(),
        ),
    )
    cid = draft["id"]
    base = "/campaigns/" + cid
    marketplace = "/marketplace/opportunities/" + pid
    accounts = {key: auth for key, auth, _ in people}
    for i, (_, auth, _) in enumerate(people):
        call(
            "/users/me/onboarding",
            dict(visibility="PUBLIC", display_name="Creator " + chr(65 + i), niche="Gaming"),
            auth,
            "PATCH",
        )
        call(marketplace + "/apply", {}, auth)
        call("/privacy/consents", dict(scope="PRIVATE_ANALYTICS", grantee_org_id=brand), auth)

    def make(uid, aid, at, views, caption):
        return Post(
            id=uuid4(),
            creator_id=UUID(uid),
            social_account_id=aid,
            platform=Platform.INSTAGRAM,
            external_post_id=uuid4().hex,
            media_format="VIDEO",
            published_at=at,
            caption=caption,
            views=views,
            performance_value=views,
            data_source_type=Source.OAUTH_VERIFIED,
        )

    async def connect(db, engine):
        histories = []
        for i, (uid, _, aid) in enumerate(people):
            a = SocialAccount(
                id=aid,
                creator_id=UUID(uid),
                platform=Platform.INSTAGRAM,
                external_account_id=uuid4().hex,
                sync_status="SYNCED",
                scopes=["read_insights"],
                follower_count=FOLLOWERS[i],
                connected_at=now - 500 * DAY,
                last_synced_at=now,
            )
            store_tokens(a, Tokens(secrets.token_hex(16)), EncryptionSettings())
            db.add(a)
            await db.flush()
            values = [
                (1000 * (i + 1) + j % 7 * 20) * (5 if i == 3 and j >= 13 else 1) for j in range(15)
            ]
            for j, v in enumerate(values):
                rec = make(uid, aid, now - (1 + (14 - j) * 8 + i % 3) * DAY, v, "gaming headset")
                db.add(rec)
            histories.append((aid, rec.id, values))
        await db.commit()
        return histories

    histories = database(migrated_url, connect)
    publish_test_forecasts(tmp_path, people, histories)
    signals, weights = score(now, people, histories)
    manifest = dict(
        campaign_id=cid,
        split="TUNING",
        data_source_type="OAUTH_VERIFIED",
        as_of=datetime.now(UTC).isoformat(),
        weights=weights,
        signals=signals,
    )
    (tmp_path / f"{cid}.json").write_text(json.dumps(manifest))
    for budget in (1000000, 600000):
        decision = call(base + "/preview", {"budgets": [budget]})["scenarios"][0]
        allocations = decision["allocations"]
        assert len({a["creator_id"] for a in allocations}) >= 4
        assert all(
            1 <= a["posts"] <= 3 and a["posts"] * a["price_per_post"] == a["allocation"] <= 350000
            for a in allocations
        )
        assert sum(a["followers"] >= 1000000 for a in allocations) <= 2
        assert sum(a["allocation"] for a in allocations) == decision["total_spend"] <= budget
        assert people[3][0] not in {a["creator_id"] for a in allocations}
        assert any(
            x["creator_id"] == people[3][0] and "trust" in x["reason"].lower()
            for x in decision["rejected_alternatives"]
        )
    call(base + "/plan", dict(budget=600000, revision=decision["revision"]))
    call(base + "/submit")
    assert call(base + "/approve", {"confirm": True})["status"] == "APPROVED"
    call(base + "/activate")
    details = get(base)
    link = details["tracking"][0]
    creator = accounts[link["creator_id"]]
    sid = call(marketplace + "/samples", {}, creator)["id"]
    for status in ("APPROVED", "SHIPPED"):
        call(
            "/agency/samples/" + sid,
            {"status": status, **({"tracking_number": "fixture"} if status == "SHIPPED" else {})},
            owner,
            "PATCH",
        )
    call("/marketplace/samples/" + sid + "/receive", {}, creator)
    review = call(
        "/marketplace/products/" + pid + "/truth-reviews",
        dict(
            sample_shipment_id=sid,
            matches_specs=True,
            works_as_claimed=False,
            strengths="Fixture only",
            weaknesses="Fixture only",
            would_recommend=False,
        ),
        creator,
    )
    assert review["is_paid_promotion"] is False

    async def publish(db, engine):
        ids = {}
        for i, (uid, _, aid) in enumerate(people):
            for slot in range(1, 4):
                rec = make(
                    uid, aid, datetime.now(UTC), 1000 * (i + 1) // slot, "#ad gaming headset"
                )
                db.add(rec)
                ids[uid, slot] = str(rec.id)
        await db.commit()
        return ids

    ids = database(migrated_url, publish)
    for d in details["deliverables"]:
        key = d["creator_id"]
        path = base + "/deliverables/" + d["id"]
        call(
            path + "/submit",
            dict(
                post_id=ids[key, d["slot"]],
                published_post_url="https://example.invalid/post/" + d["id"],
            ),
            accounts[key],
        )
        assert call(path + "/publish", dict(ad_disclosure_verified=True))["ad_disclosure_verified"]
        call(path + "/verify")
    assert len(get("/marketplace/paid-posts?product_id=" + pid)) == len(details["deliverables"])
    redirect = client.get(link["utm_path"], follow_redirects=False)
    assert redirect.status_code == 302 and "utm_campaign=" + cid in redirect.headers["location"]
    body = json.dumps(
        dict(
            event_id="headset-test",
            event_type="PURCHASE",
            revenue_inr="4999.00",
            promo_code=link["promo_code"],
            occurred_at=datetime.now(UTC).isoformat(),
        )
    ).encode()
    stamp = str(int(time.time()))
    sig = hmac.digest(secret.encode(), stamp.encode() + b"." + body, "sha256").hex()
    assert (
        client.post(
            "/api/v1/webhooks/conversions",
            content=body,
            headers={"X-Timestamp": stamp, "X-Signature": sig},
        ).json()["attribution_type"]
        == "TRACKED_DIRECT"
    )

    async def ripple(db, engine):
        root = await db.scalar(
            select(CampaignEvent).where(CampaignEvent.post_id == UUID(ids[link["creator_id"], 1]))
        )
        parent = root.post_id
        # Two explicitly submitted replies, linked by the real intelligence cycle.
        for i, (uid, _, aid) in enumerate([p for p in people if p[0] != link["creator_id"]][:2]):
            post = make(uid, aid, datetime.now(UTC), 150, "gaming headset reply")
            db.add(post)
            await db.flush()
            db.add(
                CampaignEvent(
                    event_id=f"headset-reply-{i}",
                    post_id=post.id,
                    occurred_at=datetime.now(UTC),
                    payload=dict(
                        campaign_id=cid,
                        brand_id=brand,
                        brand_name="Test brand",
                        submitted_parent_id=str(parent),
                    ),
                )
            )
            parent = post.id
        await db.commit()
        await run_cycle(
            engine, IntelligenceSettings(graph_backend="postgres", meta_ad_library_token="")
        )

    database(migrated_url, ripple)
    path = base + "/analytics"
    chain = get(path + "/ripples")["links"]
    assert len(chain) == 2 and chain[0]["child_post"] == chain[1]["parent_post"]
    assert all(e["evidence_source"] == "CREATOR_SUBMITTED" for e in chain)
    call(base + "/complete")
    tracked = get(path)["total"]["tracked_direct"]
    assert tracked["purchases"] == tracked["clicks"] == 1 and float(tracked["revenue_inr"]) == 4999
    assert get(path + "/autopsy")["creator_evidence"]
    assert get(path + "/budget-regret")["regret_score"] is not None
    assert (
        link["creator_id"]
        not in get(path + "/counterfactual/" + link["creator_id"])["alternative_posts"]
    )
