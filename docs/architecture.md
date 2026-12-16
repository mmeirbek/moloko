# Architecture

How moloko is built: the services, the backend and frontend modules, and the main flows.
Status: **all MVP sprints and Sprints 9–18 done** (2026-12-01). This file describes what exists now
and the conventions to follow; the invariants are in [AGENTS.md](../AGENTS.md).
New to the project? Read [features.md](features.md) first, then come back.

**On this page:** [Services](#runtime-topology) · [Backend](#backend-appsapi) ·
[Frontend](#frontend-appsweb) · [Chat](#model-gateway--chat-sprint-2) ·
[Agent engine](#agent-engine-sprint-3) · [Tools](#tools-approvals-sandbox-sprint-7) ·
[Companion features](#companion-features-sprints-918)

## Runtime topology

```mermaid
flowchart TB
    dev(["Phone / laptops"]) -- "tailnet, HTTPS" --> ts["Tailscale Serve<br/>on the server"]
    ts -- "http://127.0.0.1:8080" --> caddy["caddy :80"]
    caddy -- "/api/*, /ws/*" --> backend["backend :8000<br/>FastAPI"]
    caddy -- "everything else" --> frontend["frontend :3000<br/>Next.js"]
    backend --> pg[("postgres<br/>+ pgvector")]
    backend --> valkey[("valkey<br/>Redis-compatible")]
    worker["worker<br/>ARQ: agent runs, cron jobs"] --> pg
    worker --> valkey
    worker -- "HTTP + token" --> sandbox["sandbox runner<br/>→ fresh containers"]
    backend --> stt["stt<br/>Whisper"]
    backend -.-> tts["tts (optional)<br/>Kokoro"]
    worker -.-> codex["codex (optional)"]
    worker -.-> claudecode["claude-code (optional)"]
    worker -.-> chess["chess (optional)<br/>chess.js + Stockfish + Lc0/Maia"]
```

- Only Caddy publishes a port, bound to loopback. TLS is Tailscale's.
- `internal` Docker network (`internal: true`): PostgreSQL, Valkey (Redis-compatible; `REDIS_URL`), backend. No route to the outside.
- `browser` Docker network (`internal: true`, name `BROWSER_NETWORK`): the `egress` proxy and the short-lived browser containers the sandbox runner starts. The proxy (also on `edge`) is the browser's only way out: public addresses, ports 80/443.
- `edge` network: Caddy, frontend, backend (backend needs egress for AI providers from Sprint 2).
- `codex-rpc` / `claude-code-rpc` and `codex-egress` / `claude-code-egress` (all `internal: true`, no host address on them): the backend and worker reach each CLI service on its `*-rpc`; the service's only way out is the `egress-cli` proxy on its `*-egress` (public addresses, ports 80/443, `CLI_EGRESS_HOSTS` when set).
- An agent's Codex / Claude Code task runs in a per-task copy of the service container that the sandbox runner starts (`app/sandbox/cli_runs.py`): only that task's workspace folder, its own CLI sessions folder and the sign-in file are mounted, never the CLI's home (its home is a tmpfs, so a task cannot plant config that later runs load); the long-lived services hold only chat calls and never mount `workspaces`.
- One origin: the browser never talks cross-origin, so cookies are first-party and CORS stays off.
- The ARQ **worker** (same image, `arq app.workers.main.WorkerSettings`) executes agent runs; it is on `internal` + `edge`.

## Backend (`apps/api`)

Layering (spec §5.1): **router → service → repository → model**.

| Path | Role |
|---|---|
| `app/main.py` | `create_app(settings)` factory: lifespan (DB engine, Redis), routers, middleware, error handlers. Run with `uvicorn app.main:create_app --factory`. |
| `app/core/config.py` | All settings (Pydantic Settings, env vars). |
| `app/core/db.py` | Async SQLAlchemy engine/sessionmaker; lazy connections, `pool_pre_ping`. |
| `app/core/security.py` | argon2id, session tokens, CSRF tokens. |
| `app/core/middleware.py` | Pure-ASGI middlewares (safe for SSE/WebSockets): request id + `Cache-Control: no-store`; global CSRF check. |
| `app/core/errors.py` | Error envelope, exception handlers, dependency-outage classification. |
| `app/core/openapi.py` | Makes the published schema match the real error envelope. |
| `app/api/v1/` | Routers only (no business logic). `router.py` splits `public` vs `protected`. |
| `app/services/` | Business logic (`auth`, `users`, `audit`, `health`). Services commit transactions. |
| `app/repositories/` | DB queries per table. |
| `app/models/` | ORM models; every model must be imported in `app/models/__init__.py`. |
| `app/cli.py` | Admin CLI: `create-owner`, `reset-password`, `wait-for-db`. |
| `migrations/` | Alembic (async). Initial revision `0001`. |

Module rule: other modules call a module's **service**, never its repositories/tables.

Request pipeline (outermost first): `RequestContextMiddleware` → (CORS, only if configured)
→ `CSRFMiddleware` → router dependencies (`require_auth` for protected routes) → handler.

## Frontend (`apps/web`)

| Path | Role |
|---|---|
| `app/` | Routes. `(app)/` = authenticated area (wrapped by `AppShell`); `login/`; `healthz/` (container health). |
| `components/ui/` | shadcn/ui-style primitives. |
| `components/layout/` | `AppShell` (sidebar on ≥md, top bar + bottom tabs on phones), nav, page header. |
| `components/brand/logo.tsx` | The only place the brand mark is drawn (placeholder until the owner's PNG lands). |
| `features/` | Feature components and hooks (auth, preferences, system). |
| `lib/api/` | The only place that calls `fetch`. `client.ts` adds CSRF, retries once on `csrf_failed`, turns failures into `ApiError`. |
| `i18n/`, `messages/` | next-intl, no locale in URLs. `ru` (default) and `en`, identical keys (tested). |

State: server data via TanStack Query (`authKeys.me`, `systemKeys.health`). A global
`QueryCache`/`MutationCache` handler sends any `401` to `/login?next=…`. Zustand arrives
with the realtime store in Sprint 3. Auth is decided by the backend (`GET /auth/me`);
the UI only reflects it — there is no server-side redirect in Next.js (see decisions).

## Shared contracts

`packages/shared-types`: `openapi.json` (exported from FastAPI) → `src/api.gen.ts`
(openapi-typescript). Both committed; CI fails if either is stale.

## Model Gateway & chat (Sprint 2)

```mermaid
flowchart LR
    send["ChatService.send"] --> resolve["ModelGateway.resolve<br/>model → provider, decrypt key, price"]
    resolve --> adapter["provider adapter<br/>openai · anthropic · codex · claude_code · mock"]
    adapter -- "stream(): ChatChunk… result" --> streams["ChatStreamManager<br/>one task per answer"]
    streams --> sse["SSE subscribers"]
    streams --> save["persist the message<br/>+ usage ledger"]
    streams -. "after the answer" .-> bg["summary · memory learning"]
```

- `app/providers/` is the only place that imports a provider SDK (invariant 7). The shared types (`ChatRequest`, `ChatMessage`, `ToolCall`, `ToolSpec`, `ChatResult`) already carry tool calls for the agent runtime.
- Frontend: `features/chat/` — `useChatThread` mirrors server state (TanStack Query cache + SSE), `ChatThread` renders it with assistant-ui primitives via `useExternalStoreRuntime`; `lib/api/sse.ts` parses the stream.

## Agent engine (Sprint 3)

```mermaid
sequenceDiagram
    participant API as POST /agents/:id/run
    participant DB as PostgreSQL
    participant Q as ARQ queue
    participant W as Worker (Executor)
    API->>DB: task created → queued, run row, agent reserved
    API->>Q: enqueue(task_id) after COMMIT
    Q->>W: execute(task_id)
    W->>DB: claim (row lock, queued → running)
    loop each step
        W->>W: control.check → model step → tool calls
        W->>DB: checkpoint + agent.message event
    end
    W->>DB: reviewing → completed
```

- `app/agents/state.py` — state machines; `app/agents/engine.py` — the only code that changes statuses (each change = event in the same transaction).
- `app/events/bus.py` — ordered event log + publish-after-commit; `app/events/ws.py` — WS gateway; `app/events/snapshot.py`.
- `app/agents/control.py` — cooperative cancel/pause; `app/runtimes/` — runtime contract + native runtime (`runtimes/turns.py`: a run is a thread of turns, see below), which prepares a run and hands its turns to a driver when one drives the model (`runtimes/drivers.py`: Codex and Claude Code; provider names appear only there; what they share is in `runtimes/cli_run.py`); `app/workers/` — ARQ settings, jobs, restart recovery, sweeper.
- Frontend: `lib/realtime/` — `RealtimeClient` (resume, heartbeat, backoff, watchdog), Zustand store (mirror of server state), provider (events → TanStack Query invalidation). Pages: Tasks (list/detail with live history), Agent Office (cards with live status; Pixel Office in Sprint 5), Settings → kill switch.

## Orchestrator (Sprint 4)

`app/orchestrator/`: `plan.py` (schema + validation), `prompts.py`, `subagents.py` (creation with limits), `scheduler.py` (start ready subtasks within the active limit, pass results along dependencies, wake orchestrators), `messaging.py` (agent↔agent), `runtime.py` (`OrchestratorRuntime`, `SubagentRuntime`), `service.py` (start runs, chat hand-off, run trees), `mock_script.py` (scripted offline replies for tests). The executor's `after_task` hook runs a scheduling pass after every job.
Frontend: `features/runs/subagent-office.tsx` (runs, live subagents, messages, result); chat "Agents" mode and hand-off suggestion.

## Pixel Office (Sprint 5, redone 2026-12-03)

```mermaid
flowchart LR
    ws["WebSocket events"] --> store["realtime store<br/>Zustand"]
    store --> view["OfficeView<br/>React"] --> state["model/state.ts<br/>status → office state → behaviour"]
    state --> sim["model/sim.ts<br/>places, A* walks"] --> canvas["OfficeCanvas<br/>Canvas 2D + DOM tags"]
    view --> sheet["Agent panel / bottom sheet"] -- "approve · pause · stop · give task" --> rest["REST API"]
```

`apps/web/features/office/`: `model/` is pure and unit-tested — `state.ts` (server status, approvals
and the latest task → needs-owner / working / paused / done / idle → place, pose, bubble), `layout.ts`
(wide and tall floor plans from Pixel Agents' furniture, walkability, draw order), `path.ts` (A*),
`sim.ts` (desks kept per agent, lounge seats, the owner's line, walking), `look.ts` (character =
`fnv1a(id) % 12`), `labels.ts` (name tags without overlaps), `sheet.ts` (bottom-sheet drag).
`render/` draws a frame (`draw.ts`), loads and recolours the art (`assets.ts`, `colorize.ts`).
`office-canvas.tsx` runs the frame loop and moves the DOM buttons and name tags over the
characters; `office-view.tsx` derives states from the store; `agent-sheet.tsx` +
`agent-inspector.tsx` are the panel. The office only renders: it never changes agent state.
Art: `apps/web/public/office/` (see its CREDITS.md).

## Autonomous agents & memory (Sprint 6)

`app/memory/context.py` builds the memory block for one agent (scope, order, size budget, data fence); `app/services/memories.py` is CRUD + history + scope rules; `NativeRuntime.setup` builds it with the agent's recent work (`RunSetup.memory`), and every request of an agent run or of the Orchestrator opens its first user message with it (`with_context`); it is never part of the system prompt, which holds only moloko's instructions, and it is not saved in the run's transcript. Subagents get none.

`app/services/addressing.py` holds the owner's form of address (`users.address_as`): `normalize_profile_text` (one line, no control/invisible characters, at most `ADDRESS_AS_MAX_CHARS`) for the API and CLI, and `address_instruction`, the one quoted line put into the *instruction* part of the chat system prompt (`services/chat.py`), agent runs (`runtimes/native.py`) and the Orchestrator's planning/synthesis prompts. It is the owner's own setting, so it may be an instruction; memory and tool/web text never are.
Frontend: `features/agents/agent-form.tsx` (+ `agent-form-model.ts`, pure and unit-tested), `features/agents/agent-detail.tsx` (`/office/agents/[id]`), `features/memory/memory-panel.tsx` (agent memory with a "what the model sees" preview; shared memory in Settings).

## Tools, approvals, sandbox (Sprint 7)

```mermaid
flowchart TB
    call["model asks for a tool"] --> runner["ToolRunner<br/>tool_calls row"]
    runner --> auth{"authorize()"}
    auth -- "DENY" --> denied["result: denied"]
    auth -- "REQUIRE_APPROVAL" --> appr["approval row, task waiting_approval<br/>→ the owner decides → re-queue"]
    auth -- "ALLOW" --> run["tool.run()"] --> fenced["fenced result → model"]
    run -. "terminal_run" .-> sb["sandbox runner → fresh locked-down container<br/>Python · Node.js · git"]
    sb -. "network: packages" .-> egress["egress proxy → npm / PyPI only"]
    run -. "github_*" .-> gh["worker with the owner's token ⇄ GitHub<br/>(no token inside a container)"]
```

`app/tools/`: `base.py` (tool contract, categories, `args_hash`), `policy.py` (`authorize`), `registry.py` (catalog), `runner.py` (`ToolRunner`: records, approvals, execution, fencing), `mcp.py`, `builtin/` (files, terminal, web, github, memory). `app/sandbox/`: `base.py` (`Sandbox` interface), `client.py` (worker side), `runner.py` + `docker_api.py` (runner service), `egress.py` (the browser's and the package downloads' egress proxies). `app/workspaces/paths.py` (safe paths), `app/workspaces/archive.py` (safe unpacking of a repository archive), `app/services/{approvals,tools,integrations,mcp,workspaces}.py`.
Frontend: `features/approvals/` (card, badge, page), `features/integrations/` (tools, sandbox, GitHub, MCP, workspaces), `features/tasks/tool-calls.tsx` (actions + workspace files on the task page), `features/agents/agent-tools-field.tsx`, `features/settings/audit-log.tsx`. The realtime store keeps approvals from the snapshot and `approval.*` events.

## Stabilization (Sprint 8)

- `apps/web/proxy.ts` — CSP nonce per request; `app/manifest.ts`, `public/sw.js`, `public/offline.html`, `public/icons/` — PWA; `features/notifications/` + `lib/notifications/rules.ts` — which events notify.
- `backup` service: `infrastructure/backup/{loop,backup,restore-check}.sh`; `app/services/storage.py` reads its status (`/system/storage`) for Settings → Backups.
- `e2e/` — Playwright suite; `infrastructure/scripts/e2e.sh` — throwaway stack (`-p moloko-e2e`, own port and volumes) + owner + tests.

## Owner requests after the MVP (2026-11-01)

- **Search** (`app/search/`): `index.py` keeps `search_chunks` in step with memories, workspace files and chat files (worker cron); `query.py` searches by meaning (pgvector) or by words. Agents use the `knowledge_search` tool within their own scope.
- **Work memory** (owner request): every agent's prompt ends with "Your recent work" (its last `WORK_HISTORY_ITEMS` finished tasks; a part of a plan also sees the other parts' outcomes) built in `app/memory/context.py`, fenced as data, at most `WORK_HISTORY_CONTEXT_CHARS`. Finished tasks, agent↔agent messages and chat messages are indexed for search too; every agent has the read-only `work_search` / `work_read` tools (`ALWAYS_ALLOWED` in `app/tools/policy.py`, records read by `app/memory/work.py`). A task run by Codex or Claude Code gets them as moloko's task MCP (`api/v1/chat_mcp.py` with the task key, GitHub connected or not), through the same `authorize()`, `tool_calls` row and audit (`services/agent_github.py`).
- **Costs** (`app/services/usage.py`): every model call writes a `usage_records` row; the monthly budget emits `budget.warning` and can stop new model calls.
- **Voice & search provider** (`app/services/ai_services.py`): speech-to-text and embeddings through the owner's OpenAI-type provider.
- **Local speech-to-text** (`apps/stt`, compose services `stt` + `stt-models`): Whisper (faster-whisper, int8, CPU) behind an OpenAI-compatible API on the internal network; the backend's `app/services/stt.py` uses it first and falls back to the provider. `stt-models` downloads the pinned model once into a volume over its own network; `stt` has no internet.
- **Chess** (`apps/chess`, `app/chess/`, compose profile `chess`): a Node service with chess.js, the Stockfish binary and Lc0 with the Maia networks (the human-like opponent), both over UCI, on the internal network; the backend holds PGN/FEN as text and does the classification and the checked review. The worker's `chess_tick` imports from lichess / chess.com and analyses one game at a time under a Valkey lock.
- **Chat files** (`app/services/files.py`, `attachments.py`, `images.py`): uploads are parsed as they stream in and written straight to `FILE_STORAGE_ROOT` (`files` volume, backed up with the workspaces); the row keeps metadata and the text for prompts and search. Prompts get text within a character budget (newest message first, cut text marked), pictures within a picture budget (big ones as a downscaled copy made by PyAV in a child process), other files as a one-line description.
- **Browser** (`app/sandbox/runner.py` `/v1/browse`, `app/sandbox/egress.py`, `app/tools/builtin/browser.py`) and **export** (`app/services/export.py`).
- **Mascot** (`apps/web/features/mascot/`): one art file (`cow-art.json`) for the UI, the office (`engine/cow.ts`) and the icons.
- **Scheduled tasks** (`app/schedules/recurrence.py` rules → next run, `app/services/schedules.py`): the worker's `schedules` cron (every minute and at start-up) locks due rows (`FOR UPDATE SKIP LOCKED`) and starts each occurrence in one transaction through `prepare_start`, like a manual start; missed runs collapse into one catch-up run.

## Companion features (Sprints 9–18)

```mermaid
flowchart LR
    owner(["the owner's message"]) --> chat["chat answer"]
    chat -. "background" .-> learn["memory/learn.py<br/>facts"]
    learn --> facts[("memories<br/>valid_from / valid_to")]
    facts -- "hourly" --> profile[("profile_blocks")]
    facts & profile --> beat["outreach/engine.py<br/>heartbeat · digest"]
    beat --> out["moloko chat · push · Telegram"]
    profile --> prompts["every chat and agent prompt<br/>(fenced data)"]
```

| Area | Where | What it does |
|---|---|---|
| Costs (9) | `app/providers/pricing.py`, `prices.json`, `services/usage.py` | Prices (owner → built-in list → free → unknown), prompt-cache tokens, unpriced-model guard, `reprice-usage` CLI |
| Memory v2 (11) | `app/memory/learn.py` | After an answer, one call reads the owner's own message: add / update / close facts (time-valid), study topics |
| Profile (12) | `app/memory/profile.py`, `api/v1/profile.py` | Five always-in-prompt blocks; owner edits and locks; `profile_update` tool; hourly rewrite from facts |
| Roles (13) | `app/personas/`, `api/v1/personas.py` | Built-in and own personas; the chat's role is the first instruction of its prompt |
| Writes first (14) | `app/outreach/` | Heartbeat and digest (worker, every minute decides if due), delivery to chat / push / Telegram, Telegram polling |
| Voice (15) | `app/services/tts.py`, `api/v1/speech.py` | Speech output: local Kokoro → provider → device |
| Teacher (16) | moved to [moloko learn](https://github.com/mmeirbek/moloko-learn) (2026-12-02) | — |
| IDE (17) | `app/ide/`, `api/v1/{tokens,ide,skills}.py`, `apps/mcp/` | Personal access tokens, the token-only `/api/v1/ide/*` API, the stdio MCP bridge, skills |
| Spec first (18) | `orchestrator/plan.py`, `plan_approval.py`, `runtime.py` | A coding plan carries a spec; it waits for the owner's approval before parts are created |

Worker cron jobs (`app/workers/main.py`): run sweeper, housekeeping, the outbox relay (Web Push and Telegram), search
index, schedules, profile consolidation (hourly), outreach (every minute), Telegram polling (every
10 s), chess import and analysis (every minute, only with `CHESS_URL`).

## Agents on the T3 Code architecture (Sprint 22)

Design: `docs/superpowers/specs/2026-12-03-t3-agents-design.md`.

- **Threads and turns.** A run (`agent_runs`) is the thread; each model call of moloko's loop and
  each turn of Codex / Claude Code is an `agent_turns` row (`app/runtimes/turns.py`). A turn is
  opened before the call and closed in the same transaction as the run's checkpoint
  (transcript, usage ledger, `agent.message`), so the two cannot disagree. A turn still open when
  its run starts again — or when restart recovery finds its task `running` — was cut off: it is
  closed as `interrupted` and the run continues from the checkpoint; tool calls already recorded
  are not run again. The task page lists the turns (`features/tasks/task-turns.tsx`).
- **Outbox.** `agent_events` already was the outbox for the UI (same transaction, `seq`,
  replay or snapshot on reconnect, PostgreSQL polling behind Redis). Notifications that leave the
  server go through `app/events/outbox.py`: `bus.emit` adds the Web Push row in the event's
  transaction (`push/dispatcher.notice_for` decides and gives the dedupe key), the outreach adds
  the Telegram row; the worker's relay (every 5 s) leases rows with `FOR UPDATE SKIP LOCKED`,
  sends, marks — at least once, retried with backoff, `failed` after 8 attempts.
- **Git checkpoints.** `app/workspaces/checkpoints.py` keeps a shadow bare repository per
  workspace in `<WORKSPACE_ROOT>/.checkpoints/<id>.git` (outside the folder an agent's sandbox
  mounts) with the workspace as its work tree; the project's own `.git` is never touched. The
  native runtime snapshots before a run's first turn and after each turn whose tools ran; the
  CLI drivers after each CLI turn (`services/checkpoints.take`, never fails a task). Restore
  writes the target tree from a temporary index and deletes files it does not have, after
  checkpointing the current state. A file lock serializes capture and restore per workspace
  across the API and the worker; both images have `git`.
- **Codex over `codex app-server`.** The Codex service (`app/codex_service/server.py`) keeps one
  long-lived `codex app-server` child and speaks JSON-RPC to it over stdio: `thread/start` or
  `thread/resume`, `turn/start`, and its notifications (`item/completed`,
  `thread/tokenUsage/updated`, `turn/completed`) translated into the `codex exec --json` events the
  backend already reads, so `/v1/run` keeps its contract. A stop or pause closes the stream and
  the service sends `turn/interrupt` (Codex keeps running). `POST /v1/steer` puts the owner's
  note into the turn in progress (`turn/steer`); the worker tries it every 2 s while Codex
  streams and takes the note from the inbox only when it got in — otherwise (an older service,
  `CODEX_MODE=exec`, the turn just ended) the note goes as the next turn, as before. Approval
  requests are declined (runs use `approvalPolicy: never`). `CODEX_MODE=exec` brings back one
  `codex exec` per prompt.
- **Pictures for the subscription CLIs.** A chat answer through Claude Code or Codex sends the
  conversation as one prompt plus the pictures the chat chose for the model
  (`providers/codex_provider.chat_prompt`: numbered "picture N" in the text; past 20 MB of
  base64 the oldest are left out). `/v1/run` of both services takes `images: [{media_type, data}]` (bodies up to
  32 MB). Claude Code gets them as image blocks of one stream-json user message
  (`--input-format stream-json`, `client_composed: true`); Codex as app-server `image` inputs
  (data URLs), or with `CODEX_MODE=exec` as `--image` files in a fresh `/tmp` folder removed
  after the run. Nothing is written into the workspaces.
