"""Pick a backend for a request, and fail over when it breaks."""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from sqlmodel import Session, col, select
from starlette.datastructures import State

from llmux import metrics
from llmux.backends import is_healthy
from llmux.errors import APIError
from llmux.models import Backend

logger = logging.getLogger(__name__)

# The backend is at fault, so another one may do better. A 400 is the client's fault, and
# after a 504 the client has already waited too long to start again elsewhere.
FAILOVER_STATUSES = {502, 503}


@dataclass(frozen=True)
class Target:
    """Where to send a request. The local Ollama has no name, URL prefix or token."""

    chat_model: str
    embed_model: str
    name: str | None = None
    url: str = ""  # empty: the client's own base URL, the local Ollama
    headers: dict[str, str] = field(default_factory=dict, repr=False)


def targets(state: State) -> list[Target]:
    """Healthy GPU backends, the most recently seen first, then the local Ollama."""
    with Session(state.engine) as session:
        rows = session.exec(
            select(Backend).order_by(col(Backend.last_seen_at).desc())
        ).all()
    found = [
        Target(
            name=row.name,
            url=row.url,
            headers={"Authorization": f"Bearer {row.token}"},
            chat_model=row.chat_model,
            embed_model=row.embed_model,
        )
        for row in rows
        if is_healthy(row, state.failed_backends)
    ]
    if bool(found) != state.on_gpu:  # log the change, not every request
        state.on_gpu = bool(found)
        if found:
            logger.warning("Using GPU backend %s", found[0].name)
        else:
            logger.warning("No healthy GPU backend: falling back to the local model")
    local = Target(state.settings.chat_model, state.settings.embed_model)
    return [*found, local]


def embed_targets(state: State) -> list[Target]:
    """Only backends with our embedding model: vectors from two models do not mix."""
    wanted = state.settings.embed_model
    return [target for target in targets(state) if target.embed_model == wanted]


def mark_failed(state: State, target: Target, error: APIError) -> None:
    """Count the failure, and skip a GPU backend until its next heartbeat."""
    if error.status_code != 400:  # a 400 is the client's fault
        name = target.name or "local"
        metrics.BACKEND_ERRORS.labels(name, str(error.status_code)).inc()
    if target.name is None or error.status_code not in FAILOVER_STATUSES:
        return
    state.failed_backends.add(target.name)
    logger.warning("GPU backend %s failed: %s", target.name, error.detail)


async def with_failover[T](
    state: State,
    candidates: list[Target],
    call: Callable[[Target], Awaitable[T]],
) -> tuple[T, Target]:
    """Try each backend in turn. Use only while our client has been sent nothing."""
    *remote, local = candidates
    for target in remote:
        try:
            return await call(target), target
        except APIError as error:
            mark_failed(state, target, error)
            if error.status_code not in FAILOVER_STATUSES:
                raise
            metrics.FAILOVERS.labels(target.name).inc()
    try:
        return await call(local), local
    except APIError as error:
        mark_failed(state, local, error)
        raise
