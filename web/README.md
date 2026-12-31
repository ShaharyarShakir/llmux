# llmux admin UI

`pnpm dev` serves it at http://localhost:5173/ui/ and passes `/admin` to a gateway on port 8000.
`pnpm build` writes `dist/`, which the gateway serves at `/ui/`. `pnpm test` and `pnpm lint` run
the checks. Design notes: `../docs/web-ui.md`.
