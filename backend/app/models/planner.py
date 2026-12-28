"""Approval is an append-only fact. No independently writable ACTIVE state."""

from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base
from backend.app.models import Identified, timestamp


class PlanApproval(Base):
    __tablename__ = "plan_approvals"
    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["plan_id", "approver_id"], ["planner_plans.id", "planner_plans.owner_id"]
        ),
    )
    plan_id: Mapped[UUID] = mapped_column(primary_key=True)
    approver_id: Mapped[UUID]
    approved_at: Mapped[datetime] = timestamp()
    snapshot: Mapped[dict] = mapped_column(JSONB)


class PlannerPlan(Identified, Base):
    __tablename__ = "planner_plans"
    __table_args__ = (sa.UniqueConstraint("id", "owner_id"),)
    owner_id: Mapped[UUID] = mapped_column(sa.ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = timestamp()
    snapshot: Mapped[dict] = mapped_column(JSONB)
