import asyncio
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pyotp
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from backend.app.config import SecuritySettings
from backend.app.core.permissions import require_creator_access
from backend.app.core.security import token_digest
from backend.app.main import create_app
from backend.app.models import (
    ConsentPermission,
    PasswordResetToken,
    RefreshToken,
    Scope,
    SecurityAuditLog,
    User,
)
from backend.app.schemas.auth import NewAccount
from backend.app.services.authentication.accounts import DuplicateEmail
from backend.scripts.create_admin import provision
from tests.backend.accounts import create_officer

pytestmark = pytest.mark.integration
AUTH = "/api/v1/auth"
ME = "/api/v1/users/me"


def credentials():
    return {"email": f"{uuid4().hex}@example.com", "password": secrets.token_urlsafe(20)}


def register(client, role="INFLUENCER"):
    data = credentials()
    result = (
        create_officer(client, data)
        if role == "AGENCY"
        else client.post(AUTH + "/register", json={**data, "role": role})
    )
    assert result.status_code == 201
    assert result.json()["role"] == role
    assert "password_hash" not in result.json()
    return data, result.json()["id"]


def login(client, data):
    result = client.post(AUTH + "/login", json=data)
    assert result.status_code == 200
    assert "refresh_token" not in result.json()
    cookie = result.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" in cookie
    return {"Authorization": "Bearer " + result.json()["access_token"]}


def use_cookie(client, value):
    client.cookies.clear()
    client.cookies.set("refresh_token", value)


def inspect_db(url, operation):
    async def run():
        engine = create_async_engine(url, hide_parameters=True)
        try:
            async with AsyncSession(engine, expire_on_commit=False) as db:
                await operation(db)
        finally:
            await engine.dispose()

    asyncio.run(run())


@pytest.mark.parametrize(
    ("role", "fields"),
    [
        ("BRAND", {"company": "Example", "website": "https://example.com/", "industry": "Retail"}),
        (
            "INFLUENCER",
            {"niche": "Art", "visibility": "PRIVATE", "languages": ["en"], "custom_rates": {}},
        ),
        ("AGENCY", {"services": ["Planning"], "commission_default": 10.25}),
    ],
)
def test_registration_settings_and_onboarding(client, role, fields):
    data, uid = register(client, role)
    headers = login(client, data)
    assert client.get(ME, headers=headers).json()["id"] == uid
    assert client.patch(ME + "/onboarding", headers=headers, json=fields).status_code == 200
    result = client.patch(
        ME + "/settings", headers=headers, json={"language": "fr", "timezone": "Europe/Paris"}
    )
    assert result.json()["language"] == "fr"
    assert client.get(ME, headers=headers).json()["timezone"] == "Europe/Paris"
    if role == "BRAND":
        assert client.get("/api/v1/brands/me", headers=headers).json() == fields


def test_registration_restrictions_and_redaction(client):
    data = credentials()
    for role in ("ADMIN", "AGENCY", " agency "):
        denied = client.post(AUTH + "/register", json={**data, "role": role})
        assert denied.status_code == 403
        assert (
            denied.json()["detail"] == "Agency and Admin accounts are internal company roles "
            "and must be provisioned by an administrator."
        )
    assert client.post(AUTH + "/login", json=data).status_code == 401
    bad = client.post(AUTH + "/register", json={**data, "role": "BRAND", "is_active": True})
    assert bad.status_code == 422 and data["password"] not in bad.text
    assert client.post(AUTH + "/register", json={**data, "role": "BRAND"}).status_code == 201
    assert (
        client.post(
            AUTH + "/register", json={**data, "email": data["email"].upper(), "role": "INFLUENCER"}
        ).status_code
        == 409
    )


@pytest.mark.parametrize("role", ["BRAND", "INFLUENCER"])
def test_internal_roles_cannot_be_injected(client, role):
    data, _ = register(client, role)
    headers = login(client, data)
    for internal in ("AGENCY", "ADMIN"):
        for path in (ME + "/settings", ME + "/onboarding", "/api/v1/settings"):
            assert client.patch(path, headers=headers, json={"role": internal}).status_code == 422
        response = client.post(
            AUTH + "/google/login", json={"credential": "unused", "role": internal}
        )
        assert response.status_code == 422
    assert client.get(ME, headers=headers).json()["role"] == role


def test_influencer_cannot_escalate(client):
    data, _ = register(client)
    headers = login(client, data)
    for route in ("/api/v1/admin/users/count", "/api/v1/brands/me"):
        assert client.get(route, headers=headers).status_code == 403
    assert (
        client.patch(ME + "/onboarding", headers=headers, json={"company": "Example"}).status_code
        == 403
    )
    for changes in [{"role": "ADMIN"}, {"timezone": "Not/Real"}, {}, {"language": True}]:
        assert client.patch(ME + "/settings", headers=headers, json=changes).status_code == 422
    assert client.get(ME).status_code == 401


def test_cli_only_admin(client):
    data = credentials()
    account = NewAccount(**data)
    asyncio.run(provision(account))
    with pytest.raises(DuplicateEmail):
        asyncio.run(provision(account))
    headers = login(client, data)
    assert client.get("/api/v1/admin/users/count", headers=headers).status_code == 200
    assert client.get("/api/v1/brands/me", headers=headers).status_code == 403


def test_revoking_a_session_denies_access_and_refresh(client):
    data, _ = register(client)
    headers = login(client, data)
    raw = client.cookies["refresh_token"]
    row = client.get(AUTH + "/sessions", headers=headers).json()[0]
    assert row["current"]
    assert client.delete(AUTH + "/sessions/" + row["id"], headers=headers).status_code == 204
    use_cookie(client, raw)
    assert client.post(AUTH + "/refresh").status_code == 401
    assert client.get(ME, headers=headers).status_code == 401


def test_cross_account_session_is_hidden_and_logout_revokes(client):
    first, _ = register(client)
    first_header = login(client, first)
    sid = client.get(AUTH + "/sessions", headers=first_header).json()[0]["id"]
    second, _ = register(client)
    other_header = login(client, second)
    raw = client.cookies["refresh_token"]
    assert client.delete(AUTH + "/sessions/" + sid, headers=other_header).status_code == 404
    assert client.post(AUTH + "/logout", headers=other_header).status_code == 204
    assert "refresh_token" not in client.cookies
    use_cookie(client, raw)
    assert client.post(AUTH + "/refresh").status_code == 401
    assert client.get(ME, headers=first_header).status_code == 200


def test_rotation_replay_and_storage(client, migrated_url):
    data, uid = register(client)
    headers = login(client, data)
    old = client.cookies["refresh_token"]
    assert (
        client.post(AUTH + "/refresh", headers={"Origin": "https://others.example.com"}).status_code
        == 403
    )
    result = client.post(AUTH + "/refresh")
    assert result.status_code == 200
    new = client.cookies["refresh_token"]
    assert old != new
    use_cookie(client, old)
    assert client.post(AUTH + "/refresh").status_code == 401
    use_cookie(client, new)
    assert client.post(AUTH + "/refresh").status_code == 401
    assert client.get(ME, headers=headers).status_code == 401

    async def check(db):
        stored = await db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == token_digest(old, "refresh", SecuritySettings())
            )
        )
        assert stored.revoked_at is not None
        assert stored.token_hash != old.encode()
        logs = await db.scalars(
            select(SecurityAuditLog).where(SecurityAuditLog.actor_id == UUID(uid))
        )
        assert "refresh.replayed" in {entry.action for entry in logs}

    inspect_db(migrated_url, check)


def test_concurrent_refresh_has_only_one_winner(client):
    data, _ = register(client)
    header = login(client, data)
    raw = client.cookies["refresh_token"]

    def rotate(_):
        return client.post(
            AUTH + "/refresh", headers={"Cookie": f"refresh_token={raw}"}
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(rotate, range(2))) == [200, 401]
    assert client.get(ME, headers=header).status_code == 401


def test_deactivated_user_cannot_continue_session(client, migrated_url):
    data, uid = register(client)
    headers = login(client, data)

    async def deactivate(db):
        user = await db.get(User, UUID(uid))
        user.is_active = False
        await db.commit()

    inspect_db(migrated_url, deactivate)
    assert client.get(ME, headers=headers).status_code == 401
    assert client.post(AUTH + "/refresh").status_code == 401
    assert client.post(AUTH + "/login", json=data).status_code == 401


def test_forgot_password_is_throttled(client):
    for _ in range(5):
        assert (
            client.post(
                AUTH + "/forgot-password", json={"email": credentials()["email"]}
            ).status_code
            == 202
        )
    result = client.post(AUTH + "/forgot-password", json={"email": credentials()["email"]})
    assert result.status_code == 429


def test_two_factor_setup_and_login(client, migrated_url):
    data, uid = register(client)
    other = login(client, data)
    headers = login(client, data)
    setup = client.post(AUTH + "/2fa/setup", headers=headers, json={"password": data["password"]})
    assert setup.status_code == 200 and setup.headers["cache-control"] == "no-store"
    otp = pyotp.parse_uri(setup.json()["provisioning_uri"])
    code = otp.now()
    assert client.post(AUTH + "/2fa/verify", headers=other, json={"code": code}).status_code == 403
    assert (
        client.post(AUTH + "/2fa/verify", headers=headers, json={"code": code}).status_code == 204
    )
    assert client.get(ME, headers=other).status_code == 401
    assert client.post(AUTH + "/login", json=data).status_code == 401
    assert client.post(AUTH + "/login", json={**data, "totp_code": code}).status_code == 401
    login(client, {**data, "totp_code": otp.at(datetime.now(UTC) + timedelta(seconds=30))})

    async def check(db):
        user = await db.get(User, UUID(uid))
        assert user.totp_enabled and otp.secret.encode() not in user.totp_secret_encrypted

    inspect_db(migrated_url, check)


def test_password_reset_stub(auth_app, migrated_url):
    class Inbox:
        async def send_password_reset(self, email, token):
            self.token = token

    inbox = Inbox()
    with TestClient(create_app(email=inbox), base_url="https://localhost") as browser:
        data, _ = register(browser)
        found = browser.post(AUTH + "/forgot-password", json={"email": data["email"]})
        missing = browser.post(AUTH + "/forgot-password", json={"email": credentials()["email"]})
        assert found.status_code == missing.status_code == 202
        assert found.json() == missing.json() and inbox.token not in found.text

    async def check(db):
        stored = await db.scalar(
            select(PasswordResetToken).where(
                PasswordResetToken.token_hash
                == token_digest(inbox.token, "reset", SecuritySettings())
            )
        )
        assert stored.expires_at > datetime.now(UTC) and stored.used_at is None

    inspect_db(migrated_url, check)


def test_consent_is_scoped_and_revocable(client, migrated_url):
    _, creator = register(client)
    _, brand = register(client, "BRAND")

    async def check(db):
        owner = await db.get(User, UUID(creator))
        org = await db.get(User, UUID(brand))
        await require_creator_access(db, owner, owner.id, write=True)
        for write in (False, True):
            with pytest.raises(HTTPException) as error:
                await require_creator_access(db, owner, uuid4(), write=write)
            assert error.value.status_code == 403
        with pytest.raises(HTTPException):
            await require_creator_access(db, org, owner.id)
        grant = ConsentPermission(
            creator_id=owner.id, grantee_org_id=org.id, scope=Scope.PRIVATE_ANALYTICS
        )
        db.add(grant)
        await db.flush()
        await require_creator_access(db, org, owner.id)
        with pytest.raises(HTTPException):
            await require_creator_access(db, org, owner.id, write=True)
        with pytest.raises(HTTPException):
            await require_creator_access(db, org, owner.id, Scope.AUDIENCE_DEMOGRAPHICS)
        grant.revoked_at = datetime.now(UTC)
        await db.flush()
        with pytest.raises(HTTPException):
            await require_creator_access(db, org, owner.id)

    inspect_db(migrated_url, check)
