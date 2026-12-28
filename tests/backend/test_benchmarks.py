import asyncio
import json
import secrets
import subprocess
import sys
from uuid import uuid4

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from backend.app.models import CreatorProfile, Post, SecurityAuditLog, User
from backend.app.models.benchmarks import BenchmarkDataset, BenchmarkPost
from backend.app.schemas.auth import NewAccount
from backend.app.services.benchmarks import load_training_rows, persist
from backend.scripts.create_admin import provision
from ml_engine.data.ingest import read_csv
from ml_engine.data.splits import Split
from ml_engine.data.synthetic_benchmark import generate_csv

pytestmark = pytest.mark.integration
URL = "/api/v1/admin/benchmarks/ingest"


def access(client, admin):
    credentials = {"email": f"{uuid4().hex}@example.com", "password": secrets.token_urlsafe(24)}
    if admin:
        asyncio.run(provision(NewAccount(**credentials)))
    else:
        assert (
            client.post("/api/v1/auth/register", json={**credentials, "role": "BRAND"}).status_code
            == 201
        )
    result = client.post("/api/v1/auth/login", json=credentials)
    assert result.status_code == 200
    return {"Authorization": "Bearer " + result.json()["access_token"]}


def upload(client, headers, data, *, dry_run=False):
    return client.post(
        URL,
        headers=headers,
        params={"dry_run": dry_run},
        files={"file": ("fixture.csv", data, "text/csv")},
    )


def test_trend_scout_benchmark_requires_admin_without_demo_fallback(client, monkeypatch, tmp_path):
    from backend.app.api.v1 import trend_scout

    monkeypatch.setattr(trend_scout, "REPORTS", tmp_path)
    url = "/api/v1/agents/trend-scout/trends/evaluation?source=BENCHMARK_CSV"
    assert client.get(url, headers=access(client, False)).status_code == 403
    assert client.get(url, headers=access(client, True)).status_code == 503


def inspect_database(url, operation):
    async def run():
        engine = create_async_engine(url, hide_parameters=True)
        try:
            async with AsyncSession(engine) as db:
                return await operation(db)
        finally:
            await engine.dispose()

    return asyncio.run(run())


async def counts(db):
    return [
        await db.scalar(select(func.count()).select_from(table))
        for table in (User, CreatorProfile, Post, BenchmarkDataset, BenchmarkPost)
    ]


def test_intel_reports_require_admin_for_benchmarks(client, monkeypatch, tmp_path):
    from backend.app.api.v1 import influencer_intel

    monkeypatch.setattr(influencer_intel, "REPORTS", tmp_path)
    url = "/api/v1/agents/influencer-intel/evaluation?source=BENCHMARK_CSV"
    assert client.get(url, headers=access(client, False)).status_code == 403
    assert client.get(url, headers=access(client, True)).status_code == 503


def test_campaign_audits_require_admin_for_benchmarks(client, monkeypatch, tmp_path):
    from backend.app.api.v1 import campaign_auditor

    monkeypatch.setattr(campaign_auditor, "REPORTS", tmp_path)
    url = "/api/v1/agents/campaign-auditor/evaluation?source=BENCHMARK_CSV"
    assert client.get(url, headers=access(client, False)).status_code == 403
    assert client.get(url, headers=access(client, True)).status_code == 503


def test_authorization_and_invalid_uploads(client, migrated_url):
    assert upload(client, {}, b"").status_code == 401
    assert upload(client, access(client, False), b"").status_code == 403
    headers = access(client, True)
    before = inspect_database(migrated_url, counts)
    invalid = upload(client, headers, b"missing,headers\n")
    assert invalid.status_code == 422 and "missing_columns" in invalid.json()["report"]["errors"]
    demo = generate_csv()
    assert upload(client, headers, demo).status_code == 422
    dataset = read_csv(demo, demo=True)
    assert dataset.report.valid
    with pytest.raises(ValueError, match="BENCHMARK_CSV"):
        inspect_database(migrated_url, lambda db: persist(db, dataset))
    assert inspect_database(migrated_url, counts) == before


def test_api_cli_and_database_agree(client, migrated_url, competition_format_csv, tmp_path):
    data = competition_format_csv
    headers = access(client, True)
    before = inspect_database(migrated_url, counts)
    dry = upload(client, headers, data, dry_run=True)
    assert dry.status_code == 200 and dry.json()["report"]["valid"]
    assert inspect_database(migrated_url, counts) == before

    response = upload(client, headers, data)
    assert response.status_code == 200
    result = response.json()
    assert result["inserted_posts"] == 12000
    key = result["dataset_id"]
    assert key == dry.json()["dataset_id"]
    repeated = upload(client, headers, data)
    assert repeated.json()["already_imported"] and repeated.json()["inserted_posts"] == 0

    path = tmp_path / "format.csv"
    head, *rows = data.splitlines()
    path.write_bytes(b"\n".join([head, *reversed(rows), rows[0]]))
    command = [sys.executable, "-m", "ml_engine.data.ingest", "import", str(path)]
    retry = json.loads(subprocess.check_output(command))
    assert retry["dataset_id"] == key and retry["inserted_posts"] == 0
    assert retry["report"]["duplicates_removed"] == 1
    after = inspect_database(migrated_url, counts)
    assert after[:3] == before[:3]
    assert after[3:] == [before[3] + 1, before[4] + 12000]

    async def check(db):
        stored = (
            await db.execute(
                select(BenchmarkPost.split, func.count())
                .where(BenchmarkPost.dataset_id == key)
                .group_by(BenchmarkPost.split)
            )
        ).all()
        assert dict(stored) == result["report"]["split_counts"]
        assert set(await db.scalars(select(BenchmarkPost.data_source_type).distinct())) == {
            "BENCHMARK_CSV"
        }
        assert (
            await db.scalar(
                select(func.count())
                .select_from(SecurityAuditLog)
                .where(
                    SecurityAuditLog.action == "benchmark.imported",
                    SecurityAuditLog.metadata_json["dataset_id"].astext == key,
                )
            )
            == 1
        )
        train = await load_training_rows(db, key)
        assert train == tuple(r.record for r in read_csv(data).rows if r.split == Split.TRAIN)
        with pytest.raises(DBAPIError, match="cannot be edited"):
            await db.execute(
                update(BenchmarkPost)
                .where(BenchmarkPost.dataset_id == key)
                .values(published_at=BenchmarkPost.t_end)
            )
        await db.rollback()

    inspect_database(migrated_url, check)


def test_import_rolls_back_as_one_transaction(client, migrated_url, competition_format_csv):
    dataset = read_csv(competition_format_csv.replace(b"item 0,", b"changed caption,"))

    async def rollback(db):
        async with db.begin():
            result = await persist(db, dataset)
            assert result["inserted_posts"] == 12000
            await db.rollback()

    before = inspect_database(migrated_url, counts)
    inspect_database(migrated_url, rollback)
    assert inspect_database(migrated_url, counts) == before
