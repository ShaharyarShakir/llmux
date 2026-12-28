# Colab notebook (`notebooks/`)

Steps: detect the GPU, choose models by memory, install and start Ollama, load the chat and
embedding models, open a Cloudflare quick tunnel, register the tunnel URL with the gateway
and keep sending heartbeats.

| GPU | Chat model tier |
|---|---|
| A100 | largest (about 27B), long context |
| L4 | about 12B |
| T4 | same model, smaller context window |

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

Allow a manual override. Keep models loaded between requests; use flash attention and KV
cache quantisation to fit the GPU. Secrets (registration token, tunnel settings) come from
Colab Secrets, never from the notebook text. Sessions disconnect: the gateway must cope.
