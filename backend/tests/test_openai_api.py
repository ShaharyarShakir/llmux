import json

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

EMBEDDINGS_URL = "http://ollama.test/v1/embeddings"
REPLY = {
    "object": "list",
    "data": [{"object": "embedding", "embedding": [0.1, 0.2], "index": 0}],
    "model": "real-embed",
    "usage": {"prompt_tokens": 2, "total_tokens": 2},
}


def embed(client: TestClient, **body: object) -> httpx.Response:
    return client.post(
        "/v1/embeddings", json={"model": "llmux-embed", "input": "hi"} | body
    )


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/v1/models"),
        ("POST", "/v1/embeddings"),
        ("POST", "/v1/chat/completions"),
    ],
)
def test_needs_an_api_key(client: TestClient, method: str, path: str) -> None:
    response = client.request(method, path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_api_key"


def test_models_lists_the_aliases(api_client: TestClient) -> None:
    body = api_client.get("/v1/models").json()
    assert body["object"] == "list"
    assert [model["id"] for model in body["data"]] == ["llmux-chat", "llmux-embed"]


@respx.mock
def test_embeddings_hide_the_real_model(api_client: TestClient) -> None:
    route = respx.post(EMBEDDINGS_URL).respond(json=REPLY)

    response = embed(
        api_client, input=["a", "b"], encoding_format="base64", user="ignored"
    )

    assert response.status_code == 200
    assert response.json() == REPLY | {"model": "llmux-embed"}
    assert json.loads(route.calls.last.request.content) == {
        "model": "real-embed",
        "input": ["a", "b"],
        "encoding_format": "base64",
    }
    # The client's key is for llmux only.
    assert "Authorization" not in route.calls.last.request.headers


@pytest.mark.parametrize("model", ["gpt-4o", "llmux-chat", "real-embed"])
def test_other_models_are_404(api_client: TestClient, model: str) -> None:
    response = embed(api_client, model=model)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "model_not_found"


@pytest.mark.parametrize("value", [[], [1, 2, 3], [[1, 2]], None, 5])
def test_unsupported_input_is_one_clear_400(
    api_client: TestClient, value: object
) -> None:
    response = embed(api_client, input=value)
    assert response.status_code == 400
    assert response.json()["error"]["param"] == "input"
    assert "string" in response.json()["error"]["message"]


@pytest.mark.parametrize(
    ("backend", "status", "code"),
    [
        (httpx.ConnectError("refused"), 503, "backend_unavailable"),
        (httpx.ConnectTimeout("slow"), 503, "backend_unavailable"),
        (httpx.ReadTimeout("slow"), 504, "backend_timeout"),
        (httpx.RemoteProtocolError("cut off"), 502, "backend_error"),
        (
            httpx.Response(404, json={"error": {"message": "no model"}}),
            503,
            "backend_unavailable",
        ),
        (httpx.Response(500, text="secret detail"), 502, "backend_error"),
        (httpx.Response(200, text="<html>"), 502, "backend_error"),
    ],
)
@respx.mock
def test_backend_failures(
    api_client: TestClient, backend: httpx.Response | Exception, status: int, code: str
) -> None:
    respx.post(EMBEDDINGS_URL).mock(side_effect=[backend, backend])

    response = embed(api_client)

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert "secret detail" not in response.text


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        ({"json": {"error": {"message": "input too long"}}}, "input too long"),
        ({"text": "nope"}, "The backend rejected the request"),
    ],
)
@respx.mock
def test_backend_400_reaches_the_client(
    api_client: TestClient, reply: dict, message: str
) -> None:
    respx.post(EMBEDDINGS_URL).respond(400, **reply)
    response = embed(api_client)
    assert response.status_code == 400
    assert response.json()["error"]["message"] == message
