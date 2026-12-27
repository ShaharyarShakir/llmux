"""Admin API, used by the web UI."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, StringConstraints
from sqlmodel import Session, col, select

from llmux.auth import generate_key, hash_key, require_admin
from llmux.errors import APIError
from llmux.models import APIKey, unix_now

router = APIRouter(
    prefix="/admin/api", tags=["admin"], dependencies=[Depends(require_admin)]
)


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


DB = Annotated[Session, Depends(get_session)]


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
