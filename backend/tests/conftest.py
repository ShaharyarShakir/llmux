from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from llmux.main import app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("LLMUX_ADMIN_TOKEN", "test-admin-token-0123456789")
    monkeypatch.setenv("LLMUX_DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    with TestClient(app) as client:
        yield client
