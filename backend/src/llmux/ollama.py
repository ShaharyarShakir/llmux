"""Client for an Ollama backend, through its OpenAI-compatible API."""

import logging
from typing import Any

import httpx

from llmux.errors import APIError

logger = logging.getLogger(__name__)

# Reading is slow on purpose: a CPU backend may first have to load the model.
TIMEOUT = httpx.Timeout(10, connect=3, read=120)


def create_client(base_url: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=base_url, timeout=TIMEOUT)


async def post(
    client: httpx.AsyncClient, path: str, payload: dict[str, Any]
) -> dict[str, Any]:
    """Send JSON and return the reply. Backend failures become errors for our client."""
    try:
        response = await client.post(path, json=payload)
    except httpx.ConnectTimeout, httpx.ConnectError:
        logger.warning("Cannot connect to Ollama at %s", client.base_url)
        raise APIError(503, "No healthy backend", code="backend_unavailable") from None
    except httpx.TimeoutException:
        logger.warning("Ollama timed out on %s", path)
        raise APIError(504, "The backend timed out", code="backend_timeout") from None
    except httpx.RequestError as exc:
        logger.warning("Request to Ollama failed: %r", exc)
        raise APIError(502, "The backend failed", code="backend_error") from None

    if response.status_code == 400:
        raise APIError(400, _error_message(response))
    if response.status_code == 404:
        # Our setup is wrong, not the client's request, so this is not a 404 for them.
        logger.error(
            "Ollama has no model %(model)s. Run: ollama pull %(model)s",
            {"model": payload["model"]},
        )
        raise APIError(503, "No healthy backend", code="backend_unavailable")
    try:
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError, ValueError:
        logger.warning("Ollama replied %s: %.500s", response.status_code, response.text)
        raise APIError(502, "The backend failed", code="backend_error") from None


def _error_message(response: httpx.Response) -> str:
    try:
        return response.json()["error"]["message"]
    except ValueError, KeyError, TypeError:
        return "The backend rejected the request"
