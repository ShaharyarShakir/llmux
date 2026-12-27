import asyncio
import json
from collections.abc import AsyncIterator

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from llmux.main import app

CHAT_URL = "http://ollama.test/v1/chat/completions"
MESSAGES = [{"role": "user", "content": "hi"}]
REPLY = {
    "id": "chatcmpl-1",
    "object": "chat.completion",
    "model": "real-chat",
    "choices": [{"index": 0, "message": {"role": "assistant", "content": "hello"}}],
}
DONE = b"data: [DONE]\n\n"


def chat(client: TestClient, **body: object) -> httpx.Response:
    return client.post(
        "/v1/chat/completions",
        json={"model": "llmux-chat", "messages": MESSAGES} | body,
    )


def chunk(text: str) -> dict:
    return {"model": "real-chat", "choices": [{"delta": {"content": text}}]}


def sse(data: object) -> bytes:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


def events(response: httpx.Response) -> list[str]:
    return [part.removeprefix("data: ") for part in response.text.split("\n\n")[:-1]]


class Body(httpx.AsyncByteStream):
    """A streamed reply: sends `parts`, raising any that is an exception."""

    def __init__(self, *parts: bytes | Exception) -> None:
        self.parts = parts
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for part in self.parts:
            if isinstance(part, Exception):
                raise part
            yield part

    async def aclose(self) -> None:
        self.closed = True


@respx.mock
def test_reply_hides_the_real_model(api_client: TestClient) -> None:
    route = respx.post(CHAT_URL).respond(json=REPLY)
    messages = [*MESSAGES, {"role": "assistant", "content": None, "tool_calls": []}]

    response = chat(
        api_client, messages=messages, temperature=0, max_completion_tokens=5
    )

    assert response.status_code == 200
    assert response.json() == REPLY | {"model": "llmux-chat"}
    assert json.loads(route.calls.last.request.content) == {
        "model": "real-chat",
        "messages": messages,
        "temperature": 0,
        "max_tokens": 5,
    }


@respx.mock
def test_stream(api_client: TestClient) -> None:
    # U+0085 is a line break to str.splitlines(), but not in SSE.
    raw = sse(chunk("hé\u0085")) + sse(chunk("llo")) + DONE
    # Cut at awkward places: inside a character and inside "data:".
    cut = raw.index("é".encode()) + 1
    body = Body(raw[:cut], raw[cut : cut + 30], raw[cut + 30 :])
    respx.post(CHAT_URL).respond(stream=body)

    response = chat(api_client, stream=True)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    *chunks, done = events(response)
    assert done == "[DONE]"
    assert [json.loads(c) for c in chunks] == [
        chunk("hé\u0085") | {"model": "llmux-chat"},
        chunk("llo") | {"model": "llmux-chat"},
    ]
    assert body.closed


@pytest.mark.parametrize("model", ["gpt-4o", "llmux-embed", "real-chat"])
def test_other_models_are_404(api_client: TestClient, model: str) -> None:
    response = chat(api_client, model=model)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "model_not_found"


@pytest.mark.parametrize("messages", [[], "hi", None])
def test_bad_messages_are_400(api_client: TestClient, messages: object) -> None:
    response = chat(api_client, messages=messages)
    assert response.status_code == 400
    assert response.json()["error"]["param"] == "messages"


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize(
    "error",
    [
        httpx.ConnectError("refused"),
        httpx.ConnectTimeout("slow"),
        httpx.RemoteProtocolError("stale connection"),
    ],
)
@respx.mock
def test_failed_connection_is_retried(
    api_client: TestClient, error: Exception, stream: bool
) -> None:
    reply = httpx.Response(200, stream=Body(sse(chunk("a")) + DONE))
    if not stream:
        reply = httpx.Response(200, json=REPLY)
    route = respx.post(CHAT_URL).mock(side_effect=[error, reply])

    assert chat(api_client, stream=stream).status_code == 200
    assert route.call_count == 2


@pytest.mark.parametrize("stream", [False, True])
@respx.mock
def test_timeout_is_not_retried(api_client: TestClient, stream: bool) -> None:
    route = respx.post(CHAT_URL).mock(side_effect=httpx.ReadTimeout("slow"))
    assert chat(api_client, stream=stream).status_code == 504
    assert route.call_count == 1


@pytest.mark.parametrize(
    ("reply", "status"),
    [
        (httpx.Response(400, json={"error": {"message": "bad image"}}), 400),
        (httpx.Response(404), 503),
        (httpx.Response(500, text="secret detail"), 502),
        (httpx.Response(200, stream=Body(b"")), 502),
        (httpx.Response(200, stream=Body(sse({"error": "secret detail"}))), 502),
    ],
)
@respx.mock
def test_failure_before_the_first_event_has_a_status(
    api_client: TestClient, reply: httpx.Response, status: int
) -> None:
    respx.post(CHAT_URL).mock(return_value=reply)
    response = chat(api_client, stream=True)
    assert response.status_code == status
    assert "secret detail" not in response.text


@pytest.mark.parametrize(
    ("ending", "code"),
    [
        ([httpx.ReadError("cut off")], "backend_error"),
        ([httpx.ReadTimeout("stalled")], "backend_timeout"),
        ([], "backend_error"),
        ([b"data: {broken\n\n"], "backend_error"),
    ],
)
@respx.mock
def test_failure_during_a_stream_is_an_error_event(
    api_client: TestClient, ending: list, code: str
) -> None:
    body = Body(sse(chunk("a")), *ending)
    route = respx.post(CHAT_URL).respond(stream=body)

    first, last = events(chat(api_client, stream=True))

    assert json.loads(first)["choices"]
    assert json.loads(last)["error"]["code"] == code
    assert route.call_count == 1
    assert body.closed


@pytest.mark.parametrize("when", ["whole reply", "first event", "mid-stream"])
@respx.mock
def test_disconnect_cancels_the_backend_call(api_client: TestClient, when: str) -> None:
    """Calls the app directly: TestClient cannot hang up early."""
    cancelled = False

    async def run() -> None:
        waiting = asyncio.Event()

        async def hang() -> None:
            nonlocal cancelled
            waiting.set()
            try:
                await asyncio.sleep(60)
            except asyncio.CancelledError:
                cancelled = True
                raise

        class HangingBody(httpx.AsyncByteStream):
            async def __aiter__(self) -> AsyncIterator[bytes]:
                yield sse(chunk("a"))
                await hang()

        async def backend(_: httpx.Request) -> httpx.Response:
            if when != "mid-stream":
                await hang()
            return httpx.Response(200, stream=HangingBody())

        respx.post(CHAT_URL).mock(side_effect=backend)
        body = {
            "model": "llmux-chat",
            "messages": MESSAGES,
            "stream": when != "whole reply",
        }
        sent = False

        async def receive() -> dict:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": json.dumps(body).encode()}
            await waiting.wait()
            return {"type": "http.disconnect"}

        async def send(_: dict) -> None: ...

        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},  # as uvicorn sends
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/v1/chat/completions",
            "raw_path": b"/v1/chat/completions",
            "root_path": "",
            "query_string": b"",
            "headers": [
                (b"content-type", b"application/json"),
                (b"authorization", api_client.headers["Authorization"].encode()),
            ],
        }
        await asyncio.wait_for(app(scope, receive, send), 5)

    asyncio.run(run())
    assert cancelled


TOOLS = [{"type": "function", "function": {"name": "get_weather", "parameters": {}}}]
CALL = {
    "id": "call_1",
    "type": "function",
    "function": {"name": "get_weather", "arguments": '{"city": "Oslo"}'},
}
TOOL_REPLY = {
    "id": "chatcmpl-2",
    "object": "chat.completion",
    "created": 1,
    "model": "real-chat",
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": None, "tool_calls": [CALL]},
            "finish_reason": "tool_calls",
        }
    ],
    "usage": {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7},
}


@respx.mock
def test_streamed_tool_call_arrives_whole(api_client: TestClient) -> None:
    route = respx.post(CHAT_URL).respond(json=TOOL_REPLY)

    response = chat(
        api_client, stream=True, tools=TOOLS, stream_options={"include_usage": True}
    )

    sent = json.loads(route.calls.last.request.content)
    assert sent["stream"] is False
    assert "stream_options" not in sent
    *chunks, done = events(response)
    assert done == "[DONE]"
    first, last, usage = (json.loads(c) for c in chunks)
    assert first["model"] == "llmux-chat"
    assert first["choices"][0]["delta"] == {
        "role": "assistant",
        "tool_calls": [{"index": 0} | CALL],
    }
    assert first["choices"][0]["finish_reason"] is None
    assert last["choices"][0] == {
        "index": 0,
        "delta": {},
        "finish_reason": "tool_calls",
    }
    assert usage["choices"] == [] and usage["usage"]["total_tokens"] == 7


@respx.mock
def test_streamed_tools_without_calls_and_usage_off(api_client: TestClient) -> None:
    respx.post(CHAT_URL).respond(json=REPLY)

    response = chat(api_client, stream=True, tools=TOOLS)

    first, _, done = events(response)
    assert json.loads(first)["choices"][0]["delta"] == {
        "role": "assistant",
        "content": "hello",
    }
    assert done == "[DONE]"


@respx.mock
def test_streamed_tools_failure_has_a_status(api_client: TestClient) -> None:
    respx.post(CHAT_URL).respond(500, text="secret detail")
    response = chat(api_client, stream=True, tools=TOOLS)
    assert response.status_code == 502
    assert "secret detail" not in response.text
