"""Client for Ollama backends, through their OpenAI-compatible API.

`path` is relative to the local Ollama, or a full URL for a remote backend.
"""

import json
import logging
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from typing import Any

import httpx

from llmux.errors import APIError

logger = logging.getLogger(__name__)

# Reading is slow on purpose: a CPU backend may first have to load the model.
TIMEOUT = httpx.Timeout(10, connect=3, read=120)
# A reply that is not streamed sends nothing until it is complete, which takes minutes
# on a CPU. This matches the OpenAI SDKs' own default.
WHOLE_REPLY_TIMEOUT = httpx.Timeout(10, connect=3, read=600)


def create_client(base_url: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=base_url, timeout=TIMEOUT)


async def post(
    client: httpx.AsyncClient,
    path: str,
    payload: dict[str, Any],
    timeout: httpx.Timeout = TIMEOUT,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Send JSON and return the reply. Backend failures become errors for our client."""
    request = client.build_request(
        "POST", path, json=payload, timeout=timeout, headers=headers
    )
    with _backend_errors(request.url):
        response = await _send(client, request)
    _check_status(response, payload["model"])
    try:
        return response.json()
    except ValueError:
        logger.warning("Ollama replied with invalid JSON: %.500s", response.text)
        raise _backend_failed() from None


async def stream(
    client: httpx.AsyncClient,
    path: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Send JSON and yield each event of the streamed reply.

    Closing or cancelling this closes the connection, which makes Ollama stop generating.
    """
    request = client.build_request("POST", path, json=payload, headers=headers)
    with _backend_errors(request.url):
        response = await _send(client, request, stream=True)
        try:
            if not response.is_success:
                await response.aread()
                _check_status(response, payload["model"])
            async for data in _sse_data(response):
                if data == b"[DONE]":
                    return
                yield _parse_event(data)
        finally:
            await response.aclose()
    logger.warning("Ollama ended a stream without [DONE]")
    raise _backend_failed()


async def _send(
    client: httpx.AsyncClient, request: httpx.Request, *, stream: bool = False
) -> httpx.Response:
    """Retry once if the connection fails. Our client has seen nothing yet, so it is safe.

    A slow reply is not retried: that would only add load to a busy backend.
    """
    try:
        return await client.send(request, stream=stream)
    except (
        httpx.ConnectTimeout,
        httpx.NetworkError,
        httpx.RemoteProtocolError,
    ) as exc:
        logger.warning("Retrying after a failed request to Ollama: %r", exc)
        return await client.send(request, stream=stream)


async def _sse_data(response: httpx.Response) -> AsyncIterator[bytes]:
    # Not aiter_lines(): it also splits on Unicode line breaks inside the JSON.
    buffer = b""
    async for chunk in response.aiter_bytes():
        *lines, buffer = (buffer + chunk).split(b"\n")
        for line in lines:
            if line.startswith(b"data:"):
                yield line.removeprefix(b"data:").strip()


def _parse_event(data: bytes) -> dict[str, Any]:
    try:
        event = json.loads(data)
    except ValueError:
        event = None
    if not isinstance(event, dict) or "error" in event:
        logger.warning("Ollama failed during a stream: %.500r", data)
        raise _backend_failed()
    return event


@contextmanager
def _backend_errors(url: httpx.URL) -> Iterator[None]:
    try:
        yield
    except httpx.ConnectTimeout, httpx.ConnectError:
        logger.warning("Cannot connect to Ollama at %s", url)
        raise APIError(503, "No healthy backend", code="backend_unavailable") from None
    except httpx.TimeoutException:
        logger.warning("Ollama timed out on %s", url)
        raise APIError(504, "The backend timed out", code="backend_timeout") from None
    except httpx.RequestError as exc:
        logger.warning("Request to Ollama failed: %r", exc)
        raise _backend_failed() from None


def _backend_failed() -> APIError:
    return APIError(502, "The backend failed", code="backend_error")


def _check_status(response: httpx.Response, model: str) -> None:
    if response.is_success:
        return
    if response.status_code == 400:
        raise APIError(400, _error_message(response))
    if response.status_code == 404:
        # Our setup is wrong, not the client's request, so this is not a 404 for them.
        logger.error(
            "Backend replied 404 for %(model)s. If local, run: ollama pull %(model)s",
            {"model": model},
        )
        raise APIError(503, "No healthy backend", code="backend_unavailable")
    logger.warning("Ollama replied %s: %.500s", response.status_code, response.text)
    raise _backend_failed()


def _error_message(response: httpx.Response) -> str:
    try:
        return response.json()["error"]["message"]
    except ValueError, KeyError, TypeError:
        return "The backend rejected the request"
