# Colab notebook (`notebooks/`)

Steps: detect the GPU, choose models by memory, install and start Ollama, load the chat and
embedding models, open a Cloudflare quick tunnel, register the tunnel URL with the gateway
and keep sending heartbeats.

| GPU | Chat model tier |
|---|---|
| A100 | largest (about 27B), long context |
| L4 | about 12B |
| T4 | same model, smaller context window |

Allow a manual override. Keep models loaded between requests; use flash attention and KV
cache quantisation to fit the GPU. Secrets (registration token, tunnel settings) come from
Colab Secrets, never from the notebook text. Sessions disconnect: the gateway must cope.
