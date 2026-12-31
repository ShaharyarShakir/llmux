"""Prometheus metrics, served at /metrics.

The endpoint has no auth, so no label may name an API key.
"""

import time

from fastapi import APIRouter, Request, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from sqlmodel import Session, select
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from llmux.backends import is_healthy
from llmux.models import Backend

# A fixed set, so that requests for made-up paths cannot create new series.
MEASURED_PATHS = {"/v1/chat/completions", "/v1/embeddings", "/v1/models"}
# A model on a CPU can take minutes.
BUCKETS = (0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 300, 600)

REQUESTS = Counter("llmux_requests", "Requests to /v1", ["path", "status"])
REQUEST_SECONDS = Histogram(
    "llmux_request_duration_seconds",
    "Time to serve a /v1 request, to the end of its stream",
    ["path"],
    buckets=BUCKETS,
)
FIRST_TOKEN_SECONDS = Histogram(
    "llmux_time_to_first_token_seconds",
    "Time to the first event of a streamed chat, failover included",
    ["backend"],
    buckets=BUCKETS,
)
TOKENS = Counter("llmux_tokens", "Tokens served to API keys", ["model", "type"])
BACKEND_ERRORS = Counter(
    "llmux_backend_errors", "Failed calls to a backend", ["backend", "status"]
)
FAILOVERS = Counter(
    "llmux_failovers", "Requests moved on from a failed backend", ["backend"]
)
BACKEND_UP = Gauge("llmux_backend_up", "1 if the GPU backend is healthy", ["backend"])

router = APIRouter(tags=["ops"])


@router.get("/metrics")
async def read_metrics(request: Request) -> Response:
    state = request.app.state
    with Session(state.engine) as session:
        rows = session.exec(select(Backend)).all()
    BACKEND_UP.clear()
    for row in rows:
        BACKEND_UP.labels(row.name).set(is_healthy(row, state.failed_backends))
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


class RequestMetrics:
    """Count and time /v1 requests.

    Plain ASGI, because it returns only when a streamed reply has been sent.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path")
        if scope["type"] != "http" or path not in MEASURED_PATHS:
            await self.app(scope, receive, send)
            return
        status = 500  # stays so if the app raises before it replies

        async def watch(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        start = time.perf_counter()
        try:
            await self.app(scope, receive, watch)
        finally:
            REQUESTS.labels(path, str(status)).inc()
            REQUEST_SECONDS.labels(path).observe(time.perf_counter() - start)
