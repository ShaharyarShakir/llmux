# API

Everything is JSON. Streaming is SSE: `data: {json}` lines, ending with `data: [DONE]`.

| Part | Endpoints | Auth |
|---|---|---|
| OpenAI-compatible | `POST /v1/chat/completions` (streaming, tools, images), `POST /v1/embeddings`, `GET /v1/models` | `Bearer llmux_sk_...` |
| Admin (used by the web UI) | `/admin/api/keys` (create, list, revoke), `/backends` (list, health), `/usage`, `/bench` (start, live results), `/chat` (playground) | `Bearer <admin token>` |
| Backend registration | `POST /admin/api/backends/register`, then a heartbeat every 30 s | registration token |
| Ops | `GET /healthz`, `/readyz`, `/metrics` (Prometheus) | none |

## Admin token
One admin, one token: `LLMUX_ADMIN_TOKEN` (at least 16 characters, e.g. `openssl rand -hex 32`).
The server refuses to start without it. Compare it in constant time. The web UI keeps it in
memory only, never in browser storage.

## API keys
- `POST /admin/api/keys` with `{"name": "..."}` returns 201 and the key, shown only this once.
- `GET /admin/api/keys` lists keys (name, last four characters, times), never the key or its hash.
- `DELETE /admin/api/keys/{id}` revokes at once. The row stays, so usage can still name it.

Keys are `llmux_sk_` plus 256 random bits. Only the SHA-256 hash is stored. Times are Unix seconds.

## Backend registration
`POST /admin/api/backends/register` with the registration token, `LLMUX_REGISTRATION_TOKEN`
(at least 16 characters; unset turns registration off). It answers 204. The notebook sends it
every 30 s: the heartbeat is the same request, so it creates or refreshes the backend called
`name`.

```json
{"name": "colab-tesla-t4", "url": "https://....ngrok-free.app", "token": "...",
 "chat_model": "qwen3.5:9b", "embed_model": "qwen3-embedding:0.6b", "context_length": 8192}
```

The gateway sends `token` as the bearer token on every request to that backend. It is stored as
is, because the gateway must send it, and no endpoint returns it.

`GET /admin/api/backends` lists backends with `healthy`, which is false after 90 s without a
heartbeat (three missed), or after a request to it fails, until its next heartbeat.

Chat and embeddings go to a healthy backend first and to the local Ollama otherwise. Embeddings
only go to a backend whose `embed_model` is the gateway's `LLMUX_EMBED_MODEL`.

## Model aliases
Clients ask for stable names: `llmux-chat`, `llmux-embed`, `llmux-vision`. llmux maps each
alias to the real model the healthy backend runs, so clients never change when the GPU does.
Local defaults, set in config: chat `qwen3:1.7b`, embeddings `qwen3-embedding:0.6b`
(`LLMUX_CHAT_MODEL`, `LLMUX_EMBED_MODEL`). Pull both first with `ollama pull <model>`. There is
no local vision model: `llmux-vision` returns 503 unless a GPU backend is up.

## Metrics
`GET /metrics` is for Prometheus. It has no auth, so no label names a key; it does show the
names of the GPU backends. The local model is the backend `local`.

| Metric | Labels | What |
|---|---|---|
| `llmux_requests_total` | `path`, `status` | requests to `/v1` |
| `llmux_request_duration_seconds` | `path` | histogram, to the end of the stream |
| `llmux_time_to_first_token_seconds` | `backend` | histogram, streamed chat without `tools` |
| `llmux_tokens_total` | `model`, `type` | prompt and completion tokens served to API keys |
| `llmux_backend_errors_total` | `backend`, `status` | failed calls, also mid-stream |
| `llmux_failovers_total` | `backend` | requests moved on from a failed backend |
| `llmux_backend_up` | `backend` | 1 if the GPU backend is healthy |

A stream that fails after it started still counts as status 200; the backend error counter
shows it. Benchmarks are not counted. Counters reset on restart.

## Errors
OpenAI's shape: `{"error": {"message": "...", "type": "...", "param": null, "code": null}}`.
400 invalid request.
401 bad key (code `invalid_api_key`) or admin token (`invalid_admin_token`). 429 rate limited, with `Retry-After`. 503 no healthy backend.
404 unknown model (`model_not_found`). 502 the backend failed. 504 the backend timed out.

## Rate limits and usage
Each API key gets `LLMUX_RATE_LIMIT_PER_MINUTE` requests (default 60, 0 turns it off) in any
sliding 60 s. Over that, 429 `rate_limit_exceeded` with `Retry-After` in seconds. The counter
is in memory: it resets on restart and is per process.
Every served request stores its token counts (key, alias, prompt, completion). Streams ask
the backend for them even if the client did not, and the extra event is dropped. A stream the
client abandons is not recorded. `GET /admin/api/usage?since=<unix seconds>` returns totals
per key and alias.

## Chat
llmux checks `model`, `messages` and `stream`; everything else goes to the backend as is.
`max_completion_tokens` is sent as `max_tokens`, the only name Ollama knows.
A failure before the first event gets a normal error status. After that the 200 is already
sent, so the stream ends with a `data: {"error": ...}` event and no `[DONE]`.

## Playground
`POST /admin/api/chat` with `{"messages": [...]}` streams a reply for the web UI, with the same
failover as `/v1`. The first event names who answers: `{"backend": "colab-tesla-t4", "model":
"qwen3.5:9b"}`, where a null `backend` is the local model. Then come the same events as `/v1`, but
with the real model's name. It has no API key, so no rate limit applies and no usage is stored.

## Embeddings
`input` is a string or a list of strings. Token arrays are rejected with 400, which is why
LangChain needs `check_embedding_ctx_length=False`.

## Client examples
Python: `ChatOpenAI(base_url=".../v1", api_key=KEY, model="llmux-chat")`;
`OpenAIEmbeddings(..., model="llmux-embed", check_embedding_ctx_length=False)`.
TypeScript: `new ChatOpenAI({ model: "llmux-chat", apiKey, configuration: { baseURL } })`.
n8n: OpenAI credential with the base URL; turn the Responses API option off.
