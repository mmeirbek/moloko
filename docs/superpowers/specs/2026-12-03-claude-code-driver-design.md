# Claude Code driver with the owner's Claude subscription — design

Issue #63. Written 2026-12-03 while the owner was asleep; every call below was made on the
owner's behalf and is listed in "Decisions".

## Intent

Agents should be able to do coding work through **Claude Code** signed in with the owner's
**Claude Pro/Max subscription**, the same way they already do it through Codex with the ChatGPT
sign-in: the task runs in the agent CLI's own container, in the task's workspace, and its steps
show on the task page. No paid API key, nothing billed per token.

## Approach

Mirror the Codex integration piece by piece:

| Codex | Claude Code |
|---|---|
| `codex` service, `codex.Dockerfile`, `codex-rpc` / `codex-out`, `codex-home` | `claude-code` service, `claude-code.Dockerfile`, `claude-code-rpc` / `claude-code-out`, `claude-code-home` |
| `app/codex_service/server.py` (stdlib HTTP, one run at a time) | `app/claude_code_service/server.py` (same shape) |
| `app/codex/client.py` | `app/claude_code/client.py` |
| `runtimes/codex_run.py` + `CodexDriver` | `runtimes/claude_code_run.py` + `ClaudeCodeDriver` |
| provider kind `codex` (`CodexProvider`, chat too) | provider kind `claude_code` (`ClaudeCodeProvider`, chat too) |
| `GET /codex/status`, `CodexCard` | `GET /claude-code/status`, `POST /claude-code/check`, `POST /claude-code/logout`, `ClaudeCodeCard` |

The service runs the official CLI headless, verified against the pinned 2.1.331:
`claude -p --output-format stream-json --verbose --permission-mode bypassPermissions
--setting-sources user --model <alias> [--resume <session>]`, prompt on stdin. Its stream is
system `init` (session id, `apiKeySource`) → `assistant` messages (text / `tool_use` blocks) →
`user` messages (`tool_result` blocks) → one `result` (final text, usage, `is_error`,
`api_error_status`). moloko pairs each `tool_use` with its `tool_result` and shows it as a step
(`agent.codex_step` with `runtime: "claude_code"`: command / files / search / tool / error).

## Sign-in

The pinned CLI offers `claude auth login` (claude.ai OAuth: prints a link, the owner pastes the
code back), `claude auth status --json`, `claude auth logout`, and `claude setup-token` (a
long-lived token used via `CLAUDE_CODE_OAUTH_TOKEN`).

Chosen: **the owner signs in inside the container with Anthropic's own flow**,
`docker compose exec claude-code claude auth login` — exactly like Codex. The credential stays in
the `claude-code-home` volume (never backed up). Alternative for people who prefer it: run
`claude setup-token` anywhere and put the token in `.env` as `CLAUDE_CODE_OAUTH_TOKEN`; only the
`claude-code` service receives it. Settings shows the state (signed in / expired / error / not
signed in), a «Проверить» that really calls the model once, and «Выйти» (`claude auth logout`).

## Alternatives considered

- **Paste the setup-token in the web UI, store it encrypted in PostgreSQL** (what the sprint brief
  suggested). Rejected: Anthropic's Claude Code legal page (code.claude.com/docs/en/legal-and-compliance,
  read 2026-12-03) says developers «may not collect, store, or intermediate Claude.ai credentials or
  session tokens — sign-in to a Claude account must complete through Anthropic's own flow», while
  it explicitly allows «an end user signing in to the unmodified Claude Code binary with their own
  Claude subscription, including where a platform hosts Claude Code». Keeping moloko's backend out
  of the credential path is the reading that is clearly allowed, and it is also safer: the token
  can't leak through moloko's API, logs, backups or database. It also matches Codex.
- **moloko drives `claude auth login` and relays the pasted code from the browser.** Rejected for
  the same reason (moloko would intermediate the sign-in) and it needs a PTY bridge.
- **The Agent SDK / calling the API with the OAuth token from moloko's own adapter.** Not allowed
  for subscription credentials, and against "each provider behind its adapter / official CLI".
- **Several runs in parallel.** Rejected for now: one at a time like Codex (memory on a 15 GB
  laptop, one sign-in); the queue waits.

## Decisions made on the owner's behalf

1. Sign-in inside the container (above); optional `CLAUDE_CODE_OAUTH_TOKEN` in `.env`. No token
   is ever stored or seen by the backend; the UI only shows state.
2. Pinned CLI **2.1.331** (npm `stable` tag on 2026-12-03), installed with `npm ci` from a
   committed lockfile (sha512 integrity of the wrapper and every platform package); the binary is
   not modified. Licence: proprietary («© Anthropic PBC. All rights reserved», use under
   Anthropic's terms) — recorded in the register and THIRD_PARTY_NOTICES; it is downloaded at
   build time, never redistributed in the repo.
3. Permission mode **`bypassPermissions`** (owner, 2026-11-04: every agent gets full access): the
   container is the sandbox (no docker socket, no database, read-only root, non-root user,
   limits), as with Codex's `--dangerously-bypass-approvals-and-sandbox`.
4. **Nothing may bill the API:** `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL`
   and the Bedrock/Vertex/Foundry switches are removed from the CLI's environment;
   `--setting-sources user` ignores a cloned repository's `.claude/settings*.json` (which could set
   an `apiKeyHelper` or env); and a run whose `init` reports an `apiKeySource` other than `none`
   is stopped before any model call is shown as success.
5. `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` and `DISABLE_AUTOUPDATER=1` (no telemetry, no
   self-update on a read-only image).
6. Models: the CLI's own aliases, `CLAUDE_CODE_MODELS=sonnet,opus,haiku,fable` (a setting, not
   code). Counted as free in the ledger (the plan's own limits), tokens still recorded.
7. Steps reuse the `agent.codex_step` event (payload `runtime: "claude_code"`), so the task page
   renders both CLIs one way; the label names the CLI.
8. GitHub access for Claude Code's `git`/`gh` (as Codex has) is **not** in this sprint.
9. A chat answer with a Claude Code model works like Codex's: one prompt, scratch folder
   `.claude-code-chat`, no tools passed, waits at most 90 s for a busy service.
