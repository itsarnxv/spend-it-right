import secrets
from uuid import uuid4

import pytest
from test_campaigns import actor

from backend.app.services import planner

pytestmark = pytest.mark.integration


def test_command_admin(client, monkeypatch, planner_run):
    monkeypatch.setattr(planner, "REPORTS", planner_run[0] / "artifacts")
    uid, brand = actor(client, "BRAND")
    _, admin = actor(client, "ADMIN")
    _, creator = actor(client, "INFLUENCER")
    path = "/api/v1/agents/command"
    ops = "/api/v1/admin/operations"
    assert client.get(path, headers=creator).status_code == 403
    assert client.get(path + "?source=BENCHMARK_CSV", headers=brand).status_code == 403
    assert client.get(ops, headers=brand).status_code == 403
    result = client.get(path, headers=brand).json()
    assert len(result["agents"]) == 6
    for agent in ("trend_scout", "influencer_intel", "campaign_auditor"):
        entries = planner.REPORTS / agent / "history" / "DEMO_SEED"
        assert len(list(entries.glob("*.json"))) == 1
    assert len(result["reports"]["trend_scout"]["dates"]) == 5
    assert len(result["reports"]["campaign_auditor"]["per_alteration"]) == 3
    assert result["reports"]["influencer_intel"]["history_only"]["final_test"]["in_coverage_band"]
    assert not client.get(path + "?source=BENCHMARK_CSV", headers=admin).json()["reports"]
    state = client.get(ops, headers=admin).json()
    assert state["health"]["Redis"] == "ok" and state["health"]["PostgreSQL"] == "ok"
    assert client.post(ops + "/retry/social/" + str(uuid4()), headers=admin).status_code == 409
    users = "/api/v1/admin/users"
    target = users + "/" + uid
    assert client.patch(target, headers=brand, json={"active": False}).status_code == 403
    assert client.patch(target, headers=admin, json={"role": "ADMIN"}).status_code == 422
    assert (
        client.patch(
            target,
            headers=admin,
            json={"decision": "VERIFIED", "evidence": "integration fixture only"},
        ).status_code
        == 204
    )
    assert client.get("/api/v1/settings", headers=brand).json()["review"] == "VERIFIED"
    assert client.patch(target, headers=admin, json={"active": False}).status_code == 204
    assert client.get(path, headers=brand).status_code == 401
    assert client.get(users + "?pending=true", headers=admin).status_code == 200
    assert client.patch(target, headers=admin, json={"role": "AGENCY"}).status_code == 422
    staff, _ = actor(client, "AGENCY")
    assert (
        client.patch(users + "/" + staff, headers=admin, json={"role": "BRAND"}).status_code == 403
    )
    other, _ = actor(client, "INFLUENCER")
    assert (
        client.patch(users + "/" + other, headers=admin, json={"role": "BRAND"}).status_code == 204
    )


def test_settings_security(client):
    settings = "/api/v1/settings"
    email = uuid4().hex + "@example.org"
    password = secrets.token_urlsafe()
    payload = dict(email=email, password=password)
    assert (
        client.post("/api/v1/auth/register", json={**payload, "role": "BRAND"}).status_code == 201
    )

    def login():
        return {
            "Authorization": "Bearer "
            + client.post("/api/v1/auth/login", json=payload).json()["access_token"]
        }

    first = login()
    owner = login()
    _, agency = actor(client, "AGENCY")
    _, creator = actor(client, "INFLUENCER")
    assert (
        client.patch(
            settings, json={"name": "Brand", "confidence": 75, "alerts": False}, headers=owner
        ).status_code
        == 204
    )
    assert client.patch(settings, json={"confidence": 101}, headers=owner).status_code == 422
    assert (
        client.patch(
            settings,
            json={
                "timezone": "Asia/Kolkata",
                "language": "hi",
                "photo": "https://example.org/me.png",
            },
            headers=owner,
        ).status_code
        == 204
    )
    assert (
        client.patch(
            settings, json={"timezone": "Nowhere/Invalid", "language": "en"}, headers=owner
        ).status_code
        == 422
    )
    data = client.get(settings, headers=owner)
    assert data.json()["account"]["language"] == "hi"
    assert "password" not in data.text and data.json()["preferences"]["confidence"] == 75
    team = settings + "/team"
    assert client.get(team, headers=creator).status_code == 403
    key = client.post(team, headers=agency, json={"email": email, "access": "VIEWER"}).json()["id"]
    assert client.post(team + "/" + key + "/accept", headers=agency).status_code == 403
    assert client.post(team + "/" + key + "/accept", headers=owner).status_code == 204
    assert client.get(team, headers=agency).json()[0]["accepted"]
    assert (
        client.post(
            settings + "/requests",
            headers=owner,
            json={"kind": "DELETION", "message": "Please review"},
        ).status_code
        == 201
    )
    url = settings + "/security"
    new = secrets.token_urlsafe()
    assert (
        client.post(
            url, headers=owner, json=dict(password=password, action="PASSWORD", new_password=new)
        ).status_code
        == 204
    )
    assert client.get(settings, headers=first).status_code == 401
    body = dict(password=new, confirmation="wrong", action="DELETE")
    assert client.post(url, headers=owner, json=body).status_code == 422
    body["confirmation"] = "DELETE"
    assert client.post(url, headers=owner, json=body).status_code == 204
    assert client.get(settings, headers=owner).status_code == 401
