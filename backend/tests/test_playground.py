import json

import httpx
import respx
from fastapi.testclient import TestClient
from test_chat import DONE, MESSAGES, Body, chunk, events, sse
from test_failover import ADMIN, CHAT, GPU, LOCAL, register

PLAYGROUND = "/admin/api/chat"
USAGE = {"choices": [], "usage": {"prompt_tokens": 3, "completion_tokens": 2}}


def ask(client: TestClient, **over: object) -> httpx.Response:
    return client.post(PLAYGROUND, json={"messages": MESSAGES} | over, headers=ADMIN)


@respx.mock
def test_the_reply_names_the_backend_and_records_no_usage(client: TestClient) -> None:
    register(client)
    body = Body(sse(chunk("hello")), sse(USAGE), DONE)
    gpu = respx.post(GPU + CHAT).respond(stream=body)

    source, text, usage, done = events(ask(client))

    assert json.loads(source) == {"backend": "colab", "model": "gpu-chat"}
    assert json.loads(text)["choices"][0]["delta"]["content"] == "hello"
    assert json.loads(usage)["usage"] == USAGE["usage"]
    assert done == "[DONE]"
    assert json.loads(gpu.calls.last.request.content) == {
        "model": "gpu-chat",
        "messages": MESSAGES,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    assert client.get("/admin/api/usage", headers=ADMIN).json() == []


@respx.mock
def test_it_fails_over_to_the_local_model(client: TestClient) -> None:
    register(client)
    respx.post(GPU + CHAT).respond(500)
    respx.post(LOCAL + CHAT).respond(stream=Body(sse(chunk("hi")), DONE))

    source = events(ask(client))[0]

    assert json.loads(source) == {"backend": None, "model": "real-chat"}


@respx.mock
def test_a_failure_during_the_reply_is_an_error_event(client: TestClient) -> None:
    register(client)
    respx.post(GPU + CHAT).respond(stream=Body(sse(chunk("a"))))

    assert json.loads(events(ask(client))[-1])["error"]["code"] == "backend_error"
    (backend,) = client.get("/admin/api/backends", headers=ADMIN).json()
    assert backend["healthy"] is False


def test_messages_are_checked(client: TestClient) -> None:
    assert ask(client, messages=[]).status_code == 400


def test_needs_the_admin_token(client: TestClient) -> None:
    assert client.post(PLAYGROUND, json={"messages": MESSAGES}).status_code == 401
