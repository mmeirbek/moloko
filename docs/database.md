# Database

PostgreSQL 17 is the single durable store (spec invariant 2). Schema is managed only by
Alembic migrations in `apps/api/migrations/versions/`.

## Conventions

- UUID primary keys (generated in Python, `uuid4`). `timestamptz` everywhere (UTC).
- `created_at` / `updated_at` on every table except append-only ones.
- Every owned table gets a `user_id` (multi-user later without reshaping data).
- Constraint/index names come from the naming convention in `app/models/base.py`.
- A test (`tests/test_migrations_and_audit.py`) runs upgrade → compare with models → downgrade → upgrade
  on a scratch database, so models and migrations can't drift.

## Tables (revision 0001)

### `users`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| username | varchar(64) unique | stored lower-case; created via CLI |
| password_hash | varchar(255) | argon2id |
| display_name | varchar(128) null | |
| is_active | bool default true | inactive users cannot log in; their sessions stop working |
| last_login_at | timestamptz null | |
| session_ttl_hours | int null | (0012) the owner's own sign-in lifetime; NULL = `SESSION_TTL_HOURS`; applied within `SESSION_TTL_MIN_HOURS..SESSION_TTL_MAX_HOURS` |
| address_as | text null | (0013) how moloko addresses the owner in every answer (e.g. «Мейрбек Максатович»); NULL = no particular form. Stored normalised: one line, whitespace collapsed, no control/invisible characters, at most `ADDRESS_AS_MAX_CHARS` (a setting, so the column is plain text) |
| created_at, updated_at | timestamptz | |

### `sessions`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users (cascade) | indexed |
| token_hash | varchar(64) unique | SHA-256 of the cookie token; the raw token is never stored |
| expires_at | timestamptz | indexed; absolute expiry (sign-in time + the user's lifetime; shortened, never extended, when the user picks a shorter one) |
| last_seen_at | timestamptz | updated at most every `SESSION_TOUCH_INTERVAL_SECONDS` |
| revoked_at | timestamptz null | set on logout / password reset |
| ip_address, user_agent | varchar null | informational |
| created_at, updated_at | timestamptz | |

### `audit_logs` (append-only)
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| created_at | timestamptz | |
| actor_type | varchar(32) | `user` \| `agent` \| `system` \| `anonymous` |
| actor_id, user_id | uuid null | **no FK** — history survives account deletion |
| action | varchar(64) | e.g. `auth.login`, `auth.login_failed`, `auth.login_blocked`, `auth.logout`, `auth.session_ttl_changed`, `auth.password_confirm_failed`, `auth.password_confirm_blocked`, `user.created`, `user.password_reset`, `user.profile_updated` (details `{via: api\|cli, changed[], <field>: {old, new}}`), `agent.restored` |
| outcome | varchar(16) | `success` \| `failure` \| `denied` |
| resource_type, resource_id | varchar null | |
| ip_address | varchar null | |
| details | jsonb | never secrets; failed logins store only `subject_key` (hash of the username) |

Trigger `audit_logs_append_only` raises on any UPDATE or DELETE. Index `(action, created_at)`
serves the login lockout query.

## Workflow

```bash
cd apps/api
uv run alembic revision --autogenerate -m "add conversations"   # then review the file
uv run alembic upgrade head
```
In Docker, the backend entrypoint applies pending migrations on start.

## Tables (revision 0002 — Sprint 2)

### `model_providers`
`id, user_id → users, kind (openai|anthropic|mock), name (unique per user), base_url?, api_key_encrypted? (Fernet "v1:…"), api_key_hint? ("…abcd"), enabled, created_at, updated_at`

### `model_configs`
`id, user_id, provider_id → model_providers (cascade), model (provider's id; unique per provider), display_name?, enabled, is_default, input_price_per_mtok?, output_price_per_mtok? (numeric, USD), params jsonb {temperature?, max_tokens?}, created_at, updated_at`

### `conversations`
`id, user_id, title, model_config_id? → model_configs (set null), last_message_at, created_at, updated_at` — index `(user_id, last_message_at)`.

### `messages`
`id, conversation_id → conversations (cascade), user_id, role (user|assistant), content, status (streaming|completed|failed|cancelled), model_config_id?, provider_kind?, model?, input_tokens?, output_tokens?, cost_usd?, error_code?, error_message?, error_id?, agent_run_id? (Sprint 4), completed_at?, created_at, updated_at` — index `(conversation_id, created_at)`.
An assistant reply is created as `streaming` in the same transaction as the question (1 µs later, so ordering is stable).

## Tables (revision 0003 — Sprint 3)

- **`agents`** — profile (spec 8.3): `name, description, agent_type (orchestrator|subagent|autonomous), specialization, model_config_id, system_prompt, autonomy_level, allowed_tools jsonb[], permissions jsonb, status (AgentStatus), paused_from, current_task_id, parent_agent_id, run_id (subagents), depth, limits jsonb, memory_settings jsonb, runtime, config_version, archived_at`.
- **`agent_runs`** — one execution — the **thread** of sprint 22: `agent_id, task_id, parent_run_id, status (TaskStatus values), phase, plan jsonb, state jsonb (checkpoint: transcript, elapsed, in_flight), steps, usage jsonb, result, error_*, conversation_id, started_at, finished_at`.
- **`agent_turns`** — one turn of a run (sprint 22): `(run_id, ordinal)` unique; `user_id, task_id, kind (model|cli), status (running|completed|failed|interrupted), step (→ tool_calls.step), input jsonb (what was new: task, tool results, owner notes; excerpts), output, tool_calls jsonb, items jsonb (a CLI turn's commands and edits), model, usage jsonb, cost_usd, error_code, started_at, finished_at`. Opened before the call, closed in the checkpoint's transaction; built from `agent.message` / `agent.codex_step` events for older runs (migration 0042).
- **`tasks`** — `title, description, task_type, status, priority (-1/0/1), deadline, agent_id, run_id, parent_task_id (subtasks), attempt, retry_of_id, depends_on jsonb, progress, result, status_reason, error_*, created_by, extra jsonb, started_at, completed_at`.
- **`agent_events`** — append-only (trigger): `seq bigint identity unique, type, version, created_at, user_id, agent_id, task_id, run_id, payload jsonb`; indexes `(user_id, seq)`, `(run_id, seq)`, `(task_id, seq)`.
- **`outbox`** — notifications that leave the server (sprint 22): `user_id, event_id → agent_events, channel (push|telegram), dedupe_key` (unique per channel), `status (pending|sent|skipped|failed), attempts, available_at, leased_until, last_error, created_at, sent_at`. Written by `bus.emit` / the outreach in the event's transaction; settled rows pruned after 7 days.
- **`idempotency_keys`** — `(user_id, scope, key)` unique, `request_hash, response_status, response_body`.
- **`system_settings`** — `(user_id, key)` unique, `value jsonb` (kill switch).

## Tables (revision 0004 — Sprint 4)

- **`agent_messages`** — `created_at, user_id, run_id (root run), sender_agent_id, receiver_agent_id, task_id?, message_type (task_result|error|context|note), content jsonb {summary, result, artifacts, notes}, status (delivered|refused), error?`.
- Subagents are `agents` rows with `agent_type = subagent`, `parent_agent_id`, `run_id` = root run, `depth`, `runtime` (`orchestrator` if it may delegate further).

## Tables (revision 0005 — Sprint 6)

- **`memories`** — `user_id, agent_id? (NULL = shared; FK → agents, cascade), memory_type (user|agent|project|task_context|conversation_context), project?, title, content, pinned, revision, created_by (user|agent|system|learned), created_at, updated_at, valid_from, valid_to? (set = no longer true, kept as history), superseded_by? (FK → memories, set null), source_message_id? (a learned fact's chat message; FK → messages, set null)`; index `(user_id, agent_id)`. Prompts and search use only rows with `valid_to IS NULL`.
- **`conversations.learn_memory`** — moloko learns facts about the owner from this chat (default true; Sprint 11).
- **`profile_blocks`** — the owner's profile (Sprint 12): `user_id, key (about|goals|projects|skills|help_style), content, locked, revision, updated_by (user|agent|moloko), created_at, updated_at`; unique `(user_id, key)`.
- **`profile_block_revisions`** — `block_id (FK → profile_blocks, cascade), user_id, revision, content, changed_by, created_at`; unique `(block_id, revision)`.
- **`personas`** — roles for chats (Sprint 13): `user_id, key (friend|mentor|reviewer|custom-…), builtin, name, emoji, summary, instructions, is_default, created_at, updated_at`; unique `(user_id, key)`. `conversations.persona_id` (FK → personas, set null).
- **`learning_topics`, `review_cards`, `review_logs`** — dropped in migration 0030 (2026-12-02): teacher mode moved to moloko learn.
- **`memory_revisions`** — one row per saved version: `memory_id (FK → memories, cascade), user_id, revision, memory_type, agent_id, project, title, content, pinned, changed_by, created_at`; unique `(memory_id, revision)`. Forgetting a memory deletes its revisions too.
- `agents.memory_settings` is validated: `{enabled, include_shared, projects[], max_context_chars}` (defaults omitted).

## Tables (revision 0006 — Sprint 7)

- **`tools`** — `(user_id, name)` unique; `source (builtin|mcp), server_id?, remote_name?, description, category?, input_schema jsonb, enabled, available`.
- **`mcp_servers`** — `(user_id, slug)` unique; `name, url, secret_encrypted?, enabled, status, last_error, last_checked_at, server_info jsonb`.
- **`integrations`** — `(user_id, kind)` unique (`github`); `config jsonb (login, allowed_repos), secret_encrypted, secret_hint, enabled, status, last_error, last_checked_at`.
- **`workspace_checkpoints`** — git snapshots of a workspace (sprint 22): `workspace_id, task_id?, run_id?, turn_id? → agent_turns, kind (start|turn|before_revert|revert), commit_sha, parent_sha, files_changed, additions, deletions, created_at`. The commits live in `<WORKSPACE_ROOT>/.checkpoints/<workspace_id>.git` (deleted with the workspace's files).
- **`workspaces`** — `name, kind (task|project), task_id? (root task), cleaned_at?`; **`workspace_files`** — `(workspace_id, path)` unique; `size, sha256, deleted, last_task_id, last_agent_id, last_tool_call_id`.
- **`tool_calls`** — `(run_id, call_id)` unique; `task_id, agent_id, step, tool_name, category, args jsonb, args_hash, decision, decision_reason, approval_id, status, result, is_error, duration_ms, started_at, finished_at`.
- **`approvals`** — `agent_id, task_id, run_id, tool_call_id → tool_calls, tool_name, category, args (preview), args_hash, summary, resources jsonb, consequences, reason, status (pending|approved|rejected|expired|cancelled), expires_at, resolved_at, used_at`.
- `agents.workspace_id` → `workspaces` (project workspace, SET NULL).

## Tables (revision 0007 — Sprint 8)

- **`attachments`** — `user_id, conversation_id → conversations (cascade), message_id? → messages (cascade; NULL until sent), filename, content_type, size, sha256, text, created_at, updated_at`. Text files only; the content lives in PostgreSQL (and therefore in backups).

## Tables (revision 0008 — after Sprint 8)

- **`push_subscriptions`** — `user_id → users (cascade), endpoint (unique), p256dh, auth, kinds jsonb, locale, label, failures, last_sent_at`. The VAPID key pair (`push_vapid`, private key encrypted) and the dispatcher cursor (`push_cursor`) live in `system_settings`.
- `mcp_servers.headers jsonb` (extra request headers, e.g. `X-MCP-Readonly`) and `auth_source` (`token` = the server's own token, `github` = the Integrations → GitHub token).
- Tasks the Orchestrator gives to the owner's agents carry `extra.assigned = true` and `extra.root_run` (no schema change).

## Tables (revisions 0009–0010 — owner requests)

- **`usage_records`** — append-only ledger: `user_id, source (chat|agent|orchestrator), agent_id?, agent_name?, task_id?, run_id?, conversation_id?, model_config_id? (SET NULL), provider_kind, model, input_tokens, output_tokens, cost_usd?, created_at`; index `(user_id, created_at)`. Budget settings and sent alerts live in `system_settings` (`budget`, `budget_alerts`).
- `attachments.kind` (`text|image|pdf`), `data bytea` (picture/PDF bytes, deferred), `pages` (PDF).
- **`search_chunks`** (0011, pgvector) — derived, rebuilt from sources: `user_id, source_type (memory|file|attachment), source_id, agent_id?, memory_type?, project?, workspace_id?, conversation_id?, title, chunk_index, text, content_hash, model?, embedding vector?`; index `(user_id, source_type, source_id)`, and a GIN index on `to_tsvector('simple', title || ' ' || text)` for word search (0052; `query.py` must use the same expression). Migration 0011 also creates the `vector` extension and re-indexes all tables once (Alpine → Debian image).

## Tables (revision 0014b — scheduled tasks, owner request 2026-11-02)

- **`schedules`** — the owner's scheduled tasks: `user_id → users (cascade), title, description, target (orchestrator|agent), agent_id? → agents (SET NULL)`; the rule in local time: `kind (once|hourly|daily|weekly|monthly), at_time "HH:MM"?, weekdays jsonb (ISO 1 = Monday…7), day_of_month?, interval_hours?, run_at? (once), timezone (IANA)`; state: `enabled, next_run_at?, busy_since? (waiting for a busy agent), last_run_at?, last_task_id? → tasks (SET NULL), last_outcome? (started|skipped|failed), last_reason?`. Indexes `(enabled, next_run_at)` (the worker's due query, `FOR UPDATE SKIP LOCKED`), `(user_id, created_at)`, `agent_id`. A started task is an ordinary top-level task with `created_by = "schedule"` and `extra.schedule_id`.

## Tables (revision 0014c — own templates, per-agent budgets)

- **`agent_templates`** — the owner's own templates ("Save as template"): `user_id → users (cascade), name (unique per user), description, specialization?, model_config_id? (SET NULL), system_prompt, autonomy_level, allowed_tools jsonb, permissions jsonb, limits jsonb, memory_settings jsonb, monthly_budget_usd numeric(12,2)?, source_agent_id? → agents (SET NULL), created_at, updated_at`. No memory, history or workspace.
- `agents.monthly_budget_usd numeric(12,2)?` — the agent's own monthly limit (NULL = none).
- `usage_records.budget_agent_id?` — whose budget a call counts against (the agent, or for a subagent the nearest non-subagent above it; NULL for chat); index `(budget_agent_id, created_at)`. Backfilled by the migration through the `parent_agent_id` chain. Sent per-agent alerts live in `system_settings` (`agent_budget_alerts:<agent id>` = `{month, limit_usd, sent[]}`).

## Tables (revision 0014d — passkeys, owner request 2026-11-02)

- **`webauthn_credentials`** — the owner's passkeys (sign in with Face ID / Touch ID): `user_id → users (cascade, indexed), credential_id bytea (unique; never logged), public_key bytea (COSE), sign_count bigint, transports jsonb, name (≤64), aaguid, backed_up (synced passkey), last_used_at, created_at, updated_at`. Only public data — the private key stays on the device. Challenges are not stored here: they live in Valkey for `WEBAUTHN_CHALLENGE_TTL_SECONDS`, single-use.

## Tables (revision 0016a — work memory, owner request 2026-11-02)

- `search_chunks` gets three more source types — `task` (finished tasks of every agent, subagents and the Orchestrator included), `agent_message` (delivered agent↔agent messages) and `chat_message` (completed user/assistant chat messages) — and the columns `peer_agent_id?` (an agent message's receiver; `agent_id` is the sender, or the agent that did the task), `run_id?`, `source_at?` (when the work happened) and `meta jsonb` (display fields: status, role, message type, task id, agent names). Their `content_hash` is a cheap version (status + last change), so a pass reads only ids and versions and loads the text of at most `WORK_INDEX_BATCH` changed ones, newest first; each takes at most `WORK_INDEX_MAX_CHUNKS` chunks. A deleted chat (cascade) leaves the index on the next pass.
- Nothing about the work is deleted by the system: task rows, runs (with their transcripts), tool calls, agent messages, events and chats stay in PostgreSQL; archived subagents are only marked archived. Files of finished task workspaces are kept too (`WORKSPACE_TASK_TTL_DAYS=0` by default; a positive value deletes only the files, never the records).

## Tables (revision 0033 — chess, issue #66)

- **`chess_accounts`** — `user_id → users (cascade), site (lichess|chesscom), username, enabled, synced_until? (Lichess: the newest game imported), etag? (chess.com: the current month's ETag), last_sync_at?, last_error?`; unique `(user_id, site)`.
- **`chess_games`** — imported games: `user_id → users (cascade), site, site_game_id` (unique per user and site), `url, played_at, my_color, white, black, white_rating?, black_rating?, result, my_result (win|loss|draw|unknown), speed, time_control, eco, opening, pgn` (as the site sent it; untrusted), the analysis: `analysis_status (queued|running|done|failed|skipped), priority (1 now, 0 = first-import backfill, at night), evals jsonb` (per ply; before the analysis possibly Lichess's own, marked `source: lichess`), `accuracy?, blunders, mistakes, inaccuracies, review?, review_kind?, review_model?, analysis_error?, analysed_at?`. Indexes `(user_id, played_at)`, `(analysis_status, priority)`. Removing an account keeps its games.
- **`chess_mistakes`** — the owner's inaccuracies, mistakes and blunders of a game (`game_id → chess_games (cascade)`), replaced on every analysis: `ply, fen` (before the move), `played_san, best_san, lines jsonb` (the engine's MultiPV lines), `win_before, win_after, win_drop` (the mover's Win%), `severity, phase, tags jsonb, clock_ms?`. Index `(user_id, severity)`.

## Tables (revision 0045 — video studio, issue #68)

Files live in the `media` volume (`MEDIA_ROOT`, `/data/media`), one folder per project; the
tables keep paths relative to it. The volume is not in the database backup.

- **`video_projects`** — `user_id → users (cascade), title, status (idea|scripted|ready|posted|archived), language, idea, hook, script jsonb` (scenes `{say, on_screen, visual_query, asset_id?}`), `voice_mode (own|tts|none), voice_asset_id?` (plain uuid, no FK: the asset may be deleted first), `planned_for?, notes`. Index `(user_id, status)`.
- **`media_assets`** — every file: `user_id, project_id? → video_projects (cascade), kind (voice|clip|image|render|poster), source (own|pexels|pixabay|tts|render), source_url?, author?, licence?, attribution?` (stock credits), `filename, content_type, path, sha256?, bytes, duration_s?, width?, height?, meta jsonb` (the trimmed voice path and its word times). Index `(project_id, kind)`.
- **`video_renders`** — one render run: `project_id (cascade), status (queued|running|done|failed|cancelled), step (voice|words|stock|render), edl jsonb` (exactly what was sent to ffmpeg), `output_asset_id?, poster_asset_id? → media_assets (set null), error?, timings jsonb, started_at?, finished_at?`. Indexes `(project_id, created_at)`, `(status)`. One run at a time; a run left `running` by a stopped worker goes back to `queued`.
- **`video_posts`** — where the owner posted it by hand: `project_id (cascade), render_id?, platform (tiktok|youtube|instagram), url, external_id?, posted_at, method (manual), ai_label`. Index `(project_id)`. View stats come with the learning loop (a later PR).
