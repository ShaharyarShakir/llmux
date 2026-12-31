"""Serving the built admin UI."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from llmux.main import mount_ui


def test_built_ui_is_served(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<title>llmux admin</title>")
    app = FastAPI()
    mount_ui(app, tmp_path)
    response = TestClient(app).get("/ui")  # redirects to /ui/
    assert response.status_code == 200
    assert "llmux admin" in response.text


def test_gateway_runs_without_a_build(tmp_path: Path) -> None:
    app = FastAPI()
    mount_ui(app, tmp_path / "missing")
    assert TestClient(app).get("/ui/").status_code == 404
