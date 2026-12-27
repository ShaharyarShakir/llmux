from collections.abc import Iterator
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from llmux.auth import hash_key, require_api_key
from llmux.errors import install_error_handlers
from llmux.main import app
from llmux.models import APIKey

ADMIN = {"Authorization": "Bearer test-admin-token-0123456789"}


@pytest.fixture
def key_client(client: TestClient) -> Iterator[TestClient]:
    """A route behind the API key check, on the same database as `client`."""
    probe = FastAPI()
    install_error_handlers(probe)
    probe.state.engine = app.state.engine

    @probe.get("/whoami")
    def whoami(key: Annotated[APIKey, Depends(require_api_key)]) -> str:
        return key.name

    with TestClient(probe) as key_client:
        yield key_client


def create(client: TestClient, name: str = "n8n") -> dict:
    response = client.post("/admin/api/keys", json={"name": name}, headers=ADMIN)
    assert response.status_code == 201
    return response.json()


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize(
    "headers",
    [
        {},
        bearer("wrong"),
        {"Authorization": "Basic abc"},
        {"Authorization": "Bearer caf\u00e9".encode("latin-1")},
    ],
)
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/admin/api/keys"),
        ("GET", "/admin/api/keys"),
        ("DELETE", "/admin/api/keys/1"),
    ],
)
def test_admin_routes_need_the_admin_token(
    client: TestClient, method: str, path: str, headers: dict
) -> None:
    response = client.request(method, path, headers=headers)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "invalid_admin_token"


def test_an_api_key_is_not_an_admin_token(client: TestClient) -> None:
    key = create(client)["key"]
    assert client.get("/admin/api/keys", headers=bearer(key)).status_code == 401


def test_only_the_hash_is_stored(client: TestClient) -> None:
    created = create(client)
    assert created["key"].startswith("llmux_sk_")

    with Session(app.state.engine) as session:
        row = session.exec(select(APIKey)).one()

    assert row.key_hash == hash_key(created["key"])
    assert created["key"] not in str(row.model_dump())


def test_list_never_shows_the_key_or_its_hash(client: TestClient) -> None:
    first, second = create(client, "first"), create(client, "second")

    keys = client.get("/admin/api/keys", headers=ADMIN).json()

    assert [key["name"] for key in keys] == ["second", "first"]
    assert keys[0]["last_four"] == second["key"][-4:]
    assert keys[1].keys() == first.keys() - {"key"}


@pytest.mark.parametrize("name", ["", "   ", "x" * 101])
def test_rejects_an_unusable_name(client: TestClient, name: str) -> None:
    response = client.post("/admin/api/keys", json={"name": name}, headers=ADMIN)
    assert response.status_code == 400
    assert response.json()["error"]["param"] == "name"


def test_key_works_until_revoked(client: TestClient, key_client: TestClient) -> None:
    revoked, other = create(client, "revoked"), create(client, "other")
    assert key_client.get("/whoami", headers=bearer(revoked["key"])).json() == "revoked"

    response = client.delete(f"/admin/api/keys/{revoked['id']}", headers=ADMIN)
    assert response.status_code == 204

    response = key_client.get("/whoami", headers=bearer(revoked["key"]))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_api_key"
    assert key_client.get("/whoami", headers=bearer(other["key"])).json() == "other"


def test_revoking_twice_keeps_the_first_time(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = f"/admin/api/keys/{create(client)['id']}"
    for now in (1000, 2000):
        monkeypatch.setattr("llmux.admin.unix_now", lambda now=now: now)
        assert client.delete(path, headers=ADMIN).status_code == 204
    assert client.get("/admin/api/keys", headers=ADMIN).json()[0]["revoked_at"] == 1000


def test_revoking_an_unknown_key_is_404(client: TestClient) -> None:
    assert client.delete("/admin/api/keys/99", headers=ADMIN).status_code == 404


@pytest.mark.parametrize(
    "headers", [{}, bearer("llmux_sk_wrong"), bearer("test-admin-token-0123456789")]
)
def test_bad_api_key_is_401(key_client: TestClient, headers: dict) -> None:
    response = key_client.get("/whoami", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_api_key"
