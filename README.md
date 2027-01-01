<div align="center">

# llmux

**Your OpenAI code, your own models.**<br>
A self-hosted, OpenAI-compatible gateway for a free GPU that comes and goes,<br>
with a local CPU model as backup.

[![CI](https://github.com/ShaharyarShakir/llmux/actions/workflows/ci.yml/badge.svg)](https://github.com/ShaharyarShakir/llmux/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-FastAPI-3776ab)
![Web](https://img.shields.io/badge/Web-React-61dafb)

[Use it](#use-it-in-your-project) · [Quick start](#quick-start) · [How it works](#how-it-works) · [Benchmark](#benchmark) · [Docs](#documentation)

[![A project using the OpenAI SDK keeps getting answers after the GPU stand-in is stopped](docs/images/demo.gif)](docs/demo.mp4)

**[▶ Watch the demo](docs/demo.mp4)** (74 seconds, captioned, no sound)

</div>

The demo follows [a small docs assistant](examples/rag/README.md) that uses the official OpenAI
SDK. A second model server on the same laptop stands in for the Colab GPU, and the waiting is cut.

## Use it in your project

Keep your OpenAI SDK code. Change the address, the key and the model name:

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8000/v1",  # llmux instead of OpenAI
    api_key="llmux_sk_...",               # an llmux key
)

reply = client.chat.completions.create(
    model="llmux-chat",
    messages=[{"role": "user", "content": "Hello!"}],
)
print(reply.choices[0].message.content)

vectors = client.embeddings.create(model="llmux-embed", input=["Hello!"])
```

Or change no code at all, if it does not set these itself:

```sh
export OPENAI_BASE_URL=http://localhost:8000/v1
export OPENAI_API_KEY=llmux_sk_...
```

You still need to ask for `llmux-chat` or `llmux-embed`. LangChain, LangGraph and n8n can point
at the same address.

## Quick start

You need [Docker](https://docs.docker.com/get-docker/). The first start downloads two models.

**1. Start the gateway and its local model**

```sh
git clone https://github.com/ShaharyarShakir/llmux && cd llmux
echo "LLMUX_ADMIN_TOKEN=$(python3 -c 'import secrets; print(secrets.token_hex(32))')" >> .env
docker compose up -d --build
```

**2. Create an API key.** Open http://localhost:8000/ui/, sign in with the token in `.env`, and
create a key under **Keys**.

**3. Send a request** with the Python code above.

More options are in [docs/docker.md](docs/docker.md). To add a GPU, follow
[docs/colab.md](docs/colab.md).

<details>
<summary><b>Run without Docker</b></summary>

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

</details>

## What you get

| | |
|---|---|
| **OpenAI-compatible API** | Chat with streaming and tool calls, embeddings, model list |
| **Failover** | GPU backends register and send heartbeats; the local model takes over |
| **Keys and limits** | An API key for each app, rate limits and token usage |
| **Admin UI** | Backend health, keys, usage, live benchmarks and a chat playground |
| **Measurements** | A benchmark API and Prometheus metrics at `/metrics` |
| **Ready to run** | Docker Compose, an image built by CI and a Colab notebook tested on a free T4 |
| **Example** | [RAG with Qdrant](examples/rag/README.md) on the unmodified OpenAI SDK |

![A chat answer in the admin UI, with the backend that sent it and its speed](docs/images/chat.png)

## How it works

Free GPUs such as Colab's are useful but unreliable: sessions disconnect, their URLs change and
the hardware differs from one run to the next. llmux hides that behind one address and stable
model names, so client code never changes when the GPU does.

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

## Roadmap

A vision model alias (`llmux-vision`) is planned. See the [roadmap](docs/roadmap.md).

## About

A learning and portfolio project in AI engineering and DevOps, where clarity and measurable
results matter more than scale. Built with Python, FastAPI, httpx, Pydantic, SQLModel on SQLite,
Ollama and ngrok, with React, TypeScript and Vite for the web UI.

## Documentation

- [API](docs/api.md): endpoints, auth, errors, model aliases
- [Architecture](docs/architecture.md): request flow, failover, streaming
- [Colab GPU backend](docs/colab.md)
- [Benchmark](docs/benchmark.md)
- [Docker](docs/docker.md)
- [Demo video](docs/demo-video.md): how it was made, and a script for one with a real GPU
- [Development environment](docs/dev-environment.md)

## License

[MIT](LICENSE)
