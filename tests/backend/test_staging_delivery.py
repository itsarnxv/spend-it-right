"""Staging exercises use their own service, keys and disposable PostgreSQL database."""

import asyncio
import os
from types import SimpleNamespace

import pytest

from backend.scripts.check_oauth_readiness import check
from backend.scripts.validate_staging_delivery import validate
from ml_engine.data.ingest import read_csv
from ml_engine.data.splits import Split
from ml_engine.scripts.evaluate_validation_suite import partition, verify_plan


@pytest.fixture(scope="module")
def delivery():
    if os.getenv("RUN_INTEGRATION") != "1":
        pytest.skip("Requires loopback PostgreSQL and Redis")
    return validate()


@pytest.mark.integration
def test_staging_publication(delivery):
    assert delivery["publication"] == dict(
        corrupt=409, inactive=409, denied_roles=3, promoted=200, audit_rows=1, predictions=2
    )


@pytest.mark.integration
def test_staging_webhook(delivery):
    result = delivery["webhook"]
    assert result["tampered"] == result["expired"] == 401
    assert result["nonce_conflict"] == result["mismatched_utm"] == 409
    assert result["accepted"] == 200 and result["duplicate"] == "200 no-op"
    assert result["purchases"] == 1 and result["revenue"] == "1234.56"
    assert 0 <= result["views_regret"] <= 1


def test_read_only_preflight():
    report = asyncio.run(check())
    assert report["AES-256-GCM"] == "PASS"
    providers = report["providers"]
    assert providers["youtube"]["pkce"] == "S256 PASS"
    assert all(p["state_cookie_and_replay"] == "PASS" for p in providers.values())


def test_diagnostic_boundaries(competition_format_csv):
    train, early, late, origin = partition(read_csv(competition_format_csv).rows)
    assert all(r.split == Split.TRAIN for r in train)
    assert all(r.split == Split.TUNING for r in early + late)
    assert max(r.published_at for r in early) < origin <= min(r.published_at for r in late)


def test_constraint_audit_rejects_budget_breach():
    pool = {i: SimpleNamespace(followers=5000, price=5000, exclusion=None) for i in range(4)}
    plan = SimpleNamespace(posts=dict.fromkeys(pool, 1), spend=20000)
    assert verify_plan(plan, 20000, pool) == 5
    with pytest.raises(ValueError, match="Invalid allocation"):
        verify_plan(plan, 19999, pool)
