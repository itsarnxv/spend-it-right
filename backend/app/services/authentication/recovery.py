import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from backend.app.config import SecuritySettings
from backend.app.core.security import token_digest
from backend.app.models import PasswordResetToken, User
from backend.app.services.authentication.accounts import audit
from backend.app.services.authentication.email import EmailAdapter


async def prepare_reset(
    email: str, engine: AsyncEngine, config: SecuritySettings, adapter: EmailAdapter
) -> None:
    """Run after the generic response, with an independent transaction."""
    async with AsyncSession(engine) as db:
        user = await db.scalar(
            select(User).where(User.email == email, User.is_active.is_(True)).with_for_update()
        )
        if user is None:
            return
        now = datetime.now(UTC)
        await db.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
            .values(used_at=now)
        )
        raw = secrets.token_urlsafe(48)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=token_digest(raw, "reset", config),
                expires_at=now + timedelta(minutes=15),
            )
        )
        audit(db, None, "reset.requested", "user", user.id)
        await db.commit()
    await adapter.send_password_reset(email, raw)
