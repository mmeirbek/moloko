# Contributing to moloko

Thank you for helping. moloko is a self-hosted personal AI companion; one installation serves one
person. Contributions that keep it private, reliable and cheap to run are the most welcome.

## Before you start

- Read [CLAUDE.md](CLAUDE.md) (short rules), [shvluup-spec.md](shvluup-spec.md) section 3 (the
  invariants that must never break) and [docs/roadmap.md](docs/roadmap.md) (what is planned).
- For anything larger than a bug fix, open an issue first so we can agree on the approach.
- New dependencies: follow [docs/external-repositories.md](docs/external-repositories.md) — check
  the license (permissive, OSI-approved), the activity, pin a version, and add a row to the
  dependency register in [docs/decisions.md](docs/decisions.md). Do not copy code from AGPL/GPL
  or source-available projects.

## Workflow

1. Fork, create a branch from `main`.
2. Make small commits; each one should build and pass the tests.
3. Run all checks: `infrastructure/scripts/check.sh` (backend only:
   `infrastructure/scripts/test-api.sh`).
4. If you changed API schemas: `cd apps/api && uv run python scripts/export_openapi.py && cd ../.. && npm run generate:types`.
5. Open a pull request: what changed, why, how you tested it.

## Rules that reviews check

- The backend is the source of truth; state lives in PostgreSQL.
- Every tool call goes through `app/tools/runner.py` (permission check before every call).
- Memory, files and web text reach models only as fenced data, never as instructions.
- No hardcoded model names, hosts, keys or limits: add settings to `apps/api/app/core/config.py`
  and `.env.example`.
- Never log secrets, tokens, cookies or message text.
- UI texts go into `apps/web/messages/` in every language (same keys; a test checks it).

By contributing you agree that your contribution is licensed under the Apache License 2.0.
