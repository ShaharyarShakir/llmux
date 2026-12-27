import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlmodel import create_engine

from llmux.main import app


@pytest.mark.parametrize("token", [None, "", "too-short"])
def test_refuses_to_start_without_a_usable_admin_token(
    token: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLMUX_DATABASE_URL", "sqlite://")
    if token is None:
        monkeypatch.delenv("LLMUX_ADMIN_TOKEN", raising=False)
    else:
        monkeypatch.setenv("LLMUX_ADMIN_TOKEN", token)

    with pytest.raises(ValidationError, match="admin_token"), TestClient(app):
        pass


def test_healthz(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz(client: TestClient) -> None:
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_readyz_is_503_when_the_database_is_unreachable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = create_engine("sqlite:////nonexistent-dir/llmux.db")
    monkeypatch.setattr(app.state, "engine", broken)

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["error"]["type"] == "server_error"
