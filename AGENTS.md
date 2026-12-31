# llmux

OpenAI-compatible gateway for language models. Apps (LangChain, LangGraph, n8n, the
OpenAI SDKs) call one endpoint; llmux routes each request to a healthy backend: a local
CPU model or a Colab GPU session. A learning and portfolio project (AI engineering +
DevOps). Clarity and measurable results matter more than scale.

## Layout

- `backend/`: Python API (uv). Entry point `src/llmux/main.py`.
- `web/`: admin UI (React + TypeScript + Vite, pnpm).
- `examples/rag/`: RAG example with Qdrant (its own uv project).
- `notebooks/`: Colab notebook for GPU backends.
- `docs/`: design details. Read only the file that matches your task (below).

## Stack

Latest stable versions of everything. Scaffold with the official tools.
Python (currently 3.15) with **uv**; FastAPI (use the FastAPI CLI), httpx, Pydantic v2,
SQLModel on SQLite, prometheus-client; tests pytest + respx; lint ruff.
Web: React + TS + Vite with **pnpm**. Backends: Ollama first. Tunnel: ngrok.
Never use pip, npm or yarn.

## Commands

Run `direnv allow` once (or `nix develop`) to get the toolchain. Then:

```
cd backend && uv sync
cd backend && uv run fastapi dev src/llmux/main.py    # dev server
cd backend && uv run fastapi run src/llmux/main.py    # production server
cd backend && uv run pytest
cd backend && uv run ruff check . && uv run ruff format .
cd web && pnpm install && pnpm dev
cd web && pnpm lint && pnpm test && pnpm build     # the build is served at /ui/
```

## Rules

- Keep it small. No abstraction until a second use needs it.
- Endpoints match OpenAI's request/response JSON so unmodified SDKs work.
- Secrets never go in code, notebooks or the repo (env vars; Colab Secrets).
- Every feature ships with a test. Mock backends with respx; CI has no GPU.
- No new dependency without a stated reason. Lockfiles are committed.
- Git: work on a branch, never on `main`. Commit there, push the branch and open a pull
  request. **Never commit or push to `main`, never merge a PR, never force-push, never
  rewrite shared history.** The owner reviews and merges every PR. Details:
  `docs/git-workflow.md`.
- Do not create remote repos or publish packages. Do not push anything except your own branch.

## Docs: read when needed

| Working on | Read |
|---|---|
| Endpoints, auth, errors, model aliases | `docs/api.md` |
| Request flow, failover, tool-call streaming, transport | `docs/architecture.md` |
| The Colab notebook and tunnel | `docs/colab.md` |
| The benchmark | `docs/benchmark.md` |
| The admin web UI | `docs/web-ui.md` |
| Branches, commits, pull requests | `docs/git-workflow.md` |
| Dev shell, direnv, tooling versions | `docs/dev-environment.md` |
| Docker Compose and the GHCR image | `docs/docker.md` |
| The demo video | `docs/demo-video.md` |
| Build order and current status | `docs/roadmap.md` |
