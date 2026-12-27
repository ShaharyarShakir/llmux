# Git workflow

The owner merges. The agent proposes.

## Allowed
- Create a branch from an up-to-date `main`: `feat/<topic>`, `fix/<topic>`, `docs/<topic>`,
  `chore/<topic>`.
- Commit on that branch. Short imperative messages, one idea per commit
  (`Add API key hashing`, not `updates`).
- Push **that branch only**, then open a pull request against `main` with `gh pr create`.
- Keep a PR small and about one thing. Push follow-up commits to the same branch when asked
  to change it.
- Watch the PR's checks and fix failures on the same branch.

## Not allowed
- Committing or pushing to `main`.
- Merging, approving or closing a PR (`gh pr merge` is off limits, including auto-merge).
- Force-pushing, deleting remote branches that are not yours, rewriting shared history.
- Changing branch protection, repo settings, secrets or workflows' permissions to get
  around a check.

## Before opening a PR
1. `cd backend && uv run ruff check . && uv run pytest` pass.
2. `cd web && pnpm build` passes if the UI changed.
3. No secrets, no `.env`, no generated files in the diff.

## PR description
What changed and why (a few lines), how it was tested, anything the reviewer should look at
closely. Link the roadmap item if there is one.

## Bootstrapping
The owner creates the GitHub repo and makes the first commit on `main`. Everything after
that goes through pull requests.
