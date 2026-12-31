# llmux

**A self-hosted, OpenAI-compatible gateway that puts a local CPU model and Google Colab GPU
sessions behind one endpoint.**

Apps built with the OpenAI SDKs, LangChain, LangGraph or n8n point at llmux instead of
OpenAI. llmux sends each request to a healthy backend: a Colab GPU when one is connected,
a local [Ollama](https://ollama.com) model when it is not.

[![The main model server is switched off, and the next answer comes from the local model](docs/images/demo.gif)](docs/demo.mp4)

**[Watch the demo](docs/demo.mp4)** (67 seconds, with sound). A second model server on the same
laptop stands in for the Colab GPU, and the waiting is sped up.

## Why

Free and cheap GPUs such as Colab's are useful but unreliable: sessions disconnect, their URLs
change and the hardware differs from one run to the next. llmux hides that behind a stable
API and stable model names (`llmux-chat`, `llmux-embed`), so client code never
changes when the GPU does.

It is also a learning and portfolio project in AI engineering and DevOps. Clarity and
measurable results matter more than scale.

## How it works

```mermaid
flowchart LR
    apps["Your apps<br/>OpenAI SDK, LangChain, n8n"]
    ui["Admin UI<br/>React"]
    subgraph gateway["llmux gateway (FastAPI)"]
        checks["API key<br/>and rate limit"] --> router["Routing<br/>and failover"]
    end
    db[("SQLite<br/>keys, usage, backends")]
    gpu["Colab GPU<br/>Ollama"]
    cpu["Local CPU<br/>Ollama"]
    prom["Prometheus"]

    apps -->|"/v1"| checks
    ui -->|"/admin/api"| gateway
    gateway --- db
    router -->|"1. preferred, through ngrok"| gpu
    router -->|"2. fallback"| cpu
    gpu -.->|"heartbeat every 30 s"| gateway
    prom -.->|"/metrics"| gateway
```

A Colab session registers itself with the gateway and sends a heartbeat every 30 seconds.
If it disappears, requests fall back to the local model. A request that fails before any of the
answer was sent moves to the next backend, so the app gets an answer instead of an error.

![A chat answer in the admin UI, with the backend that sent it and its speed](docs/images/chat.png)

## What works today

- OpenAI-compatible chat (streaming and tool calls), embeddings and model list
- Per-user API keys, rate limits and token usage
- An admin web UI for backend health, API keys, usage, live benchmarks and a chat playground
- Backend registration, heartbeat and failover
- A benchmark API: time to first token, tokens per second and behaviour under concurrency
- A Colab notebook for the GPU backend, tested on a free T4
- Prometheus metrics at `/metrics`
- Docker Compose with a local Ollama, and an image built by CI
- A [RAG example](examples/rag/README.md) with Qdrant, using the unmodified OpenAI SDK

## Benchmark

Tokens per second for all users together, and the p95 wait for the first token. The models
differ, so this compares the two setups, not only the hardware.

| Users at once | T4: tokens/s | T4: first token | CPU: tokens/s | CPU: first token |
|---|---|---|---|---|
| 1 | 23.8 | 1.1 s | 16.7 | 0.4 s |
| 2 | 25.9 | 5.4 s | 18.1 | 7.3 s |
| 4 | 25.6 | 15.3 s | 15.8 | 24.9 s |
| 8 | 27.1 | 33.5 s | 16.1 | 56.2 s |

T4: free Colab, `qwen3.5:9b`, through ngrok. CPU: laptop Core i5-10310U, `qwen3:1.7b`.
One run on 2026-12-31, up to 128 tokens per reply. Requests queue one at a time, so more users
wait longer while the total speed stays flat.

## Limits

- It is built for one person or a small team: one admin, one process and SQLite.
- The local fallback is a much smaller model, so answers get simpler while the GPU is away.
- Colab sessions end after 12 hours at most, often sooner. Google's
  [rules for free Colab](https://research.google.com/colaboratory/faq.html) restrict web services
  and use mainly through another web UI, and it can stop a session without warning. Check that
  your use is allowed. The notebook is for experiments, not for production.

## What is planned

- A vision model alias (`llmux-vision`)

See the [roadmap](docs/roadmap.md) for the build order.

## Quick start

With Docker, see [docs/docker.md](docs/docker.md). Without it:

You need [Nix](https://nixos.org) for the dev shell (or your own Python 3.15 and
[uv](https://docs.astral.sh/uv/)) and a running Ollama.

```sh
ollama pull qwen3:1.7b
ollama pull qwen3-embedding:0.6b

nix develop                   # or: direnv allow
export LLMUX_ADMIN_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
echo "$LLMUX_ADMIN_TOKEN"     # you need it again below
cd backend && uv sync
uv run fastapi dev src/llmux/main.py
```

In a second terminal, set `LLMUX_ADMIN_TOKEN` to the same value and create an API key:

```sh
curl http://localhost:8000/admin/api/keys \
  -H "Authorization: Bearer $LLMUX_ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name": "me"}'
```

Or create it in the admin UI: run `cd web && pnpm install && pnpm build`, restart the gateway and
open http://localhost:8000/ui/.

Then use any OpenAI client:

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key="llmux_sk_...")
reply = client.chat.completions.create(
    model="llmux-chat",
    messages=[{"role": "user", "content": "Hello!"}],
)
print(reply.choices[0].message.content)
```

## Built with

Python, FastAPI, httpx, Pydantic, SQLModel on SQLite, Ollama and ngrok; React, TypeScript and
Vite for the web UI.

## Documentation

- [API](docs/api.md): endpoints, auth, errors, model aliases
- [Architecture](docs/architecture.md): request flow, failover, streaming
- [Colab GPU backend](docs/colab.md)
- [Benchmark](docs/benchmark.md)
- [Docker](docs/docker.md)
- [Demo video](docs/demo-video.md): how it was made, and a script for one with a real GPU
- [Development environment](docs/dev-environment.md)
