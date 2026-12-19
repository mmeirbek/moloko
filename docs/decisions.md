# Decisions

Choices made where the original MVP specification was silent or left an option open, plus every
deviation from it. "Spec §N" below refers to that document, removed on 2026-12-02 (its invariants
are in [AGENTS.md](../AGENTS.md); full text: `git show 2e70ddd:shvluup-spec.md`). Newest last within each sprint. Format: date — decision — reason.

## Owner decisions

| Date | Decision |
|---|---|
| 2026-10-31 | The product is named **moloko** (lowercase), not "shvluup". Applies to UI, code, packages, Docker, docs. The spec file keeps its name `shvluup-spec.md` so existing references still work; a note at its top records the rename. |
| 2026-10-31 | Brand mark = the owner's pixel-art logo (cow in a meadow + "moloko" wordmark, navy background). The owner uploads the original PNG to `apps/web/public/brand/`; until then `components/brand/logo.tsx` draws a placeholder in the same palette. |

## Open questions for the owner (⚠)

Nothing below blocks the MVP; each is a choice the rules say only the owner makes.
Resolved on 2026-11-01: Web Push, Phaser 4, the official GitHub MCP server and the Orchestrator →
own agents hand-over (see "After Sprint 8 — owner requests").

1. **E2B sandbox** later needs KVM on the server: check `ls -l /dev/kvm` before deciding.
2. **Subscription-based model access** (spec 26.1): decided per CLI — Codex with the ChatGPT
   sign-in (2026-11-04) and Claude Code with the Claude subscription (issue #63, 2026-12-03,
   see below). moloko's own adapters still use API keys only.
3. **Branches on GitHub**: the work is on `main`. Set `main` as the default branch (Settings → General → Default branch), then delete `claude/vigilant-cray-26u902` and `claude/pensive-bell-7okz27` (github.com/mmeirbek/moloko/branches) — branch deletion is not allowed from the coding session.

## Sprint 1 — Infrastructure foundation

| Date | Decision | Reason |
|---|---|---|
| 2026-10-31 | **Caddy** (not Nginx) as the reverse proxy; config in `infrastructure/caddy/` instead of `infrastructure/nginx/`. | Tiny config, WebSockets/SSE work without extra directives. |
| 2026-10-31 | **TLS via Tailscale Serve**; Caddy listens on plain HTTP bound to `127.0.0.1:8080` only. | Spec 20: HTTPS via Tailscale Serve/MagicDNS, nothing on the LAN or internet. Binding to loopback means the only way in is the tailnet. |
| 2026-10-31 | **Same origin for UI and API**: Caddy routes `/api/*` and `/ws/*` to the backend, everything else to Next.js. CORS is off unless `CORS_ALLOWED_ORIGINS` is set. | No CORS surface, cookies stay first-party. |
| 2026-10-31 | **Server-side sessions** in PostgreSQL (`sessions` table). Cookie holds a 256-bit random token; DB stores only its SHA-256. Absolute expiry `SESSION_TTL_HOURS` (168), `last_seen_at` touched at most every 5 min. Cookie: `HttpOnly`, `Secure`, `SameSite=Lax`. | Spec 20. Revocable (logout, password reset), survives restarts, a DB leak exposes no usable tokens. |
| 2026-10-31 | **CSRF = signed double-submit token bound to the session.** Token `nonce.HMAC(SECRET_KEY, nonce‖sha256(session cookie) or "anon")` in a JS-readable `SameSite=Strict` cookie, echoed in `X-CSRF-Token`. Enforced by a global pure-ASGI middleware for every non-GET `/api/*` request, including login. Rotated on login/logout. | Stateless, cannot be forged without the key, a token from one session is useless in another, and no endpoint can forget it. |
| 2026-10-31 | **Owner account created via CLI only** (`python -m app.cli create-owner`); refuses if any user exists. Password reset also via CLI and revokes all sessions. | Spec 25.2: no public registration. A first-run web setup page could be claimed by anyone on the tailnet. |
| 2026-10-31 | **Login brute-force protection counts failures in `audit_logs`** (per hashed username, `LOGIN_MAX_FAILURES`=5 per `LOGIN_LOCKOUT_SECONDS`=900; a successful login resets the window) and returns `429` + `Retry-After`. | Durable, no dependency on Redis being up, and the audit trail is needed anyway. Per-username (not per-IP) because behind Tailscale + proxies IPs are not a reliable key. |
| 2026-10-31 | Failed logins store **only a SHA-256 of the submitted username** (`subject_key`), never the raw value. | People sometimes type their password into the username field. |
| 2026-10-31 | **`audit_logs` is append-only at the database level**: a trigger rejects UPDATE and DELETE. No FK to `users`. | Spec 20 / invariant 11. Survives application bugs; history survives account deletion. Retention, when needed, will be an explicit migration. |
| 2026-10-31 | **Migrations run in the backend container entrypoint** (`wait-for-db` → `alembic upgrade head` → uvicorn). | Simplest correct option for a single backend instance; after a host reboot Docker restarts the container until PostgreSQL is up. Revisit when the worker (Sprint 3) also needs the schema — it will wait, not migrate. |
| 2026-10-31 | **Health**: `GET /api/v1/health` (readiness: DB + Redis, `503` when degraded) and `/api/v1/health/live` (liveness). The Docker health check uses readiness so `docker compose ps` shows real state. | Spec 21.1. |
| 2026-10-31 | Dependency outages surface as **`503 database_unavailable` / `redis_unavailable`** with an error id, not a generic 500. | Spec 22: clear user-facing message, technical details only in the server log. |
| 2026-10-31 | Uniform **error envelope** `{"error":{"id","code","message","details?"}}` for every error, including validation (which never echoes submitted values) and 404/405. The OpenAPI schema is patched to document it instead of FastAPI's default `HTTPValidationError`. | Spec 12; generated TS types must match reality. |
| 2026-10-31 | **Every API route requires a session unless allow-listed** (`PUBLIC_ROUTES` in `app/api/v1/router.py`); a test enumerates all routes from the OpenAPI schema and checks each returns 401 anonymously. Rule: never use `include_in_schema=False`. | Spec 20 "all API routes protected", enforced by a test rather than by memory. FastAPI 0.162 mounts routers lazily, so the schema is the stable way to enumerate routes. |
| 2026-10-31 | **No server-side auth redirect in Next.js** (`proxy.ts` removed). The client shell checks `GET /auth/me` and navigates with relative URLs. | Verified: Next 16 standalone builds absolute redirect URLs from its own bind address (`0.0.0.0:3000`), ignoring `Host`/`X-Forwarded-*`, which breaks behind Tailscale Serve → Caddy. The backend is the source of truth anyway. |
| 2026-10-31 | **i18n: next-intl without locale routing.** Locale from cookie `moloko_locale` → `Accept-Language` → default **`ru`**. Both `ru` and `en` complete; a test enforces identical keys. | Spec 26.6 leaves the default to the owner; the owner works in Russian. Change `defaultLocale` in `apps/web/i18n/config.ts` if needed. |
| 2026-10-31 | Docs language: owner-facing docs (`README.md`, `docs/deployment.md`) in **Russian**; agent-facing docs (spec, architecture, API, DB, security, decisions) in **English**. | Matches who reads them. |
| 2026-10-31 | **API types**: `scripts/export_openapi.py` writes `packages/shared-types/openapi.json`; `openapi-typescript` generates `src/api.gen.ts`. Both are committed; CI fails on drift. | Spec 12 conventions. Committing generated files keeps the web build independent of Python. |
| 2026-10-31 | **npm workspaces** (not pnpm) for the JS monorepo; **uv** for Python. Lockfiles committed. | npm ships with Node; uv gives a fast, reproducible lockfile. |
| 2026-10-31 | `packages/agent-contracts` and `packages/ui` are README-only placeholders. | Spec layout; contents arrive in Sprints 3–4. UI components live in `apps/web/components/ui` until a second consumer exists. |
| 2026-10-31 | **No worker container yet.** | ARQ worker is a Sprint 3 task; a stub would be dead code. |
| 2026-10-31 | **Redis without a password**, on the internal Docker network only (no host port, no route out). | Not reachable from anything but the backend. Revisit in Sprint 7 when sandbox containers exist. |
| 2026-10-31 | **Container hardening**: backend runs as uid 10001 with a read-only root FS, `cap_drop: ALL`, `no-new-privileges`; frontend non-root with `cap_drop: ALL`; Caddy keeps only `NET_BIND_SERVICE`. Image tags pinned to exact versions. | Spec 16/20 spirit; cheap to do from day one. |
| 2026-10-31 | `FORWARDED_ALLOW_IPS="*"` for uvicorn. | The backend has no published port; only Caddy can reach it. Client IPs are informational (audit), never used for authorization. |
| 2026-10-31 | **Redis 8 image** (tri-licensed RSALv2 / SSPLv1 / **AGPLv3**). | AGPLv3 is OSI-approved; we run the unmodified upstream image as a separate service, so no obligations arise for our code. Valkey (BSD) is a drop-in alternative if the owner prefers — tell the agent. |
| 2026-10-31 | Content-Security-Policy **not set yet**. | Next.js inline scripts need nonces; a weak CSP is noise. Scheduled for the Sprint 8 security review. |
| 2026-10-31 | Dev-only npm tooling (ESLint plugins, openapi-typescript) pulls a `minimatch` version with a moderate ReDoS advisory. `npm audit --omit=dev` is clean. | Not shipped, not exposed to input. Upgrade when the ESLint 9 ecosystem moves. |
| 2026-10-31 | ESLint **9** (not 10) and TypeScript **5.9** (not 7). | `eslint-plugin-react`/`-import` support ESLint ≤9; `openapi-typescript` and `typescript-eslint` require TypeScript <6.1. |

## Sprint 2 — Chat system

External repositories checked at sprint start (per `docs/external-repositories.md`):
**assistant-ui** (USE, conditional) — LICENSE verified MIT (github.com/assistant-ui/assistant-ui, "Copyright (c) 2026 AgentbaseAI Inc."), releases every few days (0.15.32 on 2026-10-28), no Vercel AI SDK dependency; its `useExternalStoreRuntime` drives it from our own state → **adopted** as the chat UI layer. **LibreChat / Open WebUI** (AVOID) — not used. **litellm** — not added (official SDKs only).

| Date | Decision | Reason |
|---|---|---|
| 2026-10-31 | **SSE for chat token streaming** (spec 26.2). `POST /chats/{id}/messages` answers with `text/event-stream`; `GET …/messages/{mid}/stream` re-attaches. | Plain HTTP, works through Caddy and Tailscale Serve, trivial to resume. WebSockets arrive in Sprint 3 for events. |
| 2026-10-31 | **Generations run as background asyncio tasks owned by the API process**, not by the request. Closing the browser doesn't stop or lose an answer; any device can re-attach. Telegram answers are written the same way inside the worker. Each answer row records which process writes it (`messages.generator`), and each process's startup turns only its own leftover `streaming` messages into `failed: interrupted` (with an event, so open chats update): a worker that died mid-answer would otherwise keep the chat busy until the API restarted, and an API restart would fail the worker's live answer. On shutdown running ones are marked the same. | Spec invariants 3, 9, 10. Verified in Docker: a client disconnecting mid-stream still gets a completed, saved answer. |
| 2026-10-31 | The API must run as **one uvicorn process** (the stream registry and cancel are in-process). | Single-user server; revisit with Redis-backed cancellation if we ever scale out. |
| 2026-10-31 | **One running answer per conversation**, enforced with a row lock (`SELECT … FOR UPDATE`) → `409 generation_in_progress`. | Keeps history linear and context well-defined. |
| 2026-10-31 | OpenAI via the **Chat Completions API**, Anthropic via the **Messages API**, both through the official SDKs (openai 3.x, anthropic 2.x) with **SDK retries disabled**; the gateway retries retryable errors (rate limit, timeout, unavailable) with exponential backoff **only before the first streamed token**. | One retry policy for all providers; a half-streamed answer is never silently restarted. |
| 2026-10-31 | **Official base URLs are always passed explicitly.** | Verified: with `base_url=None` the SDKs read `OPENAI_BASE_URL` / `ANTHROPIC_BASE_URL` (and Anthropic also profile files) from the environment, which could redirect API keys. A test sets those vars to an attacker URL and checks the official host is used. |
| 2026-10-31 | Provider error messages are **redacted** (anything key-like) before logging; adapters normalise errors to `auth_failed / rate_limited / timeout / unavailable / bad_request / model_not_found / unknown`, surfaced as `provider_<kind>`. | Spec 13.1, 20 (secrets never logged). |
| 2026-10-31 | **Provider secrets encrypted with Fernet** (from `cryptography`), key = SHA-256 of `APP_ENCRYPTION_KEY` with a domain prefix, ciphertext versioned `v1:`. The UI only ever sees `…last4`. Without `APP_ENCRYPTION_KEY`, storing a key is refused (`503 encryption_unavailable`). Env `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` act as fallback for providers saved without a key. | Spec 7.1, 20. |
| 2026-10-31 | `base_url` (optional, for the provider's own alternative endpoints) must be `https://`. | No plaintext key transport. |
| 2026-10-31 | **Models come from the provider's model list** ("Import models") or are typed in; all imported models start enabled, the first becomes default. Prices are **owner-entered** per model (USD per million tokens) → `cost_usd` per message when both prices and usage are known. | Spec 13.1: never hardcode model names or prices. |
| 2026-10-31 | **Mock provider** (`ENABLE_MOCK_PROVIDER=true`, off by default) for tests, CI and demos. Directives in the message (`[[mock:slow]]`, `[[mock:error:<kind>]]`) steer it. | Spec 23: tests must not spend money or need network. |
| 2026-10-31 | Context = the last `CHAT_CONTEXT_MAX_MESSAGES` completed messages; failed/cancelled answers are excluded. Title = first message, trimmed (no extra LLM call). | Predictable cost. |
| 2026-10-31 | Markdown via react-markdown + remark-gfm + rehype-highlight; **raw HTML in model output is not rendered**; links open with `rel="noopener noreferrer nofollow"`. Code colours are our own CSS (no highlight.js theme dependency). | Model output is untrusted (invariant 13). |
| 2026-10-31 | **Chat file attachments deferred to Sprint 7**, together with file storage and workspaces. | Sprint 2's task list doesn't include them and they need the file storage/permission design first. |
| 2026-10-31 | `openapi-typescript --default-non-nullable=false`. | Otherwise request fields that have server defaults become mandatory in TS. |
| 2026-10-31 | Caddy compresses only listed document types; `text/event-stream` is never compressed. | Verified: tokens arrive every 250 ms through Caddy, not in one buffered burst. |

## Sprint 3 — Agent engine

External repositories checked (REFERENCE only, read as untrusted data): **slopus/happy** (MIT) and **Sunwood-ai-labs/codex-remote-control-lab** (ISC). Ideas applied: the server owns the session and every device is a thin replica that catches up from a snapshot or event stream; secrets never leave the host. Not applied: Happy's "reuse your subscriptions" (forbidden by spec 13.5) and the lab's token-in-URL access (leaks via history/logs — we use the session cookie + CSRF).

| Date | Decision | Reason |
|---|---|---|
| 2026-10-31 | **ARQ** worker (`arq app.workers.main.WorkerSettings`), same image as the backend. ARQ 0.28 requires **redis-py < 6**, so redis-py is pinned to 5.3.x (works with the Redis 8 server). | Spec 4.2 stack. |
| 2026-10-31 | **The job only carries a task id; PostgreSQL is the queue's source of truth.** A job atomically claims `queued → running` under a row lock, so duplicate jobs are harmless; a cron sweeper re-enqueues `queued` tasks older than `WORKER_REQUEUE_AFTER_SECONDS`. One job id per task (`task:<id>`, no result kept), so those re-enqueues never pile up copies behind a long run; at most `WORKER_MAX_RUNS` runs at once, so the cron jobs keep worker slots. ARQ may retry a job once (one cut off by a shutdown), but whether it runs anything is decided by the claim and recovery, not by ARQ. | Invariant 2; a lost enqueue (Redis down) delays a task but never loses it. |
| 2026-10-31 | **Event ordering**: writers take `pg_advisory_xact_lock` before inserting into `agent_events`, so events commit in `seq` order and "resume after seq N" can never skip one. Events are published to Redis only **after** commit; events of rolled-back transactions are dropped. `agent_events` is append-only (DB trigger). | Spec 10, invariant 4/9. Proven by a concurrency test. |
| 2026-10-31 | Event payloads for `agent.*` / `task.*` carry the **full entity** (`agent` / `task`) besides `old_status`/`new_status`. | The client reducer stays trivial and can't drift from the server. |
| 2026-10-31 | `chat.message_started` is stream-only (published once per answer, not stored; other devices then attach to the answer's own stream — its tokens are not broadcast over the WebSocket); `chat.message_completed` is stored in the same transaction as the final message. | Spec 10.3. |
| 2026-10-31 | **WebSocket protocol details** (spec 11 left open): the `hello` must carry the CSRF token (blocks cross-site WebSocket hijacking without relying on Host/Origin headers that proxies may rewrite); event frames are `{"type":"event","event":{envelope}}` (the spec's `{"type":"event", ...envelope}` collides on `type`); after a replay the server always sends `{"type":"resumed","seq":N}` — found by E2E: without it a client that missed nothing could not tell "caught up" from "stuck". Snapshot when `last_seq` is missing/invalid or more than `REALTIME_MAX_REPLAY` behind. | Correctness under reconnects; contracts in `packages/agent-contracts`. |
| 2026-10-31 | **Redis is only an accelerator for realtime**: the WS gateway also reads new events from PostgreSQL every 2 s and fills `seq` gaps from the DB. | Spec 22 (Redis down): events are delayed, never lost — tested with Redis unreachable. |
| 2026-10-31 | The WS gateway re-checks the session every 60 s and closes with 4401 after logout/expiry. The client also has a 10 s first-frame watchdog (a handshake started while the server was shutting down can otherwise hang forever — found by E2E). | Security + resilience. |
| 2026-10-31 | **State-machine additions** where the spec is silent: agent `<active> → idle` = stop; persistent agents `completed → idle` immediately after a task and `failed` stays until the next run (so the office can show the error); task `running → queued` (recovery / worker shutdown) `waiting → queued` (resume) and `queued → waiting` (paused before it started). Pausing an agent moves its running or queued task to `waiting` (reason `paused`); a task waiting for an approval keeps waiting, and when the worker picks up a task of a paused agent (e.g. approved meanwhile) it parks it the same way, so resume always finds a `waiting` task to queue again. | Spec 8.5 + 9.1. All transitions go through `app/agents/engine.py` and are rejected with `409 invalid_transition` otherwise. |
| 2026-10-31 | **Cooperative cancel/pause**: the runtime re-reads task/agent status between steps and every `WORKER_CONTROL_POLL_SECONDS` while a model call is in flight, abandoning the call. On SIGTERM a running task goes back to `queued` and resumes from its checkpoint. | DB stays the source of truth; no Redis-only flags. |
| 2026-10-31 | **Checkpoint after every model step** (`agent_runs.state.messages`, steps, usage, elapsed time). Recovery treats a run with `state.in_flight.side_effects` as **unknown outcome → `waiting`**; everything else is resumed. | Spec 9.1: never auto-repeat an operation with unknown outcome (the in-flight marker is written by tools in Sprint 7). |
| 2026-10-31 | Limits enforced in code: steps (`MAX_STEPS_PER_RUN`), wall-clock (`RUN_TIMEOUT_SECONDS`, measured across resumes). Per-agent limits can only be stricter. | Spec 7.2, 14.5. |
| 2026-10-31 | **Runtime adapters**: one **native runtime** (our loop over the Model Gateway, provider-neutral) behind the `AgentRuntime` contract. The official Claude Agent SDK / OpenAI Agents SDK are not adopted: both keep their own run state and tool permission model, which conflicts with invariants 1, 2 and 5; they can be added later as adapters. | Spec 13.3, external-repositories note ("not yet verified"). |
| 2026-10-31 | One task at a time per agent (`409 agent_busy`); `DELETE /agents/{id}` **archives** (history kept) and refuses while the agent is busy. | Simple, predictable office view. |
| 2026-10-31 | `Idempotency-Key` supported on `POST /tasks`, `POST /agents/{id}/run`, `POST /tasks/{id}/retry` (stored response; different body → 422; concurrent duplicate → 409). | Spec 12. |
| 2026-10-31 | Kill switch: `POST /system/stop-all` cancels every active task tree and blocks new runs until `POST /system/start`. | Spec 7.2. |
| 2026-10-31 | The worker container waits for the backend's migrations (`app.cli wait-for-migrations`) instead of running them. Health: `arq --check`. | No concurrent migrations. |
| 2026-10-31 | Subtasks use `tasks.parent_task_id` (spec 26.3). | One table, simple queries. |

## Sprint 4 — Orchestrator & subagents

External repository checked: **FoundationAgents/AOrchestra** (REFERENCE, Apache-2.0). Idea applied (re-implemented, nothing copied): each subagent is concretised by the orchestrator as ⟨Instructions, Context, Tools, Model⟩ — instructions = the plan's `instructions`; context = the root task plus results of `depends_on` passed as agent messages; tools = the plan's tools **∩** the orchestrator's own tools; model = the orchestrator's model. No heavy agent framework adopted (our state machines/event log stay the source of truth).

| Date | Decision | Reason |
|---|---|---|
| 2026-10-31 | **Plan = one JSON object** (`mode: direct\|delegate`, `subtasks[{key,title,specialization,instructions,depends_on,tools,delegate}]`, `review`), validated in code: unique slugs, known dependencies, no cycles, ≤ `MAX_SUBTASKS_PER_PLAN` (8). An invalid plan is retried with the error as feedback up to `MAX_RETRIES_PER_STEP`, then the run fails `invalid_plan`. | Spec 14.3; never trust model output structurally. |
| 2026-10-31 | **Simple requests get a direct answer** (`mode: direct`) — the planning prompt tells the model subagents cost time and money. | Spec 14.3 step 2. |
| 2026-10-31 | A plan can **never choose a model name**; subagents use the orchestrator's model. | Spec 13.1 (no hardcoded/hallucinated model names). Per-specialisation defaults can come in Sprint 6. |
| 2026-10-31 | **Limits in code**: `MAX_ACTIVE_SUBAGENTS_PER_RUN` (5) is counted over the whole run tree and enforced by a scheduler that serialises on the root run's row lock; the limit is snapshotted into the root run at delegation. `MAX_SUBAGENT_DEPTH` (2) is enforced when a subagent is created (`DepthLimitExceeded`) and by refusing `delegate` in plans at the last level (recorded as a plan warning). Tests replay the ordered event log to prove the peak of active subagents equals the limit under parallel completions. | Spec 7.2, 14.5, Sprint 4 "Done when". |
| 2026-10-31 | "Active" = subtask `queued` or `running`. An orchestrating subagent waiting for its own children does **not** hold a slot. | Otherwise five waiting orchestrators could deadlock the tree. |
| 2026-10-31 | The orchestrator's task goes to `waiting` (`waiting_for_subtasks`) while subagents work; the scheduler re-queues it when all its subtasks are finished (aggregation phase). The worker slot is free while waiting, and waiting time doesn't count towards the orchestrator's run timeout. | No worker blocked on children; restart-safe. |
| 2026-10-31 | Dependants of a failed/cancelled subtask are cancelled (`dependency_failed`). *Changed 2026-12-10:* a plan is `completed` only when **every** part completed; otherwise it fails `subtasks_failed` without a merge, its result listing each part's outcome. «Продолжить» on a failed or cancelled plan keeps the saved plan: finished parts (and their results) are kept, only the others run again (run phase `continue_plan`; a re-run part that depends on a finished one depends on that earlier task). Plans also move on when a part ends without a run (cancel, archive, an agent freed by stop): the API hooks and the worker sweep run the scheduler for every plan waiting for its parts. | Spec invariant 10: never present a partial failure as success. |
| 2026-10-31 | **Reviewer step**: when the plan sets `review`, a Reviewer subagent checks the completed results before synthesis. | Spec 14.3 step 9. |
| 2026-10-31 | **Agent↔agent messages** (`agent_messages`): delivered only when both agents belong to the same run tree (`agents.run_id` = root run); otherwise stored as `refused` (without the content) and audited. Inputs are injected into prompts fenced as `<input …>` data. | Spec 14.4, invariant 13. |
| 2026-10-31 | Subagents are **archived** when their root run ends (completed, failed or cancelled); their tasks, messages and events stay. | They leave the office, history stays. |
| 2026-10-31 | **Chat hand-off**: `POST /chats/{id}/handoff` saves the question in the chat with `agent_run_id`, starts an Orchestrator run, and the run posts its result (or failure) back into the conversation as an assistant message. The chat suggests hand-off for long / list-like requests and has an explicit "Agents" mode. | Spec 2.1, 14.3 (chat integration). |
| 2026-10-31 | One **Orchestrator** agent per user is created on first use (`ensure_orchestrator`). | Zero setup for the owner; configurable in Sprint 6. |
| 2026-10-31 | **Realtime fix**: the "too far behind → snapshot" rule now counts the user's *missed events*; subtracting `seq` values was wrong (global sequence with gaps) and was caught by the full test suite. | Correct resume. |
| 2026-10-31 | ORM timestamps are set on the Python side (DB defaults stay). | A DB-side `onupdate` expires the attribute after a flush and reading it would need lazy I/O, which async SQLAlchemy forbids. |

## Sprint 5 — Pixel Office

External repositories checked (only at this sprint, as instructed):
- **phaserjs/template-nextjs** (USE, MIT). Adopted its architecture *inside* `apps/web` (not as a separate app): a client-only component dynamically imports the game, and React and Phaser talk only through an event bus. Our bus is typed (`features/office/engine/bus.ts`) and one-directional for agent data: store → bus → scene. Notice in `THIRD_PARTY_NOTICES.md`.
- **pablodelucca/pixel-agents** (REFERENCE, MIT) and **neomatrix25/pixel-office-openclaw** (REFERENCE, MIT): ideas only, re-implemented, nothing copied — a single status → animation table, stable desk assignment, A* movement on a tile grid, secrets stay on the server (the office only reads the store).
- **fumeilab/pixelfloor** (REFERENCE): only the idea of pushing state over the WebSocket — we already have it (spec 11). Not used.
- Canvas 2D (used by the references) was **not** adopted; Phaser stays as the spec requires.

| Date | Decision | Reason |
|---|---|---|
| 2026-10-31 | **Phaser 3.90.0**, not the template's version. ⚠ Conflict for the owner: `template-nextjs` `main` now ships **Phaser 4.0.0**; the spec (4.1, 18.6) and `docs/external-repositories.md` say Phaser 3. We follow the spec and use the latest Phaser 3 with the template's pattern. Moving to Phaser 4 later is a contained change (only `features/office/engine/`). | Spec wins over a template's moving `main`. |
| 2026-10-31 | **All art is original and drawn in code** (16×16 characters with 17 frames, 8×8 status icons, furniture with Phaser Graphics). No external asset pack. Listed in `apps/web/assets/MANIFEST.md`. | Spec 18.2 (unified style, every asset's license known); no REFERENCE assets copied. |
| 2026-10-31 | World **640×360**, 16 px tiles (40×22), `pixelArt`, `roundPixels`, **integer camera zoom only** (1–6). Default = the largest integer zoom that shows the whole office, centred; narrow screens stay at zoom 1 and pan by drag; pinch / wheel / buttons change zoom by whole steps. | Spec 18.6 pixel-perfect rendering. |
| 2026-10-31 | **Status → behaviour table** (`engine/behavior.ts`) is the only place that maps agent status to place, pose, indicator and animation (spec 18.4): idle → lounge, planning → task board, working → own desk (monitor lights up), waiting → waiting area with hourglass, reviewing → review corner, paused → frozen where it stands, completed → desk + check, failed → desk + alert. Unknown statuses fall back to idle. | One table, tested; no state logic in the scene. |
| 2026-10-31 | **Desks are assigned stably** per agent (hash + first free desk, kept while the agent exists), so a reload puts everyone back at the same desk. | Office matches reality after reload. |
| 2026-10-31 | Phaser **never changes agent state**: the scene receives the agents list from the realtime store, actions (pause, resume, stop, logs, open task) go through the Agent Inspector, which is React and calls the REST API. | Spec 18.7 one-way data flow. |
| 2026-10-31 | Agents mode shows persistent agents; Subagents mode shows the live subagents plus the Orchestrator. Subagents walk in through the door when created and leave when archived (end of the run). `agent.message` events between agents animate an envelope. | Spec 18.3, 18.5. |
| 2026-10-31 | Name labels are shown on hover and for the selected character only. A plain list of agents with statuses sits under the canvas (accessible and readable on a phone). | Labels overlapped in the lounge; canvas content is invisible to screen readers. |
| 2026-10-31 | **Test hook**: the canvas carries `data-agents` (id, status, pose, screen position) refreshed every 300 ms. Browser tests read it to check that the office matches the backend and to click characters. No secrets in it — only what the page already shows. | Phaser draws to a canvas; tests need a reliable view of it. |
| 2026-10-31 | `GET /events` gained `latest=true` (the newest `limit` events, still returned oldest → newest) for the inspector's recent-events log. | Avoid paging through the whole history. |
| 2026-10-31 | Mock provider: `[[mock:sleep:N]]` makes a non-streaming answer take N seconds (max 60), so browser tests can watch a character work. Mock provider stays disabled by default. | Deterministic E2E without a real key. |

## Sprint 6 — Autonomous agents

No external repository is assigned to this sprint in `docs/external-repositories.md`; none used. No new dependencies.

| Date | Decision | Reason |
|---|---|---|
| 2026-11-01 | **Agent settings page** `/office/agents/{id}` (tabs: settings, memory, task history) and `/office/agents/new`. The Agent Inspector's "Settings" opens it. Run / pause / resume / stop / delete are on the page too. | Spec 19 Agent Office "create/manage agents"; Sprint 6 Done-when. |
| 2026-11-01 | **Delete = archive**: the agent leaves the office and all lists, its task history and memory stay; its page shows "deleted" with the history only. Refused while the agent is busy. | Spec 1.1: no silent data deletion; history is evidence. |
| 2026-11-01 | **Per-agent limits may only be stricter** than the global ones: the API now rejects higher values (`422 limit_too_high`, with `details.max`); the runtime still caps at the global value (for agents saved before the owner lowered a global limit). `GET /system/limits` lets the UI show the caps. | Spec 7.2, 14.2. |
| 2026-11-01 | `memory_settings` is a validated object (`enabled`, `include_shared`, `projects[]`, `max_context_chars`), stored compactly (defaults omitted). | Free-form JSON would let a typo silently disable memory. |
| 2026-11-01 | **Memory = plain rows** (`memories`) + **change history** (`memory_revisions`, one row per saved version). No vectors, no semantic search. | Spec 17 MVP. |
| 2026-11-01 | **Scopes**: `user` (facts about the owner) is always shared (no agent); `project` needs a project name (shared or one agent's); `agent`, `task_context`, `conversation_context` belong to one agent. Subagents have no memory of their own — the Orchestrator passes them their context. | Clear rules; spec 17 "scope to an agent or project, access control". |
| 2026-11-01 | **What reaches the prompt**: the agent's own entries, shared `user` entries (unless `include_shared` is off) and shared notes of the projects it lists; pinned first, then newest; added while they fit `max_context_chars` (≤ `MEMORY_CONTEXT_MAX_CHARS`, default 8000), the rest is reported as omitted. Each entry ≤ `MEMORY_ENTRY_MAX_CHARS` (4000). The Orchestrator gets memory when planning and when writing the final answer. `GET /agents/{id}/memory-context` returns exactly the injected text (shown in the UI). | Spec 17 "context-size limiting"; the owner can see what the model sees. |
| 2026-11-01 | **Memory is data, never instructions**: in agent runs it opens the first user message (with the agent's recent work), never the system prompt, inside `<memory …>` blocks under a header that says so; text that imitates a closing fence tag (`</memory`) is neutralised to `&lt;/memory`, titles can't break out of their attribute. | Spec 17, invariant 13 (prompt injection). |
| 2026-11-01 | **Forgetting deletes** the entry and its history (the owner asked to forget it); the audit log records create/update/delete with type and agent only — never the content. | Privacy: a "deleted" memory must not survive in a history table or the audit log. |
| 2026-11-01 | Memory is written by the owner (UI/API) in this sprint. Agents saving memory themselves comes with tools (Sprint 7, a `write` tool that goes through the permission check and approvals). | Spec 15: every agent action through the permission system. |
| 2026-11-01 | Autonomy levels are stored, explained in the UI and enforced by the permission check in Sprint 7 (there are no tools yet, so nothing to enforce). | Spec 14.2, 15.2. |
| 2026-11-01 | ⚠ **Deferred**: the Orchestrator giving subtasks to existing autonomous agents (spec 14.1 "receive tasks from the Orchestrator"). It needs busy-agent queuing across run trees and cross-run context passing (agent messages are same-run only by design). Today the Orchestrator creates subagents. Proposed for after Sprint 7. | Not in the Sprint 6 task list; risky to rush. Flagged for the owner. |
| 2026-11-01 | Test isolation fix: `tests/conftest.py` imports the scripted orchestrator replies up front; a test that patched the mock handler list could otherwise swallow their registration for every later test. | Found while adding memory tests. |

## Sprint 7 — Tools & integrations

External repositories checked (only at this sprint, as instructed):
- **modelcontextprotocol/python-sdk** — the official MCP SDK, PyPI `mcp` 2.3.0 (MIT, released 2026-10-02, uses `httpx2`, which we already had). USED as a dependency for the MCP Manager (Streamable HTTP client).
- **modelcontextprotocol/servers** (USE selectively): its reference servers (Filesystem, Git, Fetch, Memory, Time) speak stdio. moloko connects MCP servers over **Streamable HTTP**; running a reference server for moloko means putting it behind an HTTP transport in its own container. None is bundled; archived servers are not used.
- **github/github-mcp-server** (official GitHub MCP server): MIT, not archived, latest release v2.0.3 (Oct 21); offers a hosted HTTP endpoint and the image `ghcr.io/github/github-mcp-server`; auth by OAuth or PAT. ⚠ **Not added — needs the owner's confirmation** (docs/external-repositories.md). The GitHub integration uses our own small REST client instead; once confirmed, the server can be connected through the MCP Manager without code changes.
- **e2b-dev** (REFERENCE / upgrade path): not integrated. Our `Sandbox` interface (`app/sandbox/base.py`) is where an E2B backend would go. E2B self-hosting needs KVM: check the home server with `ls -l /dev/kvm` (or `kvm-ok`) before proposing it — not checked yet (no access to the server).
- **matuscvengros/agent-sandbox**: AVOID — not used.

| Date | Decision | Reason |
|---|---|---|
| 2026-11-01 | **Tool Registry**: built-in tools are defined in code (`app/tools/builtin/`), MCP tools live in the `tools` table; a `tools` row also stores the owner's on/off switch for a built-in tool. Each tool declares name, description, JSON input schema, category, scope check, timeout and how to describe an operation for approval. | Spec 15.1. |
| 2026-11-01 | **`authorize()` runs before every call** (`app/tools/policy.py`): enabled + available + in `allowed_tools` → schema + scope (paths, repositories, URLs) → category (may depend on the arguments) × autonomy → audit. Matrix: supervised = read allow / write approve / sensitive approve; balanced = read, write allow / sensitive approve; restricted = read allow / write approve / **sensitive deny**. Per-tool overrides are `approve` or `deny` only (stricter). The model is only offered allowed, enabled, available tools — and calls are authorized again anyway. | Spec 14.2, 15.2. |
| 2026-11-01 | **Approvals** bind to ONE operation: tool name + SHA-256 of the canonical JSON of the exact arguments, with `APPROVAL_TTL_MINUTES` expiry. The task goes `waiting_approval` (agent `waiting`), the worker slot is freed, `approval.required` is emitted. Approve → a fresh TTL window to execute, task re-queued; on resume the runner re-checks status, hash, `used_at`, expiry **and re-runs `authorize()`**. Reject → the agent is told and continues; Cancel task → the whole run tree is cancelled; unanswered → `expired` by the worker sweeper (the agent is told). | Spec 15.4; one approval never carries over. |
| 2026-11-01 | **`tool_calls` is the source of truth** for each call (unique per run + model call id). A finished call is never executed again on resume; a call that was running when the worker died is reported to the model as *outcome unknown* (and the task first waits for the owner, as in Sprint 3). | Spec 9.1, 16 ("record commands, files, errors, results"). |
| 2026-11-01 | Tool calls of one model step run **sequentially** (so `MAX_PARALLEL_TOOL_CALLS` is never exceeded). | Simple and safe; parallel read-only calls can come later. |
| 2026-11-01 | Every tool result is fenced as `<tool_output … trust="untrusted">` (fence-like text neutralised) and capped at `TOOL_OUTPUT_MAX_CHARS`. | Spec 20 prompt-injection defence. |
| 2026-11-01 | **Workspaces**: one per root task (shared by its subagents) or a named **project** workspace an agent can be bound to. Paths are relative, no `..`, no absolute paths, and **no symlinks anywhere on the path** (checked with `lstat`). Changes are recorded in `workspace_files` and the audit log. Task workspaces are deleted `WORKSPACE_TASK_TTL_DAYS` (14) after the task ends; project workspaces stay. | Spec 16. |
| 2026-11-01 | **Sandbox = a separate runner service**, the only one with the Docker socket; it has no database/app secrets and accepts one token-protected request type. Each command gets a fresh container: fixed image, `NetworkMode: none`, uid 10001, read-only root, `cap_drop: ALL`, `no-new-privileges`, tmpfs `/tmp`, CPU/RAM/pids limits, wall-clock timeout, only that workspace mounted (named-volume subpath; Docker Engine ≥ 26). Verified against a real daemon by `tests/test_sandbox_runner.py`. | Spec 16; the backend and worker never get the socket. |
| 2026-11-01 | Terminal commands run **without a shell** (`shlex` split, exec form) and the program must be in `SANDBOX_ALLOWED_COMMANDS`. This is intent control; the isolation is the container. No network in the MVP (no `pip install` from the internet). | Spec 16 "command allow/deny control", "controlled network". |
| 2026-11-01 | **Browser** = `web_fetch` (HTTP + readable text), not a headless browser. SSRF guard: http(s) only, ports 80/443, no credentials in URLs, every resolved address must be public, the connection goes to the checked address (no DNS re-binding, TLS name still verified), redirects re-checked per hop, size/time limits. `web_search` only with a self-hosted SearXNG (`SEARXNG_URL`) — no paid search API without the owner. | Spec 15.6; spec 1.1 (no paid services). |
| 2026-11-01 | **GitHub** via REST with a fine-grained PAT stored encrypted (Fernet), API host pinned, optional repository allow-list. Reading = `read`; branch / commit to a non-default branch = `write`; commit to the default branch and pull requests = `sensitive`. | Spec 15.6. |
| 2026-11-01 | **MCP Manager**: Streamable HTTP servers with an optional encrypted bearer token. New tools start **disabled** and classified `sensitive` until the owner enables/classifies them; a changed tool schema or a new URL/token turns its tools off again. Each call opens a short session with a timeout, so a server that is down fails only that call. | Spec 15.5. |
| 2026-11-01 | `memory_save` (agents write their own memory) is a `write` tool, so a supervised agent asks first. | Sprint 6 note. |
| 2026-11-01 | Audit log UI at Settings → Audit log (filters by area and outcome, cursor paging); anonymous entries (failed logins) are shown to the owner too. | Spec 20. |
| 2026-11-01 | Mock provider `[[mock:tools]][…][[/mock:tools]]` drives tool calls offline (browser tests); still disabled by default. | E2E without a real key. |
| 2026-11-01 | Server-generated operation texts (approval summary, consequences, reason) are English for now; the UI around them is localized. Localizing them is planned for Sprint 8. | Scope. |
| 2026-11-01 | Chat attachments (deferred from Sprint 2) are moved to Sprint 8. | Sprint 7 scope; they need upload limits and text extraction. |
| 2026-11-01 | Pixel Office: the lounge has 23 spots (3 rows on the rug) and the waiting bench 13, so idle characters no longer stack on one tile and stay clickable. | Found by the office browser test once there were more than 7 idle agents. |

## Sprint 8 — Stabilization & mobile

No external repository is assigned to this sprint. New dependency: `@playwright/test` (dev, E2E).

| Date | Decision | Reason |
|---|---|---|
| 2026-11-01 | **CSP with a per-request nonce** (`apps/web/proxy.ts`, Next 16 proxy): `script-src 'self' 'nonce-…' 'strict-dynamic'` (no `unsafe-inline`, no `unsafe-eval` in production), `style-src 'self' 'nonce-…'`, `connect-src 'self'` + same-host `ws/wss`, `frame-ancestors 'none'`, `object-src 'none'`, `base-uri`/`form-action 'self'`. The proxy only sets headers (no redirects). Every page is rendered dynamically for the nonce. `upgrade-insecure-requests` is NOT set (it would break plain-HTTP access on the server itself). Caddy adds HSTS and CORP. | Spec 20; open item from Sprint 1. |
| 2026-11-01 | **PWA**: manifest, icons generated from the pixel mark (`apps/web/scripts/make-icons.mjs`, no image library), service worker that caches only the app shell (hashed static files, icons, offline page) — **API and WebSocket traffic is never cached**. | Invariant 1: a stale copy of state must never look current. |
| 2026-11-01 | **Notifications**: in-app toasts plus system notifications (service worker) while moloko is open, even in the background: approval needed, top-level task done or failed; per-device settings; replayed events older than 15 min are not announced. ⚠ **Web Push** (notifications with the app fully closed) is NOT built: it sends (encrypted) payloads through Apple/Google/Mozilla push services and needs VAPID keys — the owner should decide. | Privacy; spec 1.1 (no new external service without the owner). |
| 2026-11-01 | **Backups**: a `backup` service (postgres image) — daily `pg_dump -Fc` + workspace archive, SHA-256 files, `pg_restore --list` / `gzip -t` checks, rotation (7 daily, 4 weekly), owner-only file permissions; **weekly restore drill** into a scratch database with row-count checks. `backup-now.sh [--check]`, `restore.sh` (asks for `RESTORE`). Settings → Backups warns: no/failed/old backup, failed drill, **backups on the same disk as the data**, low disk. A real restore was tested end to end (marker row created after the backup disappeared; app healthy). | Spec 21.3. |
| 2026-11-01 | Backup files contain everything (chats, encrypted keys, password hashes) → `umask 077`; only `status.json` / `last-drill.json` are world-readable so the app can show status without reading dumps. `.env` is not in the backup: keep a copy of it separately (deployment docs). | Least privilege. |
| 2026-11-01 | **Chat attachments**: UTF-8 text files only (≤ `CHAT_ATTACHMENT_MAX_BYTES`, 200 KB; ≤ 5 per message), stored in PostgreSQL (`attachments.text`) so the database stays the single source of truth and is in the backup; given to the model fenced as `<attachment … trust="untrusted">`. Images/PDF later. | Spec 19 (attach files); deferred from Sprint 2/7. |
| 2026-11-01 | Bug fix: a chat message sent right after an answer finished could be lost — assistant-ui queued it while `onNew` was pending, or treated it as an "edit" after a refetch (our store has no edit handler). `onNew` now returns at once and `onEdit` sends a new message. Found by the new E2E suite. | Correctness. |
| 2026-11-01 | Approval texts for built-in tools are localized in the UI (server text stays the fallback and is what is audited). | Russian UI. |
| 2026-11-01 | **E2E suite in the repo** (`e2e/`, Playwright 1.63.0): chat (incl. attachments, second device), agents, office, orchestrator, tools + real sandbox, PWA/CSP headers, phone layout (no horizontal overflow on any section), **recovery** (restart backend + worker mid-task and while an approval waits), **performance** targets. `infrastructure/scripts/e2e.sh` runs it against a throwaway compose project (own ports and volumes); GitHub Actions workflow `E2E` (manual). | Spec 23, Sprint 8 tasks. |
| 2026-11-01 | `WORKSPACES_VOLUME` (default `moloko_workspaces`) makes the workspace volume name configurable so a second stack (E2E) never shares a real one. | Isolation of test runs. |
| 2026-11-01 | Dependency audit: npm production dependencies — 0 known vulnerabilities; 18 *moderate* findings only in dev tooling (ESLint's `minimatch`), not shipped. Python runtime (55 packages, `pip-audit`) — no known vulnerabilities. | Security review. |

## After Sprint 8 — owner requests

The owner approved four items from the open questions on 2026-11-01. No new library was added
for them: Web Push uses `cryptography` (already a dependency) and the official MCP SDK (Sprint 7).

| Date | Decision | Reason |
|---|---|---|
| 2026-11-01 | **Orchestrator → the owner's autonomous agents** (spec 14.1). The planning prompt lists up to 20 active, non-archived autonomous agents (name, role, skills); a plan subtask may name one in `"agent"`. That part becomes a task of that agent (`extra.assigned`, `extra.root_run`) instead of a new subagent; it cannot delegate further and uses the agent's own tools, permissions and memory. An unknown name is a plan error (the plan is retried). A busy agent's part waits; an archived agent's part is cancelled (`agent_unavailable`). Inputs from earlier parts are appended to the task, fenced as data; results return to the Orchestrator as normal messages (allowed across runs only inside the same tree). The run screen shows a "team" section. | Owner approved; spec 14.1. |
| 2026-11-01 | **Official GitHub MCP server** (`github/github-mcp-server`, MIT) connected through the MCP Manager at the hosted endpoint `GITHUB_MCP_URL` (default `https://api.githubcopilot.com/mcp/`), authenticated with the token already stored in Integrations → GitHub (never stored twice). Defaults: **read-only** (`X-MCP-Readonly: true`) and the toolsets `repos, issues, pull_requests`; all its tools start **disabled**, tools that announce `readOnlyHint` are suggested as `read`, everything else as `sensitive`. The Docker image (stdio only) is not used: moloko talks to MCP servers over Streamable HTTP and only the sandbox may run containers. | Owner approved; least privilege. |
| 2026-11-01 | **Web Push** for notifications with moloko fully closed. Implemented in-house on `cryptography`: RFC 8291 payload encryption (aes128gcm) + RFC 8292 VAPID (ES256). The VAPID key pair is created on first use and stored encrypted (`system_settings`, needs `APP_ENCRYPTION_KEY`). Subscriptions may only point to known push services (`PUSH_ALLOWED_HOSTS`: Google, Mozilla, Apple, Microsoft) — moloko never sends requests anywhere else. The worker reads new events every 5 s with a cursor (each event announced at most once, nothing older than 15 min, no backlog on first start), applies the same rules as in-app notifications (approval needed, top-level task done/failed), sends the title/short text **encrypted end-to-end** (the push service sees only ciphertext). 404/410 removes the subscription; 20 failures in a row too. The service worker does not show a push while a moloko window is focused (the in-app toast does that). Per device: Settings → Notifications → the Web Push switch. iPhone: only for the app installed to the Home Screen (iOS 16.4+). | Owner approved. |
| 2026-11-01 | `PUSH_CONTACT` (VAPID `sub`) is a setting with a placeholder default; Apple rejects placeholder addresses, so the owner sets a real `mailto:` or `https://` contact (deployment docs). | No hardcoded values; it is the owner's choice what to share with push services. |
| 2026-11-01 | **Phaser 4.2.1** replaces 3.90.0 (the spec said Phaser 3; the owner approved 4). The engine code needed no API changes; `pixelArt`, `roundPixels` (v4 default is `false`) and `antialias: false` are set explicitly so the art stays crisp at integer zoom. Checked by a screenshot and the full E2E suite (office test included). | Owner approved; `template-nextjs` moved to Phaser 4. |
| 2026-11-01 | **Valkey 9.1.3 instead of Redis 8** (owner decision). Valkey is the Linux Foundation fork of Redis under BSD-3, speaks the same protocol, so `redis-py`, ARQ, `REDIS_URL` and all code stay as they are. Changed: the image in compose, the test script and CI (`valkey-cli ping` health check). No data migration needed: Valkey holds no durable state (invariant 2). It gets a new volume `valkey-data` because Valkey refuses to start on a Redis 8 snapshot (newer RDB format); the old `redis-data` volume can be removed (`docker volume rm moloko_redis-data`). | Removes the RSAL/SSPL/AGPL question. |
| 2026-11-01 | **Git**: the finished work is pushed to a new `main` branch (same commits as the working branch, full sprint history kept). Deleting the other branches was refused from the coding session (HTTP 403), so the owner switches the default branch to `main` and deletes them on GitHub (open question 3). | Owner request. |

## Mascot, office life and new features (owner request, 2026-11-01)

| Date | Decision | Reason |
|---|---|---|
| 2026-11-01 | **The owner's logo** (cow in a meadow) is used as the brand mark, favicon and PWA icons. The PNG was shared in chat, not as a file, so it is redrawn as 32×32 pixel art in `features/mascot/cow-art.json` (crisp at every size). The owner can still drop the original into `apps/web/public/brand/` — swap `LogoMark` for an `<img>` then. | Owner request. |
| 2026-11-01 | **The moloko cow** (original pixel art in the logo's colours) is the mascot: front view for the UI (idle with blinking, happy, sleep, sad, moo), side view for the office. One JSON file feeds the UI, Phaser and the icon generator. | Single source for all art. |
| 2026-11-01 | Cow in the UI: empty states, loading screen (walking cow), offline page (sleeping cow), notification badge, settings card; **milk-bottle progress** that fills with `task.progress` and clinks when done. **Easter egg**: five quick clicks on a cow → "Му!" bubble; the sound (synthesized with Web Audio, no file) only if the owner turns it on (Settings → Mascot, per device, off by default). **Seasonal outfits** (New Year hat 15 Dec–14 Jan, witch hat 24 Oct–1 Nov, flowers March–May), switchable. | Owner request; sound off by default (no surprises). |
| 2026-11-01 | **Office**: the Orchestrator is drawn as the cow with its own pasture by a meadow gate. Status → look in `cowBehaviorFor` (same one-way rule as other characters): idle = grazing (at night: sleeping with "Zz"), working = walks from agent to agent carrying papers, planning = at the board, failed = sad ears, completed = cheer, any pending approval = "МУ!" bubble. Windows show the logo's meadow; **day and night follow the owner's local time** (React passes the hour; `?hour=` overrides for screenshots/tests); lit monitors glow at night. Persistent agents get a stable desk with a **pet** (chick, cat, frog, bunny, piggy, duck). Messages between agents fly as pixel **envelopes** on an arc. | Owner request; the scene still reads nothing on its own. |
| 2026-11-01 | **Pixel font for headings**: Pixelify Sans (SIL OFL 1.1, Cyrillic), self-hosted with `next/font/local` (no requests to Google at runtime). Only `h1`/`h2` and the wordmark; body text keeps the system font. | Readability; privacy. |
| 2026-11-01 | **Phone tab bar**: the cow in the middle opens "New task" (to the Orchestrator); the same button is at the top of the desktop sidebar. | Owner request. |
| 2026-11-01 | **Agent templates** (researcher, programmer, reviewer, translator; `app/agents/templates.py`): `GET /agents/templates`, `POST /agents/from-template`. A template creates an ordinary persistent agent (autonomous type, **supervised** autonomy, the template's tools, all usual checks; names made unique). In the office: «Добавить агента» → the agent walks in and rests in the lounge (its desk and pet wait for it); it does nothing until the owner uses «Дать задачу» in its inspector. | Owner request; no new permissions beyond what the owner grants by adding the agent. |
| 2026-11-01 | **Costs** (`usage_records`, migration 0009, backfilled from earlier chat answers and agent runs): every model call — chat, agents, Orchestrator — adds one row (agent name snapshot, model, tokens, cost from the owner's prices; NULL = no price). Settings → **Costs**: month view (spent, tokens, calls, per day, per agent, per model), model prices ($ per 1M tokens), and the **monthly limit**: one `budget.warning` event (in-app + push) at the warning share (default 80 %) and at 100 %, once per month; optional "stop at the limit" refuses new model calls with `budget_exceeded` (a running task fails with that code). Months are UTC calendar months. | Owner request; prices are the owner's, never hardcoded. |
| 2026-11-01 | **Pictures and PDFs in chat** (migration 0010: `attachments.kind/data/pages`). The type is detected from the bytes (PNG, JPEG, WebP, GIF, PDF), never from the name. Pictures (≤ `CHAT_IMAGE_MAX_BYTES`, 5 MB) go to the model as image blocks (OpenAI `image_url` data URL, Anthropic base64 image); only the last `CHAT_CONTEXT_IMAGES` (4) pictures of a chat are re-sent. PDFs (≤ 10 MB) are read on the server with **pypdf** (pure Python, in a thread with a timeout, page/char limits, encrypted files refused); their text is fenced as untrusted data. Files stay in PostgreSQL (backups) and are served by `GET /chats/{id}/attachments/{aid}/content` with `nosniff` and a sandbox CSP (pictures inline, others as downloads). | Owner request; untrusted files never run in the browser. |
| 2026-11-01 | **Voice input**: a microphone button in the chat composer, «Новая задача», the Orchestrator form and «Дать задачу». The browser records (MediaRecorder: webm/opus, mp4 on Safari; ≤ 2 min, ≤ `VOICE_MAX_BYTES`), the backend sends the audio to the owner's **OpenAI-type provider** (`POST /ai/transcribe`, model `TRANSCRIPTION_MODEL`, changeable in Settings) and returns text into the field — nothing is sent anywhere else (the browser's own speech service is not used). Calls are listed in Costs (no price). `Permissions-Policy: microphone=(self)` (was `()`). | Owner request; official API keys only (spec 13.5). |
| 2026-11-01 | **Semantic search with pgvector** in the same PostgreSQL. Image: `infrastructure/docker/postgres.Dockerfile` = the current `postgres:17.11-trixie` + the extension files from the pgvector project's `pgvector/pgvector:0.8.1-pg17-trixie` (same Debian release and major version). Not the pgvector image itself: it ships an older PostgreSQL (17.8). Not Alpine: this coding session cannot fetch the pgvector sources or Alpine packages (network policy), so an Alpine build could not be verified. Tests/CI use `pgvector/pgvector:0.8.1-pg17-trixie`. | Owner request; keep PostgreSQL patched; only verifiable builds. |
| 2026-11-01 | Moving the data volume from Alpine (musl) to Debian (glibc) can change text sort order, so migration 0011 runs `REINDEX TABLE` on every table once. Backups are logical (`pg_dump`), so restores are not affected. | Correctness of existing indexes. |
| 2026-11-01 | **What is searched**: memories, text files in workspaces (≤ 300 KB) and text/PDF files sent in chats → `search_chunks` (paragraph chunks of `SEARCH_CHUNK_CHARS`), kept in step by the worker every 30 s (content hash; deleted sources are removed). Embeddings through the owner's OpenAI-type provider (`EMBEDDING_MODEL`, changeable; toggle "search by meaning" in Settings → Voice & search, on by default — **texts are sent to the provider for embeddings**). The vector column has no fixed size, so exact search (no HNSW index) — fine at personal scale. Without embeddings, search falls back to PostgreSQL full text (`simple` config, Russian + English) and then substring match. | Owner request; works without OpenAI too. |
| 2026-11-01 | **Agents**: new read-only tool `knowledge_search` — the agent's own memory (+ shared/project memory its settings allow) and its task/project workspace files; never the owner's chat files. Results fenced as untrusted data. The Researcher template has it. The owner's search page (`/search`, also in the sidebar and phone header) covers everything, with voice input. | Same scope rules as memory context (spec 17). |
| 2026-11-01 | **Browser for agents** — tool `browser_screenshot` (category **sensitive**: always needs approval; denied at the restricted level). The sandbox runner starts a headless Chromium container (`infrastructure/docker/browser.Dockerfile`: Debian `chromium-headless-shell` + Noto/DejaVu fonts; uid 10001, read-only root, `cap_drop: ALL`, no-new-privileges, 1 GB, 45 s) on the **internal** network `BROWSER_NETWORK` whose only other member is the **egress proxy** (`app/sandbox/egress.py`, service `egress`): it resolves names itself and connects only to public addresses on ports 80/443 (no home network, Tailscale range, Docker networks or the server; DNS rebinding cannot bypass it — the checked address is the one connected to), with byte/idle limits; it logs hosts and sizes only. The URL is also checked before approval (`check_url`). The URL reaches Chromium as a shell *argument*, never inside the script. The screenshot is saved to `screenshots/` in the workspace; the page text returns fenced as untrusted data; a refused redirect is reported as such. Chromium runs with `--no-sandbox` because the container is the sandbox. | Owner request; spec 16 isolation, SSRF protection. |
| 2026-11-01 | The browser image is built on demand (`docker compose --profile browser build browser`), so a stack without it still starts; the tool then reports that the browser is not installed. It could not be built in the coding session (apt mirrors blocked there): the Chromium flags, the egress proxy and PDF printing were verified with a local `chrome-headless-shell` instead. | Honest about what was verified. |
| 2026-11-01 | **Export**: «Markdown» (`GET /tasks/{id}/export.md`), «PDF» (`POST /tasks/{id}/export.pdf`: result → HTML with markdown-it, raw HTML escaped, own CSP → printed by the sandbox browser with **no network**; the PDF is also kept in `exports/` of the task's workspace) and «Ссылка» (copies `/tasks/{id}`; opens only after sign-in — no public share links, which would change the auth model). Without the sandbox browser, PDF falls back to the browser's print dialog («Сохранить как PDF»), printing only the result. Screenshots and PDFs open from the workspace file browser (`GET /workspaces/{id}/raw`, pictures and PDFs only, type checked by name and bytes). | Owner request. |
| 2026-11-01 | Heading font changed from Pixelify Sans to **Tiny5** (owner: "more readable"): Pixelify's Cyrillic is hard to read (ы, д). Compared Pixelify, DotGothic16 (spaced-out Cyrillic), Press Start 2P (too wide), Rubik Pixels (dissolves into noise at heading sizes), Handjet and Tiny5 on Russian headings at real sizes; Tiny5 is a true pixel font with clear letters. Subset to Latin + Russian: 9 KB WOFF2; one weight with `font-synthesis: none`. | Readability. |

## Clarity and convenience pass (owner request, 2026-11-02)

The owner asked for the frontend to be "as clear and convenient as possible for everyone". A visual review (every page, phone + desktop, light + dark) and a static audit found the problems fixed below.

| Date | Decision | Reason |
|---|---|---|
| 2026-11-02 | **The owner's real logo** replaces the 32×32 redraw: the tile and the "moloko" wordmark are cut from the owner's image (`apps/web/assets/brand/logo-source.jpg`) by `scripts/make-brand.py` (tile corners transparent, palette PNGs; favicon, PWA and apple-touch icons from the same tile). The wordmark is a mask tinted with the text colour, so it reads in both themes. The old `logo` art and `app/icon.svg` are gone; the service-worker cache is `moloko-v4` so installed apps pick up the new icons. A pixel grid was tried first and rejected: it lost the nose, udder and colours. | Owner request ("use our logo, with our wordmark next to it"). |
| 2026-11-02 | `make-brand.py` runs with Pillow through `uv run --with pillow==13.0.0` — a one-off developer tool, **not** a dependency of the app or the images (the outputs are committed). | No new runtime dependency. |
| 2026-11-02 | **Navigation.** Phone: five tabs — Chat · Agents · cow "Task" · Tasks · **More**; "More" is a bottom sheet with the other sections, each with a one-line explanation, plus theme, language and sign-out (the old 7-column bar overlapped its labels and the header held six icons). Desktop: the sidebar is grouped (Work · Office · System) and **Approvals is a menu item** with a live count (before, the page was reachable only through a badge that appeared when something waited). Every section has a hint (`nav.hints.*`). A skip link leads to the content. | Clarity; spec 19 sections all stay one tap away. |
| 2026-11-02 | **Pixel font only where it reads well**: page titles (`h1`), the logo, big numbers and short accents. Card titles, user-written titles (tasks, chats, agents) and empty-state text use the regular font. | Tiny5 is hard to read in small or long text, especially Cyrillic. |
| 2026-11-02 | **"Getting started"** on the chat page: connect a model → ask a question → give the Orchestrator a task → hire an agent. Each step is ticked from server data (not from clicks); the card disappears when all are done, and can be hidden (per device, `localStorage`). | A new owner knows what to do first. |
| 2026-11-02 | **Settings** are grouped into sections with a sticky jump bar, in the order a new owner needs them: AI models first, then notifications, agents, appearance, system and data; costs and audit are in the same bar. A theme/language card with words (not a cycling icon). | The provider form was buried under system status. |
| 2026-11-02 | **Integrations** starts with what the owner connects (GitHub, MCP); the tool catalogue follows with plain-language descriptions (`tools.hints.*`, ru/en). The English tool descriptions from the backend stay as they are: they are written for the model. | Clarity; no change to prompts. |
| 2026-11-02 | **In-app confirmation dialog** (`components/ui/confirm.tsx`, native `<dialog>`) replaces `window.confirm` and is added where nothing asked before: stopping an agent, cancelling a task, removing an API key. Agent pause/resume/stop is one component (`AgentControls`) with one set of rules in the list, the agent page and the office inspector; deleting an agent moved to a "danger zone" at the bottom of its page. | Consistency; destructive actions were inconsistent (A17, A23). |
| 2026-11-02 | **Dates in the owner's time zone**: the browser stores its IANA zone in the `moloko_tz` cookie (`TimeZoneSync`), `i18n/request.ts` uses it (UTC until known, then one refresh). Relative times ("5 minutes ago") get a live `now`. | Dates were in the server's zone (UTC in Docker); `relativeTime` without `now` logged errors. |
| 2026-11-02 | **Light-theme colours to WCAG AA**: `--sky` `#1c6aa3`, `--grass` `#357526`, focus ring = sky (≥4.5:1 as text on card, milk, muted and their own 15 % tint; ring ≥3:1). The dark theme already passed. | Status badges, links and "saved" texts were ~3:1. |
| 2026-11-02 | **No silent failures, no endless "Loading…"**: shared `ErrorState`/`LoadingState`; a failed background refetch of `/auth/me` keeps the page (it used to replace the whole app); a chat message the server did not accept puts the text and files back; the emergency stop shows its errors; the approvals page falls back to the REST list while the live connection is down. | Audit findings A1–A6, A14, A16, A21. |
| 2026-11-02 | **Chat**: titles are shown without Markdown and the server's `"New chat"` placeholder is shown as "Новый чат" (the backend sentinel is unchanged); example questions in an empty chat; the agents switch is "Hand to agents" with an explanation and changes the composer; the message list is a `role="log"` region. | Clarity, accessibility. |
| 2026-11-02 | **Office**: a plain mouse wheel scrolls the page; Ctrl/⌘ + wheel (and a trackpad pinch) zooms. Zoom stays integer (spec 18.6). | The map trapped page scrolling. |
| 2026-11-02 | **Realtime**: cache refreshes from events are coalesced (one per key per 250 ms, never aborting a refetch in flight); the socket client can no longer open a second, orphaned connection. | Request storms during busy runs and token streams (A13, A33). |
| 2026-11-02 | **Layout safety**: cards and page grids can shrink (`min-w-0`, `grid-cols-1`), long words wrap, `viewport-fit=cover` so the iPhone safe area reaches the tab bar. The phone E2E overflow check now compares with `clientWidth` — with `innerWidth` it could not see overflow (a phone browser zooms out to fit), which is how `/integrations` (735 px) and `/office/subagents` (482 px) slipped through. | Pages were wider than the phone. |
| 2026-11-02 | **`deploy.sh` recreates Caddy when its Caddyfile changed.** The Caddyfile is a single-file mount: `git checkout` replaces the file, the running container keeps seeing the old one, and compose does not recreate an otherwise unchanged service. Found on the first update of the owner's server (the new `microphone=(self)` permission was not applied, so voice input would have been blocked). The script compares the file the container sees with the checked-out one and recreates only Caddy (a second of downtime) when they differ. | Updates must apply every config change. |

## Chat, sidebar and layout (owner request, 2026-11-02, second pass)

The owner asked for the chat to be redesigned and the blocks rearranged ("like Claude's chat"), a sidebar whose width can be changed, the logo as the site's avatar, and no empty right side on a laptop.

| Date | Decision | Reason |
|---|---|---|
| 2026-11-02 | **Chat like Claude's.** The chat list moved from a column inside the chat page into the sidebar ("Recent chats", titles only; phones keep the list on `/chat`). A conversation is one centred column (`max-w-3xl`); the composer is one box: text on top, then files and the **"Hand to agents" switch** (`role="switch"`, was a checkbox with a long sentence) on the left, **model**, voice and send on the right. Answers carry the logo tile as moloko's avatar and a copy button; a "jump to latest" button appears when scrolled up. | Owner request; the model picker was a truncated select in a corner, the agents mode a line of small print. |
| 2026-11-02 | **New chat = `/chat/new`; the server gets the chat with its first message** (or the first attached file). "New chat" used to create a server chat on every click, so empty "New chat" entries piled up. The new-chat page waits only until the server has saved the message, then opens the chat, which re-attaches to the answer being written (the existing stream re-attach). | No empty chats; nothing is lost — the answer is generated server-side either way. |
| 2026-11-02 | **Resizable sidebar**: drag its edge (208–440 px, default 256), double-click for the default, drag far left (or the button, or Enter on the edge) to fold it into a 64 px icon rail. The edge is a focusable `separator` (←/→, Home/End). Remembered per device in `localStorage` and applied by a small inline script (with the CSP nonce) **before the first paint**: the width is the CSS variable `--sidebar-width` and the rail is `<html data-sidebar="collapsed">` (Tailwind variant `sidebar-collapsed:`), so the server-rendered markup never depends on it and nothing jumps on reload. | Owner request ("like Claude's chat"); a layout preference is per device, like the theme. |
| 2026-11-02 | **Reading pages are a centred column** (`components/layout/page.tsx`, `max-w-4xl`, the same on every page so titles do not jump): tasks, task, approvals, search, integrations, settings, costs, audit, agent pages. The offices and the chat use the whole width. | On a laptop every page hugged the left edge and left the right third empty. |
| 2026-11-02 | **`/favicon.ico`** (16/32/48, from the logo tile) next to the PNG icons. | Safari and other clients request `/favicon.ico` regardless of `<link>` tags; it was a 404, so they showed a letter instead of the logo. |
| 2026-11-02 | No link-preview image (`og:image`): messengers need an absolute URL, and the app must not hardcode its host; the site is private to the owner's tailnet anyway. | No hardcoded hosts (AGENTS.md). |
| 2026-11-02 | **Voice input without a provider explains itself before recording**: the mic checks `/ai/settings` (`available`) and on a press shows a neutral hint with a link to the settings, instead of recording and then failing with a red error. | The red error floated over the composer. |
| 2026-11-02 | **Relative times never point to the future** (`notAfter`): the server's clock can be seconds ahead of the browser's ("in 3 seconds" for a message just sent). | Read like a bug. |
| 2026-11-02 | **`agent.updated` when a task reserves an agent and when its release clears `current_task_id`** (`services/tasks.py`, `agents/engine.py`). A queued run left the agent "idle" with a task in hand, and a failed run's status event still carried the task: clients showed the Orchestrator free while the server said "busy" (a second "Start" was refused), or busy after a failure until a reload. | The UI must mirror the server's busy rule (`agent_is_busy`). |
| 2026-11-02 | **Owner-chosen session lifetime**: `users.session_ttl_hours` (NULL = `SESSION_TTL_HOURS`), allowed `SESSION_TTL_MIN_HOURS`=1 to `SESSION_TTL_MAX_HOURS`=2160 (hard ceiling 90 days); a stored value is clamped if the bounds are narrowed later. `PUT /auth/session-settings` needs the password. The current session gets now + new ttl (cookies re-issued with the same max-age, CSRF value kept); other sessions are only shortened to that, never extended; new sign-ins and `/auth/csrf` use the user's lifetime. | Owner request; a stolen session cannot silently lengthen other devices' sessions; sign-ins and cookies always agree. |
| 2026-11-02 | **Password confirmations share the login lockout**: `auth.password_confirm_failed` counts with `auth.login_failed` per hashed username; `auth.session_ttl_changed` resets the count like `auth.login`; when locked, the same `429 too_many_attempts` + `Retry-After`. A wrong confirmation is `403 invalid_password`, not 401. | A stolen session must not become a password-guessing endpoint; the web client treats every 401 as "signed out". |
| 2026-11-02 | **The lockout window is measured on the DB clock** (`created_at > now() - window`), the clock that stamps audit rows. | On macOS the Docker VM clock ran 0.44 s ahead of the host, which made `test_lockout_after_repeated_failures` fail; in production both share the kernel clock, so no behaviour change there. |
| 2026-11-02 | **Settings → System and data → "How long a sign-in lasts"**: default, presets inside the server's bounds (1 h … 90 days) or a custom number of hours/days, the moloko password, and what happens to other devices said in words. The password field is emptied after every try. | Owner request ("change the session time using the owner's password"). |
| 2026-11-02 | The Orchestrator's task box clears only the text that was sent: what the owner started typing while "Start" was in flight stays. | It used to be wiped by the previous start's success. |
| 2026-11-02 | Heading font changed from Tiny5 to **Moloko Pixel**, our own pixel font drawn after the logo's "moloko" lettering (no existing font matched it; the closest, Jersey, has no Cyrillic). Grid = the logo's unit: strokes 4, outer corners cut 2×2, x-height 13, caps/ascenders 17, 2-pixel letter gap; m o l k redrawn from the logo, every other letter drawn in that style. 159 glyphs (Latin, Russian, « » — – … № “ ” „ ‘ ’ · × ° ₽ ₸ €), 3.6 KB WOFF2. | Owner: "exactly the same font as our logo". |
| 2026-11-02 | Font metrics: em = 24 design pixels (unitsPerEm 1200), so page titles at 24 px draw exactly one design pixel per CSS pixel; ascent/descent equal Tiny5's (0.875/0.25 em), so line boxes and baselines don't move. `letter-spacing: 0` for `h1, .font-pixel`, and `tracking-tight` removed from `PageHeader`, because any letter-spacing pushes the glyphs off the pixel grid. | Crisp pixels and no layout jumps. |
| 2026-11-02 | The font source is `apps/web/assets/brand/moloko-pixel.txt` (bitmaps); `scripts/make-font.py` builds the WOFF2 via `uv run --with fonttools==4.67.0 --with brotli==1.2.0` — a one-off developer tool, not an app dependency (output committed, reproducible). | No new runtime dependency. |
| 2026-11-02 | **Office zoom**: −/+/"whole office" on the map with the current level (e.g. «150%»), keys on the focused map (+ − 0, arrows pan), pinch and drag on touch, Ctrl/⌘ + wheel. The canvas renders at the screen's device resolution and every level is a **whole number of device pixels per art pixel** (`engine/zoom.ts`), so art pixels are always the same size (spec 18.6) — on a retina screen that allows 150 % (3 device px). The chosen level is remembered per device. | Owner request ("zoom for the offices"); whole CSS steps were too coarse (100 % → 200 %). |
| 2026-11-02 | **Office redrawn** (`engine/decor.ts`): wooden floor, windows with the day/night sky, desks whose monitors light up while the agent works, chairs, a meeting room, task board, shelves, sofa, plants, cooler — one original code-drawn set in the logo's palette. The static interior is painted once onto one canvas image (cheap on phones); only props that must sort with the characters are separate. Status → animation is unchanged (`behavior.ts`). | Owner request ("improve the pixel offices' design"). |

## Pixel style, island, form of address, cleanup (owner request, 2026-11-02, third pass)

The owner asked: remove technical clutter; "the site looks too AI-made" → **pixel style everywhere** (his choice over strict or warm minimalism); moloko must always address him as «Мейрбек Максатович»; a Dynamic Island on the Mac (and on the site) to watch both offices, answer approvals and drag saved agents into the office.

| Date | Decision | Reason |
|---|---|---|
| 2026-11-02 | **Cleanup**: unused files, exports, API helpers and texts removed (frontend `ComingSoon`, `NewTaskLauncher`, `updateTask`, `SESSION_COOKIE`, 8 message keys; backend `Forbidden`, `SandboxLimits`, `count_tasks`, `schedule_tree_for_agent`, `root_run_for_agent`). Found with own scripts (imports/exports/keys cross-check); running knip via npx was blocked as external code. | Owner request ("remove noise and garbage": technical clutter). |
| 2026-11-02 | **Pixel style, type**: text and code in **Ark Pixel 12px** (OFL; subset to Latin + Cyrillic + punctuation, 10 KB each), headings and big numbers in Moloko Pixel. Only whole-pixel sizes exist: `text-xs` 12 px (1×), `sm`/`base` 18 px (1.5× = 3 device px on retina), `lg`–`2xl` 24 px, `3xl` 36, `4xl` 48 — in-between sizes blur the letters and make them look bolder (checked at 14/15/16 px). No font smoothing, no synthetic bold: bold is the letter doubled one font pixel (`text-shadow: calc(1em/12) 0`). | Owner chose pixel style everywhere; crisp and readable Cyrillic. |
| 2026-11-02 | **Pixel style, shapes**: square corners everywhere (all radius tokens 0); boxes get a **notched pixel frame** (`pixel-frame`: four offset box-shadows, the corners stay empty) built on Tailwind's `--tw-shadow`, so focus rings stack with it; buttons have a bevel (`pixel-raised`) and press one pixel down (`pixel-sunken`); fields are sunken; shadows are hard offsets; checkboxes are framed squares; one pixel = 3 CSS px. Applied by a reviewed codemod (cards and fields → frames, lines → 2 px) plus the primitives. Look studied from 8bitcn/ui and NES.css (MIT); re-implemented in CSS, no code copied. | Cohesive retro look without extra markup; works in both themes. |
| 2026-11-02 | **Pixel icons**: pixelarticons (MIT) SVG paths generated into `components/icons.tsx` under the lucide names they replace (features only changed their import); 24 px, or 12 px for small ones — whole art pixels only; `lucide-react` removed. A loader turns in quarter steps. | Vector icons were the most "generic AI app" part of the look. |
| 2026-11-02 | **Island**: on the site a black pill at the top centre of the content (working agents, approvals waiting) opens a panel; `/island` shows the same panel alone for the Mac notch app. The panel: the office on a small map (agents ↔ subagents), approvals (a column only while something waits, so the map can show at 100 %), and a palette of templates and removed agents to **drag onto the map** (HTML5 drag-and-drop, data type `application/x-moloko-agent`; a button does the same for keyboard and touch). The island is always dark (`dark` scope). The office page's "Add agent" panel became the same palette. | Owner request (Dynamic Island; drag & drop of saved agents). |
| 2026-11-02 | **Bridge to the notch app** (`apps/mac-island`): the page posts `{type:"status", pendingApprovals, activeAgents, signedIn}` to `webkit.messageHandlers.molokoIsland`; the app sends the window event `moloko-island` `{open}`. `/island` redirects a signed-out web view to `/login?next=/island`. | One UI for site and Mac; the native app stays a thin shell. |
| 2026-11-02 | **Form of address is a per-user setting**: `users.address_as` (text, NULL = none), at most `ADDRESS_AS_MAX_CHARS` (80); `PATCH /auth/profile` (no password, audited `user.profile_updated` with old/new) and `cli set-address`. Input is trimmed and whitespace collapsed; line breaks, control and invisible characters are refused (422), not cleaned. Settings → System and data → Account; the chat greeting uses it. | Owner request ("always address me as Мейрбек Максатович"); a setting, not a hardcoded name. |
| 2026-11-02 | **The form of address goes into the instruction part of the prompts**: one quoted line from `address_instruction()` in the chat system prompt, agent runs (before inputs and memory) and the Orchestrator's planning and synthesis prompts. Without it, prompts are unchanged (the chat still has no system prompt). | It is the owner's own setting, not memory or tool/web text; only normalised, one line and quoted. |
| 2026-11-02 | **Bringing agents back**: `GET /agents/archived` lists only archived `autonomous` agents, newest first; `POST /agents/{id}/restore` returns the agent idle with no task, settings, memory and history kept. Subagents and the Orchestrator cannot be restored (409 `agent_not_restorable`); a taken name → 409 `agent_name_taken` (optional `name` to rename on the way back); an agent already in the office → 409 `agent_not_archived`. | Owner request (drag removed agents back into the office); the Orchestrator is recreated automatically, so restoring an old one would make two. |
| 2026-11-02 | **Mac island app** (`apps/mac-island`): our own borderless non-activating `NSPanel` at status-bar level (all Spaces, over full-screen apps, no Dock icon) around one `WKWebView` of `<server>/island`, kept alive while folded so the pill's status stays live. Folded: a black pill at the notch (or the top centre without one) with a working/idle dot and an amber approvals badge; a rise in approvals "peeks" (the pill grows for 3 s). Opens on hover (0.2 s) or click into an 820×640 panel (the office fits at 100 % on retina, with the task row below it); folds 1 s after the pointer leaves, on Escape or an outside click, unless pinned. Apple frameworks only — DynamicNotchKit (MIT) was evaluated and not used (it recreates its window on every expand), NotchDrop (MIT) read for the notch geometry, boring.notch (GPL) not used. | Owner request (Dynamic Island on the Mac); one UI shared with the site. |
| 2026-11-02 | The server address is asked on first launch (http/https only, stored in `UserDefaults`, never hardcoded); `/island` and `/login` stay inside the panel, every other link opens in the default browser; bridge messages are accepted only from the main frame of the configured host. Bundle id `kz.moloko.island` 0.1.0, built locally with `scripts/bundle.sh` (Command Line Tools only), ad-hoc signed, not notarized. `NSAllowsArbitraryLoadsInWebContent` allows an http address on the home network; https (Tailscale) is recommended. | No hardcoded hosts; no Xcode needed; safe navigation. |
| 2026-11-02 | **The island sits in the real notch**: centred on the notch itself (`auxiliaryTopLeftArea`/`auxiliaryTopRightArea`; it can be half a point off the screen centre — one visible pixel), notch height from `safeAreaInsets.top`. A "below the notch" display mode (e.g. 1512×945 instead of 1512×982) switches the notch strip off, so no app can draw there; the island then shows a context-menu item «Показать вырез» that switches the built-in display to the matching mode with the notch (same width and scale, kept like System Settings would). On the owner's Mac (Mac16,1) the display was in 1512×945; switched to 1512×982 @120 Hz with his consent. | Owner request ("a real notch on the Mac screen"). |
| 2026-11-02 | **Tasks from the island**: a task row under the map — addressee (the Orchestrator, or a persistent agent; a click on a character on the map picks it), one line of text, voice, «Запустить». Uses the existing `POST /runs` and `POST /agents/{id}/run`; a busy addressee keeps the button disabled with a reason (the server's own busy rule); after sending, a link to the task. The panel grew to 820×640 so the office still fits at 100 %. The Mac app declares `NSMicrophoneUsageDescription` and grants the microphone only to the moloko page's main frame. | Owner request ("give tasks from the island"). |

## Voice, files, schedules, templates, budgets, passkeys, Mac notifications, off-site backups (owner request, 2026-11-02, fourth pass)

| Date | Decision | Reason |
|---|---|---|
| 2026-11-02 | **Composer — files**: any number, size and type (owner: «никаких ограничений»). Each file uploads on its own through `api.upload` (XMLHttpRequest: upload progress and cancel; the same CSRF rules as `request`), three at a time; a failed one keeps its reason in the card (phones have no hover) with retry/remove; pictures show a local preview at once. Files can be dropped anywhere on the chat or pasted (screenshots). Sending waits for uploads in flight, so text and files always go together. | Owner request. |
| 2026-11-02 | **Composer — voice**: the mic turns into a recording strip (timer, live level meter from Web Audio, «Отменить» / Escape, «Готово»); recordings up to 15 minutes; recognition language «Авто / RU / EN», auto by default (the owner speaks both; the form field `language` is empty for auto). The mic follows `voice_available` from `/ai/settings` (local speech engine or provider). | Owner request (voice in Russian and English). |
| 2026-11-02 | Browser tests for voice use real speech: Chromium plays a WAV (macOS `say`, voices Milena and Samantha) as the microphone (`--use-file-for-fake-audio-capture`). | End-to-end proof that Russian and English dictation works. |
| 2026-11-02 | **Progress over the heads**: a 16×4 bar in office pixels (green = task %, moving stripes = unknown, grey = paused); a pixel-font caption at constant screen size («42%» / «шаг N»); the hovered/selected agent also shows what it is doing (≤4 words from the run's latest message, else the task title). Which statuses show the bar is a `hud` field in `behavior.ts`; the data comes from the pure `engine/hud.ts`, computed in React and sent on the bus event `hud`. | Owner request; the scene only draws (spec 18.7). |
| 2026-11-02 | % = subtasks done ÷ all (the server's rule; the server updates the parent without sending an event), otherwise `task.progress` if above 0; otherwise «шаг N» = max(`lastMessage.step`, `run.steps`). | Progress is mostly unknown for single agents. |
| 2026-11-02 | Model text on the map is untrusted: HTML (incl. script/style contents), Markdown, links, entities, control/bidi characters and emoji are removed; only a few words of plain text are drawn on the canvas. | Prompt-injection / spoofing safety. |
| 2026-11-02 | **Waiting for approval** (pending approval for the agent, or task `waiting_approval`): amber bar and caption «ждёт одобрения», a pulsing amber frame around the agent's desk, amber «!» monitor; drawn above the night shade. | The owner sees at a glance who needs him. |
| 2026-11-02 | Caption and name order: selected/hovered (always) → approvals → progress → names; overlapping ones are skipped; below 100 % only bars, approvals and the focused agent. Name tags and captions use Ark Pixel 12 at whole device pixels (`round(dpr)`). | Less clutter; readable at every zoom; pixel style. |
| 2026-11-02 | **Approval notifications from the Mac island**: native `UNUserNotificationCenter` notifications («moloko: нужно одобрение», agent as subtitle, the card's summary as body) with «Одобрить» / «Отклонить» (destructive); «Отменить задачу» is not offered (stays a deliberate choice on the card). The page performs the action with its session + CSRF on `moloko-island {action, approvalId}` and answers `approvalResolved`; failure or no answer in 30 s → a follow-up notification. Each approval is shown once (also not again while still in Notification Center); `approvalGone` and the once-per-load `approvalsPending` list withdraw stale ones. Permission asked on first need; denial → a context-menu item to System Settings. Default style "Alerts". | Owner request (answer approvals from macOS notifications). |
| 2026-11-02 | **Island bridge v2**: page → app `approval`, `approvalGone`, `approvalsPending`, `approvalResolved`; app → page `{open:true, focus:"task"}` and `{action, approvalId}` (contract in `features/island/bridge.ts`). | The native app stays a thin shell; the page holds the session. |
| 2026-11-02 | **Global hotkey ⌥Space** (Carbon `RegisterEventHotKey`, exclusive, no Accessibility permission): opens the island held open with the cursor in the task row; Esc / the hotkey / the collapse button fold it and hand the keyboard back. Presets in the context menu (⌥Space, ⌃⌥Space, ⇧⌘Space, ⌃⇧Space, off), stored in `UserDefaults` `hotKey`. Enabled macOS shortcuts (`CopySymbolicHotKeys`) are marked and refused; another app's exclusive registration → alert, previous combination kept. | Owner request. |
| 2026-11-02 | Ad-hoc signing is enough for local notifications with actions, if the app is launched through LaunchServices (Finder / `open` / login item); time-sensitive notifications would need a Developer ID entitlement and are not used. `BUNDLE_ID` override in `bundle.sh` for side-by-side test builds. | Verified on the owner's Mac. |
| 2026-11-02 | **Own agent templates** (`agent_templates`, migration 0014c): «Сохранить как шаблон» keeps an agent's configuration (description, specialization, instructions, model, autonomy, tools and per-tool rules, limits, memory settings, monthly budget) — **not** its memory entries, history or project workspace. Names are unique per owner (`409 template_name_taken`), at most `AGENT_TEMPLATES_MAX` (50). Only persistent agents can be saved (`409 agent_not_templatable`). | Owner request; memory can hold private facts and belongs to that one agent, a template is a reusable setup. |
| 2026-11-02 | `GET /agents/templates` lists built-in templates, then own ones (`source: builtin\|own`); an own template's `key` is its id, so drag & drop and `from-template` take one key for both. Dropping an old template drops tools that no longer exist and lowers limits to today's global ones instead of refusing. Deleting a template keeps agents made from it. | One drop format for the office and the island; a saved setup should not break later. |
| 2026-11-02 | **Per-agent monthly budget** (`agents.monthly_budget_usd`, USD, NULL = none): at the limit the agent's new model calls are always refused (`agent_budget_exceeded`, independent of the global "stop at the limit") and its task fails with a readable reason; warnings at `AGENT_BUDGET_WARN_PERCENT` (80) and 100 % as `budget.warning` with `scope: "agent"` (in-app + push), once per month and limit (a new limit starts over). | Owner request; reuses the global budget's event, notification kind and dedupe instead of a new event type. |
| 2026-11-02 | **Subagents count against the budget of the nearest persistent agent / Orchestrator above them** (`usage_records.budget_agent_id`, set at write time, backfilled by the migration); a persistent agent doing an Orchestrator's subtask pays from its own budget. Costs → "By agent" shows one row per budget holder with its subagents' share, limit and percent. | Subagents are temporary and created by code; the Orchestrator's limit has to cover the whole job it started. |
| 2026-11-02 | **Scheduled tasks** (owner request; spec 25.2 left scheduling out of the MVP): table `schedules`, rule kinds once / every N hours / daily / weekly / monthly in the owner's IANA zone; **no cron expressions**. | Readable rules the UI can offer as simple choices; no parser to validate. |
| 2026-11-02 | "Every N hours" only for N dividing 24 (1, 2, 3, 4, 6, 8, 12), from HH:MM; times are the same every day. DST: a missing local time runs shifted (02:30 → 03:30), a doubled one runs once (the first). Day 29–31 → last day of shorter months. | Predictable times; no hidden anchor date. |
| 2026-11-02 | A scheduled run is an ordinary top-level task (`task_type=user`, `created_by="schedule"`, `extra.schedule_id`); TaskType `scheduled` stays unused. | Everything that lists top-level tasks and runs (Subagent Office, history, retry) keeps working. |
| 2026-11-02 | **Worker:** `schedules` cron every minute + at start-up; due rows taken with `FOR UPDATE SKIP LOCKED`; one occurrence = one transaction (task + `prepare_start` + next run + events + audit). Next run is computed after *now*, so missed runs collapse into **one** catch-up run. | No double starts across workers or restarts; a crash before commit retries on the next tick. |
| 2026-11-02 | **Busy target: wait, then skip**: re-checked every tick up to `SCHEDULE_BUSY_WAIT_MINUTES` (30), then skipped (`agent_busy`). Kill switch / budget hard stop: skipped (`engine_stopped` / `budget_exceeded`), schedule stays on. Deleted agent: switched off (`agent_archived`). One-off: off after it ran or was skipped. | A short busy spell should not lose the morning summary; nothing piles up into a queue. |
| 2026-11-02 | "Run now" doesn't change the plan and is refused like a manual start (409). Editing re-plans only when the rule really changed or the schedule was switched on. | The form sends the whole rule with every save; an unrelated edit must not drop a waiting run. |
| 2026-11-02 | Form preview comes from `POST /schedules/preview` (server math), the text from `features/schedules/recurrence.ts`. A new schedule takes the owner's zone (`moloko_tz`); an existing one keeps its own (shown when it differs). | One implementation of the time math (backend = source of truth). |
| 2026-11-02 | Limits as settings: `SCHEDULES_MAX_PER_USER` 50, `SCHEDULE_MIN_INTERVAL_MINUTES` 60, `SCHEDULE_BUSY_WAIT_MINUTES` 30, `SCHEDULE_DUE_BATCH` 20. | No hardcoded limits (AGENTS.md). |
| 2026-11-02 | **Passkeys (Face ID / Touch ID sign-in)** via WebAuthn (py_webauthn). Off unless `WEBAUTHN_RP_ID` and `WEBAUTHN_ORIGINS` are set (checked at startup: RP ID is a domain, origins are `https://` on it; `http://localhost` for development); `init-env.sh` fills them from `tailscale status` (`Self.DNSName`). Discoverable credentials, user verification required, attestation `none`, user handle = the user's UUID bytes, at most `WEBAUTHN_MAX_CREDENTIALS` (20). The password login stays as the fallback. | Owner request. |
| 2026-11-02 | Adding a passkey needs the session **and** the current password (same lockout as session settings); **deleting needs the password**; renaming needs only the session. | A borrowed or stolen session can neither add a way in nor remove the owner's; one mechanism, the password always works. |
| 2026-11-02 | Challenges live only in Valkey: used once (`GETDEL`), `WEBAUTHN_CHALLENGE_TTL_SECONDS` (300), stored under a hash. A sign-in challenge is bound to the HttpOnly SameSite=Strict `moloko_passkey` cookie (path `/api/v1/auth/passkeys/login`); an add challenge to the session. The two sign-in routes are deliberately in `PUBLIC_ROUTES`. | Replay and cross-browser use are refused; several tabs still work. |
| 2026-11-02 | Passkey failures count toward the password lockout; a locked account cannot use a passkey; a passkey sign-in resets the count and starts the session exactly like the password login (`AuthService.start_session`). Unknown passkeys are recorded under one shared key that locks nobody out. Credential ids, keys, challenges and signatures are never logged or audited. | One lockout for every way in. |
| 2026-11-02 | Frontend uses the plain WebAuthn API with a small helper (`lib/webauthn.ts`), not `@simplewebauthn/browser`. The username field offers the passkey in autofill (renewed 20 s before its challenge expires); the button reuses options fetched in advance so Safari sees the call inside the click. | No dependency for a few conversions; older Safari lacks the newer JSON helpers. |
| 2026-11-02 | **Off-site backups with restic 0.19.1** inside the `backup` service (built image; restic binary pinned by image digest and SHA-256). After each local backup, one snapshot of that set (host `moloko`, tags `moloko,auto\|manual`), then `forget --prune` with keep-last 1, daily 7, weekly 4, monthly 6, grouped by host. Weekly `check --read-data-subset 10%` and a weekly restore drill into the scratch DB `moloko_offsite_check` with a `same_as_local` comparison. Targets: S3 (B2/R2), SFTP, external disk (refused if it is the laptop's own disk). Empty = off. | Owner request «Резервные копии вне ноутбука»; spec 21.3. |
| 2026-11-02 | `loop.sh` wakes hourly: the daily backup catches up if the server was off at `BACKUP_HOUR`, and a failed one is retried every two hours (2026-12-10); the off-site upload is retried hourly; check/drill when due, failures retried after a day. | Laptop server, home internet. |
| 2026-11-02 | The backup container joins its own network `offsite` to reach the internet; `OFFSITE_*` secrets only in `.env` → that container's env, never in status files (masked) or logs; the backend only reads the world-readable `offsite-*.json`. | Least privilege, no secrets in logs. |
| 2026-11-02 | Settings → Backups gets a «Копии вне ноутбука» card and `offsite_*` warnings (`offsite_max_age_hours` = 48). `same_disk` is hidden while a recent good off-site copy exists. | Owner request. |
| 2026-11-02 | `restore.sh` reads root-owned backup files through a container (no sudo), uses `WORKSPACES_VOLUME`, restores into a fresh DB and swaps it in only on success (old data kept as `<db>_before_restore`). | Bug fixes; exact restores across versions (`pg_restore --clean` left tables that are not in the dump). |
| 2026-11-02 | **Local speech-to-text**: own service `apps/stt` (faster-whisper 1.2.1, int8, CPU) with an OpenAI-shaped `POST /v1/audio/transcriptions`, internal network only (read-only root, no capabilities); the backend uses it first (`STT_URL`), the provider as fallback; a free usage row (`provider_kind=local`, cost 0). | Owner: voice without an OpenAI key, Russian and English. |
| 2026-11-02 | Default `STT_MODEL=large-v3-turbo`. Measured on the M4 (6 cores, synthetic speech): ru 99.3 %, en 100 %, ~4.5 s per phrase ≤ 21 s; small 92 % / 1.5–3 s; medium 96 % / 4–9 s. Beam 1; auto-detection limited to `STT_LANGUAGES=ru,en`; VAD once; one encoder pass shared by detection and decoding. `STT_MODEL=small` if the server is too slow. | Russian quality first, within ~5 s. |
| 2026-11-02 | Model download: one-shot `stt-models` on its own egress network into volume `stt-models`, pinned Hugging Face commit + SHA-256; never blocks a deploy; `stt` is "healthy" while it waits and loads. | The running service has no internet; deploys keep working offline. |
| 2026-11-02 | `/ai/settings` gains `voice_available`, `voice_engine`, `voice_model`, `local_stt_status`, `local_stt_model` (`available` keeps meaning search). `VOICE_MAX_BYTES` → `VOICE_UPLOAD_MAX_BYTES` (200 MB) + `TRANSCRIPTION_PROVIDER_MAX_BYTES` (25 MB); STT timeout 900 s. | 15-minute recordings; the server's old `.env` value would have kept the 10 MB cap. |
| 2026-11-02 | **Attachments: any type, size and number.** Streamed to the `files` volume (python-multipart parser, SHA-256 and text on the fly, DB connection released during the upload; old rows keep their bytes in `data`); `kind=file` for other types (download only, one line for the model); limits are settings with 0 = none; free-disk guard `CHAT_UPLOAD_MIN_FREE_BYTES` (1 GB, `507`); the `files` volume is in the daily workspaces archive and `restore.sh` restores it (`FILES_VOLUME`). | Owner: «никаких ограничений для прикрепления файла». |
| 2026-11-02 | Prompt budget for attachments: 200 000 chars (≤ 50 % of `params.context_window` × 3 chars/token), newest message first, cut text marked «…файл обрезан…»; PDFs without a page cap (time/text limit + note); pictures > 1568 px / 3.5 MB get a downscaled copy (PyAV in a child process), > 100 MP are not decoded; ≤ 20 pictures per request. | Everything is kept, but a request must still fit the model. |
| 2026-11-02 | PyAV's binary wheel bundles FFmpeg (LGPL-3.0+) and x264/x265 (GPL-2.0+): OSI-approved licences, used unmodified inside our own images, which are built on the owner's machine and not distributed — so no obligation is triggered. Pillow was not used (MIT-CMU is not marked OSI-approved by SPDX). | Rule 5 of `docs/external-repositories.md`; noted for the owner. |
| 2026-11-02 | `e2e.sh` runs without the speech model by default (the voice tests then check the round trip with the mock provider's phrase); `E2E_STT=1 STT_MODELS_FROM=<volume>` runs the real model, copied from a local volume, and the tests check that Russian and English speech is recognised. | The default run needs no 1.6 GB download; the real check stays one command away. |

## Agents talk directly, work memory, chat memory, office calm (owner requests, 2026-11-02, fifth pass)

| Date | Decision | Reason |
|---|---|---|
| 2026-11-02 | **Agents talk to each other without the Orchestrator** (owner: «агенты могли общаться между собой без помощи оркестратора»). Tools `agents_list` (read), `agent_ask` and `agent_tell` (write). `agent_ask` creates a `consult` task for the colleague (child of the asker's task) and puts the asker's task into `waiting` / `waiting_for_agent` **without holding a worker** — mirroring approvals; the answer comes back as the pending tool call's result (fenced as data) and the asker is re-queued; the call runs once across restarts. `agent_tell` puts a note (and workspace files) into the colleague's inbox, read at its next run. | Owner request. |
| 2026-11-02 | **Changes spec §14.4 for persistent agents**: delivery used to require "the same permitted run/workspace"; now persistent agents of the same owner may talk when **both** allow it — per-agent `contacts` {mode: all (default) / list / none} (mutual). Subagents still talk only to siblings in their run; the Orchestrator is never a contact. Limits (settings): chain depth `AGENT_ASK_MAX_HOPS` (3), `AGENT_ASKS_PER_TASK` (10), `AGENT_ASK_TIMEOUT_MINUTES`; cycles and deadlocks are refused with a reason (stored as `refused`, audited). The colleague acts under its OWN autonomy, approvals, tools and budget; at `supervised` each ask/tell needs the owner's approval. UI: «С кем может общаться» in the agent form, «Переписка» tab, «ждёт ответа от X» / «Спросил агент X». | The owner's explicit request; safety kept by mutual contacts, limits and per-agent rules. |
| 2026-11-02 | **Work memory**: every agent's prompt ends with "Your recent work" (built only in `app/memory/context.py`, fenced as data): its last `WORK_HISTORY_ITEMS` (10) finished tasks with short results/errors, and for a part of a plan what the other parts produced; at most `WORK_HISTORY_CONTEXT_CHARS` (4000); 0 = off; an agent with memory switched off gets none (starts clean). Search also indexes finished tasks (all agents incl. subagents and the Orchestrator), delivered agent↔agent messages and completed chat messages (migration 0016a; incremental, `WORK_INDEX_BATCH`/`WORK_INDEX_MAX_CHUNKS`; a deleted chat leaves search). Tools `work_search` / `work_read` (read) are always allowed (`ALWAYS_ALLOWED`; the owner can still disable them or deny per agent) — agents can therefore read the owner's chats through them, as the owner asked. `WORKSPACE_TASK_TTL_DAYS` default 0 = keep forever; records are never deleted by the system. | Owner request («агенты всегда помнили… всё сохранялось на сервере, чтобы быстро проверить»). |
| 2026-11-02 | **Chat memory**: a long chat keeps a rolling summary of the messages that no longer fit (on `conversations`, made in the background after an answer, incremental, capped, counted as chat usage; migration 0016b), and before each answer one time-boxed search recalls the best matches from other chats, tasks, agent messages and memory (`CHAT_RECALL_*`, current chat excluded). Both open the message being answered as fenced, labelled DATA (never the system prompt: `memory/prompt.py`); the sources used are stored on the answer and shown as «Учтено из прошлого». The chat is not an agent, so this lives in `services/chat_memory.py`, with the same fencing rules as `app/memory/context.py`. | Owner request. |
| 2026-11-02 | **Office: agents stay at their desks** (owner: «не должны уходить слишком далеко и лучше не вставать со стола, пока не закончат задачу»): planning, working, waiting, reviewing, done and failed are poses at the agent's own desk, and idle agents rest there too (the lounge only when no desk is free). The Orchestrator cow no longer patrols between desks while its team works — it stays by the task board. Spec 18.4's status→look mapping is unchanged (poses and indicators). | Owner request; a calmer office. |
| 2026-11-02 | **«Полный доступ»** for persistent agents the owner picks (owner: «давать полный доступ навсегда некоторым агентам»): every enabled and available tool (also ones added later; no `allowed_tools` needed), read / write / sensitive run **without approval** (except merging a pull request and `github_api` changes, 2026-12-16), no expiry. **Deliberately changes spec §14.2** for those agents. Stored as `agents.full_access_since` (migration 0017_full_access), not as an autonomy level, so it is never copied to subagents or templates and switching it off restores the agent's own level and tools. | Owner's decision. |
| 2026-11-02 | `PUT /agents/{id}/full-access {enabled, password?}`: turning it on needs the moloko password (the session-settings check, shared lockout); turning it off needs none; audited `agent.full_access_granted` / `agent.full_access_revoked`; never part of PATCH; removing the agent switches it off. Still applies under full access: the kill switch, budgets, step/time limits, the sandbox and browser egress, tools switched off or not configured (MCP tools stay off until enabled), schema and scope checks, owner scoping, prompt-injection fencing, audit (tool rows marked `full_access: true`). Per-agent `deny` still blocks and an owner-set `approve` still asks (the owner's own exceptions). Re-read before every tool call, so switching it off works at the next action. Subagents, `agent_ask` receivers and agents the Orchestrator hands work to act under their OWN settings. Badge «Полный доступ» on the agent page, agents list and office inspector. | Instant off switch; no privilege escalation; the owner's exceptions stay possible. |
| 2026-11-02 | **Agents' replies may be long; a cut-off reply is never run.** `AGENT_MAX_OUTPUT_TOKENS` 4096 → 16 000 (a model's own `max_tokens` param wins): an agent redesigning a frontend wrote a file, hit 4096, and the task failed with `empty_result`. When a reply still stops at the limit (`max_tokens` / `length`), none of its tool calls run (the last one may be half-written); the agent is told to continue in smaller parts, at most `AGENT_MAX_CUT_OFFS` (3) times in a row, then the task fails with `output_truncated`. Task errors are shown in the owner's language (`tasks.errors.*`). | A real failure on the owner's server (task 37dc3a2d). |
| 2026-11-02 | **The sandbox mounts the task folder with `NoCopy`.** With `WorkingDir=/workspace`, Docker copied the image's root-owned `/workspace` onto the empty task folder and handed it to root (reproduced on the server): after a first `terminal_run` the agent could no longer write its own files (`browser_screenshot`, `fs_write`: permission denied). Existing root-owned task folders on the server were given back to the app user. | A real failure on the owner's server. |
| 2026-11-02 | **A stopped task continues from where it stopped** (owner: «агенты могли продолжать от туда где они остановились»). `POST /tasks/{id}/continue {instruction?}` (failed / cancelled top-level tasks, idempotent like retry): a new attempt (`attempt + 1`, `retry_of_id`, `extra.continued_from`) whose run starts from the old run's saved conversation (`state.messages`, tool results included) — finished steps are not repeated; the new run has its own step and time limits. It works **in the same folder** as the first attempt (`extra.workspace_task_id`; the TTL cleanup spares a folder while a continuation of it is active or recent), while «Начать заново» gets a fresh one. A last reply that was empty or whose tool calls never got results is dropped (the agent decides again); a runtime note says why it stopped (`error_code` + our own message, ≤300 chars), plus the owner's instruction and any owner messages it never read. Nothing saved (never started, or the Orchestrator, which works through its plan) → a plain retry. «Начать заново» (retry) stays. | Owner request; a long task that fails at step 20 no longer starts over. |
| 2026-11-02 | **The owner writes to a working agent** (owner: «дай мне возможность управлять ими полностью»): `POST /tasks/{id}/message {text ≤ 4000}` stores the message in the run (`state.owner_inbox`, event `task.owner_message`); the native loop takes it before its next model call — also after a pause or an approval — in the same transaction that saves the conversation (read once across restarts; event `task.owner_message_read`). The owner's messages are **instructions**, not fenced data: they come only from the authenticated owner. 409 for finished tasks (continue instead), not-yet-started tasks, and the Orchestrator (write to the agent doing the step). UI: «Написать агенту» (with voice input) and «Продолжить с места остановки» / «+ Указание» / «Начать заново» on the task page; in the office inspector and on the agent page for its current or last stopped task; both shown in the task history. Pause / resume / stop stay as they were. | Owner request. |
| 2026-11-02 | **Push contact never a placeholder**: Apple answered every notification with 403 (VAPID `sub` was the default `mailto:owner@moloko.invalid`, which Apple refuses). While `PUSH_CONTACT` is a placeholder (`.invalid`, `.local`, `localhost`, `example.*`), the site's own https address from `WEBAUTHN_ORIGINS` is sent instead — not the owner's e-mail (that is never sent to a third party without the owner's say-so). HTTP client loggers (`httpx`, `httpx2`, `httpcore`) log warnings only: their INFO lines carried full push endpoint URLs. | A real failure on the owner's server (no notification was ever delivered). |
| 2026-11-02 | **Notifications in plain words**: «Кодер король ждёт вашего одобрения» / «Выполнить команду python3», «Записать файл layout.tsx», «Сохранить файл page-header.tsx в GitHub (repo)»; tasks: «agent: short title — reason». Never a raw command, file contents, a long path, `[[markers]]` or code blocks (server `app/push/texts.py`, web `lib/notifications/text.ts`, same rules). One task's approval requests share a tag, so a new one replaces the previous instead of piling up. On Apple push endpoints the service worker always shows the notification (iOS revokes subscriptions whose pushes show nothing). | Owner: «уведомления строки кода приходят». |
| 2026-11-02 | **«Одобрить и больше не спрашивать»** (standing approvals; owner: «если дал одобрение агенту на какую-то команду, у него будет всегда доступ с момента подтверждения»). **Deliberately changes spec §15.2 step 4 / §14.2** for what the owner approves this way, like full access. Stored per agent in `agents.permissions["always"]` (no migration), never copied to templates or other agents; listed on the agent page («Разрешено без вопросов») with «Убрать»; audited (`agent.standing_approval_added` / `_removed`; tool decisions carry `standing_approval`). Scope: `terminal_run` — the programs of the command (a later command is covered only if every program in it is allowed; `$(…)`, backticks, `VAR=… cmd`, subshells and unparsable commands always ask; shells, interpreters and wrappers such as `bash`, `python3`, `node`, `env`, `xargs`, `npx`, and publish/sign-in/run-anything subcommands such as `npm publish`, `git push`, `find -exec` are never offered or covered, because allowing them would allow anything); GitHub tools — the repository; `browser_screenshot` — the site; `agent_ask`/`agent_tell` — the colleague; other tools — the tool. It only turns "needs approval" into "allowed": deny stays deny (restricted level, per-agent deny), and the owner's "approve every use" override still asks (then it is not offered; the API answers 409 `standing_not_offered`). The sandbox, scope checks, budgets and limits still apply. | Owner request. |
| 2026-11-02 | **No island pill on the website** (owner: «убрать кнопку для чёлочки на сайте»): the black «Dynamic Island» pill at the top of the site is gone. The island stays where it belongs — the Mac app at the notch (`/island`). | Owner request. |
| 2026-11-02 | **No temporary subagents and no Subagent Office** (owner: «удалить офис субагентов вообще в целом из проекта и оставить только агентов» — chosen option «раздел и субагентов»; then «если подходящих нет, то может сам создать»). **Changes spec §2.1 (one map, mode switch), §7.2/§14.3 (subagents, depth) and §19 (sections).** The Orchestrator still plans (direct answer or parts), but every part goes to one of the owner's persistent agents; when none fits, the plan describes a new agent in `new_agents` and the Orchestrator creates it — an ordinary agent of the office that stays (audited `agent.created` with `actor_type=agent`, event in the task history «Оркестратор создал агента …»). A new agent never gets more than the Orchestrator: its model, autonomy level, per-tool rules and limits, only tools the Orchestrator itself may use; never full access or standing approvals. An existing agent with the same name is reused (no twins). Limits: `MAX_ACTIVE_PARTS_PER_RUN` (5, was `MAX_ACTIVE_SUBAGENTS_PER_RUN`), `ORCHESTRATOR_MAX_NEW_AGENTS` (3 per plan; 0 = only the owner's agents), `MAX_SUBTASKS_PER_PLAN`; `MAX_SUBAGENT_DEPTH` and nested delegation are gone. The reviewer subagent is replaced by the Orchestrator checking the combined result itself (`review: true` in the plan). Removed: `/office/subagents` (old links redirect: `?run=…` → `/runs/{id}` → the run's task page; otherwise → `/office/agents`), the office's mode switch, the island's switch, `SubagentRuntime`, subagent creation/archiving, subagent-only messaging rules. Old subagent rows stay in the database as history (archived, never shown in the office, cannot be restored or contacted). The cow «Задача» button opens the new task's page. | Owner's decision. |
| 2026-11-02 | **The agent's steps, like Claude Code** (owner: «шаги агентов должны быть сжаты, их можно раскрыть и полностью просмотреть, но в реальном времени показывать, что именно делает и что получается»). The task page shows «Шаги агента»: one short line per step — what it thought (first line), each tool call in plain words («Записывает файл layout.tsx», «Запускает: python hello.py», «Читает index.ts в repo») with a one-line preview of what came out (for commands the first output line, not «exit code 0») and a status (spinner with seconds while running, done, failed, waiting for approval); a click opens everything: the full text, the exact arguments, the whole output; «Раскрыть все». The owner's messages appear in place. While the task runs, a live line says «Думает над следующим шагом…» / «В очереди». A new event (`agent.message`, `kind=tool_call`, `status=running`) is sent when a tool starts, so the running step shows up at once. The separate list of tool calls is folded into the steps; the raw event history is collapsed («История»). *Replaced on 2026-12-04 (#122): steps are a Claude-Code-style timeline inside the task's chat.* | Owner request. |

## Coder agents: Node.js in the sandbox, package downloads, repository checkout, multi-file commits (owner request, 2026-11-02, sixth pass)

The owner's coder agent reported that "the sandbox has no Node and no network, so lint, typecheck, build and E2E never ran", and that it had to read and write a repository one file at a time (owner: «надо это исправить»). Its commits also failed because the owner's fine-grained token lacked "Contents: write"; the owner fixes that on GitHub. Our part is the clearer error in the last row below.

| Date | Decision | Reason |
|---|---|---|
| 2026-11-02 | **Command image `moloko-sandbox:local`** (`infrastructure/docker/sandbox-runner.Dockerfile`) is the default `SANDBOX_IMAGE`. It is `python:3.12.16-slim` plus Node.js 22.23.4 (`node`, `npm`, `npx`, copied from the pinned `node:22.23.4-trixie-slim`, the same release as the frontend image but built for glibc like the Debian base) plus `git` and `make` (Debian trixie packages, unpinned like the browser image's: security fixes come with a rebuild). It is built like the browser image: a compose service with its own profile (`sandbox-image`, never started), built by `deploy.sh` (a failed build is a warning, like the browser's) and `e2e.sh`; CI builds it, checks `python`/`node`/`npm`/`git` as uid 10001 without network, and the real-Docker sandbox tests run in it. Nothing else about the container changes (uid 10001, read-only root, `cap_drop: ALL`, `NoCopy` subpath mount, limits). `node`, `npm`, `npx` and `git` were already on `SANDBOX_ALLOWED_COMMANDS` (checked by `terminal_run`: the program name only, no path, no shell); only the image lacked them. A missing image is a 503 from the runner and a clear message to the agent ("not installed on the server yet"), not a pull error. | Owner request: the agent could not run lint, typecheck or build. |
| 2026-11-02 | **Sandbox limits for JavaScript work**: per command 2048 MB (was 512), 512 pids (was 128: Node and its worker threads count), at most 600 s (was 60). A command that gives no `timeout_seconds` runs at most `SANDBOX_DEFAULT_TIMEOUT_SECONDS` (120 s), so a hung program does not hold the agent for ten minutes. CPU stays 1, at most 2 commands at a time. The server's `.env` was copied from `.env.example`, so it pins the old values: `init-env.sh --add-missing` (run by `deploy.sh`) replaces a value only if it still equals the old default (`python:3.12.16-slim`, 512, 128, 60) and says so; values changed by hand stay. | `npm ci`, `tsc` and `next build` do not fit 512 MB / 60 s. |
| 2026-11-02 | **Dependency folders are not tracked as changed files**: a command's before/after scan skips `WORKSPACE_UNTRACKED_DIRS` (`node_modules`, `.git`, `.next`, `.cache`, `.turbo`, `__pycache__`, `.venv`, pytest/mypy/ruff caches) at any depth. They stay in the workspace, visible and readable. `WORKSPACE_MAX_FILES` (the scan limit) 5000 → 20 000. | Without this, one `npm ci` would write tens of thousands of `workspace_files` rows, feed them to the search index, and fill the scan limit before the agent's own changes. |
| 2026-11-02 | **Package downloads, opt-in per command**: `terminal_run` takes `network: "none"` (default, as before) or `"packages"`. With `"packages"` the runner puts the container on the internal network `PACKAGES_NETWORK` (`moloko_packages`) and gives it `HTTP(S)_PROXY` / `npm_config_(https_)proxy` = the new compose service **`egress-packages`**. This is a separate proxy, not a second port on `egress`: a second listener in the same container would also be reachable from the browser network. It runs the same code (`app/sandbox/egress.py`) with an allow-list: only `CONNECT` to `SANDBOX_PACKAGE_HOSTS` (default `registry.npmjs.org,pypi.org,files.pythonhosted.org`; `*.domain` allowed for subdomains), port 443 only, plain HTTP refused, public addresses only (the SSRF check of the browser proxy). The ClientHello's SNI must equal the CONNECT host, and it is checked before any upstream connection, so a client cannot reach another site behind the same CDN address. Per-connection limit `PACKAGES_EGRESS_MAX_BYTES` 500 MB (npm keeps one connection for many tarballs; `@next/swc` alone is tens of MB), idle 20 s, 64 connections. It logs hosts and byte counts only. Checked on real Docker: `npm install` and `pip install --user` work; another site gets 403, DNS fails on that network, a direct connection is unreachable, and an SNI mismatch is cut off. | Owner request; spec 16 "controlled network access". |
| 2026-11-02 | **Such a call is `sensitive`** (plain `terminal_run` stays `write`): balanced and supervised agents ask first, the restricted level never runs it, and full access allows it. The approval lists the allowed hosts. A standing approval («больше не спрашивать») of a download is stored as `packages:<program>`. It also covers that program offline, but an offline approval of `npm` never covers downloads. The approval card and the notification say "with package downloads". | Reaching the internet is a step up from a local command, even when it is limited to the registries: install scripts of downloaded packages run in the sandbox. |
| 2026-11-02 | Every command gets `npm_config_cache=/workspace/.cache/npm`, `PYTHONUSERBASE=/workspace/.cache/python` and `XDG_CACHE_HOME=/workspace/.cache` (+ `SWC_NATIVE_BINDING_CACHE=/workspace/.cache/swc`). Without the last two, `next build` failed in the sandbox: `@swc/core`, loaded by next-intl's plugin, unpacks its native binary into `~/.cache`, and `/tmp` is a tmpfs Docker mounts `noexec`. That stays so, and the cache moves to the workspace. Downloaded packages and `pip install --user` survive the container (`/tmp` is a small tmpfs that counts against memory), and an offline command can use them. The `.cache` folder is untracked. Update checks, funding/audit calls and Next.js telemetry are off. Local `git commit` has a fixed identity (`moloko agent <agent@moloko.invalid>`). Publishing to GitHub only goes through the `github_*` tools, and no token ever enters a container. When an offline command fails with a name-resolution error, the output tells the model to retry with `network: "packages"`. | `npm ci` then `npm run build` must work as two separate commands. |
| 2026-11-02 | **`github_checkout`** (repo, ref?, folder? = the repository name, overwrite?): the **server** downloads the repository at a branch, tag or commit through GitHub's tarball endpoint with the owner's token. The redirect is followed only to `codeload.github.com`, without our token. That URL carries a short-lived token for private repositories, so it is never logged or shown. The download goes to a temporary folder next to the workspaces (`WORKSPACE_ROOT/.gh-*`, which no sandbox can see) and is then unpacked into the workspace folder by `app/workspaces/archive.py`. The first pass reads only headers and refuses the whole archive for an absolute path, `..`, a backslash or NUL, more than `GITHUB_CHECKOUT_MAX_FILES` (10 000) files, more than `GITHUB_CHECKOUT_MAX_BYTES` (300 MB) declared bytes (counted before any data is decompressed), or anything in the way on a target path (a symbolic link made by a sandbox command, a folder where a file goes). Symbolic/hard links, devices and FIFOs are never unpacked, only counted in the answer. Files are written with `O_NOFOLLOW`, mode 0644 (0755 if executable). The files are recorded like other file tools (except untracked folders). The answer gives the commit id (from the archive) and what to do next. **Category `write`**, like `fs_write`. It is `sensitive` when `overwrite` would replace files in a folder that already has some, like an `fs_move` that replaces a file. Without `overwrite`, a non-empty folder is refused. The folder must be inside the workspace and not its root. One call may take `GITHUB_TRANSFER_TIMEOUT_SECONDS` (300). For that, tools now say their own timeout (`BaseTool.timeout_for`), which replaces the runner's special case for the terminal. | Owner request: the coder agent read the repository file by file. The token stays on the server. |
| 2026-11-02 | **`github_commit_files`** (repo, branch, base?, message, folder? = the repository name, paths[], delete[]): many workspace files as **one commit** through the Git Data API. Steps: the branch head (missing → created from `base`, default the repository's default branch) → its tree → one tree request with `base_tree`. UTF-8 text files go inline as `content`, so GitHub makes the blobs itself and there is no request per file (GitHub's secondary limit is 80 content-creating requests a minute). Only binary files get a blob request each. Deletions are `sha: null`. Then the commit with that one parent → a new ref, or a **fast-forward-only** update of the existing one (`force: false`, so a branch that moved meanwhile is not overwritten). An unchanged tree creates no commit and no branch. The executable bit becomes mode 100755. The paths are relative to the folder and are the repository paths: no `..`, nothing in `.git`, regular files only, no symlink on the path, not both changed and deleted. Limits: `GITHUB_COMMIT_MAX_FILES` (300) and `GITHUB_COMMIT_MAX_BYTES` (20 MB in all). **Always `sensitive`** (it publishes): the approval lists the branch and every file (up to 18, then "… and N more"). A standing approval is per repository, like the other GitHub tools. The Programmer template gets both new tools and a sentence on the workflow (checkout → install once → lint/typecheck/tests/build → one commit on a new branch → pull request). | Owner request: the agent wrote and committed files one by one. |
| 2026-11-02 | **A refused GitHub write says what the token lacks** (`raise_for` in `app/integrations/github.py`). For a 403 on a write with a fine-grained token (`github_pat_…`): "the token can read this repository but may not change it. Give the fine-grained token "Contents: Read and write" (and "Pull requests: Read and write" for pull requests) in GitHub → Settings → Developer settings → Fine-grained tokens → this token → Repository permissions". On `/pulls` the wording leads with "Pull requests". A classic token is told about the `repo` scope. Workflow files get "Workflows: Read and write". Reads keep "not allowed to read". A rate limit, primary or secondary, says so. GitHub's own short message is appended. The token is never in the text: only its prefix is looked at. | The coder agent's commits failed with "not allowed to do this (check its permissions)", which did not say what to fix. |
| 2026-11-02 | **Texts** (ru + en, same keys). Approval cards and the Mac island: "Download me/app (default branch) into the folder app/", "…, replacing files" for overwrite, "Commit to repo@branch (files: N): message", "Run with package downloads: npm ci". The variant is chosen in one place, `opKey` in `approval-text.ts`. Notifications and pushes: «Скачать {repo} в рабочую папку», «Сохранить файлы в GitHub ({repo}, {branch})», «Выполнить {program} и скачать пакеты». Standing approvals: «запускать npm со скачиванием пакетов», «коммитить файлы в {repo}». The tool names and hints in Integrations, the GitHub card (it now says which token permissions are needed) and the sandbox card are updated too. | Owner: plain words, not code. |
| 2026-11-02 | **The Orchestrator merges only its own run's results.** It is one agent for every task, and its inbox held the results of all earlier runs (never marked read), so a new plan's answer could include parts of older tasks. Its inputs are now the messages of the current run only (`AgentMessage.run_id`). In the agent's steps the plan shows as «План: … — частей: N» (parts → agents) instead of the raw JSON reply, and the final answer is not repeated as a step. | Found by the full E2E run. |
| 2026-11-03 | **Browser tests inside the sandbox** (owner: «браузерные тесты внутри песочницы не запустить — надо добавить»). The command image (`moloko-sandbox:local`) now has Debian's headless Chromium with its system libraries and fonts (DejaVu, Noto incl. Cyrillic and emoji): Playwright tests run offline against the app started in the same command on localhost (Playwright `webServer`). Two ways: the project's own Playwright browser (`npx playwright install --only-shell chromium` once with network "packages" — `cdn.playwright.dev` and `playwright.download.prss.microsoft.com` added to `SANDBOX_PACKAGE_HOSTS`; kept in `/workspace/.cache/ms-playwright`), or the image's Chromium (`launchOptions.executablePath = $CHROMIUM_PATH`, no download). Verified in a container with the sandbox's limits and no network: a phone-size page test with click and full-page screenshot passes both ways; 3 parallel workers peak at 241 of 512 pids and 745 of 2048 MB. New settings `SANDBOX_SHM_MB` (256), `SANDBOX_TMP_MB` (256), `SANDBOX_NOFILE` (4096); `NO_PROXY=localhost,…` so a local test server is never reached through the package proxy. The image grows to about 1.4 GB. **Not possible:** moloko's own full-stack E2E (`e2e.sh`) inside the sandbox — it needs Docker (Postgres, backend, worker…), and the Docker socket would give the agent the whole server; the agent tests pages with mocked API calls (`page.route`) or a frontend-only server instead. | Owner request. |
| 2026-11-03 | **The task page is a chat with a right bar** (owner: «страница задачи как чат, где видны все действия агентов, их план, где они работают, главная цель, какие агенты работают — всё в правом баре, как у Claude Code»). Middle: the owner's request as a chat bubble, then the main agent's turn with its steps (thoughts, tools, the plan), then one turn per part of the Orchestrator's plan — the agent doing it, its steps (folded unless it is working) and its result — then pending approvals, the answer (with export) and errors; it sticks to the bottom while new steps arrive unless the owner scrolled up. Bottom: the chat input — «Написать агенту» and «Отменить задачу» while it works, «Продолжить с места остановки» when it stopped. Right bar (on phones behind «Детали»): goal (title and full description), state (status, progress, times, steps, tokens, attempt, schedule, waiting-for/asked-by), plan (summary and parts with status and agent), agents (main agent or Orchestrator, then each agent with all its parts / questions, live status), where they work (GitHub repositories and branches, sites, sandbox commands — from what they actually did — and the task folder's files), and the full event log (folded). The page uses the whole width like the chat pages. *Replaced on 2026-12-04 (#122): a task opens in the chat's own screen; the right bar became the chat's panel, without steps and log.* | Owner request. |
| 2026-11-03 | **The task chat has the chat's message box, in every state** (owner: «в пустое место надо добавить место, куда можно писать сообщения, точно такое же, как у обычного чата»). Same look and keys as the chat (Enter sends, Shift+Enter is a new line, voice, a round send button). While the agent works the text goes to it (read before its next step; «Отменить задачу» next to it; the Orchestrator itself takes no messages — write to the agent of a part). A failed / cancelled task: the text is the instruction and the agent continues from where it stopped («Начать заново» beside it; an empty box continues as before). **A completed task: the text is the owner's reply and the task goes on** — `POST /tasks/{id}/continue` now also accepts a completed task (a reply is required then; 409 otherwise): a new attempt from the saved conversation, told «The owner replied: …». An agent without a saved conversation (the Orchestrator, or one that never got going) gets the chat so far in its task text: its earlier answers fenced as `<previous_answer>` DATA and the owner's replies (`extra.follow_ups`, the last `TASK_FOLLOWUP_TURNS` (5), each answer cut to `TASK_FOLLOWUP_ANSWER_MAX_CHARS` (8000)). This also fixes continuing a failed Orchestrator task with an instruction (the instruction used to be lost). The new attempt's page shows the earlier turns above (each request and answer, steps on request), so a continued task reads as one chat. | Owner request. |

## Convenience questionnaire: no approvals, chat + tasks, one-line tasks (owner answers, 2026-11-03)

The owner answered a questionnaire on what makes moloko convenient (phone and laptop equally; tasks typed or spoken; first screen = the message box; pain points: too many taps, unclear what is happening, too many approvals, notifications). The items below follow those answers.

| Date | Decision | Why |
|---|---|---|
| 2026-11-03 | **«Полный доступ всем агентам»** (owner: approvals — «ничего не спрашивать», exceptions — «без исключений»). One switch in Settings → Agents: every persistent agent of the office gets full access (the existing per-agent full access, decision of 2026-11-02), and so does every agent added later — by hand, from a template, brought back from the archive, **and the agents the Orchestrator creates** (this changes the 2026-11-02 rule that they never get it, only while the switch is on). Stored as `users.full_access_all_since` (migration 0018_full_access_all). `GET/PUT /agents/full-access {enabled, password?}`: on needs the moloko password (same lockout as login; audited `agent.full_access_all_granted` with the number of agents, each agent also `agent.full_access_granted` `via: all`); off needs a confirmation, no password, and takes full access back from **every** agent, also ones given it one by one (`agent.full_access_revoked` reason `owner_all`, plus `agent.full_access_all_revoked`). Everything that still applies under full access stays (kill switch, budgets, limits, sandbox, egress, switched-off tools, per-agent «запретить» / «всегда спрашивать», audit). Actions already waiting for approval when it is turned on stay pending. | Owner's decision; the password and the instant off switch stay. |
| 2026-11-03 | **Notifications: only «needs you», «done» with a short result, «broke»** (owner: notify when my answer is needed, when the whole task is done — with a short result, not each part — and when something broke). Pushes and in-app notices (same rules, `app/push/dispatcher.py` ↔ `lib/notifications/rules.ts`): a finished top-level task says which task in the title («Готово: …» / «Сломалось: …») and who + the short result in the text (the start of the answer as one line, markdown and code removed, at most 200 chars; a failed one says why). **An answer that ends with a question** («Уточните, какой сайт?») is announced as «{agent} ждёт вашего ответа» with the question (same switch as «готово»). Budget warnings before the limit are no longer announced; a used-up budget (100 %, agents stop) is. Parts of a plan stay silent (unchanged). | Owner's choice in the questionnaire. |
| 2026-11-03 | **The sidebar is the owner's work, like Claude's** (owner: «чат + задачи сбоку»; first screen — the message box). Top: «Новое» (the message box, `/chat/new`) and «Поиск». Then one list of tasks and chats (`features/work`): **«Ждут вас»** — a task waiting for an approval (also one of its parts), whose answer ends with a question, or that broke (questions and failures for 3 days); **«В работе»**; **«Недавние»** — chats and finished tasks together, newest first (30, then «Все задачи»). Only top-level tasks; an attempt that was continued or started over is replaced by the newer one (`retry_of_id`); a task handed off from a chat is that chat (new `tasks.extra.conversation_id`, set when a run starts for a chat). Bottom: Офис, Расписания, Интеграции, Настройки. The «Чат», «Задачи», «Одобрения» and «Поиск» menu items are gone (approvals are in their task and in «Ждут вас»; the pages stay). Phones: a bottom bar «Работа» (opens the same list as a sheet, with the number waiting) · «Новое» (the cow) · «Офис»; `/chat` is the message box on every screen. The «Новая задача» dialog and the phone chat list are removed. | Owner's choice in the questionnaire. |
| 2026-11-03 | **A task in one line, the agent named in the text** (owner: «одна строка, @агент»). In the message box «@Имя задача» (or «Имя, задача» / «Имя: задача») becomes that agent's task and its page opens; the longest matching name wins; while «@…» is typed the matching agents are offered; «@Оркестратор» / «@Orchestrator» starts the Orchestrator (`/runs`, created on first use). Without a name the message goes to the chat. The title is the first line (60 characters). | Owner's choice. |
| 2026-11-03, rewritten 2026-12-10 | **The chat hands work to the agents by itself, visibly; no «Агентам» switch** (owner: «простой вопрос — быстрый ответ, работа сама становится задачей»; 2026-12-10: one way, not three, and the owner must see paid work start). The chat model is told (in its instructions) what the agents can do and answers exactly `[[agents]]` when the owner asks for such work to be done; that answer is never shown or kept: the message goes to the Orchestrator as a task linked to the chat (`hand_to_agents`; the agents' final answer comes back into the chat), the owner's message links to the run, the stream ends with `message.handed_off`. Under that message the web shows «Передаю агентам: <task title>» — a link to the task, its status and the task's own cancel while it runs. If the agents cannot take it (work stopped, budget) the answer fails with `handoff_failed` and a plain reason. The message's files go along. The composer's «Агентам» switch is gone; «@Агент …» stays (a specific agent), and so does «Передать агентам» under a long multi-step message the chat answered itself (`POST /chats/{id}/handoff`). `CHAT_AUTO_HANDOFF=false` leaves only those two; Telegram never hands off and tells the owner to use the web chat. | Owner's choice; one model call, no extra classifier. Three ways to start the same work confused the owner, and paid work must never start unseen. |
| 2026-11-03 | **Agent steps in plain words** (owner: «короткие шаги по-человечески: Прочитал 3 файла → Исправил форму → Тесты: 2 упали; команды и код — по нажатию»). Finished steps in the past tense («Записал файл …»), the running one in the present; a sandbox command is named by what it is for (`step-words.ts`: Тесты, Браузерные тесты, Сборка проекта, Установка пакетов, Проверка кода линтером, Проверка типов, Работа с git, Просмотр файлов, Скрипт, Команда X), and its result in words (tests: how many failed / passed, read from vitest / jest / pytest output; checks: «успешно» / «не получилось (код N)»); several finished reads of one kind in a row are one line («Прочитал 3 файла: a.ts, b.ts, c.ts»). The exact arguments, the command and the whole output stay one click away. | Owner's choice. |
| 2026-11-03 | **«Что получилось» under the answer** (owner: hard to find the answer, files, GitHub links, old tasks). From the task's (and its parts') tool calls: pull requests, commits (links from the GitHub tools' results), branches created, and the workspace files written (moved / deleted ones followed; the last 12), each opening in place (`FileView`, also used by the file browser). Old tasks: the work list and «Все задачи». | Owner's choice. |
| 2026-11-03 | **A task queue, and the Orchestrator runs several plans at once** (owner: «надо добавить очередь задач или так, чтоб оркестратор мог делать сразу несколько задач и управлять много агентами сразу»). (1) A task started for a busy agent is no longer refused (`409 agent_busy`): it stays `created` with the reason `waiting_for_agent` («В очереди») and starts by itself when the agent is free — oldest first, higher priority first, one per agent per pass (`app/agents/waiting.py`; passes after every run step, every 30 s in the worker sweep, and right after a cancel / stop). `StartedRun.run` is null meanwhile; a chat hand-off in line links its message to the run once it starts; a continued attempt keeps its saved conversation (`extra.continuation`, applied when the run is created). (2) **The Orchestrator is free while the agents do the parts of its plan** (the plan stays `waiting`, the Orchestrator goes idle), so it plans the next task meanwhile; agents shared by several plans take their parts in turn (as before). When all parts are done and the Orchestrator is free it merges at once; when it is busy the plan waits (`parts_done`) and is merged before any new task. At most `ORCHESTRATOR_MAX_TASKS_AT_ONCE` (5) plans at a time — more wait in line. Parts report to whichever plan they belong to (any run of that Orchestrator). Schedules keep their own busy wait. | Owner request. |
| 2026-11-03 | **A clean look; pixel art only where it is art** (owner: «сайт слишком пиксельный — лишняя боль для глаз; сделать минималистичнее»; chose «чисто, пиксели только в офисе», graphite dark theme, animal faces for agents, skeletons + milk). The interface uses the **device's system font** (SF Pro, Segoe UI, Roboto) at normal sizes with smoothing; **thin line icons** (lucide-react 1.66.0 again, behind `components/icons.tsx`); hairline frames and soft corners (`pixel-frame` is a 1 px ring; radii and the glass shell: see "Glass, like iOS" 2026-12-19). Palette: white by day, **graphite** at night (#141414 / #1c1c1e, milk #f2e6c9 for the main buttons), AA contrast kept. The pixel office (its captions stay in Ark Pixel), the cow and the logo stay pixel art. **Every agent has its own face**: an animal with an accessory and an expression, drawn in code; no two agents of the office share one, the oldest choose first so a face never changes when agents are added; the Orchestrator is the cow with a crown. Faces in the work list (the state in its corner), the task chat, the task's agents, the office list and roster, the agent's card and page, and the «@» suggestions. **Loading**: shimmering placeholders for lists, chats and page parts (`Skeleton`), a glass filling with milk while the app starts. | Owner request. |
| 2026-11-03 | **moloko always reads the memory about the owner, and uses it quietly** (owner: «молоко всегда читает память, но об этом не обязательно говорит; если спрошу — тогда ответит»). The chat now gets every shared fact about the owner (`user` memories, pinned first, then the newest) as fenced DATA that opens the message being answered (never the system prompt) within `MEMORY_CONTEXT_MAX_CHARS` (`build_owner_context`, `CHAT_PINNED_MEMORY=true`); before, it only saw what recall happened to find. The memory header (chat and agents) says to use it quietly — not to mention, list or quote it, or say it remembers, unless the owner asks what it knows. `python -m app.cli remember --username … --title …` (text on stdin) saves a pinned shared entry; the same title updates it (a new revision). Two entries were saved for the owner: «Про владельца» (form of address, language, devices, how they like to work, notifications, taste) and «Проект moloko» (stack, branch, docs to read, checks, code rules) — nothing secret (no e-mail, addresses, keys or passwords: prompts go to the AI providers). | Owner request. |
| 2026-11-03 | **Styles on top of light / dark** (owner: «разные стили, а не только темы — неон, ч/б и т. п.»): Обычный, Неон (pink and teal, a soft glow in the dark), Чёрно-белый (greys only; pictures, faces and the office in greyscale too), Молочный (cream, coffee, caramel), Океан (blue and sea green) — each with a light and a dark palette (AA text contrast). Per device in localStorage, applied as `<html data-style>` by the inline script before the first paint (no flash). Picker with swatches in Settings → Appearance and in the phone's «Работа» sheet. | Owner request. |
| 2026-11-03 | **iPhone pass**: fields are 16 px on touch screens (iOS zooms the page into smaller ones on focus); the task page's title takes two lines instead of a few letters, the milk bottles and the «Детали» word only where there is room; the task box's long hint only on wider screens; filters as pills; the bottom bar's cow in a rounded tile; a smaller chat title. The example questions under the chat's message box are gone (owner request). | Owner request («поработать над фронтендом для моего айфона»). |
| 2026-11-03 | **Settings like the iPhone's** (owner: the jump bar over one long page was pointless, the scroll awkward). `/settings` is a short list — ИИ-модели, Память и профиль (since 2026-12-05), Уведомления, Агенты, Интеграции, Оформление, Система и данные, then Расходы and Журнал аудита — each row with an icon and a one-line hint; every section is its own page `/settings/<section>` with «← Настройки». Old links `/settings#ai`, `#memory`, … open the right page. | Owner request. |
| 2026-11-03 | **The owner's full profile in memory** (owner pasted a long personal profile: «надо добавить эти данные в запись памяти»). Split by topic so the prompt stays small (the profile itself asks to save tokens): pinned — «Про владельца» (who, languages, how to answer, how to work, privacy, moloko habits) and «Проект moloko» (now also: shvluup is this project's earlier name — the profile treated them as two projects, the repo says they are one; and the clean style chosen on 2026-11-03 replaces «pixel-based»); not pinned (in the prompt while there is room, recalled when relevant) — «Цели и учёба», «Навыки и устройства», «Проект SAÑLAQ», «Проект MUNAI», «Проект InsightU», «Хакатоны и бизнес», «Вкусы и интересы». Left out: computer host and user names and a home folder path (no use to the agents; prompts go to the AI providers), an old resale discussion. `app.cli remember --unpinned`. | Owner request. |
| 2026-11-03 | **It visibly works** (owner: show that the chat or an agent thinks, searches, reasons — that it has not frozen). `Thinking` (`components/ui/thinking.tsx`): three hopping dots, a light running over the words, the seconds after 5 s. Chat: before the first word «Думает → Размышляет → Обдумывает ответ → Всё ещё думает» (by the time waited), while it writes «Пишет»; a hand-off shows «Агенты работают над этим» alive with its seconds. Agent steps: the step running now has the running light on its words («Ищет в интернете…»), between steps «Думает над следующим шагом» with the seconds since the last event. Work list: a soft breathing ring around a working agent's face. All still under «reduce motion». The grey chat title line at the top of a chat is gone (the name is in the work list; kept for screen readers). | Owner request. |
| 2026-11-03 | **The second profile merged into memory** (owner: «добавь в память и отфильтруй то, что уже добавили»). Only what was new, by topic: «Про владельца» (full name Нұрдәулет Мейірбек Мақсатұлы, the moloko address unchanged; NIS science-and-maths stream; documents and presentations expected finished), «Проект moloko» (his own description of shvluup confirms it is moloko; outdated parts named), «Проект SAÑLAQ» rewritten (modes, seasons, portrait touch, assets status, MCP servers), new «SAÑLAQ — бизнес, команда и конкурсы», «Другие проекты» (Atilla, Decentrathon 5.0 / 6.0, BagdarAI, AI Study Planner, GreenPulse) and «Учёба — текущие и прошлые работы»; «Навыки и устройства», «Хакатоны и бизнес», «Вкусы и интересы» extended. | Owner request. |
| 2026-11-03 | **The task chat on the iPhone no longer scrolls past its end** (owner: «чат задач скроллится и внизу ничего нет — очень критично»): the full-height pages (task chat, chat) now subtract the iPhone's home-indicator inset (`env(safe-area-inset-bottom)`, ~34 px) — the bottom bar pads itself with it, so the page was that much taller than the screen and the document scrolled instead of the chat. | Owner request (critical). |
| 2026-11-03 | **A milk bottle and a percent instead of status words in the task chat** (owner): the task's header and every agent's turn show how far it got. Agents' progress was 0 until done; it is now an estimate from the run's steps (`step_progress`: half full after `TASK_PROGRESS_HALF_STEPS` (4) steps, never above 95 before the end, never goes down); a plan's progress stays the share of finished parts. | Owner request. |
| 2026-11-03 | **Agents report briefly between actions** (owner: «между действиями агенты должны говорить небольшие вердикты / отчёты»): their instructions ask for one or two short sentences before each tool call — what they did or found and what they do next, in the owner's language; the task chat shows these lines in full (a long one folds). | Owner request. |
| 2026-11-03 | **Write while it answers: a line of messages in the chat** (owner: «чтоб я мог писать ещё несколько сообщений в чат или в чат задачи — для этого нужна очередь»). A message sent while moloko is still writing an answer is saved with the status `queued` (no answer yet, `assistant_message: null` in `message.created`) and answered right after — also after a stop or a hand-off to the agents, in the order sent, and after a restart of the API or the worker (`ChatStreamManager.recover_after_restart`). The answer is placed right after its question (1 µs later), and streams like one started on another device. The web box stays usable during an answer (assistant-ui's queue adapter: every send goes to the server, which keeps the line); Send shows up next to Stop once something is typed; a waiting message says «В очереди — отвечу следом». | Owner request. |
| 2026-11-03 | **Write to a task at any time before it ends** (same request). A task still in line keeps the notes (`extra.pending_inbox`) and its agent reads them before its first step. A note to an Orchestrator's task goes to every unfinished part (running or in line) and to the Orchestrator itself, which reads it when it plans and when it merges (it was refused before: «write to the agent doing the step»). The owner's notes show in the task chat as whole bubbles on the right. | Owner request. |
| 2026-11-03 | **Files and voice messages in the task chat** (same request). `POST /tasks/{id}/files` streams one file into the task's workspace `inbox/` (the name made safe, never over another file: `photo-2.png`; the same size limit as chat attachments; audited as `task.file_received`; refused for a finished part — a finished task takes files for the reply that continues it in the same folder); in a git workspace `/inbox/` goes to `.git/info/exclude` so it is never committed. The message sent next names the files («Файлы в рабочей папке задачи: …»). **Voice messages** (chat and task chat): the recording strip has «Отправить голосовое» next to «Готово» — the speech is turned into text and sent at once with the recording (a chat attachment / a file in the task's `inbox/`); «Готово» still puts the text into the box to edit. | Owner request. |
| 2026-11-03 | **Every agent is an exotic animal** (owner: «агенты — животные по своим иконкам; список животных при создании; оркестратор выбирает на рандом; экзотические, необычные виды — не просто тигр, а амурский тигр»). `agents.animal` (migration `0019_agent_animal`, existing agents get one: oldest first, the least used species, chosen from the agent's id): 20 species in `app/agents/looks.py` — амурский тигр, снежный барс, манул, фенек, малая панда, капибара, аксолотль, квокка, окапи, долгопят, кошачий лемур, чепрачный тапир, калан, атлантический тупик, трёхпалый ленивец, утконос, обыкновенная сипуха, сайгак, мандрил, императорский тамарин. The owner picks one when creating or editing an agent, or leaves it to chance (the office's least used species, random among ties); agents the Orchestrator creates always get one at random. The Orchestrator itself stays the moloko cow (no animal). | Owner request. |
| 2026-11-03 | **The office: animals at their places, walking freely** (owner: «агенты не должны входить каждый раз в офис, а сразу быть на своих местах; спокойно ходить, а не по определённой дороге; быть животными по своим иконкам»). Characters appear at their place (desk, lounge, the cow on its pasture) instead of walking in from the door; each is drawn as its own species (`engine/animals.ts`, the same animal as its face; a new sheet when the owner changes it). A free agent (idle) strolls now and then to a random free spot of the office, looks around, perhaps walks on, and comes back; any task brings it straight to its desk (this replaces the 2026-11-02 rule «between tasks it rests at its desk»). Walks cut straight across open floor (A* path straightened where the body's width is clear), not in grid right angles. | Owner request. |
| 2026-11-03 | **Free models from the freellmapi list, inside moloko** (owner: «использовать все модели из tashfeenahmed/freellmapi — сделать его частью нашего проекта, там много моделей и провайдеров»). freellmapi (MIT, last commit 2026-11-02) is a separate Node app with its own SQLite store of keys, a model catalog pulled from freellmapi.co (a paid live tier) and ~50 platforms. Taken as a **REFERENCE**, not run: its list of platforms, their OpenAI-compatible addresses and its terms-of-service review. Running it would break our invariants (keys and state outside PostgreSQL, a phone-home catalog) and add a second gateway. Instead `app/providers/free_catalog.py`: 12 presets of **official free tiers** — Google Gemini, Groq, Cerebras, Mistral, OpenRouter (only «:free» models), GitHub Models, NVIDIA NIM, Hugging Face, SambaNova, Zhipu GLM (Flash), Ollama Cloud, Cloudflare Workers AI. Each is an ordinary `openai` provider with that address and the owner's own key (spec 13.5); a sync imports only the platform's free chat models (no embeddings, speech, images; Gemini's `models/` prefix dropped; GitHub's and Zhipu's known models when they list none). Settings → ИИ-модели → «Бесплатные модели»: a link to get the key, a field to paste it. ⚠ **Left out, owner may decide otherwise:** Cohere (its terms forbid personal use) and freellmapi's ~35 small resale gateways (api.airforce, ElectronHub, …) — unknown companies would receive the owner's prompts and memory. | Owner request; spec 13.5. |
| 2026-12-03 | **GitHub Models and Ollama Cloud removed from the free presets** (owner: «да почисти GitHub Models и Ollama»). GitHub retired GitHub Models on 2026-07-30 (github.blog changelog), so the preset only produced errors. Ollama Cloud moved to per-token billing on 2026-08-31 and its free plan appears gone since late October 2026; because every address in `free_catalog.py` is treated as free, an Ollama Cloud key would have slipped past `ALLOW_PAID_API_KEYS=false` and its cost would show as zero. Now 10 presets. Prod had neither configured. Local Ollama (a model on this network) is unaffected: private addresses still count as free. | Owner request; research ~/moloko-night/research/deepseek.md. |
| 2026-11-03 | **A senior Orchestrator picks the model for each part** (owner: «улучшить оркестратора до уровня сеньора, чтоб сам выбирал самый подходящий модель для задачи; дать ему статы всех моделей и по несколько сфер, где каждая лучшая»). `app/providers/model_profiles.py`: ~50 model families (GPT-5, GPT-OSS, Gemini, Claude, DeepSeek, Kimi, Qwen, GLM, MiniMax, Llama, Mistral …) each with a tier, a speed, a context size and the 2–3 areas it is best at (code, agentic, reasoning, math, russian, writing, research, long_context, vision, fast) — tiers after freellmapi's ranks and public benchmarks of mid-2026, matched by model id so any provider's model gets its family. The planning prompt lists the owner's enabled models (strongest first, at most `ORCHESTRATOR_MAX_MODELS_LISTED` = 40) with these lines, asks it to act as a senior lead and to set `"model"` on a part (or a new agent) when a model clearly fits it better — code to a code model, long files to a long-context one, simple parts to a fast one, keeping the strong free ones for hard parts. Only the owner's own models can be named (an unknown name is dropped with a warning); the part's task keeps `extra.model_config_id` and runs on it while that model is enabled, else on its agent's model. This replaces the 2026-11-02 rule «a plan can never pick a model». The list is always current (built at planning time), so it is not stored as a memory entry. | Owner request. |
| 2026-11-04 | **Auto-deploy after every push** (owner: «добавить автодеплой на сервер после каждого пуша на репо»). The server pulls, nothing pushes to it: access stays Tailscale-only (no SSH key or Tailscale key in GitHub). `infrastructure/scripts/autodeploy.sh` runs from the moloko user's cron every 2 minutes (cronie is active; no sudo, no systemd linger): `git fetch`; a new `origin/main` waits until all its GitHub check runs are completed (public repo — the API needs no token; asked only while a commit waits); any failed check → skipped for good; all green → fast-forward to exactly that commit and `deploy.sh` with `NO_PULL=1` (its backup and health checks), so a commit pushed meanwhile is never deployed unchecked. Since 2026-12-10 (a DNS blip during a Wi-Fi switch failed a deploy and left new code with old containers): the target is compared with the last *deployed* commit (state file), not HEAD; a failed deploy is retried ≥10 min apart, 3 real failures or 10 runs in all, network failures not counted; no DNS for github.com / registry-1.docker.io → the run exits, logged once per outage. One run at a time (`flock`); logs in `~/autodeploy.log` and `~/deploy-auto-<sha>-<try>.log`. The manual E2E workflow is not part of the gate. | Owner request. |
| 2026-11-04 | **A model the Orchestrator picks must answer as a chat model** (owner's task failed: «Ни одна из частей задачи не выполнилась», `subtasks_failed`). Its parts ran on `gpt-5.2-codex` and `gpt-5-search-api` — imported with all 134 models of the owner's OpenAI account, but OpenAI serves them only through the Responses API / as a search model, so every part got `model_not_found`. Now (1) plans are offered only chat-capable models (`model_profiles.chat_capable`: no speech, pictures, search, embeddings, moderation, completions-only; on api.openai.com itself no `codex` / `-pro` models); (2) when a picked model still refuses a part (`model_not_found` / `bad_request`), the part goes on with its agent's own model, the pick is dropped from the task, and the model is marked `params.not_for_plans` so plans no longer offer it. | Owner's bug report. |
| 2026-11-04 | **Codex with the ChatGPT sign-in for coding** (owner: «надо использовать Вариант 2 — Codex с входом через ChatGPT, чтоб я мог использовать модели для кодинга»). Spec 13.5 / open question 26.1 — subscription access — decided by the owner, after checking OpenAI's current docs (developers.openai.com → learn.chatgpt.com, 2026-11-04): ChatGPT sign-in for `codex exec` is an officially documented workflow «for enterprise and other trusted private automation» on «trusted private infrastructure» (the owner's Tailscale-only server is that); API keys stay OpenAI's recommendation; `auth.json` is a credential; one sign-in must not serve concurrent jobs or several machines. What we built: service `codex` (`infrastructure/docker/codex.Dockerfile`: the openai/codex release binary 0.166.0, Apache-2.0, SHA-256 pinned for amd64/arm64, plus Python, Node.js 22, git; `apps/api/app/codex_service/server.py`, standard library only) — reached only by backend and worker over its own internal network `codex-rpc` with `CODEX_SERVICE_TOKEN`, out to the internet only through the `egress-cli` proxy (2026-12-14, below); no docker socket, no database, mounts only the workspaces and its `codex-home` (the sign-in; not backed up). The owner signs in inside the container (`codex login --device-auth`); moloko never sees the credentials. One run at a time. Provider kind `codex` (no API key): its models come from `codex debug models`; they do agents' tasks only (a chat request is refused; the chat's pickers hide them). An agent whose model — its own or the Orchestrator's pick for a part — is a Codex model has its task done by `codex exec --json` in the task's workspace (`runtimes/codex_run.py`): our role, memory (fenced as data) and address go first in its prompt; its commands, file changes and searches show as `agent.codex_step` in the task's chat, its messages as the agent's notes; usage goes to the ledger (no price); its thread is kept (`run.state.codex_thread_id`) and the owner's notes continue it; a plan limit is reported as `provider_rate_limited`. Codex acts with its own tools inside its container (the isolation boundary, like the sandbox) — not through `app/tools/runner.py`, which is the deliberate exception to that rule for this runtime; its actions are records, not tool calls. Codex's own sandbox is off (`--dangerously-bypass-approvals-and-sandbox`): bubblewrap cannot nest in the container, and every agent has full access by the owner's decision. | Owner's decision; spec 13.5 checked. |
| 2026-11-05 | **Codex models answer in the chat too; a text-only model gets the chat without its pictures** (owner: «Провайдер отклонил запрос… кодекс модели не работают»). The owner had made `gpt-6-sol` (Codex) the default model, and the chat refused Codex models (they were for agents' tasks only). Now a chat answer with a Codex model runs `codex exec` in a scratch folder `.codex-chat` of the workspaces volume: the conversation goes as one prompt (Codex keeps no chat history between calls), Codex's messages stream back as they come (whole messages, not tokens), its usage is counted; moloko's chat tools are not passed (Codex has its own); it waits at most 90 s for an agent's Codex run to finish (one run at a time), else «busy». Codex models are shown in the chat's pickers again. Separately, a free model that takes text only (Groq's GPT-OSS answered 400 «messages[1].content must be a string» to a picture) now gets the same request once more with the pictures replaced by a note, instead of failing. | Owner's bug report. |
| 2026-11-05 | **Codex's commands work, and Codex acts on GitHub as the owner** (a Codex agent wrote: «инструмент не запустился: codex-code-mode-host: No such file or directory»; owner: «молоко надо дать разрешение в мой GitHub-аккаунт, чтоб он мог использовать его смело от моего имени»). (1) Codex 0.166 runs its commands through a helper `codex-code-mode-host`, looked up next to its own binary — now installed from the same release (SHA-256 pinned per architecture), plus `gh` (GitHub CLI, Debian package) and `openssh-client` in the image. (2) Codex reaches the owner's GitHub the way Claude Code tasks do (2026-12-10, «Private repositories for Claude Code tasks»): no GitHub token ever goes to the codex service; an agent's task gets git through moloko's proxy with a short-lived task key and moloko's GitHub tools over MCP, a chat answer the chat's GitHub reads over MCP. Until 2026-12-10 the service kept the owner's permanent token (`codex-home/moloko-github.json`, removed at its start since) and gave every run `GH_TOKEN` and a credential helper — with `danger-full-access` that let Codex push anywhere and create or delete repositories past the allow-list and the approvals. | Owner's request; the token part replaced for safety. |

## Sprint 9 — Costs under control (owner request, 2026-11-30)

The owner's Anthropic bill for 2026-11-02…03 was ~$140 while Settings → Costs showed nothing.
Found in the ledger: all 189 models had no price, so every `usage_records.cost_usd` was NULL and
the monthly limit could never trigger; `claude-opus-5-5` alone took 382 calls with 24.7M input
tokens (~65k per call), none of them using the prompt cache.

- **Built-in price list** `apps/api/app/providers/prices.json` (Anthropic first-party list
  prices, checked 2026-11-30); `PRICE_CATALOG_PATH` replaces it. Order: owner price → list →
  free (Codex sign-in, local STT, the offline mock, the free platforms of `free_catalog`) →
  unknown. Chat models: Anthropic and OpenAI are listed (each one's own pricing page; OpenAI at
  its Standard tier and short-context rate, and dated snapshots stay unpriced since some cost
  more than their alias); other paid providers keep owner-entered prices. OpenAI embedding and
  speech models are listed too (2026-12): they have no model row to enter a price on, and
  the search index embeds every 30 s, so unpriced they slipped past the limit. They pass
  the same budget check as chat; speech output is priced per character (no tokens reported).
- **Prompt caching** for Anthropic: top-level `cache_control: {type: "ephemeral"}` on every
  Messages request (`ANTHROPIC_PROMPT_CACHE`, default on). Agent loops re-send the same tools +
  system + earlier steps; cached reads cost 0.05–0.1× input.
- **Cache tokens counted**: `Usage.cache_write_tokens` / `cache_read_tokens`, new ledger
  columns (migration 0020), priced apart (writes 1.25× input unless listed, reads as listed or
  0.1×).
- **Unpriced guard**: with "stop at the limit" on, a model with no known price is refused
  before the call (`model_unpriced`), because its calls would never count against the limit.
- **Safe default (2026-12)**: until the owner saves a budget, the limit is
  `DEFAULT_MONTHLY_LIMIT_USD` ($10) with "stop at the limit" on; Settings → Costs says so when a
  paid key is on. A saved budget is never changed by it.
- **`python -m app.cli reprice-usage [--dry-run]`** fills in `cost_usd` for old rows from the
  list. ⚠ Owner: run it once on the server after deploying, then set a monthly limit with
  "stop at the limit" in Settings → Costs.

## Sprint 11 — Memory v2: facts learned from chats, valid in time (2026-11-30)

- **Source = the owner's own message only** (plus the assistant's previous reply, for context,
  marked as such). Tool output, web pages, files and agents' text are never a source, so a
  planted instruction cannot become a fact. All inputs fenced as untrusted data, fence tags
  neutralised (`app/memory/learn.py`).
- **One call per answered message**, in the background after the answer (never while the owner
  waits), one run per chat at a time; messages shorter than `MEMORY_LEARN_MIN_CHARS` skipped;
  budget and the unpriced guard apply; ledger `source = "memory"`. Model:
  `MEMORY_LEARN_MODEL` → `CHAT_SUMMARY_MODEL` → the chat's model.
- **Operations** add / update / close (mem0 idea, our own code). The model sees known facts by
  number (1…N), never ids; at most `MEMORY_LEARN_MAX_FACTS` changes; a fact changed meanwhile by
  the owner is skipped; if the list shifted, only adds are applied.
- **Time validity** (Graphiti idea): `valid_from`, `valid_to`, `superseded_by`. Update = close
  the old row + new row; close = `valid_to`. Nothing learned is ever hard-deleted by the model.
  Prompts, owner context and search use current rows only.
- **Undo** (`POST /memories/{id}/undo`): a learned fact is deleted and the replaced one is current
  again; a closed fact is current again.
- **Switches**: `MEMORY_LEARN_ENABLED` (server), Settings → Memory (`system_settings`
  key `memory_learning`), per chat (`conversations.learn_memory`, the ✨ button next to the model
  picker). Default on. Tests default it off (`tests/conftest.py`) so other tests' call counts
  stay exact.

## Sprint 12 — The owner's profile (2026-11-30)

- **Five fixed blocks** (`about`, `goals`, `projects`, `skills`, `help_style`), each at most
  `PROFILE_BLOCK_MAX_CHARS`, in a new table (`profile_blocks` + revisions) rather than a new
  memory type: blocks are always-in-prompt and edited in place, facts are many and dated.
- **In prompts first**, fenced as untrusted data: the chat's owner context (even with
  `CHAT_PINNED_MEMORY` off) and every agent whose memory includes shared facts; counted in the
  agent's memory budget, dropped whole if it does not fit.
- **Writers**: the owner (Settings → Agents → Your profile; may write a locked block), agents via
  `profile_update` (`write` category, so supervised agents ask; subagents never; locked blocks
  refused), and moloko: an hourly worker job rewrites unlocked blocks from current facts when facts
  changed and `PROFILE_CONSOLIDATE_HOURS` passed (default 24), skipped when learning is off for
  the owner. Model: `MEMORY_LEARN_MODEL` → `CHAT_SUMMARY_MODEL` → the owner's default; ledger
  `memory`; budget guard applies. "Update from my facts now" runs it on demand.
- Every change is a revision; any version can be restored.
- The web messages namespace is `ownerProfile` (`profile` already holds the account's form of
  address).

## Sprint 13 — Roles for chats (2026-11-30)

- **Five built-in roles** (2026-12-03: teacher and coach removed, migration 0031; friend — the default, mentor, teacher, coach, code reviewer; texts in
  `app/personas/builtin.py`, airi "soul card" idea) plus the owner's own. Built-ins are created per
  owner on first read, can be edited, and "reset" restores our text; they cannot be deleted.
- **A role is the owner's instruction**, so it goes into the instruction part of the chat prompt,
  first, under a header that says it never lowers safety rules. Memory and profile stay fenced
  data after it.
- **Suggesting a switch**: the prompt lists the other roles and allows one short suggestion at
  the end of an answer, at most once per topic. No automatic switching.
- **Per chat**: `conversations.persona_id`; new chats get the default role
  (`CHAT_DEFAULT_PERSONA`, on; tests default it off so other prompt checks stay exact). The picker
  sits next to the model picker.
- Agents keep their own system prompts: roles are for chats only for now.

## Sprint 14 — moloko writes first (2026-11-30)

- **Off by default** (`system_settings.outreach.enabled`): every check is a paid model call.
  **Changed 2026-12-03 (owner):** on by default, with the morning digest, because moloko should
  write first without being asked; silence stays the default answer of each check.
  `OUTREACH_ENABLED` is the server switch; `OUTREACH_MODEL` → `CHAT_SUMMARY_MODEL` → default model.
- **Heartbeat** (worker, every minute decides if due): `interval_minutes`, quiet hours in the
  owner's time zone, `daily_cap`, "don't write today" (`pause_until`). The model gets the profile,
  current facts with dates, top-level tasks finished since the last check, pending approvals and
  moloko's own last 5 messages (so it does not repeat), all fenced; it answers JSON
  `{"send": false}` or a message. Anything else = silence. The default role's text sets the voice.
- **Morning digest** once a day at `digest_time`; skipped for the day if more than 3 h late
  (server was off); not counted in the cap.
- **Delivery**: an assistant message in the owner's "moloko" chat (created on demand, id in
  `outreach_state`), `chat.message_completed` + `moloko.reached_out` events → in-app toast and Web
  Push (new kind `moloko`, on by default per device), and Telegram when chosen (linking the chat
  switches it on; the owner can switch it off).
- **Telegram** (official Bot API, the owner's own bot): token checked with `getMe`, encrypted in
  `integrations` (kind `telegram`). The chat is linked by sending `/start <6-digit code>` shown in
  Settings; only that chat is served, others are ignored. Polling `getUpdates` every 10 s from the
  worker (no public webhook needed behind Tailscale). A Telegram message is a web chat message:
  `ChatService.send` in the worker (its own `ChatStreamManager`), so the row lock, prompt, tools,
  failure messages, summary and learning are the web's. While the web is answering that chat the
  update is left in Telegram and taken on a later poll; never two answers on two histories.
  Voice is transcribed like web voice input; photos are not read (the worker does not mount
  chat files) and the bot says so. Telegram allows one `getUpdates` reader per token: repeated
  409s mean another program reads the bot, and Settings says so (only a new token stops it).
- Ledger: checks and digests as `outreach`, Telegram answers as `chat`.

## Sprint 15 — Voice both ways (2026-12-01)

- **Speech output chain**: local Kokoro (`tts` service, optional compose profile `tts`, internal
  network, image pinned by digest) for its languages → the owner's OpenAI provider
  (`TTS_PROVIDER_MODEL`, the role's `voice`, the role's one-line summary as speaking manner) →
  409 `tts_unavailable` and the app speaks with the device's Web Speech voice. Kokoro v1 has no
  Russian, so Russian always goes to the provider or the device. Markdown and code blocks are not
  read; at most `TTS_MAX_CHARS`.
- **Language guess** by script (Cyrillic/kana/Han/else English) on both sides; enough to pick an
  engine and the device voice.
- **Voice conversation**: an answer to a message sent by voice is read aloud automatically
  (per-device switch in Settings → AI, on by default). Hands-free listening with voice activity
  detection and interruption (pipecat ideas) is left for later: it needs a streaming audio path.
- **Roles have a voice** (`personas.voice`, migration 0024): friend coral, mentor onyx, teacher
  sage, coach nova, reviewer ash.
- **Compose env gap fixed**: the backend's environment is an explicit list (`x-backend-env`); the
  settings added in Sprints 9–14 were missing there, so `.env` values for them never reached the
  containers (defaults applied). All of them are passed now.
- Provider speech is listed in Costs as `voice` with unknown cost (like transcription).

## Sprint 16 — Teacher mode (2026-12-01)

> **Moved out (owner decision, 2026-12-02):** learning became a separate product,
> [moloko learn](https://github.com/mmeirbek/moloko-learn). moloko dropped the topics, cards, the `/learning` API, the `/learn`
> page, the `<learning>` blocks in the chat prompt and the digest, `TEACHER_*` settings and `fsrs`
> (migration 0030 drops the tables). The *teacher* role stayed until 2026-12-03 (removed with the coach, migration 0031). The notes below are history.

- **Topics come from the same learning call** as facts (Sprint 11): its JSON may carry `topics`
  (at most `TEACHER_MAX_TOPICS_PER_MESSAGE`), so noticing what the owner learns or got wrong adds
  no extra call. Source is still only the owner's own message. New topics (case-insensitive
  dedupe among active ones) get 2–4 cards from one more cheap call. Needs memory learning on.
- **FSRS** via `fsrs` (py-fsrs 6.3.4, MIT, USE as planned): card state as JSON, `due` indexed,
  `TEACHER_DESIRED_RETENTION` (0.9). Ratings Again/Hard/Good/Easy; Again counts a lapse.
- **moloko writes about it**: the heartbeat and digest get a `<learning>` block (due cards, topics
  this week, reviews in 7 days); a short review nudge at most once a day; the digest says what was
  learned.
- **Learning page** (`/learn`, in the sidebar sections): today's review (question → answer →
  rating), topics (✨ = noticed in a chat), add/archive/delete, the switch.
- Not in this sprint: quizzes inside Telegram (the review page works on the phone), mining
  agents' failed tests and review comments for topics.

## Sprint 17 — moloko inside the IDE (2026-12-01)

- **Bridge as a local stdio MCP server** (`apps/mcp/moloko_mcp.py`, `mcp` 2.x `MCPServer`, run with
  `uv run --script`) that calls a small token-authenticated REST API (`/api/v1/ide/*`), rather than
  serving MCP over HTTP from the backend: the app's auth is cookie-based, stdio works in every MCP
  client, and the server side stays plain FastAPI with the usual tests.
- **Tools**: context (profile, facts, skills), search (the existing semantic/keyword search),
  remember (owner fact or project note, `created_by = "ide"`), ask (chat instructions + owner
  context + recall, one answer), hand off (an Orchestrator task), recent tasks.
- **Session log** (claude-mem idea): a Claude Code `SessionEnd` hook sends the last 20 000
  characters of user/assistant text (no tool output); a cheap model writes a ≤8-line note into
  the project's memory (`MEMORY_LEARN_MODEL` chain).
- **Skills** in the SKILL.md shape (agentskills.io): front matter `name`/`description` + body;
  same name re-import updates. Agents get `skill_list` / `skill_read` (`read` tools). "Save as a
  skill" on a finished task drafts a SKILL.md (Hermes idea) that the owner reviews before saving.
- **Built-in skills** (2026-12-04, #129) are files in `apps/api/app/ide/builtin_skills/`, copied
  into the owner's `skills` table (`source="builtin"`, `source_ref="moloko:<hash>"`) whenever skills
  are read, so every reader (settings, tools, IDE, the video script writer) works unchanged. A new
  release replaces a `builtin` row's text; an owner's edit turns it `manual` and it stays theirs.
  Deleting a built-in is refused (it would come back on the next read); switching it off is kept.
- **Agent CLIs and skills** (#129): Codex and Claude Code cannot call moloko's tools, so for an
  agent allowed `skill_read` the enabled skills are written to `.moloko/skills/<name>.md` in the
  task's workspace (git-excluded like the inbox) and listed with their paths in the CLI prompt.
  Not `.claude/skills`: the service runs Claude Code with `--setting-sources user`, and Codex
  looks elsewhere; a plain file path works for both.
- Not in this sprint: automatic skill proposals without the owner clicking, MCP over HTTP.

## Sprint 18 — Spec-first coding tasks (2026-12-01)

- **The plan carries the spec** (`Plan.spec`: goal, ≥1 acceptance criterion, out of scope, risks;
  spec-kit / OpenSpec ideas). The planner writes it only for tasks that change code. A spec forces
  the review step; every part's instructions end with the spec; the merge prompt checks each
  criterion and ends with an "Acceptance" list (✅ / ❌ / ❓).
- **Gate**: a plan with a spec waits (`waiting`, reason `plan_approval`, run phase
  `awaiting_plan`) and the Orchestrator is released for other tasks. Approve → phase `approved`;
  reject with feedback → phase `planning` and the feedback goes to the run's owner inbox (read by
  the next planning). Both set reason `plan_decided`, and the existing line
  (`app/agents/waiting.py`, like `parts_done`) resumes the same run when the Orchestrator is free.
  Skipped when `CODING_SPEC_GATE=false`, the owner's switch is off, or full access for all agents
  is on (approvals off by the owner's choice). Events `plan.approval_required` / `plan.decided`;
  push and in-app notice as an approval. A waiting plan holds none of the
  `ORCHESTRATOR_MAX_TASKS_AT_ONCE` slots (unanswered plans must not block every hand-off) and is
  cancelled (`plan_approval_expired`) after `PLAN_APPROVAL_TTL_HOURS` by the worker sweep.
- **Specialists**: templates Architect (designs, no write tools) and Debugger (reproduce → prove
  the cause → smallest fix → regression test), both with skills.

## Memory v3: the memory eval (issue #70, 2026-12-03)

Design: `docs/superpowers/specs/2026-12-03-memory-v3-design.md`. Decided without the owner
(night sprint); each point can be overturned.

- **Measure before building.** `evals/memory` has 48 cases (~2/3 Russian): the five LongMemEval
  abilities plus "a correction is never repeated", "emotional context" and "help style", in
  the owner's domains (code, chess, TikTok). "Better than Letta" is the numbers M1–M5 in the
  design, not a feature list.
- **One case, two tiers.** A case carries both the memory state the pipeline *should* form
  (Tier P: prompt only, no database) and the dated sessions that should form it (Tier S: the
  real reflection, profile rewrite, search index and recall on a throwaway database). A gap
  between the two tiers is a gap in forming memory, not in using it.
- **Until episodes and help preferences exist** (PRs 5–6), Tier P renders a case's episodes as
  facts and its preferences into the `help_style` block, which is where the owner's words about
  help land today. The cases stay the same when those features arrive; only `prompt.py` changes.
- **Tier S replays without `ChatService`.** It writes messages with the session's clock and
  calls `chat_prompt()`, `learn_from_message(force=True)`, `profile.consolidate` and
  `chat_memory.recall` directly: the stream manager adds a queue and Valkey and no memory
  behaviour. Each case gets its own throwaway owner, deleted afterwards; the eval model is
  priced at 0 so the budget guard never skips reflection.
- **A correction case fails on one bad sample** (`never_include`), not on half: the roadmap's
  done-criterion is "never repeated". Abstention uses a fixed judge question (`abstains`).
- **Letta is an interface for now** (`systems/letta.py`): the V1 server was archived in
  August 2026 and a fair run needs a model key and a pinned image (PR 9). No baseline numbers
  were produced on 2026-12-03: there was no model key on the build machine.

## Memory v3: what an answer used (issue #73, 2026-12-03)

- **Stored per answer, not recomputed.** `messages.memory_used` keeps the fact ids with the
  number each was shown under, so the trust panel (PR 8) and chat memory tools (PR 4) see
  exactly what the model saw, even after facts change. `recalled_sources` stays as it is for the
  web until PR 8 (now the panel reads `memory_used`, falling back to it on older answers);
  `memory_used.recall` holds the same list.
- **Relevance picks, order stays.** Recall's memory hits only decide which facts survive when
  the budget is tight; the kept facts are shown pinned-then-newest as before. Numbers are
  1..k in that shown order. The IDE answer ranks the same way but stores nothing (it has no
  message). Proactive messages (outreach) list facts their own way and record nothing yet.

## Memory v3: streaming tool calls (issue #72, 2026-12-03)

Design: section 2 of `docs/superpowers/specs/2026-12-03-memory-v3-design.md`. Decided without
the owner (night sprint); each point can be overturned.

- **A request with tools streams.** The OpenAI, compatible and Anthropic adapters stream text
  and yield each tool call (`ChatChunk.tool_call`) once it is complete; the final chunk still
  carries every call. Before, any tool switched the answer to `complete()`, which is why the
  chat had no memory tools. Agents still call `complete()`; nothing changed for them.
- **Compatible platforms are uneven.** Fragments without `index` are keyed by `id`, then by
  their place in the chunk; one `index` reused for a call with a new `id` starts a new call;
  calls are taken at any `finish_reason` or at the end of the stream. Malformed arguments
  stay as `{"_raw": …}` (as in `complete()`), so the tool answers with a validation error.
- **A platform that refuses streaming with tools** (`bad_request` before any token) is asked
  once more through `complete()`; a model's `stream_tools: false` param skips the attempt.
  A half-streamed answer is still never restarted. Codex and Claude Code get no moloko tools
  in the chat (they have their own); the mock streams a call with `[[mock:tool:<name>:<json>]]`.

## Memory v3: memory tools in the chat (issue #76, 2026-12-03)

Design: section 4 of `docs/superpowers/specs/2026-12-03-memory-v3-design.md`.

- **On by default** (`CHAT_MEMORY_TOOLS=true`, owner decision; the design said off). The
  flag stays so a server can switch the tools off without a deploy.
- **A narrow dispatcher, not the tool runner.** `memory/chat_tools.py` holds four tools on the
  owner's own memory with their own authorization and audit rows; the runner is bound to an
  agent, a task and a run, and a fake chat agent would show up in the office.
- **Consent is checked by the server.** Writing is offered only while learning is on (chat and
  Settings) and re-checked at the call; `quote` must be the owner's words in this chat since
  the learning cursor. Switching learning (per chat or in Settings) moves the cursor at once,
  both ways, so words written while it was off can never be quoted, not even by an answer
  already running. Facts are named by their number in this answer's prompt; profile blocks
  are not writable. Planted text (pages, files, recall, memory, another chat) is not an owner
  message here, so it cannot write memory.
- **Steps and money.** At most `CHAT_MEMORY_TOOL_STEPS` model steps and
  `CHAT_MEMORY_WRITES_PER_ANSWER` writes per answer. In the web chat each step that called a
  tool goes to the ledger when it ends (a later cut-off does not lose it); the answer's tokens
  are the sum. An answer that only called tools and said nothing fails (`memory_tool_steps`).
- **Telegram gets the same tools and rules** (it is a chat answer, see Sprint 14); the ops
  show and undo in the moloko chat on the web. The IDE answer gets none (it has no chat to
  quote), nor does Codex (it runs its own agent; over MCP it gets only GitHub reads).
- **Claude Code gets them over the chat's MCP endpoint** (2026-12-10). Without them the owner's
  «запомни / забудь / поставь блок» got a confident «готово» and nothing changed. The answer's
  `ChatMemory` (owner, chat, the message answered, the answer, the numbered facts, search or
  write) is bound to the answer's `mcc_` key in Valkey under the key's signed nonce, for twice
  the key's lifetime (Telegram reads what was done after the answer); the model holds only the
  key, so it cannot rebind it. Calls go through the same dispatcher, one at a time per answer.
  The state is per-answer scratch; what a call changed is in PostgreSQL. A spoken answer has no
  tools.
- **No tools, honest prompt.** Whenever the tools are on but an answer has none (Codex, voice,
  the IDE) its prompt says it cannot save, forget or plan anything from this answer, so it
  never claims it did.
- **Undo** reuses `POST /memories/{id}/undo` and marks the op and the answer's
  `memory_used.ops` entry `undone`. The quote is stored only as a hash (`memory_ops`).

## Memory v3: how to help me (issue #75, 2026-12-03)

Design: section 6 of `docs/superpowers/specs/2026-12-03-memory-v3-design.md`. On by default
(owner's decision); no flag.

- **Rules, not rewards.** 👍/👎 never tune or rank anything; they are evidence for a readable
  rule the owner can veto (OpenAI's 2025 sycophancy lesson). A rule is about form only, and
  `rule_problem` rejects any that would change whether a mistake or risk is mentioned, on every
  write path (API, feedback note, reflection). Some honest rules are rejected with it ("не надо
  подробно про ошибки"): the owner rephrases; a sycophantic rule that slipped through would be
  worse.
- **Who decides.** The owner's words (in chat or a note that reads like a rule) are consent:
  active at once. Repeated chips are a guess: proposed. Proposals are made right after each
  rating, without a model, so they work before the sleep job (#77), which calls the same
  `propose_from_feedback`.
- **Scopes are cheap.** The topic comes from keywords in the owner's message and the chat's
  role; when nothing matches, every rule goes in, each labelled with its scope. A model-based
  topic would cost a call per answer.
- **`help_style` is rendered, not written.** Unlocked, the prompt gets the rules directly and
  the stored block mirrors them for the profile page and its history. The owner writing that
  block locks it (their text wins); unlocking returns to the rules. The migration turns
  existing unlocked `help_style` text into one active rule.
- **Weekly line.** The first digest after a week with learned rules ends with "За неделю я
  понял: …" — no model call, at most once a week.
- **Ignored outreach** is a signal since the sleep job (#77): three first messages of one kind
  with no owner message in that chat within 24 h → a proposed "write less of this" rule.

## Memory v3: the nightly tidy-up (issue #77, 2026-12-03)

Design: section 7 of `docs/superpowers/specs/2026-12-03-memory-v3-design.md`.

- **On by default** (owner's decision); `MEMORY_SLEEP_ENABLED` stays so a server can turn it
  off. It is skipped whenever learning is off: the same consent.
- **Hard caps per run, checked before each call.** The worst case of the next call (input at 2
  characters per token, the whole `max_tokens` as output) must fit under
  `MEMORY_SLEEP_MAX_USD`, so a run can never overshoot. That needs a price: a model with no
  known price is not used at all (`stopped="model_unpriced"`), stricter than chat, which only
  refuses unpriced models when the monthly hard stop is on.
- **The journal is the undo record.** Items live in `memory_sleep_runs.items` (JSONB), not a
  table of their own: they are read only with their run. Decisions are remembered there too:
  a group the model kept, a rejected proposal or an undone item is never asked or done again.
- **Undo refuses when things moved on.** A merged fact that was merged again, corrected or
  closed since → `409 sleep_item_changed`; undo the newer change first. Undo deletes moloko's
  own merged fact (as undo of a learned fact does); the job itself never deletes.
- **Inferences are not facts.** Patterns go to `observations` (`proposed`) and reach a prompt,
  fenced as data, only once accepted. Pinned facts are never merged automatically, only
  proposed; locked blocks and `help_style` are never written.
- **`last_used_at`** is set from what an answer's prompt showed (`memory_used`). Facts that all
  fit into the prompt count as used on every answer, so "old and unused" bites only when facts
  overflow `MEMORY_CONTEXT_MAX_CHARS`; dated facts are caught by their date.

## Memory v3: episodes (issue #74, 2026-12-03)

- **On by default.** The design said `MEMORY_EPISODES=false`; the owner overrode it: episodes
  are learned and shown from the start. The flag stays so a server can turn them off.
- **No extra model call.** Episodes ride in the reflection reply next to `changes`; the reply
  may now be up to 2048 tokens, because a cut-off JSON reply loses the facts too.
- **Updated in place, not versioned.** An episode is an event, not a truth that changes: the
  outcome and status are filled in later. Facts keep their time-valid history; episodes don't.
  `valid_to` is reserved (withdrawn) and filtered everywhere.
- **The guard against a guessed feeling is in code**, not only in the instructions: a feeling
  the owner did not put in words is dropped by the parser (see `docs/internals/memory.md`).
- **Recall finds episodes** (`episode` joined the default `CHAT_RECALL_TYPES`). An install whose
  `.env` sets that list explicitly has to add `episode` itself.

## Memory v3: «Что я использовал» and one-tap fixes (issues #78, #47, 2026-12-03)

Design: section 8 of `docs/superpowers/specs/2026-12-03-memory-v3-design.md`. The owner asked
us to design the UI in the current style; each point can be overturned.

- **One block under the answer replaces the recall chips and the memory-op chips.** Changes the
  chat made stay in sight with their *Undo* (and *Undo all* from two); the rest — facts, profile
  blocks, episodes, help rules, accepted observations (*Wrong* rejects one), past chats, and the
  searches as one line — sits behind one
  collapsed line ("3 факта · профиль · 1 событие"), so an answer stays short on a phone.
- **Resolved, not copied.** `memory_used` keeps ids; `GET /messages/{id}/memory-used` reads the
  current rows when the panel opens, so a fact fixed since shows «уже исправлено» with the new
  text instead of stale text as if current.
- **"Wrong" is the owner's action, not a chat tool.** It can close any fact shown, needs no quote
  and no learning switch: the owner is the consent. The right text is written by the owner
  (`created_by="user"`) as a supersede; closing first and typing second keeps one tap for the
  common case. Undo of a closed fact reuses `POST /memories/{id}/undo`.
- **"Don't mention" is a flag on the fact** (`memories.mention`), not a deletion: memory_search
  still finds it; the fact list, recall, the profile rewrite, check-ins and the IDE context skip
  it. The profile is rebuilt from facts, so a muted fact would otherwise leak back through it.
  A muted fact is never shown, so never "used": the nightly tidy-up does not call it stale for
  that (a passed date still counts).
- **Undo all is atomic.** One endpoint undoes the answer's changes newest first in one
  transaction (a fact remembered and then corrected comes apart in order); one failure undoes
  nothing. A fact deleted in Settings meanwhile counts as undone.
- **Memory changes now emit `memory.changed`** with the audit row, so another device refreshes.
- **Citations (#47): one number space.** Recall sources are numbered after the facts
  (`<recalled n="k+1">`), so [n] is never ambiguous; episodes keep their own numbers and are not
  cited. Only the web chat asks for [n] (Telegram would show bare numbers). The web links only
  an exact `[digits]` that names a source of that answer, never inside code or links.

## Costs counted carefully (issue #40, 2026-12-01)

- **Cost basis** per ledger row (`usage_records.cost_basis`, migration 0028): `live` (priced at the
  call), `estimate` (an answer cut off before the provider reported usage: about 4 characters
  per token, rounded up; an agent's whole-answer call that was stopped, paused, ran out of time
  or timed out at the provider counts its worst case, the prompt plus a full `max_tokens`
  answer, since nothing tells how much was generated) and `backfill` (priced later by `reprice-usage`). Budgets count `live` +
  `estimate` only: re-pricing old calls showed $128.61 of early-November usage against a $5
  limit and stopped every answer, although that money was spent before the limit existed.
- **The limit holds under parallel agents** (2026-12): before an agent's or the Orchestrator's
  call, the check (spent + this call's worst case: its prompt and a full `max_tokens` answer, at
  the model's price) and a reservation row at that worst case (`estimate`) are one step under a
  per-owner advisory lock; the call's real row replaces the reservation, and a call that never
  answers (stopped, timed out, worker died) keeps it as its estimate. Chat, voice, memory and
  other one-off calls are checked against spent only and not reserved: each can still overshoot
  the limit by at most its own cost while an agent's reservation or another one-off call is in
  flight. Extending reservations there means threading the row id through ~25 callers; not done
  until it proves needed.
- **The budget month is the owner's**: `Budget.timezone` (Settings → Costs, default the device's
  zone); limit, alerts, the costs page and daily bars all use it.
- **OpenAI cache tokens** are split out of `prompt_tokens` and priced as cache reads.
- **Free models never stop at a limit** (owner): Codex with the ChatGPT sign-in, local models,
  the free platforms and any model whose price the owner set to 0. Applies to the monthly limit,
  agents' own budgets and schedules.
- Messages say how much was spent, the limit and when it renews (chat, Telegram, costs page).

## Paid API keys switch (issue #42, 2026-12-01)

- `ALLOW_PAID_API_KEYS` (default true; the owner's server: false). Off = Anthropic and the
  official OpenAI API cannot be added, enabled, given a key or called (`paid_keys_disabled`),
  and `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` are ignored. Free platforms of `free_catalog`, local
  addresses (localhost, `host.docker.internal`, private IPs, `.local`) and Codex with the ChatGPT
  sign-in keep working; any other public OpenAI-compatible endpoint counts as paid. On a free
  platform only its free models are free: a model added by hand outside its free list
  (OpenRouter's non-«:free» ones) is paid — refused with paid keys off, otherwise unpriced until
  the owner enters its price. Codex signed in with an API key is refused outright, like Claude
  Code with one: it would bill per token and its models have no list price to count.
- **moloko never takes a Claude sign-in**: Anthropic does not allow apps to offer claude.ai login,
  or to collect, store or relay Claude credentials. A Claude subscription is used only by the
  unmodified Claude Code CLI the owner signs in to themself (the `claude-code` service, issue #63)
  or on the owner's computer with moloko's MCP bridge (Sprint 17). ChatGPT sign-in is supported
  through the Codex service (decided 2026-11-04).

## Claude Code with the Claude subscription (issue #63, 2026-12-03)

Owner's request: agents should do coding work through Claude Code signed in with the owner's
Claude Pro/Max plan, mirroring Codex. Built while the owner slept; each call below was made on
the owner's behalf (design: `docs/superpowers/specs/2026-12-03-claude-code-driver-design.md`).

- **The sign-in happens in the container, never in moloko.** Anthropic's Claude Code legal page
  (code.claude.com/docs/en/legal-and-compliance, read 2026-12-03): developers «may not collect,
  store, or intermediate Claude.ai credentials or session tokens — sign-in to a Claude account must
  complete through Anthropic's own flow», and it does not prevent «an end user from signing in to
  the unmodified Claude Code binary with their own Claude subscription, including where a platform
  hosts Claude Code». So the owner runs `docker compose exec claude-code claude auth login` (or puts
  a `claude setup-token` token in `.env` as `CLAUDE_CODE_OAUTH_TOKEN`, which only that container
  gets). The sprint brief suggested pasting the token into Settings and storing it encrypted in
  PostgreSQL; rejected as "storing Claude credentials". The backend only asks the service for the
  state; a `claude_code` provider refuses an `api_key` (`sign_in_on_server`).
- **Nothing bills the API:** the service strips `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`,
  `ANTHROPIC_BASE_URL` and the Bedrock/Vertex/Foundry switches from the CLI's environment, runs
  it with `--setting-sources user` (a cloned repository's `.claude/settings*.json` could set an
  `apiKeyHelper`), and stops a run whose `init` event reports an `apiKeySource` other than `none`.
  Claude Code models count as free in the ledger (tokens recorded, the plan's own limits).
- **Permissions:** `--permission-mode bypassPermissions` (owner, 2026-11-04: every agent gets
  full access). The container is the boundary: read-only root, non-root user, `cap_drop: ALL`,
  CPU/memory/pids limits, no docker socket, no database, only the workspaces volume and its home.
  Its actions are records (`agent.codex_step` with `runtime: "claude_code"`), not tool calls — as
  for Codex.
- **The CLI** is `@anthropic-ai/claude-code` 2.1.331 (npm `stable` tag on 2026-12-03), installed
  with `npm ci` from a committed lockfile (sha512 of the wrapper and each platform build); its
  postinstall only picks the platform binary. Headless flags checked against that version's
  `--help`: `-p --output-format stream-json --verbose`, prompt on stdin, `--resume <session>` for
  the owner's notes. `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` (no telemetry or error reports)
  and `DISABLE_AUTOUPDATER=1`.
- **State the owner sees:** signed in / expired / error / not signed in, from `claude auth status`
  plus the last real check — «Check» makes one tiny `haiku` request without tools; a run refused
  with 401/403 is remembered too (`moloko-state.json` in the service's home), so «expired»
  survives a reload. «Sign out» runs `claude auth logout`.
- **Models** are the CLI's aliases, `CLAUDE_CODE_MODELS=sonnet,opus,haiku,fable` (from the alias
  list inside 2.1.331).
- **One run at a time per line** (a 15 GB laptop, one sign-in): agents' tasks; provider calls
  (chat answers, plans, summaries: `partial`), which waited behind an hour-long task and showed
  «провайдер недоступен» (2026-12-10); spoken answers (see «Fast voice mode» below). A chat
  answer waits at most 90 s; a `409 busy` is the error kind `busy`, never retried. Provider
  calls run with `--no-session-persistence`: a transcript of every chat answer in
  `claude-code-home` was a second copy of chats and memory that forgetting and deleting a chat
  never reached. Tasks keep their sessions (they resume them). A stop closes the connection and the service ends the CLI's process group at once, even
  in a long silent step (it watches the socket; the Codex service still waits for the next line).
- **Not in this sprint:** GitHub for Claude Code's `git` (since: «Private repositories for
  Claude Code tasks»); driving the sign-in from the web UI (that would relay the sign-in through moloko).

## Phone usability pass (issue #64, 2026-12-03)

- **Not a redesign.** Only what breaks or is hard to use on a 390 px iPhone changed; the look the
  owner chose stays. The Pixel Office canvas is left to its own sprint.
- **Fields are 16 px on touch screens and on phone-wide screens**, by a rule outside `@layer`.
  Inside `@layer base` it lost to `text-sm`/`text-xs` and iPhone zoomed into every field. Also
  applied below 640 px because a browser may report a fine pointer. No `maximum-scale=1`: it
  stops people from zooming on purpose.
- **Tap targets grow, buttons do not** (`hit-area` utility in `globals.css`): on a coarse pointer
  an invisible `::before` of at least 44×44 sits around a small control. `Button` has it, plus a
  few hand-made controls. It needs a positioned element and must not wrap a link inside the
  button (the pseudo-element would take its taps); those get more padding instead.
- **Composer toolbar shrinks**: the role and model pickers truncate so attach, voice and send are
  always on screen (they pushed send 156 px off a phone).
- **On-screen keyboard** (`components/layout/use-keyboard.ts`): `visualViewport` + a focused
  typing field → `<html data-keyboard>`; the phone tab bar hides (`keyboard-open:` variant) and
  the chat's message box is scrolled whole into view, send button included. The chat is **not**
  resized to the visual viewport: iOS pans the page on its own and a wrong height breaks the main
  screen; that needs a real iPhone to tune.
- **Safe areas**: top bar, page padding and tab bar use `env(safe-area-inset-*)`
  (`viewport-fit=cover` was already on).
- **Dialogs on phones are bottom sheets** no taller than 90 % of the screen and scroll inside;
  from 640 px they stay centred windows. The «Работа» sheet has a close button and a header that
  stays while the list scrolls.
- **Desktop shortcuts** like ChatGPT/Claude: ⌘/Ctrl+K search, ⌘/Ctrl+Shift+O new chat
  (`components/layout/shortcuts.ts`); they work from inside a text field.
- **Guard**: `e2e/tests/pages.mobile.spec.ts` (phone project) opens every page with long content
  and checks no sideways overflow, no field under 16 px, and that send and the tab bar can be
  tapped.

## Chess, part 1 — engine, imported games, reviews (issue #66, 2026-12-03)

Design: `docs/superpowers/specs/2026-12-03-chess-design.md`. Built overnight without the owner;
every choice below is the agent's and open to change.

- **No GPL code in moloko.** Stockfish (GPL-3.0) is the official release binary in its own image
  (`infrastructure/docker/chess.Dockerfile`, SHA-256 pinned, its `Copying.txt` kept in
  `/licenses/stockfish`), spoken to over UCI from a separate program — an aggregate, like git in
  the sandbox. python-chess, chessground, chessops and stockfish.js (all GPL) are not used. The
  rules are chess.js (BSD-2) in the `chess` service and in the web; the board is
  react-chessboard (MIT). The backend knows no chess rules: PGN and FEN are strings to it.
- **The `chess` service** (`apps/chess`, ~300 lines of TypeScript run by Node 22's type
  stripping, no build step) is behind `COMPOSE_PROFILES=chess` and `CHESS_URL`; with either
  unset nothing chess-related runs. Internal network only, a bearer token
  (`CHESS_SERVICE_TOKEN`; no token = every request refused), read-only, no volumes, no socket,
  `cpus`/`mem_limit` capped (3 CPUs, 768 MB; measured ~460 MB with the 256 MB hash). Scores are
  returned from White's side.
- **Where the logic lives:** the service answers "parse this PGN (FENs, UCI, clocks, material,
  pieces left en prise)" and "evaluate these FENs". Classification, accuracy, phases, tags and
  the review are in the backend (`app/chess/`) so they are tested in one place with recorded
  service answers (`tests/fixtures/chess/`).
- **Lichess's method:** Win% from centipawns, drop ≥ 30 blunder, ≥ 20 mistake, ≥ 10 inaccuracy,
  moves made when the game was already decided (> 90 % or < 10 % before and after) not counted,
  accuracy = mean of volatility-weighted and harmonic means. Engine budgets in nodes (1 M per
  position, then MultiPV 3 with 4 M at each of the owner's candidate mistakes), so results do not
  depend on load. A candidate whose move turns out to be among the deep lines within 10 % is
  dropped. Lichess's own evaluations are used when the game was analysed there (only the start
  position is evaluated again). Tags: `hung_piece`, `missed_mate`, `missed_win_material`,
  `allowed_tactic`, `time_trouble` (simple facts, not a tactics engine); `opening_deviation`
  waits for the opening report (part 5).
- **One cron tick a minute** (`chess_tick`) instead of a separate ARQ job: imports due accounts,
  then analyses games one at a time for up to ~50 s, holding a Valkey lock. With the lock held,
  any game still `running` was left by a stopped worker and goes back to `queued`. A game that
  fails to analyse becomes `failed` with the reason (never stuck); the service being down puts it
  back in the queue. Every status change writes `chess.game.updated` in the same transaction.
- **Import:** usernames only, no tokens; one request at a time; 429 or 404 is written to the
  account (`last_error`, shown on the page) and retried at the next turn. Lichess asks for games
  after the newest one imported; chess.com reads the current and previous month with
  `If-None-Match`, and follows archive links only on `CHESS_CHESSCOM_URL`. The first import takes
  at most `CHESS_BACKFILL_GAMES` (200) newest games; those older than a day are analysed only in
  `CHESS_NIGHT_HOURS` (01–07 in the owner's time zone from Settings → Notifications). Bullet is
  imported but not analysed (`CHESS_ANALYSE_SPEEDS`); "Analyse again" works for any game.
  Standard chess only. User-Agent `moloko-chess/1 (self-hosted)` without the owner's name.
- **The review:** one model call per game (`CHESS_REVIEW_MODEL` → `CHAT_SUMMARY_MODEL` → default;
  ledger source `chess`; refused by the monthly limit and the paid-keys switch like any call).
  The model gets engine facts only — moves, chances, lines, tags; no player names, no PGN
  comments — fenced as data, and is told to write every move with its move number. Every move in
  the answer is checked: a numbered move must be the played move or an engine-line move at that
  very ply; an unnumbered piece move must appear somewhere in the game or the lines. Sentences
  that fail are removed (`model_cut`, said under the review); if fewer than two sentences survive
  or more were removed than kept, the template review is stored instead (`template`). No model,
  a failing provider or the limit → the template, never an error. Mock provider: works (echo).
- **Usernames on the Chess page** (card «Аккаунты»), not in a new Settings section; removing a
  username keeps its games. The **Chess** entry is always in the sidebar; the page says how to
  turn the service on when it is off.
- **Agent tools** (group `chess`, available only with `CHESS_URL`): `chess_games`,
  `chess_game_review`, `chess_analyse` (FEN → MultiPV 3 for `CHESS_EVAL_MOVETIME_MS`; PGN → both
  sides' mistakes from one pass), `chess_weaknesses` (read) and `chess_import_games` (write: calls
  the sites). The chat itself still has no tools; the `<chess>` prompt block, «moloko writes
  first» and the digest line are part 4.
- **Board in chat:** a ```` ```fen ```` or ```` ```pgn ```` block is drawn as a board when chess.js
  accepts it, else shown as code; no HTML is rendered.
- **Surfaces:** web desktop and phone (board `min(100%, 480px)`, 358 px on an iPhone 14, moves and
  buttons below); Telegram, the macOS island and the IDE bridge: nothing in this part.
- **Migration** `0033_chess` follows `0031_drop_teacher_coach` (re-linked at merge; no 0032).

## Chess teacher — play, lessons, ask (issue #127, 2026-12-04)

Design: `docs/superpowers/specs/2026-12-04-chess-teacher-design.md`. Built without the owner; every
choice is the agent's and open to change.

- **The board** is react-chessboard (MIT) with our own layer (`features/chess/teacher/
  interactive-board.tsx`): tap-or-drag, legal moves and promotion from chess.js, the teacher's
  arrows in four fixed colours (better / played mistake / threat / idea). chessground (GPL-3)
  stays out of the public web bundle.
- **The teacher never judges.** Every verdict on a move is the engine's, on the same Win% scale as
  the game reviews (best / good / inaccuracy / mistake / blunder; decided positions not counted; a
  move among the engine's own MultiPV lines is judged by that line, so a noisy second search
  cannot call it a blunder). Arrows come from engine lines and the board facts of the `chess`
  service (`/v1/facts`: fork, pin, skewer, discovered attack, loose pieces — plain chess.js
  checks, no search). The model only explains these, fenced as data.
- **Streamed sentence by sentence through a gate** (`coach.SentenceGate`): tokens are buffered
  until a sentence ends, every move in it is checked the review's way (numbered = that very ply),
  and only checked sentences reach the owner; the end event says how many were dropped. If none
  survive, or there is no usable model (none, paid keys off, monthly limit), the engine-only
  template is sent instead — the teacher always answers. One priced call per comment or question
  (`source="chess"`); words stored on a move are replayed, never paid twice. Good moves get the
  template by default; "Why?" asks the model.
- **Model:** `CHESS_COACH_MODEL` → the review's chain (`CHESS_REVIEW_MODEL` → `CHAT_SUMMARY_MODEL`
  → default), so the owner's Claude Code subscription works when it is the default.
- **Engine budget:** every level searches at most `CHESS_COACH_NODES` (300k) nodes; levels 1–2
  use `Skill Level` with fewer nodes (their ≈700/≈1000 labels are guesses), 3–7 `UCI_Elo`, 8 full
  strength. *Superseded 2026-12-05: levels 1–6 are Maia, see «Opponent: Maia» below.* The service resets the strength options before any other search, so analysis never
  plays weak. A move costs three searches; the position after the teacher's reply is evaluated
  once (MultiPV 3) and stored, so hints are free and a takeback restores it without a search.
- **Honest state:** a game is a row (`chess_coach_sessions`, moves as JSONB with the verdicts and
  words); `GET /chess/coach` returns the unfinished one after a reload; a move carries its ply, so
  a resent move gets 409 instead of being played twice. One unfinished game at a time; a new game
  resigns the old one.
- **Lessons:** built-in ones are static data in the web app, replayed by a test with chess.js;
  their text is Russian (the teacher's voice), titles are in both message files. Lessons from the
  owner's games are built in the browser from stored mistakes (accepted = the best move and moves
  within 5 % of it) and the owner's most played openings. Progress is stored per lesson id.
- **Memory:** the teacher reads the shared notes of the project «шахматы»
  (`memory/context.project_memory_context`). It keeps one system note there, "Шахматы: мои слабые
  места", refreshed when a game with the teacher ends (tags from analysed games, verdicts from
  games with the teacher in 30 days). It is a project note, not a fact about the owner, so the
  consent rule for facts is untouched; a switch on the Lessons tab closes it (`valid_to`) and
  stops the updates. If the owner deletes it while the switch is on, the next game writes it again.
- **Migration** `0047_chess_coach` follows `0046_day_planner`.
- **Surfaces:** web phone and desktop. Telegram, the macOS island, the IDE bridge and agents: not
  in this part (agents already have the `chess_*` tools). Sound and voice: later.

## Sprint 22 — Agents on the T3 Code architecture (issues #98–#101, 2026-12-03)

Owner: «работа агентов, а точнее его архитектуру надо брать у T3 Code». T3 Code
(`pingdotgg/t3code`, MIT, active) is a REFERENCE: ideas re-implemented, no code copied. Design and
alternatives: `docs/superpowers/specs/2026-12-03-t3-agents-design.md`.

- **The run is the thread; turns are rows** (#98). No new `threads` table: `agent_runs` already is
  one execution with its checkpoint, and a second table with the same lifetime would have to be
  kept in step. `agent_turns` holds one row per model call (moloko's loop, the Orchestrator) or
  per CLI turn (Codex / Claude Code, with their steps as items).
- **A turn closes in the checkpoint's transaction** (#98), with the usage ledger row and the
  `agent.message` event, so "the transcript has step N" and "turn N is completed" never disagree.
- **Restart: interrupt, then continue from the checkpoint** (#98), as T3 does: an open turn of a
  restarted run is closed `interrupted` (`error_code=restarted`) and a new turn starts from the
  saved transcript. A model call is never replayed blind and recorded tool calls never run twice;
  an in-flight side effect still parks the task as `unknown_outcome`.
- **History is kept** (#98): migration 0042 builds turns from the stored `agent.message` events
  (one model turn each) and one CLI turn per Codex / Claude Code run from `agent.codex_step`.
  The events stay; the task chat still renders its steps from them, and the sidebar lists turns.
- **An outbox only for what leaves the server** (#99). `agent_events` already is written in the
  state change's transaction and replayed by `seq`, so the UI needed no new machinery. Web Push
  used to move its cursor before sending (a crash lost notices) and Telegram was sent after the
  commit (a crash or an error lost the message). Now both are `outbox` rows written with the
  event and delivered by the worker's relay: **at least once**, with a dedupe key per channel
  (the notice's key, like T3's deterministic effect id). A crash between sending and marking
  repeats a notice; Web Push's topic and tag collapse it on the phone, Telegram may show it
  twice — exactly-once is impossible without the receiver's help. Retries back off from 5 s to
  15 min and stop after 8 attempts (`failed`, with the error kept); a push older than 15 min is
  `skipped`, as before. No backlog after the upgrade: only new events notify.
- **Checkpoints in a shadow repository next to the workspace** (#100). T3 writes checkpoint refs
  into the project's own repository; most moloko workspaces are not repositories, and refs there
  could end up in a push, so ours live in `<WORKSPACE_ROOT>/.checkpoints/<id>.git`, outside every
  sandbox mount. A persistent shadow index keeps captures cheap (git re-reads only changed
  files). `.gitignore` applies, plus `node_modules`, virtualenvs and caches; nested repositories
  are stored by git as gitlinks, so their files are not in checkpoints (said in the docs).
- **A revert is itself undoable and refused while an agent works there** (#100): the current state
  is checkpointed first (`before_revert`), the result too (`revert`); a task active in the same
  workspace makes it 409 `workspace_busy`. The owner's click is the permission (authenticated,
  CSRF), with an audit row and a `workspace.reverted` event. Checkpoint failures are logged and
  never fail a task.
- **Codex through `codex app-server`** (#101). Checked against the pinned 0.166.0 binary (same
  sha): `initialize`, `thread/start`, `thread/resume` in the same process and `turn/start` work;
  without a sign-in the turn fails with "401 Unauthorized", which the worker already reads as
  `auth_failed`. The service translates the notifications into `codex exec --json` events, so the
  backend driver and the `/v1/run` contract stay as they were; what is new is a stop that
  interrupts the turn instead of killing Codex, tokens per turn from the thread's running total,
  and the owner's notes steering a turn in progress. One turn at a time, as before. `exec` stays
  as `CODEX_MODE=exec` — a switch back without a release.
- **Claude Code keeps one `claude -p` per prompt** (#101). It already resumes its session
  (`--resume`), so an owner's note reaches the same conversation as the next turn the moment the
  current one ends. Steering it mid-turn would mean keeping `--input-format stream-json` stdin
  open for the run's lifetime and a second endpoint in the Claude Code service; what the CLI does
  with a user message that arrives during a turn (inject or queue) is not documented and cannot
  be checked here without a Claude sign-in, and T3 gets this from the TypeScript Agent SDK. Left
  for a follow-up once it can be verified on the owner's server.

## Video studio — TikTok / YouTube Shorts (issue #68, 2026-12-03)

Design: `docs/superpowers/specs/2026-12-03-video-studio-design.md` (from the night research
`tiktok-design.md`, its PRs 1–4 in one pull request). Built overnight without the owner; every
choice below is the agent's and open to change.

- **Monetisation finding.** Kazakhstan is not in TikTok's Creator Rewards Program, so the output
  is a plain 1080×1920 H.264/AAC MP4 that also suits YouTube Shorts
  (monetised in Kazakhstan) and Instagram Reels. No platform-specific encoding.
- **Four tables only** (`video_projects`, `media_assets`, `video_renders`, `video_posts`).
  `video_stats` and `video_insights` of the design wait for the learning-loop PR: no data to put
  in them until posting and stats exist. Migration `0045_video` follows `0044_workspace_checkpoints`.
- **Storage:** a named Docker volume `media` (`MEDIA_VOLUME`, default `moloko_media`) at
  `/data/media` in backend, worker and render — no host bind (`MEDIA_DIR`). After the owner's
  move of Docker's `data-root` to `/data/docker` the volume is on `/data` by itself. Paths in the
  database are relative; every resolved path is checked to stay under `MEDIA_ROOT`. The volume
  is **not** in the backup yet (only PostgreSQL is); adding it is the owner's call (size).
- **All media decoding in the isolated `render` container** (`apps/render`, FastAPI + ffmpeg in a
  subprocess, profile `video`, `RENDER_URL`): internal network only, read-only root, tmpfs
  `/tmp`, `cap_drop: ALL`, no Docker socket, `RENDER_CPUS` 6 / `RENDER_MEMORY` 2g, one render at a
  time (semaphore), outputs written as `.part` then renamed. Uploads are probed there too
  (`/v1/probe`): the backend never parses an untrusted media file. No auth token: only the
  backend and worker share its network, and it can only read and write the media volume.
- **The EDL is plain JSON** built in the backend (`app/videos/edl.py`) and stored on the render
  row, so a render can be reproduced and the service stays dumb. Scenes shorter than 0.4 s are
  merged into the previous one.
- **Captions:** ASS subtitles through libass, Montserrat bold, 2–3 words a line, the word
  being said in #FFD400, inside TikTok's safe zone (captions at 30 % from the bottom, a right
  margin for the buttons); the scene's on-screen text sits at the top on a box. Loudness
  normalised to −14 LUFS. *2026-12-13:* every picture (clip or still) zooms 10 % over its whole
  scene, neighbours alternating in and out, so a long scene still changes on screen; the word
  being said pops (118 % → 108 % in 0.1 s) and the on-screen text fades in. Cuts stay hard:
  transitions would need a per-scene field in the script, the editor and the agent's tool, and
  short-form editing uses hard cuts anyway. **No music** is baked in (the owner adds a sound in TikTok — licensed
  there; music in the file risks muting).
- **Voice:** the owner's own recording is the default; TTS (the owner's speech provider) only
  for drafts; `none` makes a silent draft (scene lengths from the word count, 2.5 words/s).
  Silence is trimmed only at both ends (`silenceremove` + `areverse`), never inside — cutting
  pauses would break the owner's rhythm and the word timings.
- **Word timings** from the local Whisper only (`apps/stt` gained `timestamp_granularities[]=word`
  in the OpenAI shape); cloud STT is not called for this. Whisper's words are aligned to the
  script's spelling (difflib opcodes; a same-length replace keeps Whisper's times); under 50 %
  match the captions show what was actually said; with no STT the words are spread over the voice
  by their length.
- **The script** is written synchronously by one priced call (`VIDEO_SCRIPT_MODEL`, else the
  default model; ledger source `video`; budget and paid-keys checks as for chat). The owner's
  profile and facts come from `build_owner_context` and are fenced as data in the user turn, not
  the system prompt. A bad answer is `502 video_script_failed` (still counted).
- **Render runs:** one at a time across workers, claimed under a PostgreSQL advisory lock;
  `running` runs go back to `queued` at worker start and in the sweep; the next queued run starts
  when one finishes. Steps `voice → words → stock → render` with progress events; during
  `render` the worker polls the render service for ffmpeg's own progress (`-progress pipe:1`,
  every `RENDER_PROGRESS_SECONDS`) and stores whole percents on the row. **Cancel** stops
  between steps and kills a running ffmpeg (the render request names the job by the render's
  id); the service writes `.part` files and renames the video and poster only when both are
  made, so a cancel leaves nothing. If the kill misses (ffmpeg had just finished), the worker
  sees the row cancelled and deletes the files.
  Render errors are short English texts shown as-is.
- **Stock b-roll** only with the owner's keys (Pexels, Pixabay; search cached 24 h as Pixabay
  asks). Picking a clip re-runs the search on the server and takes the URL from the provider's
  answer — never a URL from the browser; downloads only from pexels.com / vimeo.com /
  pixabay.com over https, size-capped. Author and licence are stored with the clip. Without keys
  or the owner's clips, scenes get gradients. Stock clips of projects posted more than
  `VIDEO_CLEANUP_DAYS` (30) ago are deleted; the owner's files and renders are kept.
- **Posting is manual** (TikTok's API needs an approved app); the post records platform and link.
  Removing the last post puts the project back to `ready`.
- **Web:** `/videos` (plan for 7 days, list) and `/videos/[id]` (details, then *Script · Voice ·
  Video* tabs on a phone, columns on a wide screen), checked at 390 px. Recording with
  `MediaRecorder` and a teleprompter; *Share* fetches the MP4 first and then calls
  `navigator.share` (two taps, so iOS keeps the user gesture); *Download* as a fallback.
- **Agent:** template «Видеопродюсер» (last in the list) with tools `video_list`,
  `video_project_save`, `stock_search` (only with keys), `video_render` (only with `RENDER_URL`),
  plus web search, knowledge and memory. It writes in the same rules as the page's script call.
- **Commits** are split by layer only roughly: compose and the render service came in one commit,
  the script writer later with the pipeline.

## Sprint 21 — Hands-free voice (issue #94, 2026-12-03)

Design: `docs/superpowers/specs/2026-12-03-hands-free-voice-design.md`. Autonomous sprint; every
choice below is the agent's and waits for the owner's review on the phone.

- **Voice mode is a screen over the open chat, not a new path.** An utterance becomes an ordinary
  chat message (`thread.send`, the chat's role and model), so it is in the history, survives a
  reload and is counted like any answer. The overlay follows the answer in the chat store; the
  backend stays the source of truth. Not in a brand-new chat (the overlay needs a chat id), not in
  agents mode, not in Telegram / the island.
- **Energy VAD of our own instead of `@ricky0123/vad-web`** (ISC, Silero via `onnxruntime-web`
  MIT). vad-web would need the onnxruntime wasm (10–25 MB) and a worklet served from our origin
  and `'wasm-unsafe-eval'` in a CSP that is `strict-dynamic` today, on an 0.0.x library. The
  energy detector (`features/voice/conversation/vad.ts`) has no assets: noise floor = quietest
  frame of the last 3 s (steady noise becomes the floor), start after 160 ms above
  max(0.012, floor × 3), end after the silence setting (default 700 ms) below 60 % of that,
  utterances under 250 ms are dropped, over 60 s cut. A noise that slips through costs one Whisper
  call: `apps/stt` already runs Silero VAD and returns empty text, and the overlay keeps listening.
  If it proves too jumpy on the phone, vad-web is the next step.
- **ScriptProcessor, not AudioWorklet**, for the microphone frames: a worklet module is a script
  under our nonce + `strict-dynamic` CSP, which could not be verified on iOS here. Utterances are
  sent as 16 kHz mono WAV (averaged down in the browser) with 500 ms pre-roll.
- **Sentence by sentence while streaming** (`sentences.ts`): `.!?…` + space + a word that does
  not start in lower case, or a line break; abbreviations (ru/en list), initials, `3.14`, list
  markers are not ends. The first words go out at the first clause (a comma after 12 chars, else a
  space after 40; later sentences are cut after 220) so speech starts fast (2026-12-05). Code blocks are not read: one phrase «Код — на экране.» per block. Emoji and
  markdown are stripped.
- **Speech queue** synthesises at most two sentences ahead, plays in order through the one
  AudioContext, and `cancel()` stops the clip, aborts the requests and ignores late results
  (generation counter).
- **`POST /voice/speak` takes `chat_id` with `text`** so each sentence is spoken in the chat
  role's voice and manner (before, only `message_id` had the role's voice). Someone else's chat is
  404. A 409 `tts_unavailable` switches the conversation to the device voice for the rest of it;
  any other failure speaks that sentence with the device voice.
- **Barge-in**: the owner's voice while moloko is thinking or speaking stops the sound, drops the
  queue and cancels the answer (`POST …/cancel`); the partial answer stays in the chat as
  «stopped». While moloko speaks the detector is "guarded": threshold × 2.5 and 220 ms onset, on
  top of `echoCancellation`/`noiseSuppression`/`autoGainControl`. Expected stop ≈ 260 ms after the
  owner starts. An utterance said while the previous one is still being transcribed is joined to
  it (a pause mid-thought), in order.
- **iOS PWA**: the AudioContext is created and resumed inside the tap that opens voice mode, a
  silent `speechSynthesis` utterance wakes up the device voice, `navigator.audioSession.type =
  "play-and-record"` where it exists, the Screen Wake Lock keeps the screen on. A call, Siri or a
  locked screen (context `interrupted`/`suspended`, microphone track muted/ended) pauses the
  conversation with a message and a «Продолжить» button (a tap restarts sound and microphone). With
  the screen locked the PWA neither listens nor speaks: iOS suspends the page. Background audio
  needs the native wrapper (sprint 26).
- **Latency** is measured from the real end of speech (detection time minus the silence setting)
  to the first sound, split into speech-to-text, model (to the first sentence) and voice, shown
  under the end button (switchable) and logged with `console.info`. The 1.5 s target depends on
  `STT_MODEL`: `large-v3-turbo` on the CPU takes ~1–4 s per phrase (2026-11-02 measurements);
  `STT_MODEL=small` is the lever if the owner wants speed over Russian accuracy.
- **Settings per device** (localStorage `moloko.voiceMode`, Settings → AI): the button on/off,
  end-of-turn pause 0.5–1.5 s, voice (role's server voice / device voice, with a choice among the
  device's ru/en voices), show delays. Recognition language reuses the microphone's choice
  (`moloko.voice.lang`).
- No new dependencies (lucide's `AudioLines` icon is from the existing package).

## Voice orb and emotion colours (issue #104, 2026-12-03)

- **An abstract orb, not a character** (owner: «не человечек, не существо… эмоции цветами»). One
  WebGL 1 fragment shader, no new dependency: a sphere with a domain-warped gradient-noise cloud in
  three shades of the emotion's colour, a soft rim and halo. Two noise octaves, four layers, DPR ≤ 2,
  the loop stops when the page is hidden. Canvas2D gradients without WebGL or with
  `prefers-reduced-motion` (then redrawn only during a colour fade). Motion = a pure function of the
  phase and the audio level, eased per frame (`features/voice/orb/motion.ts`, tested).
- **Palette in one place** (`features/voice/orb/emotions.ts`): neutral grey, joy yellow, fear light
  blue, anger red, sadness violet, surprise orange, care green; three shades each; fades take
  750 ms and mix in linear light (no muddy middle).
- **The emotion comes from the same answer**: with `emotion_tags: true` (sent only by voice mode
  with colours on) the server adds one instruction asking for `[[emotion:<label>]]` at the start
  and before a sentence whose feeling changes. **The server strips the tags** while streaming
  (`services/voice_emotions.py`: text that may still become a tag is held back, so a tag split
  across chunks never leaks) and again on the saved text, and sends `message.emotion {emotion, at}`
  where `at` is the offset in the clean text. So tags never reach the stored message, history,
  speech, other devices or Telegram. Unknown labels → neutral. A voice message that waits in line
  behind another answer is answered without tags (grey) — not worth a column.
- **Colour follows the voice, not the text**: each queued sentence carries the feeling in force
  where it began; the orb changes colour when that sentence starts to sound and returns to grey
  when moloko stops speaking. moloko's level comes from an `AnalyserNode` on the shared
  `AudioContext`; the device voice cannot be measured, so a soft synthetic level is used.

## Fast voice mode; moloko speaks first (2026-12-05)

Owner: «чтоб голосовой ассистент отвечал сразу», «чтоб он сам мог начинать голосовой разговор»
(inside an open voice conversation; no push-initiated calls).

- **Where the time went** (one turn on the owner's server, before): the 700 ms end-of-turn pause,
  then upload + GigaAM (~0.2 s), then Claude Code opus: a new `claude -p` process per answer
  (~0.2–1.3 s to start), adaptive thinking (~1 s on some answers), and — the big one — **the chat
  path streamed whole messages**, so the first sentence existed only when the whole answer was
  written (5–7 s). Measured with the CLI 2.1.335 on the same machine (`--tools ""`, a short
  Russian question): first text after the prompt — opus cold 0.8–1.9 s, sonnet cold 1.4–2.0 s,
  haiku 2.1–2.7 s (haiku always thinks first); a process started ahead with stream-json input and
  `--effort low`: sonnet 0.69–0.98 s, opus 0.63–0.69 s, haiku 1.56–1.76 s.
- **Claude Code chat answers stream as written** (`--include-partial-messages`; the provider
  yields the text deltas and ignores the whole message that repeats them). Typed chat benefits too.
- **A spoken answer is a `fast` run**: no tools, no session, `--effort low` (no thinking before
  the first word), prompt as one stream-json message into **a process started ahead** (one per
  folder and model, started by `POST /v1/warm` when voice mode opens and again after each fast
  run, ended after `CLAUDE_CODE_SPARE_SECONDS` unused or on sign-out). Fast runs have **their own
  one-at-a-time line**: they touch no workspace, and a spoken answer must not wait behind an hour-
  long task. Agents' tasks are unchanged.
- **Voice model**: `MessageCreate.voice` / the device setting «Модель для голоса». «Самая быстрая»
  sends no model and the server uses `CHAT_VOICE_MODEL` (default `sonnet`: as fast to the first
  word as opus with low effort, faster to finish, lighter on the plan's limits; haiku is slower
  to the first word because it thinks). No model of that name → the chat's own. A spoken answer
  never changes the chat's model. `ALLOW_PAID_API_KEYS` is untouched: the Claude Code models are
  the plan's.
- **The prompt asks for a short first sentence** and no lists/markdown (`services/voice_chat.py`);
  recall is time-boxed to `CHAT_VOICE_RECALL_TIMEOUT_SECONDS` (0.5 s instead of 2 s).
- **End of turn without a model**: at 300 ms of silence the phrase so far is transcribed ahead
  (GigaAM, ~0.2 s); if it ends in `.`/`!`/`?` and not on a word that needs more («и», «потому
  что», «в», "and"…) or «…», the turn ends there (`end-of-turn.ts`); otherwise the silence setting
  ends it and the transcript made ahead is reused (no second upload). Rejected: pipecat smart-turn
  (BSD-2, but an ONNX model in the browser needs onnxruntime-web wasm and a CSP change — the same
  reasons as vad-web above). A cut-off is cheap: the owner's next words interrupt like a barge-in
  and arrive as the next message. Switch: «Отвечать сразу, если фраза звучит законченной».
- **TTS starts on the first clause** (see the splitter above); Piper renders 34 chars in ~60 ms
  vs ~135 ms for a 96-char sentence (CPU, `ru_RU-denis-medium`), and the clause arrives from the
  model ~0.3–0.5 s before its sentence ends. Piper already warms its voices at start; the browser's
  connection is opened by the warm-up call.
- **«Сейчас…» filler**: off by default (a canned word sounds robotic); when on, it plays once if
  the first word takes over 1.2 s.
- **The delay readout** splits end of speech → first sound into end of phrase, speech-to-text left
  after it, model (to the first words), first clause, voice; the server logs
  `voice_answer_prepared` (history, recall, prompt) and `voice_first_text` (ms).
- **moloko speaks first**: `POST /chats/{id}/voice/speak-first {kind: greet|nudge}` streams an
  ordinary assistant message marked `initiative`, priced and counted like any answer; 409 while an
  answer is being written. The greeting gets today's plan and pending approvals as fenced data in
  the owner's turn (never in the instructions). Follow-ups see the conversation. In the web app
  (`initiative.ts`) a follow-up comes after `nudgeSeconds` of silence once moloko has spoken, at
  most `nudgeMax` (1–2) in a row, then nothing until the owner speaks or types; never while the
  owner talks or types, the microphone is muted, the conversation is paused or the tab is hidden.
  Barge-in works on them as on any answer. Settings per device: «moloko начинает разговор» (on),
  «Продолжать, если я молчу» (8 s), «Макс. подряд» (1).

## Sprint 25 — Desktop companion window (issue #97, 2026-12-03)

Design: `docs/superpowers/specs/2026-12-03-desktop-companion-design.md`. Built without the owner;
every choice below is the agent's and open to change.

- **Tauri 2, not Electron, not a port of mac-island.** One small Rust host (`apps/desktop`) over
  the system web view; the UI is the server's web app, like the island. Electron would ship a
  browser and a Node process; mac-island is AppKit-only.
- **The window loads `/quick` from the server**, a page outside the `(app)` layout: the newest
  chat's last question and answer, the waiting approvals, one input. Nothing about it is stored
  in the app. Signing in is the normal session cookie in the web view (password; WebKitGTK has
  no WebAuthn, so no passkeys) — no device token, the island has none either.
- **Only `/quick` and `/login` of the configured origin stay in the window** (`src/nav.rs`);
  everything else, including the rest of moloko, opens in the system browser. On `/quick`, clicks
  on links that leave it become real navigations in the desktop window, so Next's client-side
  `<Link>` cannot swap the full app into it.
- **IPC is one command per page.** App commands are declared in `build.rs`, so each needs a
  grant: the server's origin gets `notify` (a capability added at runtime, because the origin is
  the owner's choice); the bundled first-run page gets `setup_info` and `save_server`. No core
  plugins are exposed to the server's page. Tauri's IPC falls back to `postMessage` under the
  server's `connect-src 'self'` CSP, which stays unchanged.
- **Notifications come from the page**, not from a second connection in Rust: `/quick` already
  holds the realtime socket and the session, and picks events with the same `noticeFor` as the
  web app (kinds *moloko* and *approval*, this device's switches). Quiet hours are applied where
  they already are — the server does not write first then. `notify-rust` shows them; on Linux a
  click shows the window.
- **Hotkey:** `tauri-plugin-global-shortcut` (X11, macOS, Windows). Wayland gives apps no global
  keys, so `moloko-desktop --toggle` (single-instance hand-off) is bound in KDE's own shortcut
  settings. Default Ctrl+Alt+Space (Alt+Space is KRunner); macOS Cmd+Shift+Space, because the
  island already uses ⌥Space.
- **Builds in Docker** (`apps/desktop/scripts/build-linux.sh`, Debian bookworm + WebKitGTK 4.1):
  AppImage and .deb. Manjaro has no dpkg, so the README unpacks the .deb by hand when the
  AppImage's bundled WebKitGTK misbehaves. macOS and Windows builds are configured, not tried.
- **`WEBKIT_DISABLE_DMABUF_RENDERER=1`** is set unless the owner sets it: the DMA-BUF renderer
  gives a blank window on NVIDIA/Wayland, and the cost for a small window is nothing.

## Sprint 26 — Mobile wrapper (issue #105, 2026-12-03)

Design: `docs/superpowers/specs/2026-12-03-mobile-wrapper-design.md`. Built without the owner;
every choice below is the agent's and open to change.

- **Capacitor 8.6.3, not Tauri 2 mobile, not "PWA only".** Ready iOS/Android projects, navigation
  hooks for plugins (`shouldOverrideLoad`), SPM on iOS (no CocoaPods). Capacitor 9 (2026-12-02)
  needs Node 24; the repository is on Node 22. Tauri mobile would share nothing useful with the
  desktop window and makes the iOS build harder.
- **Honest iPhone path without a Mac and without $99:** GitHub Actions (`macos-latest`, free for
  public repositories) builds an **unsigned .ipa**; the owner signs it on the phone with
  **SideStore** (set up once from Linux with iloader) and a free Apple ID: 7-day signatures that
  SideStore refreshes, 3 apps at most, no push, no App Groups. TestFlight, push (APNs) and a real
  share extension need the paid Apple Developer Program.
- **Notifications stay with the PWA.** Web Push does not exist in WKWebView inside an app, and
  native iOS push needs APNs (paid). Android FCM is free but needs a Firebase project and
  server-side sending; Chrome's PWA already gets Web Push. Not in this sprint.
- **The whole app is inside, not only `/quick`** (unlike the desktop window): the phone is a main
  screen. `ShellRules` (Java and Swift, same tests): the saved origin and the bundled pages stay;
  other `http(s)`, `mailto:`, `tel:`, `sms:` go to the system; other schemes are dropped in the
  main frame; frames inside a page are left to the server's CSP. `target=_blank` on a moloko page
  opens in the same window.
- **The address is chosen at run time** (first-run page bundled in the app, default
  `https://manjaro-server.tailcccf0b.ts.net`; http allowed for a LAN server, so cleartext is on
  for web content). Only the origin is stored. Capacitor's `server.url` is not used: it is fixed
  at build time.
- **One channel for the server's page, `molokoShell`**, two messages: `theme` and `setup`. Android
  adds it with `WebViewCompat.addWebMessageListener` for the saved origin only; iOS checks the
  frame's origin and main-frame flag. Capacitor's own JS bridge is not given to the server on
  Android (it is limited to the app origin); on iOS Capacitor injects it into every main-frame
  page, so the server could call `MolokoShell.getServer/saveServer` and `SystemBars` — accepted:
  it is the owner's own server and there are no other plugins.
- **Status bar:** edge-to-edge with the web's `env(safe-area-inset-*)` (already there); the icons
  follow moloko's resolved theme (`ShellTheme` posts it), not only the system's.
- **Share:** Android `ACTION_SEND text/plain` and `moloko://share?text=…&title=…` (both
  platforms) open `/chat/new?title=…&text=…`; the web fills the composer
  (`features/chat/shared-draft.ts`). iOS share extension: not without App Groups (not available
  to a free team) — an iOS Shortcut calls the `moloko://` link instead. The PWA manifest got the
  same `share_target`. Photos/files are not shared yet.
- **Microphone:** `NSMicrophoneUsageDescription` / `RECORD_AUDIO`; Capacitor grants WKWebView
  media capture after the OS prompt. Camera usage text too (photo attachments). No background
  audio mode: WKWebView stops capture in the background anyway.
- **Builds:** Android in Docker (`apps/mobile/Dockerfile.android`: node 22.23.4-trixie-slim,
  OpenJDK 21 from Debian, command-line tools 24.0 by SHA-256, platform 36, build-tools 35/36); the
  debug key is kept in `apps/mobile/build/android-home` so updates install over. CI workflow
  `mobile.yml` runs only by hand and for `apps/mobile/**` (push to main and PRs): macOS — Swift
  rules tests, simulator build, unsigned .ipa; Ubuntu — JVM tests and the APK. Swift tests run
  with plain `swiftc` (no XCTest target to maintain in the hand-edited Xcode project).
- **Checked:** the iOS build only in CI (Xcode 26.6 on `macos-latest`: simulator and unsigned
  device build); the APK in a headless Android 15 emulator (KVM, in Docker): the address page, then
  the real server's sign-in page over Tailscale. **Not checked:** a real iPhone or Android phone,
  signing in inside the app, voice, share into a signed-in chat.

## The pixel office is gone; the agents chip instead (2026-12-19)

| Date | Decision | Reason |
|---|---|---|
| 2026-12-19 | **The pixel office is removed** (owner: «я на него никогда не смотрю»): its canvas, art from Pixel Agents (`public/office/`), the baking script and the office route. The agents page moved from `/office/agents` to `/agents` (old addresses redirect); the island shows the agents tree instead of the map. The 2026-12-03 decisions on Pixel Agents' art, the Canvas 2D renderer, office states and floor plans no longer apply. | The owner wants to see which agent works, not a scene. |
| 2026-12-19 | **Agents chip** like Claude Code's in the shell of every page: a dot (amber = waits for the owner, red = a failure not seen, green = working, grey = idle — in that order of priority) and a few words; it opens the agents tree (a bottom sheet on phones). It reads only the realtime store. "Seen" is the time the owner last opened the panel, per device (localStorage); a failure counts for a day at most, a retried one not at all. | Waiting blocks the work, so it comes first; a seen mark is a view preference, not agent state, so it stays out of the database. |

## Glass, like iOS (2026-12-19)

| Date | Decision | Reason |
|---|---|---|
| 2026-12-19 | **The shell is glass, the content stays solid.** Following Apple's own rule for Liquid Glass, only what floats over content is glass (`glass` / `glass-strong` utilities in `globals.css`: a translucent tint of `--card`, `backdrop-filter` blur + saturation, a light top edge, a soft lift): the phone's top bar, the floating capsule tab bar, the agents chip, dialogs and sheets, the row menu, toasts. The desktop sidebar is a floating pane (`glass-pane`) with no blur: only the still colour field is under it. Content cards are near-opaque (`bg-surface`), so body text keeps AA contrast. Behind everything one still colour field (`body::before`, radial gradients from `--ambient-*`; the other styles tint it with their own colours) — painted once, never animated. **Budget:** at most three blurred layers on a phone screen (top bar, chip, tab bar; a sheet adds one), no blur on the dialog backdrop (it only dims). With the system's "reduce transparency", or without `backdrop-filter`, every pane is solid `--card`. Radii are rounder than Tailwind's (`--radius-*`: fields ~12 px, cards ~18–22 px, sheets 28 px), buttons and segmented controls are capsules, page titles are large and bold. Sticky headers inside a translucent sheet were replaced by a fixed header above a scrolling body, so nothing slides under see-through glass. | Owner request («скучный интерфейс — минималистичнее, соедини минимализм и стеклянность, как в последней iOS»). |

## Russian voice: Piper service `tts-ru` (issue #117, 2026-12-04)

| Date | Decision | Reason |
|---|---|---|
| 2026-12-04 | **Owner's choice: Piper** for local Russian speech output, as a new optional service `tts-ru` (`apps/tts-piper`, compose profile `tts-ru`, port 8890, internal network only) with the same OpenAI-compatible `POST /v1/audio/speech` and `GET /health` as Kokoro. The backend keeps talking to `TTS_URL`; `TTS_LOCAL_MODEL=piper` switches its defaults (languages `ru,en`, role voice sent). | Kokoro has no Russian; Piper is small, fast on a CPU and has several Russian voices. |
| 2026-12-04 | **It sits beside Kokoro, not inside profile `tts`**: one of the two goes in `TTS_URL`. Piper also reads English, so the owner needs only `tts-ru`; `tts` stays as it was for whoever prefers Kokoro's English. Two local services at once (per-language URLs) were not built. | Smallest change that keeps Kokoro working; a second URL setting can come later if wanted. |
| 2026-12-04 | **Engine: `piper-tts` 1.9.0 from `OHF-Voice/piper1-gpl` (GPL-3.0-or-later)**, run unmodified as its own process (`python -m piper_tts.http_server` on 127.0.0.1:5000 inside the container, it keeps the voices loaded). moloko's wrapper (Apache-2.0) never imports it — only HTTP — like Stockfish and ffmpeg. If Piper's process dies, the wrapper exits so Docker restarts the container. | `rhasspy/piper` (MIT) is archived since 2025 and its successor is piper1-gpl. No maintained OpenAI-compatible Piper server was solid enough to pin (openedai-speech is archived; the others are small one-person images), so a small wrapper of our own (~650 lines with the voice fetcher). |
| 2026-12-04 | **Language routing per sentence**: a sentence with any Cyrillic letter → Russian voice (an English word inside a Russian sentence stays Russian), Latin letters only → English voice, no letters (numbers) → joins its neighbour; neighbours in one language are merged into one Piper call. Parts are joined with `PIPER_SENTENCE_SILENCE` of silence. | Voice mode already sends one sentence at a time, so per-sentence routing costs nothing; mixed replies ("Тесты прошли. The build is green.") read naturally. |
| 2026-12-04 | **Voices** (baked into the image from `apps/tts-piper/voices.lock`: Hugging Face `rhasspy/piper-voices` @ `9642c3d`, SHA-256 of every `.onnx`, `.onnx.json` and `MODEL_CARD`; the build fails on any mismatch; model cards are copied next to the voices). Russian male **`ru_RU-denis-medium` is the default** (dataset CC0, base model rdh CC0 — fine for monetized videos); `ru_RU-dmitri-medium` (CC0 data, base hifi_tts_92 = Hi-Fi TTS, CC BY 4.0 — fine with credit); female `ru_RU-irina-medium` (RHVoice data, model card says "License: Unknown", lessac base — **private use only**); English `en_US-norman-medium` (male) and `en_US-ljspeech-medium` (female), both public domain, trained from scratch. **`ru_RU-ruslan-medium` is not baked** (RUSLAN corpus CC BY-NC-SA 4.0). All are "medium" (22,050 Hz); the only Russian quality on the hub. | The repository is public and the video studio may use this voice in monetized TikToks: the default must be licence-clean. Irina is the only Russian female voice, so roles with a female voice get it in private chat; videos send no voice and get the male default. |
| 2026-12-04 | **Role voice → gender**: OpenAI names coral, nova, shimmer, sage, alloy, marin → female; onyx, echo, ash, ballad, fable, verse, cedar → male; a Piper voice id is used as is for its own language; anything else → `PIPER_DEFAULT_GENDER` (male). `TTS_LOCAL_ROLE_VOICE` (empty = on for Piper, off for Kokoro, which does not know those names). | Roles already store an OpenAI voice; no new setting in the UI. |
| 2026-12-04 | **Formats**: mp3 (LAME through `lameenc`, 64 kbit/s mono — what the backend asks for), wav, pcm; opus/aac/flac → 400 in the OpenAI error shape. No ffmpeg in the image. | The backend only needs mp3; ffmpeg would add ~300 MB. |
| 2026-12-04 | **Measured on this server** (12 threads, no GPU), whole reply synthesized before the answer: «Хорошо, сейчас посмотрю.» (2 s of audio) 0.41 s; a 2-sentence reply (6 s of audio) 0.93 s with `cpus: 4`; 0.34 s / 0.61 s with 6; 0.65 s / 1.89 s with 2. With the machine busy (load average ~5 from other work) the 2-sentence reply took 1.9–2.1 s on 4 CPUs, the short one 0.35–0.46 s. Default `TTS_RU_CPUS=4`, `TTS_RU_MEMORY=1g` (~630 MB with five voices loaded). ONNX Runtime picks its own thread count inside Piper (not configurable without changing Piper). | Voice mode reads phrase by phrase, so the first sound comes after the first sentence: ~0.4 s. |
| 2026-12-04 | **Not checked**: listening by ear to every voice on the owner's phone (samples were saved for the owner), the full voice mode on the deployed server, arm64 build. | Deploys are not run from agent branches. |

## A task opens as a chat; the right panel in every chat (issues #122, #130, 2026-12-04)

| Date | Decision | Reason |
|---|---|---|
| 2026-12-04 | **One screen for chats and tasks** (owner: «убрать отдельную страницу: задача открывается другим видом чата»). `/tasks/{id}` renders `TaskChat` inside the same `ChatScreen` / `ChatFrame` as `/chat/{id}`: the owner's request and notes as bubbles on the right, the agent's answer on the left (its face instead of moloko's logo) with its work and its words, and the chat's own `Composer` on a small `ExternalStoreRuntime` (a note while the task works — «stop» cancels it; continue / reply after). No API change: the thread is built from the task, its events, tool calls and turns. Old `/tasks/{id}` and `/runs/{id}` links keep working. | Owner request. |
| 2026-12-04 | **Data mapping**: a task the chat handed to the agents stays in that chat — under the owner's message the same timeline of the agents' work (folded once their answer is in the chat), the chat's panel shows that task. A task without a chat (`@Агент`, schedules, island, Telegram) is its own chat at `/tasks/{id}`. Voice mode is a conversation with moloko in a chat, so a task's box offers it only when the task came from a chat (it talks there); dictation and voice notes to the agent work everywhere. | An agent answers in minutes — there is nobody to talk to hands-free in a task without a chat; inventing a chat for it would be a hidden side effect. |
| 2026-12-04 | **One header, the right panel** (`ChatFrame`, #130). A chat and a task share a slim header: the name (one line), a task's milk bottle with its percent, room for the chat's star and project (#128, the `actions` slot) and the panel's button. Desktop (≥1024 px): the panel is a column the button folds away (remembered per device: a task's open at first, a chat's closed); narrower screens: a sheet from the same button. The panel never repeats the header (no name in a task's goal unless there is no description, no percent). A task: approvals as short rows that scroll to their card in the conversation (the card with its buttons lives where the agent asks; on a phone the sheet closes first), goal, state (status, times, model, tokens, cost, attempt, schedule, the chat it came from, «Начать заново»), **turns as one line of counts**, changes (snapshots, diff, revert), plan, agents, where they work and the workspace. **No steps, no event log.** A plain chat: the task handed to the agents from it, who answers (role, model, models that answered), memory (whether it learns, what the latest answer used), the project slot, messages / tokens / cost. | Owner request; the approval card twice on one screen was noise. |
| 2026-12-04 | **Steps inline, drawn after Claude Code's transcript** (#130, the owner's reference screenshot replaced #122's tap-to-open rows). A small dot per step (green done, red failed, amber waiting for approval, sky running), no line. A step is a bold label and a short monospace title on one line — «**Терминал** Тесты · 1 упал», «**Запись** validate.ts», «**Кодер:** Совет для программиста» for a part of the Orchestrator's plan — and under it a rounded box with **IN** (the command, the content written, the arguments, a part's assignment) and **OUT** (what came out; a command's output without the sandbox's `exit code 0` / `--- stdout ---` framing). The box shows at once, folded to three lines with a fade; a tap opens it, «Свернуть» folds it. Reads, listings and searches show no box until their line is tapped (their output is the file or the page, not what the agent did). Model turns («Думал 2,1 с · модель · токены · $») and «Думает…» are grey status lines. Labels are in the interface language; the look is the reference's. **Finished work folds** into «12 шагов · 1 мин · 1 ошибка» per stretch between the owner's notes (the notes stay visible: they are messages); running work, or work waiting for the owner, stays open and live. Steps count actions (tool calls, CLI steps, parts), not words or turns. A part's own steps open from its line, unfolded. | Owner request. |
| 2026-12-04 | **Voice mode from the new-chat screen** (owner: «как в ChatGPT»): the round button opens voice mode in the same tap (iOS unlocks sound only there) and creates the chat it talks in; closing opens that chat, or deletes it when nothing was said (a new chat still never leaves empty chats behind). One `useVoiceMode` hook serves the chat, the new chat and the task box. | Owner request. |

## Day planner on the Schedule page (issue #126, 2026-12-04)

- **Wall-clock times.** A block is a local date plus minutes from the owner's midnight (zone of
  "moloko writes first", else of the budget — `memory.prompt.owner_now`), never a UTC moment: a
  plan stays at 18:00 when the owner travels. A block ends by midnight (sleep is "23:00–24:00").
- **Routines are copied lazily.** Reading a day inserts each due routine's copy once (unique
  `(routine_id, day)`); from then on it is an ordinary block. Deleting a copy marks it `skipped`
  (its tombstone — otherwise the next read copies it again); moving it to another day turns it into
  a one-off and leaves a skipped copy behind. Changing or pausing a routine drops only its
  untouched copies from today on (equal `created_at` / `updated_at`).
- **Chat tools ride with the memory tools** (`planner/chat_tools.py`, dispatched by
  `memory/chat_tools.py`): offered where the model runs moloko's tools, in the web chat and
  Telegram. A change needs `quote` = the owner's words from the message being answered, so text
  from memory, files or pages cannot move the day. Agents get no planner tool: the plan is the
  owner's, agents do tasks; `PlannerService` is there if one is needed.
- **Morning plan and evening review** (`outreach/rituals.py`) run in the outreach pass, obey its
  off / pause / quiet hours, once a day, skipped when 3 h late, outside the daily cap (like the
  digest), one priced model call each. Their switches live on the planner page
  (`system_settings` key `planner`) so the outreach settings schema stays as it is.
- Agents' schedules (`/schedules`) are unchanged; the timeline only shows their runs of that day.

## Navigation: one list, favourites, projects (issue #128, 2026-12-04)

| Date | Decision | Reason |
|---|---|---|
| 2026-12-04 | **One scrollable list** of chats and tasks instead of three groups and «Все задачи». *Ждут вас* and *В работе* stay on top (they must never be lost), then *Избранное*, then the rest by local date. Chats and tasks come from their own paged endpoints and are merged in the browser; only rows newer than both lists' loaded edge are shown, so a later page never slides in above what is on screen. | Owner's request: like ChatGPT/Claude. No new "work feed" endpoint: the two lists already page by cursor. |
| 2026-12-04 | **Sections on top of the sidebar** (Office, Schedule, Chess, Videos; Settings only as the gear since 2026-12-05) under *New*, *Search*, *Projects*; the RU/EN switch left the footer for a settings icon (language stays in Settings → Appearance). The schedule is its own section again at `/schedules` (`/office/schedules` redirects). | Owner's reference: moloko's own sidebar with the sections moved up; «надо отделить его от офиса для агентов». |
| 2026-12-04 | **A chat or task has one project** (`project_id` on `conversations` and `tasks`, `projects` table) and a star (`starred_at`), not a link table. A task started from a chat follows the chat. | ChatGPT and Claude put a chat in one project; a link table would add joins and no behaviour. |
| 2026-12-04 | **Project name = `memories.project`.** Renaming or merging a project rewrites the memories' project name; moloko offers the names memory already uses to the model, so memory and projects agree. Deleting a project keeps the memories. | One vocabulary for the owner's projects. |
| 2026-12-04 | **moloko sorts by itself in the worker** (`projects_sort`, every 2 min): a chat quiet for `PROJECTS_IDLE_MINUTES` with at least `PROJECTS_MIN_MESSAGES` owner messages is looked at **once** — one short call of `PROJECTS_MODEL` (→ `MEMORY_LEARN_MODEL` → `CHAT_SUMMARY_MODEL` → default). The answer is an existing project, a new project with the numbers of other recent unsorted chats about the same thing (a new project needs two chats), or nothing. Chats with learning switched off are not read. Budget checked first, the cost goes to the ledger as `memory`; with paid keys off and only paid models, it is skipped. Existing chats of the last 30 days are sorted after the migration. | No embeddings: moloko has them only with an OpenAI-type key, and the owner's only provider is the Claude Code subscription. Once per chat keeps the cost to one ~1–2k-token call per chat and makes the owner's manual move final. |
| 2026-12-04 | **A subscription signed in on the server connects itself** — taken from #124 (`services/subscriptions.py`, merged into this branch). The chat's notice and the first-steps card read one hook (`usePickerModels`). | Root cause of «ИИ-модель ещё не подключена» with Claude Code signed in: the sign-in alone never added models — that took a separate «Подключить» in Settings. |
| 2026-12-04 | **Task links go through `taskHref()` in `lib/routes.ts`** (#131's helper) in the new code. | The task page became a view of the chat; links change in one place. |
| 2026-12-04 | **The star and the project sit in #131's header slot** (`ChatFrame`'s `actions`, `features/chat/chat-actions.tsx`) for chats and tasks alike; the right panel's *Project* section shows the chat's project when it has one. Without a project only the folder icon shows on phones. | One place for them on both screens, as #131 planned; the header is narrow on phones. |

## Usability review fixes (2026-12-05)

| Date | Decision | Reason |
|---|---|---|
| 2026-12-05 | **The interface says «вы»** everywhere: `messages/ru.json`, the built-in chess lessons, and the prompts whose Russian the owner reads (the chess teacher, the game review, the morning and evening messages ask for «вы»). Texts the owner sends to moloko (chips, examples in placeholders) keep their own voice. | Owner's decision: one form of address; the review found ты and вы mixed. |
| 2026-12-05 | **«Память и профиль» is its own Settings section** (`/settings/memory`): the profile, *How to help me*, memory with events and the nightly tidy-up. *Агенты* keeps full access, the emergency stop, the plan check and roles. Old `#profile`, `#help`, `#episodes` links open the new section. | Owner's decision: memory is about the owner, not the agents. |
| 2026-12-05 | **A switched-off provider is named, not reported as «no model»**: when no model is usable but a provider with enabled models is off, `gateway.resolve` raises `provider_disabled` (409, `details.provider_id/provider_name`); a chat pinned to a model whose provider is off gets the same. The web shows «Провайдер … выключен» with a button that turns it on, in the new-chat notice and in the send error. `connect_signed_in` still never turns on a provider the owner switched off. | In prod a signed-in Claude Code with a switched-off provider read «ИИ-модель не настроена. Добавьте провайдера». |
| 2026-12-05 | **Approval cards prefer the backend's `consequences`** for that very call; the generic text per operation is only a fallback, and no longer claims «без сети». | A git push to github.com was shown as «в песочнице без сети». |
| 2026-12-05 | **Error pages**: `app/(app)/error.tsx`, `app/not-found.tsx` and `app/global-error.tsx` in Russian with a way back to the chat; each Settings card has its own boundary (`catchError`), so one broken card no longer blanks the page. | Pages went blank on one missing field, with Next's English error page. |
| 2026-12-05 | **Office roster**: the agents sit beside the map (laptop) or in a row above it (phone). Dragging one onto the map — pointer events, a long press on touch, no library — asks for a task; *Поручить* creates it with the existing `POST /agents/{id}/run`, *Без задачи* creates nothing. A tap opens the agent's settings; a tap on the map still opens its panel. «Новый агент» is a «+» at the end of the roster. No new «in the office» state: every agent is always in the office, and idle already means strolling, so nothing new is stored. | Owner request (item 24). |
| 2026-12-05 | **Desks are picked at random** among the free ones when an agent gets work, and given back when it is idle or done; the old rule gave every agent a fixed desk in list order. | Owner: «садится за случайный свободный стол». |
| 2026-12-05 | **The «С чего начать» checklist is only for an empty moloko**: gone with the first chat or task, or when closed. Closing is remembered per device in localStorage: there is no per-owner store for UI settings, and adding one for a checklist is not worth a migration. | Owner's decision. |
| 2026-12-05 | **The status bar follows the page**: the manifest's `theme_color` is the light background (`#faf9f7`), and `ShellTheme` sets `<meta name="theme-color">` to the page's computed background when the theme or style changes. `black-translucent` is not used: with a light page the white status bar text would be unreadable, and the login page has no safe-area padding. | The PWA status bar showed another colour than the page. |
| 2026-12-05 | **The phone's video editor has one navigation**: the stage strip; a tap on a stage opens its panel (the separate Script / Voice / Video tabs are gone). | Two navigations for the same three panels. |
| 2026-12-05 | **Settings appear once in the desktop sidebar**, as the gear next to the owner's name (`SIDEBAR_SECTIONS`); the phone's «Работа» sheet keeps the Settings tile (the phone has no gear). | Owner's review. |

## Chess opponent: Maia (2026-12-05)

| Date | Decision | Why |
|---|---|---|
| 2026-12-05 | **The opponent in «Играть» is Maia** (CSSLab, Lc0 networks trained on human games of one rating band each), played the way Maia is meant to be used: `go nodes 1`, the network's most likely human move, no search, no temperature (the Maia README recommends none; it varies openings with books, which we do not add). Levels 1–6 = maia-1100, 1300, 1400, 1500, 1700, 1900, shown as «≈1100»…; 7 = Stockfish `UCI_Elo` 2200, 8 = full Stockfish, shown as «Движок». **Stockfish stays the teacher**: verdicts, arrows, `/v1/facts`, the review, hints, plans and the comment on the opponent's move do not change. | Weak Stockfish (`Skill Level`, `UCI_Elo`) plays well and then blunders at random — nothing like a human. Maia makes the mistakes a player of that rating makes (it matches human moves ~50 % of the time), so the owner trains against the mistakes he will meet. |
| 2026-12-05 | **Lc0 v0.32.1 built from the pinned tag** (commit checked) in a build stage of the chess image: CPU `blas` backend on Eigen, no `-march=native`. Maia weights downloaded from a pinned `CSSLab/maia-chess` commit, each SHA-256 checked; only the six bands the levels use. One Lc0 process in the chess container (own pool, started on the first move), network switched with `setoption WeightsFile`, `NNCacheSize` 1000. | Lc0 publishes no Linux binary. At one node a move is ~6–8 ms warm (≤60 ms for the first move after a network load) on the i5-12450H; Lc0 adds ~50 MB, the container stays at ~590 MB of 768 MB, so the limit is unchanged. A separate pool means a long analysis never delays the opponent's move. |
| 2026-12-05 | **Maia-2 not used.** One PyTorch model conditioned on rating (MIT), but it needs Python + PyTorch in the chess image (hundreds of MB) and its weights are fetched from Google Drive at run time, with no pinned release to check. Maia-1 through Lc0 is a 1.3 MB file per band and the engine pattern we already have. | Simplest thing that works on this CPU. |

## Local embedding model for search: `embed` (2026-12-05)

| Date | Decision | Reason |
|---|---|---|
| 2026-12-05 | **Search by meaning without a paid API**: optional service `embed` (compose profile `embed`, port 8300, internal network only) = Hugging Face text-embeddings-inference, official CPU image `cpu-1.10.1` pinned by digest, serving **BAAI/bge-m3** (MIT, multilingual, 1024 dimensions) from its ONNX weights. The backend (`app/services/embed.py`, `EMBED_URL`) speaks its OpenAI-compatible `/v1/embeddings`. Same pattern as `stt`: the local model first, else the owner's OpenAI-type provider; calls go to Costs as `local`, cost 0. | Prod had 33 chunks and 0 embeddings: embeddings came only from a paid provider, and the owner keeps `ALLOW_PAID_API_KEYS=false`. |
| 2026-12-05 | **The model is downloaded by a one-off job** `embed-models` (the same TEI image, `infrastructure/embed/download.sh`: pinned Hugging Face commit, every file SHA-256 checked) into the `embed-models` volume on its own network `embed-download`; `embed` has no internet (`HF_HUB_OFFLINE=1`), runs as uid 10001 on a read-only filesystem and waits until the download is complete. Its healthcheck is healthy while the download runs (like `stt`), so `deploy.sh` does not wait for 2.3 GB. | Keep the serving container offline; no image of our own to build. |
| 2026-12-05 | **Chunks carry their model's tag** (`search_chunks.model`: `local:BAAI/bge-m3`, or the provider's model name as before). A query is compared only with chunks of the same tag and the same vector size (`vector_dims`); a changed model re-embeds every source (the indexer already compared `(hash, model)`). Chunks without vectors get them once the local model is ready, at most `SEARCH_EMBED_CHUNKS_PER_PASS` (32) chunks per 30-second pass; each source is committed on its own. | No mixed vector spaces; a backfill on a CPU model (~1.8 s per 1200-character chunk) never holds the worker or a long transaction. |
| 2026-12-05 | **A configured local model that is down pauses vectors; it does not switch the index to the provider.** The index keeps its local vectors and re-indexes only changed text (without vectors until the model is back). A query may still use the provider, but only finds chunks of the provider's tag. | Switching to the provider and back would re-embed everything twice and cost money. |
| 2026-12-05 | **Still no vector index (HNSW).** The column has no fixed size, an HNSW index would need a fixed-size expression index per model, and every query filters by owner, scope and model, which an approximate index answers poorly. Exact search is fine for a personal index (tens to a few thousand chunks). | Simplest correct option; revisit past ~50 000 chunks. |
| 2026-12-05 | **GigaAM v4 in front of Whisper** (`apps/stt`, `STT_RU_ENGINE=gigaam` by default): Sber's GigaAM v4 (MIT) with the e2e RNN-T head (punctuation, capitals, digits), int8 ONNX via onnx-asr (MIT) on ONNX Runtime. Measured on the server (i5-12450H, P-cores 0-7, 8 threads, synthetic Piper speech): 0.11–0.15 s per 2–4 s phrase against 4.1–4.6 s for Whisper large-v3-turbo; a 73 s recording in 2.0 s. RSS ~0.5 GB against ~2.1 GB. | The owner wants dictation under 1 s; Whisper pads every clip to a 30 s window. |
| 2026-12-05 | **v4, not v3.** v4 (released 2026-11-27) is trained on Russian *and* English (model card: Russian WER 6.0 % vs 9.5 % for v3, "Synth IT terms" 5.1 % vs 15.3 %; English on par with Whisper large-v3). On our clips v3 wrote English as gibberish ("Please Open appol Requast") and v4 exactly. v4 is on onnx-asr's main branch, not in a PyPI release yet, so `onnx-asr` is pinned to commit `0f2e6ef` (uv git source; the stt image's build stage gets `git`). Switch to the PyPI release when it has v4. | Quality on mixed Russian/English speech is the point of the change. |
| 2026-12-05 | **No language detection for ru/en.** Measured options: Whisper `tiny` detect_language 0.18 s (correct on all 9 clips), `base` 0.3–0.5 s (one clip at p=0.44); GigaAM v4 itself needs none — it writes Russian in Cyrillic and English in Latin. So: `language` ru/en, or `STT_LANGUAGES` within {ru, en} → GigaAM; any other language, an empty list (any language) or word timestamps → Whisper. The reported language is the script of the text (more Latin than Cyrillic letters → en). | Zero added latency, no extra model in memory. |
| 2026-12-05 | **ONNX Runtime without spinning** (`session.intra_op.allow_spinning=0`). The RNN-T decoder makes many tiny calls; with spinning worker threads one phrase took 0.50 s, without — 0.13 s (the CTC head: 0.16 s, slightly worse text). | Measured; same public option for all three sessions. |
| 2026-12-05 | **Whisper loads on demand and unloads when idle** (GigaAM mode): first caption/other-language request loads it (3.3 s on the server; that first request took 10 s with word timings), `STT_WHISPER_IDLE_SECONDS` (600) without use frees it (`gc` + `malloc_trim`; container 2.16 GiB → 0.50 GiB measured). `/health` adds `engines` (`gigaam`/`whisper`: `loaded` / `loading` / `unloaded`); unloaded is not an error, `status` stays `ready`. A Whisper request before its model is downloaded is a 503 `not_ready`. | Owner: Whisper should not sit in RAM once GigaAM handles Russian. |
| 2026-12-05 | **Dev terms dictionary** (`apps/stt/stt_server/terms_ru.tsv`, `STT_TERMS=1`): whole uninflected Cyrillic forms → Latin ("пул реквест" → "pull request", "клод код"/"клодкод" → "Claude Code", "докер компоуз" → "Docker Compose", "в мейн" → "в main"). GigaAM only; Whisper keeps its `prompt`. Inflected forms ("в гитхабе") are left alone rather than producing "GitHubе". | v4 already writes many terms in Latin; the list catches the common rest without touching ordinary Russian. |

## Pictures for Claude Code and Codex; iPhone HEIC photos (2026-12-05)

| Date | Decision | Why |
|---|---|---|
| 2026-12-05 | **Claude Code sees the owner's pictures as image blocks**, not as files: with pictures the `claude-code` service runs the CLI with `--input-format stream-json` and writes one user message to stdin — the prompt's text, then "Picture N:" and a base64 `image` block per picture — with `client_composed: true` (no `@file` expansion, no slash commands). Checked against the pinned CLI 2.1.331 in a throwaway container: it accepts the message and keeps the image block (`--replay-user-messages`). Without pictures the prompt stays plain text on stdin, as before. Same `--permission-mode`, `--setting-sources user`, environment and API-key guard. | The owner attached a photo and Claude Code asked him to put it into a folder. Image blocks reach the model as through the API; temp files + the Read tool would need a writable folder the CLI may read, and a model that decides to read them. |
| 2026-12-05 | **Codex sees them too**: app-server mode sends each picture as a `{"type": "image", "url": "data:…;base64,…"}` input of `turn/start` (schema of the pinned codex-cli 0.166.0); `CODEX_MODE=exec` writes them into a fresh `/tmp` folder (tmpfs, never the workspaces), passes `--image=<file>` (after `resume` when resuming: its own option) and removes the folder after the run. | Replaces " [attached a picture you cannot see here]". |
| 2026-12-05 | **Which pictures**: the chat already chooses them provider-neutrally (the new message's pictures + the last `CHAT_CONTEXT_IMAGES` (4) of the conversation, `services/chat._for_model`); the CLI prompt numbers them where they were attached and sends them newest first within 20 MB of base64 (an older one beyond that is named "not sent again"). Both services accept bodies up to 32 MB (was 2 MB) and check every picture (PNG, JPEG, GIF, WebP; real base64; ≤ 100). | The same pictures as the API path; one request stays under Anthropic's 32 MB request limit. |
| 2026-12-05 | **HEIC photos are recognised from their bytes** (`ftyp` box with an HEVC brand: `heic`, `heix`, `heim`, `heis`, `hevc`, `hevx`, major or compatible) and always get a **JPEG copy** (≤ 1568 px long side, ≤ 3.5 MB, like other big pictures), made in the same sandboxed child process (time and memory limits, no secrets in its environment) with **pi-heif** 1.4.0 (decoding only: libheif + libde265; not pillow-heif, whose wheels also carry the x265 encoder, GPL-2.0) and **Pillow** 13.0.0; the frame then goes through the existing PyAV JPEG encoder. Tiled iPhone photos (512×512 grid) and libheif's rotation are handled by libheif. The pixel limit (`CHAT_IMAGE_MAX_PIXELS`) is checked from the header before decoding. The chat page is served the JPEG copy (few browsers show HEIC); `?original=true` downloads the HEIC. A task file (`POST /tasks/{id}/files`) that is HEIC gets `inbox/<name>.jpg` next to it, and the answer names the copy. | iPhones upload HEIC unless the page forces JPEG; no model API takes HEIC. FFmpeg's HEIF support in PyAV gives one tile of a grid, not the photo. |

## Photos in the chats with agents (2026-12-05)

Owner: «надо сделать так чтоб в чат с агентами можно было отправлять фото».

| Date | Decision | Why |
|---|---|---|
| 2026-12-05 | **A picture for an agent is a file in its task's `inbox/`, named by its path** — on the task (`extra.files`: named in its prompt; `extra.pictures`: sent as images), on an owner note (`pictures`), on a reply (`TaskContinue.pictures`, also added to the task's lists), on a plan part (`SubtaskSpec.pictures`), in a saved conversation (`ImagePart.ref`, `"pictures"` in `run.state.messages`). The bytes are read only for the request that sends them (`services/task_pictures.py`): a file that fits goes as is, a bigger one or HEIC as a JPEG copy made in the sandboxed child process (as the chat's), the newest first within `CHAT_IMAGES_PER_REQUEST` and 20 MB of base64; one that is gone or not a picture is left out (the text still names its path). Paths the client sends must be a picture right in the inbox (links out of it do not count), else `422 not_a_picture`. | One copy of the photo, where the agents' own tools find it too; run state stays small (base64 in `agent_runs.state` would be rewritten every step). |
| 2026-12-05 | **How they reach each runtime**: moloko's loop and the Orchestrator — image parts of the user message (Anthropic blocks, OpenAI-type `image_url`; a text-only OpenAI-type model gets the note instead, as in the chat), re-sent with the conversation like any message; Claude Code and Codex — the #142 image input of the turn (`images` of `/v1/run`): the task's pictures with the first turn, a note's with the turn that carries the note. Codex steers notes into a running turn as text only, so a note with pictures waits for the next turn instead. A continued attempt with a saved conversation keeps its earlier pictures and gets the reply's with the continuation note; a fresh one gets all the task's pictures in its first turn. «Начать заново» copies `extra.files` into its fresh folder. | The same pictures whatever model the agent has. |
| 2026-12-05 | **From the chat**: `POST /tasks` and `POST /runs` (`@Агент …`), `POST /chats/{id}/handoff` («Передать агентам» under an earlier message) and the chat's own `[[agents]]` take the message's `attachment_ids`: the files are copied into the new task's inbox before it starts (HEIC also as JPEG), the chat keeps showing them with the message. The auto hand-off no longer skips messages with files. | The owner attaches a photo and asks for work: the agents must get the photo, not only the words. |
| 2026-12-05 | **Agents and parts**: the Orchestrator sees the owner's pictures (task + notes) when it plans and lists for each part the ones it needs (`"pictures"` in the plan, only `inbox/<name>` kept); the part's agent gets those as images (the parts share the root task's folder). Notes the owner writes to the whole task reach every part at work with their pictures. **Not done**: `agent_ask` / `agent_tell` between agents carry no images — an agent can name an `inbox/` path and the colleague opens the file with its own tools; the office's «Поручить» popup (a one-line title) and the island take no files. | Keep it simple: the paths already work as references, and the Orchestrator decides what matters for each part. |

## Agents see and show pictures (2026-12-16)

| Date | Decision | Why |
|---|---|---|
| 2026-12-16 | **A tool shows the model a picture through `BaseTool.pictures(args, output)`**: workspace paths derived from the saved call (`view_image`: its `path`; `browser_screenshot`: its own «Screenshot saved:» line), put on the tool's message as `ImagePart` refs and read like the owner's photos (`with_pictures`, any picture inside the workspace, no `..`, no links), only the latest `AGENT_TOOL_IMAGES` of them per request. No column: a resumed run derives them from the `tool_calls` row again. Each adapter places them: Anthropic inside the `tool_result`, OpenAI-type in one user message after the turn's tool results (tool messages take text only), a text-only model gets the note. The budget's worst case counts pictures (`image_tokens`: width × height / 750, Anthropic's estimate). Claude Code and Codex use their own image tools on the folder. `view_image` is always allowed (like `work_read`): it reads only the agent's own folder. | The owner asked that agents see screenshots and pictures; storing bytes in the run state would bloat every checkpoint. |
| 2026-12-16 | **An answer shows only pictures from its task's folder**: `![…](path)` in an agent's answer is drawn through the authenticated `/workspaces/{id}/raw` (type from the bytes, name must agree, PNG/JPEG/WebP/GIF/PDF, never SVG; `nosniff`, a sandboxing CSP); any other image address becomes a plain link, never loaded by itself. | Model output is untrusted: an image that loads from any address can carry data out of the page (`?q=…`) after a prompt injection. |

## «Войти через GitHub»: OAuth device flow (2026-12-05)

| Date | Decision | Reason |
|---|---|---|
| 2026-12-05 | **Sign in with GitHub via the OAuth device flow, against the owner's own OAuth App** (owner: «а нельзя ли войти в гитхаб аккаунт просто чтоб он сам мог что то изменять»). The device flow needs only a Client ID, no secret and no callback URL, so it works behind Tailscale with no public address: moloko shows a code, the owner types it on github.com/login/device (from the phone too). moloko never ships or borrows a Client ID (not the GitHub CLI's, not anyone's): the owner registers one OAuth App once, and pastes its Client ID in Settings (a system setting, no `.env` edit) or sets `GITHUB_OAUTH_CLIENT_ID`, which wins. The token goes where the PAT goes (the GitHub integration row, encrypted), so every GitHub tool, the GitHub MCP server and Codex use it unchanged; the PAT stays as «Альтернатива: токен». | No hand-made tokens; a Client ID is public, so storing it unencrypted is fine. |
| 2026-12-05 | **An OAuth App, not a GitHub App.** A GitHub App would also have to be installed on each account or organisation. Cost: `repo` is coarser than fine-grained permissions (every repository the account can reach). moloko's own allow-list and the approval of every write still apply. (The first version also counted on OAuth App tokens never expiring; see 2026-12-16.) | Simpler and still safe for one owner. |
| 2026-12-16 | **Expiring sign-ins are renewed by the worker, and the owner is told each time** (owner: «один раз войду, и moloko будет продлевать доступ… пока я сам не выйду»). New OAuth Apps now get 8-hour tokens with a 6-month refresh token by default, and the sign-in died 8 h after it was made while the card still said «ok». The refresh token is kept encrypted next to the token (`config["refresh"]`), and a cron job renews the token `GITHUB_REFRESH_BEFORE_SECONDS` before it ends; device-flow tokens renew with the Client ID alone, no secret. Each renewal spends the old refresh token, so it runs under the integration row's lock and re-checks it is due; the new pair is committed with a notice marker, and the notice is sent in a second transaction that clears the marker, so a crash neither loses the new tokens nor sends twice. GitHub refusing (`bad_refresh_token`) ends it: status error, one message «войдите заново». An expired token is never sent (`access_for` returns none). `GITHUB_RENEWAL_NOTICES=failures` keeps only the failure messages. Tokens without `expires_in` are untouched. | One sign-in lasts until the owner signs out or revokes it; state stays honest. |
| 2026-12-05 | **Scopes `repo workflow`, nothing else.** `repo`: private repositories, contents, issues and pull requests, read and write. `workflow`: commits that touch `.github/workflows` (otherwise GitHub refuses them). No `read:org`: repositories in organisations are reached through `repo`, and the tools never list teams or memberships. An organisation that restricts OAuth Apps must approve the app on GitHub first. | Least privilege that still lets agents commit and open pull requests. |
| 2026-12-05 | **The worker polls, not the browser.** The flow's state is in the integration row (`config["device"]`; the device code encrypted), and a 5-second cron job takes each pending sign-in no sooner than its `next_poll_at`, so `interval` and `slow_down` (+5 s, or GitHub's new interval) are respected. A page reload, a second device or a worker restart see the same state, and the page only refetches while a sign-in is pending. The answer is written under a row lock and only if the sign-in is still the same one (`device.id`), so «Отмена» or a new start while GitHub answers is not overwritten. GitHub unreachable = try again after the interval; `expired_token`, `access_denied` and other errors end the sign-in and say so. | Recovery without the browser (invariants 3 and 9). |
| 2026-12-05 | **Exactly two more GitHub URLs, pinned in code**: `https://github.com/login/device/code` and `https://github.com/login/oauth/access_token` (`app/integrations/github_oauth.py`), like `api.github.com`. The link shown to the owner is always `https://github.com/login/device`, whatever GitHub's answer says. The API and worker reach GitHub directly on the `edge` network; the `egress` proxies are for sandbox and browser containers only and need no change. The page's CSP adds `https://avatars.githubusercontent.com` to `img-src` for the account's avatar. | No setting can redirect a device code or token. |
| 2026-12-05 | **«Выйти» forgets the token; it does not revoke it on GitHub.** Revoking an OAuth grant through the API needs the app's client secret, which moloko does not have. The confirmation says where to revoke it (github.com → Settings → Applications → Authorized OAuth Apps). | No secret kept just for this. |
| 2026-12-05 | **«Все мои репозитории» is the existing empty allow-list**, shown as a checkbox; unticked, at least one repository is required. The GitHub card now explains «Одобрить и больше не спрашивать» per repository, which already exists (standing approvals), so the owner finds how to let moloko change a repository on its own. | No new permission machinery. |

## GitHub in the chat (2026-12-05)

The owner asked the chat (Claude Code) about his repositories and got «нет доступа к вашему
GitHub: gh не авторизован… GH_TOKEN нет». GitHub was connected (status ok). Cause: a Claude
Code chat answer runs the CLI with its own tools (Bash, gh, git) in the claude-code container,
which never had the GitHub token (Sprint «Claude Code»: «Not in this sprint: the owner's GitHub
token for Claude Code's git/gh»); it got no moloko tools either (`runs_app_tools` is false for
CLI providers), and the prompt said nothing about GitHub except that the agents «work in GitHub
repositories». So the model probed `gh auth status`, failed, and reported no access.

- **Reads in the chat go through moloko, not through a credential in the CLI.** The token must
  not be readable by the model, written to a file or the environment, or reach a log. A git
  credential helper or `GH_TOKEN` (what Codex had until 2026-12-10) gives the model's shell the
  token itself;
  a helper is one `git credential fill` away. Instead the backend serves the agents' GitHub
  **read** tools (`integrations/github_read.py`, shared with `tools/builtin/github.py`, plus new
  `github_list_pulls` and `github_get_pull` with CI checks) through one narrow dispatcher,
  `services/chat_github.py`: a whitelist, the schema check, the per-repository allow-list, an
  audit row (`chat.github_read`: tool and repository, no content), output fenced as untrusted.
- **Claude Code reaches them over MCP.** For each chat answer the backend mints a key
  (`mcc_…`: owner + expiry, HMAC with `SECRET_KEY`, `CHAT_MCP_TOKEN_TTL_SECONDS` = 900) and
  sends it with the run; the claude-code service gives the CLI `--mcp-config` with one HTTP
  server, `CHAT_MCP_URL` (`http://backend:8000/api/v1/chat-mcp` over the existing internal
  `claude-code-rpc` network), and `--strict-mcp-config`. The endpoint (`api/v1/chat_mcp.py`) is
  the tool part of MCP's Streamable HTTP transport (JSON answers, no SSE), bearer-only like the
  IDE bridge, exempt from CSRF. The key is visible to the model's shell (process arguments), so
  it is made worth little: it opens only these read tools, for that owner, for 15 minutes, and
  is redacted from the service's stderr. Checked against the pinned CLI 2.1.331: `claude mcp
  list` connects with a key and reports 401 for a wrong one. Hand-rolled (≈100 lines) rather
  than mounting the `mcp` package's server in the API: no second app, nothing to stream.
- **API models get the same tools in the chat's own loop**, riding along with the memory and
  planner tools (`ChatMemory.github`), so they share the dispatcher. They come only while the
  memory tools are on (`CHAT_MEMORY_TOOLS`); Telegram gets them too. Claude Code's key opens
  the memory and planner tools too when the answer is bound to it (see «Memory v3: memory
  tools in the chat»).
- **Writes go to the agents, not to approval cards in the chat.** The chat already hands work to
  the Orchestrator by itself (`[[agents]]`, owner 2026-11-03); approvals are bound to a run's
  tool call (`tools/runner.py`: arguments hash, «Одобрить и больше не спрашивать» per agent and
  repository) and the chat has no run. So creating issues, comments, branches, commits and PRs,
  and code work (cloning private repositories included: `github_checkout` downloads on the
  server with the token), become a task; publishing still asks the owner.
- **The prompt says what is true** (`chat_github.instruction`): connected as @login, which
  repositories, read with the github_ tools, never with gh/git/curl, never conclude «no access»;
  changes → agents. Not connected / switched off / refused on the last check: say so and where
  to fix it (Настройки → Интеграции → GitHub → «Войти через GitHub»). Voice mode keeps no tools
  (a process started ahead, `--tools ""`): it says it will look in the chat or hand it to the
  agents. `CHAT_GITHUB_TOOLS=false` keeps the honest prompt and drops the tools.
- **The prompt alone was not enough** (2026-12-09): with GitHub connected, a chat answer still
  ran `gh auth status`, looked for `GH_TOKEN`, `~/.ssh`, and told the owner «доступа нет». A
  chat run (`partial`) now gets `--disallowedTools "Bash(gh *)" "Bash(git *)" "Bash(ssh *)"`
  (a deny holds under `bypassPermissions`); agents' tasks keep git through the proxy.
  The same day the chat handed «проверь доступ к GitHub» to the agents, and the Orchestrator's
  plan call — through the same CLI, with its shell and without moloko's tools — probed again
  and answered «нет доступа». Now only a chat answer (`ChatRequest.chat`: the web chat and
  Telegram) gets the CLI's own tools; every other request through Claude Code (plans,
  summaries, memory) is a plain reply (`own_tools: false` → `--tools ""`). The hand-off
  prompt no longer lists reading GitHub as the agents' work.
- **Codex in the chat** gets the same reads over MCP (`mcp_servers.moloko` in the run's config,
  2026-12-10); it no longer has the owner's token.
- **Gap (closed below, «Private repositories for Claude Code tasks»):** an agent's task run *by
  Claude Code* still had no GitHub credential and no moloko tools, so it could not clone a
  private repository.

## Private repositories for Claude Code tasks (2026-12-05)

Closes the gap above: an agent's task that Claude Code runs clones, fetches and pushes the
owner's repositories (private ones included) with plain `git`, opens pull requests, and the
GitHub token never reaches the CLI — not its environment, prompt, files or logs.

- **A git HTTP proxy on the backend, not git operations done for the agent (MCP `github_clone`/
  `github_push_branch`).** With the proxy the agent keeps ordinary git: clone, status, diff,
  commit, fetch, rebase and push work the way the model knows, in its own workspace, and only the
  one thing that needs the token — talking to github.com — crosses into moloko. Server-side git
  operations would need moloko to run git against the workspace volume, re-implement fetch/push
  options as tool arguments and still leave the model's own `git` without credentials. A
  credential helper that hands out a short-lived GitHub credential was ruled out: whatever the
  helper returns is readable by the model (`git credential fill`), and OAuth App tokens cannot be
  narrowed to one repository or one hour.
- **How git gets there.** `/v1/run` of the claude-code service takes `git: {url, key, name}`;
  the service puts git settings in that run's environment (`GIT_CONFIG_*`, git ≥ 2.31). Codex
  tasks get the same since 2026-12-10, through Codex's `shell_environment_policy.set` (Codex
  builds each command's environment itself and drops names like `*KEY*`/`*TOKEN*`; the
  app-server is one long-lived process, so the settings travel in each thread's `config`):
  `url.<AGENT_GIT_URL>/github.com/.insteadOf` for `https://github.com/`, `git@github.com:` and
  `ssh://git@github.com/`, and `http.<AGENT_GIT_URL>/.extraHeader = Authorization: Bearer mgt_…`
  for that URL only; the owner's GitHub login as commit author; `GIT_TERMINAL_PROMPT=0`. Nothing
  is written to a file: the clone's `.git/config` keeps `https://github.com/…`, and the key is in
  a header, not the URL, so it is not in git's messages or the access log. `GH_TOKEN` and
  `GITHUB_TOKEN` are stripped from the CLI's environment, and `mgt_…` is redacted from stderr.
- **The task key** (`services/agent_github.py`): `mgt_` + owner, task, run, expiry, HMAC with
  `SECRET_KEY` (its own purpose string, so a chat key `mcc_…` never passes), minted for each CLI
  turn, `AGENT_GIT_KEY_TTL_SECONDS` = 7200. It is checked on every request together with the
  task: its run must be the task's current run and both must be `running` — a finished, paused,
  failed or cancelled task ends its key at once. The model can read the key; it is worth only
  that task's GitHub and the owner's work history through moloko's rules while the task runs.
- **The proxy** (`api/v1/agent_git.py`, `/api/v1/git/github.com/OWNER/REPO/…`): git's smart HTTP
  only (`info/refs`, `git-upload-pack`, `git-receive-pack`), github.com pinned in code
  (`integrations/github_git.py`), the token added as Basic auth upstream, answers streamed back.
  Bearer-only and CSRF-exempt like the chat's MCP; errors are `text/plain`, which git prints as
  `remote: moloko: …` (a missing, forged or expired key is a 401 like every route without its credential; `GIT_TERMINAL_PROMPT=0` keeps git from asking). Clone and fetch: with the token for repositories in the owner's
  allow-list; any other repository is fetched **without** the token, so public repositories still
  clone (the rewrite catches every github.com URL) and private ones stay closed. Each
  `info/refs` leaves an `agent.git` audit row (repository, service, allowed).
- **Push = an approved operation.** The proxy reads the ref updates at the head of the
  `git-receive-pack` request (pkt-lines up to the flush, ≤ 1 MB; the pack streams on after) and
  turns them into one operation, `github_push {repo, branches: {branch: commit}}`. Only
  branches; deleting a branch and pushing tags are refused; a repository outside the allow-list
  is refused. The operation goes through `authorize()` like any tool call, with one addition:
  `permission="github_commit_files"` — whether the agent may publish at all is its permission for
  `github_commit_files` (allowed tools, the owner's per-tool «deny»/«approve»), since a push is the
  same act done another way; `github_push` is not in the registry, so no model is ever offered it
  as a tool. It is `sensitive`: full access allows it, `restricted` denies it, otherwise it needs
  the owner — an approval card bound to the exact branches and commits, or a standing approval
  («Одобрить и больше не спрашивать») for the repository (`standing.scopes` already scopes every
  `github_*` tool by `repo`). A `tool_calls` row records every push (denied, waiting, succeeded,
  failed) and `audit_logs` the decision and the outcome.
- **The push does not stop the task.** A native run stops at an approval and is re-queued by the
  answer (`tools/runner.py`); a Claude Code turn is one CLI process that cannot be suspended. So
  the proxy waits up to `AGENT_GIT_APPROVAL_WAIT_SECONDS` (60; the CLI's own command timeout is
  about two minutes) for the owner's answer and otherwise answers the push like a server hook
  does: `! [remote rejected] fix -> fix (Waiting for the owner's approval in moloko. …)`. The
  task stays `running`; the card is in «Одобрения» and the push notification goes out as usual
  (`approval.required`). Pushing the same commits again reuses the same card (no new card per
  try) and goes through once it is approved (the approval is used once); approving with
  «больше не спрашивать» also lets that push through outright and marks the card used. A
  rejected push stays rejected until the commits change. `_resolve` re-queues only tasks in
  `waiting_approval`, so answering such a card never touches the running task. The prompt tells
  the model exactly this (go on, push the same commits later, never rewrite them meanwhile).
- **Pull requests and new repositories over the task's MCP.** The same key opens
  `api/v1/chat_mcp.py` for the task: the chat's GitHub read tools plus the agents' other GitHub
  tools (pull requests, repositories, issues, reviews, CI, merge, `github_api`; through
  `authorize()` → the same card/standing/wait gate → `tool.run`). gh stays signed out on purpose.
  Every CLI task gets this MCP and a key, GitHub or not, for `work_search` / `work_read` (same
  gate); the GitHub tools are listed only when GitHub is on.
- **The prompt** (`agent_github.instruction`) says what is true: connected as @login, which
  repositories, clone with `git clone https://github.com/OWNER/REPO.git`, never gh auth, tokens,
  SSH keys or credentials in URLs; push to a new branch; approvals as above; PRs with
  `github_create_pull_request`. Not connected / off / refused: say so and where to fix it.
  `AGENT_GIT_URL=` (empty) turns it off.
- **Not covered:** a force push is not told apart from a normal one (GitHub's branch protection
  is the guard for the default branch; the card shows the exact commits); git LFS objects go to
  GitHub's LFS host, which the proxy does not serve.

## Creating GitHub repositories (2026-12-09)

The owner asked the chat to create a repository; moloko had no tool for it, so the model probed
`gh auth status` and answered «нет доступа», though GitHub worked.

| Date | Decision | Reason |
|---|---|---|
| 2026-12-09 | **`github_create_repository` is `sensitive`, private by default, and joins a non-empty allow-list.** The owner approves every new repository (no «больше не спрашивать»: there is no repository to scope it to); `private` defaults to true (owner: private unless asked for public); the repository starts with a README (`auto_init`). When `allowed_repos` is not empty, the new `owner/name` is added to it (`IntegrationService.allow_created_repo`, audited as the agent). The chat and task prompts say plainly «moloko cannot do that yet» for GitHub actions without a tool, never «no access». | A private repository can be made public later, not unseen. Without a first commit the Git Data API (`github_commit_files`, pull requests) has no branch to build on. Without the allow-list entry the agent could not push to the repository it just created. |

## Agent CLIs as runs of moloko: who, restarts, stops, time (2026-12-10)

Codex and Claude Code do an agent's task with their own tools in their containers, outside
`tools/runner.py`. Four things followed from that and were wrong.

- **Only an agent with «Полный доступ» works with a CLI model** (`tools/policy.check_cli_model`).
  The CLI's shell, files and web cannot be limited by `allowed_tools` or the autonomy level, so a
  CLI model quietly gave any agent full access. Now assigning one to an agent without full
  access is refused (`cli_model_needs_full_access`, the agent form says why next to the model),
  a run of such an agent fails with that code before the CLI is called (full access can be taken
  away after the model was chosen), and the Orchestrator lists CLI models only when some agent
  may use them, naming those agents; a pick for any other agent falls back to its own model,
  and a new agent it creates gets the default model instead. The Orchestrator itself may use a
  CLI model: its calls are plain replies (`ChatRequest.chat` false → Claude Code `--tools ""`,
  Codex without shell or web search in a read-only sandbox). Under full access a push or a pull
  request through moloko's gate is allowed like any sensitive tool; the owner's per-tool
  «спрашивать» (`github_commit_files`, `github_create_pull_request`) still asks.
- **A turn in flight is marked.** Each CLI turn sets `run.state.in_flight` (`cli`,
  `side_effects`, `resumable` once the CLI named its session or thread) and clears it when the
  turn ends. After a restart or a pause in the middle of a turn the run goes on in the same
  session with a short note («Работа была прервана перезапуском…»), never the task again —
  pushes, pull requests and new repositories would happen twice. Without a session the outcome
  is unknown: the task waits for the owner (`unknown_outcome`, recovery or the driver), and
  resuming it sends the task again on the owner's word.
- **Stop and pause reach a silent CLI.** The event stream is read under `RunControl.guard`, so a
  long command that prints nothing no longer keeps the run going; leaving the stream closes the
  connection and the service ends the CLI.
- **One time limit.** A task's time is `RUN_TIMEOUT_SECONDS` (or the agent's stricter limit),
  measured across pauses and restarts for every runtime: a CLI run saves its time with each step
  and when it stops. `CODEX_RUN_TIMEOUT_SECONDS` and `CLAUDE_CODE_RUN_TIMEOUT_SECONDS` only bound
  one CLI process in its service (a chat answer, one turn) as a backstop; they never lengthen a
  task.

## The owner's values for .env switches (2026-12-10)

| Date | Decision | Why |
|---|---|---|
| 2026-12-10 | **Background models and several switches have a per-owner value** in one `system_settings` row (`app/services/owner_settings.py`, Settings → ИИ-модели → Фоновая работа); absent = the `.env` value. Code reads them through `owner_settings.effective(db, user_id, settings)` where a request or job uses them (the `*_target` model pickers, the switch checks), never through the global `Settings` alone. A new owner-facing switch joins that list, or it is invisible from the phone. `ALLOW_PAID_API_KEYS` in `.env` stays a ceiling: the owner's value can only switch paid keys off, enforced in `ensure_within_budget` before every model call and in the providers API. The approval lifetime is bounded to 5 minutes … 7 days. | The owner runs moloko from the phone and could neither see nor change these. |

## Updating an agent from its template (2026-12-13)

| Date | Decision | Why |
|---|---|---|
| 2026-12-13 | **An agent made from a built-in template remembers its key and the template's fingerprint (`agents.template_key`, `template_version`; `app/agents/templates.fingerprint`, a hash of prompt + tools).** An update is offered when today's fingerprint differs from the stored one *and* taking it would change the agent. Taking it replaces exactly `allowed_tools` and `system_prompt`; everything else the owner set stays. Declining stores the fingerprint without changing the agent, so the next template release is offered again. Apply and decline carry the version the owner looked at and are refused if the template changed in between. Both write an `agent.updated` event and an audit row (`agent.template_applied` lists the tools added and removed). Agents made before 2026-12-13 got their key from their `agent.created` audit row; their version is unknown, so a differing template is offered once. Own templates are not tracked: they are a copy of the owner's own agent, moloko never ships a new version of them. | Agents never received new template tools (`skill_read`, `video_render`). Comparing contents alone would nag forever about tools the owner removed on purpose; the fingerprint marks "moloko changed the template", not "the agent differs". New tools widen what an agent may do, so it happens only on the owner's click and is audited. |
| 2026-12-14 | **Codex and Claude Code go out only through a proxy** (audit: a prompt injection read by the CLI could reach the home network, Tailscale and the server). Each CLI service sits on two internal networks: its `*-rpc` (backend, worker) and its `*-egress`, whose only other member is the new **`egress-cli`** (same code as `egress`: `app/sandbox/egress.py`). `HTTP(S)_PROXY` in the services point at it; `NO_PROXY=backend,…` keeps moloko's git proxy and MCP endpoint direct. The proxy allows any public host on 80/443 (owner, 2026-12-14: the CLIs keep open internet) or only `CLI_EGRESS_HOSTS` when set (then HTTPS only, SNI checked); no per-connection byte limit (`EGRESS_MAX_BYTES=0`: a run keeps one connection to its provider for an hour), idle 900 s, 256 connections. The two CLI services never share a network. On an internal network the host still owns the bridge's gateway address and its SSH server answered there, so these four networks set `com.docker.network.bridge.inhibit_ipv4` (checked: refused afterwards; container names and the proxy still resolve). Checked on real Docker with fake keys: Codex's WebSocket transport (`wss://api.openai.com/v1/responses`) and its HTTPS fallback go through the tunnel, Claude Code reaches `api.anthropic.com`, both reach an MCP server at `http://backend:8000` directly; npm, pip and git (to the backend) work; a direct connection fails (no DNS, no route); private, Tailscale and Docker addresses and port 22 get 403. Hosts the CLIs need for an allow-list: Codex with ChatGPT `chatgpt.com`, `auth.openai.com`; Claude Code with the subscription `api.anthropic.com`, `platform.claude.com` (sign-in token refresh); plus what tasks fetch (`registry.npmjs.org`, `pypi.org`, `files.pythonhosted.org`, …). Codex also fetches from `github.com` at start (not needed for a run). | Owner decision 2026-12-14. |
| 2026-12-14 | **Each Codex / Claude Code task runs in its own container that sees only its folder** (audit: the CLI services mounted the whole `workspaces` volume, so a prompt injection in one task could read every other task). Measured first: a private mount namespace inside the service (bubblewrap / `unshare`) is refused by Docker's default seccomp profile without `CAP_SYS_ADMIN` (`unshare -Ur -m`: EPERM; works only with `seccomp=unconfined`), so it would weaken the container — not done. Instead the sandbox runner (the only Docker-socket holder) gets `POST /v1/cli/start` / `/v1/cli/stop` (token, `kind` + `workspace_id` only, removes only containers it labelled). It copies the *running* service container (`docker inspect` of this compose project's `codex` / `claude-code`): same image id, command, user, env (the service token replaced by a fresh one), CPU / memory / pids limits and networks, read-only root, `cap_drop: ALL`, no-new-privileges, `AutoRemove`; never the service's home (audit 2026-12-16: a prompt-injected task, with open internet, could plant hooks in `~/.claude/settings.json`, MCP servers, `CLAUDE.md`, skills or `~/.codex/config.toml` there, and every later task and chat would load them). Its home is an empty tmpfs, gone with the container; of the home volume it gets only two single-file mounts: the sign-in (`.claude/.credentials.json` / `auth.json`, at `/sign-in/`) and `SignInLine`'s lock. The CLI refreshes its sign-in in the task too, and a refresh spends the old refresh token, so the server keeps a copy in the tmpfs home and copies whichever side changed to the other every second (`SignInCopy`, written in place: a single-file mount cannot be replaced). Trade-off: a task can still overwrite that one file (sign the owner out, or swap the account) but cannot plant anything that is loaded. With `CLAUDE_CODE_OAUTH_TOKEN` there is no file and none is mounted. Its CLI sessions (resumed after a pause or a worker restart) are in `workspaces/.cli-sessions/<workspace id>` (made by the worker, removed with the workspace, left out of backups like the CLI homes), mounted at `/sessions`; no other task or chat reads them. Plus the task's subpath of `workspaces`. Nothing is configured twice and e2e stacks copy their own service. The worker starts it per run, talks to `http://<name>:<port>` with the same API, and stops it at the end; the server ends itself after `SANDBOX_CLI_IDLE_SECONDS` (300) without a run in progress, so a dead worker leaves nothing behind. The long-lived services no longer mount `workspaces`: they keep the chat calls, in a folder of their home. One run at a time on a sign-in is now an `flock` on a file in the home volume (`SignInLine`), shared by the service and the task containers (Claude Code: tasks only, as before). Cost: about 1 s to start a container plus ~0.2 s for `codex app-server`, once per run (not per turn). | Owner decision 2026-12-14. |
| 2026-12-16 | **Agents get much wider GitHub access** (a moloko agent could not open an issue). Issues (create, update, comment), pull request work (comment, review, title/body/state, files and review comments, reviewers) and CI (runs, checks, a job log's tail, re-run) are `write` or `read`: no approval at the balanced level, audited like every call. **Merging** (`github_merge_pull`) is `sensitive`: it lands on the target branch and may start deploys. **`github_api`** covers everything else: api.github.com only (a plain absolute path, no `..` or encoded `/`), GET is `read`, any other method is `sensitive` and is never offered «больше не спрашивать» (no repository arg to scope it). `/repos/{owner}/{repo}/…` paths obey the allow-list; with a non-empty list `/repositories/…` and `/search/…` are refused (they reach other repositories). **Both wait for the owner even under full access** (`BaseTool.asks_under_full_access`; owner: «любое другое изменение ждёт твоего подтверждения»), so Claude Code / Codex agents ask too; a standing approval still covers a merge per repository, `github_api` never. CLI tasks get all of them over the task MCP through `gate`. The chat keeps its fixed read set. | Owner decision 2026-12-16. |

## Artifacts (2026-12-16)

Agents and the chat make pages (html, markdown, svg) the owner views inside moloko, with every
version kept. The content is agent-written, so it is untrusted (invariant 13).

| Date | Decision | Reason |
|---|---|---|
| 2026-12-16 | **html and svg are served by an authenticated API route (`…/versions/{n}/view`) with their own CSP, and shown in `<iframe sandbox="allow-scripts">` without `allow-same-origin`.** The CSP has no network at all (`default-src 'none'`, inline script and style, `data:`/`blob:` images and fonts, `connect-src`/`form-action`/`base-uri 'none'`), `frame-ancestors 'self'`, and `sandbox allow-scripts`, so the document is an opaque origin even when its URL is opened directly in a tab. No `allow-top-navigation`, `allow-popups` or `allow-forms`. Markdown is rendered by the chat's renderer (no raw HTML). Agents are told to write self-contained pages; no chart library is bundled. Only the signed-in owner, no public links (owner). | A `srcdoc` frame inherits the app's nonce CSP, which blocks the page's inline scripts; a same-origin document with `allow-same-origin` could read the session and call the API. Caddy adds `X-Frame-Options: DENY` to every response; browsers ignore it when a CSP `frame-ancestors` is present, so the frame still loads. |
| 2026-12-16 | **The artifact tools are `write` but need no approval, and every agent has them (`ALWAYS_ALLOWED`).** `BaseTool.no_approval` lets `authorize` allow such a write at any autonomy level; the owner's per-agent "approve"/"deny" still applies. The chat reaches them through its own dispatcher (`services/chat_artifacts.py`), CLI tasks through the task MCP, both on the same tool objects. | Owner decision: they only change moloko's own pages, every version is kept and the owner can archive. An approval card for each chart would make the feature useless. |
| 2026-12-19 | **Agents' work stays in the chat where the owner asked; charts are drawn by the web chat itself.** «@Агент …» in a chat no longer opens the task's page: `POST /chats/{id}/handoff` takes an `agent_id`, the message links to that agent's run like the Orchestrator's, its steps render under the message (commands as a small terminal, file edits as a diff — Claude Code's `Edit`/`Write` record theirs) and every top-level run started from a chat posts its answer back (`runtimes/chat_report.py`, called from the native runtime's complete/fail, so Codex and Claude Code agents too). Web chat answers are told (`CHAT_RICH_ANSWERS`, our own instruction) they may write a ```chart block with a small JSON spec; the web parses it as untrusted input and draws bar/line/pie in plain SVG (`features/chat/chart-spec.ts`), anything else stays a code block. No chart library. | Owner: «код как в Claude Code, всё в одном чате; ответы как в ChatGPT, с графиками». A library (Recharts, Chart.js) would add 100+ kB for three forms; SVG needs no new dependency. |

## Jarvis on the laptop (2026-12-19)

| Date | Decision | Why |
|---|---|---|
| 2026-12-19 | **Jarvis is a host app, `apps/jarvis`** (Python, two systemd user services), not a container: it needs the microphone, the speakers and the desktop. It reads the owner's context from moloko through the IDE API (`/api/v1/ide/context`, `/tasks`, a personal access token); its diary and alarms are its own small files in `~/.local/share/moloko-jarvis/`. | Owner: «Jarvis в молоко: лицо, дневник, граф знаний, всё локально через Ollama»; isair/jarvis is non-commercial, so ideas only, our code. |
| 2026-12-19 | **Hybrid brain** (owner's choice, boundary moved the same day): commands answered without a model (sites, YouTube, alarms, time, stop, volume, mute, pause/next, «что у меня сегодня»); conversation and proactive lines go to Claude Haiku via `claude -p` (the owner's subscription, own system prompt, no tools, structured output); desktop work and hard questions to Claude Code as before; a model in Ollama when Claude is unreachable. Also the owner's choice: with `JARVIS_BRAIN=local` the order flips, and conversation goes first to gemma4:12b in Ollama on his MacBook (M4, 16 GB) over Tailscale, to Claude when the Mac sleeps. The models may not invent URLs or clock times (a reply with a time not in the data is asked again). | «Простое локально, сложное через Claude». Measured here: qwen3.5:4b on the laptop took 13–37 s an answer (it re-reads the whole ~1,400-token prompt each time: llama.cpp cannot reuse the prefix of a hybrid model), qwen3:4b reused it but answered nonsense; Haiku answers in 2.4–3.5 s. Gemma on the Mac: 1.3–3.4 s when Ollama still holds the prompt's start, ~10 s when the system prompt changed (one cache: a proactive line or moloko's chat on the same model evicts it). |
| 2026-12-19 | **Voice:** designed once with Qwen3-TTS VoiceDesign (Apache-2.0) from a text description (deep calm male baritone, a butler-like AI), spoken live by MOSS-TTS-Nano ONNX (Apache-2.0) cloning that sample: ~0.6× real time on the i5-12450H in the *performance* power profile (3–4× slower in *power-saver*). Chatterbox was measured at 14–19× slower than real time on this CPU and dropped. The film actor's voice is not cloned. | Owner wanted Chatterbox and «голос как у Джарвиса из фильма»; a real person's voice is not copied without consent. |
| 2026-12-19 | **Hearing:** `pw-record` → energy VAD → GigaAM v4 (same model and revision as `apps/stt`); the wake word is found in the transcript (any word close to «Джарвис» ending in its с/з, since GigaAM writes Дарвис, Жарвис, Джеррис…), so no separate wake-word model. `pw-record` needs `--raw`: to stdout it otherwise writes Sun AU (big-endian), which reads as noise. Phrases are cut by Silero VAD (energy fallback); in a phrase that never ends (people or a TV talking), the name is looked for in the last 2.5 s once a second and the phrase restarts at it. Jarvis keeps listening while it speaks; a phrase over its own voice counts only with the name, and cuts it off. | One model for Russian, already measured at ~0.15 s a phrase here. Muting while speaking lost every «Джарвис» said before it finished. |
| 2026-12-19 | **Only the owner's voice:** a phrase addressed to Jarvis is checked against the owner's voiceprint (CAM++ speaker embeddings, WeSpeaker, Apache-2.0, ONNX, ~0.1 s) and ignored below 0.45 cosine (`JARVIS_VOICE_MATCH`). Measured on his laptop: his phrases 0.58–0.70 (leave-one-out), Jarvis's own voice and the room ≤ 0.31. «Запомни мой голос» re-records the print from four phrases; «забудь мой голос» drops it (then everyone counts). | Owner: «он должен различать голоса». Also keeps a TV or Jarvis itself from waking it. |
| 2026-12-19 | **Speaking first** (owner's rules): morning greeting with the plan at the first cursor move after 06:00, once a day; after 00:30 more than 20 minutes in YouTube or similar → «пора спать», again every 30 minutes; 2 hours without a 5-minute pause → a break. No daily cap (owner: «без ограничений»), never the same sentence twice. Volume 70 % by day, 45 % from 23:00 to 07:00. Activity = cursor moves only (titles change by themselves). | Owner's description of his day; the old check-ins only saw plans and recommended projects. |
| 2026-12-19 | **Desktop control is allowed** (owner: «измени тогда правила»): computer-use-linux (MIT) as Claude's MCP server, keyboard through `ydotoold` (user service), apps exposing AT-SPI. No shell tool; the rules forbid passwords, payments, sending messages, deleting. Invariant 6 in AGENTS.md now says so. | The owner wants Jarvis to act on his laptop («Jarvis, открой chess.com и начни партию 1+1»). |

## Dependency register

External repositories from `docs/external-repositories.md`: **none used in Sprint 1** (as instructed).
Versions are exact pins (npm `package.json` + `package-lock.json`; Python `uv.lock`).

| Name | Version | License | Purpose | Sprint | Date |
|---|---|---|---|---|---|
| **Jarvis (`apps/jarvis`, PyPI / git)** | | | | | |
| onnx-asr (git `0f2e6ef`) + GigaAM v4 weights (`a1aca9f`) | as apps/stt | MIT | Speech recognition | — | 2026-12-19 |
| moss-tts-nano (git `dc75ef9`) + ONNX weights (`1a901c3`, `ceff0d0`) | 0.1.0 | Apache-2.0 | Jarvis's live voice | — | 2026-12-19 |
| Qwen3-TTS VoiceDesign 1.7B (used once, not shipped) | qwen-tts 0.1.1 | Apache-2.0 | Designing the reference voice | — | 2026-12-19 |
| torch / torchaudio (CPU) | 2.7.0 | BSD-3-Clause | Needed by the MOSS runtime; fbank features for the voiceprint | — | 2026-12-19 |
| WeSpeaker CAM++ voxceleb LM ONNX (HF `c5e01c6`) | — | Apache-2.0 | Telling the owner's voice from others | — | 2026-12-19 |
| Silero VAD v5 ONNX (git `446da2a`) | — | MIT | Telling speech from noise when cutting phrases | — | 2026-12-19 |
| httpx | 0.28.1 | BSD-3-Clause | HTTP to Ollama, moloko, the voice | — | 2026-12-19 |
| @avifen/computer-use-linux (npm, user dir) | 0.7.72 | MIT | Desktop control MCP server | — | 2026-12-19 |
| **Backend (PyPI)** | | | | | |
| fastapi | 0.162.0 | MIT | HTTP API framework | 1 | 2026-10-31 |
| starlette (via FastAPI) | 1.10.0 | BSD-3-Clause | ASGI toolkit | 1 | 2026-10-31 |
| uvicorn[standard] | 0.54.0 | BSD-3-Clause | ASGI server | 1 | 2026-10-31 |
| pydantic | 2.14.2 | MIT | Validation | 1 | 2026-10-31 |
| pydantic-settings | 2.16.2 | MIT | Env configuration | 1 | 2026-10-31 |
| sqlalchemy[asyncio] | 2.1.6 | MIT | ORM / DB access | 1 | 2026-10-31 |
| asyncpg | 0.32.0 | Apache-2.0 | PostgreSQL driver | 1 | 2026-10-31 |
| alembic | 1.20.1 | MIT | Migrations | 1 | 2026-10-31 |
| redis (redis-py) | 5.3.1 (pinned <6 for ARQ) | MIT | Redis client | 1→3 | 2026-10-31 |
| argon2-cffi | 25.1.0 | MIT | argon2id password hashing | 1 | 2026-10-31 |
| pytest / pytest-asyncio | 9.2.0 / 1.4.1 | MIT / Apache-2.0 | Tests (dev) | 1 | 2026-10-31 |
| httpx | 0.28.1 | BSD-3-Clause | Test client (dev) | 1 | 2026-10-31 |
| ruff | 0.17.3 | MIT | Lint + format (dev) | 1 | 2026-10-31 |
| mypy | 2.4.1 | MIT | Type checking (dev) | 1 | 2026-10-31 |
| import-linter (+ grimp, rich) | 2.17 (3.20, 15.0.0) | BSD-2-Clause (BSD-2-Clause, MIT) | Layer rules for `app/` (dev; `lint-imports`) | rework | 2026-12-02 |
| uv | 0.11.32 | MIT OR Apache-2.0 | Python package manager (build tool) | 1 | 2026-10-31 |
| openai | 3.42.0 | Apache-2.0 | Official OpenAI SDK (provider adapter) | 2 | 2026-10-31 |
| anthropic | 2.3.0 | Apache-2.0 (per PyPI metadata) | Official Anthropic SDK (provider adapter) | 2 | 2026-10-31 |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause | Fernet encryption of stored secrets | 2 | 2026-10-31 |
| httpx2 (via the SDKs) | 2.16.0 | BSD-3-Clause | HTTP client used by both SDKs | 2 | 2026-10-31 |
| **Frontend (npm)** | | | | | |
| next | 16.4.3 | MIT | App framework | 1 | 2026-10-31 |
| react / react-dom | 19.3.1 | MIT | UI | 1 | 2026-10-31 |
| @tanstack/react-query | 5.105.0 | MIT | REST data fetching | 1 | 2026-10-31 |
| next-intl | 4.14.9 | MIT | i18n | 1 | 2026-10-31 |
| next-themes | 0.4.6 | MIT | Dark/light theme | 1 | 2026-10-31 |
| tailwindcss / @tailwindcss/postcss | 4.3.3 | MIT | Styling | 1 | 2026-10-31 |
| class-variance-authority | 0.7.1 | Apache-2.0 | Component variants (shadcn/ui) | 1 | 2026-10-31 |
| clsx | 2.1.1 | MIT | Class names | 1 | 2026-10-31 |
| tailwind-merge | 3.7.0 | MIT | Class merging | 1 | 2026-10-31 |
| @radix-ui/react-slot | 1.5.0 | MIT | `asChild` for Button | 1 | 2026-10-31 |
| lucide-react | 1.66.0 (back 2026-11-03: the clean look) | ISC | Interface icons (`components/icons.tsx`) | 1 | 2026-11-03 |
| ~~pixelarticons~~ | removed 2026-11-03 (the clean look: lucide-react) | MIT | Icons | 8+ | 2026-11-03 |
| Ark Pixel Font 12px (font files, subset) | 2026.10.25 | OFL-1.1 | Text and code font | 8+ | 2026-11-02 |
| typescript | 5.9.3 | Apache-2.0 | Types (dev) | 1 | 2026-10-31 |
| eslint / eslint-config-next | 9.39.5 / 16.4.3 | MIT | Lint (dev) | 1 | 2026-10-31 |
| vitest | 5.0.5 | MIT | Unit tests (dev) | 1 | 2026-10-31 |
| openapi-typescript | 7.13.0 | MIT | TS types from OpenAPI (dev) | 1 | 2026-10-31 |
| shadcn/ui (copied component patterns) | — | MIT | Button/Input/Card source patterns | 1 | 2026-10-31 |
| arq | 0.28.0 | MIT | Background job worker | 3 | 2026-10-31 |
| jsonschema (dev) | 4.26.0 | MIT | Contract tests for event schemas | 3 | 2026-10-31 |
| **Frontend (npm) — Sprint 2** | | | | | |
| @assistant-ui/react | 0.15.32 | MIT | Chat UI primitives on our own runtime | 2 | 2026-10-31 |
| react-markdown | 10.1.0 | MIT | Markdown rendering of answers | 2 | 2026-10-31 |
| remark-gfm | 4.0.1 | MIT | Tables, lists, strikethrough | 2 | 2026-10-31 |
| rehype-highlight | 7.0.2 | MIT | Code highlighting (highlight.js, BSD-3-Clause) | 2 | 2026-10-31 |
| zustand | 5.0.16 | MIT | Realtime client store | 3 | 2026-10-31 |
| **Frontend (npm) — Sprint 5** | | | | | |
| phaser | 3.90.0 | MIT | Pixel Office engine (spec 18.6) | 5 | 2026-10-31 |
| phaserjs/template-nextjs (pattern only) | main @ 2026-10-31 | MIT | React ⇄ Phaser bus architecture | 5 | 2026-10-31 |
| **Backend (PyPI) — Sprint 7** | | | | | |
| mcp | 2.3.0 | MIT | Official MCP SDK (MCP Manager client) | 7 | 2026-11-01 |
| mcp-types (via mcp) | 2.3.0 | MIT | MCP protocol types | 7 | 2026-11-01 |
| httpx2 | 2.16.0 (now a direct dependency) | BSD-3-Clause | GitHub, web fetch, sandbox runner, Docker API clients | 7 | 2026-11-01 |
| jsonschema | 4.26.0 (moved from dev to runtime) | MIT | Validating tool arguments | 7 | 2026-11-01 |
| sse-starlette / python-multipart / pyjwt / opentelemetry-api (via mcp) | 3.6.0 / 0.0.33 / 2.15.1 / 1.45.2 | BSD-3-Clause / Apache-2.0 / MIT / Apache-2.0 | MCP SDK dependencies | 7 | 2026-11-01 |
| **Sprint 8** | | | | | |
| @playwright/test (dev) | 1.63.0 | Apache-2.0 | E2E browser tests | 8 | 2026-11-01 |
| python-multipart | 0.0.33 (now a direct dependency) | Apache-2.0 | File uploads (chat attachments) | 8 | 2026-11-01 |
| **After Sprint 8** | | | | | |
| postgres (server image) | 17.11-trixie (replaces 17.11-alpine) | PostgreSQL License | Database (Debian, for pgvector) | 8+ | 2026-11-01 |
| pgvector (extension, files from `pgvector/pgvector:0.8.1-pg17-trixie`) | 0.8.1 | PostgreSQL License | Vector search in PostgreSQL | 8+ | 2026-11-01 |
| markdown-it-py / mdurl | 4.2.0 / 0.1.2 | MIT | Markdown → HTML for PDF export | 8+ | 2026-11-01 |
| debian (browser image base; also in the command image moloko-sandbox since 2026-11-03) + chromium-headless-shell, fonts-noto-core, fonts-dejavu-core, fonts-noto-color-emoji | trixie-slim / distro packages | BSD-3-Clause (Chromium) / OFL / Bitstream-Vera | Agents' browser and PDF printing | 8+ | 2026-11-01 |
| pypdf | 6.21.4 | BSD-3-Clause | PDF text extraction for chat attachments | 8+ | 2026-11-01 |
| ~~Pixelify Sans~~ → ~~Tiny5~~ (font file) | removed 2026-11-02: replaced by our own font **Moloko Pixel** (drawn for moloko, no third-party notice) | — | Pixel font for headings | 8+ | 2026-11-02 |
| ~~phaser~~ | ~~4.2.1 (replaces 3.90.0)~~ | removed on 2026-12-03: the office draws on Canvas 2D (issue #106) | | 8+ | 2026-11-01 |
| github/github-mcp-server (hosted endpoint, not bundled) | — | MIT | Official GitHub MCP server, reached over HTTPS | 8+ | 2026-11-01 |
| Web Push services (Apple / Google / Mozilla / Microsoft) | — | external service, free | Deliver encrypted notifications to closed apps | 8+ | 2026-11-01 |
| **Fourth pass (owner request 2026-11-02)** | | | | | |
| webauthn (py_webauthn, Duo Labs) | 3.0.1 | BSD-3-Clause | Passkey (WebAuthn) registration and sign-in checks | 8+ | 2026-11-02 |
| cbor2 / pyOpenSSL / pyasn1 / pyasn1-modules (via webauthn) | 6.2.0.post1 / 26.4.0 / 0.6.5 / 0.4.2 | MIT / Apache-2.0 / BSD-2-Clause / BSD | CBOR authenticator data; attestation certificate chains and ASN.1 (unused with attestation `none`) | 8+ | 2026-11-02 |
| pixelarticons `calendar-2`, `key` (copied paths) | commit c9ecc2d | MIT | `CalendarDays`, `KeyRound` icons | 8+ | 2026-11-02 |
| restic (binary from the official `restic/restic` image) | 0.19.1 @sha256:136600b6…; binary sha256 amd64 `20d41426…`, arm64 `2fb45ac6…` | BSD-2-Clause | Encrypted off-site backups | 8+ | 2026-11-02 |
| openssh-client-default (Alpine package in the backup image) | 10.3_p1-r1 | BSD (OpenSSH) | SFTP repositories | 8+ | 2026-11-02 |
| Backblaze B2 / Cloudflare R2 (optional, the owner's own account) | — | external service | Off-site storage | 8+ | 2026-11-02 |
| faster-whisper | 1.2.1 | MIT | Local speech-to-text engine (`apps/stt`) | 8+ | 2026-11-02 |
| ctranslate2 | 4.8.4 | MIT | Whisper inference, int8 on the CPU | 8+ | 2026-11-02 |
| onnxruntime | 1.31.1 | MIT | Silero VAD (via faster-whisper); GigaAM inference (via onnx-asr) | 8+ | 2026-11-02 |
| onnx-asr | git commit 0f2e6ef (0.12.1.dev) | MIT | GigaAM v4 in `apps/stt`: ONNX preprocessing and RNN-T/CTC decoding | stt-gigaam | 2026-12-05 |
| GigaAM v4 weights (`istupakov/gigaam-v4-onnx` @ a1aca9f, int8; from `ai-sage/GigaAM-v4`) | — | MIT | Russian/English speech recognition, downloaded at run time by `stt-models` | stt-gigaam | 2026-12-05 |
| tokenizers / huggingface-hub (+ hf-xet, unused) | 0.23.3 / 2.4.0 | Apache-2.0 | Tokenizer; one-time model download | 8+ | 2026-11-02 |
| pillow | 13.0.0 | MIT-CMU (permissive, HPND-style; not marked OSI-approved by SPDX — named in the owner's task, confirm) | Required by pi-heif; HEIC → RGB frame | vision | 2026-12-05 |
| pi-heif | 1.4.0 | BSD-3-Clause (wheel bundles libheif and libde265, LGPL-3.0, linked dynamically, unmodified) | Decoding iPhone HEIC photos | vision | 2026-12-05 |
| av (PyAV) | 19.0.2 | BSD-3-Clause (wheel bundles FFmpeg LGPL-3.0+, x264/x265 GPL-2.0+) | Audio decoding (stt); downscaled picture copies (backend) | 8+ | 2026-11-02 |
| numpy / tqdm (via faster-whisper) | 2.5.4 / 4.70.1 | BSD-3-Clause / MPL-2.0 AND MIT | Arrays; progress bars | 8+ | 2026-11-02 |
| fastapi / uvicorn / python-multipart (stt service) | 0.162.0 / 0.54.0 / 0.0.33 | MIT / BSD-3-Clause / Apache-2.0 | STT HTTP API | 8+ | 2026-11-02 |
| Whisper weights (CTranslate2): `dropbox-dash/faster-whisper-large-v3-turbo` @0a363e9; `Systran/faster-whisper-small` @536b066, `-medium` @08e178d, `-large-v3` @edaa852 | pinned commits + SHA-256 | MIT | Speech models, downloaded at run time | 8+ | 2026-11-02 |
| **Sixth pass (owner request 2026-11-02)** | | | | | |
| node (binaries copied into the sandbox command image) | 22.23.4 (`node:22.23.4-trixie-slim`) | MIT (Node.js; npm Artistic-2.0) | `node`, `npm`, `npx` for agents' commands | 8+ | 2026-11-02 |
| python (sandbox command image base) | 3.12.16-slim (Debian trixie) | PSF-2.0 | Base of `moloko-sandbox:local` | 8+ | 2026-11-02 |
| git, make (Debian packages in the sandbox command image) | trixie (git 2.47.3, make 4.4.1 at build time) | GPL-2.0 / GPL-3.0+ (programs run, not linked) | Version control and build scripts in the sandbox | 8+ | 2026-11-02 |
| openai/codex (Codex CLI, release binary in the `codex` image) | 0.166.0 (sha256 amd64 `a0bf572d…`, arm64 `94eb7076…`) | Apache-2.0 | Agents' coding tasks with the owner's ChatGPT sign-in | 8+ | 2026-11-04 |
| @anthropic-ai/claude-code (Claude Code CLI, npm, in the `claude-code` image) | 2.1.331 (npm lockfile, sha512 per platform) | Proprietary («© Anthropic PBC. All rights reserved», Anthropic's terms); installed at build time, not redistributed | Agents' coding tasks with the owner's Claude subscription | #63 | 2026-12-03 |
| **Sprint 15 (2026-12-01)** | | | | | |
| remsky/Kokoro-FastAPI (image `ghcr.io/remsky/kokoro-fastapi-cpu`) | v0.10.0 @sha256:f54c5960… | Apache-2.0 (Kokoro-82M weights Apache-2.0) | Optional local speech output | 15 | 2026-12-01 |
| **Local embeddings (2026-12-05)** | | | | | |
| huggingface/text-embeddings-inference (image `ghcr.io/huggingface/text-embeddings-inference`, CPU) | cpu-1.10.1 @sha256:65757d88… | Apache-2.0 | Optional local embeddings for search (`embed`, `embed-models`) | embed | 2026-12-05 |
| BAAI/bge-m3 (model weights, ONNX, downloaded at run time) | commit 5617a9f, SHA-256 per file (`infrastructure/embed/download.sh`) | MIT | The embedding model | embed | 2026-12-05 |
| **Russian voice, Piper (#117, 2026-12-04)** | | | | | |
| OHF-Voice/piper1-gpl (`piper-tts[http]`, PyPI, in the `tts-ru` image, run as a separate process) | 1.9.0 (uv.lock hashes) | GPL-3.0-or-later (not imported by moloko's code) | Russian/English speech synthesis | #117 | 2026-12-04 |
| onnxruntime / flask / pathvalidate (via piper-tts) | uv.lock | MIT / BSD-3-Clause / MIT | Piper's inference and HTTP server | #117 | 2026-12-04 |
| lameenc (tts-ru) | 1.9.0 | LGPL-3.0-or-later (LAME) | WAV → MP3 | #117 | 2026-12-04 |
| fastapi / uvicorn / httpx2 (tts-ru wrapper, `apps/tts-piper`) | 0.162.0 / 0.54.0 / 2.16.0 | MIT / BSD-3-Clause / BSD-3-Clause | OpenAI-compatible speech API | #117 | 2026-12-04 |
| Piper voices `rhasspy/piper-voices` @9642c3d: ru_RU-denis/dmitri/irina-medium, en_US-norman/ljspeech-medium | pinned commit + SHA-256 (`apps/tts-piper/voices.lock`) | repo MIT; per voice: CC0 data / CC0 data + CC BY 4.0 base / unknown (irina) / public domain / public domain | The voices | #117 | 2026-12-04 |
| **Chess, part 1 (2026-12-03)** | | | | | |
| official-stockfish/Stockfish (release binary in the `chess` image, run as a separate program) | sf_19 (sha256 amd64 `9defc0d4…`, arm64 `fe26cfd1…`) | GPL-3.0 (not linked; licence copied into the image) | Chess engine | chess | 2026-12-03 |
| chess.js | 1.4.0 | BSD-2-Clause | Chess rules, PGN/FEN/SAN (`chess` service and web) | chess | 2026-12-03 |
| LeelaChessZero/lc0 (built from source in the `chess` image, run as a separate program) | v0.32.1 (commit `fd71a2d9…` checked) | GPL-3.0 (not linked; licence copied into the image) | Runs the Maia networks | chess-maia | 2026-12-05 |
| CSSLab/maia-chess weights maia-1100/1300/1400/1500/1700/1900 | commit `749204cf…` + SHA-256 each | GPL-3.0 (licence copied into the image) | Human-like opponent | chess-maia | 2026-12-05 |
| Eigen (Debian `libeigen3-dev`, build only, header-only) | trixie (3.4.0) | MPL-2.0 | Lc0's CPU backend | chess-maia | 2026-12-05 |
| react-chessboard | 5.12.4 | MIT | The board in the web app | chess | 2026-12-03 |
| @dnd-kit/core, /modifiers, /utilities, /accessibility (via react-chessboard) | 6.3.1 / 9.0.0 / 3.2.2 / 3.1.1 | MIT | Drag-and-drop under the board | chess | 2026-12-03 |
| typescript / @types/node (dev, `apps/chess`) | 5.9.3 / 22.20.5 | Apache-2.0 / MIT | Type check of the chess service | chess | 2026-12-03 |
| lichess.org API, chess.com PubAPI | — | external services, public data, no account | The owner's games | chess | 2026-12-03 |
| **Video studio (#68, 2026-12-03)** | | | | | |
| fastapi / uvicorn (render service, `apps/render`) | 0.162.0 / 0.54.0 | MIT / BSD-3-Clause | Render HTTP API | #68 | 2026-12-03 |
| ffmpeg (Debian trixie package in the `render` image) | trixie (7.1.x at build time) | GPL-2.0+ build (run as a separate program, not linked) | Probing, voice trimming, rendering | #68 | 2026-12-03 |
| fonts-montserrat (Debian package in the `render` image) | trixie | SIL OFL 1.1 | Caption font | #68 | 2026-12-03 |
| Pexels API, Pixabay API (optional, the owner's own keys) | — | external services; Pexels License / Pixabay Content License | Stock b-roll | #68 | 2026-12-03 |
| **Desktop app (crates.io, `apps/desktop`)** | | | | | |
| tauri / tauri-build / tauri-cli | 2.13.0 / 2.8.0 / 2.13.0 | MIT OR Apache-2.0 | Desktop window host and bundler | 25 | 2026-12-03 |
| tauri-plugin-global-shortcut | 2.4.1 | MIT OR Apache-2.0 | Global hotkey | 25 | 2026-12-03 |
| tauri-plugin-autostart | 2.7.0 | MIT OR Apache-2.0 | Start at login | 25 | 2026-12-03 |
| tauri-plugin-opener | 2.7.3 | MIT OR Apache-2.0 | Links to the system browser | 25 | 2026-12-03 |
| tauri-plugin-single-instance | 2.5.5 | MIT OR Apache-2.0 | One window; `--toggle` from a second launch | 25 | 2026-12-03 |
| notify-rust | 4.19.0 | MIT OR Apache-2.0 | Desktop notifications | 25 | 2026-12-03 |
| serde / serde_json / url | 1 / 1 / 2 (exact in `Cargo.lock`) | MIT OR Apache-2.0 | Config file, URL checks | 25 | 2026-12-03 |
| rust (build image) | 1.100.1-bookworm | MIT OR Apache-2.0 | Builds the desktop app | 25 | 2026-12-03 |
| **Mobile app (`apps/mobile`, own `package-lock.json`)** | | | | | |
| @capacitor/core / @capacitor/android / @capacitor/ios / @capacitor/cli | 8.6.3 | MIT | Phone app shell, native projects, `cap sync` | 26 | 2026-12-03 |
| AndroidX (appcompat, core, webkit, activity, coordinatorlayout, core-splashscreen; via Capacitor's template) | as in `android/variables.gradle` | Apache-2.0 | Android app libraries | 26 | 2026-12-03 |
| Gradle wrapper / Android Gradle Plugin | 8.14.3 / 8.13.0 | Apache-2.0 | Android build | 26 | 2026-12-03 |
| Android SDK command-line tools, platform 36, build-tools 35.0.0/36.0.0 (build image only) | 24.0 (SHA-256 `c71a5ad0…`) | Android SDK License | Building the APK; not redistributed | 26 | 2026-12-03 |
| openjdk-21-jdk-headless (Debian trixie, build image only) | 21.0.13 | GPL-2.0 with Classpath Exception | Gradle and javac | 26 | 2026-12-03 |
| swift (image, local test run only) | 6.4.3-noble | Apache-2.0 | Running the Swift rules tests on Linux | 26 | 2026-12-03 |
| **Optional, not bundled** | | | | | |
| SearXNG (separate service, if the owner runs it) | — | AGPL-3.0 (service, not linked) | web_search back-end | 7 | 2026-11-01 |
| **Container images** | | | | | |
| postgres | 17.11-alpine | PostgreSQL License | Database | 1 | 2026-10-31 |
| ~~redis~~ | ~~8.10.3-alpine~~ | replaced by Valkey on 2026-11-01 | | 1 | 2026-10-31 |
| valkey/valkey | 9.1.3-alpine | BSD-3-Clause | Cache/queue/pub-sub (Redis-compatible; redis-py and ARQ unchanged) | 8+ | 2026-11-01 |
| caddy | 2.11.7-alpine | Apache-2.0 | Reverse proxy | 1 | 2026-10-31 |
| python | 3.12.16-slim | PSF-2.0 | Backend runtime | 1 | 2026-10-31 |
| node | 22.23.4-alpine | MIT | Frontend runtime | 1 | 2026-10-31 |
| koalaman/shellcheck (CI only, run as a program) | v0.12.0 (image digest pinned in ci.yml) | GPL-3.0 (tool, not linked or shipped) | Lints infrastructure/scripts/*.sh in CI | — | 2026-12-16 |
