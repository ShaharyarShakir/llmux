"""Benchmark one backend: speed, time to first token, and behaviour under load."""

import asyncio
import json
import math
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from llmux import ollama, routing
from llmux.auth import require_admin
from llmux.errors import APIError
from llmux.models import Backend

router = APIRouter(
    prefix="/admin/api/bench", tags=["bench"], dependencies=[Depends(require_admin)]
)

# Fixed, so that every backend gets the same work and the results compare fairly.
# Concurrent request number i gets PROMPTS[i % len(PROMPTS)].
PROMPTS = (
    "Explain how a hash map works.",
    "Write a short story about a lighthouse keeper.",
    "List five differences between TCP and UDP.",
    "Summarize the causes of the French Revolution.",
    "Write a Python function that merges two sorted lists.",
    "Describe how vaccines train the immune system.",
    "Give three tips for debugging a slow SQL query.",
    "Explain the difference between a process and a thread.",
)


class BenchRequest(BaseModel):
    backend: str = "local"  # "local", or the name a GPU backend registered with
    # How many requests run at once, one level after the other.
    levels: Annotated[
        list[Annotated[int, Field(ge=1, le=64)]], Field(min_length=1, max_length=8)
    ] = [1, 2, 4, 8]
    max_tokens: Annotated[int, Field(ge=1, le=1024)] = 128


@dataclass
class Sample:
    first_token_seconds: float
    tokens: int
    seconds: float  # whole request


def _resolve(request: Request, name: str) -> routing.Target:
    state = request.app.state
    if name == "local":
        return routing.Target(state.settings.chat_model, state.settings.embed_model)
    with Session(state.engine) as session:
        row = session.exec(select(Backend).where(Backend.name == name)).first()
    if row is None:
        raise APIError(404, f"Backend '{name}' not found", code="backend_not_found")
    return routing.Target(
        name=row.name,
        url=row.url,
        headers={"Authorization": f"Bearer {row.token}"},
        chat_model=row.chat_model,
        embed_model=row.embed_model,
    )


async def _one_request(
    request: Request, target: routing.Target, prompt: str, max_tokens: int
) -> Sample | None:
    """Time one streamed reply. None if the backend failed."""
    payload = {
        "model": target.chat_model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    start = time.perf_counter()
    first: float | None = None
    tokens = 0
    try:
        events = ollama.stream(
            request.app.state.ollama,
            target.url + "/v1/chat/completions",
            payload,
            target.headers,
        )
        async for event in events:
            if event.get("usage"):
                tokens = event["usage"].get("completion_tokens", tokens)
            delta = (event.get("choices") or [{}])[0].get("delta") or {}
            # Reasoning models stream their thinking first: that is a token too.
            if first is None and any(
                delta.get(key) for key in ("content", "reasoning", "reasoning_content")
            ):
                first = time.perf_counter() - start
    except APIError:
        return None
    if first is None:
        return None
    return Sample(first, tokens, time.perf_counter() - start)


def _p95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[max(math.ceil(0.95 * len(ordered)) - 1, 0)]


async def _run_level(
    request: Request, target: routing.Target, level: int, max_tokens: int
) -> dict[str, Any]:
    start = time.perf_counter()
    # Not gather(): when the client hangs up, Starlette cancels us over and over. gather()
    # passes each cancel on, which interrupts closing the connections to the backend, and
    # the backend goes on generating. A TaskGroup cancels its tasks once.
    async with asyncio.TaskGroup() as group:
        tasks = [
            group.create_task(
                _one_request(request, target, PROMPTS[i % len(PROMPTS)], max_tokens)
            )
            for i in range(level)
        ]
    wall = time.perf_counter() - start
    samples = [sample for task in tasks if (sample := task.result()) is not None]
    summary: dict[str, Any] = {
        "concurrency": level,
        "requests": level,
        "errors": level - len(samples),
        "seconds": round(wall, 3),
    }
    if samples:
        # Speed after the first token, per request, so a slow start does not hide it.
        speeds = [
            sample.tokens / (sample.seconds - sample.first_token_seconds)
            for sample in samples
            if sample.seconds > sample.first_token_seconds
        ]
        firsts = [sample.first_token_seconds for sample in samples]
        summary |= {
            "first_token_seconds_avg": round(sum(firsts) / len(firsts), 3),
            "first_token_seconds_p95": round(_p95(firsts), 3),
            "tokens_per_second_per_request": round(sum(speeds) / len(speeds), 2)
            if speeds
            else None,
            "tokens_per_second_total": round(
                sum(sample.tokens for sample in samples) / wall, 2
            ),
        }
    return summary


def _event(data: dict[str, Any]) -> str:
    return f"data: {json.dumps(data)}\n\n"


@router.post("", response_model=None)
async def start_benchmark(body: BenchRequest, request: Request) -> StreamingResponse:
    """Run the levels in order, streaming one SSE event per finished level."""
    state = request.app.state
    target = _resolve(request, body.backend)
    if state.bench_running:
        raise APIError(409, "A benchmark is already running", code="bench_running")
    state.bench_running = True

    async def events() -> AsyncIterator[str]:
        try:
            for level in body.levels:
                result = await _run_level(request, target, level, body.max_tokens)
                yield _event({"backend": body.backend} | result)
            yield "data: [DONE]\n\n"
        finally:
            state.bench_running = False

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
