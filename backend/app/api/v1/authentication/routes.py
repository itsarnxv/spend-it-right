from datetime import UTC, datetime, timedelta
from uuid import UUID

import pyotp
from cryptography.exceptions import InvalidTag
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from backend.app.api.dependencies.auth import empty_body, same_origin, throttle
from backend.app.core.permissions import Current, unauthorized
from backend.app.core.screens import public_screen
from backend.app.core.security import (
    DUMMY_HASH,
    SESSION_TTL,
    decrypt_field,
    encrypt_field,
    token_digest,
    valid_step,
    verify_password,
)
from backend.app.database import DB
from backend.app.models import GoogleIdentity, RefreshToken, Role, Source, User, UserSession
from backend.app.schemas.auth import (
    DEMO_AGENCY_ALIAS,
    DEMO_AGENCY_EMAIL,
    EmailInput,
    Login,
    Registration,
    SessionView,
    Setup,
    TokenResponse,
    UserView,
    Verification,
)
from backend.app.services.authentication import google
from backend.app.services.authentication.accounts import DuplicateEmail, audit, create_user
from backend.app.services.authentication.recovery import prepare_reset
from backend.app.services.authentication.sessions import (
    COOKIE,
    clear_cookie,
    client_ip,
    issue_tokens,
    revoke,
)

router = APIRouter(
    prefix="/auth", tags=["authentication"], dependencies=[Depends(same_origin), Depends(throttle)]
)


@router.post(
    "/register",
    dependencies=[public_screen(2, "/register")],
    status_code=201,
    response_model=UserView,
    responses={403: {"description": "Internal roles require administrative provisioning"}},
)
async def register(payload: Registration, db: DB):
    try:
        return await create_user(
            db, payload.email, payload.password.get_secret_value(), Role(payload.role)
        )
    except DuplicateEmail:
        raise HTTPException(409, "Email already registered") from None


@router.post("/login")
async def login(payload: Login, request: Request, response: Response, db: DB) -> TokenResponse:
    email = payload.email
    if email == DEMO_AGENCY_ALIAS and db.sync_session.post_source == Source.DEMO_SEED:
        email = DEMO_AGENCY_EMAIL
    user = await db.scalar(select(User).where(User.email == email).with_for_update())
    valid = await run_in_threadpool(
        verify_password,
        payload.password.get_secret_value(),
        user.password_hash if user else DUMMY_HASH,
    )
    return await finish_login(user, valid, payload.totp_code, request, response, db)


async def finish_login(user, valid, code, request, response, db):
    if user and user.totp_enabled and valid:
        try:
            secret = decrypt_field(
                user.totp_secret_encrypted or b"", request.state.security, context=f"totp:{user.id}"
            )
            step = valid_step(secret, code or "", user.totp_last_step)
        except (ValueError, InvalidTag):
            step = None
        valid = step is not None
        if valid:
            user.totp_last_step = step
    if user is None or not valid or not user.is_active:
        audit(db, None, "login.denied", "user", user.id if user else None)
        await db.commit()
        raise HTTPException(401, "Invalid credentials")
    session = UserSession(
        user_id=user.id,
        login_ip=client_ip(request),
        user_agent=request.headers.get("user-agent", "")[:512],
        expires_at=datetime.now(UTC) + SESSION_TTL,
    )
    db.add(session)
    await db.flush()
    tokens = issue_tokens(db, request, response, session)
    audit(db, user.id, "login.succeeded", "session", session.id)
    await db.commit()
    return tokens


@router.post("/google/challenge", dependencies=[Depends(empty_body)])
async def google_challenge(request: Request, response: Response):
    return await google.challenge(request, response)


@router.post("/google/login")
async def google_login(
    payload: google.GoogleCredential, request: Request, response: Response, db: DB
) -> TokenResponse:
    subject = await google.subject(request, payload)
    user = await db.scalar(
        select(User).join(GoogleIdentity).where(GoogleIdentity.subject == subject).with_for_update()
    )
    return await finish_login(user, user is not None, payload.totp_code, request, response, db)


@router.get("/google/link")
async def google_status(actor: Current, db: DB):
    return {"linked": await db.get(GoogleIdentity, actor.user.id) is not None}


@router.post("/google/link", status_code=204)
async def google_link(payload: google.GoogleLink, actor: Current, request: Request, db: DB):
    if not await run_in_threadpool(
        verify_password, payload.password.get_secret_value(), actor.user.password_hash
    ):
        raise HTTPException(403, "Current password required")
    subject = await google.subject(request, payload)
    db.add(GoogleIdentity(user_id=actor.user.id, subject=subject))
    audit(db, actor.user.id, "google.link", "user", actor.user.id)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Google identity already linked") from None


@router.delete("/google/link", status_code=204, dependencies=[Depends(empty_body)])
async def google_unlink(actor: Current, db: DB):
    link = await db.get(GoogleIdentity, actor.user.id)
    if link:
        await db.delete(link)
        audit(db, actor.user.id, "google.unlink", "user", actor.user.id)
        await db.commit()


@router.post("/refresh", dependencies=[Depends(empty_body)])
async def refresh(request: Request, response: Response, db: DB) -> TokenResponse:
    raw = request.cookies.get(COOKIE)
    if not raw or len(raw) != 64:
        raise unauthorized()
    digest = token_digest(raw, "refresh", request.state.security)
    # All session writers take the same user lock first. Read the token again
    # after waiting so a concurrent rotation cannot spend the same token twice.
    user = await db.scalar(
        select(User)
        .join(UserSession)
        .join(RefreshToken)
        .where(RefreshToken.token_hash == digest, User.is_active.is_(True))
        .with_for_update(of=User)
    )
    if user is None:
        raise unauthorized()
    row = (
        await db.execute(
            select(UserSession, RefreshToken)
            .join(RefreshToken)
            .where(UserSession.user_id == user.id, RefreshToken.token_hash == digest)
            .with_for_update()
        )
    ).one_or_none()
    if row is None:
        raise unauthorized()
    session, token = row
    now = datetime.now(UTC)
    if session.revoked_at or session.expires_at <= now or token.expires_at <= now:
        raise unauthorized()
    if token.revoked_at:
        await revoke(db, session)
        audit(db, user.id, "refresh.replayed", "session", session.id)
        await db.commit()
        raise unauthorized()
    token.revoked_at = now
    tokens = issue_tokens(db, request, response, session)
    audit(db, user.id, "refresh.rotated", "session", session.id)
    await db.commit()
    return tokens


@router.post("/logout", status_code=204, dependencies=[Depends(empty_body)])
async def logout(principal: Current, request: Request, response: Response, db: DB):
    await revoke(db, principal.session)
    audit(db, principal.user.id, "logout", "session", principal.session.id)
    await db.commit()
    clear_cookie(request, response)


@router.get("/sessions")
async def sessions(principal: Current, db: DB) -> list[SessionView]:
    active = await db.scalars(
        select(UserSession)
        .where(
            UserSession.user_id == principal.user.id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(UTC),
        )
        .order_by(UserSession.created_at.desc())
    )
    return [
        SessionView(
            id=s.id,
            login_ip=str(s.login_ip) if s.login_ip else None,
            user_agent=s.user_agent,
            created_at=s.created_at,
            expires_at=s.expires_at,
            current=s.id == principal.session.id,
        )
        for s in active
    ]


@router.delete("/sessions/{id}", status_code=204, dependencies=[Depends(empty_body)])
async def delete_session(
    id: UUID, principal: Current, request: Request, response: Response, db: DB
):
    target = await db.scalar(
        select(UserSession)
        .where(
            UserSession.id == id,
            UserSession.user_id == principal.user.id,
            UserSession.revoked_at.is_(None),
        )
        .with_for_update()
    )
    if not target:
        raise HTTPException(404, "Session not found")
    await revoke(db, target)
    audit(db, principal.user.id, "session.revoked", "session", id)
    await db.commit()
    if id == principal.session.id:
        clear_cookie(request, response)


@router.post("/forgot-password", status_code=202)
async def forgot_password(
    payload: EmailInput, request: Request, tasks: BackgroundTasks
) -> dict[str, str]:
    tasks.add_task(
        prepare_reset, payload.email, request.state.db, request.state.security, request.state.email
    )
    return {"message": "If the account is eligible, reset instructions may be sent."}


@router.post("/2fa/setup")
async def setup_totp(
    payload: Setup, principal: Current, request: Request, db: DB
) -> dict[str, str]:
    user = principal.user
    if user.totp_enabled:
        raise HTTPException(409, "Two-factor authentication already enabled")
    if not await run_in_threadpool(
        verify_password, payload.password.get_secret_value(), user.password_hash
    ):
        raise HTTPException(401, "Invalid credentials")
    secret = pyotp.random_base32()
    user.totp_secret_encrypted = encrypt_field(
        secret, request.state.security, context=f"setup:{user.id}:{principal.session.id}"
    )
    user.totp_setup_expires_at = datetime.now(UTC) + timedelta(minutes=10)
    audit(db, user.id, "totp.setup", "user", user.id)
    await db.commit()
    return {
        "provisioning_uri": pyotp.TOTP(secret).provisioning_uri(
            user.email, issuer_name="Spend It Right"
        )
    }


@router.post("/2fa/verify", status_code=204)
async def verify_totp(payload: Verification, principal: Current, request: Request, db: DB):
    user = principal.user
    if (
        user.totp_enabled
        or not user.totp_secret_encrypted
        or not user.totp_setup_expires_at
        or user.totp_setup_expires_at <= datetime.now(UTC)
    ):
        raise HTTPException(409, "No active setup")
    try:
        secret = decrypt_field(
            user.totp_secret_encrypted,
            request.state.security,
            context=f"setup:{user.id}:{principal.session.id}",
        )
    except (ValueError, InvalidTag):
        raise HTTPException(403, "Setup belongs to another session") from None
    step = valid_step(secret, payload.code, None)
    if step is None:
        raise HTTPException(401, "Invalid code")
    user.totp_enabled = True
    user.totp_setup_expires_at = None
    user.totp_last_step = step
    user.totp_secret_encrypted = encrypt_field(
        secret, request.state.security, context=f"totp:{user.id}"
    )
    others = await db.scalars(
        select(UserSession).where(
            UserSession.user_id == user.id,
            UserSession.id != principal.session.id,
            UserSession.revoked_at.is_(None),
        )
    )
    for other in others:
        await revoke(db, other)
    audit(db, user.id, "totp.enabled", "user", user.id)
    await db.commit()
