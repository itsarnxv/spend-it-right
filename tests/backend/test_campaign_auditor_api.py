import pytest

from backend.app.api.v1 import campaign_auditor
from backend.app.config import Settings
from ml_engine.agents.campaign_auditor.schemas import AuditResponse, Evaluation

ROOT = "/api/v1/agents/campaign-auditor"
URL = ROOT + "/audit/creators"
BRIEF = {"target_topics": ["speedrunning"], "target_audience": "gaming"}
KEY = "DEMO_SEED:0001"


@pytest.fixture
def audit_client(monkeypatch, auditor_run, signed_agent_client):
    root, _, _ = auditor_run
    monkeypatch.setattr(campaign_auditor, "REPORTS", root / "artifacts/campaign_auditor")
    config = Settings(
        database_url="postgresql+asyncpg://test@localhost/test", redis_url="redis://localhost/0"
    )
    with signed_agent_client(config) as client:
        yield client


def test_avoid_matches_and_mismatch_have_separate_evidence(audit_client):
    def audit(brief):
        response = audit_client.post(URL, json={"creator_ids": [KEY], "brief": brief})
        assert response.status_code == 200
        assert "captions" not in response.json()["candidates"][0]
        data = AuditResponse.model_validate_json(response.content)
        assert data.data_source_type == "DEMO_SEED"
        return data.candidates[0]

    aligned = audit({**BRIEF, "things_to_avoid": ["speedrun"]})
    assert aligned.brief_fit_score > 0 and aligned.hard_violation_score == 0
    mismatch = audit({"target_topics": ["unrelatedword"], "target_audience": ["xyzzy"]})
    assert mismatch.brief_fit_score == 0
    assert any(f.code == "BRIEF_MISMATCH" for f in mismatch.integrity_flags)
    rejected = audit({**BRIEF, "things_to_avoid": ["#SpeedRunning"]})
    assert rejected.brief_fit_score == 0 and rejected.hard_violation_score == 1
    assert any(
        f.code == "AVOID_LIST_CONFLICT" and "SpeedRunning" in f.evidence
        for f in rejected.integrity_flags
    )
    assert rejected.trust_risk_score == aligned.trust_risk_score == mismatch.trust_risk_score
    assert rejected.trust_status == aligned.trust_status
    assert not any(f.code == "AVOID_LIST_CONFLICT" for f in audit(BRIEF).integrity_flags)


def test_audit_response_and_report(audit_client, auditor_run):
    body = {"creator_ids": [KEY, "DEMO_SEED:0002"], "brief": BRIEF}
    result = audit_client.post(URL, json=body)
    assert result.status_code == 200
    assert [item["creator_id"] for item in result.json()["candidates"]] == body["creator_ids"]
    assert result.json() == audit_client.post("/api/v1/audit/creators", json=body).json()
    report = audit_client.get(ROOT + "/evaluation")
    assert report.status_code == 200
    assert Evaluation.model_validate_json(report.content) == auditor_run[2].evaluation
    assert result.json()["dataset_id"] == report.json()["dataset_id"]


def test_audit_rejects_invalid_or_unauthorized_requests(audit_client, monkeypatch, tmp_path):
    body = {"creator_ids": [KEY], "brief": BRIEF}
    for bad in (
        {"creator_ids": [KEY, KEY]},
        {"brief": {**BRIEF, "target_topics": []}},
        {"brief": {**BRIEF, "things_to_avoid": ["#"]}},
        {"unknown": "field"},
    ):
        assert audit_client.post(URL, json={**body, **bad}).status_code == 422
    assert audit_client.post(URL, json={**body, "creator_ids": ["unknown"]}).status_code == 404
    auth = audit_client.headers.pop("Authorization")
    assert audit_client.post(URL + "?source=BENCHMARK_CSV", json=body).status_code == 401
    audit_client.headers["Authorization"] = auth
    assert audit_client.post(URL + "?source=BENCHMARK_CSV", json=body).status_code == 403
    assert audit_client.post(URL + "?source=OAUTH_VERIFIED", json=body).status_code == 422
    monkeypatch.setattr(campaign_auditor, "REPORTS", tmp_path)
    assert audit_client.post(URL, json=body).status_code == 503
    (tmp_path / "DEMO_SEED.json").write_text("{}")
    assert audit_client.get(ROOT + "/evaluation").status_code == 503
