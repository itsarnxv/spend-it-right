"""Live planning and execution gates. Inputs are read only from server-owned sources."""

import hashlib
import json
import secrets
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import HttpUrl, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import load_only
from starlette.concurrency import run_in_threadpool

from backend.app.models import (
    BrandProfile,
    ConsentPermission,
    CreatorProfile,
    Post,
    Role,
    Scope,
    SocialAccount,
    Source,
    User,
)
from backend.app.models.campaigns import (
    Campaign,
    CampaignAllocation,
    CampaignDeliverable,
    TrackingLink,
)
from backend.app.models.intelligence import CampaignEvent, PredictionDelta
from backend.app.models.planner import PlanApproval, PlannerPlan
from backend.app.models.trustgate import AgencyEngagement, Application, Product
from backend.app.schemas.campaigns import LivePool
from backend.app.services import showcase, trustgate
from backend.app.services.authentication.accounts import audit
from backend.app.services.creator_passport import read_forecast
from backend.app.services.ripple_detector import Observation
from ml_engine.planner.explainer import explain_budget
from ml_engine.planner.optimizer import DECAY, Candidate, InfeasibleBudgetError, Weights
from ml_engine.planner.pricing import price_per_post

POOLS = Path(__file__).resolve().parents[3] / "artifacts" / "planner" / "oauth_verified"


def expect(c, *statuses):
    if c.status not in statuses:
        raise HTTPException(409, f"Campaign state is {c.status}")


async def manage(db, user, cid, *, lock=False):
    q = select(Campaign).where(Campaign.id == cid)
    c = await db.scalar(q.with_for_update() if lock else q)
    if not c or user.id not in (c.brand_id, c.agency_id):
        raise HTTPException(404, "Campaign unavailable")
    if user.role == Role.AGENCY:
        product = await db.get(Product, c.product_id)
        await trustgate.partner(db, user, c.brand_id, product.campaign_id, lock=lock)
    return c


async def check_agency(db, c, p):
    if c.agency_id and not await db.scalar(
        select(AgencyEngagement.id)
        .where(
            AgencyEngagement.brand_id == c.brand_id,
            AgencyEngagement.agency_id == c.agency_id,
            AgencyEngagement.campaign_id == p.campaign_id,
            AgencyEngagement.status == "ACTIVE",
        )
        .with_for_update()
    ):
        raise HTTPException(403, "An active engagement for this product is required")


async def grants(db, viewer, scope=Scope.PRIVATE_ANALYTICS):
    return set(
        await db.scalars(
            select(ConsentPermission.creator_id).where(
                ConsentPermission.grantee_org_id == viewer,
                ConsentPermission.revoked_at.is_(None),
                ConsentPermission.granted_at <= datetime.now(UTC),
                ConsentPermission.scope == scope,
            )
        )
    )


async def connected(db, account_ids):
    rows = await db.scalars(
        select(SocialAccount)
        .options(
            load_only(
                SocialAccount.id,
                SocialAccount.creator_id,
                SocialAccount.platform,
                SocialAccount.follower_count,
                SocialAccount.scopes,
                SocialAccount.connected_at,
                SocialAccount.last_synced_at,
                raiseload=True,
            )
        )
        .join(User, SocialAccount.creator_id == User.id)
        .where(
            SocialAccount.id.in_(account_ids),
            User.is_active,
            SocialAccount.revoked_at.is_(None),
            SocialAccount.sync_status == "SYNCED",
            showcase.credential(db),
            SocialAccount.connected_at.is_not(None),
            SocialAccount.last_synced_at >= SocialAccount.connected_at,
        )
    )
    return {a.id: a for a in rows if "read_insights" in a.scopes}


async def load_pool(db, c):
    if showcase.demo(db):
        return await showcase.pool(db, c, await grants(db, c.brand_id))
    try:
        raw = await run_in_threadpool((POOLS / f"{c.id}.json").read_bytes)
        manifest = LivePool.model_validate_json(raw)
    except (OSError, ValidationError):
        raise HTTPException(503, "Live campaign signals and TUNING weights unavailable") from None
    now = datetime.now(UTC)
    if manifest.campaign_id != c.id or not c.created_at <= manifest.as_of <= now:
        raise HTTPException(409, "Campaign signal identity or date mismatch")
    permitted = await grants(db, c.brand_id)
    accounts = await connected(db, [s.account_id for s in manifest.signals])
    applicants = set(
        await db.scalars(
            select(Application.creator_id).where(Application.product_id == c.product_id)
        )
    )
    candidates = []
    identities = {}
    usual = {}
    for signal in manifest.signals:
        account = accounts.get(signal.account_id)
        if (
            not account
            or account.platform not in c.platforms_json
            or account.follower_count is None
        ):
            continue
        uid = account.creator_id
        if uid not in permitted or uid not in applicants:
            continue
        key = str(uid)
        if key in identities:
            raise HTTPException(422, "Only one platform per creator per campaign is allowed")
        last = await db.scalar(
            select(Post)
            .where(
                Post.creator_id == uid,
                Post.platform == account.platform,
                Post.data_source_type == Source.OAUTH_VERIFIED,
                Post.social_account_id == account.id,
                Post.published_at <= now,
            )
            .order_by(Post.published_at.desc(), Post.id.desc())
            .limit(1)
        )
        if not last:
            continue
        f = await run_in_threadpool(
            read_forecast, uid, [account], {account.id: last}, manifest.as_of
        )
        if not f or f.metric != "views":
            continue
        profile = await db.get(CreatorProfile, uid)
        try:
            price = price_per_post(account.follower_count, c.pricing_mode, profile.custom_rates)
        except ValueError:
            price = None
        candidates.append(
            Candidate(
                key,
                account.follower_count,
                price,
                f.pred_low,
                f.pred_median,
                f.pred_high,
                signal.trust_risk,
                signal.topic_growth,
                signal.topic,
                signal.fit,
                signal.avoid_conflict,
                signal.critical,
                tuple(signal.flags),
            )
        )
        identities[key] = account
        usual[key] = f.usual_result
    return candidates, identities, manifest, usual


async def calculate(c, candidates, weights, budget, *, sensitivity):
    try:
        return await run_in_threadpool(
            explain_budget,
            candidates,
            budget,
            weights,
            aligned=c.objective == "BRIEF_ALIGNED",
            target=c.target_creators,
            sensitivity=sensitivity,
        )
    except TimeoutError:
        raise HTTPException(503, "Optimizer timed out") from None


def revision(c, manifest, candidates, usual, decision):
    # Bind the human review to the exact signals, costs and solver output.
    payload = [
        str(c.id),
        c.target_creators,
        manifest.model_dump(mode="json"),
        [asdict(x) for x in candidates],
        usual,
        decision.model_dump(mode="json"),
    ]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


async def present(db, viewer, decision, accounts, usual):
    """Only show private recommendation evidence while every input remains authorized."""
    allowed = await grants(db, viewer)
    live = await connected(db, accounts.values())
    visible = all(
        UUID(k) in allowed and v in live and live[v].creator_id == UUID(k)
        for k, v in accounts.items()
    )
    selected = decision["allocations"]
    names = {
        str(uid): name
        for uid, name in await db.execute(
            select(CreatorProfile.id, CreatorProfile.display_name).where(
                CreatorProfile.id.in_([UUID(k) for k in accounts]),
                CreatorProfile.visibility == "PUBLIC",
            )
        )
        if name
    }
    if not visible:
        return {
            "restricted": True,
            **{k: decision[k] for k in ("budget", "total_spend", "unspent_reserve")},
            "allocations": [
                {k: a[k] for k in ("creator_id", "posts", "allocation")} for a in selected
            ],
        }
    return {
        **decision,
        "names": names,
        "restricted": False,
        "allocations": [
            {
                **a,
                "usual_views": usual.get(a["creator_id"]),
                "first_low": a["low_estimate"] / sum(DECAY[: a["posts"]]),
                "first_high": a["high_estimate"] / sum(DECAY[: a["posts"]]),
            }
            for a in selected
        ],
    }


async def preview(db, c, viewer, budgets):
    if c.plan_id:
        snapshot = (await db.get(PlannerPlan, c.plan_id)).snapshot
        candidates = [Candidate(**raw) for raw in snapshot["pool"]]
        accounts = {k: UUID(v) for k, v in snapshot["accounts"].items()}
        weights = Weights.model_validate(snapshot["weights"])
        usual = snapshot.get("usual", {})
        permitted = await grants(db, c.brand_id)
        live = await connected(db, accounts.values())
        if any(UUID(k) not in permitted or v not in live for k, v in accounts.items()):
            raise HTTPException(403, "Comparison requires current permission for all candidates")
    else:
        expect(c, "DRAFT")
        candidates, identities, manifest, usual = await load_pool(db, c)
        weights = manifest.weights
        accounts = {k: a.id for k, a in identities.items()}
    results = []
    for budget in budgets:
        try:
            result = await calculate(c, candidates, weights, budget, sensitivity=len(budgets) == 1)
        except InfeasibleBudgetError as exc:
            if len(budgets) == 1:
                raise HTTPException(422, exc.detail) from None
            results.append(exc.detail)
            continue
        data = await present(db, viewer, result.model_dump(mode="json"), accounts, usual)
        if not c.plan_id and viewer == c.brand_id and len(budgets) == 1 and not data["restricted"]:
            data["revision"] = revision(c, manifest, candidates, usual, result)
        results.append(data)
    return {"scenarios": results, "data_source_type": db.sync_session.post_source}


async def plan(db, c, reviewed=None):
    expect(c, "DRAFT")
    candidates, identities, manifest, usual = await load_pool(db, c)
    budget = reviewed.budget if reviewed else c.budget_inr
    try:
        result = await calculate(c, candidates, manifest.weights, budget, sensitivity=True)
    except InfeasibleBudgetError as exc:
        raise HTTPException(422, exc.detail) from None
    if reviewed and reviewed.revision != revision(c, manifest, candidates, usual, result):
        raise HTTPException(409, "The recommendation changed. Recalculate and review it again.")
    c.budget_inr = budget
    posts = {a.creator_id: a.posts for a in result.allocations}
    allocations = {}
    for candidate in candidates:
        key = candidate.creator_id
        if key not in posts:
            continue
        n = posts[key]
        account = identities[key]
        factor = sum(DECAY[:n])
        allocations[key] = {"account_id": str(account.id), "posts": n, "inr": n * candidate.price}
        row = CampaignAllocation(
            campaign_id=c.id,
            creator_id=account.creator_id,
            account_id=account.id,
            platform=account.platform,
            posts_purchased=n,
            allocated_budget_inr=n * candidate.price,
            predicted_low=candidate.low * factor,
            predicted_median=candidate.median * factor,
            predicted_high=candidate.high * factor,
            selection_rationale=(
                f"{candidate.topic} growth {candidate.topic_growth:+.1%}, "
                f"brief fit {candidate.fit:.1%}, median first post {candidate.median:.1f} views"
            ),
            risk_notes=f"Trust risk {candidate.trust_risk:.2f}. " + ", ".join(candidate.flags),
        )
        # A rehearsal locks the proposal only. Live allocations cannot be reset or activated.
        if not showcase.demo(db) or c.id == showcase.key("winter"):
            db.add(row)
    await db.flush()
    snapshot = {
        "data_source_type": db.sync_session.post_source,
        "campaign_id": str(c.id),
        "product_id": str(c.product_id),
        "budget": c.budget_inr,
        "target_creators": c.target_creators,
        "usual": usual,
        "recommendation": result.model_dump(mode="json"),
        "pricing_mode": c.pricing_mode,
        "objective": c.objective,
        "allocations": allocations,
        "weights": manifest.weights.model_dump(),
        "as_of": manifest.as_of.isoformat(),
        "split": manifest.split,
        "accounts": {k: str(v.id) for k, v in identities.items()},
        "pool": [asdict(x) for x in candidates],
    }
    record = PlannerPlan(id=uuid4(), owner_id=c.brand_id, snapshot=snapshot)
    db.add(record)
    await db.flush()
    c.plan_id = record.id
    c.status = "PLANNED"


async def approve(db, c):
    expect(c, "PENDING_APPROVAL")
    rehearsal = showcase.demo(db)
    if rehearsal:
        product = await trustgate.product(db, c.product_id, lock=True)
        if product.brand_id != c.brand_id or trustgate.current(product) != trustgate.APPROVED:
            raise HTTPException(409, "Current TrustGate approval required")
    proposal = await db.get(PlannerPlan, c.plan_id)
    if rehearsal and proposal.snapshot.get("data_source_type") != "DEMO_SEED":
        raise HTTPException(409, "Rehearsal plan required")
    approval = PlanApproval(plan_id=c.plan_id, approver_id=c.brand_id, snapshot=proposal.snapshot)
    db.add(approval)
    await db.flush()
    await db.refresh(approval)
    c.approved_at = approval.approved_at
    c.approved_by = approval.approver_id
    # End a rehearsal at the approval gate. No OAuth activation or live spend.
    c.status = "COMPLETED" if rehearsal else "APPROVED"
    if rehearsal:
        c.completed_at = approval.approved_at
    audit(db, c.brand_id, "planner.approved", "planner_plan", c.plan_id)


async def activate(db, c):
    expect(c, "APPROVED")
    now = datetime.now(UTC)
    if not c.start_date <= now.date() <= c.end_date:
        raise HTTPException(409, "Outside campaign dates")
    p = await trustgate.product(db, c.product_id, lock=True)
    if p.brand_id != c.brand_id or trustgate.current(p) != trustgate.APPROVED:
        raise HTTPException(409, "Current TrustGate approval required")
    await check_agency(db, c, p)
    approval = await db.get(PlanApproval, c.plan_id)
    if not approval or approval.approver_id != c.brand_id:
        raise HTTPException(409, "Approved spending plan required")
    destination = p.purchase_url or p.website_url
    if not destination:
        raise HTTPException(409, "Product requires a destination URL")
    url = HttpUrl(destination)
    if url.scheme != "https" or url.username or url.password:
        raise HTTPException(409, "A public HTTPS product URL is required")
    allowed = await grants(db, c.brand_id)
    rows = list(
        await db.scalars(select(CampaignAllocation).where(CampaignAllocation.campaign_id == c.id))
    )
    live = await connected(db, [a.account_id for a in rows])
    for row in rows:
        if (
            row.creator_id not in allowed
            or row.account_id not in live
            or live[row.account_id].creator_id != row.creator_id
        ):
            raise HTTPException(409, "Creator authorization changed")
        db.add(
            TrackingLink(
                campaign_id=c.id,
                creator_id=row.creator_id,
                short_code=secrets.token_urlsafe(12),
                promo_code=secrets.token_hex(7).upper(),
                destination_url=str(url),
            )
        )
        for slot in range(1, row.posts_purchased + 1):
            days = (c.end_date - now.date()).days * slot // row.posts_purchased
            db.add(
                CampaignDeliverable(
                    allocation_id=row.id,
                    creator_id=row.creator_id,
                    slot=slot,
                    due_date=now.date() + timedelta(days=days),
                    status="PENDING",
                )
            )
    c.activated_at = now
    c.status = "ACTIVE"


def estimates(row, slot, field="predicted_median"):
    return getattr(row, field) * DECAY[slot - 1] / sum(DECAY[: row.posts_purchased])


async def verify(db, c, row, item):
    if item.status != "PUBLISHED" or not item.ad_disclosure_verified:
        raise HTTPException(409, "Publication requires human disclosure review")
    post = await db.get(Post, item.post_id)
    live = await connected(db, [row.account_id])
    if (
        not post
        or post.data_source_type != Source.OAUTH_VERIFIED
        or post.creator_id != row.creator_id
        or post.platform != row.platform
        or post.social_account_id != row.account_id
        or row.account_id not in live
        or row.creator_id not in await grants(db, c.brand_id)
    ):
        raise HTTPException(409, "Authorized post unavailable")
    item.status = "VERIFIED"
    item.actual_views = post.views
    counts = [post.likes, post.comments, post.shares]
    item.actual_engagement = sum(counts) if all(v is not None for v in counts) else None
    brand = await db.get(BrandProfile, c.brand_id)
    p = await db.get(Product, c.product_id)
    expected = estimates(row, item.slot)
    observation = Observation(
        event_id=f"delivery:{item.id}",
        post_id=post.id,
        occurred_at=datetime.now(UTC),
        campaign_id=str(c.id),
        brand_id=str(c.brand_id),
        brand_name=(brand.company or str(c.brand_id))[:150],
        original=True,
        product=p.name,
        predicted=expected,
        predicted_at=c.approved_at,
    )
    db.add(
        CampaignEvent(
            event_id=observation.event_id,
            post_id=post.id,
            occurred_at=observation.occurred_at,
            payload=observation.model_dump(
                mode="json", exclude={"event_id", "post_id", "occurred_at"}
            ),
        )
    )
    await db.flush()
    if post.views is not None:
        db.add(
            PredictionDelta(
                event_id=observation.event_id,
                predicted=expected,
                actual=post.views,
                delta=post.views - expected,
                observed_at=observation.occurred_at,
            )
        )
