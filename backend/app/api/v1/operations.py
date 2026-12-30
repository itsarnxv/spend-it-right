"""Scoped agent telemetry and allowlisted admin actions."""

import asyncio
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from arq.connections import ArqRedis
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from neo4j.exceptions import DriverError, Neo4jError
from pydantic import Field, SecretStr, field_validator
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from backend.app.api.dependencies.auth import same_origin
from backend.app.api.v1.settings import end_sessions, suspend
from backend.app.api.v1.social import providers, runs
from backend.app.config import IntelligenceSettings
from backend.app.core.permissions import Principal
from backend.app.core.screens import screen
from backend.app.database import DB
from backend.app.graph import repository
from backend.app.health import check_postgres, probe
from backend.app.models import (
    AgencyProfile,
    ConsentPermission,
    ConsentRequest,
    Role,
    SecurityAuditLog,
    ServiceRequest,
    SocialAccount,
    TeamInvite,
    User,
)
from backend.app.models.benchmarks import BenchmarkDataset
from backend.app.models.intelligence import IntelligenceRun, PredictionDelta
from backend.app.schemas.auth import EmailInput, StrictBody
from backend.app.services import telemetry
from backend.app.services.authentication.accounts import (
    PROFILES,
    DuplicateEmail,
    audit,
    create_user,
)
from ml_engine.data.splits import Source

router = APIRouter(tags=["Operations"], dependencies=[Depends(same_origin)])
Admin = Annotated[Principal, screen(24)]


@router.get("/agents/command")
async def command(actor: Annotated[Principal, screen(23)], db: DB, source: Source = "DEMO_SEED"):
    if source == "BENCHMARK_CSV" and actor.user.role != Role.ADMIN:
        raise HTTPException(403, "Admin access required")
    cards, reports = await run_in_threadpool(telemetry.benchmarks, source)
    return {"agents": cards + await telemetry.operations(db, actor.user), "reports": reports}


async def graph_status(db, config):
    if config.graph_backend != "neo4j":
        return "OPTIONAL_OFF"
    try:
        async with asyncio.timeout(3), repository(db, config) as graph:
            await graph.driver.verify_connectivity()
        return "ok"
    except (DriverError, Neo4jError, OSError, ValueError):
        return "unavailable"


@router.get("/admin/operations")
async def operations(actor: Admin, db: DB, request: Request):
    config = IntelligenceSettings()
    security = request.state.security
    pg, redis, graph = await asyncio.gather(
        probe(lambda: check_postgres(request.state.db)),
        probe(request.state.redis.ping),
        graph_status(db, config),
    )
    integrations = {r["platform"]: r["status"] for r in await providers()}
    for name, ready in [
        ("Meta Ad Library", config.ads_configured),
        ("Google login", security.google_login_client_id),
        (
            "Merchant webhook",
            len(security.conversion_webhook_secret.get_secret_value().encode()) >= 32,
        ),
    ]:
        integrations[name] = "CONFIGURED" if ready else "NOT_CONFIGURED"
    s = SocialAccount
    jobs = [
        dict(kind="social", id=a.id, label=a.platform, status=a.sync_status)
        for a in await db.scalars(
            select(s)
            .where(
                s.revoked_at.is_(None),
                s.sync_status == "FAILED",
                s.access_token_encrypted.is_not(None),
            )
            .limit(100)
        )
    ]
    last = await db.scalar(
        select(IntelligenceRun).order_by(IntelligenceRun.started_at.desc()).limit(1)
    )
    if last and failed(last):
        jobs.append(dict(kind="cycle", id=last.id, label="Intelligence cycle", status=last.status))
    log = SecurityAuditLog
    logs = (
        (
            await db.execute(
                select(log.action, log.created_at, log.actor_id, log.resource_type, log.resource_id)
                .order_by(log.created_at.desc())
                .limit(100)
            )
        )
        .mappings()
        .all()
    )
    d = PredictionDelta
    errors = [
        dict(observed_at=x.observed_at, relative_error=abs(x.delta) / max(x.predicted, 1))
        for x in await db.scalars(select(d).order_by(d.observed_at.desc()).limit(100))
    ]
    return dict(
        health={"PostgreSQL": pg, "Redis": redis, "Neo4j": graph},
        integrations=integrations,
        jobs=jobs,
        sync=await runs(actor, db),
        logs=logs,
        errors=errors,
        threshold=config.recalibration_threshold,
        datasets=list(
            await db.scalars(
                select(BenchmarkDataset).order_by(BenchmarkDataset.created_at.desc()).limit(20)
            )
        ),
        tickets=list(
            await db.scalars(
                select(ServiceRequest)
                .where(ServiceRequest.resolved_at.is_(None))
                .order_by(ServiceRequest.created_at)
                .limit(100)
            )
        ),
    )


def failed(run):
    return run.status == "FAILED" or any(s["status"] == "FAILED" for s in run.sources.values())


@router.post("/admin/operations/retry/{kind}/{key}", status_code=202)
async def retry(
    kind: Literal["cycle", "social"], key: UUID, actor: Admin, db: DB, request: Request
):
    if kind == "cycle":
        run = await db.scalar(
            select(IntelligenceRun).order_by(IntelligenceRun.started_at.desc()).limit(1)
        )
        if not run or run.id != key or not failed(run):
            raise HTTPException(409, "No current failed cycle")
        args = ("intelligence_cycle",)
        job_id = f"retry-cycle:{key}"
    else:
        a = await db.get(SocialAccount, key)
        if not a or a.sync_status != "FAILED" or a.revoked_at or not a.access_token_encrypted:
            raise HTTPException(409, "No failed connection")
        args = ("social_sync", str(key))
        job_id = f"social-sync:{key}"
    try:
        job = await ArqRedis(request.state.redis.connection_pool).enqueue_job(
            *args, _job_id=job_id, _queue_name="sir:infra:jobs"
        )
    except RedisError:
        raise HTTPException(503, "Queue unavailable") from None
    if job:
        audit(db, actor.user.id, "worker.retry", kind, key)
        await db.commit()
    return {"status": "QUEUED" if job else "ALREADY_QUEUED_OR_RECENT"}


@router.post("/admin/operations/requests/{key}/resolve", status_code=204)
async def resolve(key: UUID, actor: Admin, db: DB):
    t = await db.get(ServiceRequest, key, with_for_update=True)
    if not t or t.resolved_at:
        raise HTTPException(409, "Already closed or unavailable")
    t.resolved_at = datetime.now(UTC)
    audit(db, actor.user.id, "request.closed", "service_request", key)
    await db.commit()


@router.get("/admin/users")
async def users(
    actor: Admin,
    db: DB,
    q: str = Query("", max_length=120),
    offset: int = Query(0, ge=0),
    pending: bool = False,
):
    stmt = select(User).where(User.email.contains(q.lower(), autoescape=True))
    if pending:
        stmt = stmt.where(
            User.role.in_([Role.BRAND, Role.INFLUENCER]),
            User.is_active,
            User.identity_review["status"].as_string().is_(None),
        )
    rows = list(
        await db.scalars(stmt.order_by(User.created_at.desc(), User.id).limit(26).offset(offset))
    )
    details = {}
    for role, model in PROFILES.items():
        keys = [u.id for u in rows if u.role == role]
        if keys:
            details.update(
                {p.id: p for p in await db.scalars(select(model).where(model.id.in_(keys)))}
            )
    return dict(
        more=len(rows) > 25,
        users=[
            dict(
                id=u.id,
                email=u.email,
                role=u.role,
                active=u.is_active,
                review=u.identity_review,
                profile=description(details.get(u.id)),
            )
            for u in rows[:25]
        ],
    )


def description(profile):
    return " · ".join(
        v
        for name in ("company", "website", "industry", "display_name", "niche", "location")
        if (v := getattr(profile, name, None))
    )


class ProvisionAgency(EmailInput):
    full_name: str = Field(min_length=1, max_length=160, pattern=r"\S")
    employee_department: str | None = Field(
        default=None, min_length=1, max_length=120, pattern=r"\S"
    )
    temporary_password: SecretStr = Field(min_length=12, max_length=128)

    @field_validator("temporary_password")
    @classmethod
    def strength(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not (
            any(c.isupper() for c in raw)
            and any(c.islower() for c in raw)
            and any(c.isdigit() for c in raw)
            and any(not c.isalnum() and not c.isspace() for c in raw)
        ):
            raise ValueError("Include upper and lower case, a digit and a symbol")
        return value


def staff_summary(user, profile):
    return dict(
        id=user.id,
        email=user.email,
        role=user.role,
        active=user.is_active,
        full_name=profile.employee_name,
        employee_department=profile.employee_department,
        provisioned_at=profile.provisioned_at,
    )


@router.post("/admin/provision-agency", status_code=201)
async def provision_agency(body: ProvisionAgency, actor: Admin, db: DB):
    try:
        user = await create_user(
            db, body.email, body.temporary_password.get_secret_value(), Role.AGENCY, commit=False
        )
    except DuplicateEmail:
        raise HTTPException(409, "Email already registered") from None
    profile = await db.get(AgencyProfile, user.id)
    profile.employee_name = body.full_name.strip()
    profile.employee_department = (
        body.employee_department.strip() if body.employee_department else None
    )
    profile.provisioned_at = datetime.now(UTC)
    profile.services = ["Product verification", "Sample coordination"]
    user.preferences = {"name": profile.employee_name}
    audit(db, actor.user.id, "admin.provisioned_agency", "user", user.id)
    await db.commit()
    return staff_summary(user, profile)


@router.get("/admin/agencies")
async def list_staff(actor: Admin, db: DB):
    rows = await db.execute(
        select(User, AgencyProfile)
        .join(AgencyProfile, AgencyProfile.id == User.id)
        .where(User.role == Role.AGENCY, AgencyProfile.provisioned_at.is_not(None))
        .order_by(AgencyProfile.provisioned_at.desc(), User.id)
    )
    return [staff_summary(user, profile) for user, profile in rows]


class Status(StrictBody):
    active: bool


class Review(StrictBody):
    decision: Literal["VERIFIED", "REJECTED", "PENDING"]
    evidence: str = Field(min_length=5, max_length=500, pattern=r"\S")


class ChangeRole(StrictBody):
    role: Literal["BRAND", "INFLUENCER"]


async def change_role(db, user, role):
    if user.role == Role.AGENCY or role not in (Role.BRAND, Role.INFLUENCER):
        raise HTTPException(403, "Internal roles require separate provisioning")
    # Never cascade-delete a profile with linked data.
    table = PROFILES[user.role]
    profile = await db.get(table, user.id, with_for_update=True)
    if not profile or user.role == role or user.identity_review:
        raise HTTPException(409, "Only unused accounts can change role")
    for column in table.__table__.columns:
        if column.name not in ("id", "visibility") and getattr(profile, column.name) not in (
            None,
            [],
            {},
            False,
            "",
        ):
            raise HTTPException(409, "Profile already configured")
    for cls in (table, User):
        for linked in cls.metadata.tables.values():
            for fk in linked.foreign_keys:
                if fk.column is not cls.__table__.c.id:
                    continue
                if cls is User and linked.name not in (
                    TeamInvite.__tablename__,
                    ConsentPermission.__tablename__,
                    ConsentRequest.__tablename__,
                ):
                    continue
                if await db.scalar(
                    select(func.count()).select_from(linked).where(fk.parent == user.id)
                ):
                    raise HTTPException(409, "Resolve linked records before changing role")
    await db.delete(profile)
    user.role = role
    db.add(PROFILES[role](id=user.id))
    await end_sessions(db, user)


@router.patch("/admin/users/{key}", status_code=204)
async def manage(key: UUID, body: Status | Review | ChangeRole, actor: Admin, db: DB):
    u = await db.get(User, key, with_for_update=True)
    if not u or u.role == Role.ADMIN:
        raise HTTPException(403, "Administrators are managed outside the console")
    try:
        if isinstance(body, Status):
            if body.active:
                u.is_active = True
            else:
                await suspend(db, u)
            action = "enabled" if body.active else "suspended"
        elif isinstance(body, Review):
            if not u.is_active or u.role not in (Role.BRAND, Role.INFLUENCER):
                raise HTTPException(409, "Identity review requires an active brand or creator")
            u.identity_review = (
                {}
                if body.decision == "PENDING"
                else dict(
                    status=body.decision,
                    evidence=body.evidence,
                    reviewer=str(actor.user.id),
                    at=datetime.now(UTC).isoformat(),
                )
            )
            action = "review." + body.decision
        else:
            await change_role(db, u, Role(body.role))
            action = "role." + body.role
        audit(db, actor.user.id, "admin." + action, "user", key)
        await db.commit()
    except IntegrityError:
        raise HTTPException(409, "Resolve linked records first") from None
