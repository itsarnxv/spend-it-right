"""Authenticated, owner-scoped recommendation and approval workflow."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import StrictBool, field_validator
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from backend.app.core.permissions import Principal, require_roles
from backend.app.database import DB
from backend.app.models import Role, SecurityAuditLog
from backend.app.models.planner import PlanApproval, PlannerPlan
from backend.app.services.planner import compare, recommend
from ml_engine.agents.campaign_auditor.schemas import Contract
from ml_engine.data.splits import Source
from ml_engine.planner.explainer import Comparison, Decision, Optimize, Simulate
from ml_engine.planner.optimizer import InfeasibleBudgetError

router = APIRouter(prefix="/planner", tags=["Spending Planner"])
Owner = Annotated[Principal, Depends(require_roles([Role.BRAND, Role.AGENCY, Role.ADMIN]))]


class ApprovalRequest(Contract):
    confirm: StrictBool

    @field_validator("confirm")
    @classmethod
    def explicit_confirmation(cls, value):
        if not value:
            raise ValueError("Explicit confirmation is required")
        return value


class Plan(Decision):
    plan_id: UUID
    status: Literal["PENDING_APPROVAL", "ACTIVE"]
    approver_id: UUID | None = None
    approved_at: datetime | None = None


def authorize(actor, source):
    if source == "BENCHMARK_CSV" and actor.user.role != Role.ADMIN:
        raise HTTPException(403, "Benchmark access requires ADMIN")


async def calculate(function, payload, source, actor):
    authorize(actor, source)
    try:
        return await run_in_threadpool(function, payload, source)
    except InfeasibleBudgetError as exc:
        raise HTTPException(422, detail=exc.detail) from None
    except TimeoutError:
        raise HTTPException(503, "Solver could not prove optimality in time") from None


@router.post("/optimize")
async def optimize(payload: Optimize, actor: Owner, db: DB, source: Source = "DEMO_SEED") -> Plan:
    decision = await calculate(recommend, payload, source, actor)
    saved = PlannerPlan(
        id=uuid4(), owner_id=actor.user.id, snapshot=decision.model_dump(mode="json")
    )
    db.add(saved)
    await db.commit()
    return Plan(plan_id=saved.id, status="PENDING_APPROVAL", **saved.snapshot)


@router.post("/simulate")
async def simulate(payload: Simulate, actor: Owner, source: Source = "DEMO_SEED") -> Comparison:
    return await calculate(compare, payload, source, actor)


async def owned(plan_id, actor, db, *, lock=False):
    query = select(PlannerPlan).where(
        PlannerPlan.id == plan_id, PlannerPlan.owner_id == actor.user.id
    )
    record = await db.scalar(query.with_for_update() if lock else query)
    if record is None:
        raise HTTPException(404, "Plan unavailable")
    if record.snapshot["data_source_type"] == "OAUTH_VERIFIED":
        raise HTTPException(409, "Review and approve live allocations through the campaign")
    authorize(actor, record.snapshot["data_source_type"])
    return record


def present(record, approval):
    if approval is None:
        return Plan(**record.snapshot, plan_id=record.id, status="PENDING_APPROVAL")
    return Plan(
        **approval.snapshot,
        plan_id=record.id,
        status="ACTIVE",
        approver_id=approval.approver_id,
        approved_at=approval.approved_at,
    )


@router.get("/plans/{plan_id}")
async def get_plan(plan_id: UUID, actor: Owner, db: DB) -> Plan:
    plan = await owned(plan_id, actor, db)
    return present(plan, await db.get(PlanApproval, plan.id))


@router.post("/plans/{plan_id}/approve")
async def approve(plan_id: UUID, payload: ApprovalRequest, actor: Owner, db: DB) -> Plan:
    """Record the human decision only. This endpoint does not execute payments."""
    plan = await owned(plan_id, actor, db, lock=True)
    if await db.get(PlanApproval, plan.id):
        raise HTTPException(409, "Plan already approved")
    approval = PlanApproval(plan_id=plan.id, approver_id=actor.user.id, snapshot=plan.snapshot)
    db.add(approval)
    db.add(
        SecurityAuditLog(
            actor_id=actor.user.id,
            action="planner.approved",
            resource_type="planner_plan",
            resource_id=plan.id,
        )
    )
    await db.flush()
    result = present(plan, approval)
    await db.commit()
    return result
