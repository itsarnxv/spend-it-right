import os
import socket

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app

requires_services = pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION") != "1", reason="Requires live Postgres and Redis"
)


def test_health_when_dependencies_are_unavailable() -> None:
    # Reserve a non-listening loopback port so the real clients cannot connect.
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        port = unused.getsockname()[1]
        config = Settings(
            database_url=f"postgresql+asyncpg://test@127.0.0.1:{port}/test",
            redis_url=f"redis://127.0.0.1:{port}/0",
        )
        with TestClient(create_app(config)) as client:
            response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "status": "degraded",
        "postgres": "unavailable",
        "redis": "unavailable",
    }


@pytest.mark.integration
@requires_services
def test_health_with_live_dependencies() -> None:
    with TestClient(create_app()) as client:
        result = client.get("/api/v1/health")
    assert result.status_code == 200
    assert result.json() == {"status": "healthy", "postgres": "ok", "redis": "ok"}


@pytest.mark.integration
@requires_services
def test_redis_stays_visible_during_a_database_outage() -> None:
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        port = unused.getsockname()[1]
        config = Settings(database_url=f"postgresql+asyncpg://test@127.0.0.1:{port}/test")
        with TestClient(create_app(config)) as client:
            result = client.get("/api/v1/health")
    assert result.status_code == 503
    assert result.json() == {"status": "degraded", "postgres": "unavailable", "redis": "ok"}
