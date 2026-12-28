from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.app.api.v1.overview import campaign_scope
from backend.app.api.v1.planner import ApprovalRequest
from backend.app.core.permissions import Current, Principal, require_roles
from backend.app.core.screens import screen
from backend.app.database import DB
from backend.app.models import Post, Role, Source
from backend.app.models.campaigns import (
    Campaign,
    CampaignAllocation,
    CampaignDeliverable,
    TrackingLink,
)
from backend.app.schemas.campaigns import Disclosure, Draft, Preview, Publish, ReviewedBudget
from backend.app.services import campaigns as service
from backend.app.services import trustgate
from backend.app.services.authentication.accounts import audit
from backend.app.services.campaign_analytics import frozen

router = APIRouter(prefix="/campaigns", tags=["Campaign execution"])
Manager = Annotated[Principal, Depends(require_roles([Role.BRAND, Role.AGENCY]))]
Brand = Annotated[Principal, Depends(require_roles([Role.BRAND]))]
Creator = Annotated[Principal, Depends(require_roles([Role.INFLUENCER]))]


async def save(db, c, actor):
    audit(db, actor.user.id, "campaign." + c.status, "campaign", c.id)
    await db.commit()
    return c


@router.post("", status_code=201, dependencies=[screen(19)])
async def create(body: Draft, actor: Current, db: DB):
    p = await trustgate.product(db, body.product_id, lock=True, market=True)
    if actor.user.role != Role.ADMIN:
        await trustgate.partner(db, actor.user, p.brand_id, p.campaign_id)
    if actor.user.role == Role.AGENCY and body.agency_id not in (None, actor.user.id):
        raise HTTPException(403, "Cannot delegate another agency")
    c = Campaign(brand_id=p.brand_id, status="DRAFT", **body.model_dump())
    if actor.user.role == Role.AGENCY:
        c.agency_id = actor.user.id
    await service.check_agency(db, c, p)
    db.add(c)
    await db.flush()
    return await save(db, c, actor)


@router.get("", dependencies=[screen(19)])
async def campaigns(actor: Current, db: DB):
    q = select(Campaign).where(campaign_scope(actor.user))
    return list(await db.scalars(q.order_by(Campaign.created_at.desc()).limit(100)))


@router.get("/assigned/me", dependencies=[screen(21)])
async def assigned(actor: Creator, db: DB):
    rows = await db.execute(
        select(Campaign.id, Campaign.name, Campaign.status)
        .where(campaign_scope(actor.user), Campaign.activated_at.is_not(None))
        .order_by(Campaign.created_at.desc())
    )
    return rows.mappings().all()


@router.get("/{cid}", dependencies=[screen(21)])
async def detail(cid: UUID, actor: Current, db: DB):
    if actor.user.role == Role.INFLUENCER:
        return await assignments(cid, actor, db)
    c = await db.scalar(select(Campaign).where(Campaign.id == cid, campaign_scope(actor.user)))
    if not c:
        raise HTTPException(404, "Campaign unavailable")
    allowed = await service.grants(db, actor.user.id)
    rows = list(
        await db.scalars(select(CampaignAllocation).where(CampaignAllocation.campaign_id == cid))
    )
    live = await service.connected(db, [a.account_id for a in rows])
    allowed.intersection_update(a.creator_id for a in rows if a.account_id in live)
    allocations = [
        a
        if a.creator_id in allowed
        else {
            "creator_id": a.creator_id,
            "posts_purchased": a.posts_purchased,
            "allocated_budget_inr": a.allocated_budget_inr,
        }
        for a in rows
    ]
    items = list(
        await db.scalars(
            select(CampaignDeliverable).where(
                CampaignDeliverable.allocation_id.in_([a.id for a in rows])
            )
        )
    )
    return {
        "campaign": c,
        "allocations": allocations,
        "deliverables": [
            d
            if d.creator_id in allowed
            else {
                "id": d.id,
                "creator_id": d.creator_id,
                "status": d.status,
                "due_date": d.due_date,
                "ad_disclosure_verified": d.ad_disclosure_verified,
            }
            for d in items
        ],
        "tracking": [
            link_details(link)
            for link in await db.scalars(
                select(TrackingLink).where(TrackingLink.campaign_id == cid)
            )
        ],
    }


def link_details(link):
    if not link:
        return None
    return dict(
        id=link.id,
        campaign_id=link.campaign_id,
        creator_id=link.creator_id,
        short_code=link.short_code,
        path=f"/t/{link.short_code}",
        utm_path=f"/t/{link.short_code}?utm=1",
        promo_code=link.promo_code,
        destination_url=link.destination_url,
        attribution_type="TRACKED_DIRECT",
        clicks_count=link.clicks_count,
        conversions_count=link.conversions_count,
        tracked_revenue_inr=str(link.tracked_revenue_inr),
    )


async def scoped(db, user, cid):
    c = await db.scalar(select(Campaign).where(Campaign.id == cid, campaign_scope(user)))
    if not c:
        raise HTTPException(403, "Campaign access denied")
    return c


@router.post("/{cid}/preview", dependencies=[screen(20)])
async def preview(cid: UUID, body: Preview, actor: Current, db: DB):
    c = await scoped(db, actor.user, cid)
    return await service.preview(db, c, actor.user.id, body.budgets)


@router.get("/{cid}/recommendation", dependencies=[screen(20)])
async def recommendation(cid: UUID, actor: Current, db: DB):
    c = await scoped(db, actor.user, cid)
    snapshot = await frozen(db, c)
    if "recommendation" not in snapshot:
        # Older immutable plans have allocation totals but no archived sensitivity analysis.
        allocations = [
            {"creator_id": k, "posts": v["posts"], "allocation": v["inr"]}
            for k, v in snapshot["allocations"].items()
        ]
        spend = sum(a["allocation"] for a in allocations)
        return {
            "restricted": True,
            "budget": c.budget_inr,
            "total_spend": spend,
            "unspent_reserve": c.budget_inr - spend,
            "allocations": allocations,
        }
    return await service.present(
        db,
        actor.user.id,
        snapshot["recommendation"],
        {k: UUID(v) for k, v in snapshot["accounts"].items()},
        snapshot["usual"],
    )


@router.post("/{cid}/plan")
async def plan(cid: UUID, actor: Brand, db: DB, body: ReviewedBudget | None = None):
    c = await service.manage(db, actor.user, cid, lock=True)
    await service.plan(db, c, body)
    return await save(db, c, actor)


@router.post("/{cid}/submit")
async def submit(cid: UUID, actor: Manager, db: DB):
    c = await service.manage(db, actor.user, cid, lock=True)
    service.expect(c, "PLANNED")
    c.status = "PENDING_APPROVAL"
    return await save(db, c, actor)


@router.post("/{cid}/approve")
async def approve(cid: UUID, body: ApprovalRequest, actor: Brand, db: DB):
    c = await service.manage(db, actor.user, cid, lock=True)
    await service.approve(db, c)
    return await save(db, c, actor)


@router.post("/{cid}/activate")
async def activate(cid: UUID, actor: Brand, db: DB):
    c = await service.manage(db, actor.user, cid, lock=True)
    await service.activate(db, c)
    return await save(db, c, actor)


@router.post("/{cid}/complete")
async def complete(cid: UUID, actor: Brand, db: DB):
    c = await service.manage(db, actor.user, cid, lock=True)
    service.expect(c, "ACTIVE")
    c.status = "COMPLETED"
    c.completed_at = datetime.now(UTC)
    return await save(db, c, actor)


@router.post("/{cid}/cancel")
async def cancel(cid: UUID, actor: Brand, db: DB):
    c = await service.manage(db, actor.user, cid, lock=True)
    service.expect(c, "DRAFT", "PLANNED", "PENDING_APPROVAL", "APPROVED", "ACTIVE")
    c.status = "CANCELLED"
    return await save(db, c, actor)


@router.get("/{cid}/assignments/me")
async def assignments(cid: UUID, actor: Creator, db: DB):
    row = await db.scalar(
        select(CampaignAllocation)
        .join(Campaign, Campaign.id == CampaignAllocation.campaign_id)
        .where(
            Campaign.activated_at.is_not(None),
            CampaignAllocation.campaign_id == cid,
            CampaignAllocation.creator_id == actor.user.id,
        )
    )
    if not row:
        raise HTTPException(404, "Assignment unavailable")
    campaign = await db.get(Campaign, cid)
    posts = []
    if campaign.status == "ACTIVE" and row.account_id in await service.connected(
        db, [row.account_id]
    ):
        posts = (
            (
                await db.execute(
                    select(Post.id, Post.caption, Post.published_at)
                    .where(
                        Post.creator_id == row.creator_id,
                        Post.social_account_id == row.account_id,
                        Post.data_source_type == Source.OAUTH_VERIFIED,
                        Post.platform == row.platform,
                        Post.published_at.between(
                            campaign.activated_at,
                            min(
                                datetime.now(UTC),
                                datetime.combine(
                                    campaign.end_date, datetime.max.time(), tzinfo=UTC
                                ),
                            ),
                        ),
                        Post.id.not_in(
                            select(CampaignDeliverable.post_id).where(
                                CampaignDeliverable.post_id.is_not(None)
                            )
                        ),
                    )
                    .order_by(Post.published_at.desc())
                )
            )
            .mappings()
            .all()
        )
    return {
        "campaign": {
            "id": cid,
            "name": campaign.name,
            "status": campaign.status,
            "activated_at": campaign.activated_at,
        },
        "available_posts": posts,
        "items": list(
            await db.scalars(
                select(CampaignDeliverable).where(CampaignDeliverable.allocation_id == row.id)
            )
        ),
        "tracking": link_details(
            await db.scalar(
                select(TrackingLink).where(
                    TrackingLink.campaign_id == cid, TrackingLink.creator_id == actor.user.id
                )
            )
        ),
    }


async def delivery(db, cid, did):
    result = (
        await db.execute(
            select(CampaignDeliverable, CampaignAllocation)
            .join(CampaignAllocation, CampaignDeliverable.allocation_id == CampaignAllocation.id)
            .where(CampaignAllocation.campaign_id == cid, CampaignDeliverable.id == did)
            .with_for_update(of=CampaignDeliverable)
        )
    ).one_or_none()
    if not result:
        raise HTTPException(404, "Unknown deliverable")
    return result


@router.post("/{cid}/deliverables/{did}/submit")
async def submit_post(cid: UUID, did: UUID, body: Publish, actor: Creator, db: DB):
    c = await db.get(Campaign, cid, with_for_update=True)
    if not c or c.status != "ACTIVE":
        raise HTTPException(404, "Inactive campaign")
    item, row = await delivery(db, cid, did)
    if row.creator_id != actor.user.id:
        raise HTTPException(403, "Not your assignment")
    post = await db.get(Post, body.post_id)
    if (
        item.status != "PENDING"
        or not post
        or post.data_source_type != Source.OAUTH_VERIFIED
        or post.creator_id != actor.user.id
        or post.platform != row.platform
        or post.social_account_id != row.account_id
        or not c.activated_at <= post.published_at <= datetime.now(UTC)
        or post.published_at.date() > c.end_date
        or body.published_post_url.scheme != "https"
        or body.published_post_url.username
        or body.published_post_url.password
        or row.account_id not in await service.connected(db, [row.account_id])
    ):
        raise HTTPException(409, "Requires a new matching OAuth post and HTTPS URL")
    item.post_id = post.id
    item.published_post_url = str(body.published_post_url)
    item.published_at = post.published_at
    item.status = "SUBMITTED"
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Post already assigned") from None
    return item


@router.post("/{cid}/deliverables/{did}/publish")
async def publish(cid: UUID, did: UUID, body: Disclosure, actor: Manager, db: DB):
    c = await service.manage(db, actor.user, cid, lock=True)
    service.expect(c, "ACTIVE")
    item, _ = await delivery(db, cid, did)
    if item.status != "SUBMITTED" or not body.ad_disclosure_verified:
        raise HTTPException(409, "Confirm the ad disclosure before publication")
    item.ad_disclosure_verified = True
    item.disclosure_reviewer_id = actor.user.id
    item.status = "PUBLISHED"
    audit(db, actor.user.id, "disclosure.verified", "deliverable", item.id)
    await db.commit()
    return {"status": item.status, "ad_disclosure_verified": True}


@router.post("/{cid}/deliverables/{did}/verify")
async def verify(cid: UUID, did: UUID, actor: Brand, db: DB):
    c = await service.manage(db, actor.user, cid, lock=True)
    service.expect(c, "ACTIVE")
    item, row = await delivery(db, cid, did)
    await service.verify(db, c, row, item)
    audit(db, actor.user.id, "deliverable.verified", "deliverable", item.id)
    await db.commit()
    return item
