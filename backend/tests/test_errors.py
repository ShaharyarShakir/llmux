import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from llmux.errors import install_error_handlers


class Body(BaseModel):
    model: str


@pytest.fixture
def error_client() -> TestClient:
    app = FastAPI()
    install_error_handlers(app)

    @app.post("/validate")
    def validate(body: Body) -> None: ...

    @app.get("/limited")
    def limited() -> None:
        raise HTTPException(429, "Slow down", headers={"Retry-After": "7"})

    @app.get("/crash")
    def crash() -> None:
        raise RuntimeError("secret detail")

    return TestClient(app, raise_server_exceptions=False)


def test_unknown_route_uses_openai_shape(client: TestClient) -> None:
    response = client.get("/nope")
    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "message": "Not Found",
            "type": "invalid_request_error",
            "param": None,
            "code": None,
        }
    }


def test_validation_error_is_400_and_names_the_field(error_client: TestClient) -> None:
    response = error_client.post("/validate", json={})
    assert response.status_code == 400
    assert response.json()["error"]["param"] == "model"


def test_http_error_keeps_its_headers(error_client: TestClient) -> None:
    response = error_client.get("/limited")
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "7"
    assert response.json()["error"]["message"] == "Slow down"


def test_crash_hides_internal_details(error_client: TestClient) -> None:
    response = error_client.get("/crash")
    assert response.status_code == 500
    assert response.json()["error"]["type"] == "server_error"
    assert "secret detail" not in response.text
