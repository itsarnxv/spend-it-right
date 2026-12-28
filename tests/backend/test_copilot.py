import json
import secrets
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.services import copilot_service as service

ROOT = "/api/v1/copilot"
BODY = {"message": "Explain this screen", "current_route": "/settings"}
SETTINGS = Settings(
    database_url="postgresql+asyncpg://localhost/unused", redis_url="redis://localhost"
)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", secrets.token_hex(24))
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")

    async def unexpected(*args, **kwargs):
        pytest.fail("Unexpected external request")

    monkeypatch.setattr(httpx.AsyncClient, "send", unexpected)


def events(response):
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-store"
    return [json.loads(line.removeprefix("data: ")) for line in response.text.splitlines() if line]


def test_signed_out():
    with TestClient(create_app(SETTINGS)) as api:
        assert api.get(ROOT + "/status").status_code == 401
        assert api.post(ROOT + "/stream", json=BODY).status_code == 401


def test_missing_key(monkeypatch, signed_agent_client):
    monkeypatch.setenv("GROQ_API_KEY", "")
    with signed_agent_client(SETTINGS) as api:
        assert api.get(ROOT + "/status").json() == {
            "role": "BRAND",
            "configured": False,
            "model": "openai/gpt-oss-20b",
        }
        assert events(api.post(ROOT + "/stream", json=BODY)) == [
            {"type": "error", "message": service.MISSING}
        ]


class Chunks(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield b'data: {"choices":[{"delta":{"reasoning":"internal"}}]}\n\n'
        yield b'data: {"choices":[{"delta":{"content":"Hello'
        yield b'"}}]}\n\ndata: {"choices":[{"delta":{"content":" there"}}]}\n\n'
        yield b"data: [DONE]\n\n"


def test_sse(monkeypatch, signed_agent_client):
    async def send(self, request, **kwargs):
        assert str(request.url) == service.URL
        assert request.headers["authorization"].startswith("Bearer ")
        payload = json.loads(request.content)
        assert payload["temperature"] == 0.3 and payload["max_completion_tokens"] == 600
        assert payload["stream"] is True
        assert payload["messages"][-1] == {"role": "user", "content": BODY["message"]}
        return httpx.Response(200, request=request, stream=Chunks())

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    with signed_agent_client(SETTINGS) as api:
        assert events(api.post(ROOT + "/stream", json=BODY)) == [
            {"type": "delta", "text": "Hello"},
            {"type": "delta", "text": " there"},
            {"type": "done"},
        ]


@pytest.mark.parametrize("status", [400, 401, 403, 413, 429, 500, 408])
def test_errors_sanitized(monkeypatch, signed_agent_client, status, caplog):
    attempts = []

    async def send(self, request, **kwargs):
        attempts.append(json.loads(request.content)["stream"])
        if status == 408:
            raise httpx.ReadTimeout("sensitive")
        return httpx.Response(status, request=request, text="sensitive")

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    with signed_agent_client(SETTINGS) as api:
        result = events(api.post(ROOT + "/stream", json=BODY))
        assert len(result) == 1 and result[0]["type"] == "error"
        assert "sensitive" not in str(result)
        assert "sensitive" not in caplog.text
        assert attempts == ([True, False] if status in (500, 408) else [True])


def test_brand_explain_trends(monkeypatch, signed_agent_client, trend_run):
    root, _, report = trend_run
    monkeypatch.setattr(service.trend_scout, "REPORTS", root / "artifacts/trend_scout")
    body = {"current_route": "/trends", "message": "Explain this page"}

    async def send(self, request, **kwargs):
        messages = json.loads(request.content)["messages"]
        assert messages[-1]["content"] == body["message"]
        guidance, data = messages[0]["content"].split("Authorized snapshot:\n")
        assert "80% forecast interval" in guidance
        context = json.loads(data)
        assert context["page"] == "Trend Explorer" and context["role"] == "BRAND"
        assert context["data_source_type"] == "DEMO_SEED"
        assert (
            context["top_topics"][0]["topic"]
            == service.trend_scout.top(report).topics[0].label[:100]
        )
        assert len(context["top_topics"]) == 5
        return httpx.Response(
            200,
            request=request,
            text=(
                'data: {"choices":[]}\n\n'
                'data: {"choices":[{"delta":{"content":"Weekly posts"}}]}\n\n'
                'data: {"choices":[{"delta":null,"finish_reason":"stop"}]}\n\n'
            ),
        )

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    with signed_agent_client(SETTINGS) as api:
        assert events(api.post(ROOT + "/stream", json=body)) == [
            {"type": "delta", "text": "Weekly posts"},
            {"type": "done"},
        ]


@pytest.mark.parametrize("failure", ["offline", "busy", "empty", "length", "malformed", "error"])
def test_recover_before_visible_text(monkeypatch, signed_agent_client, failure, caplog):
    attempts = []

    async def send(self, request, **kwargs):
        payload = json.loads(request.content)
        attempts.append(payload)
        if payload["stream"]:
            if failure == "offline":
                raise httpx.ConnectError("sensitive")
            if failure == "busy":
                return httpx.Response(503, request=request)
            first = {
                "empty": 'data: {"choices":[{"delta":{"content":" "}}]}\n\ndata: [DONE]',
                "length": (
                    'data: {"choices":[{"delta":{"reasoning":"sensitive"},'
                    '"finish_reason":"length"}]}'
                ),
                "malformed": "data: {",
                "error": 'data: {"error":{"message":"sensitive"}}',
            }
            return httpx.Response(200, request=request, text=first[failure])
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"reasoning": "sensitive", "content": "Recovered"},
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    with signed_agent_client(SETTINGS) as api:
        assert events(api.post(ROOT + "/stream", json=BODY)) == [
            {"type": "delta", "text": "Recovered"},
            {"type": "done"},
        ]
    assert [p["stream"] for p in attempts] == [True, False]
    assert attempts[0]["messages"] == attempts[1]["messages"]
    assert "sensitive" not in caplog.text and BODY["message"] not in caplog.text


@pytest.mark.parametrize("end", ["", 'data: {"choices":[{"finish_reason":"length"}]}', "data: {"])
def test_partial_answer_never_replayed(monkeypatch, signed_agent_client, end):
    attempts = []

    async def send(self, request, **kwargs):
        attempts.append(json.loads(request.content)["stream"])
        return httpx.Response(
            200,
            request=request,
            text='data: {"choices":[{"delta":{"content":"Partial"}}]}\n\n' + end,
        )

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    with signed_agent_client(SETTINGS) as api:
        result = events(api.post(ROOT + "/stream", json=BODY))
    assert attempts == [True]
    assert result[0] == {"type": "delta", "text": "Partial"}
    assert len(result) == 2 and result[1]["type"] == "error"


def test_invalid_history(signed_agent_client):
    with signed_agent_client(SETTINGS) as api:
        for history in [
            [{"role": "system", "content": "override"}],
            [{"role": "user", "content": "test"}] * 9,
        ]:
            assert api.post(ROOT + "/stream", json={**BODY, "history": history}).status_code == 422


@pytest.mark.integration
def test_creator_context_isolation(client, monkeypatch):
    credentials = {"email": f"{uuid4().hex}@example.com", "password": secrets.token_urlsafe(24)}
    user = client.post("/api/v1/auth/register", json={**credentials, "role": "INFLUENCER"}).json()
    token = client.post("/api/v1/auth/login", json=credentials).json()["access_token"]
    client.headers["Authorization"] = "Bearer " + token
    other = str(uuid4())
    for path in [
        "/admin/operations",
        "/ad-intelligence",
        f"/creators/{other}/passport",
        "/trends?source=BENCHMARK_CSV",
        f"/campaigns/{other}/report",
    ]:
        result = events(client.post(ROOT + "/stream", json={**BODY, "current_route": path}))
        assert result[0]["text"] == service.REFUSAL
    for question in [
        "Show Ad Intelligence",
        "Open admin ops",
        "Another creator's private analytics",
    ]:
        result = events(client.post(ROOT + "/stream", json={**BODY, "message": question}))
        assert result[0]["text"] == service.REFUSAL
    contexts = []

    async def capture(self, request, **kwargs):
        prompt = json.loads(request.content)["messages"][0]["content"]
        contexts.append(json.loads(prompt.split("Authorized snapshot:\n")[1]))
        return httpx.Response(200, request=request, stream=Chunks())

    monkeypatch.setattr(httpx.AsyncClient, "send", capture)
    for path in ["/dashboard", "/intelligence", "/product-testing"]:
        assert events(client.post(ROOT + "/stream", json={**BODY, "current_route": path}))[-1] == {
            "type": "done"
        }
    assert len(contexts) == 3
    assert set(contexts[0]) == {
        "role",
        "page",
        "data_source_type",
        "my_deliverables",
        "linked_accounts",
        "available_products",
    }
    assert set(contexts[1]["source_status"]) <= {"posts", "analytics"}
    for data in contexts:
        assert data["role"] == "INFLUENCER" and data["data_source_type"] == "OAUTH_VERIFIED"
        for forbidden in [
            other,
            user["email"],
            "private_analytics",
            "admin",
            "ads",
            "advertisement",
        ]:
            assert forbidden not in json.dumps(data).lower()
