# Colab notebook (`notebooks/llmux_backend.ipynb`)

Steps: detect the GPU, choose models by memory, install and start Ollama, load the chat and
embedding models, open a Cloudflare quick tunnel, register the tunnel URL with the gateway
and keep sending heartbeats.

| GPU (memory) | Chat model | Context |
|---|---|---|
| A100 (35 GB+) | `qwen3.5:27b` | 32k |
| L4 (20 GB+) | `qwen3.5:9b` | 32k |
| T4 (12 GB+) | `qwen3.5:9b` | 8k |

`CHAT_MODEL_OVERRIDE` and `CONTEXT_OVERRIDE` in the first cell replace the choice. The
embedding model is `qwen3-embedding:0.6b` on every backend: vectors from different models
do not mix.

**The tunnel is locked.** Ollama has no authentication, so an ngrok Traffic Policy allows only
`/v1/` requests with `Authorization: Bearer <backend token>`. The notebook checks this through
the public URL and closes the tunnel if the check fails. In CEL, use `hasReqHeader` /
`getReqHeader`: `req.headers` keys are lowercased.

**Tunnel: test before building on it.** Cloudflare quick tunnels may not support SSE, which
would break streaming. Test with a tiny SSE endpoint first. If it fails, try Tailscale (Colab
joins the tailnet with an auth key; Colab has no kernel network device, so test that too), then
a named Cloudflare tunnel or ngrok.

**Result (2026-12-27): a quick tunnel buffers SSE.** A 5-event endpoint, one event per second,
arrives instantly and directly but in one burst at the end through `cloudflared tunnel --url`
(QUIC and `--protocol http2` alike, with and without 8 KB of padding per event). The test ran
from a dev machine, not Colab, but the buffering is at the Cloudflare edge, so Colab will
behave the same. A quick tunnel cannot carry live token streaming.

**ngrok streams SSE: use it.** Same endpoint, same day, free plan, `ngrok http <port>`: the
events arrived one second apart on both runs. Also tested from a dev machine, not Colab. The
notebook reads the authtoken from Colab Secrets. The free URL can change between sessions,
which registration already covers. Check the free plan's request and bandwidth limits
before benchmarking through it. A Tailscale test was inconclusive (the tailnet's ACL blocked
the test nodes); a named Cloudflare tunnel is untested.

Models stay loaded between requests, with flash attention and a `q8_0` KV cache to fit the
GPU. Secrets (tunnel, registration and backend tokens) come from Colab Secrets, never from the
notebook text. Sessions disconnect: the gateway must cope.
