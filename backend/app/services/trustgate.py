"""Evidence screening, human decisions, and a deliberately narrow public disclosure."""

import base64
import binascii
import hashlib
import re
from collections import Counter
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import and_, func, select

from backend.app.core.security import encrypt_field
from backend.app.models import AgencyProfile, Role, TeamInvite
from backend.app.models.trustgate import (
    AgencyEngagement,
    CheckStatus,
    CheckType,
    CreatorTruthReview,
    DocumentType,
    Product,
    ProductEvidenceDocument,
    ProductIssue,
    ProductStatus,
    TrustAttachment,
    TrustEvent,
    TrustGateCheck,
)
from backend.app.services.authentication.accounts import audit

APPROVED = ProductStatus.VERIFIED_WITH_LIMITATIONS
REQUIRED = {
    CheckType.BRAND_IDENTITY: {DocumentType.BUSINESS_ID},
    CheckType.PRODUCT_DOCS: {DocumentType.PRODUCT_DOC, DocumentType.SPEC_SHEET},
    CheckType.CERTIFICATION: {DocumentType.CERTIFICATION},
    CheckType.INDEPENDENT_TESTING: {DocumentType.LAB_REPORT},
    CheckType.CLAIM_EVIDENCE: {
        DocumentType.PRODUCT_DOC,
        DocumentType.SPEC_SHEET,
        DocumentType.CERTIFICATION,
        DocumentType.LAB_REPORT,
    },
}


def current(p):
    if p.status == APPROVED and (not p.review_due_at or p.review_due_at <= datetime.now(UTC)):
        return ProductStatus.EXPIRED
    return p.status


def listed():
    return and_(
        Product.status == APPROVED,
        Product.review_due_at > func.now(),
        Product.verified_at <= func.now(),
        Product.reviewer_id.is_not(None),
    )


async def product(db, product_id, *, lock=False, market=False):
    query = select(Product).where(Product.id == product_id)
    p = await db.scalar(query.with_for_update() if lock else query)
    if not p or (market and current(p) != APPROVED):
        raise HTTPException(404, "Product unavailable")
    return p


async def partner(db, user, brand_id, campaign_id, *, lock=True):
    if user.role == Role.BRAND and user.id == brand_id:
        return None
    if user.role == Role.AGENCY:
        q = select(AgencyEngagement).where(
            AgencyEngagement.agency_id == user.id,
            AgencyEngagement.brand_id == brand_id,
            AgencyEngagement.campaign_id == campaign_id,
            AgencyEngagement.status == "ACTIVE",
        )
        active = await db.scalar(q.with_for_update() if lock else q)
        if active:
            return active
    raise HTTPException(403, "Requires campaign authorization from the brand")


def analyze(p, docs, reviews, issues, spec_lines=()):
    """Transparent text screening only. No external reputation or lab access."""
    kinds = {doc.doc_type for doc in docs}

    def tokens(s):
        return set(re.findall(r"\d+(?:\.\d+)?|[^\W\d_]+", s.casefold()))

    spec = [tokens(f"{k} {v}") for k, v in p.specifications_json.items()]
    spec.extend(tokens(line) for line in spec_lines)
    unmatched = [
        str(i)
        for i, c in enumerate(p.advertised_claims_json, 1)
        if not tokens(c) or not any(tokens(c) <= line for line in spec)
    ]
    repeated = sum(
        n - 1
        for n in Counter(
            (r.strengths.casefold(), r.weaknesses.casefold()) for r in reviews
        ).values()
    )
    reports = sum(not r.works_as_claimed or not r.matches_specs for r in reviews)
    summary = {
        CheckType.BRAND_IDENTITY: "Check the business identity and seller manually.",
        CheckType.PRODUCT_DOCS: "Compare uploaded documents with the submitted specifications.",
        CheckType.CLAIM_EVIDENCE: (
            "No matching spec text for claim numbers " + ", ".join(unmatched)
            if unmatched
            else "Text overlap cannot establish claim accuracy."
        ),
        CheckType.CERTIFICATION: "Validate issuer, scope and validity manually.",
        CheckType.REVIEW_PATTERN: (
            f"{len(reviews)} unpaid reviews, {repeated} repeated texts, "
            f"{reports} reported mismatches and {issues} issue reports. Review any anomalies."
        ),
        CheckType.PUBLIC_REPUTATION: "No external reputation search performed.",
        CheckType.INDEPENDENT_TESTING: "No physical test performed by this assistant.",
    }
    for kind, accepted in REQUIRED.items():
        if not kinds & accepted:
            missing = " or ".join(sorted(accepted))
            summary[kind] = f"Missing {missing}. " + summary[kind]
    return summary


async def evidence(db, p):
    return list(
        await db.scalars(
            select(ProductEvidenceDocument).where(ProductEvidenceDocument.product_id == p.id)
        )
    )


async def checks(db, p):
    return {
        r.check_type: r
        for r in await db.scalars(select(TrustGateCheck).where(TrustGateCheck.product_id == p.id))
    }


async def screen(db, p):
    docs = await evidence(db, p)
    reviews = list(
        await db.scalars(select(CreatorTruthReview).where(CreatorTruthReview.product_id == p.id))
    )
    issues = await db.scalar(
        select(func.count()).select_from(ProductIssue).where(ProductIssue.product_id == p.id)
    )
    summaries = analyze(p, docs, reviews, issues)
    # Claim comparisons are frozen at upload. Only review observations change.
    claim = await db.get(TrustGateCheck, (p.id, CheckType.CLAIM_EVIDENCE))
    summaries[CheckType.CLAIM_EVIDENCE] = claim.ai_analysis_summary
    return summaries


def record(db, user, p, action, **details):
    audit(db, user.id, action, "product", p.id)
    db.add(
        TrustEvent(
            product_id=p.id,
            actor_id=user.id,
            action=action,
            details={**details, "actor_role": user.role.value},
            created_at=datetime.now(UTC),
        )
    )


def decode_upload(encoded, hashes):
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(422, "Invalid evidence encoding") from None
    digest = hashlib.sha256(data).hexdigest()
    if not data or len(data) > 2 * 1024 * 1024 or digest in hashes:
        raise HTTPException(422, "Empty, duplicate or oversized document")
    hashes.add(digest)
    return data, digest


def attachments(db, security, product_id, files, review_id=None):
    hashes = set()
    for encoded in files:
        data, digest = decode_upload(encoded, hashes)
        if review_id is None and not data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
            raise HTTPException(422, "Use PNG or JPEG product photos")
        key = uuid4()
        db.add(
            TrustAttachment(
                id=key,
                product_id=product_id,
                review_id=review_id,
                sha256_hash=digest,
                encrypted_file=encrypt_field(
                    encoded, security, context=f"attachment/{product_id}/{key}"
                ),
            )
        )


async def submit(db, user, body, security):
    brand_id = body.brand_id or user.id
    campaign_id = body.campaign_id or str(uuid4())
    if user.role == Role.ADMIN:
        from backend.app.models import BrandProfile

        if not body.brand_id or not await db.get(BrandProfile, brand_id):
            raise HTTPException(422, "Supply the owning brand")
    else:
        await partner(db, user, brand_id, campaign_id)
    p = Product(
        brand_id=brand_id,
        submitted_by_user_id=user.id,
        campaign_id=campaign_id,
        status=ProductStatus.SUBMITTED,
        application_deadline=body.application_deadline,
        **body.model_dump(
            mode="json",
            exclude={
                "evidence_documents",
                "product_photos",
                "brand_id",
                "campaign_id",
                "application_deadline",
            },
        ),
    )
    db.add(p)
    await db.flush()
    attachments(db, security, p.id, body.product_photos)
    docs, spec_lines, unreadable = store_documents(db, user, p, body.evidence_documents, security)
    results = analyze(p, docs, [], 0, spec_lines)
    if unreadable:
        results[CheckType.CLAIM_EVIDENCE] += " Some spec sheets require manual reading."
    for kind, summary in results.items():
        db.add(
            TrustGateCheck(
                product_id=p.id,
                check_type=kind,
                ai_analysis_summary=summary,
                status=CheckStatus.NOT_STARTED,
            )
        )
    p.status = ProductStatus.AI_PRECHECKED
    record(db, user, p, "trustgate.submitted")
    await db.commit()
    return {
        "id": p.id,
        "campaign_id": campaign_id,
        "status": p.status,
        "evidence_documents": [doc_ref(d) for d in docs],
    }


def store_documents(db, user, p, items, security, existing=()):
    docs = []
    hashes = {d.sha256_hash for d in existing}
    spec_lines = []
    unreadable = False
    for item in items:
        data, digest = decode_upload(item.content_base64, hashes)
        if item.doc_type == DocumentType.SPEC_SHEET:
            # Treat uploads as inert data. Never execute documents or follow links.
            try:
                text = data.decode("utf-8-sig")
                lines = text.splitlines()
                if (
                    "\x00" in text
                    or text.startswith("%PDF")
                    or len(lines) > 1000
                    or any(len(line) > 1000 for line in lines)
                ):
                    unreadable = True
                else:
                    spec_lines.extend(lines)
            except UnicodeDecodeError:
                unreadable = True
        key = f"trustgate/{p.id}/{uuid4()}"
        doc = ProductEvidenceDocument(
            product_id=p.id,
            doc_type=item.doc_type,
            storage_key=key,
            uploaded_by=user.id,
            sha256_hash=digest,
            encrypted_file=encrypt_field(item.content_base64, security, context=key),
        )
        docs.append(doc)
        db.add(doc)
    return docs, spec_lines, unreadable


def doc_ref(doc):
    return {"id": doc.id, "doc_type": doc.doc_type, "sha256_hash": doc.sha256_hash}


CONFLICT = "Conflict of interest: cannot verify your own organization's product."


async def internal_reviewer(db, user):
    if not user.is_active:
        return False
    if user.role == Role.ADMIN:
        return True
    if user.role == Role.AGENCY:
        profile = await db.get(AgencyProfile, user.id)
        return profile is not None and profile.provisioned_at is not None
    return False


async def review_conflict(db, user, p):
    # Brand profiles share the owning user's ID. Accepted team membership also
    # links a staff account to an organization, unlike a client engagement.
    if user.id in (p.submitted_by_user_id, p.brand_id):
        return True
    team = select(TeamInvite.id).where(
        TeamInvite.owner_id == p.brand_id, TeamInvite.member_id == user.id, TeamInvite.accepted
    )
    uploaded = select(ProductEvidenceDocument.id).where(
        ProductEvidenceDocument.product_id == p.id, ProductEvidenceDocument.uploaded_by == user.id
    )
    return await db.scalar(select(team.exists() | uploaded.exists()))


async def require_reviewer(db, user, p, latest=None):
    if not await internal_reviewer(db, user):
        raise HTTPException(403, "Internal reviewer required")
    if await review_conflict(db, user, p):
        raise HTTPException(403, CONFLICT)
    if latest is not None:
        version = await db.scalar(
            select(TrustEvent.id)
            .where(TrustEvent.product_id == p.id)
            .order_by(TrustEvent.created_at.desc(), TrustEvent.id)
            .limit(1)
        )
        if version != latest:
            raise HTTPException(409, "Review changed. Reload the dossier before saving.")


async def review(db, user, p, kind, body, *, request_info=False, latest=None):
    await require_reviewer(db, user, p, latest)
    docs = {d.id: d.doc_type for d in await evidence(db, p)}
    refs = set(body.evidence_refs_json)
    if refs - docs.keys():
        raise HTTPException(422, "Evidence does not belong to this product")
    verified = body.status == CheckStatus.VERIFIED
    if verified and not ({docs[ref] for ref in refs} & REQUIRED.get(kind, set(DocumentType))):
        raise HTTPException(422, "Provide applicable product evidence")
    claims = set(body.verified_claims)
    if claims and (
        not verified or kind != CheckType.CLAIM_EVIDENCE or claims - set(p.advertised_claims_json)
    ):
        raise HTTPException(422, "Only advertised claims with verified evidence are eligible")
    if verified and kind == CheckType.CLAIM_EVIDENCE and not claims:
        raise HTTPException(422, "Specify which advertised claims are supported")
    row = (await checks(db, p))[kind]
    row.status = body.status
    row.reviewer_notes = body.reviewer_notes
    row.evidence_refs_json = sorted(map(str, refs))
    row.verified_claims_json = sorted(claims)
    row.human_reviewer_id = user.id
    row.updated_at = datetime.now(UTC)
    row.ai_analysis_summary = (await screen(db, p))[kind]
    # Reopening a decision immediately removes the product from discovery.
    p.status = ProductStatus.HUMAN_REVIEW
    p.verified_at = p.review_due_at = p.reviewer_id = p.decision_notes = None
    if request_info:
        record(db, user, p, "information.requested", check_type=kind, message=body.reviewer_notes)
    else:
        record(db, user, p, f"check.{kind}.{body.status}", **body.model_dump(mode="json"))
    await db.commit()
    return {"check_type": kind, "status": row.status, "product_status": p.status}


async def decide(db, user, p, body, *, latest=None):
    await require_reviewer(db, user, p, latest)
    now = datetime.now(UTC)
    if body.decision == APPROVED:
        records = await checks(db, p)
        if (
            p.status != ProductStatus.HUMAN_REVIEW
            or any(
                records[k].status != CheckStatus.VERIFIED
                for k in (CheckType.BRAND_IDENTITY, CheckType.PRODUCT_DOCS)
            )
            or any(
                r.status in {CheckStatus.FAILED, CheckStatus.IN_REVIEW} for r in records.values()
            )
        ):
            raise HTTPException(
                409, "Verify identity and product documents and resolve open failures"
            )
        if not body.review_due_at or body.review_due_at <= now:
            raise HTTPException(422, "A future review deadline is required")
        p.verified_at = now
        p.review_due_at = body.review_due_at
    else:
        p.verified_at = p.review_due_at = None
    p.status = ProductStatus(body.decision)
    p.reviewer_id = user.id
    p.decision_notes = body.reviewer_notes
    record(db, user, p, f"trustgate.{p.status}", **body.model_dump(mode="json"))
    await db.commit()
    return {"product_id": p.id, "status": p.status, "review_due_at": p.review_due_at}


async def passport(db, p):
    rows = await checks(db, p)
    status = current(p)
    verified = rows[CheckType.CLAIM_EVIDENCE]
    supported = (
        verified.verified_claims_json
        if status == APPROVED and verified.status == CheckStatus.VERIFIED
        else []
    )
    limits = [
        "Verification covers only the listed checks and cited evidence. "
        "It does not guarantee safety, quality or results."
    ]
    if status != APPROVED:
        limits.append("This product has no current approval for promotion.")
    if rows[CheckType.INDEPENDENT_TESTING].status != CheckStatus.VERIFIED:
        limits.append("Independent laboratory testing has not been verified.")
    if rows[CheckType.CERTIFICATION].status != CheckStatus.VERIFIED:
        limits.append("Certification has not been verified.")
    return {
        "product_id": p.id,
        "name": p.name,
        "category": p.category,
        "references": [
            {"id": d.id, "doc_type": d.doc_type}
            for d in await evidence(db, p)
            if any(str(d.id) in r.evidence_refs_json for r in rows.values())
        ],
        "status": status,
        "checks": [
            {"check_type": k, "status": rows[k].status, "evidence_refs": rows[k].evidence_refs_json}
            for k in CheckType
        ],
        "verified_claims": [
            {"claim": s, "evidence_refs": verified.evidence_refs_json} for s in supported
        ],
        "unverified_claims": [s for s in p.advertised_claims_json if s not in supported],
        "verification_limitations": limits,
        "verified_at": p.verified_at,
        "review_due_at": p.review_due_at,
    }
