import base64
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import undefer

from backend.app.api.v1.overview import product_scope
from backend.app.core.permissions import Current, Principal, require_roles
from backend.app.core.screens import screen
from backend.app.core.security import decrypt_field
from backend.app.database import DB
from backend.app.models import Role
from backend.app.models.trustgate import (
    CheckStatus,
    CheckType,
    CreatorTruthReview,
    Product,
    ProductEvidenceDocument,
    ProductIssue,
    ProductStatus,
    TrustAttachment,
    TrustEvent,
)
from backend.app.schemas.trustgate import (
    Decision,
    InformationRequest,
    ReviewCheck,
    Submission,
    Supplement,
)
from backend.app.services import trustgate as service
from backend.app.services.authentication.accounts import audit

Reviewer = Annotated[Principal, Depends(require_roles([Role.ADMIN, Role.AGENCY]))]
Seller = Annotated[Principal, Depends(require_roles([Role.BRAND, Role.AGENCY]))]
Limit = Annotated[int, Query(ge=1, le=100)]
router = APIRouter(tags=["TrustGate"])


@router.post("/products", status_code=201, dependencies=[screen(15)])
async def submit_product(body: Submission, actor: Current, db: DB, request: Request):
    return await service.submit(db, actor.user, body, request.state.security)


@router.get("/products/{product_id}/trust-passport")
async def passport(product_id: UUID, db: DB):
    # Keep the product and its checks consistent during a concurrent human decision.
    p = await db.scalar(select(Product).where(Product.id == product_id).with_for_update(read=True))
    if not p:
        raise HTTPException(404, "Product unavailable")
    return await service.passport(db, p)


@router.get("/trustgate", dependencies=[screen(16)])
async def queue(actor: Current, db: DB, limit: Limit = 50, offset: Annotated[int, Query(ge=0)] = 0):
    query = select(Product)
    if not await service.internal_reviewer(db, actor.user):
        query = query.where(product_scope(actor.user))
    products = await db.scalars(
        query.order_by(Product.created_at.desc(), Product.id).offset(offset).limit(limit)
    )
    return [{"product_id": p.id, "name": p.name, "status": service.current(p)} for p in products]


@router.get("/trustgate/{product_id}", dependencies=[screen(16)])
async def dossier(product_id: UUID, actor: Current, db: DB):
    p = await service.product(db, product_id)
    reviewer = await service.internal_reviewer(db, actor.user)
    if not reviewer:
        await service.partner(db, actor.user, p.brand_id, p.campaign_id, lock=False)
    conflict = reviewer and await service.review_conflict(db, actor.user, p)
    can_review = reviewer and not conflict
    events = await db.scalars(
        select(TrustEvent)
        .where(TrustEvent.product_id == p.id)
        .order_by(TrustEvent.created_at.desc(), TrustEvent.id)
    )
    history = [
        {
            "id": e.id,
            "action": e.action,
            "created_at": e.created_at,
            "details": {k: v for k, v in e.details.items() if k != "actor_role"}
            if can_review or e.action.startswith("information.")
            else {},
            **(
                {"actor_id": e.actor_id, "actor_role": e.details.get("actor_role")}
                if can_review
                else {}
            ),
        }
        for e in events
    ]
    if not can_review:
        return {
            "can_review": False,
            "review_conflict": conflict,
            **await service.passport(db, p),
            "history": history,
            "document_types": [doc.doc_type for doc in await service.evidence(db, p)],
        }
    rows = await service.checks(db, p)
    summaries = await service.screen(db, p)
    issues = await db.scalars(select(ProductIssue).where(ProductIssue.product_id == p.id))
    reviews = await db.scalars(
        select(CreatorTruthReview).where(
            CreatorTruthReview.product_id == p.id, CreatorTruthReview.is_paid_promotion.is_(False)
        )
    )
    return {
        "can_review": True,
        "product": p,
        "status": service.current(p),
        "history": history,
        "attachments": [
            {"id": a.id, "review_id": a.review_id, "sha256_hash": a.sha256_hash}
            for a in await db.scalars(
                select(TrustAttachment).where(TrustAttachment.product_id == p.id)
            )
        ],
        "evidence_documents": [service.doc_ref(d) for d in await service.evidence(db, p)],
        "checks": [
            {
                "check_type": k,
                "status": r.status,
                "ai_analysis_summary": summaries[k],
                "human_reviewer_id": r.human_reviewer_id,
                "reviewer_notes": r.reviewer_notes,
                "evidence_refs": r.evidence_refs_json,
                "verified_claims": r.verified_claims_json,
            }
            for k in CheckType
            for r in [rows[k]]
        ],
        "issues": list(issues),
        "unpaid_review_evidence": [
            {"review_id": r.id, "urls": r.supporting_evidence_urls} for r in reviews
        ],
    }


@router.post("/trustgate/{product_id}/requests")
async def request_info(
    product_id: UUID, body: InformationRequest, actor: Reviewer, db: DB, latest: UUID | None = None
):
    p = await service.product(db, product_id, lock=True)
    check = ReviewCheck(status=CheckStatus.IN_REVIEW, reviewer_notes=body.message)
    return await service.review(
        db, actor.user, p, body.check_type, check, request_info=True, latest=latest
    )


@router.post("/products/{product_id}/supplements", dependencies=[screen(15)])
async def supplement(product_id: UUID, body: Supplement, actor: Seller, db: DB, request: Request):
    p = await service.product(db, product_id, lock=True)
    await service.partner(db, actor.user, p.brand_id, p.campaign_id)
    event = await db.get(TrustEvent, body.request_id)
    if not event or event.product_id != p.id or event.action != "information.requested":
        raise HTTPException(404, "Unknown information request")
    kind = event.details["check_type"]
    check = (await service.checks(db, p))[kind]
    # The product lock serializes replies and reviewer changes.
    newer = await db.scalar(
        select(TrustEvent.id).where(
            TrustEvent.product_id == p.id,
            TrustEvent.created_at > event.created_at,
            (TrustEvent.details["check_type"].astext == kind)
            | TrustEvent.action.like(f"check.{kind}.%"),
        )
    )
    if newer or p.status != ProductStatus.HUMAN_REVIEW or check.status != CheckStatus.IN_REVIEW:
        raise HTTPException(409, "Request no longer open")
    docs, _, _ = service.store_documents(
        db,
        actor.user,
        p,
        body.evidence_documents,
        request.state.security,
        await service.evidence(db, p),
    )
    service.record(
        db,
        actor.user,
        p,
        "information.received",
        check_type=kind,
        message=body.message,
        request_id=str(event.id),
        evidence_refs_json=[str(d.id) for d in docs],
    )
    await db.commit()
    return {"status": "RECEIVED"}


@router.get("/trustgate/{product_id}/attachments/{attachment_id}")
async def attachment(
    product_id: UUID, attachment_id: UUID, actor: Reviewer, db: DB, request: Request
):
    await service.require_reviewer(db, actor.user, await service.product(db, product_id))
    row = await db.scalar(
        select(TrustAttachment)
        .where(TrustAttachment.product_id == product_id, TrustAttachment.id == attachment_id)
        .options(undefer(TrustAttachment.encrypted_file))
    )
    if not row:
        raise HTTPException(404, "Unknown attachment")
    encoded = decrypt_field(
        row.encrypted_file,
        request.state.security,
        context=f"attachment/{product_id}/{attachment_id}",
    )
    audit(db, actor.user.id, "trustgate.download", "attachment", row.id)
    await db.commit()
    return file_response(row.id, encoded)


@router.get("/trustgate/{product_id}/evidence/{document_id}")
async def download(product_id: UUID, document_id: UUID, actor: Reviewer, db: DB, request: Request):
    await service.require_reviewer(db, actor.user, await service.product(db, product_id))
    doc = await db.scalar(
        select(ProductEvidenceDocument)
        .where(
            ProductEvidenceDocument.id == document_id,
            ProductEvidenceDocument.product_id == product_id,
        )
        .options(undefer(ProductEvidenceDocument.encrypted_file))
    )
    if not doc:
        raise HTTPException(404, "Unknown document")
    encoded = decrypt_field(doc.encrypted_file, request.state.security, context=doc.storage_key)
    audit(db, actor.user.id, "trustgate.download", "document", doc.id)
    await db.commit()
    return file_response(doc.id, encoded)


def file_response(file_id, encoded):
    return Response(
        base64.b64decode(encoded),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{file_id}.bin"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch("/trustgate/{product_id}/checks/{check_type}")
async def update_check(
    product_id: UUID,
    check_type: CheckType,
    body: ReviewCheck,
    actor: Reviewer,
    db: DB,
    latest: UUID | None = None,
):
    p = await service.product(db, product_id, lock=True)
    return await service.review(db, actor.user, p, check_type, body, latest=latest)


@router.post("/trustgate/{product_id}/decision")
async def decide(
    product_id: UUID, body: Decision, actor: Reviewer, db: DB, latest: UUID | None = None
):
    p = await service.product(db, product_id, lock=True)
    return await service.decide(db, actor.user, p, body, latest=latest)
