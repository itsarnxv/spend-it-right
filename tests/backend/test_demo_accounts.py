import asyncio
import string

import pytest
from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from backend.app import database
from backend.app.models import Post, Role, SocialAccount, Source, User
from backend.app.models.campaigns import Campaign
from backend.app.models.trustgate import (
    AgencyEngagement,
    Application,
    Product,
    SampleShipment,
    TrustGateCheck,
)
from backend.scripts import seed_demo_accounts as demo
from tests.backend.test_auth import login


def test_password_rules(monkeypatch):
    monkeypatch.delenv("DEMO_MASTER_PASSWORD", raising=False)
    value = demo.master_password()
    assert len(value) >= 18
    for group in (
        string.ascii_uppercase,
        string.ascii_lowercase,
        string.digits,
        string.punctuation,
    ):
        assert set(value) & set(group)
    monkeypatch.setenv("DEMO_MASTER_PASSWORD", value)
    assert demo.master_password() == value
    monkeypatch.setenv("DEMO_MASTER_PASSWORD", "a" * 24)
    with pytest.raises(SystemExit):
        demo.master_password()


def test_local_only(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://example.org/prod")
    with pytest.raises(SystemExit):
        demo.local_url()


async def check_rows(url):
    engine = create_async_engine(url, hide_parameters=True)
    try:
        async with AsyncSession(engine) as db:
            for model, count in (
                (Product, 1),
                (Campaign, 1),
                (AgencyEngagement, 1),
                (Application, 1),
                (SampleShipment, 1),
                (TrustGateCheck, 7),
                (SocialAccount, 0),
            ):
                assert await db.scalar(select(func.count()).select_from(model)) == count
            assert list(await db.scalars(select(Post.data_source_type))) == [Source.DEMO_SEED] * 6
            users = list(await db.scalars(select(User)))
            assert len(users) == 4
            assert len({u.password_hash for u in users}) == 4
            assert all(u.password_hash.startswith("$argon2id$") for u in users)
    finally:
        await engine.dispose()


@pytest.fixture
def migrated_url(campaign_database):
    return campaign_database


@pytest.mark.integration
def test_demo_idempotency_and_login(client, migrated_url, monkeypatch):
    url = make_url(migrated_url)
    monkeypatch.delenv("DEMO_MASTER_PASSWORD", raising=False)
    password = demo.master_password()
    with pytest.raises(SystemExit):
        asyncio.run(demo.run(url, password))
    monkeypatch.setattr(database, "DEMO_DATABASE", url.database)
    monkeypatch.setattr(demo, "DEMO_DATABASE", url.database)

    users = asyncio.run(demo.run(url, password))
    assert users == asyncio.run(demo.run(url, password))
    asyncio.run(check_rows(url))

    def exercise_roles(app):
        for role, email in demo.EMAILS.items():
            headers = login(app, dict(email=email, password=password))

            def get(path, headers=headers):
                response = app.get("/api/v1/" + path, headers=headers)
                assert response.status_code == 200
                return response.json()

            assert get("users/me")["role"] == role
            assert get("overview")["source"] == "DEMO_SEED"
            if role == Role.BRAND:
                assert get("campaigns")[0]["budget_inr"] == 1_000_000
            elif role == Role.INFLUENCER:
                assert get("marketplace/opportunities")[0]["product_id"] == str(demo.PRODUCT)
                passport = get(f"creators/{users[role]}/passport")
                assert passport["data_source_type"] == "DEMO_SEED"
                assert passport["public_activity"][0]["post_count"] == 6
                assert not passport["accounts"] and not passport["influencer_intel"]
                assert app.get("/api/v1/admin/operations", headers=headers).status_code == 403
            elif role == Role.AGENCY:
                engagement = get("agency/engagements")[0]
                assert get(f"agency/engagements/{engagement['id']}/applications")[0]["shortlisted"]
            else:
                get("admin/operations")
                get("trustgate")
                admin_headers = headers
        rotated = demo.master_password()
        assert asyncio.run(demo.run(url, rotated)) == users
        assert app.get("/api/v1/users/me", headers=admin_headers).status_code == 401
        assert (
            app.post(
                "/api/v1/auth/login", json=dict(email=demo.EMAILS[Role.ADMIN], password=password)
            ).status_code
            == 401
        )
        login(app, dict(email=demo.EMAILS[Role.ADMIN], password=rotated))
        asyncio.run(check_rows(url))

    exercise_roles(client)
