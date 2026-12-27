"""The OpenAI-compatible API under /v1."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, ValidationError, WrapValidator
from pydantic_core import PydanticCustomError

from llmux import ollama
from llmux.auth import require_api_key
from llmux.errors import APIError

router = APIRouter(
    prefix="/v1", tags=["openai"], dependencies=[Depends(require_api_key)]
)

# llmux-vision joins this list when a backend can serve it.
CHAT_ALIAS = "llmux-chat"
EMBED_ALIAS = "llmux-embed"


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
async def create_embeddings(body: EmbeddingRequest, request: Request) -> dict[str, Any]:
    if body.model != EMBED_ALIAS:
        message = (
            f"The model '{body.model}' does not exist or does not support embeddings"
        )
        raise APIError(404, message, code="model_not_found")

    state = request.app.state
    payload = body.model_dump(exclude_none=True) | {"model": state.settings.embed_model}
    reply = await ollama.post(state.ollama, "/v1/embeddings", payload)
    return reply | {"model": body.model}
