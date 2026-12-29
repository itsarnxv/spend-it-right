"""Isolated loopback HTTP validation. Never publish into a running workspace."""

import asyncio
import hmac
import json
import os
import secrets
import socket
import sys
import time
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import asyncpg
import httpx
import numpy as np
import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app.config import SecuritySettings, Settings
from backend.app.connectors.base import Tokens
from backend.app.database import get_db
from backend.app.main import create_app
from backend.app.models import (
    ConsentPermission,
    Platform,
    Post,
    Role,
    Scope,
    SecurityAuditLog,
    SocialAccount,
    Source,
)
from backend.app.models.campaigns import Campaign, CampaignAllocation, ConversionEvent, TrackingLink
from backend.app.models.planner import PlannerPlan
from backend.app.models.scoping import scoped_session
from backend.app.models.trustgate import Product, ProductStatus
from backend.app.services.authentication.accounts import create_user
from backend.app.services.social import store_tokens
from backend.scripts.staging_publication import ACTION, export, routes
from ml_engine.planner.optimizer import Candidate, Weights, solve

ROOT = Path(__file__).resolve().parents[2]


def check(ok, step):
    if not ok:
        raise RuntimeError("Failed staging check: " + step)


@contextmanager
def staging():
    settings = Settings()
    url = make_url(settings.database_url)
    hosts = {"localhost", "127.0.0.1", "::1"}
    check(
        url.host in hosts
        and not url.query
        and url.drivername == "postgresql+asyncpg"
        and urlsplit(settings.redis_url).hostname in hosts,
        "local services only",
    )
    name = "sir_stage_" + uuid4().hex

    async def manage(create):
        dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
        conn = await asyncpg.connect(dsn)
        try:
            if create:
                await conn.execute(f'CREATE DATABASE "{name}"')
            else:
                await conn.execute(f'DROP DATABASE "{name}"')
        finally:
            await conn.close()

    env = {
        k: secrets.token_hex(32)
        for k in (
            "CONVERSION_WEBHOOK_SECRET",
            "JWT_ACCESS_SECRET",
            "JWT_REFRESH_SECRET",
            "AES_256_TOKEN_KEY",
        )
    }
    env["DATABASE_URL"] = url.set(database=name).render_as_string(hide_password=False)
    previous = {k: os.environ.get(k) for k in env}
    asyncio.run(manage(True))
    try:
        os.environ.update(env)
        command.upgrade(Config(str(ROOT / "backend/alembic.ini")), "head")
        yield Settings()
    finally:
        for k, v in previous.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        asyncio.run(manage(False))


async def fixture(db, package):
    # A historical simulation in the disposable database only. No live activation.
    credentials = {}
    users = {}
    for role in [*Role, *([Role.INFLUENCER] * 4)]:
        fields = dict(email=uuid4().hex + "@example.com", password=secrets.token_urlsafe(28))
        u = await create_user(db, fields["email"], fields["password"], role, commit=False)
        users.setdefault(role, []).append(u.id)
        credentials.setdefault(role, fields)
    brand = users[Role.BRAND][0]
    now = datetime.now(UTC)
    day = timedelta(days=1)
    cid = uuid4()
    product = Product(
        brand_id=brand,
        campaign_id=str(cid),
        name="Staging fixture",
        category="Test",
        description="DEMO_SEED",
        specifications_json={},
        advertised_claims_json=[],
        sample_available=False,
        status=ProductStatus.DRAFT,
    )
    db.add(product)
    await db.flush()
    campaign = Campaign(
        id=cid,
        brand_id=brand,
        product_id=product.id,
        name="Staging",
        objective="MAXIMIZE_PERFORMANCE",
        brief="DEMO_SEED",
        target_audience_json={},
        topics_json=[],
        things_to_avoid_json=[],
        budget_inr=20000,
        pricing_mode="COMPETITION_RATE_CARD",
        platforms_json=["YOUTUBE"],
        target_locations_json=[],
        start_date=(now - 5 * day).date(),
        end_date=now.date(),
        status="DRAFT",
    )
    db.add(campaign)
    pool = []
    accounts = {}
    observations = {}
    for i, uid in enumerate(users[Role.INFLUENCER]):
        account = SocialAccount(
            id=uuid4(),
            creator_id=uid,
            platform=Platform.YOUTUBE,
            external_account_id="staging-" + str(uid),
            scopes=["read_insights"],
            sync_status="SYNCED",
            connected_at=now - 10 * day,
            last_synced_at=now,
        )
        # Local token-shaped test input only. No provider contact, no OAuth post labels.
        store_tokens(account, Tokens(secrets.token_urlsafe(32)), SecuritySettings())
        db.add_all(
            [
                account,
                ConsentPermission(
                    creator_id=uid, grantee_org_id=brand, scope=Scope.PRIVATE_ANALYTICS
                ),
            ]
        )
        await db.flush()
        accounts[str(uid)] = str(account.id)
        pool.append(Candidate(str(uid), 8000, 5000, *map(float, package.expected[i]), 0, 0))
        observations[str(uid)] = 1000 + i * 250
        db.add(
            Post(
                creator_id=uid,
                social_account_id=account.id,
                platform=account.platform,
                external_post_id=str(uid),
                published_at=now - 2 * day,
                media_format="VIDEO",
                views=observations[str(uid)],
                data_source_type=Source.DEMO_SEED,
            )
        )
    weights = Weights(risk=0, trust=0, growth=0)
    chosen = solve(pool, 20000, weights).posts
    proposal = PlannerPlan(
        owner_id=brand,
        snapshot=dict(
            data_source_type="DEMO_SEED",
            pool=[asdict(c) for c in pool],
            accounts=accounts,
            weights=weights.model_dump(),
        ),
    )
    db.add(proposal)
    for c in pool:
        if c.creator_id in chosen:
            db.add(
                CampaignAllocation(
                    campaign_id=cid,
                    creator_id=UUID(c.creator_id),
                    account_id=UUID(accounts[c.creator_id]),
                    platform=Platform.YOUTUBE,
                    posts_purchased=1,
                    allocated_budget_inr=c.price,
                    predicted_low=c.low,
                    predicted_median=c.median,
                    predicted_high=c.high,
                    selection_rationale="Staging solve",
                    risk_notes="Synthetic history",
                )
            )
    await db.flush()
    campaign.plan_id = proposal.id
    campaign.status = "COMPLETED"
    campaign.approved_by = brand
    campaign.approved_at = now - 5 * day
    campaign.activated_at = now - 4 * day
    campaign.completed_at = now - day
    db.add(
        TrackingLink(
            campaign_id=cid,
            creator_id=UUID(next(iter(chosen))),
            short_code="stage",
            promo_code="STAGE",
            destination_url="https://example.com/",
        )
    )
    best = sum(sorted(observations.values())[-4:])
    score = (best - sum(observations[k] for k in chosen)) / best
    return credentials, users[Role.ADMIN][0], cid, score


async def publication(client, headers, package, engine, admin):
    path = f"/staging/models/{package.version}/promote"
    for role, auth in headers.items():
        if role != Role.ADMIN:
            check((await client.post(path, headers=auth)).status_code == 403, role.value)
    auth = headers[Role.ADMIN]
    file = package.folder / "q50.cbm"
    original = file.read_bytes()
    file.write_bytes(original + b"corrupt")
    check((await client.post(path, headers=auth)).status_code == 409, "corrupt checksum")
    check((await client.get("/staging/predict/0", headers=auth)).status_code == 409, "inactive")
    file.write_bytes(original)
    result = await client.post(path, headers=auth)
    check(result.status_code == 200 and result.json()["status"] == "active", "promotion")
    async with scoped_session(engine, Source.DEMO_SEED) as db:
        log = (
            await db.scalars(select(SecurityAuditLog).where(SecurityAuditLog.action == ACTION))
        ).one()
        check(
            log.actor_id == admin
            and log.resource_id == package.version
            and log.metadata_json["sha256"] == package.trusted_digest,
            "audit",
        )
    for i in (0, 1):
        response = await client.get(f"/staging/predict/{i}", headers=auth)
        check(response.status_code == 200, "live inference")
        item = response.json()
        check(
            item["version"] == str(package.version)
            and np.allclose(item["interval"], package.expected[i], rtol=1e-9),
            "model parity",
        )
    return dict(
        corrupt=409, inactive=409, denied_roles=3, promoted=200, audit_rows=1, predictions=2
    )


async def delivery(client, auth, cid, score, engine):
    path = f"/campaigns/{cid}/analytics"

    async def metrics():
        r = await client.get(path, headers=auth)
        check(r.status_code == 200, "attribution " + str(r.status_code))
        result = r.json()["total"]
        check(result["model_estimated"] is None, "model attribution separation")
        regret = await client.get(path + "/budget-regret", headers=auth)
        check(
            regret.status_code == 200 and regret.json()["regret_score"] == score,
            "views regret invariant",
        )
        return result["tracked_direct"]

    before = await metrics()
    check(before["purchases"] == 0 and Decimal(before["revenue_inr"]) == 0, "starting counters")
    payload = dict(
        event_id=uuid4().hex,
        promo_code="STAGE",
        event_type="PURCHASE",
        occurred_at=(datetime.now(UTC) - timedelta(days=2)).isoformat(),
        revenue_inr="1234.56",
        utm=dict(
            utm_campaign=str(cid),
            utm_medium="creator",
            utm_source="spend_it_right",
            utm_content="stage",
        ),
    )
    key = SecuritySettings().conversion_webhook_secret.get_secret_value().encode()

    async def send(data, age=0, tamper=False):
        raw = json.dumps(data, separators=(",", ":")).encode()
        stamp = str(int(time.time()) - age)
        sig = hmac.digest(key, stamp.encode() + b"." + raw, "sha256").hex()
        return await client.post(
            "/webhooks/conversions",
            content=raw + (b" " if tamper else b""),
            headers={"Content-Type": "application/json", "X-Timestamp": stamp, "X-Signature": sig},
        )

    check((await send(payload, tamper=True)).status_code == 401, "tampered signature")
    check((await send(payload, age=601)).status_code == 401, "expired signature")
    mismatch = {**payload, "utm": {**payload["utm"], "utm_content": "other"}}
    check((await send(mismatch)).status_code == 409, "mismatched UTM")
    for duplicate in [False, True]:
        result = await send(payload)
        check(result.status_code == 200 and result.json()["duplicate"] is duplicate, "delivery")
    check((await send({**payload, "revenue_inr": "2.00"})).status_code == 409, "nonce conflict")
    after = await metrics()
    check(
        after["purchases"] == 1
        and Decimal(after["revenue_inr"]) == Decimal("1234.56")
        and after["attribution_type"] == "TRACKED_DIRECT",
        "purchase totals",
    )
    async with scoped_session(engine, Source.DEMO_SEED) as db:
        event = (await db.scalars(select(ConversionEvent))).one()
        link = (await db.scalars(select(TrackingLink))).one()
        check(
            event.attribution_type == "TRACKED_DIRECT"
            and event.event_key == payload["event_id"]
            and event.tracking_id == link.id
            and link.conversions_count == 1
            and event.revenue_inr == link.tracked_revenue_inr == Decimal("1234.56"),
            "database totals",
        )
    return dict(
        accepted=200,
        tampered=401,
        expired=401,
        mismatched_utm=409,
        duplicate="200 no-op",
        nonce_conflict=409,
        purchases=1,
        revenue="1234.56",
        views_regret=score,
    )


async def exercise(settings, package):
    app = create_app(settings)
    app.include_router(routes(package))
    # Explicitly scope the disposable database to synthetic records only.
    engine = create_async_engine(settings.database_url, hide_parameters=True)

    async def staging_db():
        async with scoped_session(engine, Source.DEMO_SEED) as session:
            yield session

    app.dependency_overrides[get_db] = staging_db
    server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="error", ws="none"))
    task = None
    try:
        async with scoped_session(engine, Source.DEMO_SEED) as session, session.begin():
            credentials, admin, cid, score = await fixture(session, package)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            # Let Uvicorn own the accepting descriptor until graceful shutdown.
            task = asyncio.create_task(server.serve(sockets=[sock.dup()]))
            async with asyncio.timeout(20):
                while not server.started:
                    check(not task.done(), "loopback startup")
                    await asyncio.sleep(0.02)
            async with httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{port}/api/v1/", trust_env=False, timeout=20
            ) as client:
                headers = {}
                for role, fields in credentials.items():
                    login = await client.post("/auth/login", json=fields)
                    check(login.status_code == 200, "role login " + str(login.status_code))
                    headers[role] = {"Authorization": "Bearer " + login.json()["access_token"]}
                return dict(
                    publication=await publication(client, headers, package, engine, admin),
                    webhook=await delivery(client, headers[Role.BRAND], cid, score, engine),
                )
    finally:
        server.should_exit = True
        if task:
            await task
        await engine.dispose()


def validate():
    with TemporaryDirectory() as directory, staging() as settings:
        return asyncio.run(exercise(settings, export(Path(directory))))


if __name__ == "__main__":
    print(json.dumps(validate(), indent=2))
