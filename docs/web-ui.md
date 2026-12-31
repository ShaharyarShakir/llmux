# Admin web UI (`web/`)

React + TypeScript + Vite, built to static files that FastAPI serves at `/ui/`. It only uses the
`/admin/api/*` endpoints. Keep it plain: no UI framework until it is needed.

Pages: API keys and backend health are done. Usage, the benchmark with live results and the
chat playground come next.

- Build it with `cd web && pnpm build`, then restart the gateway: it looks for `web/dist` at startup.
- For development, `pnpm dev` passes `/admin` to a gateway on port 8000.
- The admin token stays in memory. Reloading the page, or a 401, signs you out.
- Tests: Vitest with Testing Library, in jsdom, against a fake `fetch`.
