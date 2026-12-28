import pytest

from backend.app.api.v1 import influencer_intel
from backend.app.config import Settings
from ml_engine.agents.influencer_intel.schemas import CreatorForecast, Evaluation

BASE = "/api/v1/agents/influencer-intel"
CREATOR = "/creators/DEMO_SEED:0001/forecast"


@pytest.fixture
def intel_client(signed_agent_client):
    settings = Settings(
        database_url="postgresql+asyncpg://test@localhost/test", redis_url="redis://localhost/0"
    )
    with signed_agent_client(settings) as client:
        yield client


def test_api_forecast_and_metrics(monkeypatch, intel_run, intel_client):
    root, _, snapshot = intel_run
    monkeypatch.setattr(influencer_intel, "REPORTS", root / "artifacts/influencer_intel")
    response = intel_client.get(BASE + CREATOR)
    assert response.status_code == 200
    result = CreatorForecast.model_validate_json(response.content)
    assert result.creator_id == "DEMO_SEED:0001"
    assert result.data_source_type == "DEMO_SEED"
    assert result.usual_views is None and result.metric == "performance"
    expected = snapshot.forecasts[result.creator_id]
    assert result.pred_median == expected.pred_median
    assert result.drivers == expected.drivers
    assert result.context == "history_only"
    assert intel_client.get("/api/v1" + CREATOR).json() == response.json()
    report = intel_client.get(BASE + "/evaluation")
    assert report.status_code == 200
    assert Evaluation.model_validate_json(report.content) == snapshot.evaluation
    assert intel_client.get(BASE + "/creators/unknown/forecast").status_code == 404


def test_isolation_and_missing_snapshots(monkeypatch, tmp_path, intel_run, intel_client):
    monkeypatch.setattr(influencer_intel, "REPORTS", tmp_path)
    assert intel_client.get(BASE + CREATOR).status_code == 503
    auth = intel_client.headers.pop("Authorization")
    assert intel_client.get(BASE + CREATOR + "?source=BENCHMARK_CSV").status_code == 401
    intel_client.headers["Authorization"] = auth
    assert intel_client.get(BASE + CREATOR + "?source=BENCHMARK_CSV").status_code == 403
    assert intel_client.get(BASE + CREATOR + "?source=OAUTH_VERIFIED").status_code == 422
    _, _, snapshot = intel_run
    path = tmp_path / "DEMO_SEED.json"
    path.write_text(snapshot.model_dump_json().replace("DEMO_SEED", "BENCHMARK_CSV", 1))
    assert intel_client.get(BASE + "/evaluation").status_code == 503
    path.write_text("invalid")
    assert intel_client.get(BASE + CREATOR).status_code == 503
