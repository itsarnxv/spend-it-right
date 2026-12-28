"""Local signed credentials under a temporary test key. No Google account or network."""

import secrets
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from backend.app.services.authentication import google

ROOT = "/api/v1/auth/google"


@pytest.fixture
def test_google(monkeypatch):
    monkeypatch.setenv("GOOGLE_LOGIN_CLIENT_ID", "test.apps.googleusercontent.com")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(
        google.KEYS, "get_signing_key_from_jwt", lambda _: SimpleNamespace(key=key.public_key())
    )
    return key


@pytest.mark.integration
def test_explicit_google_link(test_google, client):
    email = uuid4().hex + "@example.com"
    password = secrets.token_hex(24)
    credentials = dict(email=email, password=password)
    assert (
        client.post("/api/v1/auth/register", json={**credentials, "role": "BRAND"}).status_code
        == 201
    )
    token = client.post("/api/v1/auth/login", json=credentials).json()["access_token"]
    headers = {"Authorization": "Bearer " + token}
    subject = uuid4().hex

    def issue(**overrides):
        challenge = client.post(ROOT + "/challenge").json()
        now = datetime.now(UTC)
        claims = dict(
            sub=subject,
            email=email,
            email_verified=True,
            nonce=challenge["nonce"],
            iss="https://accounts.google.com",
            aud=challenge["client_id"],
            iat=now,
            exp=now + timedelta(minutes=2),
        )
        return dict(credential=jwt.encode({**claims, **overrides}, test_google, algorithm="RS256"))

    def login(**kwargs):
        return client.post(ROOT + "/login", json=issue(**kwargs))

    assert login().status_code == 401
    assert (
        client.post(
            ROOT + "/link", headers=headers, json={**issue(), "password": "incorrect"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            ROOT + "/link", headers=headers, json={**issue(), "password": password}
        ).status_code
        == 204
    )
    assert client.get(ROOT + "/link", headers=headers).json()["linked"]
    for changes in (
        {"aud": "different"},
        {"iss": "invalid"},
        {"nonce": "invalid"},
        {"email_verified": False},
        {"sub": uuid4().hex},
    ):
        assert login(**changes).status_code == 401
    body = issue()
    assert client.post(ROOT + "/login", json=body).status_code == 200
    assert client.post(ROOT + "/login", json=body).status_code == 401
    assert client.delete(ROOT + "/link", headers=headers).status_code == 204
    assert login().status_code == 401
