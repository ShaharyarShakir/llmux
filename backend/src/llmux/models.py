"""Database tables."""

import time

from sqlmodel import Field, SQLModel


def unix_now() -> int:
    return int(time.time())


class APIKey(SQLModel, table=True):
    __tablename__ = "api_key"

    id: int | None = Field(default=None, primary_key=True)
    name: str
    key_hash: str = Field(unique=True, index=True)
    last_four: str  # lets the owner tell keys apart
    # Unix seconds, as in OpenAI's API.
    created_at: int = Field(default_factory=unix_now)
    revoked_at: int | None = None


class Backend(SQLModel, table=True):
    """A GPU backend that registered itself. Its name identifies it across heartbeats."""

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(unique=True, index=True)
    url: str
    token: str  # not hashed: the gateway has to send it to the backend
    chat_model: str
    embed_model: str
    context_length: int
    registered_at: int = Field(default_factory=unix_now)
    last_seen_at: int = Field(default_factory=unix_now)


class Usage(SQLModel, table=True):
    """One row per served request: who asked which alias, and what it cost in tokens."""

    id: int | None = Field(default=None, primary_key=True)
    key_id: int | None = Field(default=None, foreign_key="api_key.id", index=True)
    model: str  # the alias the client used
    prompt_tokens: int = 0
    completion_tokens: int = 0
    created_at: int = Field(default_factory=unix_now, index=True)
