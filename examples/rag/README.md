# RAG with llmux and Qdrant

`rag.py` answers questions about a folder of Markdown files. It uses the unmodified OpenAI SDK:
only the base URL and the model names (`llmux-embed`, `llmux-chat`) point at llmux.

1. It cuts each file into chunks at its headings and embeds them with `llmux-embed`.
2. Qdrant stores the vectors.
3. For a question it takes the four closest chunks and asks `llmux-chat` to answer from them.

## Run it

Start llmux (`docs/docker.md`, or the quick start in the main README) and create an API key at
http://localhost:8000/ui/. Then:

```sh
cd examples/rag
docker compose up -d          # Qdrant
export LLMUX_API_KEY=llmux_sk_...
uv run rag.py index ../../docs
uv run rag.py ask "When is a GPU backend considered down?"
```

`LLMUX_BASE_URL` (default `http://localhost:8000/v1`) and `QDRANT_URL` (default
`http://localhost:6333`) point it elsewhere. Indexing replaces what was there.

On a CPU the answer can take minutes; a Colab GPU is much faster. Failover does not break the
index: llmux only sends embeddings to a backend that runs the same embedding model.

## Test

`uv run pytest` needs no gateway and no Qdrant server.
