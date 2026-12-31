# Admin web UI (`web/`)

React + TypeScript + Vite, built to static files that FastAPI serves at `/ui/`. It only uses the
`/admin/api/*` endpoints. Keep it plain: no UI framework until it is needed.

Pages: routing (backend health), keys, usage, the benchmark with live results, and a chat
playground.

- Build it with `cd web && pnpm build`, then restart the gateway: it looks for `web/dist` at startup.
- For development, `pnpm dev` passes `/admin` to a gateway on port 8000.
- The admin token stays in memory. Reloading the page, or a 401, signs you out.
- A benchmark goes on while you look at other pages. Stopping it or signing out closes the
  connection, and the gateway then stops too. Results are kept until you sign out.
- The chat uses `POST /admin/api/chat`, because the UI has no API key. Text is shown as is, not as
  Markdown. The conversation is kept until you sign out.
- Tests: Vitest with Testing Library, in jsdom, against a fake `fetch`.

## Design
A datasheet: ink, rules and type, in a light and a dark theme.

- The first page answers one question: where do requests go right now? The diagram and the logo
  are a switch resting on the contact in use.
- Yellow marks the live route and the logo, nothing else. On white it is a highlighter behind black
  ink; in the dark it is the wire itself. Dark is its own design, not the light one inverted.
- Being down is said in words, with a cross. Never by colour alone.
- Say why something is wrong and what to do, and say so when the data on screen is old.
- The theme follows the system until you use the switch. That choice is the only thing the UI
  keeps in browser storage.
- Schibsted Grotesk for reading, Red Hat Mono only for values you copy. Both are bundled, so the
  UI makes no outside requests.
