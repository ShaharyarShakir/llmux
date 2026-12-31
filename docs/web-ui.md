# Admin web UI (`web/`)

React + TypeScript + Vite, built to static files that FastAPI serves at `/ui/`. It only uses the
`/admin/api/*` endpoints. Keep it plain: no UI framework until it is needed.

Pages: routing (backend health) and keys are done. Usage, the benchmark with live results and the
chat playground come next.

- Build it with `cd web && pnpm build`, then restart the gateway: it looks for `web/dist` at startup.
- For development, `pnpm dev` passes `/admin` to a gateway on port 8000.
- The admin token stays in memory. Reloading the page, or a 401, signs you out.
- Tests: Vitest with Testing Library, in jsdom, against a fake `fetch`.

## Design
- The first page answers one question: where do requests go right now? The diagram and the logo
  are the circuit symbol for a multiplexer.
- Cobalt marks the live route and things you can act on. Green and red only mean healthy and down,
  and always come with words.
- Say why something is wrong and what to do, and say so when the data on screen is old.
- Red Hat Text for reading, Red Hat Mono only for values you copy. Both are bundled, so the UI
  makes no outside requests.
