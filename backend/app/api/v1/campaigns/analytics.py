from uuid import UUID

from fastapi import APIRouter, HTTPException
from neo4j.exceptions import DriverError, Neo4jError
from pydantic import BaseModel
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from backend.app.api.v1.campaigns.routes import Manager
from backend.app.api.v1.overview import campaign_scope
from backend.app.core.permissions import Current
from backend.app.core.screens import screen
from backend.app.database import DB
from backend.app.models import Role
from backend.app.models.campaigns import Campaign, CampaignAllocation
from backend.app.schemas.campaigns import (
    Autopsy,
    Collaborations,
    Direct,
    Estimated,
    Fatigue,
    Performance,
    Regret,
    Report,
    Scenario,
    TimeMachine,
)
from backend.app.services import campaign_analytics as analytics
from backend.app.services.campaigns import expect, manage
from ml_engine.counterfactual.engine import hindsight, simulate
from ml_engine.planner.optimizer import InfeasibleBudgetError

router = APIRouter(prefix="/campaigns/{cid}/analytics", tags=["Campaign analytics"])


async def context(db, actor, cid):
    c = await manage(db, actor.user, cid)
    expect(c, "ACTIVE", "COMPLETED")
    return c, await analytics.authorized(db, c, actor.user.id)


class PersonalAttribution(BaseModel):
    personal: Performance


class AdministrativeAttribution(BaseModel):
    tracked_direct: Direct
    model_estimated: Estimated | None


@router.get("", dependencies=[screen(22)])
async def report(
    cid: UUID, actor: Current, db: DB
) -> Report | PersonalAttribution | AdministrativeAttribution:
    user = actor.user
    if user.role in (Role.INFLUENCER, Role.ADMIN):
        campaign = await db.scalar(select(Campaign).where(Campaign.id == cid, campaign_scope(user)))
        if not campaign or not campaign.activated_at:
            raise HTTPException(403, "Campaign access denied")
        query = select(CampaignAllocation).where(CampaignAllocation.campaign_id == cid)
        if user.role == Role.INFLUENCER:
            query = query.where(CampaignAllocation.creator_id == user.id)
        data = await analytics.report(db, campaign, list(await db.scalars(query)))
        if user.role == Role.INFLUENCER:
            return {"personal": data["by_creator"][str(user.id)]}
        return AdministrativeAttribution.model_validate(data["total"])
    c, rows = await context(db, actor, cid)
    return await analytics.report(db, c, rows)


@router.get("/ripples", dependencies=[screen(9), screen(21)])
async def ripples(cid: UUID, actor: Current, db: DB):
    c = await db.scalar(select(Campaign).where(Campaign.id == cid, campaign_scope(actor.user)))
    if not c or not c.activated_at:
        raise HTTPException(403, "Campaign unavailable")
    try:
        return await analytics.ripples(db, c)
    except (DriverError, Neo4jError, OSError):
        raise HTTPException(503, "Graph unavailable") from None


@router.get("/time-machine/{creator_id}")
async def history(cid: UUID, creator_id: UUID, actor: Manager, db: DB) -> TimeMachine:
    c, rows = await context(db, actor, cid)
    return await analytics.time_machine(db, c, rows, creator_id, actor.user.id)


@router.get("/autopsy")
async def autopsy(cid: UUID, actor: Manager, db: DB) -> Autopsy:
    c, rows = await context(db, actor, cid)
    return await analytics.autopsy(db, c, rows)


@router.get("/fatigue")
async def fatigue(cid: UUID, actor: Manager, db: DB) -> Fatigue:
    c, _ = await context(db, actor, cid)
    return await analytics.fatigue_report(db, c, actor.user.id)


@router.get("/collaborations")
async def collaborations(cid: UUID, actor: Manager, db: DB) -> Collaborations:
    _, rows = await context(db, actor, cid)
    return await analytics.collaborations(db, actor.user.id, rows)


@router.get("/budget-regret")
async def regret(cid: UUID, actor: Manager, db: DB) -> Regret:
    c, rows = await context(db, actor, cid)
    expect(c, "COMPLETED")
    pool, _, chosen, obs = await analytics.replay(db, c, actor.user.id, rows)
    try:
        result = await run_in_threadpool(
            hindsight, pool, c.budget_inr, chosen, obs, target=c.target_creators
        )
    except TimeoutError:
        raise HTTPException(503, "No proven hindsight optimum") from None
    return dict(
        **result,
        basis="Verified campaign views for purchased slots. Other slots "
        "use latest available views of same-window posts as proxies. No second fatigue adjustment.",
    )


@router.get("/counterfactual/{creator_id}")
async def counterfactual(cid: UUID, creator_id: UUID, actor: Manager, db: DB) -> Scenario:
    c, rows = await context(db, actor, cid)
    pool, weights, chosen, obs = await analytics.replay(db, c, actor.user.id, rows)
    if str(creator_id) not in chosen:
        raise HTTPException(404, "Creator was not hired")
    try:
        return await run_in_threadpool(
            simulate,
            pool,
            c.budget_inr,
            weights,
            chosen,
            str(creator_id),
            obs,
            aligned=c.objective == "BRIEF_ALIGNED",
            target=c.target_creators,
        )
    except InfeasibleBudgetError as exc:
        raise HTTPException(422, exc.detail) from None
    except TimeoutError:
        raise HTTPException(503, "No proven alternative") from None
