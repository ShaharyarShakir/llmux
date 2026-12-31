# Dev environment

`flake.nix` defines the shell (Python 3.15, uv, Node, pnpm, Ollama from nixos-unstable). `.envrc`
loads it with direnv (`use flake`), puts `backend/.venv/bin` and `web/node_modules/.bin` on
PATH and reads `.env`. Run `direnv allow` once, or use `nix develop`.

The shell hook points uv at the Nix Python (`UV_PYTHON_DOWNLOADS=never`) and tells you if
packages are missing: `cd backend && uv sync`, `cd web && pnpm install`.

The backend needs `LLMUX_ADMIN_TOKEN` in `.env` at the repo root (see `docs/api.md`).
`LLMUX_REGISTRATION_TOKEN` is optional: set it to let a Colab GPU register.
`LLMUX_DATABASE_URL` is optional and defaults to `sqlite:///llmux.db`.
`LLMUX_OLLAMA_URL` is optional and defaults to `http://localhost:11434`.

The local backend is Ollama: run `ollama serve`, then pull the two models in the README.

nixpkgs can trail the newest pnpm; `web/package.json` pins `packageManager` so pnpm
switches to that version itself. Update tools with `nix flake update`.
