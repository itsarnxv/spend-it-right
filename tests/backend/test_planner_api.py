import asyncio
import secrets
from time import perf_counter
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.services import planner
from ml_engine.planner.catalog import RateCards
from ml_engine.planner.explainer import Optimize
from ml_engine.planner.tune_weights import publish
from tests.backend.accounts import create_officer

BASE = "/api/v1/planner"
BODY = {
    "brief": {"target_topics": ["speedrunning"], "target_audience": "gaming"},
    "budget": 1000000,
}


def login(client, role="BRAND"):
    creds = {"email": f"{uuid4().hex}@example.com", "password": secrets.token_urlsafe(24)}
    registration = (
        create_officer(client, creds)
        if role == "AGENCY"
        else client.post("/api/v1/auth/register", json={**creds, "role": role})
    )
    assert registration.status_code == 201
    response = client.post("/api/v1/auth/login", json=creds)
    assert response.status_code == 200
    return registration.json()["id"], {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture
def reports(planner_run, monkeypatch):
    root, _, catalog = planner_run
    monkeypatch.setattr(planner, "REPORTS", root / "artifacts")
    return catalog


def test_integration_with_three_agents_and_custom_rates(reports):
    request = Optimize(**BODY, objective="BRIEF_ALIGNED")
    cs, _, _ = planner.pool(request, "DEMO_SEED")
    eligible = [c for c in cs if not c.exclusion]
    assert len(eligible) >= 4
    cards = {c.creator_id: {"post": 18000} for c in eligible[:4]}
    rates = RateCards(
        dataset_id=reports.validation.dataset_id, data_source_type="DEMO_SEED", custom_rates=cards
    )
    publish(planner.REPORTS / "planner/DEMO_SEED.rates.json", rates)
    custom = Optimize(**{**BODY, "budget": 72000}, pricing_mode="MARKETPLACE_CUSTOM")
    decision = planner.recommend(custom, "DEMO_SEED")
    assert decision.recommendation.total_spend == 72000
    assert {a.creator_id for a in decision.recommendation.allocations} == set(cards)
    assert all(a.price_per_post == 18000 for a in decision.recommendation.allocations)
    avoid = Optimize(**{**BODY, "brief": {**BODY["brief"], "things_to_avoid": ["gaming"]}})
    blocked, _, _ = planner.pool(avoid, "DEMO_SEED")
    assert next(c for c in blocked if c.creator_id == "DEMO_SEED:0001").avoid_conflict


def test_planner_rejects_stale_data_and_missing_rates(reports, tmp_path, monkeypatch):
    from fastapi import HTTPException

    original_read = planner.read
    with monkeypatch.context() as patch:

        def stale(model, folder, source, suffix=""):
            result = original_read(model, folder, source, suffix)
            if folder == "planner":
                result = result.model_copy(deep=True)
                result.validation.dataset_id = "0" * 64
            return result

        patch.setattr(planner, "read", stale)
        with pytest.raises(HTTPException, match="matching agent snapshots"):
            planner.recommend(Optimize(**BODY), "DEMO_SEED")
    monkeypatch.setattr(planner, "REPORTS", tmp_path)
    with pytest.raises(HTTPException) as missing:
        planner.recommend(Optimize(**BODY), "DEMO_SEED")
    assert missing.value.status_code == 503
    assert reports.validation.data_source_type == "DEMO_SEED"
    with pytest.raises(HTTPException) as missing_rates:
        planner.read(RateCards, "planner", "DEMO_SEED", ".rates")
    assert missing_rates.value.status_code == 503


@pytest.mark.integration
def test_approval_is_owner_only_and_immutable(client, reports, migrated_url):
    user, headers = login(client)
    _, other = login(client, "AGENCY")
    assert client.post(BASE + "/optimize", json=BODY).status_code == 401
    assert (
        client.post(BASE + "/optimize?source=BENCHMARK_CSV", json=BODY, headers=headers).status_code
        == 403
    )
    for budget in [1000000, 600000, 200000]:
        start = perf_counter()
        result = client.post(BASE + "/optimize", json={**BODY, "budget": budget}, headers=headers)
        elapsed = perf_counter() - start
        print(f"Planner INR {budget} in {elapsed:.3f}s")
        assert result.status_code == 200, result.text[:200]
        assert elapsed < 2
        decision = result.json()
        assert decision["status"] == "PENDING_APPROVAL" and decision["approver_id"] is None
        rec = decision["recommendation"]
        assert rec["total_spend"] + rec["unspent_reserve"] == budget
        assert rec["low_estimate"] <= rec["median_estimate"] <= rec["high_estimate"]
        assert len(rec["rejected_alternatives"]) == 5 and len(rec["sensitivity"]) == 2
        assert all(len(c["reasons"]) >= 3 for c in rec["allocations"])

    url = BASE + "/plans/" + decision["plan_id"]
    confirm = {"confirm": True}
    assert client.get(url, headers=other).status_code == 404
    assert client.post(url + "/approve", json=confirm, headers=other).status_code == 404
    for invalid in ({}, {"confirm": False}, {"confirm": 1}, {"confirm": True, "approver_id": user}):
        assert client.post(url + "/approve", json=invalid, headers=headers).status_code == 422
    assert client.get(url, headers=headers).json() == decision
    approved = client.post(url + "/approve", json=confirm, headers=headers)
    assert approved.status_code == 200
    data = approved.json()
    assert data["status"] == "ACTIVE" and data["approver_id"] == user and data["approved_at"]
    assert data["recommendation"] == rec
    assert client.get(url, headers=headers).json() == data
    assert client.post(url + "/approve", json=confirm, headers=headers).status_code == 409

    async def immutable():
        engine = create_async_engine(migrated_url)
        try:
            for statement in (
                "UPDATE planner_plans SET snapshot='{}' WHERE id=:key",
                "UPDATE plan_approvals SET snapshot='{}' WHERE plan_id=:key",
                "DELETE FROM plan_approvals WHERE plan_id=:key",
            ):
                with pytest.raises(DBAPIError, match="immutable"):
                    async with engine.begin() as conn:
                        await conn.execute(text(statement), {"key": UUID(data["plan_id"])})
        finally:
            await engine.dispose()

    asyncio.run(immutable())


@pytest.mark.integration
def test_simulation_infeasibility_and_no_caller_override(client, reports):
    _, headers = login(client, "AGENCY")
    assert (
        client.post(
            BASE + "/optimize", json={**BODY, "status": "ACTIVE"}, headers=headers
        ).status_code
        == 422
    )
    low = client.post(BASE + "/optimize", json={**BODY, "budget": 19000}, headers=headers)
    assert low.status_code == 422
    assert low.json()["detail"]["minimum_budget"] == 20000
    simulation = client.post(
        BASE + "/simulate",
        headers=headers,
        json={"brief": BODY["brief"], "budgets": [19000, 600000, 1000000]},
    )
    assert simulation.status_code == 200
    items = simulation.json()["scenarios"]
    assert items[0]["code"] == "InfeasibleBudgetError"
    assert [i["budget"] for i in items] == [19000, 600000, 1000000]
    assert all("plan_id" not in i for i in items)
    _, influencer = login(client, "INFLUENCER")
    assert client.post(BASE + "/optimize", json=BODY, headers=influencer).status_code == 403
