# Architecture

## Request path
Check key, apply rate limit, pick a healthy backend for the alias, forward, count tokens,
record metrics, log usage.

## Tool-call streaming fix
When a streaming request carries `tools`, read the backend's whole reply first and emit the
complete tool call (name, arguments, id) as one SSE event. Split chunks make agents loop.
Plain text and image requests stream through unchanged.

## Backends and failover
Backends register and send a heartbeat every 30 s. A backend is down after 2-3
missed heartbeats, or immediately when a connection to it fails. When the GPU backend is
down, fall back to the local model and say so in logs and UI.
Backend priority: GPU first, local CPU last.
A request moves to the next backend on a connection failure or an error reply, but only while
the client has been sent nothing. A 400 (the client's fault) and a read timeout do not move it.

## Transport
HTTP + SSE for the public API and for talking to Ollama: OpenAI clients expect it.
Reliability comes from timeouts, one retry if the connection fails before the first byte,
health checks, and cancelling the backend call when the client disconnects. Later: a
WebSocket link where Colab connects out to the gateway, replacing the tunnel.

## Storage
SQLite via SQLModel: API keys (store only a hash), usage rows (key, model, token counts,
time), backends. Move to Postgres only if needed.
