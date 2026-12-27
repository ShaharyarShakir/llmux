# API

Everything is JSON. Streaming is SSE: `data: {json}` lines, ending with `data: [DONE]`.

| Part | Endpoints | Auth |
|---|---|---|
| OpenAI-compatible | `POST /v1/chat/completions` (streaming, tools, images), `POST /v1/embeddings`, `GET /v1/models` | `Bearer llmux_sk_...` |
| Admin (used by the web UI) | `/admin/api/keys` (create, revoke), `/backends` (list, health), `/usage`, `/bench` (start, live results) | admin login |
| Backend registration | `POST /admin/api/backends/register`, then a heartbeat every 30 s | registration token |
| Ops | `GET /healthz`, `/readyz`, `/metrics` (Prometheus) | none |

## Model aliases
Clients ask for stable names: `llmux-chat`, `llmux-embed`, `llmux-vision`. llmux maps each
alias to the real model the healthy backend runs, so clients never change when the GPU does.

## Errors
OpenAI's shape: `{"error": {"message": "...", "type": "...", "code": "..."}}`.
401 bad key. 429 rate limited, with `Retry-After`. 503 no healthy backend.

## Client examples
Python: `ChatOpenAI(base_url=".../v1", api_key=KEY, model="llmux-chat")`;
`OpenAIEmbeddings(..., model="llmux-embed", check_embedding_ctx_length=False)`.
TypeScript: `new ChatOpenAI({ model: "llmux-chat", apiKey, configuration: { baseURL } })`.
n8n: OpenAI credential with the base URL; turn the Responses API option off.
