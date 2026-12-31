# Roadmap

1. Gateway core: keys, rate limits, Ollama backend, chat/embeddings/models endpoints.
   CI (lint, test, web build) runs from the first PR.
2. Colab notebook, registration and heartbeat, failover, benchmark.
3. Web UI, metrics, Docker Compose, CI image build to GHCR.
4. RAG example (Qdrant), README with architecture diagram and benchmark table, demo video.

## Status
Phase 1, one PR per step:

- [x] Foundation: settings, SQLite, OpenAI-shaped errors, `/readyz`, CI
- [x] API keys: create, revoke, hash, bearer check
- [x] Models and embeddings: aliases, Ollama client
- [x] Chat: normal and streaming, retry, cancellation
- [x] Streamed tool calls
- [x] Rate limits and usage

Phase 2, one PR per step:

- [x] Colab notebook (run on a free T4 on 2026-12-31: chat, streaming, tool calls, embeddings, failover)
- [x] Backend registration and heartbeat
- [x] Failover
- [x] Benchmark API (`POST /admin/api/bench`; T4 and CPU results are in the README)

Phase 3, one PR per step:

- [x] Web UI: sign-in, API keys, backend health
- [x] Web UI: usage
- [x] Web UI: live benchmark
- [x] Web UI: chat playground
- [x] Metrics
- [x] Docker Compose and the image on GHCR

Phase 4, one PR per step:

- [x] RAG example (Qdrant)
- [x] README with architecture diagram and benchmark table
- [x] Demo video (`docs/demo.mp4`, see `docs/demo-video.md`)

Left out: a Terraform deploy and benchmarks on L4 and A100. Both cost money, and the project runs
for free without them.

Tunnel: ngrok (streams SSE; a Cloudflare quick tunnel buffers it). See `docs/colab.md`.
