import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from backend.app.config import IntelligenceSettings, WebSettings, normalize_database_url
from backend.app.main import create_app
from backend.scripts.seed_demo_showcase import showcase_url
from tests.backend.test_auth import register

SITE = "https://ui.example"


def test_neon_and_aura(monkeypatch):
    raw = "postgres://ep-demo-pooler.example.neon.tech/spend_it_right_demo?sslmode=require&channel_binding=require"
    url = make_url(normalize_database_url(raw))
    assert url.drivername == "postgresql+asyncpg"
    assert dict(url.query) == {"ssl": "verify-full", "prepared_statement_cache_size": "0"}
    monkeypatch.setenv("SIR_CLOUD_DEMO", "1")
    monkeypatch.setenv("DATABASE_URL", raw)
    assert showcase_url() == url
    monkeypatch.setenv("DATABASE_URL", raw.replace("spend_it_right_demo", "neondb"))
    with pytest.raises(ValueError):
        showcase_url()
    monkeypatch.setenv("NEO4J_URI", "neo4j+s://example.neo4j.io")
    monkeypatch.setenv("NEO4J_USERNAME", "example")
    cfg = IntelligenceSettings(_env_file=None)
    assert cfg.neo4j_url == "neo4j+s://example.neo4j.io" and cfg.neo4j_user == "example"


def test_liveness_and_preflight(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", f" {SITE}/ , https://other.example/ ")
    with pytest.raises(ValueError):
        _ = WebSettings(cors_origins="*").origins
    with TestClient(create_app()) as client:
        assert client.get("/health").json() == {"status": "ok"}
        for origin in (SITE, "https://other.example", "https://evil.example"):
            result = client.options(
                "/api/v1/copilot/stream",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "authorization,content-type",
                },
            )
            if origin == "https://evil.example":
                assert (
                    result.status_code == 400
                    and "access-control-allow-origin" not in result.headers
                )
            else:
                assert result.headers["access-control-allow-origin"] == origin
                assert result.headers["access-control-allow-credentials"] == "true"


@pytest.mark.integration
def test_cross_site_session_and_sse(migrated_url, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("CORS_ORIGINS", SITE)
    monkeypatch.setenv("DATABASE_URL", migrated_url)
    monkeypatch.setenv("GROQ_API_KEY", "")
    with TestClient(
        create_app(),
        base_url="https://api.example",
        headers={"Origin": SITE, "Sec-Fetch-Site": "cross-site"},
    ) as client:
        data, _ = register(client, "BRAND")
        login = client.post("/api/v1/auth/login", json=data)
        assert login.status_code == 200
        cookie = login.headers["set-cookie"].lower()
        assert all(part in cookie for part in ("secure", "httponly", "samesite=none"))
        assert (
            client.post(
                "/api/v1/auth/refresh", headers={"Origin": "https://evil.example"}
            ).status_code
            == 403
        )
        refresh = client.post("/api/v1/auth/refresh")
        assert refresh.status_code == 200
        client.headers["Authorization"] = "Bearer " + refresh.json()["access_token"]
        stream = client.post(
            "/api/v1/copilot/stream",
            json={"message": "Explain this screen", "current_route": "/settings"},
        )
        assert stream.headers["content-type"].startswith("text/event-stream")
        assert stream.headers["access-control-allow-origin"] == SITE
        assert client.post("/api/v1/auth/logout").status_code == 204
