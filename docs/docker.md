# Docker

`compose.yaml` runs the gateway with its own Ollama, so the host needs only Docker.

Put the admin token in `.env` at the repo root, then start:

```sh
echo "LLMUX_ADMIN_TOKEN=$(python3 -c 'import secrets; print(secrets.token_hex(32))')" >> .env
docker compose up -d --build     # builds from this checkout
docker compose up -d             # or uses the published image, if it can be pulled
```

The first start downloads the two models. The gateway starts when they are there:
http://localhost:8000/ui/. To stop: `docker compose down` (`-v` also deletes the database and
the models).

- `.env` can also set `LLMUX_REGISTRATION_TOKEN`, `LLMUX_RATE_LIMIT_PER_MINUTE`,
  `LLMUX_CHAT_MODEL`, `LLMUX_EMBED_MODEL` and `LLMUX_PORT` (default 8000).
- The port is published on 127.0.0.1 only. A tunnel on the same machine still reaches it; see
  `docs/colab.md`. `/metrics` has no auth.
- The database is in the `data` volume, apart from the one a local `uv run` uses.
- The containers run Ollama on the CPU.

## Image
CI builds the image on every pull request and pushes it to
`ghcr.io/shaharyarshakir/llmux` from `main`, tagged `latest` and `sha-<commit>`, for amd64.
GHCR makes a new package private: change its visibility on GitHub to pull without signing in.
