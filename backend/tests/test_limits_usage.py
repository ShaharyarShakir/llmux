import json

import httpx
import respx
from fastapi.testclient import TestClient

from llmux.ratelimit import RateLimiter

ADMIN = {"Authorization": "Bearer test-admin-token-0123456789"}
CHAT_URL = "http://ollama.test/v1/chat/completions"
EMBED_URL = "http://ollama.test/v1/embeddings"
USAGE = {"prompt_tokens": 5, "completion_tokens": 7, "total_tokens": 12}
REPLY = {
    "id": "c1",
    "choices": [{"index": 0, "message": {"role": "assistant", "content": "hi"}}],
    "usage": USAGE,
}
BODY = {"model": "llmux-chat", "messages": [{"role": "user", "content": "hi"}]}


def totals(client: TestClient) -> list[dict]:
    return client.get("/admin/api/usage", headers=ADMIN).json()


def test_limiter_allows_up_to_the_limit_then_reports_the_wait() -> None:
    now = 0.0
    limiter = RateLimiter(2, window=60, clock=lambda: now)
    assert limiter.check(1) is None
    assert limiter.check(1) is None
    assert limiter.check(1) == 61
    assert limiter.check(2) is None  # another key has its own budget
    now = 60.0
    assert limiter.check(1) is None


def test_limiter_with_limit_zero_is_off() -> None:
    limiter = RateLimiter(0)
    assert all(limiter.check(1) is None for _ in range(100))


@respx.mock
def test_over_the_limit_gets_429_with_retry_after(api_client: TestClient) -> None:
    api_client.app.state.rate_limiter = RateLimiter(2)
    respx.post(CHAT_URL).respond(json=REPLY)
    for _ in range(2):
        assert api_client.post("/v1/chat/completions", json=BODY).status_code == 200
    response = api_client.post("/v1/chat/completions", json=BODY)
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limit_exceeded"
    assert int(response.headers["Retry-After"]) >= 1


def test_bad_key_is_not_counted_as_a_request(api_client: TestClient) -> None:
    api_client.app.state.rate_limiter = RateLimiter(1)
    bad = {"Authorization": "Bearer llmux_sk_wrong"}
    for _ in range(3):
        assert api_client.get("/v1/models", headers=bad).status_code == 401
    assert api_client.get("/v1/models").status_code == 200


@respx.mock
def test_chat_usage_is_recorded_per_key(api_client: TestClient) -> None:
    respx.post(CHAT_URL).respond(json=REPLY)
    api_client.post("/v1/chat/completions", json=BODY)
    api_client.post("/v1/chat/completions", json=BODY)
    assert totals(api_client) == [
        {
            "key_id": 1,
            "model": "llmux-chat",
            "requests": 2,
            "prompt_tokens": 10,
            "completion_tokens": 14,
        }
    ]


@respx.mock
def test_embedding_usage_is_recorded(api_client: TestClient) -> None:
    reply = {"data": [], "usage": {"prompt_tokens": 3, "total_tokens": 3}}
    respx.post(EMBED_URL).respond(json=reply)
    api_client.post("/v1/embeddings", json={"model": "llmux-embed", "input": "x"})
    [row] = totals(api_client)
    assert (row["model"], row["prompt_tokens"], row["completion_tokens"]) == (
        "llmux-embed",
        3,
        0,
    )


def sse(*events: dict) -> bytes:
    return b"".join(f"data: {json.dumps(e)}\n\n".encode() for e in events) + (
        b"data: [DONE]\n\n"
    )


@respx.mock
def test_stream_usage_is_recorded_and_hidden_unless_asked(
    api_client: TestClient,
) -> None:
    text = {"choices": [{"delta": {"content": "hi"}}]}
    last = {"choices": [], "usage": USAGE}
    route = respx.post(CHAT_URL).mock(
        side_effect=lambda _: httpx.Response(200, content=sse(text, last))
    )

    plain = api_client.post("/v1/chat/completions", json=BODY | {"stream": True})
    assert "usage" not in plain.text  # the client did not ask for it
    sent = json.loads(route.calls.last.request.content)
    assert sent["stream_options"] == {"include_usage": True}

    asked = api_client.post(
        "/v1/chat/completions",
        json=BODY | {"stream": True, "stream_options": {"include_usage": True}},
    )
    assert '"usage"' in asked.text

    [row] = totals(api_client)
    assert (row["requests"], row["prompt_tokens"]) == (2, 10)


@respx.mock
def test_tool_stream_usage_is_recorded(api_client: TestClient) -> None:
    respx.post(CHAT_URL).respond(json=REPLY)
    api_client.post(
        "/v1/chat/completions",
        json=BODY | {"stream": True, "tools": [{"type": "function"}]},
    )
    assert totals(api_client)[0]["completion_tokens"] == 7


@respx.mock
def test_reply_without_usage_records_nothing(api_client: TestClient) -> None:
    respx.post(CHAT_URL).respond(json={"choices": []})
    api_client.post("/v1/chat/completions", json=BODY)
    assert totals(api_client) == []


@respx.mock
def test_usage_since_filters_and_needs_the_admin_token(api_client: TestClient) -> None:
    respx.post(CHAT_URL).respond(json=REPLY)
    api_client.post("/v1/chat/completions", json=BODY)
    future = 2**40
    assert (
        api_client.get(f"/admin/api/usage?since={future}", headers=ADMIN).json() == []
    )
    assert api_client.get("/admin/api/usage").status_code == 401
