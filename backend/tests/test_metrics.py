import json

import httpx
import respx
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

GPU = "https://gpu.ngrok.test"
LOCAL = "http://ollama.test"
CHAT = "/v1/chat/completions"
ASK = {"model": "llmux-chat", "messages": [{"role": "user", "content": "hi"}]}
REGISTRATION = {"Authorization": "Bearer test-registration-token-01"}
USAGE = {"prompt_tokens": 5, "completion_tokens": 7}


def value(name: str, **labels: str) -> float:
    """The registry lives as long as the process, so tests compare before and after."""
    return REGISTRY.get_sample_value(name, labels) or 0


def register(client: TestClient) -> None:
    backend = {
        "name": "colab",
        "url": GPU,
        "token": "gpu-token",
        "chat_model": "gpu-chat",
        "embed_model": "real-embed",
        "context_length": 8192,
    }
    client.post("/admin/api/backends/register", json=backend, headers=REGISTRATION)


def sse(*, done: bool = True) -> httpx.Response:
    events = [
        {"choices": [{"delta": {"content": "hi"}}]},
        {"choices": [], "usage": USAGE},
    ]
    text = "".join(f"data: {json.dumps(event)}\n\n" for event in events)
    return httpx.Response(200, text=text + ("data: [DONE]\n\n" if done else ""))


def test_metrics_need_no_auth_and_name_no_key(api_client: TestClient) -> None:
    api_client.get("/v1/models")
    del api_client.headers["Authorization"]

    response = api_client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert 'llmux_requests_total{path="/v1/models",status="200"}' in response.text
    assert "llmux_sk_" not in response.text


def test_refused_requests_are_counted_and_unknown_paths_are_not(
    client: TestClient,
) -> None:
    labels = {"path": "/v1/models", "status": "401"}
    before = value("llmux_requests_total", **labels)

    client.get("/v1/models")
    client.get("/v1/made-up")

    assert value("llmux_requests_total", **labels) == before + 1
    assert "made-up" not in client.get("/metrics").text


@respx.mock
def test_a_stream_records_first_token_time_and_tokens(api_client: TestClient) -> None:
    respx.post(LOCAL + CHAT).mock(return_value=sse())
    series = [
        ("llmux_time_to_first_token_seconds_count", {"backend": "local"}, 1),
        ("llmux_request_duration_seconds_count", {"path": CHAT}, 1),
        ("llmux_tokens_total", {"model": "llmux-chat", "type": "prompt"}, 5),
        ("llmux_tokens_total", {"model": "llmux-chat", "type": "completion"}, 7),
    ]
    before = [value(name, **labels) for name, labels, _ in series]

    api_client.post(CHAT, json=ASK | {"stream": True})

    after = [value(name, **labels) for name, labels, _ in series]
    assert after == [old + added for old, (_, _, added) in zip(before, series)]


@respx.mock
def test_failover_is_counted_and_the_backend_shows_as_down(
    api_client: TestClient,
) -> None:
    register(api_client)
    assert 'llmux_backend_up{backend="colab"} 1.0' in api_client.get("/metrics").text
    respx.post(GPU + CHAT).mock(return_value=httpx.Response(502))
    respx.post(LOCAL + CHAT).respond(json={"choices": []})
    errors = value("llmux_backend_errors_total", backend="colab", status="502")
    failovers = value("llmux_failovers_total", backend="colab")

    api_client.post(CHAT, json=ASK)

    assert value("llmux_backend_errors_total", backend="colab", status="502") == (
        errors + 1
    )
    assert value("llmux_failovers_total", backend="colab") == failovers + 1
    assert 'llmux_backend_up{backend="colab"} 0.0' in api_client.get("/metrics").text


@respx.mock
def test_a_stream_that_breaks_midway_counts_a_backend_error(
    api_client: TestClient,
) -> None:
    respx.post(LOCAL + CHAT).mock(return_value=sse(done=False))
    before = value("llmux_backend_errors_total", backend="local", status="502")

    api_client.post(CHAT, json=ASK | {"stream": True})

    after = value("llmux_backend_errors_total", backend="local", status="502")
    assert after == before + 1
