import json
import re
from uuid import uuid4

import pytest

from backend.app.core.screens import SCREENS, SNAPSHOT, permitted
from backend.app.models import Role
from tests.backend.test_campaigns import actor


def test_matrix():
    assert json.loads(SNAPSHOT.read_text(encoding="utf-8")) == SCREENS
    assert permitted(2, Role.ADMIN, "/login")
    assert not permitted(2, Role.ADMIN, "/register")
    assert not permitted(8, Role.INFLUENCER)
    assert not permitted(24, Role.AGENCY)


@pytest.mark.integration
def test_workspace_access(client):
    api = "/api/v1"
    uid, owner = actor(client, "INFLUENCER")
    _, other = actor(client, "INFLUENCER")
    _, brand = actor(client, "BRAND")
    _, agency = actor(client, "AGENCY")
    _, admin = actor(client, "ADMIN")

    def get(path, headers, status=200):
        res = client.get(api + path, headers=headers)
        assert res.status_code == status, (path, res.status_code)
        return res.json()

    for headers, role in (
        (owner, "INFLUENCER"),
        (agency, "AGENCY"),
        (brand, "BRAND"),
        (admin, "ADMIN"),
    ):
        data = get("/overview", headers)
        assert data["role"] == role and data["source"] == "OAUTH_VERIFIED"
        assert ("totals" in data) == (role != "INFLUENCER")
        get("/users/me/profile", headers)
        sync = get("/intelligence/status", headers)
        if role == "INFLUENCER":
            assert set(sync["sources"]) <= {"posts", "analytics"}
            assert all(p["creator_id"] == uid for p in sync["posts"])
        if role != "ADMIN":
            assert "runs" not in sync
        for item in SCREENS:
            if role not in item["roles"]:
                get(f"/screens/{item['number']}?path={item['path']}", headers, 403)
    for path in [
        "/ads",
        "/ads/filters",
        "/ads/competitor-comparison",
        "/graph/explore",
        "/creators",
        "/trustgate",
        "/admin/users/count",
        "/agents/trend-scout/trends/evaluation",
        "/agents/influencer-intel/evaluation",
        "/agents/campaign-auditor/evaluation",
    ]:
        get(path, owner, 403)
    get("/marketplace/opportunities", brand, 403)
    get("/social/providers", admin, 403)
    get("/trustgate", brand)
    get("/trustgate", agency)
    get("/marketplace/opportunities", agency)
    get("/ads", brand)
    get(f"/creators/{uid}/passport", other, 403)
    target = f"/screens/13?object_id={uid}"
    get(target, other, 403)
    get(target, brand, 403)
    get(target, owner)
    grant = client.post(
        api + "/privacy/consents",
        headers=owner,
        json={"grantee_org_id": get("/users/me", brand)["id"], "scope": "PRIVATE_ANALYTICS"},
    )
    assert grant.status_code == 201
    get(target, brand)
    get(target, agency, 403)
    assert (
        client.delete(api + "/privacy/consents/" + grant.json()["id"], headers=owner).status_code
        == 204
    )
    get(target, brand, 403)
    get("/screens/21?object_id=" + uid, brand, 403)
    for path in (
        "/products",
        "/campaigns",
        "/planner/optimize",
        "/audit/creators",
        "/agents/campaign-auditor/audit/creators",
    ):
        assert client.post(api + path, headers=owner, json={}).status_code == 403, path


@pytest.mark.integration
def test_no_anonymous_workspace_routes(client):
    public = {
        "/health",
        "/api/v1/health",
        "/api/v1/auth/register",
        "/api/v1/auth/login",
        "/api/v1/auth/google/challenge",
        "/api/v1/auth/google/login",
        "/api/v1/auth/forgot-password",
        "/api/v1/products/{product_id}/trust-passport",
        "/api/v1/products/{product_id}/truth-reviews",
        "/api/v1/social/{name}/callback",
        "/api/v1/track/t/{short_code}",
        "/api/v1/track/{short_code}",
        "/t/{short_code}",
        "/api/v1/webhooks/conversions",
    }
    errors = []
    for template, methods in client.app.openapi()["paths"].items():
        if template in public:
            continue
        path = re.sub(r"{[^}]+}", str(uuid4()), template)
        for method in methods:
            response = client.request(method, path)
            if response.status_code != 401:
                errors.append((method, template, response.status_code))
    assert not errors


def test_sensitive_request_logs():
    import logging

    from backend.app.connectors.base import RedactOAuth

    for text in ("refresh_token=", "access_token=", "Bearer ", "otpauth://"):
        record = logging.LogRecord("httpx", logging.INFO, "", 1, "%ssecret", (text,), None)
        assert RedactOAuth().filter(record)
        assert "secret" not in record.getMessage()
