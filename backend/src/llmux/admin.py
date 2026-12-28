"""Admin API, used by the web UI."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, StringConstraints
from sqlmodel import col, func, select

from llmux.auth import generate_key, hash_key, require_admin
from llmux.backends import is_healthy
from llmux.db import DB
from llmux.errors import APIError
from llmux.models import APIKey, Backend, Usage, unix_now

router = APIRouter(
    prefix="/admin/api", tags=["admin"], dependencies=[Depends(require_admin)]
)


class KeyCreate(BaseModel):
    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
    ]


class KeyInfo(BaseModel):
    id: int
    name: str
    last_four: str
    created_at: int
    revoked_at: int | None


class KeyCreated(KeyInfo):
    key: str


@router.post("/keys", status_code=201)
def create_key(body: KeyCreate, session: DB) -> KeyCreated:
    """The only response that ever contains the key itself."""
    key = generate_key()
    row = APIKey(name=body.name, key_hash=hash_key(key), last_four=key[-4:])
    session.add(row)
    session.commit()
    session.refresh(row)
    return KeyCreated(**row.model_dump(exclude={"key_hash"}), key=key)


@router.get("/keys", response_model=list[KeyInfo])
def list_keys(session: DB) -> list[APIKey]:
    """Newest first, revoked keys included."""
    return list(session.exec(select(APIKey).order_by(col(APIKey.id).desc())))


@router.delete("/keys/{key_id}", status_code=204)
def revoke_key(key_id: int, session: DB) -> None:
    """Keep the row, so usage history can still name the key. Safe to repeat."""
    row = session.get(APIKey, key_id)
    if row is None:
        raise APIError(404, "API key not found")
    if row.revoked_at is None:
        row.revoked_at = unix_now()
        session.add(row)
        session.commit()


class BackendInfo(BaseModel):
    """Everything about a backend except its token."""

    name: str
    url: str
    chat_model: str
    embed_model: str
    context_length: int
    registered_at: int
    last_seen_at: int
    healthy: bool


@router.get("/backends")
def list_backends(session: DB, request: Request) -> list[BackendInfo]:
    """Every backend that ever registered, the most recently seen first."""
    rows = session.exec(select(Backend).order_by(col(Backend.last_seen_at).desc()))
    return [
        BackendInfo(
            **row.model_dump(),
            healthy=is_healthy(row, request.app.state.failed_backends),
        )
        for row in rows
    ]


class UsageTotal(BaseModel):
    key_id: int | None
    model: str
    requests: int
    prompt_tokens: int
    completion_tokens: int


@router.get("/usage")
def get_usage(session: DB, since: int | None = None) -> list[UsageTotal]:
    """Totals per key and model. `since` is Unix seconds; omit it for all time."""
    query = select(
        Usage.key_id,
        Usage.model,
        func.count(),
        func.sum(Usage.prompt_tokens),
        func.sum(Usage.completion_tokens),
    ).group_by(Usage.key_id, Usage.model)
    if since is not None:
        query = query.where(Usage.created_at >= since)
    return [
        UsageTotal(
            key_id=key_id,
            model=model,
            requests=requests,
            prompt_tokens=prompt,
            completion_tokens=completion,
        )
        for key_id, model, requests, prompt, completion in session.exec(
            query.order_by(Usage.key_id, Usage.model)
        )
    ]
