"""The OpenAI-compatible API under /v1."""

import asyncio
import json
import time
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, WrapValidator
from pydantic_core import PydanticCustomError

from llmux import metrics, ollama, routing, usage
from llmux.auth import enforce_rate_limit
from llmux.errors import APIError, error_body
from llmux.models import APIKey

router = APIRouter(
    prefix="/v1", tags=["openai"], dependencies=[Depends(enforce_rate_limit)]
)

# llmux-vision joins this list when a backend can serve it.
CHAT_ALIAS = "llmux-chat"
EMBED_ALIAS = "llmux-embed"
CHAT_PATH = "/v1/chat/completions"  # on the backend


@router.get("/models")
def list_models() -> dict[str, Any]:
    """The aliases, never the real model names behind them."""
    return {
        "object": "list",
        "data": [
            {"id": alias, "object": "model", "created": 0, "owned_by": "llmux"}
            for alias in (CHAT_ALIAS, EMBED_ALIAS)
        ],
    }


def _require_model(model: str, alias: str, use: str) -> None:
    if model != alias:
        message = f"The model '{model}' does not exist or does not support {use}"
        raise APIError(404, message, code="model_not_found")


async def _unless_disconnected[T](request: Request, work: Coroutine[Any, Any, T]) -> T:
    """Run `work`, but cancel it if the client goes away, to free the backend."""
    task = asyncio.create_task(work)
    # The body has been read, so the next message can only be the disconnect.
    disconnect = asyncio.create_task(request.receive())
    try:
        await asyncio.wait({task, disconnect}, return_when=asyncio.FIRST_COMPLETED)
        if task.done():
            return task.result()
        raise APIError(499, "Client closed the request")  # nobody receives this
    finally:
        task.cancel()
        disconnect.cancel()
        await asyncio.gather(task, disconnect, return_exceptions=True)


class ChatRequest(BaseModel):
    """Only what llmux itself needs. The backend gets, and checks, everything else."""

    model_config = ConfigDict(extra="allow")

    model: str
    messages: Annotated[list[dict[str, Any]], Field(min_length=1)]
    stream: bool | None = None


@router.post("/chat/completions", response_model=None)
async def create_chat_completion(
    body: ChatRequest,
    request: Request,
    key: Annotated[APIKey, Depends(enforce_rate_limit)],
) -> dict[str, Any] | StreamingResponse:
    _require_model(body.model, CHAT_ALIAS, "chat")
    state = request.app.state
    # exclude_unset, not exclude_none: `"content": null` is valid in a message.
    payload = body.model_dump(exclude_unset=True)
    # Ollama knows only the older name; LangChain sends the newer one.
    if (limit := payload.pop("max_completion_tokens", None)) is not None:
        payload["max_tokens"] = limit

    # Agents loop on split tool calls: read the whole reply, then send it as chunks.
    if not body.stream or payload.get("tools"):
        include_usage = (payload.get("stream_options") or {}).get("include_usage")
        if body.stream:
            payload["stream"] = False
            payload.pop("stream_options", None)

        def ask(target: routing.Target) -> Coroutine[Any, Any, dict[str, Any]]:
            return ollama.post(
                state.ollama,
                target.url + CHAT_PATH,
                payload | {"model": target.chat_model},
                ollama.WHOLE_REPLY_TIMEOUT,
                target.headers,
            )

        work = routing.with_failover(state, routing.targets(state), ask)
        reply, _ = await _unless_disconnected(request, work)
        usage.record(state.engine, key.id, body.model, reply.get("usage"))
        if body.stream:
            return event_stream(_as_chunks(reply, body.model, bool(include_usage)))
        return reply | {"model": body.model}

    wanted = (payload.get("stream_options") or {}).get("include_usage")
    (first, events), target = await open_chat_stream(request, payload)
    return event_stream(
        sse(
            first,
            events,
            body.model,
            bool(wanted),
            lambda counts: usage.record(state.engine, key.id, body.model, counts),
            lambda error: routing.mark_failed(state, target, error),
        )
    )


async def open_chat_stream(
    request: Request, payload: dict[str, Any]
) -> tuple[tuple[dict[str, Any] | None, AsyncIterator[dict[str, Any]]], routing.Target]:
    """Start a streamed chat: its first event, the rest, and the backend that answers."""
    state = request.app.state
    # Ask for the token counts even if the client did not, so they can be recorded.
    options = (payload.get("stream_options") or {}) | {"include_usage": True}
    payload = payload | {"stream": True, "stream_options": options}

    async def open_stream(
        target: routing.Target,
    ) -> tuple[dict[str, Any] | None, AsyncIterator[dict[str, Any]]]:
        events = ollama.stream(
            state.ollama,
            target.url + CHAT_PATH,
            payload | {"model": target.chat_model},
            target.headers,
        )
        # Wait for the first event, so that an early failure can still fail over,
        # or else get a real status code.
        return await anext(events, None), events

    start = time.perf_counter()
    work = routing.with_failover(state, routing.targets(state), open_stream)
    opened, target = await _unless_disconnected(request, work)
    elapsed = time.perf_counter() - start
    metrics.FIRST_TOKEN_SECONDS.labels(target.name or "local").observe(elapsed)
    return opened, target


def event_stream(body: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(
        body,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _as_chunks(
    reply: dict[str, Any], model: str, include_usage: bool
) -> AsyncIterator[str]:
    """A whole reply as the stream OpenAI would send: content and tool calls in one chunk."""
    base = {
        "id": reply.get("id"),
        "object": "chat.completion.chunk",
        "created": reply.get("created"),
        "model": model,
    }
    choices = reply.get("choices", [])
    deltas, finishes = [], []
    for choice in choices:
        message = choice.get("message", {})
        delta = {"role": "assistant"} | {
            key: message[key]
            for key in ("content", "refusal")
            if message.get(key) is not None
        }
        if message.get("tool_calls"):
            delta["tool_calls"] = [
                {"index": i} | call for i, call in enumerate(message["tool_calls"])
            ]
        index = choice.get("index", 0)
        deltas.append({"index": index, "delta": delta, "finish_reason": None})
        finishes.append(
            {"index": index, "delta": {}, "finish_reason": choice.get("finish_reason")}
        )
    yield sse_event(base | {"choices": deltas})
    yield sse_event(base | {"choices": finishes})
    if include_usage and reply.get("usage"):
        yield sse_event(base | {"choices": [], "usage": reply["usage"]})
    yield "data: [DONE]\n\n"


async def sse(
    first: dict[str, Any] | None,
    events: AsyncIterator[dict[str, Any]],
    model: str,
    client_wants_usage: bool,
    on_usage: Callable[[Any], None],
    on_error: Callable[[APIError], None],
) -> AsyncIterator[str]:
    try:
        async for event in _prepend(first, events):
            if event.get("usage"):
                on_usage(event["usage"])
                if not client_wants_usage and not event.get("choices"):
                    continue  # the client did not ask for this event
            yield sse_event(event | {"model": model})
    except APIError as exc:
        # The 200 is already sent. The SDKs raise when they see an error event.
        on_error(exc)
        yield sse_event(error_body(exc.status_code, exc.detail, code=exc.code))
        return
    yield "data: [DONE]\n\n"


async def _prepend(
    first: dict[str, Any] | None, rest: AsyncIterator[dict[str, Any]]
) -> AsyncIterator[dict[str, Any]]:
    if first is not None:
        yield first
    async for event in rest:
        yield event


def sse_event(data: dict[str, Any]) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def _one_clear_error(value: Any, handler: Any) -> Any:
    # Otherwise the client sees one confusing error per member of the union.
    try:
        return handler(value)
    except ValidationError:
        raise PydanticCustomError(
            "embedding_input",
            "must be a string or a non-empty list of strings (token arrays are not supported)",
        ) from None


class EmbeddingRequest(BaseModel):
    model: str
    input: Annotated[
        str | Annotated[list[str], Field(min_length=1)], WrapValidator(_one_clear_error)
    ]
    # The OpenAI SDKs ask for base64 unless told otherwise.
    encoding_format: Literal["float", "base64"] | None = None
    dimensions: Annotated[int, Field(gt=0)] | None = None


@router.post("/embeddings")
async def create_embeddings(
    body: EmbeddingRequest,
    request: Request,
    key: Annotated[APIKey, Depends(enforce_rate_limit)],
) -> dict[str, Any]:
    _require_model(body.model, EMBED_ALIAS, "embeddings")
    state = request.app.state
    payload = body.model_dump(exclude_none=True)

    def ask(target: routing.Target) -> Coroutine[Any, Any, dict[str, Any]]:
        return ollama.post(
            state.ollama,
            target.url + "/v1/embeddings",
            payload | {"model": target.embed_model},
            headers=target.headers,
        )

    work = routing.with_failover(state, routing.embed_targets(state), ask)
    reply, _ = await _unless_disconnected(request, work)
    usage.record(state.engine, key.id, body.model, reply.get("usage"))
    return reply | {"model": body.model}
