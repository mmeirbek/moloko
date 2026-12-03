# Sprint 22 — agents on the T3 Code architecture (design)

Owner (2026-12-03): «работа агентов, а точнее его архитектуру надо брать у T3 Code».
Issues: #98 (threads and turns), #99 (outbox), #100 (git checkpoints), #101 (`codex app-server`).

## T3 Code, checked first

`pingdotgg/t3code`: MIT, active (pushed 2026-12-03), ~88k stars. **REFERENCE** only
(`docs/external-repositories.md`): it is TypeScript/Effect on SQLite; we read the design and
re-implement the ideas in our Python code. Nothing is copied.

What it does (server `apps/server/src/orchestration-v2`, `checkpointing`, `vcs/GitVcsDriver.ts`):

| Area | T3 Code |
|---|---|
| Model | thread → runs (one user message each) → provider turns → turn items (message, command, file change, approval, checkpoint…). Projections are tables updated in the same transaction as the events. |
| Events | append-only event table with a global `sequence`; commands carry an id with a receipt table, so a repeated command returns the stored result. Clients resume `afterSequence` (≤128 events / 1 MiB), else a snapshot. |
| Outbox | `effect_outbox` rows written in the event transaction; deterministic `effect_id` is the idempotency key (`ON CONFLICT DO NOTHING`); workers claim with one `UPDATE … RETURNING`, guarded by `lease_owner`; retry with backoff (≤5 attempts, ≤30 s); serialized per thread; settled rows pruned after 7 days. At startup "process-bound" effects (start a provider turn) are cancelled, replay-safe ones requeued. |
| Checkpoints | per scope and run ordinal, ref `refs/t3/…/checkpoints/<scope>/ordinal/<N>`: temporary `GIT_INDEX_FILE`, `read-tree HEAD`, `add -A`, `write-tree`, `commit-tree`, `update-ref`. Captured by an outbox effect after the run settles; baseline (N−1) taken lazily. Diff = N−1..N (`numstat`, then patch). Restore = `git restore --source` + `git clean -fd`; refuses a file restore unless the worktree belongs to this thread. Non-git folders get no checkpoints. Nested repos are their own scopes. |
| Codex | one long-lived `codex app-server` (JSON-RPC over stdio): `initialize`, `thread/start`/`thread/resume`, `turn/start`, `turn/steer`, `turn/interrupt`; notifications `item/started`, `item/completed`, `turn/completed`, deltas, `thread/tokenUsage/updated`; approval requests answered as JSON-RPC responses. Codex pinned at 0.166.0 (the same version as ours). |
| Claude Code | the Agent SDK in streaming-input mode (one session across turns), `resume`, `canUseTool` for approvals. |
| Restart | unfinished runs/turns are marked cancelled ("the server restarted"); optionally a system message "continue where you left off, check that the last action did not take effect" resumes the native thread (≤3 times in 5 min). |

## What moloko already had

Much of the T3 shape exists under other names, and the invariants already demand it:

- `agent_events` is an append-only log with a global `seq`, written in the state change's
  transaction (`app/events/bus.py`, invariant 4); the WebSocket resumes by `seq` or sends a
  snapshot, and polls PostgreSQL so a lost Redis publish only delays an event.
- A run checkpoints its transcript into `agent_runs.state` after every model step; a resumed run
  continues there; tool calls are rows keyed by `(run_id, call_id)`, so a call never runs twice;
  recovery parks a run whose side-effecting call was in flight (`unknown_outcome`).
- Codex and Claude Code are drivers behind `runtimes/drivers.py` (#50).

So the sprint fills the gaps rather than rebuilding: the steps were only events (no row to query,
no status for a half-done step), notifications were at-most-once, coding work could not be
inspected or rolled back per step, and Codex was a fresh process per prompt.

## Decisions

### 1. Threads and turns (#98)

- **The thread is the existing `agent_runs` row** (one execution of a task); it is not copied into
  a new `threads` table. A second table with the same lifetime would only have to be kept in step.
  A task's follow-ups and continuations already make new runs, like T3's runs inside a thread.
- **New table `agent_turns`**: one row per model call of moloko's own loop (`kind=model`) or per
  CLI turn of Codex / Claude Code (`kind=cli`, its commands and file edits in `items`). Fields:
  ordinal, the run step it produced, status (`running | completed | failed | interrupted`), the new
  input it answered (excerpts), output, tool calls, model, usage and cost, error, times.
- A turn is opened (`running`) in its own transaction before the model call, and closed in the
  **same transaction** as the run checkpoint, the usage ledger row and the `agent.message` event.
  So "the transcript says step 3 happened" and "turn 3 is completed" can never disagree.
- **Restart:** a turn still `running` when its run starts again (worker killed, recovery
  requeued the task) is closed as `interrupted` and a new turn opens; the run continues from the
  checkpoint (pending tool calls run once, from their rows). Nothing is replayed blind, matching
  T3's "mark it cancelled, continue from the last durable point". Pause, stop and failures close
  the open turn with the matching status.
- **History:** the migration builds turns from the stored `agent.message` events (one model turn
  each; usage and tool calls are in their payload) and one CLI turn per Codex / Claude Code run
  from its `agent.codex_step` events. Events stay; the task page keeps rendering steps from them.
- The task page shows the turns (status, model, tokens, cost, time) per run; `turn.updated`
  events keep it live.

### 2. Outbox (#99)

- `agent_events` already is the event outbox for the UI. The gap is **notifications that leave
  the server**: Web Push moved its cursor before sending (a crash lost them) and Telegram was sent
  after the commit (a crash between lost it, a failure was never retried).
- **New table `outbox`**: `bus.emit` adds one row per channel (`push`, `telegram`) for the event
  types that notify, in the same transaction. `dedupe_key` (unique per channel, e.g.
  `task:<id>:task.completed`) makes a repeated event one delivery, like T3's deterministic
  `effect_id`. Rows of a rolled-back transaction never exist.
- **Relay** (worker cron, every 5 s; the worker's cron is `unique`, and claims use
  `FOR UPDATE SKIP LOCKED` with a lease, so two relays never take one row): send, then mark sent.
  A crash after sending and before marking sends again — at-least-once; Web Push's `topic` and
  the notification `tag` collapse the repeat on the phone. Failures retry with backoff
  (5 s · 2ⁿ, at most 15 min) up to 8 attempts, then `failed` with the error kept. Stale ones
  (older than 15 min for push) are `skipped`, as before. Sent rows are pruned after 7 days.
- The WebSocket keeps Redis pub/sub as the fast path and PostgreSQL as the truth; its dedupe is
  the event `seq`. No SSE is added.

### 3. Git checkpoints (#100)

- **Where:** a separate bare git directory per workspace, `<WORKSPACE_ROOT>/.checkpoints/<id>.git`,
  with the workspace as its work tree. It is outside every task's own folder, so an agent's
  sandbox (which mounts only its workspace) cannot see or change it, and a repository the agent
  cloned keeps its own `.git`, index and HEAD untouched. T3 writes refs into the project's own
  repository; we cannot, because most workspaces are not repositories and the shadow history
  must not end up in a push.
- **How:** temporary `GIT_INDEX_FILE`, `git add -A` (the workspace's `.gitignore` files apply; we
  also exclude `node_modules`, `.venv`, `__pycache__`, `.cache`), `write-tree`, `commit-tree`
  with the previous checkpoint as parent, `update-ref refs/moloko/checkpoints/<n>`. Rows in
  `workspace_checkpoints` (workspace, run, turn, commit, files changed, lines added/removed).
- **When:** a baseline when a run starts, then after every turn that may have changed files
  (moloko's loop: after a step's tool calls ran; Codex / Claude Code: after each CLI turn). An
  unchanged tree records nothing. A checkpoint that fails (timeout, disk) is logged and never
  fails the task.
- **Diff:** checkpoint vs its parent, `--numstat` for the list and a per-file patch on demand,
  capped; binary files are listed, not shown. The phone view is a list of files, each opening its
  patch.
- **Revert:** the owner picks a checkpoint; refused while a task works in that workspace. First a
  checkpoint of the current state is taken (so the revert can itself be undone), then files are
  restored from the target tree (`read-tree` into a temporary index + `checkout-index -a -f`) and
  files that the target does not have are deleted. Ignored and excluded files are not touched.
  It writes an audit row and a `workspace.reverted` event. Nested repositories are stored as
  gitlinks by git, so their files are not in checkpoints — documented, not hidden.
- `git` is added to the API image (the API and the worker share it).

### 4. `codex app-server` and Claude Code (#101)

- The pinned Codex 0.166.0 has `codex app-server` (checked with the real binary: `initialize`,
  `thread/start`, `turn/start`, `thread/resume` in the same process; no sign-in → the turn fails
  with 401, read as `auth_failed`). The Codex service keeps one app-server child and translates
  its notifications into `codex exec --json` events, so `/v1/run` and the backend driver keep
  their contract. Stop → `turn/interrupt` (Codex stays). Usage per turn = the thread's running
  total minus the total before the turn.
- Owner notes during a turn: `POST /v1/steer` → `turn/steer` with `expectedTurnId`. The worker
  peeks at the inbox every 2 s while events stream and removes the notes only if they got in;
  otherwise they go as the next turn (unchanged behaviour). Server requests (approvals) are
  answered with an error: runs use `approvalPolicy: never` in the container sandbox.
- `CODEX_MODE=exec` (service env) keeps the old one-process-per-prompt path.
- Claude Code: unchanged (`claude -p`, `--resume` for the next turn). Mid-turn steering through
  `--input-format stream-json` is a follow-up: its mid-turn semantics are undocumented and need a
  Claude sign-in to verify.

## Alternatives not taken

- **A full event-sourced rewrite** (projections rebuilt from events, command receipts) — T3's
  core, but moloko's rows already are the state and the engine writes the event with them; a
  rewrite would be machinery without a user-visible gain.
- **Snapshots without git** (our own content store) — less code to depend on, but no diff tool,
  and the owner asked for git.
- **Checkpoints inside the project's `.git`** — see above.
- **Exactly-once Telegram** — impossible without the receiver's help; at-least-once with a dedupe
  key is the honest promise.
