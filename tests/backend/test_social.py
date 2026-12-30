"""Synthetic upstream data is confined to HTTPX transports in a disposable test database."""

import asyncio
import secrets
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from backend.app import connectors
from backend.app.config import EncryptionSettings
from backend.app.connectors import PROVIDERS, SocialSettings
from backend.app.models import Platform, Post, SocialAccount, Source
from backend.app.services.social import read_tokens
from tests.backend.accounts import create_officer
from workers.tasks.social_sync import schedule_social_sync, social_sync

API = "/api/v1"
SOCIAL = API + "/social"
CONSENTS = API + "/privacy/consents"


def login(client, role):
    fields = {"email": uuid4().hex + "@example.com", "password": secrets.token_urlsafe(24)}
    user = (
        create_officer(client, fields)
        if role == "AGENCY"
        else client.post(API + "/auth/register", json={**fields, "role": role})
    )
    assert user.status_code == 201
    result = client.post(API + "/auth/login", json=fields)
    assert result.status_code == 200
    return user.json()["id"], {"Authorization": "Bearer " + result.json()["access_token"]}


def configure(monkeypatch, p, handler):
    monkeypatch.setenv(f"ENABLE_{p}_OAUTH", "true")
    monkeypatch.setenv(f"{p}_CLIENT_ID", "test-client")
    monkeypatch.setenv(f"{p}_CLIENT_SECRET", "test-only")
    monkeypatch.setenv("SOCIAL_CALLBACK_BASE", "https://localhost/api/v1/social")
    monkeypatch.setattr(
        connectors,
        "social_client",
        lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )


def start(client, owner, p):
    data = client.post(f"{SOCIAL}/{p}/connect", headers=owner).json()
    url = urlsplit(data["authorization_url"])
    args = parse_qs(url.query)
    assert args["redirect_uri"] == ["https://localhost/api/v1/social/" + p + "/callback"]
    return args


def finish(client, p, state):
    return client.get(f"{SOCIAL}/{p}/callback", params={"code": "test-only", "state": state})


def test_unconfigured_and_feature_flags(monkeypatch):
    async def exercise():
        async with httpx.AsyncClient() as http:
            for p, cls in PROVIDERS.items():
                name = p.value.lower()
                monkeypatch.setenv(f"ENABLE_{p}_OAUTH", "false")
                monkeypatch.setenv(f"{p}_CLIENT_ID", "")
                assert cls(SocialSettings(), http).status == "NOT_CONFIGURED"
                cfg = SocialSettings(
                    **{name + "_client_id": "test", name + "_client_secret": "test"}
                )
                assert cls(cfg, http).status == "DISABLED"
                if p in {Platform.LINKEDIN, Platform.TIKTOK, Platform.FACEBOOK}:
                    assert "read_insights" not in cls.capabilities

    asyncio.run(exercise())


@pytest.mark.integration
def test_csrf_and_personal_instagram(client, monkeypatch):
    _, owner = login(client, "INFLUENCER")
    requests = []

    def provider(req):
        requests.append(req.url.path)
        if req.url.path.endswith("me"):
            return httpx.Response(200, json={"account_type": "PERSONAL"})
        return httpx.Response(200, json={"access_token": "test-only", "expires_in": 5000})

    configure(monkeypatch, "INSTAGRAM", provider)
    state = start(client, owner, "instagram")["state"][0]
    assert (
        finish(
            client, "instagram", "X" + state[1:] if state[0] != "X" else "Y" + state[1:]
        ).status_code
        == 400
    )
    assert finish(client, "youtube", state).status_code == 400
    assert not requests
    response = finish(client, "instagram", state)
    assert response.json()["status"] == "PROFESSIONAL_REQUIRED"
    assert "Creator or Business" in response.json()["message"]
    assert finish(client, "instagram", state).status_code == 400
    assert len(requests) == 3
    assert not client.get(SOCIAL + "/accounts", headers=owner).json()


@pytest.mark.integration
def test_youtube_sync_consent_revocation_and_disconnect(client, monkeypatch, migrated_url):
    creator, owner = login(client, "INFLUENCER")
    brand, buyer = login(client, "BRAND")
    agency, agent = login(client, "AGENCY")
    token = secrets.token_urlsafe()
    refresh = secrets.token_urlsafe()
    renewed = secrets.token_urlsafe()
    channel, video = uuid4().hex, uuid4().hex
    calls = []

    def provider(req):
        calls.append(req.url.path)
        if req.url.path == "/token":
            form = parse_qs(req.content.decode())
            if "code" in form:
                assert "code_verifier" in form
                return httpx.Response(
                    200, json={"access_token": token, "refresh_token": refresh, "expires_in": 60}
                )
            assert form["refresh_token"] == [refresh]
            return httpx.Response(200, json={"access_token": renewed, "expires_in": 36000})
        if req.url.path == "/revoke":
            assert parse_qs(req.content.decode())["token"] == [refresh]
            return httpx.Response(200, json={})
        if req.url.path.endswith("/channels"):
            assert req.url.params["mine"] == "true"
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": channel,
                            "snippet": {"title": "Test"},
                            "statistics": {"subscriberCount": "1500"},
                            "contentDetails": {"relatedPlaylists": {"uploads": "test-only"}},
                        }
                    ]
                },
            )
        assert req.headers["authorization"] == "Bearer " + renewed
        if req.url.path.endswith("/playlistItems"):
            return httpx.Response(200, json={"items": [{"contentDetails": {"videoId": video}}]})
        if req.url.path.endswith("/videos"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": video,
                            "status": {"privacyStatus": "public"},
                            "snippet": {
                                "title": "test",
                                "channelId": channel,
                                "publishedAt": "2025-05-01T00:00:00Z",
                            },
                            "statistics": {"viewCount": "123"},
                        }
                    ]
                },
            )
        assert req.url.path == "/v2/reports" and req.url.params["ids"] == "channel==MINE"
        return httpx.Response(200, json={"rows": [["age25-34", "female", 12.5]]})

    configure(monkeypatch, "YOUTUBE", provider)
    args = start(client, owner, "youtube")
    assert len(args["scope"][0].split()) == 2 and args["code_challenge_method"] == ["S256"]
    assert all(s.endswith(".readonly") for s in args["scope"][0].split())
    account = finish(client, "youtube", args["state"][0])
    assert account.status_code == 200 and account.json()["sync_status"] == "CONNECTED"
    assert token not in account.text and refresh not in account.text
    aid = account.json()["id"]
    url = API + f"/creators/{creator}/passport"
    assert client.get(url, headers=buyer).status_code == 404
    assert (
        client.patch(
            API + "/users/me/onboarding", headers=owner, json={"visibility": "PUBLIC"}
        ).status_code
        == 200
    )

    class Queue:
        async def enqueue_job(self, name, account_id, **kwargs):
            assert name == "social_sync" and account_id == aid

    assert asyncio.run(schedule_social_sync({"redis": Queue()})) == 1
    assert asyncio.run(social_sync({}, aid)) == "SYNCED"
    assert asyncio.run(social_sync({}, aid)) == "SYNCED"
    assert calls.count("/token") == 2

    async def inspect(disconnected):
        engine = create_async_engine(migrated_url, hide_parameters=True)
        try:
            async with AsyncSession(engine) as db:
                a = await db.get(SocialAccount, UUID(aid))
                rows = list(await db.scalars(select(Post).where(Post.social_account_id == a.id)))
                assert len(rows) == 1 and rows[0].data_source_type == Source.OAUTH_VERIFIED
                assert rows[0].views == 123 and rows[0].likes is None
                if disconnected:
                    assert a.sync_status == "DISCONNECTED" and a.revoked_at
                    assert (
                        a.refresh_token_encrypted
                        is a.access_token_encrypted
                        is a.audience_json
                        is None
                    )
                else:
                    assert renewed.encode() not in a.access_token_encrypted
                    assert refresh.encode() not in a.refresh_token_encrypted
                    creds = read_tokens(a, EncryptionSettings())
                    assert creds.access == renewed and creds.refresh == refresh
        finally:
            await engine.dispose()

    asyncio.run(inspect(False))

    def view(headers):
        result = client.get(url, headers=headers)
        assert result.status_code == 200
        return result.json()

    def allow(org, scope):
        result = client.post(CONSENTS, headers=owner, json={"grantee_org_id": org, "scope": scope})
        assert result.status_code == 201
        return result.json()["id"]

    public = view(buyer)
    assert not public["has_private_consent"] and not public["has_analytics_consent"]
    assert (
        client.patch(
            API + "/users/me/onboarding",
            headers=owner,
            json={
                "display_name": "Network test",
                "niche": "Testing",
                "languages": ["hi"],
                "location": "Delhi",
                "audience_fit": "hardware",
                "post_rate_inr": 12000,
                "publish_rate": True,
            },
        ).status_code
        == 200
    )
    params = dict(
        q="Network test",
        niche="test",
        platform="YOUTUBE",
        language="hi",
        location="delhi",
        audience_fit="hardware",
        follower_tier="NANO",
        pricing_tier="12000_39999",
        min_avg_views=100,
    )
    directory = client.get(API + "/creators", params=params, headers=buyer)
    assert directory.status_code == 200 and [d["id"] for d in directory.json()] == [creator]
    assert directory.json()[0]["engagement_rate"] is None
    profile = client.get(API + f"/creators/{creator}", headers=buyer).json()
    assert profile["months"][0]["median_views"] == 123 and "audience_insights" not in profile
    assert (
        client.get(API + "/creators", params={**params, "min_engagement": 0}, headers=buyer).json()
        == []
    )
    assert (
        client.get(API + "/creators", params={**params, "min_avg_views": 124}, headers=buyer).json()
        == []
    )
    request = API + f"/creators/{creator}/consent-requests/AUDIENCE_DEMOGRAPHICS"
    assert client.post(request, headers=buyer).status_code == 202
    assert client.get(API + "/privacy/requests", headers=owner).json()[0]["grantee_org_id"] == brand
    assert not view(buyer)["has_private_consent"]
    public = view(buyer)
    assert "audience_insights" not in public and "private_analytics" not in public
    assert public["strongest_platform"] == "YOUTUBE"
    assert public["public_activity"][0]["performance"]["median_views"] == 123
    a = allow(brand, "AUDIENCE_DEMOGRAPHICS")
    assert not client.get(API + "/privacy/requests", headers=owner).json()
    assert view(buyer)["has_private_consent"] and not view(buyer)["has_analytics_consent"]
    assert "private_analytics" not in view(buyer)
    b = allow(brand, "PRIVATE_ANALYTICS")
    allow(agency, "PRIVATE_ANALYTICS")
    assert view(buyer)["audience_insights"][0]["segments"][0]["viewer_percentage"] == 12.5
    assert view(buyer)["private_analytics"][0]["history"][0]["views"] == 123
    assert view(buyer)["influencer_intel"] is None
    assert "audience_insights" not in view(agent)
    assert client.delete(CONSENTS + "/" + a, headers=buyer).status_code == 403
    assert client.delete(CONSENTS + "/" + a, headers=owner).status_code == 204
    assert "audience_insights" not in view(buyer)
    assert client.delete(CONSENTS + "/" + b, headers=owner).status_code == 204
    assert view(buyer) == public and view(agent)["private_analytics"]
    path = SOCIAL + "/accounts/" + aid
    assert client.delete(path, headers=buyer).status_code == 403
    assert client.delete(path, headers=owner).json()["provider_revocation"] == "CONFIRMED"
    assert calls[-1] == "/revoke"
    assert asyncio.run(social_sync({}, aid)) == "SKIPPED"
    assert not view(owner)["accounts"] and not view(agent)["private_analytics"]
    asyncio.run(inspect(True))


@pytest.mark.integration
def test_professional_instagram_rate_limit(client, monkeypatch, caplog):
    uid, owner = login(client, "INFLUENCER")
    _, buyer = login(client, "BRAND")
    client.patch(API + "/users/me/onboarding", headers=owner, json={"visibility": "PUBLIC"})
    secret = secrets.token_urlsafe()
    limited = False

    def provider(req):
        if limited:
            return httpx.Response(429, json={"error": "quota"})
        path = req.url.path
        if req.url.host == "api.instagram.com":
            assert req.headers["content-type"].startswith("multipart/form-data")
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "access_token": secret,
                            "permissions": "instagram_business_basic,"
                            "instagram_business_manage_insights",
                        }
                    ]
                },
            )
        if path.endswith("/access_token"):
            return httpx.Response(200, json={"access_token": secret, "expires_in": 200000})
        if path.endswith("/me"):
            return httpx.Response(
                200, json={"username": "fixture", "account_type": "MEDIA_CREATOR", "id": "201"}
            )
        if path.endswith("/media"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"id": "123", "media_type": "VIDEO", "timestamp": "2025-03-01T12:00:00Z"}
                    ]
                },
            )
        if "/123/" in path:
            return httpx.Response(
                200, json={"data": [{"name": "views", "values": [{"value": 20}]}]}
            )
        return httpx.Response(200, json={"data": []})

    configure(monkeypatch, "INSTAGRAM", provider)
    caplog.set_level("INFO", logger="httpx")
    state = start(client, owner, "instagram")["state"][0]
    aid = finish(client, "instagram", state).json()["id"]
    assert asyncio.run(social_sync({}, aid)) == "SYNCED"
    public = client.get(API + f"/creators/{uid}/passport", headers=buyer).json()
    assert "private_analytics" not in public
    assert public["public_activity"][0]["performance"] is None
    own = client.get(API + f"/creators/{uid}/passport", headers=owner).json()
    assert own["private_analytics"][0]["history"][0]["views"] == 20
    profile = client.get(API + f"/creators/{uid}", headers=buyer).json()
    assert profile["avg_views"] is None and profile["months"][0]["median_views"] is None
    limited = True
    assert asyncio.run(social_sync({}, aid)) == "RATE_LIMITED"
    runs = client.get(SOCIAL + "/sync-runs", headers=owner).json()
    assert runs[0]["status"] == "RATE_LIMITED" and runs[1]["post_count"] == 1
    assert secret not in caplog.text and state not in caplog.text
    assert (
        client.delete(SOCIAL + "/accounts/" + aid, headers=owner).json()["status"] == "DISCONNECTED"
    )


@pytest.mark.integration
def test_callback_requires_original_browser_and_live_session(client, monkeypatch):
    _, owner = login(client, "INFLUENCER")

    def unexpected(req):
        pytest.fail("An invalid callback reached a provider")

    configure(monkeypatch, "YOUTUBE", unexpected)
    state = start(client, owner, "youtube")["state"][0]
    cookie = client.cookies.get("sir_oauth_YOUTUBE")
    client.cookies.clear()
    assert finish(client, "youtube", state).status_code == 400
    client.cookies.set("sir_oauth_YOUTUBE", cookie, path="/api/v1/social")
    assert client.post(API + "/auth/logout", headers=owner).status_code == 204
    assert finish(client, "youtube", state).status_code == 401


@pytest.mark.integration
@pytest.mark.parametrize("role", ["BRAND", "AGENCY"])
def test_org_owner_sync(client, monkeypatch, role):
    _, org = login(client, role)
    _, other = login(client, role)
    channel = uuid4().hex

    def provider(req):
        if req.method == "POST":
            return httpx.Response(200, json={"access_token": "test-only"})
        return httpx.Response(200, json={"sub": channel, "name": "test"})

    configure(monkeypatch, "LINKEDIN", provider)
    state = start(client, org, "linkedin")["state"][0]
    row = finish(client, "linkedin", state).json()
    aid = row["id"]
    auth = client.post(SOCIAL + "/linkedin/connect?browser=true", headers=org).json()
    state = parse_qs(urlsplit(auth["authorization_url"]).query)["state"][0]
    redirect = client.get(
        SOCIAL + "/linkedin/callback",
        params={"state": state, "code": "test-only"},
        follow_redirects=False,
    )
    assert redirect.status_code == 303 and redirect.headers["location"].endswith(
        "/connect-accounts?result=CONNECTED"
    )
    assert state not in redirect.headers["location"]
    assert client.get(SOCIAL + "/accounts", headers=org).json()[0]["id"] == aid
    path = SOCIAL + "/accounts/" + aid
    assert not client.get(SOCIAL + "/accounts", headers=other).json()
    assert client.post(path + "/sync", headers=other).status_code == 403
    assert client.delete(path, headers=other).status_code == 403

    async def enqueue(self, name, key, **kwargs):
        assert name == "social_sync" and key == aid
        return True

    monkeypatch.setattr("backend.app.api.v1.social.ArqRedis.enqueue_job", enqueue)
    assert client.post(path + "/sync", headers=org).json() == {"status": "QUEUED"}
    assert asyncio.run(social_sync({}, aid)) == "SYNCED"
    assert client.delete(path, headers=org).status_code == 200


@pytest.mark.parametrize("p", ["FACEBOOK", "LINKEDIN", "TIKTOK"])
def test_optional_read_only_capabilities(monkeypatch, p):
    def provider(req):
        if req.method == "POST" and not req.url.path.endswith("video/list/"):
            return httpx.Response(200, json={"access_token": "test-only"})
        if p == "TIKTOK":
            if req.method == "GET":
                return httpx.Response(
                    200, json={"data": {"user": {"open_id": "t", "display_name": "test"}}}
                )
            return httpx.Response(
                200, json={"data": {"videos": [{"id": "v", "create_time": 1735689600}]}}
            )
        return httpx.Response(200, json={"sub": "li", "id": "fb", "name": "test"})

    configure(monkeypatch, p, provider)

    async def exercise():
        async with connectors.social_client() as http:
            provider = PROVIDERS[Platform(p)](SocialSettings(), http)
            tokens = await provider.exchange_code("test", "verifier")
            profile = await provider.fetch_profile(tokens.access)
            result = await provider.fetch_recent_media_insights(tokens.access, profile)
            assert profile.name == "test" and result.audience is None
            assert len(result.media) == int(p == "TIKTOK")
            assert all(m.views is m.likes is None for m in result.media)

    asyncio.run(exercise())
