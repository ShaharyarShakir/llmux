"""Record token usage per API key."""

import logging
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session

from llmux import metrics
from llmux.models import Usage

logger = logging.getLogger(__name__)


def record(engine: Engine, key_id: int | None, model: str, usage: Any) -> None:
    """Store the backend's token counts. Never fails the request that is being served."""
    if not isinstance(usage, dict):
        return
    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    row = Usage(
        key_id=key_id,
        model=model,
        prompt_tokens=prompt if isinstance(prompt, int) else 0,
        completion_tokens=completion if isinstance(completion, int) else 0,
    )
    metrics.TOKENS.labels(model, "prompt").inc(row.prompt_tokens)
    metrics.TOKENS.labels(model, "completion").inc(row.completion_tokens)
    try:
        with Session(engine) as session:
            session.add(row)
            session.commit()
    except SQLAlchemyError:
        logger.exception("Could not record usage")
