# Roadmap

1. Gateway core: keys, rate limits, Ollama backend, chat/embeddings/models endpoints.
   CI (lint, test, web build) runs from the first PR.
2. Colab notebook, registration and heartbeat, failover, benchmark.
3. Web UI, metrics, Docker Compose, CI image build to GHCR.
4. RAG example (Qdrant), Terraform deploy, README with architecture diagram and benchmark table.

## Status
`web/` is still the Vite template. Phase 1, one PR per step:

- [x] Foundation: settings, SQLite, OpenAI-shaped errors, `/readyz`, CI
- [x] API keys: create, revoke, hash, bearer check
- [x] Models and embeddings: aliases, Ollama client
- [x] Chat: normal and streaming, retry, cancellation
- [x] Streamed tool calls
- [x] Rate limits and usage

Before phase 2: SSE through a Cloudflare quick tunnel fails (buffered). Test the alternatives
in `docs/colab.md` and pick one.
