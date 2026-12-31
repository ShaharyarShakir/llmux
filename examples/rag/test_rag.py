import json
from pathlib import Path

import httpx2
import pytest
from openai import OpenAI
from qdrant_client import QdrantClient

import rag


def gateway(seen: list[dict]) -> OpenAI:
    """The SDK against a fake llmux. A text about cats gets one direction, others another."""

    def handle(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        seen.append(body)
        if request.url.path == "/v1/embeddings":
            data = [
                {
                    "object": "embedding",
                    "index": i,
                    "embedding": [1.0, 0.0] if "cat" in text else [0.0, 1.0],
                }
                for i, text in enumerate(body["input"])
            ]
            return httpx2.Response(200, json={"object": "list", "data": data})
        message = {"role": "assistant", "content": "They purr."}
        choice = {"index": 0, "message": message, "finish_reason": "stop"}
        return httpx2.Response(200, json={"choices": [choice]})

    return OpenAI(
        base_url="http://llmux.test/v1",
        api_key="llmux_sk_test",
        http_client=httpx2.Client(transport=httpx2.MockTransport(handle)),
    )


def test_split_cuts_at_headings_and_keeps_chunks_small() -> None:
    text = "# A\n\none\n\n## B\n\n" + "x" * 25 + "\n\ntwo"

    chunks = rag.split(text, limit=10)

    assert chunks[0] == "# A\n\none"
    assert all(len(chunk) <= 12 for chunk in chunks)  # plus the paragraph break
    assert "".join(chunks).count("x") == 25


def test_the_closest_chunk_becomes_the_context(tmp_path: Path) -> None:
    (tmp_path / "cats.md").write_text("# Pets\n\nA cat purrs.")
    (tmp_path / "dogs.md").write_text("# Pets\n\nA dog barks.")
    seen: list[dict] = []
    llm, qdrant = gateway(seen), QdrantClient(":memory:")

    assert rag.index(llm, qdrant, tmp_path) == 2
    answer, sources = rag.ask(llm, qdrant, "What does a cat do?", top=1)

    assert (answer, sources) == ("They purr.", ["cats.md"])
    prompt = seen[-1]["messages"][-1]["content"]
    assert "A cat purrs." in prompt
    assert "dog" not in prompt
    assert seen[-1]["model"] == "llmux-chat"


def test_indexing_again_replaces_the_old_chunks(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("A cat.")
    llm, qdrant = gateway([]), QdrantClient(":memory:")

    rag.index(llm, qdrant, tmp_path)
    rag.index(llm, qdrant, tmp_path)

    assert qdrant.count(rag.COLLECTION).count == 1


def test_asking_before_indexing_says_what_to_do() -> None:
    with pytest.raises(SystemExit, match="rag.py index"):
        rag.ask(gateway([]), QdrantClient(":memory:"), "anything")
