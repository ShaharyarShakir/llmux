"""The Colab notebook. CI has no GPU, so only its plain functions run here."""

import ast
import json
from pathlib import Path

import httpx
import pytest
import respx

NOTEBOOK = Path(__file__).parents[2] / "notebooks" / "llmux_backend.ipynb"
CELLS = json.loads(NOTEBOOK.read_text())["cells"]
CODE = [cell for cell in CELLS if cell["cell_type"] == "code"]


@pytest.fixture(scope="module")
def nb() -> dict:
    namespace: dict = {}
    for cell in CODE:
        if "definitions" in cell["metadata"].get("tags", []):
            exec("".join(cell["source"]), namespace)  # noqa: S102
    return namespace


def test_every_cell_compiles_and_has_no_saved_output() -> None:
    for cell in CODE:
        # Colab's Python is older than ours, so reject newer syntax.
        ast.parse("".join(cell["source"]), feature_version=(3, 12))
        assert cell["outputs"] == []  # outputs could hold a tunnel URL or a token


@pytest.mark.parametrize(
    ("memory", "model", "context"),
    [
        (40_960, "qwen3.5:27b", 32_768),  # A100
        (23_034, "qwen3.5:9b", 32_768),  # L4
        (15_360, "qwen3.5:9b", 8_192),  # T4
    ],
)
def test_tier_follows_gpu_memory(
    nb: dict, memory: int, model: str, context: int
) -> None:
    assert nb["choose_tier"](memory) == (model, context)


def test_small_gpu_is_refused(nb: dict) -> None:
    with pytest.raises(RuntimeError):
        nb["choose_tier"](8_000)


@respx.mock
def test_heartbeat_sends_the_backend_with_the_registration_token(nb: dict) -> None:
    route = respx.post("https://gw.test/admin/api/backends/register").respond(204)
    nb["register"]("https://gw.test/", "reg", {"name": "colab"})
    request = route.calls.last.request
    assert request.headers["Authorization"] == "Bearer reg"
    assert json.loads(request.content) == {"name": "colab"}


@pytest.mark.parametrize("stranger", [200, 502])
@respx.mock
def test_tunnel_open_to_strangers_is_refused(nb: dict, stranger: int) -> None:
    respx.get("https://t.test/v1/models").mock(
        side_effect=[httpx.Response(stranger), httpx.Response(200)]
    )
    with pytest.raises(RuntimeError):
        nb["check_locked"]("https://t.test", "tok")


@respx.mock
def test_locked_tunnel_passes(nb: dict) -> None:
    respx.get("https://t.test/v1/models").mock(
        side_effect=[httpx.Response(401), httpx.Response(200)]
    )
    nb["check_locked"]("https://t.test", "tok")
