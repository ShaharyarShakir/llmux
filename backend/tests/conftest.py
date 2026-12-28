from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from llmux.main import app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("LLMUX_ADMIN_TOKEN", "test-admin-token-0123456789")
    monkeypatch.setenv("LLMUX_REGISTRATION_TOKEN", "test-registration-token-01")
    monkeypatch.setenv("LLMUX_DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("LLMUX_OLLAMA_URL", "http://ollama.test")
    monkeypatch.setenv("LLMUX_CHAT_MODEL", "real-chat")
    monkeypatch.setenv("LLMUX_EMBED_MODEL", "real-embed")
    with TestClient(app) as client:
        yield client


@pytest.fixture
def api_client(client: TestClient) -> TestClient:
    """`client`, sending a valid API key."""
    response = client.post(
        "/admin/api/keys",
        json={"name": "test"},
        headers={"Authorization": "Bearer test-admin-token-0123456789"},
    )
    client.headers["Authorization"] = f"Bearer {response.json()['key']}"
    return client
