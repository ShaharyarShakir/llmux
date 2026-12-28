# Benchmark

Measures per backend: tokens per second, time to first token, and how many concurrent users
it handles before latency degrades. Started from the web UI with live results (SSE).
Run it on T4, L4, A100 and the local CPU, and put the results in the README as a table.
Use a fixed prompt set so runs compare fairly.

## API
`POST /admin/api/bench` (admin token) with `{"backend": "local", "levels": [1, 2, 4, 8], "max_tokens": 128}`.
`backend` is `local` or a registered backend's name. Each level sends that many streamed chat
requests at once, taking the fixed prompts in `bench.py` in turn, and the next level starts when
it finishes. The reply is SSE: one event per level, then `data: [DONE]`:

```json
{"backend": "local", "concurrency": 4, "requests": 4, "errors": 0, "seconds": 12.3,
 "first_token_seconds_avg": 0.8, "first_token_seconds_p95": 1.1,
 "tokens_per_second_per_request": 21.4, "tokens_per_second_total": 80.2}
```

Time to first token counts the first content or reasoning token. Per-request speed is measured
after that token. Failed requests are counted in `errors` and left out of the rest. Latency
degrades where `first_token_seconds_p95` climbs or per-request speed drops as the level grows.
One benchmark runs at a time (409 otherwise). It calls the backend directly, not through
failover.
