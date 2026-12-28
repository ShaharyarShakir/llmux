"""Backend registration and heartbeat."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import AnyHttpUrl, BaseModel, Field, StringConstraints
from sqlalchemy.dialects.sqlite import insert

from llmux.auth import require_registration_token
from llmux.db import DB
from llmux.models import Backend, unix_now

# A backend sends a heartbeat every 30 s. It is down after three missed ones.
DOWN_AFTER_SECONDS = 90

router = APIRouter(
    prefix="/admin/api/backends",
    tags=["backends"],
    dependencies=[Depends(require_registration_token)],
)

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class Registration(BaseModel):
    name: Name
    url: AnyHttpUrl
    token: Annotated[str, Field(min_length=1)]
    chat_model: Name
    embed_model: Name
    context_length: Annotated[int, Field(gt=0)]


def is_healthy(last_seen_at: int) -> bool:
    return unix_now() - last_seen_at < DOWN_AFTER_SECONDS


@router.post("/register", status_code=204)
def register(body: Registration, session: DB) -> None:
    """Create the backend, or refresh it: the heartbeat is this same request."""
    values = body.model_dump() | {
        "url": str(body.url).rstrip("/"),
        "last_seen_at": unix_now(),
    }
    # One statement, so two first heartbeats at once cannot collide on the name.
    session.exec(
        insert(Backend)
        .values(registered_at=values["last_seen_at"], **values)
        .on_conflict_do_update(index_elements=["name"], set_=values)
    )
    session.commit()
