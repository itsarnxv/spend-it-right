from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import String, delete, or_, select
from sqlalchemy.dialects.postgresql import insert

from backend.app.api.v1.social import Creator
from backend.app.core.permissions import Current
from backend.app.database import DB
from backend.app.models import (
    BrandProfile,
    ConsentPermission,
    ConsentRequest,
    CreatorProfile,
    Role,
    Scope,
    User,
)
from backend.app.services.authentication.accounts import audit
from backend.app.services.creator_passport import passport

router = APIRouter(tags=["Creator passport and consent"])


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    grantee_org_id: UUID
    scope: Scope


@router.get("/creators/{creator_id}/passport")
async def get_passport(creator_id: UUID, actor: Current, db: DB):
    if actor.user.role == Role.INFLUENCER and actor.user.id != creator_id:
        raise HTTPException(403, "Only your own passport is available")
    return await passport(db, creator_id, actor.user)


@router.get("/privacy/consents")
async def consents(actor: Creator, db: DB):
    c = ConsentPermission
    rows = (
        select(
            c.id,
            c.creator_id,
            c.grantee_org_id,
            c.scope,
            c.granted_at,
            c.revoked_at,
            User.role,
            BrandProfile.company,
        )
        .join(User, User.id == c.grantee_org_id)
        .outerjoin(BrandProfile, BrandProfile.id == User.id)
        .where(c.creator_id == actor.user.id)
        .order_by(c.granted_at.desc())
    )
    return [dict(r) for r in (await db.execute(rows)).mappings()]


@router.get("/privacy/organizations")
async def organizations(actor: Creator, db: DB, q: str = Query(min_length=2, max_length=150)):
    rows = (
        select(User.id, User.role, BrandProfile.company)
        .outerjoin(BrandProfile, BrandProfile.id == User.id)
        .where(
            User.is_active,
            User.role.in_([Role.BRAND, Role.AGENCY]),
            or_(BrandProfile.company.icontains(q, autoescape=True), User.id.cast(String) == q),
        )
        .order_by(BrandProfile.company, User.id)
        .limit(20)
    )
    return [dict(r) for r in (await db.execute(rows)).mappings()]


@router.get("/privacy/requests")
async def requests(actor: Creator, db: DB):
    rows = (
        select(ConsentRequest.grantee_org_id, ConsentRequest.scope, BrandProfile.company, User.role)
        .join(User, User.id == ConsentRequest.grantee_org_id)
        .outerjoin(BrandProfile, BrandProfile.id == User.id)
        .where(ConsentRequest.creator_id == actor.user.id, User.is_active)
    )
    return [dict(r) for r in (await db.execute(rows)).mappings()]


@router.post("/creators/{creator_id}/consent-requests/{scope}", status_code=202)
async def request_consent(creator_id: UUID, scope: Scope, actor: Current, db: DB):
    if actor.user.role not in (Role.BRAND, Role.AGENCY):
        raise HTTPException(403, "Only organizations may request access")
    if not await db.scalar(
        select(CreatorProfile.id)
        .join(User, User.id == CreatorProfile.id)
        .where(
            CreatorProfile.id == creator_id, User.is_active, CreatorProfile.visibility == "PUBLIC"
        )
    ):
        raise HTTPException(404, "Creator unavailable")
    if await db.scalar(
        select(ConsentPermission.id).where(
            ConsentPermission.creator_id == creator_id,
            ConsentPermission.grantee_org_id == actor.user.id,
            ConsentPermission.scope == scope,
            ConsentPermission.revoked_at.is_(None),
        )
    ):
        return {"status": "GRANTED"}
    await db.execute(
        insert(ConsentRequest)
        .values(creator_id=creator_id, grantee_org_id=actor.user.id, scope=scope)
        .on_conflict_do_nothing()
    )
    await db.commit()
    return {"status": "REQUESTED"}


@router.post("/privacy/consents", status_code=201)
async def grant(body: Grant, actor: Creator, db: DB):
    org = await db.scalar(
        select(User.id).where(
            User.id == body.grantee_org_id, User.is_active, User.role.in_([Role.BRAND, Role.AGENCY])
        )
    )
    if not org:
        raise HTTPException(422, "Select an active brand or agency")
    existing = await db.scalar(
        select(ConsentPermission).where(
            ConsentPermission.creator_id == actor.user.id,
            ConsentPermission.scope == body.scope,
            ConsentPermission.grantee_org_id == org,
            ConsentPermission.revoked_at.is_(None),
        )
    )
    if existing:
        return existing
    item = ConsentPermission(creator_id=actor.user.id, grantee_org_id=org, scope=body.scope)
    await db.execute(
        delete(ConsentRequest).where(
            ConsentRequest.creator_id == actor.user.id,
            ConsentRequest.grantee_org_id == org,
            ConsentRequest.scope == body.scope,
        )
    )
    db.add(item)
    await db.flush()
    audit(db, actor.user.id, "consent.granted", "consent_permission", item.id)
    await db.commit()
    return item


@router.delete("/privacy/consents/{consent_id}", status_code=204)
async def revoke(consent_id: UUID, actor: Creator, db: DB):
    row = await db.scalar(
        select(ConsentPermission)
        .where(ConsentPermission.id == consent_id, ConsentPermission.creator_id == actor.user.id)
        .with_for_update()
    )
    if not row:
        raise HTTPException(404, "Consent unavailable")
    if row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
        audit(db, actor.user.id, "consent.revoked", "consent_permission", row.id)
        await db.commit()
