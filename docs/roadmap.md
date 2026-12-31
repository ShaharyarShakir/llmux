# Roadmap

1. Gateway core: keys, rate limits, Ollama backend, chat/embeddings/models endpoints.
   CI (lint, test, web build) runs from the first PR.
2. Colab notebook, registration and heartbeat, failover, benchmark.
3. Web UI, metrics, Docker Compose, CI image build to GHCR.
4. RAG example (Qdrant), Terraform deploy, README with architecture diagram and benchmark table.

## Status
Phase 1, one PR per step:

- [x] Foundation: settings, SQLite, OpenAI-shaped errors, `/readyz`, CI
- [x] API keys: create, revoke, hash, bearer check
- [x] Models and embeddings: aliases, Ollama client
- [x] Chat: normal and streaming, retry, cancellation
- [x] Streamed tool calls
- [x] Rate limits and usage

Phase 2, one PR per step:

- [x] Colab notebook (not yet run on a real GPU)
- [x] Backend registration and heartbeat
- [x] Failover
- [x] Benchmark API (`POST /admin/api/bench`; the web UI and the real GPU runs come later)

Phase 3, one PR per step:

- [x] Web UI: sign-in, API keys, backend health
- [ ] Web UI: usage
- [ ] Web UI: live benchmark
- [ ] Web UI: chat playground
- [ ] Metrics
- [ ] Docker Compose and the image on GHCR

Tunnel: ngrok (streams SSE; a Cloudflare quick tunnel buffers it). See `docs/colab.md`.
