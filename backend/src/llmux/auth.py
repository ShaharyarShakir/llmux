"""Bearer checks: admin token, registration token and, for /v1, API keys."""

import hashlib
import secrets
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session, select

from llmux.errors import APIError
from llmux.models import APIKey

KEY_PREFIX = "llmux_sk_"

# auto_error is off so that a missing token gets the same 401 as a wrong one.
Bearer = Annotated[
    HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
]


def generate_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(32)


def hash_key(key: str) -> str:
    # A fast hash is enough: keys are 256 random bits, so there is nothing to guess.
    return hashlib.sha256(key.encode()).hexdigest()


def _unauthorized(message: str, code: str) -> APIError:
    return APIError(401, message, code=code, headers={"WWW-Authenticate": "Bearer"})


def require_admin(request: Request, bearer: Bearer) -> None:
    expected = request.app.state.settings.admin_token.get_secret_value()
    given = bearer.credentials if bearer else ""
    if not secrets.compare_digest(given.encode(), expected.encode()):
        raise _unauthorized("Invalid admin token", "invalid_admin_token")


def require_registration_token(request: Request, bearer: Bearer) -> None:
    expected = request.app.state.settings.registration_token
    given = bearer.credentials if bearer else ""
    if expected is None or not secrets.compare_digest(
        given.encode(), expected.get_secret_value().encode()
    ):
        raise _unauthorized("Invalid registration token", "invalid_registration_token")


def require_api_key(request: Request, bearer: Bearer) -> APIKey:
    if bearer:
        # Closed right away, so a long streaming response does not hold a connection.
        with Session(request.app.state.engine) as session:
            key = session.exec(
                select(APIKey).where(APIKey.key_hash == hash_key(bearer.credentials))
            ).first()
        if key and key.revoked_at is None:
            return key
    raise _unauthorized("Invalid API key", "invalid_api_key")


def enforce_rate_limit(
    request: Request, key: Annotated[APIKey, Depends(require_api_key)]
) -> APIKey:
    assert key.id is not None
    retry_after = request.app.state.rate_limiter.check(key.id)
    if retry_after is not None:
        raise APIError(
            429,
            "Rate limit exceeded. Try again later.",
            code="rate_limit_exceeded",
            headers={"Retry-After": str(retry_after)},
        )
    return key
