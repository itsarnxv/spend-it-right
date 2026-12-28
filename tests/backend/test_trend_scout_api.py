import pytest

from backend.app.api.v1 import trend_scout
from backend.app.config import Settings
from ml_engine.agents.trend_scout.schemas import Detail, Evaluation, Top

URL = "/api/v1/agents/trend-scout/trends"


@pytest.fixture
def scout_client(signed_agent_client):
    config = Settings(
        database_url="postgresql+asyncpg://test@localhost/test", redis_url="redis://localhost/0"
    )
    with signed_agent_client(config) as client:
        yield client


def test_scout_endpoints(scout_client, trend_run, monkeypatch):
    root, _, snapshot = trend_run
    monkeypatch.setattr(trend_scout, "REPORTS", root / "artifacts/trend_scout")
    response = scout_client.get(f"{URL}/top")
    assert response.status_code == 200
    top = Top.model_validate_json(response.content)
    assert top.data_source_type == "DEMO_SEED"
    assert top.model == "ARIMA(1,0,0)" and top.interval_level == 0.8
    assert len(top.topics) == 10
    catalog = scout_client.get(f"{URL}/catalog").json()
    assert len(catalog["topics"]) == top.topic_count
    assert catalog["topics"][0]["forecast"] == top.topics[0].forecast
    assert "evaluation" not in catalog
    assert top.topics == sorted(top.topics, key=lambda t: -t.growth_rate)
    for t in top.topics:
        assert sum(t.history[-8:]) >= 10 and t.eligible and t.growth_rate > 0
        assert t.growth_delta == pytest.approx(sum(t.forecast) - sum(t.history[-4:]))
        assert all(lo <= y <= hi for lo, y, hi in zip(t.lower, t.forecast, t.upper, strict=True))
    detail = scout_client.get(f"{URL}/{top.topics[0].topic_id}")
    assert detail.status_code == 200
    topic = Detail.model_validate_json(detail.content).topic
    assert topic.forecast == top.topics[0].forecast
    assert topic.related_creators[0].creator_id.startswith("DEMO_SEED:")
    assert not topic.brand_data_available and topic.related_brands == []
    report = scout_client.get(f"{URL}/evaluation")
    assert report.status_code == 200
    assert Evaluation.model_validate_json(report.content) == snapshot.evaluation
    assert scout_client.get(f"{URL}/9999").status_code == 404


def test_missing_or_mixed_snapshots_fail_closed(scout_client, tmp_path, monkeypatch, trend_run):
    monkeypatch.setattr(trend_scout, "REPORTS", tmp_path)
    assert scout_client.get(f"{URL}/top").status_code == 503
    auth = scout_client.headers.pop("Authorization")
    assert scout_client.get(f"{URL}/top?source=BENCHMARK_CSV").status_code == 401
    scout_client.headers["Authorization"] = auth
    assert scout_client.get(f"{URL}/top?source=BENCHMARK_CSV").status_code == 403
    assert scout_client.get(f"{URL}/top?source=OAUTH_VERIFIED").status_code == 422
    _, _, snapshot = trend_run
    path = tmp_path / "DEMO_SEED.json"
    path.write_text(snapshot.model_dump_json().replace("DEMO_SEED", "BENCHMARK_CSV", 1))
    assert scout_client.get(f"{URL}/evaluation").status_code == 503
    path.write_bytes(b"{")
    assert scout_client.get(f"{URL}/top").status_code == 503
