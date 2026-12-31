import asyncio
import json
from collections.abc import AsyncIterator

import httpx
import respx
from fastapi.testclient import TestClient
from test_failover import ADMIN, CHAT, GPU, LOCAL, register

BENCH = "/admin/api/bench"


def stream(tokens: int = 10) -> httpx.Response:
    chunk = {"choices": [{"delta": {"content": "hi"}}]}
    usage = {"choices": [], "usage": {"completion_tokens": tokens}}
    body = "".join(f"data: {json.dumps(e)}\n\n" for e in (chunk, chunk, usage))
    return httpx.Response(200, text=body + "data: [DONE]\n\n")


def results(response: httpx.Response) -> list[dict]:
    lines = [line for line in response.text.split("\n\n") if line]
    assert lines[-1] == "data: [DONE]"
    return [json.loads(line.removeprefix("data: ")) for line in lines[:-1]]


@respx.mock
def test_each_level_streams_a_summary_from_the_local_model(client: TestClient) -> None:
    local = respx.post(LOCAL + CHAT).mock(return_value=stream(10))

    response = client.post(BENCH, json={"levels": [1, 3]}, headers=ADMIN)

    first, second = results(response)
    assert (first["concurrency"], second["concurrency"]) == (1, 3)
    assert second["requests"] == 3 and second["errors"] == 0
    assert second["tokens_per_second_total"] > 0
    assert second["first_token_seconds_p95"] >= 0
    assert local.call_count == 4
    assert json.loads(local.calls.last.request.content)["model"] == "real-chat"


@respx.mock
def test_a_registered_backend_is_called_with_its_token_and_model(
    client: TestClient,
) -> None:
    register(client)
    gpu = respx.post(GPU + CHAT).mock(return_value=stream())

    response = client.post(
        BENCH, json={"backend": "colab", "levels": [1]}, headers=ADMIN
    )

    assert results(response)[0]["backend"] == "colab"
    sent = gpu.calls.last.request
    assert sent.headers["Authorization"] == "Bearer gpu-token"
    assert json.loads(sent.content)["model"] == "gpu-chat"


@respx.mock
def test_failed_requests_are_counted_not_raised(client: TestClient) -> None:
    respx.post(LOCAL + CHAT).mock(return_value=httpx.Response(500))

    (result,) = results(client.post(BENCH, json={"levels": [2]}, headers=ADMIN))

    assert result["errors"] == 2
    assert "tokens_per_second_total" not in result


@respx.mock
def test_hanging_up_closes_the_backend_connections(client: TestClient) -> None:
    """Calls the app directly: TestClient cannot hang up early."""
    opened = closed = 0

    class HangingBody(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            nonlocal opened
            opened += 1
            await asyncio.sleep(60)
            yield b""

        async def aclose(self) -> None:
            nonlocal closed
            await asyncio.sleep(0.01)  # closing a real connection takes a moment too
            closed += 1

    respx.post(LOCAL + CHAT).mock(
        side_effect=lambda _: httpx.Response(200, stream=HangingBody())
    )
    messages = [{"type": "http.request", "body": b'{"levels": [3]}'}]

    async def receive() -> dict:
        if messages:
            return messages.pop()
        while opened < 3:
            await asyncio.sleep(0.001)
        return {"type": "http.disconnect"}

    async def send(_: dict) -> None: ...

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},  # as uvicorn sends
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": BENCH,
        "raw_path": BENCH.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [
            (b"content-type", b"application/json"),
            (b"authorization", ADMIN["Authorization"].encode()),
        ],
    }
    asyncio.run(asyncio.wait_for(client.app(scope, receive, send), 5))

    assert closed == 3
    assert client.app.state.bench_running is False  # type: ignore[attr-defined]


def test_unknown_backend_is_404(client: TestClient) -> None:
    response = client.post(BENCH, json={"backend": "nope"}, headers=ADMIN)

    assert response.status_code == 404


def test_a_second_benchmark_is_refused_while_one_runs(client: TestClient) -> None:
    client.app.state.bench_running = True  # type: ignore[attr-defined]

    assert client.post(BENCH, json={}, headers=ADMIN).status_code == 409


def test_needs_the_admin_token(client: TestClient) -> None:
    assert client.post(BENCH, json={}).status_code == 401
