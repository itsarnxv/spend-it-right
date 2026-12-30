import secrets
from datetime import UTC, datetime
from ipaddress import ip_address

from fastapi import Request, Response
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.security import ACCESS_TTL, create_access_token, token_digest
from backend.app.models import RefreshToken, UserSession
from backend.app.schemas.auth import TokenResponse

COOKIE = "refresh_token"
COOKIE_PATH = "/api/v1/auth"


def client_ip(request: Request) -> str | None:
    try:
        return str(ip_address(request.client.host)) if request.client else None
    except ValueError:
        return None


def cookie_secure(request: Request) -> bool:
    return (
        request.state.security.environment == "production"
        or request.state.security.cookie_secure
        or request.url.scheme == "https"
        or request.url.hostname not in {"localhost", "127.0.0.1", "::1"}
    )


def same_site(request: Request, default="strict"):
    return "none" if request.state.security.environment == "production" else default


def clear_cookie(request: Request, response: Response):
    response.delete_cookie(
        COOKIE,
        path=COOKIE_PATH,
        secure=cookie_secure(request),
        httponly=True,
        samesite=same_site(request),
    )


def issue_tokens(
    db: AsyncSession, request: Request, response: Response, session: UserSession
) -> TokenResponse:
    config = request.state.security
    refresh = secrets.token_urlsafe(48)
    db.add(
        RefreshToken(
            session_id=session.id,
            token_hash=token_digest(refresh, "refresh", config),
            expires_at=session.expires_at,
        )
    )
    remaining = int((session.expires_at - datetime.now(UTC)).total_seconds())
    response.set_cookie(
        COOKIE,
        refresh,
        max_age=remaining,
        httponly=True,
        secure=cookie_secure(request),
        samesite=same_site(request),
        path=COOKIE_PATH,
    )
    return TokenResponse(
        access_token=create_access_token(session.user_id, session.id, config),
        expires_in=min(remaining, int(ACCESS_TTL.total_seconds())),
    )


async def revoke(db: AsyncSession, session: UserSession):
    now = datetime.now(UTC)
    session.revoked_at = now
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.session_id == session.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
