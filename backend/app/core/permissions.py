from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.security import decode_access_token
from backend.app.database import DB
from backend.app.models import ConsentPermission, Role, Scope, User, UserSession

Bearer = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


@dataclass(frozen=True)
class Principal:
    user: User
    session: UserSession


def unauthorized() -> HTTPException:
    return HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})


async def current_principal(request: Request, db: DB, credentials: Bearer) -> Principal:
    if credentials is None:
        raise unauthorized()
    try:
        uid, sid = decode_access_token(credentials.credentials, request.state.security)
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise unauthorized() from None
    query = select(User).where(User.id == uid, User.is_active.is_(True))
    if request.method not in {"GET", "HEAD"}:
        query = query.with_for_update()
    user = await db.scalar(query)
    if user is None:
        raise unauthorized()
    # Re-read after the lock to observe revocations committed while we waited.
    session = await db.scalar(
        select(UserSession).where(
            UserSession.user_id == uid,
            UserSession.id == sid,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(UTC),
        )
    )
    if session is None:
        raise unauthorized()
    return Principal(user, session)


Current = Annotated[Principal, Depends(current_principal)]


def require_roles(roles: Iterable[Role]):
    allowed = frozenset(roles)

    async def authorize(principal: Current) -> Principal:
        if principal.user.role not in allowed:
            raise HTTPException(403, "Role not permitted")
        return principal

    return authorize


async def require_creator_access(
    db: AsyncSession,
    user: User,
    creator_id: UUID,
    scope: Scope = Scope.PRIVATE_ANALYTICS,
    *,
    write: bool = False,
) -> None:
    """Consent grants scoped reads to organizations. Only the creator may write."""
    if user.is_active and user.role == Role.INFLUENCER and user.id == creator_id:
        return
    if user.is_active and not write and user.role in {Role.BRAND, Role.AGENCY}:
        grant = await db.scalar(
            select(ConsentPermission.id).where(
                ConsentPermission.creator_id == creator_id,
                ConsentPermission.grantee_org_id == user.id,
                ConsentPermission.scope == scope,
                ConsentPermission.granted_at <= datetime.now(UTC),
                ConsentPermission.revoked_at.is_(None),
            )
        )
        if grant:
            return
    raise HTTPException(403, "Private resource")
