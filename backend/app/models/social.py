"""Operational records contain only safe status codes, timings and counts."""

from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base
from backend.app.models import Identified, timestamp


class SocialSyncRun(Identified, Base):
    __tablename__ = "social_sync_runs"
    account_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("social_accounts.id", ondelete="CASCADE"), index=True
    )
    recorded_at: Mapped[datetime] = timestamp()
    status: Mapped[str]
    post_count: Mapped[int | None]
    restriction: Mapped[str | None]
