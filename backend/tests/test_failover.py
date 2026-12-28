import json

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

GPU = "https://gpu.ngrok.test"
LOCAL = "http://ollama.test"
CHAT = "/v1/chat/completions"
ASK = {"model": "llmux-chat", "messages": [{"role": "user", "content": "hi"}]}
REGISTRATION = {"Authorization": "Bearer test-registration-token-01"}
ADMIN = {"Authorization": "Bearer test-admin-token-0123456789"}


def register(client: TestClient, embed_model: str = "real-embed") -> None:
    backend = {
        "name": "colab",
        "url": GPU,
        "token": "gpu-token",
        "chat_model": "gpu-chat",
        "embed_model": embed_model,
        "context_length": 8192,
    }
    response = client.post(
        "/admin/api/backends/register",
        json=backend,
        headers=REGISTRATION,
    )
    assert response.status_code == 204


def reply(text: str) -> httpx.Response:
    message = {"role": "assistant", "content": text}
    return httpx.Response(200, json={"choices": [{"message": message}]})


def sse(text: str, *, done: bool = True) -> httpx.Response:
    event = {"choices": [{"delta": {"content": text}}]}
    end = "data: [DONE]\n\n" if done else ""
    return httpx.Response(200, text=f"data: {json.dumps(event)}\n\n{end}")


def healthy(client: TestClient) -> bool:
    return client.get("/admin/api/backends", headers=ADMIN).json()[0]["healthy"]


def content(response: httpx.Response) -> str:
    return response.json()["choices"][0]["message"]["content"]


@respx.mock
def test_gpu_backend_is_used_first_with_its_token_and_model(
    api_client: TestClient,
) -> None:
    register(api_client)
    gpu = respx.post(GPU + CHAT).mock(return_value=reply("from gpu"))

    assert content(api_client.post(CHAT, json=ASK)) == "from gpu"
    sent = gpu.calls.last.request
    assert sent.headers["Authorization"] == "Bearer gpu-token"
    assert json.loads(sent.content)["model"] == "gpu-chat"


@respx.mock
def test_local_requests_never_carry_a_backend_token(api_client: TestClient) -> None:
    local = respx.post(LOCAL + CHAT).mock(return_value=reply("from cpu"))

    assert content(api_client.post(CHAT, json=ASK)) == "from cpu"
    assert "Authorization" not in local.calls.last.request.headers


@pytest.mark.parametrize(
    "failure",
    [
        httpx.ConnectError("refused"),
        httpx.Response(404),  # an offline ngrok endpoint
        httpx.Response(401),
        httpx.Response(502),
        httpx.Response(200, text="not json"),
    ],
)
@respx.mock
def test_a_failed_gpu_falls_back_until_its_next_heartbeat(
    api_client: TestClient, failure: httpx.Response | Exception
) -> None:
    register(api_client)
    gpu = respx.post(GPU + CHAT)
    if isinstance(failure, httpx.Response):
        gpu.mock(return_value=failure)
    else:
        gpu.mock(side_effect=failure)
    local = respx.post(LOCAL + CHAT).mock(return_value=reply("from cpu"))

    assert content(api_client.post(CHAT, json=ASK)) == "from cpu"
    assert json.loads(local.calls.last.request.content)["model"] == "real-chat"
    assert healthy(api_client) is False

    tried = gpu.call_count
    api_client.post(CHAT, json=ASK)
    assert gpu.call_count == tried  # skipped while down

    register(api_client)
    assert healthy(api_client) is True


@pytest.mark.parametrize(
    ("failure", "status"),
    [(httpx.Response(400), 400), (httpx.ReadTimeout("slow"), 504)],
)
@respx.mock
def test_some_errors_do_not_fail_over(
    api_client: TestClient, failure: httpx.Response | Exception, status: int
) -> None:
    register(api_client)
    respx.post(GPU + CHAT).mock(side_effect=[failure])

    assert api_client.post(CHAT, json=ASK).status_code == status
    assert healthy(api_client) is True


@pytest.mark.parametrize("extra", [{}, {"tools": [{"type": "function"}]}])
@respx.mock
def test_stream_fails_over_before_the_first_event(
    api_client: TestClient, extra: dict
) -> None:
    register(api_client)
    respx.post(GPU + CHAT).mock(side_effect=httpx.ConnectError("refused"))
    local = respx.post(LOCAL + CHAT).mock(
        return_value=reply("from cpu") if extra else sse("from cpu")
    )

    response = api_client.post(CHAT, json=ASK | extra | {"stream": True})

    assert response.status_code == 200
    assert "from cpu" in response.text
    assert response.text.endswith("data: [DONE]\n\n")
    assert local.call_count == 1


@respx.mock
def test_stream_that_breaks_midway_ends_in_an_error(api_client: TestClient) -> None:
    register(api_client)
    respx.post(GPU + CHAT).mock(return_value=sse("half", done=False))
    local = respx.post(LOCAL + CHAT)

    response = api_client.post(CHAT, json=ASK | {"stream": True})

    assert "half" in response.text
    assert '"error"' in response.text
    assert local.call_count == 0  # the client already has part of the GPU's answer
    assert healthy(api_client) is False


@pytest.mark.parametrize(
    ("embed_model", "served_by"), [("real-embed", GPU), ("other-embed", LOCAL)]
)
@respx.mock
def test_embeddings_need_the_same_model(
    api_client: TestClient, embed_model: str, served_by: str
) -> None:
    register(api_client, embed_model)
    route = respx.post(served_by + "/v1/embeddings").respond(200, json={"data": []})

    response = api_client.post(
        "/v1/embeddings", json={"model": "llmux-embed", "input": "hi"}
    )

    assert response.status_code == 200
    assert route.call_count == 1
