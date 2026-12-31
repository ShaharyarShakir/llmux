"""Answer questions about a folder of Markdown files, through llmux and Qdrant.

    uv run rag.py index ../../docs
    uv run rag.py ask "When is a GPU backend considered down?"

The key comes from LLMUX_API_KEY. See README.md.
"""

import argparse
import os
import re
import sys
import uuid
from itertools import batched
from pathlib import Path

from openai import OpenAI
from qdrant_client import QdrantClient, models

COLLECTION = "llmux-rag"
CHAT_MODEL = "llmux-chat"
EMBED_MODEL = "llmux-embed"
CHUNK_CHARS = 1500
# Several chunks in one request, to stay under the gateway's rate limit.
BATCH = 16

PROMPT = (
    "Answer the question using only the context. Name the files you used. "
    "If the context does not answer it, say that you do not know."
)


def split(text: str, limit: int = CHUNK_CHARS) -> list[str]:
    """One chunk per Markdown section; long sections are cut between paragraphs."""
    chunks = []
    for section in re.split(r"(?m)^(?=#{1,6} )", text):
        chunk = ""
        for paragraph in section.split("\n\n"):
            # A paragraph longer than the limit is cut where the limit falls.
            for start in range(0, len(paragraph), limit):
                piece = paragraph[start : start + limit]
                if chunk and len(chunk) + len(piece) > limit:
                    chunks.append(chunk)
                    chunk = ""
                chunk = f"{chunk}\n\n{piece}" if chunk else piece
        chunks.append(chunk)
    return [chunk.strip() for chunk in chunks if chunk.strip()]


def embed(llm: OpenAI, texts: list[str]) -> list[list[float]]:
    reply = llm.embeddings.create(model=EMBED_MODEL, input=texts)
    return [item.embedding for item in reply.data]


def index(llm: OpenAI, qdrant: QdrantClient, folder: Path) -> int:
    """Replace the collection with the chunks of every .md file under `folder`."""
    chunks = [
        {"file": path.relative_to(folder).as_posix(), "text": text}
        for path in sorted(folder.rglob("*.md"))
        for text in split(path.read_text(encoding="utf-8"))
    ]
    if not chunks:
        raise SystemExit(f"No Markdown text found in {folder}")
    # Embed everything first, so that a failure leaves the old index in place.
    vectors = [
        vector
        for batch in batched(chunks, BATCH)
        for vector in embed(llm, [f"{c['file']}\n{c['text']}" for c in batch])
    ]
    if qdrant.collection_exists(COLLECTION):
        qdrant.delete_collection(COLLECTION)
    qdrant.create_collection(
        COLLECTION,
        vectors_config=models.VectorParams(
            size=len(vectors[0]), distance=models.Distance.COSINE
        ),
    )
    qdrant.upload_points(
        COLLECTION,
        [
            models.PointStruct(id=str(uuid.uuid4()), vector=vector, payload=chunk)
            for chunk, vector in zip(chunks, vectors, strict=True)
        ],
        wait=True,
    )
    return len(chunks)


def ask(
    llm: OpenAI, qdrant: QdrantClient, question: str, top: int = 4
) -> tuple[str, list[str]]:
    """The model's answer, and the files its context came from."""
    if not qdrant.collection_exists(COLLECTION):
        raise SystemExit("Nothing is indexed yet: run `uv run rag.py index <folder>`")
    [vector] = embed(llm, [question])
    found = qdrant.query_points(COLLECTION, query=vector, limit=top).points
    context = "\n\n".join(f"[{p.payload['file']}]\n{p.payload['text']}" for p in found)
    reply = llm.chat.completions.create(
        model=CHAT_MODEL,
        messages=[
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"},
        ],
    )
    sources = list(dict.fromkeys(p.payload["file"] for p in found))
    return reply.choices[0].message.content or "", sources


def main() -> None:
    parser = argparse.ArgumentParser(description="RAG over Markdown files with llmux")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("index", help="index a folder").add_argument(
        "folder", type=Path
    )
    commands.add_parser("ask", help="ask a question").add_argument("question")
    args = parser.parse_args()

    key = os.environ.get("LLMUX_API_KEY")
    if not key:
        sys.exit("Set LLMUX_API_KEY to an llmux API key")
    llm = OpenAI(
        base_url=os.environ.get("LLMUX_BASE_URL", "http://localhost:8000/v1"),
        api_key=key,
        max_retries=5,  # waits out a 429 as the gateway asks
    )
    qdrant = QdrantClient(url=os.environ.get("QDRANT_URL", "http://localhost:6333"))

    if args.command == "index":
        print(f"Indexed {index(llm, qdrant, args.folder)} chunks")
    else:
        answer, sources = ask(llm, qdrant, args.question)
        print(f"{answer}\n\nRetrieved from: {', '.join(sources)}")


if __name__ == "__main__":
    main()
