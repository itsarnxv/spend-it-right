"""Read-only adapters for the dedicated local rehearsal database."""

import asyncio
from datetime import datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from backend.app.database import DEMO_DATABASE
from backend.app.models import CreatorProfile, SocialAccount, Source
from backend.app.models.trustgate import Application
from ml_engine.agents.campaign_auditor.alignment import BriefScorer
from ml_engine.agents.campaign_auditor.schemas import Brief, Profile, Snapshot
from ml_engine.planner.optimizer import Candidate, Weights
from ml_engine.planner.pricing import price_per_post

PREFIX = "showcase:v1:"


def key(name):
    return uuid5(NAMESPACE_URL, PREFIX + name)


def demo(db):
    return (
        getattr(db.sync_session, "post_source", None) == Source.DEMO_SEED
        and getattr(getattr(db.bind, "url", None), "database", None) == DEMO_DATABASE
    )


def credential(db, account=SocialAccount):
    if db is not None and demo(db):
        return account.external_account_id.startswith(PREFIX)
    return account.access_token_encrypted.is_not(None)


class Manifest(BaseModel):
    weights: Weights
    as_of: datetime
    split: str = "TUNING"
    dataset: str


async def pool(db, c, permitted):
    if not demo(db) or c.target_audience_json.get("source") != "DEMO_SEED":
        raise HTTPException(409, "Rehearsal data required")

    def read():
        path = Path(__file__).resolve().parents[3] / "artifacts/campaign_auditor/DEMO_SEED.json"
        return Snapshot.model_validate_json(path.read_bytes())

    try:
        audit = await asyncio.to_thread(read)
    except (ValueError, OSError):
        raise HTTPException(503, "Matching demo model unavailable") from None
    scorer = BriefScorer(
        Brief(
            target_topics=c.topics_json,
            target_audience=c.target_audience_json["description"],
            things_to_avoid=c.things_to_avoid_json,
        ),
        audit.idf,
    )
    rows = await db.execute(
        select(SocialAccount, CreatorProfile)
        .join(CreatorProfile, CreatorProfile.id == SocialAccount.creator_id)
        .join(Application, Application.creator_id == CreatorProfile.id)
        .where(
            Application.product_id == c.product_id,
            SocialAccount.creator_id.in_(permitted),
            credential(db),
            SocialAccount.revoked_at.is_(None),
            SocialAccount.platform.in_(c.platforms_json),
            SocialAccount.sync_status == "SYNCED",
        )
        .order_by(SocialAccount.external_account_id)
    )
    candidates = []
    accounts = {}
    usual = {}
    manifest = None
    for account, creator in rows:
        data = account.audience_json["showcase"]
        if (
            data["dataset"] != audit.evaluation.dataset_id
            or audit.evaluation.data_source_type != "DEMO_SEED"
        ):
            raise HTTPException(409, "Rebuild matching demo artifacts")
        uid = str(creator.id)
        f = data["historical"] if c.id == key("winter") else data["forecast"]
        check = scorer.audit(uid, Profile.model_validate(data["profile"]))
        flags = tuple(x.code for x in check.integrity_flags)
        candidates.append(
            Candidate(
                uid,
                account.follower_count,
                price_per_post(account.follower_count, c.pricing_mode, creator.custom_rates),
                f["pred_low"],
                f["pred_median"],
                f["pred_high"],
                check.trust_risk_score,
                data["growth"],
                data["topic"],
                check.brief_fit_score,
                "AVOID_LIST_CONFLICT" in flags,
                check.trust_status == "HIGH_RISK",
                flags,
            )
        )
        accounts[uid] = account
        usual[uid] = f["usual_result"]
        manifest = Manifest(weights=data["weights"], as_of=data["as_of"], dataset=data["dataset"])
    if not manifest:
        raise HTTPException(409, "No consented demo applicants")
    return candidates, accounts, manifest, usual


async def snapshots(db):
    from backend.app.models.intelligence import IntelligenceRun

    run = await db.get(IntelligenceRun, key("cycle"))
    return [v for v in run.feed if v["kind"] == "PUBLIC_SNAPSHOT"] if run else []


async def public_posts(db):
    return [
        dict(
            id=v["video_id"],
            creator_id=v["channel"],
            media_format="PUBLIC_SNAPSHOT",
            platform="YOUTUBE",
            published_at=v["published_at"],
            caption=v["title"]
            + (" · " + str(v["views"]) + " public views" if v["views"] is not None else "")
            + (" · " + v["topic"] if v.get("topic") else ""),
        )
        for v in (await snapshots(db))[:6]
    ]


async def enrich(db, data):
    from backend.app.models.trustgate import Product

    if not demo(db) or data.metadata.data_source_type != "DEMO_SEED":
        return
    products = list(
        await db.scalars(
            select(Product)
            .where(
                Product.description.startswith("DEMO_SEED"),
                Product.image_url.startswith("/demo-products/"),
            )
            .order_by(Product.name)
        )
    )
    if not products:
        return
    for t in data.topics:
        matches = [
            p for p in products if p.specifications_json.get("Context", "_") in t.label.lower()
        ]
        if matches:
            t.related_brands = list(dict.fromkeys(p.manufacturer for p in matches))
            t.brand_data_available = True
            t.related_products = [p.name for p in matches]
