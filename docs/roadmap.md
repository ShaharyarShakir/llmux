# Roadmap

1. Gateway core: keys, rate limits, Ollama backend, chat/embeddings/models endpoints.
2. Colab notebook, registration and heartbeat, failover, benchmark.
3. Web UI, metrics, Docker Compose, CI (GitHub Actions: lint, test, image to GHCR).
4. RAG example (Qdrant), Terraform deploy, README with architecture diagram and benchmark table.

## Status
Scaffolded: `backend/` (FastAPI with `/healthz` only), `web/` (Vite React TS template),
dev shell. Start with phase 1.
