from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from backend.app.core.security import hash_password
from backend.app.models import (
    AgencyProfile,
    BrandProfile,
    CreatorProfile,
    Role,
    SecurityAuditLog,
    User,
)

PROFILES = {Role.BRAND: BrandProfile, Role.INFLUENCER: CreatorProfile, Role.AGENCY: AgencyProfile}


class DuplicateEmail(Exception):
    pass


def audit(db: AsyncSession, actor: UUID | None, action: str, resource: str, target: UUID | None):
    db.add(
        SecurityAuditLog(actor_id=actor, action=action, resource_type=resource, resource_id=target)
    )


async def create_user(
    db: AsyncSession, email: str, password: str, role: Role, *, commit: bool = True
) -> User:
    user = User(
        email=email, password_hash=await run_in_threadpool(hash_password, password), role=role
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise DuplicateEmail from None
        raise
    if role in PROFILES:
        db.add(PROFILES[role](id=user.id))
    action = "admin.provisioned" if role == Role.ADMIN else "auth.registered"
    audit(db, None if role == Role.ADMIN else user.id, action, "user", user.id)
    if commit:
        await db.commit()
    else:
        await db.flush()
    return user
