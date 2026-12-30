"""Server-owned navigation decisions and live summaries for the signed-in workspace."""

from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import exists, func, or_, select

from backend.app.api.v1.intelligence import latest
from backend.app.core.permissions import Current
from backend.app.core.screens import check_screen, screen
from backend.app.database import DB
from backend.app.models import (
    ConsentPermission,
    CreatorProfile,
    Post,
    Role,
    SocialAccount,
    User,
)
from backend.app.models.campaigns import Campaign
from backend.app.models.campaigns import CampaignAllocation as A
from backend.app.models.campaigns import CampaignDeliverable as D
from backend.app.models.campaigns import ConversionEvent as Event
from backend.app.models.campaigns import TrackingLink as Link
from backend.app.models.trustgate import OpportunityDecline, Product
from backend.app.services import showcase
from backend.app.services.authentication.accounts import PROFILES
from backend.app.services.campaigns import connected, grants
from backend.app.services.creator_network import Search, directory, public_profile
from backend.app.services.social import summary
from backend.app.services.trustgate import internal_reviewer, listed
from backend.app.services.workspace_scope import campaign_scope, product_scope

router = APIRouter(tags=["Workspace"])


@router.get("/screens/{number}")
async def access(
    number: int, actor: Current, db: DB, object_id: UUID | None = None, path: str | None = None
):
    """Check object rights on direct visits as well as in the resource handlers."""
    user = actor.user
    check_screen(number, user.role, path)
    if number in (20, 21, 22):
        campaign = await db.scalar(
            select(Campaign).where(Campaign.id == object_id, campaign_scope(user))
        )
        if not campaign:
            raise HTTPException(403, "Campaign access denied")
        if user.role == Role.INFLUENCER and campaign.activated_at is None:
            raise HTTPException(403, "Assignment unavailable")
    if number in (11, 13):
        own = object_id == user.id
        profile = await db.get(CreatorProfile, object_id) if object_id else None
        if not profile or (
            (number == 11 or user.role == Role.ADMIN) and not own and profile.visibility != "PUBLIC"
        ):
            raise HTTPException(403, "Creator access denied")
        if number == 13 and not own and user.role != Role.ADMIN:
            if user.role == Role.INFLUENCER or not await db.scalar(
                select(ConsentPermission.id).where(
                    ConsentPermission.creator_id == object_id,
                    ConsentPermission.grantee_org_id == user.id,
                    ConsentPermission.revoked_at.is_(None),
                    ConsentPermission.granted_at <= datetime.now(UTC),
                )
            ):
                raise HTTPException(403, "Active consent required")
    if number in (16, 19) and object_id:
        q = select(Product.id).where(Product.id == object_id)
        if number != 16 or not await internal_reviewer(db, user):
            q = q.where(product_scope(user))
        if number == 19:
            q = q.where(listed())
        if not await db.scalar(q):
            raise HTTPException(403, "Product access denied")
    return {"number": number}


@router.get("/users/me/profile")
async def profile(actor: Current, db: DB):
    user = actor.user
    if user.role == Role.ADMIN:
        return {"timezone": user.timezone, "language": user.language}
    row = await db.get(PROFILES[user.role], user.id)
    fields = {
        Role.BRAND: ["company", "industry", "website"],
        Role.AGENCY: ["services", "commission_default"],
        Role.INFLUENCER: [
            "niche",
            "location",
            "languages",
            "visibility",
            "bio",
            "photo_url",
            "display_name",
            "availability",
            "audience_fit",
            "publish_rate",
        ],
    }
    result = {k: getattr(row, k) for k in fields[user.role]}
    if user.role == Role.INFLUENCER:
        result["post_rate_inr"] = row.custom_rates.get("post")
    return result


@router.get("/creators", dependencies=[screen(10)])
async def discover(db: DB, actor: Current, filters: Annotated[Search, Query()]):
    return [dict(r) for r in (await db.execute(directory(actor.user, filters, db=db))).mappings()]


@router.get("/creators/{creator_id}", dependencies=[screen(11)])
async def creator_profile(creator_id: UUID, actor: Current, db: DB):
    return await public_profile(db, creator_id, actor.user)


async def count(db, query):
    return await db.scalar(select(func.count()).select_from(query.subquery()))


async def personal(db, user, now):
    accounts = list(
        await db.scalars(
            select(SocialAccount).where(
                SocialAccount.creator_id == user.id,
                SocialAccount.revoked_at.is_(None),
                showcase.credential(db),
            )
        )
    )
    live = await connected(db, [a.id for a in accounts])
    day = func.date(Post.published_at)
    measurements = (
        select(day.label("day"), func.sum(Post.views).label("value"))
        .where(
            Post.creator_id == user.id,
            Post.social_account_id.in_(live),
            Post.data_source_type == db.sync_session.post_source,
            Post.views.is_not(None),
            Post.published_at.between(
                now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=29), now
            ),
        )
        .group_by(day)
        .order_by(day)
    )
    work = (
        select(D.id, D.status, D.due_date, Campaign.name, Campaign.id.label("campaign_id"))
        .join(A, D.allocation_id == A.id)
        .join(Campaign, A.campaign_id == Campaign.id)
        .where(
            D.creator_id == user.id,
            A.creator_id == user.id,
            Campaign.status == "ACTIVE",
            D.status != "VERIFIED",
        )
        .order_by(D.due_date)
    )
    opportunities = (
        select(Product.id, Product.name, Product.category)
        .where(
            listed(),
            or_(Product.application_deadline.is_(None), Product.application_deadline > func.now()),
            ~exists().where(
                OpportunityDecline.product_id == Product.id,
                OpportunityDecline.creator_id == user.id,
            ),
        )
        .order_by(Product.verified_at.desc())
    )
    return dict(
        accounts=[summary(a) for a in accounts],
        series=[dict(r) for r in (await db.execute(measurements)).mappings()],
        work=[dict(r) for r in (await db.execute(work)).mappings()],
        opportunities=[dict(r) for r in (await db.execute(opportunities.limit(8))).mappings()],
        product_count=await count(db, opportunities),
    )


async def business(db, user, now):
    scope = campaign_scope(user)
    ids = select(Campaign.id).where(scope)
    live_ids = ids.where(Campaign.status.in_(["ACTIVE", "COMPLETED"]))
    campaigns = select(Campaign.id, Campaign.name, Campaign.status, Campaign.created_at).where(
        scope
    )
    accounts = select(SocialAccount.id).where(
        SocialAccount.revoked_at.is_(None),
        SocialAccount.connected_at.is_not(None),
        showcase.credential(db),
    )
    creators = select(A.creator_id).where(A.campaign_id.in_(ids)).distinct()
    if user.role == Role.ADMIN:
        creators = (
            select(CreatorProfile.id).join(User, User.id == CreatorProfile.id).where(User.is_active)
        )
    else:
        permitted = await grants(db, user.id)
        linked = SocialAccount.creator_id.in_(creators) & SocialAccount.creator_id.in_(permitted)
        if user.role == Role.BRAND:
            linked = linked | (SocialAccount.brand_id == user.id)
        if user.role == Role.AGENCY:
            linked = linked | (SocialAccount.agency_id == user.id)
        accounts = accounts.where(linked)
    purchases = (
        select(Event.occurred_at)
        .join(Link, Link.id == Event.tracking_id)
        .where(
            Link.campaign_id.in_(ids),
            Event.event_type == "PURCHASE",
            Event.attribution_type == "TRACKED_DIRECT",
            Event.occurred_at <= now,
        )
    )
    daily = func.date(Event.occurred_at)
    series = (
        purchases.where(
            Event.occurred_at
            >= now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=29)
        )
        .with_only_columns(daily.label("day"), func.count().label("value"))
        .group_by(daily)
        .order_by(daily)
    )
    totals = dict(
        accounts=await count(db, accounts),
        creators=await count(db, creators),
        products=await count(db, select(Product.id).where(product_scope(user), listed())),
        active=await count(db, ids.where(Campaign.status == "ACTIVE")),
        allocated=await db.scalar(
            select(func.coalesce(func.sum(A.allocated_budget_inr), 0)).where(
                A.campaign_id.in_(live_ids)
            )
        ),
        purchases=await count(db, purchases),
    )
    run = await latest(db)
    trends = []
    opportunities = []
    if run:
        # Only public topic-level signals. No creator lists or admin telemetry.
        for item in run.feed:
            if item["kind"] == "TREND_EARLY_WARNING":
                trends.append({k: item[k] for k in ("topic", "current_week", "previous_week")})
            elif item["kind"] == "MARKETING_OPPORTUNITY":
                opportunities.append({"topic": item["topic"], "basis": item["basis"]})
    pending = campaigns.where(Campaign.status == "PENDING_APPROVAL")
    return dict(
        totals=totals,
        series=[dict(r) for r in (await db.execute(series)).mappings()],
        recent=[
            dict(r)
            for r in (
                await db.execute(campaigns.order_by(Campaign.created_at.desc()).limit(6))
            ).mappings()
        ],
        pending=[
            dict(r)
            for r in (await db.execute(pending.order_by(Campaign.created_at.desc()))).mappings()
        ],
        trends=trends[:6],
        opportunities=opportunities[:6],
        last_sync=run.last_sync_at if run else None,
    )


@router.get("/overview", dependencies=[screen(5)])
async def overview(actor: Current, db: DB):
    user = actor.user
    now = datetime.now(UTC)
    loader = personal if user.role == Role.INFLUENCER else business
    return dict(
        role=user.role, source=db.sync_session.post_source, as_of=now, **await loader(db, user, now)
    )
