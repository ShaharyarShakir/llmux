# Demo video

`docs/demo.mp4` is linked from the README, and `docs/images/demo.gif` shows its SDK code and
failover scenes. It follows `examples/rag`, which uses the OpenAI SDK, and the terminal output is
from real runs against a local gateway. A second Ollama container (`qwen3:1.7b`) stood in for the
Colab GPU and was stopped during the recording; the fallback was `qwen3:0.6b`. The video says so
on screen, and shows how much waiting was cut. It has no sound: captions carry the story.

The rest of this page is for recording a version with a real Colab GPU.

About 90 seconds, for someone who has never seen llmux. The point to land: **the GPU disappears
and the app does not notice.** Record at 1920x1080 with the browser zoomed to 125%.

## Before recording

1. Start the gateway and create a key called `demo-app` at http://localhost:8000/ui/. The
   gateway needs `LLMUX_REGISTRATION_TOKEN` set.
2. In Colab, add the secrets `NGROK_AUTHTOKEN` and `LLMUX_BACKEND_TOKEN` (letters, digits, `-`
   and `_`), pick a T4 and run all cells. Copy the address after `Tunnel:`.
3. The gateway is on your laptop, where Colab cannot reach it, so send the heartbeat from the
   laptop. Leave this running in a terminal you will not show:

   ```sh
   export LLMUX_REGISTRATION_TOKEN=...   # the gateway's
   export BACKEND_TOKEN=...              # the LLMUX_BACKEND_TOKEN secret
   export TUNNEL_URL=https://...         # from the notebook
   while true; do
     curl -fsS http://localhost:8000/admin/api/backends/register \
       -H "Authorization: Bearer $LLMUX_REGISTRATION_TOKEN" \
       -H "Content-Type: application/json" \
       -d "{\"name\": \"colab-tesla-t4\", \"url\": \"$TUNNEL_URL\", \"token\": \"$BACKEND_TOKEN\",
            \"chat_model\": \"qwen3.5:9b\", \"embed_model\": \"qwen3-embedding:0.6b\",
            \"context_length\": 8192}"
     sleep 30
   done
   ```

4. Save the Python example from the README as `demo.py`, with the key read from an environment
   variable. Run it once.
5. Send the local model one message before the GPU connects, so it is loaded and answers quickly.
6. Sign in to the UI. Hide bookmarks and notifications.

**Never show** a token, an API key, Colab's Secrets panel or the notebook's address. Anything
that was on screen must be replaced before you publish.

## Script

| Time | On screen | Say |
|---|---|---|
| 0:00 | Routing page: chat goes to `colab-tesla-t4` | "Free GPUs are useful, but they disappear. I built llmux so that my apps don't care when they do." |
| 0:10 | The diagram in the README | "It's one endpoint that speaks the OpenAI API. Behind it are a Colab GPU and a small model on my laptop." |
| 0:22 | `demo.py`, with `base_url` highlighted, then run it | "This is the normal OpenAI SDK. The only things I changed are the address, the key and the model name." |
| 0:35 | Chat page: ask a short question. Point at "Answered by colab-tesla-t4" | "The answer streams from the GPU, and the page shows which backend sent it." |
| 0:48 | Stop the last Colab cell and the heartbeat loop. Ask again. Point at "Answered by the local model" | "Now I'll kill the GPU. Same question, no error: llmux noticed and used the local model instead." |
| 1:08 | Routing page: the GPU is down, chat goes to the local model | "The route has changed, and my app's code hasn't." |
| 1:14 | Usage page, then the benchmark table in the README | "It also has API keys, rate limits, usage and a benchmark, so I can measure the difference." |
| 1:24 | The repository page | "It's built with FastAPI, React and Docker. The code and the numbers are on GitHub." |

Cut the waiting out of the CPU answer, but put "sped up" on screen where you do.

## Publish

Replace `docs/demo.mp4` and `docs/images/demo.gif`, keep both small (a few MB), and update the
note under the video in the README.
