import pytest
from fastapi.testclient import TestClient

ADMIN = {"Authorization": "Bearer test-admin-token-0123456789"}
REGISTRATION = {"Authorization": "Bearer test-registration-token-01"}
BACKEND = {
    "name": "colab-tesla-t4",
    "url": "https://one.ngrok-free.app",
    "token": "backend-secret",
    "chat_model": "qwen3.5:9b",
    "embed_model": "real-embed",
    "context_length": 8192,
}


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    now = [1_000]
    monkeypatch.setattr("llmux.backends.unix_now", lambda: now[0])
    return now


def register(client: TestClient, **changes: object) -> int:
    response = client.post(
        "/admin/api/backends/register", json=BACKEND | changes, headers=REGISTRATION
    )
    return response.status_code


def listed(client: TestClient) -> list[dict]:
    return client.get("/admin/api/backends", headers=ADMIN).json()


def test_register_then_list_without_the_token(
    client: TestClient, clock: list[int]
) -> None:
    assert register(client) == 204

    expected = {k: v for k, v in BACKEND.items() if k != "token"}
    times = {"registered_at": 1_000, "last_seen_at": 1_000, "healthy": True}
    assert listed(client) == [expected | times]


def test_heartbeat_refreshes_the_same_backend(
    client: TestClient, clock: list[int]
) -> None:
    register(client)
    clock[0] += 30
    assert register(client, url="https://two.ngrok-free.app/") == 204

    [backend] = listed(client)
    assert backend["url"] == "https://two.ngrok-free.app"
    assert (backend["registered_at"], backend["last_seen_at"]) == (1_000, 1_030)


def test_backend_is_unhealthy_after_missed_heartbeats(
    client: TestClient, clock: list[int]
) -> None:
    register(client)

    clock[0] += 89
    assert listed(client)[0]["healthy"] is True
    clock[0] += 1
    assert listed(client)[0]["healthy"] is False

    register(client)
    assert listed(client)[0]["healthy"] is True


@pytest.mark.parametrize("headers", [{}, ADMIN, {"Authorization": "Bearer wrong"}])
def test_register_needs_the_registration_token(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.post(
        "/admin/api/backends/register", json=BACKEND, headers=headers
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_registration_token"
    assert listed(client) == []


def test_registration_is_off_without_a_token(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(client.app.state.settings, "registration_token", None)

    assert register(client) == 401


def test_listing_needs_the_admin_token(client: TestClient) -> None:
    response = client.get("/admin/api/backends", headers=REGISTRATION)
    assert response.status_code == 401


@pytest.mark.parametrize(
    "changes",
    [{"url": "ftp://host"}, {"name": " "}, {"token": ""}, {"context_length": 0}],
)
def test_bad_registration_is_400(client: TestClient, changes: dict) -> None:
    assert register(client, **changes) == 400
    assert listed(client) == []
