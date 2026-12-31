"""Chat for the admin UI, which has the admin token but no API key."""

from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from llmux import routing
from llmux.auth import require_admin
from llmux.openai_api import event_stream, open_chat_stream, sse, sse_event

router = APIRouter(
    prefix="/admin/api/chat",
    tags=["playground"],
    dependencies=[Depends(require_admin)],
)


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class PlaygroundRequest(BaseModel):
    messages: Annotated[list[Message], Field(min_length=1)]


@router.post("", response_model=None)
async def chat(body: PlaygroundRequest, request: Request) -> StreamingResponse:
    """Stream a reply as /v1 does, after one event that names the backend.

    Without an API key there is no rate limit, and nothing to record the usage under.
    """
    (first, events), target = await open_chat_stream(request, body.model_dump())

    async def reply() -> AsyncIterator[str]:
        yield sse_event({"backend": target.name, "model": target.chat_model})
        async for event in sse(
            first,
            events,
            target.chat_model,
            client_wants_usage=True,
            on_usage=lambda _: None,
            on_error=lambda e: routing.mark_failed(request.app.state, target, e),
        ):
            yield event

    return event_stream(reply())
