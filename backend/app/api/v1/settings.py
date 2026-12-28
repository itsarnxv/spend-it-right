"""Account controls. Never serialize a user ORM object or a provider token."""

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, SecretStr
from sqlalchemy import delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from backend.app.api.dependencies.auth import same_origin, throttle
from backend.app.api.v1.social import owned
from backend.app.config import IntelligenceSettings
from backend.app.core.permissions import Current, Principal, require_roles
from backend.app.core.security import decrypt_field, hash_password, valid_step, verify_password
from backend.app.database import DB
from backend.app.models import (
    ConsentPermission,
    CreatorProfile,
    GoogleIdentity,
    PasswordResetToken,
    Role,
    ServiceRequest,
    SocialAccount,
    TeamInvite,
    User,
    UserSession,
)
from backend.app.models.social import SocialSyncRun
from backend.app.schemas.auth import (
    Code,
    CreatorPatch,
    EmailInput,
    Label,
    SettingsPatch,
    Setup,
    StrictBody,
    UserView,
)
from backend.app.services.authentication.accounts import PROFILES, audit
from backend.app.services.authentication.sessions import revoke
from backend.app.services.social import summary

router = APIRouter(
    prefix="/settings", tags=["Settings"], dependencies=[Depends(same_origin), Depends(throttle)]
)
Organization = Annotated[Principal, Depends(require_roles([Role.BRAND, Role.AGENCY]))]


class Preferences(SettingsPatch):
    name: Label | None = None
    photo: str | None = Field(None, max_length=2048, pattern=r"^$|^https://[^/@\s]+(/[^\s]*)?$")
    phone: str | None = Field(None, pattern=r"^$|^\+?[0-9 ()-]{6,25}$")
    campaigns: bool | None = None
    applications: bool | None = None
    approvals: bool | None = None
    alerts: bool | None = None
    confidence: int | None = Field(None, ge=0, le=100)
    personalization: bool | None = None


class Credentials(Setup):
    code: Code | None = None


class Password(Credentials):
    action: Literal["PASSWORD"]
    new_password: SecretStr = Field(min_length=12, max_length=128)


class EmailChange(Credentials, EmailInput):
    action: Literal["EMAIL"]


class Close(Credentials):
    action: Literal["DELETE", "DEACTIVATE"]
    confirmation: str


class Ticket(StrictBody):
    kind: Literal["SUPPORT", "DELETION"]
    message: str = Field(min_length=1, max_length=2000, pattern=r"\S")


class Invite(EmailInput):
    access: Literal["VIEWER", "COORDINATOR"]


async def end_sessions(db, user, keep=None):
    for session in await db.scalars(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
    ):
        if session.id != keep:
            await revoke(db, session)
    await db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))


async def suspend(db, user):
    user.is_active = False
    await end_sessions(db, user)
    await db.execute(
        update(ConsentPermission)
        .where(
            or_(
                ConsentPermission.creator_id == user.id, ConsentPermission.grantee_org_id == user.id
            ),
            ConsentPermission.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )
    if user.role == Role.INFLUENCER:
        await db.execute(
            update(CreatorProfile).where(CreatorProfile.id == user.id).values(visibility="PRIVATE")
        )


@router.get("")
async def account(actor: Current, db: DB):
    u = actor.user
    profile = await db.get(PROFILES[u.role], u.id) if u.role in PROFILES else None
    me = UserView.model_validate(u)
    s = UserSession
    history = await db.execute(
        select(s.created_at, s.login_ip, s.user_agent, s.revoked_at)
        .where(s.user_id == u.id)
        .order_by(s.created_at.desc())
        .limit(50)
    )
    result = dict(
        account=me,
        profile=profile,
        preferences=u.preferences,
        review=u.identity_review.get("status"),
        sync=[],
        social=[],
        ad_library=IntelligenceSettings().ads_configured,
        history=[
            {**row, "login_ip": str(row.login_ip) if row.login_ip else None}
            for row in history.mappings()
        ],
        tickets=list(
            await db.scalars(
                select(ServiceRequest)
                .where(ServiceRequest.user_id == u.id)
                .order_by(ServiceRequest.created_at.desc())
            )
        ),
    )
    if profile:
        result["social"] = [
            summary(a) for a in await db.scalars(select(SocialAccount).where(owned(u)))
        ]
        r = SocialSyncRun
        q = (
            select(SocialAccount.platform, r.recorded_at, r.status, r.post_count, r.restriction)
            .join(SocialAccount)
            .where(owned(u))
            .order_by(r.recorded_at.desc())
            .limit(100)
        )
        result["sync"] = (await db.execute(q)).mappings().all()
    return result


@router.patch("", status_code=204)
async def preferences(body: Preferences, actor: Current, db: DB):
    u = actor.user
    if body.photo:
        try:
            CreatorPatch(photo_url=body.photo)
        except ValueError:
            raise HTTPException(422, "Use a valid HTTPS photo address") from None
    if body.language:
        u.language = body.language
    if body.timezone:
        u.timezone = body.timezone
    u.preferences = {
        **u.preferences,
        **body.model_dump(exclude_unset=True, exclude={"language", "timezone"}),
    }
    audit(db, u.id, "preferences.updated", "user", u.id)
    await db.commit()


@router.post("/security", status_code=204)
async def secure_change(
    body: Password | EmailChange | Close, actor: Current, db: DB, request: Request
):
    u = actor.user
    if not await run_in_threadpool(
        verify_password, body.password.get_secret_value(), u.password_hash
    ):
        raise HTTPException(403, "Check your current password")
    if u.totp_enabled:
        secret = decrypt_field(
            u.totp_secret_encrypted, request.state.security, context=f"totp:{u.id}"
        )
        step = valid_step(secret, body.code or "", u.totp_last_step)
        if step is None:
            raise HTTPException(403, "Enter a fresh authenticator code")
        u.totp_last_step = step
    audit(db, u.id, "account." + body.action.lower(), "user", u.id)
    try:
        if isinstance(body, Close):
            if body.confirmation != body.action:
                raise HTTPException(422, "Type the exact confirmation word")
            if u.role == Role.ADMIN and not await db.scalar(
                select(User.id)
                .where(User.role == Role.ADMIN, User.is_active, User.id != u.id)
                .with_for_update(skip_locked=True)
            ):
                raise HTTPException(409, "Another active admin is required")
            if body.action == "DELETE":
                if u.role != Role.ADMIN and await db.scalar(
                    select(SocialAccount.id).where(owned(u), SocialAccount.revoked_at.is_(None))
                ):
                    raise HTTPException(409, "Disconnect social accounts before deleting")
                await db.delete(u)
            else:
                await suspend(db, u)
        else:
            if isinstance(body, Password):
                u.password_hash = await run_in_threadpool(
                    hash_password, body.new_password.get_secret_value()
                )
            else:
                if u.email == body.email:
                    raise HTTPException(422, "Enter a different email")
                u.email = body.email
                u.is_email_verified = False
                u.identity_review = {}
                await db.execute(delete(GoogleIdentity).where(GoogleIdentity.user_id == u.id))
            await end_sessions(db, u, actor.session.id)
        await db.commit()
    except IntegrityError:
        raise HTTPException(
            409, "Email unavailable or linked records prevent deletion. Contact support."
        ) from None


@router.post("/requests", status_code=201)
async def ticket(body: Ticket, actor: Current, db: DB):
    row = ServiceRequest(user_id=actor.user.id, **body.model_dump())
    db.add(row)
    await db.flush()
    audit(db, actor.user.id, "request.opened", "service_request", row.id)
    await db.commit()
    return {"id": row.id}


@router.get("/team")
async def team(actor: Organization, db: DB):
    uid = actor.user.id
    t = TeamInvite
    q = (
        select(t.id, t.access, t.accepted, t.owner_id, User.email)
        .join(
            User,
            or_(
                (t.owner_id == uid) & (User.id == t.member_id),
                (t.member_id == uid) & (User.id == t.owner_id),
            ),
        )
        .where(User.is_active)
    )
    return (await db.execute(q)).mappings().all()


@router.post("/team", status_code=201)
async def invite(body: Invite, actor: Organization, db: DB):
    uid = actor.user.id
    member = await db.scalar(
        select(User.id).where(
            User.email == body.email,
            User.is_active,
            User.id != uid,
            User.role.in_([Role.BRAND, Role.AGENCY]),
        )
    )
    if not member:
        raise HTTPException(404, "Choose another existing brand or agency member")
    t = TeamInvite
    row = await db.scalar(
        select(t).where(t.owner_id == uid, t.member_id == member).with_for_update()
    )
    if not row:
        row = t(owner_id=uid, member_id=member)
        db.add(row)
    row.access = body.access
    row.accepted = False
    audit(db, uid, "team.invited", "user", member)
    await db.commit()
    return {"id": row.id}


@router.post("/team/{key}/accept", status_code=204)
async def accept(key: UUID, actor: Organization, db: DB):
    t = await db.get(TeamInvite, key, with_for_update=True)
    if not t or t.member_id != actor.user.id:
        raise HTTPException(403, "Invitation unavailable")
    t.accepted = True
    audit(db, actor.user.id, "team.accepted", "team", key)
    await db.commit()


@router.delete("/team/{key}", status_code=204)
async def remove(key: UUID, actor: Organization, db: DB):
    t = await db.get(TeamInvite, key, with_for_update=True)
    if not t or actor.user.id not in (t.owner_id, t.member_id):
        raise HTTPException(403, "Invitation unavailable")
    await db.delete(t)
    audit(db, actor.user.id, "team.removed", "team", key)
    await db.commit()
