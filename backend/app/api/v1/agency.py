"""Campaign-scoped delegations, shortlists and agreed commission records."""

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select

from backend.app.api.v1.trustgate import Seller
from backend.app.core.permissions import Principal, require_roles
from backend.app.database import DB
from backend.app.models import BrandProfile, Role, User
from backend.app.models.trustgate import AgencyEngagement, Application, Product
from backend.app.schemas.trustgate import ChangeEngagement, Commission, EngagementTerms, Note
from backend.app.services.authentication.accounts import audit
from backend.app.services.trustgate import listed

router = APIRouter(prefix="/agency/engagements", tags=["Campaign partners"])
Agency = Annotated[Principal, Depends(require_roles([Role.AGENCY]))]
Brand = Annotated[Principal, Depends(require_roles([Role.BRAND]))]


def accessible(user):
    return or_(AgencyEngagement.agency_id == user.id, AgencyEngagement.brand_id == user.id)


async def engagement(db, actor, engagement_id, *, active=False, lock=True):
    q = select(AgencyEngagement).where(AgencyEngagement.id == engagement_id, accessible(actor.user))
    row = await db.scalar(q.with_for_update() if lock else q)
    if not row:
        raise HTTPException(404, "Engagement unavailable")
    if active and row.status != "ACTIVE":
        raise HTTPException(409, "Engagement is inactive")
    return row


@router.post("", status_code=201)
async def propose(body: EngagementTerms, actor: Agency, db: DB):
    brand = await db.scalar(
        select(BrandProfile.id)
        .join(User, BrandProfile.id == User.id)
        .where(BrandProfile.id == body.brand_id, User.is_active)
    )
    if not brand:
        raise HTTPException(404, "Brand unavailable")
    if await db.scalar(
        select(AgencyEngagement.id).where(
            AgencyEngagement.agency_id == actor.user.id,
            AgencyEngagement.brand_id == brand,
            AgencyEngagement.campaign_id == body.campaign_id,
        )
    ):
        raise HTTPException(409, "Engagement already exists")
    row = AgencyEngagement(agency_id=actor.user.id, status="PROPOSED", **body.model_dump())
    db.add(row)
    await db.commit()
    return row


@router.get("")
async def clients(actor: Seller, db: DB):
    items = await db.scalars(
        select(AgencyEngagement)
        .where(accessible(actor.user))
        .order_by(AgencyEngagement.created_at.desc())
    )
    return list(items)


@router.patch("/{engagement_id}")
async def authorize(engagement_id: UUID, body: ChangeEngagement, actor: Brand, db: DB):
    row = await engagement(db, actor, engagement_id)
    if row.status == "CLOSED" or body.status == "ACTIVE" and row.status != "PROPOSED":
        raise HTTPException(409, "Invalid engagement transition")
    row.status = body.status
    audit(db, actor.user.id, "engagement." + row.status, "agency_engagement", row.id)
    await db.commit()
    return row


def candidates(row):
    return (
        select(Application)
        .join(Product, Product.id == Application.product_id)
        .where(listed(), Product.brand_id == row.brand_id, Product.campaign_id == row.campaign_id)
    )


@router.get("/{engagement_id}/applications")
async def applications(engagement_id: UUID, actor: Seller, db: DB):
    row = await engagement(db, actor, engagement_id, active=True, lock=False)
    return [
        {
            "application_id": a.id,
            "creator_id": a.creator_id,
            "product_id": a.product_id,
            "shortlisted": a.shortlisted_by == row.id,
        }
        for a in await db.scalars(candidates(row))
    ]


@router.post("/{engagement_id}/shortlist/{application_id}")
async def shortlist(engagement_id: UUID, application_id: UUID, actor: Agency, db: DB):
    row = await engagement(db, actor, engagement_id, active=True)
    entry = await db.scalar(
        candidates(row).where(Application.id == application_id).with_for_update(of=Application)
    )
    if not entry:
        raise HTTPException(404, "Application unavailable")
    if entry.shortlisted_by not in (None, row.id):
        raise HTTPException(409, "Already shortlisted by a partner")
    entry.shortlisted_by = row.id
    await db.commit()
    return {"application_id": entry.id, "creator_id": entry.creator_id, "shortlisted": True}


@router.post("/{engagement_id}/disputes", status_code=201)
async def dispute(engagement_id: UUID, body: Note, actor: Seller, db: DB):
    row = await engagement(db, actor, engagement_id)
    entry = {
        "by": str(actor.user.id),
        "at": datetime.now(UTC).isoformat(),
        "description": body.description,
    }
    row.dispute_logs_json = [*row.dispute_logs_json, entry]
    await db.commit()
    return entry


@router.post("/{engagement_id}/commissions", status_code=201)
async def commission(engagement_id: UUID, body: Commission, actor: Brand, db: DB):
    row = await engagement(db, actor, engagement_id, active=True)
    if any(line["reference"] == body.reference for line in row.commission_logs_json):
        raise HTTPException(409, "Commission reference already recorded")
    fee = (body.eligible_amount_inr * row.commission_rate_pct / 100).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    entry = {
        "by": str(actor.user.id),
        "at": datetime.now(UTC).isoformat(),
        "commission_inr": str(fee),
        **body.model_dump(mode="json"),
    }
    row.commission_logs_json = [*row.commission_logs_json, entry]
    audit(db, actor.user.id, "commission.recorded", "agency_engagement", row.id)
    await db.commit()
    return entry
