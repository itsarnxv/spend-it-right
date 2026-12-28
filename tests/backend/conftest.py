import asyncio
import os
import secrets
from contextlib import contextmanager
from ipaddress import IPv4Address
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from backend.app.config import Settings
from backend.app.core.security import create_access_token
from backend.app.database import get_db
from backend.app.main import create_app
from backend.app.models import Role, Source, User, UserSession

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def test_keys(monkeypatch):
    for variable in ("JWT_ACCESS_SECRET", "JWT_REFRESH_SECRET", "AES_256_TOKEN_KEY"):
        monkeypatch.setenv(variable, secrets.token_hex(32))
    monkeypatch.setenv("COOKIE_SECURE", "true")


@pytest.fixture(scope="session")
def migrated_url():
    yield from scratch_database()


@pytest.fixture(scope="module")
def campaign_database():
    # A full campaign history must never become input to unrelated intelligence tests.
    yield from scratch_database()


def scratch_database():
    if os.environ.get("RUN_INTEGRATION") != "1":
        pytest.skip("Requires PostgreSQL and Redis")
    settings = Settings()
    admin = make_url(settings.database_url)
    name = f"sir_test_{uuid4().hex}"
    target = admin.set(database=name)
    url = target.render_as_string(hide_password=False)

    async def manage(create: bool):
        dsn = admin.set(drivername="postgresql").render_as_string(hide_password=False)
        conn = await asyncpg.connect(dsn)
        try:
            # Only the locally generated, never reused identifier is interpolated.
            if create:
                await conn.execute(f'CREATE DATABASE "{name}"')
            else:
                await conn.execute(f'DROP DATABASE "{name}"')
        finally:
            await conn.close()

    asyncio.run(manage(True))
    try:
        config = Config(str(ROOT / "backend" / "alembic.ini"))
        with pytest.MonkeyPatch.context() as env:
            env.setenv("DATABASE_URL", url)
            command.upgrade(config, "001_core_schema")
            command.upgrade(config, "head")
            command.downgrade(config, "001_core_schema")
            command.downgrade(config, "base")
            command.upgrade(config, "head")
            command.check(config)
        yield url
    finally:
        asyncio.run(manage(False))


@pytest.fixture
def auth_app(migrated_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", migrated_url)
    return create_app()


@pytest.fixture
def client(auth_app):
    # Independent loopback clients do not share per-IP throttle budgets.
    host = str(IPv4Address(0x7F000000 + secrets.randbelow(2**24)))
    with TestClient(auth_app, base_url="https://localhost", client=(host, 50123)) as client:
        yield client


@pytest.fixture
def signed_agent_client():
    """Offline report tests use real JWTs with only the two database lookups substituted."""

    @contextmanager
    def open_client(config):
        app = create_app(config)
        user = User(id=uuid4(), role=Role.BRAND, is_active=True)
        session = UserSession(id=uuid4(), user_id=user.id)

        async def identity_db():
            db = AsyncMock()
            db.sync_session.post_source = Source.DEMO_SEED
            db.scalar.side_effect = [user, session]
            return db

        app.dependency_overrides[get_db] = identity_db
        with TestClient(app) as signed:
            token = create_access_token(user.id, session.id, signed.app_state["security"])
            signed.headers["Authorization"] = f"Bearer {token}"
            yield signed

    return open_client
