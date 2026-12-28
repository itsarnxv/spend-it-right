"""Creator workflows have no write path to paid posts or planner approvals."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import case, exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert

from backend.app.api.v1.trustgate import Limit, Seller
from backend.app.core.permissions import Current, Principal, require_roles
from backend.app.core.screens import screen
from backend.app.database import DB
from backend.app.models import BrandProfile, CreatorProfile, Role
from backend.app.models.campaigns import Campaign, CampaignAllocation, CampaignDeliverable
from backend.app.models.trustgate import (
    AgencyEngagement,
    Application,
    CreatorTruthReview,
    OpportunityDecline,
    Product,
    ProductIssue,
    SampleShipment,
    ShipmentStatus,
)
from backend.app.schemas.trustgate import Dispatch, Note, TruthReview
from backend.app.services.authentication.accounts import audit
from backend.app.services.trustgate import attachments, listed, partner, product
from backend.app.services.workspace_scope import campaign_scope

router = APIRouter(tags=["Creator marketplace"])
creator = Annotated[Principal, Depends(require_roles([Role.INFLUENCER]))]


@router.get("/marketplace/opportunities", dependencies=[screen(14)])
async def opportunities(
    actor: Current, db: DB, limit: Limit = 50, offset: Annotated[int, Query(ge=0)] = 0
):
    def mine(table):
        return exists().where(table.product_id == Product.id, table.creator_id == actor.user.id)

    rows = await db.execute(
        select(Product, BrandProfile.company, mine(Application), mine(SampleShipment))
        .join(BrandProfile, BrandProfile.id == Product.brand_id)
        .where(
            listed(),
            ~mine(OpportunityDecline),
            or_(Product.application_deadline.is_(None), Product.application_deadline > func.now()),
        )
        .order_by(Product.verified_at.desc(), Product.id)
        .offset(offset)
        .limit(limit)
    )
    return [
        {
            "product_id": p.id,
            "campaign_id": p.campaign_id,
            "name": p.name,
            "brand": company,
            "image_url": p.image_url,
            "compensation": p.compensation,
            "deliverables": p.deliverables,
            "eligibility": p.eligibility,
            "application_deadline": p.application_deadline,
            "applied": applied,
            "sample_requested": requested,
            "category": p.category,
            "description": p.description,
            "sample_available": p.sample_available,
            "status": p.status,
            "review_due_at": p.review_due_at,
            "passport_url": f"/products/{p.id}/trust-passport",
        }
        for p, company, applied, requested in rows
    ]


async def available(db, product_id, creator_id):
    p = await product(db, product_id, market=True, lock=True)
    if p.application_deadline and p.application_deadline <= datetime.now(UTC):
        raise HTTPException(409, "Application window closed")
    if await db.get(OpportunityDecline, (p.id, creator_id)):
        raise HTTPException(409, "Opportunity declined")
    return p


@router.post("/marketplace/opportunities/{product_id}/decline")
async def decline(product_id: UUID, actor: creator, db: DB):
    uid = actor.user.id
    await product(db, product_id, market=True, lock=True)
    for table in (Application, SampleShipment):
        if await db.scalar(
            select(table.id).where(table.product_id == product_id, table.creator_id == uid)
        ):
            raise HTTPException(409, "An application or sample is already in progress")
    await db.execute(
        insert(OpportunityDecline)
        .values(product_id=product_id, creator_id=uid)
        .on_conflict_do_nothing()
    )
    await db.commit()
    return {"status": "DECLINED"}


@router.post("/marketplace/opportunities/{product_id}/apply", status_code=201)
async def apply(product_id: UUID, actor: creator, db: DB):
    p = await available(db, product_id, actor.user.id)
    if await db.scalar(
        select(Application.id).where(
            Application.product_id == p.id, Application.creator_id == actor.user.id
        )
    ):
        raise HTTPException(409, "Already applied")
    row = Application(product_id=p.id, creator_id=actor.user.id)
    db.add(row)
    await db.commit()
    return {"application_id": row.id, "campaign_id": p.campaign_id}


@router.post("/marketplace/opportunities/{product_id}/samples", status_code=201)
async def request_sample(product_id: UUID, actor: creator, db: DB):
    p = await available(db, product_id, actor.user.id)
    if not p.sample_available:
        raise HTTPException(409, "Samples unavailable")
    if await db.scalar(
        select(SampleShipment.id).where(
            SampleShipment.product_id == p.id, SampleShipment.creator_id == actor.user.id
        )
    ):
        raise HTTPException(409, "Sample already requested")
    row = SampleShipment(
        product_id=p.id,
        campaign_id=p.campaign_id,
        creator_id=actor.user.id,
        status=ShipmentStatus.REQUESTED,
    )
    db.add(row)
    await db.commit()
    return row


@router.get("/marketplace/samples")
async def samples(
    actor: Current,
    db: DB,
):
    user = actor.user
    name = case((CreatorProfile.visibility == "PUBLIC", CreatorProfile.display_name))
    q = (
        select(SampleShipment, Product.name, name)
        .join_from(SampleShipment, Product, Product.id == SampleShipment.product_id)
        .join_from(SampleShipment, CreatorProfile, CreatorProfile.id == SampleShipment.creator_id)
    )
    if user.role == Role.INFLUENCER:
        q = q.where(SampleShipment.creator_id == user.id)
    elif user.role == Role.BRAND:
        q = q.where(Product.brand_id == user.id)
    elif user.role == Role.AGENCY:
        q = q.join(AgencyEngagement, AgencyEngagement.brand_id == Product.brand_id).where(
            AgencyEngagement.campaign_id == Product.campaign_id,
            AgencyEngagement.agency_id == user.id,
            AgencyEngagement.status == "ACTIVE",
            or_(
                SampleShipment.partner_agency_id.is_(None),
                SampleShipment.partner_agency_id == user.id,
            ),
        )
    return [
        {
            **{c.name: getattr(row, c.name) for c in SampleShipment.__table__.columns},
            "product_name": name,
            "creator_name": creator_name,
        }
        for row, name, creator_name in await db.execute(
            q.order_by(Product.created_at.desc(), SampleShipment.id)
        )
    ]


@router.get("/marketplace/paid-posts", dependencies=[screen(18)])
async def paid_posts(actor: Current, db: DB, product_id: UUID):
    d, a = CampaignDeliverable, CampaignAllocation
    visible = select(Campaign.id).where(
        Campaign.product_id == product_id, campaign_scope(actor.user)
    )
    query = (
        select(d.id, d.published_post_url, d.published_at, a.platform)
        .join(a, a.id == d.allocation_id)
        .where(
            a.campaign_id.in_(visible),
            d.status.in_(["PUBLISHED", "VERIFIED"]),
            d.ad_disclosure_verified,
        )
        .order_by(d.published_at.desc(), d.id)
    )
    if actor.user.role == Role.INFLUENCER:
        query = query.where(d.creator_id == actor.user.id)
    return (await db.execute(query)).mappings().all()


async def shipment(db, shipment_id, owner=None):
    q = select(SampleShipment).where(SampleShipment.id == shipment_id)
    if owner:
        q = q.where(SampleShipment.creator_id == owner)
    row = await db.scalar(q.with_for_update())
    if not row:
        raise HTTPException(404, "Shipment unavailable")
    return row


@router.patch("/agency/samples/{shipment_id}", tags=["Campaign partners"])
async def dispatch(shipment_id: UUID, body: Dispatch, actor: Seller, db: DB):
    row = await shipment(db, shipment_id)
    p = await product(db, row.product_id, lock=True, market=True)
    engagement = await partner(db, actor.user, p.brand_id, p.campaign_id)
    if engagement:
        if row.partner_agency_id not in (None, actor.user.id):
            raise HTTPException(403, "Another partner coordinates this sample")
        row.partner_agency_id = actor.user.id
    if (row.status, body.status) not in {("REQUESTED", "APPROVED"), ("APPROVED", "SHIPPED")}:
        raise HTTPException(409, "Invalid shipment transition")
    row.status = ShipmentStatus(body.status)
    row.tracking_number = body.tracking_number
    if body.testing_instructions:
        row.testing_instructions = body.testing_instructions
    audit(db, actor.user.id, f"sample.{row.status}", "shipment", row.id)
    await db.commit()
    return row


@router.post("/marketplace/samples/{shipment_id}/receive")
async def confirm_receipt(shipment_id: UUID, actor: creator, db: DB):
    row = await shipment(db, shipment_id, actor.user.id)
    if row.status != ShipmentStatus.SHIPPED:
        raise HTTPException(409, "Only a shipped sample can be received")
    row.status = ShipmentStatus.RECEIVED
    audit(db, actor.user.id, "sample.received", "shipment", row.id)
    await db.commit()
    return row


@router.post(
    "/marketplace/products/{product_id}/truth-reviews",
    status_code=201,
    tags=["Unpaid Creator Truth Reviews"],
)
async def truth_review(
    product_id: UUID, body: TruthReview, actor: creator, db: DB, request: Request
):
    row = await shipment(db, body.sample_shipment_id, actor.user.id)
    if row.product_id != product_id or row.status != ShipmentStatus.RECEIVED:
        raise HTTPException(
            409, "Confirm receipt of this product first. Only one review per sample."
        )
    review = CreatorTruthReview(
        product_id=product_id,
        creator_id=actor.user.id,
        **body.model_dump(exclude={"supporting_evidence_urls", "evidence_files"}),
        supporting_evidence_urls=[str(url) for url in body.supporting_evidence_urls],
    )
    db.add(review)
    await db.flush()
    attachments(db, request.state.security, product_id, body.evidence_files, review.id)
    row.status = ShipmentStatus.TESTED
    await db.commit()
    return {"id": review.id, "is_paid_promotion": False, "sample_status": row.status}


@router.get("/products/{product_id}/truth-reviews", tags=["Unpaid Creator Truth Reviews"])
async def reviews(
    product_id: UUID, db: DB, limit: Limit = 50, offset: Annotated[int, Query(ge=0)] = 0
):
    await product(db, product_id)
    r = CreatorTruthReview
    # Deliberately exclude creator identity, external evidence links and shipment metadata.
    query = (
        select(
            r.id,
            r.strengths,
            r.weaknesses,
            r.matches_specs,
            r.works_as_claimed,
            r.would_recommend,
            r.is_paid_promotion,
            r.created_at,
        )
        .where(r.product_id == product_id, r.is_paid_promotion.is_(False))
        .order_by(r.created_at.desc(), r.id)
        .offset(offset)
        .limit(limit)
    )
    return [dict(row) for row in (await db.execute(query)).mappings()]


@router.post("/marketplace/products/{product_id}/issues", status_code=201)
async def report(product_id: UUID, body: Note, actor: creator, db: DB):
    await product(db, product_id)
    issue = ProductIssue(
        product_id=product_id, creator_id=actor.user.id, description=body.description
    )
    db.add(issue)
    await db.commit()
    return {"issue_id": issue.id}
