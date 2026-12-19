"""Application settings.

Everything configurable lives here and is read from environment variables
(spec section 7). Nothing in the codebase may hardcode hostnames, secrets or limits.
"""

from __future__ import annotations

import re
from decimal import Decimal
from functools import lru_cache
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# A DNS name (labels of letters, digits and hyphens) — what WebAuthn accepts as an RP ID.
_LABEL = r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?"
_HOSTNAME_RE = re.compile(rf"^(?=.{{1,253}}$){_LABEL}(\.{_LABEL})*$")
_IPV4_RE = re.compile(r"^\d+(\.\d+){3}$")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "moloko"
    environment: Literal["development", "test", "production"] = "production"
    log_level: str = "INFO"

    # --- Data stores ---------------------------------------------------------
    database_url: str = Field(description="postgresql+asyncpg://user:pass@host:5432/db")
    redis_url: str = Field(description="redis://host:6379/0")
    db_pool_size: int = Field(5, ge=1, le=50)
    db_max_overflow: int = Field(5, ge=0, le=50)

    # --- Secrets -------------------------------------------------------------
    secret_key: SecretStr = Field(description="Signs CSRF tokens. At least 32 characters.")
    # Encrypts provider credentials at rest. Required from Sprint 2 (providers).
    app_encryption_key: SecretStr | None = None

    # --- Sessions / cookies ---------------------------------------------------
    # How long a sign-in lasts (absolute expiry). The owner may choose their own value
    # within [min, max] (confirmed with the password); this is the default.
    session_ttl_hours: int = Field(168, ge=1, le=24 * 90)
    session_ttl_min_hours: int = Field(1, ge=1, le=24 * 90)
    session_ttl_max_hours: int = Field(24 * 90, ge=1, le=24 * 90)
    session_touch_interval_seconds: int = Field(300, ge=0)
    session_cookie_name: str = "moloko_session"
    csrf_cookie_name: str = "moloko_csrf"
    csrf_header_name: str = "X-CSRF-Token"
    # Must stay true behind Tailscale Serve (HTTPS). Set false only for plain-http local dev.
    cookie_secure: bool = True

    # --- Login brute-force protection ----------------------------------------
    login_max_failures: int = Field(5, ge=1)
    login_lockout_seconds: int = Field(900, ge=1)

    # --- Passkeys (WebAuthn: sign in with Face ID / Touch ID) --------------------
    # The site's domain exactly as the browser shows it, without scheme or port, e.g.
    # moloko.tail1234.ts.net, and the full origin(s), e.g. https://moloko.tail1234.ts.net
    # (comma-separated). Both empty = passkeys off, password only — e.g. on an
    # http://127.0.0.1 test stack: WebAuthn needs a real domain name.
    webauthn_rp_id: str | None = None
    webauthn_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # Shown by the device when it saves the passkey ("moloko — owner").
    webauthn_rp_name: str = Field("moloko", min_length=1, max_length=64)
    # How long one passkey prompt stays valid. Its challenge is single-use.
    webauthn_challenge_ttl_seconds: int = Field(300, ge=30, le=900)
    webauthn_max_credentials: int = Field(20, ge=1, le=100)
    # Short-lived cookie that binds a sign-in prompt to the browser that asked for it.
    webauthn_cookie_name: str = "moloko_passkey"

    # --- Owner profile ----------------------------------------------------------
    # Longest form of address the owner may set (users.address_as). It goes into the
    # instruction part of every prompt that talks to the owner, so it stays short.
    address_as_max_chars: int = Field(80, ge=10, le=500)

    # --- HTTP ----------------------------------------------------------------
    # Comma-separated. Empty = same-origin only (the default behind the reverse proxy).
    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # --- AI providers (official API keys only — spec 13.5) ---------------------
    # Optional fallbacks: a provider configured in the UI without its own key uses these.
    openai_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    provider_timeout_seconds: float = Field(120.0, gt=0)
    provider_max_retries: int = Field(2, ge=0, le=10)
    provider_retry_base_delay_seconds: float = Field(1.0, ge=0)
    # Built-in model prices (USD per million tokens) used when the owner entered none;
    # unset = the list shipped with moloko (app/providers/prices.json).
    price_catalog_path: str | None = None
    # Anthropic prompt caching: repeated prefixes (agent loops, long chats) cost ~10x less.
    anthropic_prompt_cache: bool = True
    # Deterministic offline provider for tests and demos. Never enable in production.
    enable_mock_provider: bool = False
    # False = no paid API keys at all: Anthropic and the official OpenAI API cannot be added,
    # enabled or called, and OPENAI_API_KEY / ANTHROPIC_API_KEY are ignored. Codex with the
    # ChatGPT sign-in, local models and the free platforms keep working (owner, 2026-12-01).
    allow_paid_api_keys: bool = True
    # The monthly cost limit (USD, stop at the limit) until the owner saves one in Settings →
    # Costs. Empty = no limit on a fresh install. A budget the owner saved is never changed.
    default_monthly_limit_usd: Decimal | None = Field(Decimal(10), ge=0)

    # --- Chat -----------------------------------------------------------------
    chat_context_max_messages: int = Field(40, ge=1, le=500)
    # Text of earlier messages a chat answer sees (characters). Also at most
    # CHAT_HISTORY_CONTEXT_SHARE of the model's context window when its config says how big it
    # is. Older messages are folded into the summary before they leave this budget.
    chat_history_max_chars: int = Field(60_000, ge=2000, le=5_000_000)
    chat_history_context_share: float = Field(0.4, gt=0, le=0.9)
    chat_max_output_tokens: int = Field(4096, ge=1)
    chat_title_max_chars: int = Field(60, ge=10, le=200)
    # Attached files: any type, any size, any number (0 = no limit). The original is
    # streamed to FILE_STORAGE_ROOT; what the model sees is cut to a budget (below).
    chat_attachment_max_bytes: int = Field(0, ge=0)
    chat_attachments_per_message: int = Field(0, ge=0)
    # Uploads stop (507) when the disk would have less free space than this.
    chat_upload_min_free_bytes: int = Field(1_000_000_000, ge=0)
    # Text kept in the database per file (decoded text / PDF text) for prompts and search.
    chat_attachment_text_max_chars: int = Field(2_000_000, ge=1000, le=50_000_000)
    # Pages read from a PDF (0 = all) and the time allowed for it; the file is kept anyway.
    chat_pdf_max_pages: int = Field(0, ge=0)
    chat_pdf_timeout_seconds: float = Field(60.0, gt=0, le=3600)
    # Attachment text put into one model request (all files, newest message first). It is
    # also capped at CHAT_ATTACHMENT_CONTEXT_SHARE of the model's context window when the
    # model config says how big it is (params.context_window, in tokens).
    chat_attachment_prompt_max_chars: int = Field(200_000, ge=1000, le=20_000_000)
    chat_attachment_context_share: float = Field(0.5, gt=0, le=0.9)
    chat_chars_per_token: float = Field(3.0, gt=0.5, le=10)
    # Pictures are sent to vision models at most this big (longest side, bytes); larger
    # ones get a downscaled copy for the model, the original is kept. Bigger than
    # CHAT_IMAGE_MAX_PIXELS = not decoded at all (shown to the model as a note).
    chat_image_model_max_side: int = Field(1568, ge=256, le=8000)
    chat_image_model_max_bytes: int = Field(3_500_000, ge=100_000, le=20_000_000)
    chat_image_max_pixels: int = Field(100_000_000, ge=1_000_000, le=1_000_000_000)
    chat_image_timeout_seconds: float = Field(60.0, gt=0, le=600)
    # How many of the most recent pictures in a chat are sent to the model again, and the
    # most pictures sent in one request (the rest are listed by name).
    chat_context_images: int = Field(4, ge=0, le=20)
    chat_images_per_request: int = Field(20, ge=1, le=100)
    # Pictures an agent's tools showed it (screenshots, view_image): only the latest this many
    # are sent again with each step; older ones stay named by their path in the workspace.
    agent_tool_images: int = Field(4, ge=0, le=20)
    # A long chat never forgets: messages that no longer fit into CHAT_CONTEXT_MAX_MESSAGES
    # are condensed into a rolling summary (stored on the conversation, made in the
    # background after an answer). CHAT_SUMMARY_MODEL = the name of one of your models
    # (e.g. a cheaper one); empty = the chat's own model. INPUT_MAX_CHARS = how much new
    # conversation text one summary call reads.
    # The chat hands work (code, repositories, commands, websites, several steps) to the
    # agents by itself; questions it answers itself.
    chat_auto_handoff: bool = True
    # The web chat's answers may use tables, code and ```chart blocks (services/chat_format.py).
    chat_rich_answers: bool = True
    # The chat reads the owner's GitHub (repositories, files, issues, PRs, CI) with moloko's
    # read tools; changes go to the agents (services/chat_github.py).
    chat_github_tools: bool = True
    # Where the claude-code service's CLI reaches those tools (MCP over HTTP, on the
    # claude-code-rpc network); empty = Claude Code in the chat gets no GitHub tools.
    chat_mcp_url: str = "http://backend:8000/api/v1/chat-mcp"
    # How long one chat answer's tool key is accepted.
    chat_mcp_token_ttl_seconds: int = Field(900, ge=60, le=7200)
    # Agents' tasks run by Claude Code: git in the CLI goes through moloko's git proxy, which
    # adds the GitHub token on the server (services/agent_github.py); empty = no access to
    # private repositories for those tasks. The same task key opens the task's MCP tools.
    agent_git_url: str = "http://backend:8000/api/v1/git"
    # How long one CLI turn's task key is accepted (a finished run ends it at once anyway).
    agent_git_key_ttl_seconds: int = Field(7200, ge=300, le=86_400)
    # How long a push / pull request waits for the owner's approval before git is told to
    # try again later (the CLI's own command timeout is about two minutes).
    agent_git_approval_wait_seconds: float = Field(60.0, ge=0, le=600)
    # The chat always reads the shared memory about the owner (pinned first) and uses it quietly.
    chat_pinned_memory: bool = True
    chat_summary_enabled: bool = True
    chat_summary_max_chars: int = Field(4000, ge=500, le=50_000)
    chat_summary_model: str = ""
    chat_summary_input_max_chars: int = Field(30_000, ge=2000, le=500_000)
    # Recall: before answering, the best matches from the owner's other chats, tasks and
    # memory (through search) are given to the model as data. TYPES = search source types.
    chat_recall_enabled: bool = True
    chat_recall_top_k: int = Field(5, ge=1, le=20)
    chat_recall_max_chars: int = Field(3000, ge=200, le=20_000)
    chat_recall_timeout_seconds: float = Field(2.0, gt=0, le=30)
    # Voice mode: a spoken answer starts within a second or so. VOICE_MODEL = the model voice
    # mode uses when the device asks for the fastest (the name of one of your models; the
    # first enabled one with this name, else the chat's own). VOICE_RECALL_TIMEOUT_SECONDS =
    # the recall's time box for a spoken answer.
    chat_voice_model: str = "sonnet"
    chat_voice_recall_timeout_seconds: float = Field(0.5, gt=0, le=30)
    chat_recall_types: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "memory",
            "episode",
            "attachment",
            "task",
            "chat_message",
            "agent_message",
        ]
    )

    # --- Agent execution limits (spec 7.2; enforced in code, not prompts) -------
    # Parts of one Orchestrator plan running at the same time (each on one of the agents).
    max_active_parts_per_run: int = Field(5, ge=1, le=50)
    # Plans the Orchestrator runs at once (it is free while the agents do the parts); more
    # tasks wait in line and start by themselves.
    orchestrator_max_tasks_at_once: int = Field(5, ge=1, le=50)
    # New agents the Orchestrator may create in one plan when none of the owner's fits
    # (they join the office and stay); 0 = it only uses the owner's agents.
    orchestrator_max_new_agents: int = Field(3, ge=0, le=10)
    # How many of the owner's models the Orchestrator sees when it plans (strongest first).
    orchestrator_max_models_listed: int = Field(40, ge=0, le=500)
    max_steps_per_run: int = Field(50, ge=1, le=1000)
    run_timeout_seconds: int = Field(1800, ge=10)
    max_retries_per_step: int = Field(2, ge=0, le=10)
    max_parallel_tool_calls: int = Field(3, ge=1, le=20)
    approval_ttl_minutes: int = Field(60, ge=1)
    # A call whose arguments are longer than this (JSON characters) is refused instead of
    # asking: nobody can review it, and the approval card would show only part of it.
    approval_max_args_chars: int = Field(100_000, ge=10_000, le=1_000_000)
    # A coding plan unanswered this long is cancelled (it can be continued or started over).
    plan_approval_ttl_hours: int = Field(24, ge=1)
    max_subtasks_per_plan: int = Field(8, ge=1, le=50)
    # Longest reply an agent's model may write in one step (a model's own `max_tokens` param
    # wins). Code and documents need room: 4096 cut files off mid-way. A reply that still
    # hits the limit is not executed; the agent is told to continue in smaller parts, at
    # most AGENT_MAX_CUT_OFFS times in a row before the task fails with `output_truncated`.
    agent_max_output_tokens: int = Field(16_000, ge=256, le=200_000)
    agent_max_cut_offs: int = Field(3, ge=0, le=20)
    # Replying in a finished task's chat continues it: an agent without a saved conversation
    # (the Orchestrator) gets its earlier answers (fenced as data) and the owner's replies —
    # at most this many turns, each answer cut to this many characters.
    task_followup_turns: int = Field(5, ge=1, le=50)
    # The milk bottle of a working agent: half full after this many steps (an estimate).
    task_progress_half_steps: int = Field(4, ge=1, le=100)
    task_followup_answer_max_chars: int = Field(8000, ge=500, le=200_000)
    # Per-agent monthly budgets: the owner is warned when an agent has spent this share of
    # its own limit; at 100 % its new model calls are refused.
    agent_budget_warn_percent: int = Field(80, ge=10, le=99)
    # How many own templates ("Save as template") the owner may keep.
    agent_templates_max: int = Field(50, ge=1, le=1000)
    # Agents talking to each other directly (agent_ask / agent_tell, no Orchestrator):
    # how long an asking agent waits for the answer, how deep a chain A→B→C… may go,
    # how many questions one task may ask, and the size of one message and its files.
    agent_ask_timeout_minutes: int = Field(30, ge=1, le=24 * 60)
    agent_ask_max_hops: int = Field(3, ge=1, le=10)
    agent_asks_per_task: int = Field(10, ge=1, le=100)
    agent_message_max_chars: int = Field(20_000, ge=500, le=200_000)
    agent_message_max_files: int = Field(10, ge=0, le=100)

    # --- Memory (spec 17) ---------------------------------------------------------
    # Max characters of saved memory put into one agent's prompt (per-agent may be lower).
    memory_context_max_chars: int = Field(8000, ge=500, le=200_000)
    memory_entry_max_chars: int = Field(4000, ge=100, le=100_000)
    # Sprint 11: after a chat answer, a model reads the owner's own new messages and adds,
    # updates or closes facts about the owner. The owner switches it in Settings → Memory
    # and per chat; this is the server-wide master switch.
    memory_learn_enabled: bool = True
    # One of your enabled models by name (a cheap one is enough); empty = CHAT_SUMMARY_MODEL,
    # else the chat's own model.
    memory_learn_model: str = ""
    memory_learn_max_facts: int = Field(5, ge=1, le=20)  # changes per message at most
    memory_learn_input_max_chars: int = Field(4000, ge=200, le=50_000)
    memory_learn_known_max: int = Field(80, ge=0, le=500)  # current facts shown to the model
    memory_learn_min_chars: int = Field(12, ge=0, le=1000)  # shorter messages are skipped
    # Room for facts and episodes in one JSON reply: a cut-off reply parses to nothing.
    memory_learn_max_tokens: int = Field(2048, ge=200, le=16_000)
    # Reflect once this many new owner messages are waiting in a chat (and always when older
    # messages are folded into the summary). 1 = after every message.
    memory_reflect_every_messages: int = Field(4, ge=1, le=100)
    # Memory v3: episodes — what happened in the owner's life, when, what they felt (only in
    # their own words) and how it ended. Learned in the same reflection call as facts (no extra
    # model call); open ones and those of the last 7 days go into chat prompts within
    # EPISODES_CONTEXT_MAX_CHARS.
    memory_episodes: bool = True
    episodes_context_max_chars: int = Field(1200, ge=200, le=20_000)
    # Memory v3: the chat can search memory and, when learning is on, remember, correct and
    # forget facts mid-answer (app/memory/chat_tools.py) — only in the owner's own words.
    chat_memory_tools: bool = True
    chat_memory_writes_per_answer: int = Field(3, ge=0, le=20)
    chat_memory_tool_steps: int = Field(3, ge=1, le=10)  # model steps per answer at most
    # Sprint 12: the owner's profile — five short blocks always in chat and agent prompts.
    profile_enabled: bool = True
    profile_block_max_chars: int = Field(1200, ge=100, le=10_000)
    # moloko rewrites unlocked blocks from the current facts at most this often (hours),
    # and only when facts changed since (the check runs hourly).
    profile_consolidate_hours: int = Field(1, ge=1, le=24 * 30)
    profile_consolidate_max_tokens: int = Field(2048, ge=200, le=16_000)  # longest rewrite
    # Memory v3: rules about how the owner likes to be helped (👍/👎, their words in chat).
    # The longest rule; how many times one feedback chip must repeat (within
    # HELP_EVIDENCE_DAYS) before moloko proposes a rule from it; rules from one reflection.
    help_pref_max_chars: int = Field(300, ge=40, le=2000)
    help_propose_min_evidence: int = Field(3, ge=1, le=100)
    help_evidence_days: int = Field(30, ge=1, le=365)
    help_learn_max: int = Field(2, ge=0, le=10)
    # Memory v3: the nightly tidy-up (memory/sleep.py). Every 30 minutes the worker takes an
    # owner who has been quiet for MEMORY_SLEEP_IDLE_MINUTES and was tidied more than
    # MEMORY_SLEEP_HOURS ago: merges duplicate facts, closes stale ones, proposes patterns and
    # keeps the profile short. Never more than MEMORY_SLEEP_MAX_CALLS model calls and
    # MEMORY_SLEEP_MAX_USD dollars per run. Model: MEMORY_SLEEP_MODEL, else MEMORY_LEARN_MODEL.
    # Reply size per call: MEMORY_SLEEP_MERGE_MAX_TOKENS for merging duplicates,
    # MEMORY_SLEEP_REPLY_MAX_TOKENS for closing stale facts and finding patterns.
    memory_sleep_enabled: bool = True
    memory_sleep_model: str = ""
    memory_sleep_idle_minutes: int = Field(120, ge=1, le=24 * 60 * 7)
    memory_sleep_hours: int = Field(24, ge=1, le=24 * 30)
    memory_sleep_max_calls: int = Field(6, ge=0, le=50)
    memory_sleep_max_usd: float = Field(0.05, ge=0, le=10)
    memory_sleep_merge_max_tokens: int = Field(1500, ge=100, le=16000)
    memory_sleep_reply_max_tokens: int = Field(800, ge=100, le=16000)
    # Projects (#128): the worker sorts a chat that has been quiet for PROJECTS_IDLE_MINUTES and
    # where the owner wrote at least PROJECTS_MIN_MESSAGES messages into a project — once, with
    # one call of PROJECTS_MODEL (else MEMORY_LEARN_MODEL / CHAT_SUMMARY_MODEL / the default
    # model); at most PROJECTS_BATCH chats or tasks per owner every two minutes.
    projects_auto_enabled: bool = True
    projects_model: str = ""
    projects_idle_minutes: int = Field(10, ge=0, le=24 * 60)
    projects_min_messages: int = Field(2, ge=1, le=50)
    projects_batch: int = Field(5, ge=1, le=50)
    projects_input_max_chars: int = Field(3000, ge=500, le=20_000)
    # Patterns the owner accepted go into chat prompts within this many characters.
    observations_context_max_chars: int = Field(600, ge=100, le=10_000)
    # Sprint 13: the longest role description (it goes into every answer's prompt).
    persona_max_chars: int = Field(4000, ge=200, le=50_000)
    # New chats start with the owner's default role (false = no role unless chosen).
    chat_default_persona: bool = True
    # Sprint 14: moloko writes first (heartbeat, morning digest, Telegram). The owner turns it
    # on in Settings → Notifications; false here switches it off for the whole server.
    outreach_enabled: bool = True
    # One of your enabled models by name (a cheap one is enough); empty = CHAT_SUMMARY_MODEL,
    # else your default model.
    outreach_model: str = ""
    # Longest morning or evening message (tokens).
    outreach_ritual_max_tokens: int = Field(700, ge=100, le=8000)
    # Longest reply of a «should I write?» check, and of the morning digest (tokens).
    outreach_check_max_tokens: int = Field(600, ge=100, le=8000)
    outreach_digest_max_tokens: int = Field(1200, ge=100, le=8000)
    # IDE bridge: how much of a coding session's transcript the model reads, and the longest
    # session note (tokens).
    ide_session_input_max_chars: int = Field(20_000, ge=1000, le=200_000)
    ide_session_max_tokens: int = Field(600, ge=100, le=8000)
    # «Сделать навык из задачи»: how much of the task the model reads, and the longest draft.
    skill_draft_input_max_chars: int = Field(30_000, ge=1000, le=200_000)
    skill_draft_max_tokens: int = Field(2000, ge=200, le=16_000)
    # Sprint 18: a coding plan (one with a spec) waits for the owner's yes before any code.
    # The owner switches it per account; full access for all agents also skips it.
    coding_spec_gate: bool = True
    # "Your recent work" in every agent's prompt (owner request: agents remember what they
    # did): how many of its last finished tasks, and at most how many characters in all.
    # 0 = off.
    work_history_items: int = Field(10, ge=0, le=100)
    work_history_context_chars: int = Field(4000, ge=0, le=50_000)

    # --- Worker (ARQ) ------------------------------------------------------------
    worker_max_jobs: int = Field(10, ge=2, le=100)
    # Agent runs at once (each up to RUN_TIMEOUT_SECONDS); below WORKER_MAX_JOBS, so the
    # worker's scheduled jobs always find a free slot. A task over it stays queued.
    worker_max_runs: int = Field(7, ge=1, le=99)
    # Queued tasks older than this are re-enqueued by the sweeper (duplicates are harmless).
    worker_requeue_after_seconds: int = Field(30, ge=5)
    # How often a running agent re-checks the DB for cancel/pause requests.
    worker_control_poll_seconds: float = Field(1.0, gt=0)

    # --- Scheduled tasks (owner request) ---------------------------------------------
    # How many schedules one owner may keep, and the shortest repeat ("every N hours").
    schedules_max_per_user: int = Field(50, ge=1, le=1000)
    schedule_min_interval_minutes: int = Field(60, ge=60, le=1440)
    # A due schedule whose agent is busy waits this long for it (checked every tick), then
    # that run is skipped. 0 = skip at once.
    schedule_busy_wait_minutes: int = Field(30, ge=0, le=720)
    # Due schedules started per worker tick (the rest follow on the next tick).
    schedule_due_batch: int = Field(20, ge=1, le=500)

    # --- Realtime ------------------------------------------------------------------
    # Clients missing more events than this get a fresh snapshot instead of a replay.
    realtime_max_replay: int = Field(500, ge=10)
    realtime_heartbeat_seconds: float = Field(25.0, gt=0)

    # --- Storage ---------------------------------------------------------------
    workspace_root: str = "/data/workspaces"
    file_storage_root: str = "/data/files"
    workspace_max_file_bytes: int = Field(1_000_000, ge=1000)  # one file read/written by a tool
    workspace_max_files: int = Field(20_000, ge=10)  # files scanned per workspace
    # Folders whose files a command's change list skips (installed packages, caches, build
    # output, git internals): `npm ci` must not flood the file records, the search index or
    # the scan limit above. They stay in the workspace and are still listed and readable.
    workspace_untracked_dirs: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "node_modules",
            ".git",
            ".next",
            ".cache",
            ".turbo",
            "__pycache__",
            ".venv",
            ".pytest_cache",
            ".mypy_cache",
            ".ruff_cache",
        ]
    )
    # Task workspaces of finished tasks are deleted this many days later (0 = never, the
    # default: the work of agents is kept). The task records stay in PostgreSQL either way.
    workspace_task_ttl_days: int = Field(0, ge=0)

    # Where the backup service writes (mounted read-only into the backend for its status).
    backup_dir: str = "/backups"
    backup_max_age_hours: int = Field(36, ge=1)
    # The hour (UTC) the backup service makes the daily copy; the backend only shows it.
    backup_hour: int = Field(3, ge=0, le=23)
    # Warn when the last good off-site copy (offsite-last.json in backup_dir) is older.
    offsite_max_age_hours: int = Field(48, ge=1)
    disk_warn_free_percent: float = Field(10.0, ge=0, le=90)

    # --- Tools (spec 15) ----------------------------------------------------------
    tool_timeout_seconds: float = Field(60.0, gt=0, le=3600)
    tool_output_max_chars: int = Field(20_000, ge=500, le=500_000)
    # The largest artifact version (its UTF-8 bytes) an agent or the chat may save.
    artifact_max_bytes: int = Field(1_000_000, ge=1_000, le=20_000_000)

    # --- Sandbox (spec 16). The worker talks to the sandbox runner; only the runner
    # talks to Docker. Unset SANDBOX_URL = the terminal tool is unavailable.
    sandbox_url: str | None = None
    sandbox_runner_token: SecretStr | None = None
    # Python 3.12 + Node.js 22 + git (infrastructure/docker/sandbox-runner.Dockerfile).
    sandbox_image: str = "moloko-sandbox:local"
    sandbox_cpus: float = Field(1.0, gt=0, le=16)
    # Room for `npm ci`, a type check and a Next.js build (512 MB / 128 were too small).
    sandbox_memory_mb: int = Field(2048, ge=64, le=65_536)
    sandbox_pids_limit: int = Field(512, ge=16, le=4096)
    # The longest one command may run; a command that does not say runs at most
    # SANDBOX_DEFAULT_TIMEOUT_SECONDS (so a hung program does not hold the agent for long).
    sandbox_timeout_seconds: int = Field(600, ge=1, le=3600)
    sandbox_default_timeout_seconds: int = Field(120, ge=1, le=3600)
    sandbox_allowed_commands: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "python",
            "python3",
            "pip",
            "pytest",
            "ls",
            "cat",
            "head",
            "tail",
            "wc",
            "grep",
            "find",
            "sort",
            "uniq",
            "diff",
            "echo",
            "mkdir",
            "touch",
            "cp",
            "mv",
            "sed",
            "awk",
            "tar",
            "gzip",
            "gunzip",
            "unzip",
            "git",
            "make",
            "node",
            "npm",
            "npx",
        ]
    )
    # `terminal_run` with network "packages" may reach only these hosts (HTTPS, through the
    # `egress-packages` proxy, which gets the same list; public addresses only).
    # cdn.playwright.dev / playwright.download.prss.microsoft.com: Playwright's browser builds
    # (`npx playwright install chromium` for browser tests).
    sandbox_package_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "registry.npmjs.org",
            "pypi.org",
            "files.pythonhosted.org",
            "cdn.playwright.dev",
            "playwright.download.prss.microsoft.com",
        ]
    )
    # Runner side: how sandbox containers get the workspace (a named volume in compose,
    # or a host directory for development).
    sandbox_workspaces_volume: str | None = "moloko_workspaces"
    sandbox_workspaces_host_path: str | None = None
    docker_socket: str = "/var/run/docker.sock"

    # --- Web (spec 15.6 Browser) ---------------------------------------------------------
    web_fetch_timeout_seconds: float = Field(20.0, gt=0, le=120)
    web_fetch_max_bytes: int = Field(2_000_000, ge=10_000, le=50_000_000)
    web_fetch_allowed_ports: Annotated[list[int], NoDecode] = Field(
        default_factory=lambda: [80, 443]
    )
    searxng_url: str | None = None  # optional self-hosted search; unset = no web_search

    # --- Integrations ----------------------------------------------------------------
    integration_timeout_seconds: float = Field(20.0, gt=0, le=120)
    mcp_timeout_seconds: float = Field(30.0, gt=0, le=600)
    # --- Voice input: the local Whisper service first (no key, no cost), else the
    # owner's OpenAI provider. Empty STT_URL = no local service.
    stt_url: str | None = None
    # --- Semantic search: the local embedding model first (service `embed`, profile `embed`:
    # text-embeddings-inference serving BAAI/bge-m3 on the CPU; no key, no cost), else the
    # owner's OpenAI provider. Empty EMBED_URL = no local model.
    embed_url: str | None = None
    # --- Codex signed in with the owner's ChatGPT account (service `codex`, owner's decision
    # 2026-11-04). Unset CODEX_URL = off. Agents whose model is a Codex model run through it.
    codex_url: str | None = None
    codex_service_token: SecretStr | None = None
    codex_run_timeout_seconds: int = Field(3600, ge=60, le=86_400)
    # --- Claude Code signed in with the owner's Claude subscription (service `claude-code`,
    # issue #63). Unset CLAUDE_CODE_URL = off. The sign-in stays in that container; agents whose
    # model is a Claude Code model run through it. Models are the CLI's own aliases.
    claude_code_url: str | None = None
    claude_code_service_token: SecretStr | None = None
    claude_code_run_timeout_seconds: int = Field(3600, ge=60, le=86_400)
    claude_code_models: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["sonnet", "opus", "haiku", "fable"]
    )
    # The `codex` and `claude-code` services reach only these hosts (HTTPS, through the
    # `egress-cli` proxy, which gets the same list); empty = any public host.
    cli_egress_hosts: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # --- Chess (optional service `chess`, COMPOSE_PROFILES=chess). Unset CHESS_URL = off.
    chess_url: str | None = None
    chess_service_token: SecretStr | None = None
    chess_request_timeout_seconds: int = Field(300, ge=10, le=3600)
    # Import: every this many minutes; at most this many games on an account's first import.
    chess_sync_minutes: int = Field(15, ge=1, le=24 * 60)
    chess_backfill_games: int = Field(200, ge=0, le=5000)
    # Older games (the first import) are analysed only in these hours of the owner's day ("1-7").
    chess_night_hours: str = Field("1-7", pattern=r"^\d{1,2}-\d{1,2}$")
    # Games of other speeds (bullet, ultraBullet) are imported but not analysed.
    chess_analyse_speeds: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["blitz", "rapid", "classical", "correspondence"]
    )
    # Engine budget in nodes (reproducible, independent of load): every move, and a deeper
    # MultiPV pass at each of the owner's mistakes. Interactive evaluations use time.
    chess_nodes_per_ply: int = Field(1_000_000, ge=10_000, le=20_000_000)
    chess_nodes_deep: int = Field(4_000_000, ge=10_000, le=20_000_000)
    chess_eval_movetime_ms: int = Field(1500, ge=100, le=5000)
    # A short review per game written by a model that only explains the engine's lines;
    # false (or no usable model) = the template review. CHESS_REVIEW_MODEL: one of your enabled
    # models by name; empty = CHAT_SUMMARY_MODEL, else your default model.
    chess_review_enabled: bool = True
    chess_review_model: str = ""
    chess_lichess_url: str = "https://lichess.org"
    chess_chesscom_url: str = "https://api.chess.com"
    # The teacher (#127): a model explains the engine's lines while the owner plays or asks.
    # CHESS_COACH_MODEL: one of your enabled models by name; empty = CHESS_REVIEW_MODEL, then
    # CHAT_SUMMARY_MODEL, then your default. Without a usable model the teacher uses templates.
    chess_coach_enabled: bool = True
    chess_coach_model: str = ""
    # Engine budgets: a move in a game with the teacher (the most any level may search), and
    # "what to do here?" (MultiPV 3). Nodes, not time: the laptop's load does not change them.
    chess_coach_nodes: int = Field(300_000, ge=10_000, le=5_000_000)
    chess_coach_ask_nodes: int = Field(1_000_000, ge=10_000, le=10_000_000)
    chess_coach_max_tokens: int = Field(450, ge=100, le=2000)
    # Longest written review of a finished game (tokens).
    chess_review_max_tokens: int = Field(700, ge=100, le=8000)
    stt_model: str = "large-v3-turbo"  # must match the `stt` service's STT_MODEL
    stt_timeout_seconds: float = Field(900.0, gt=0, le=7200)  # a 15-minute recording
    stt_connect_timeout_seconds: float = Field(3.0, gt=0, le=60)
    stt_health_cache_seconds: float = Field(15.0, ge=0, le=600)
    # Must match the `embed` service's model; its vectors' size (bge-m3: 1024).
    embed_model: str = Field("BAAI/bge-m3", min_length=1, max_length=100)
    embed_dimensions: int = Field(1024, ge=64, le=4096)
    embed_timeout_seconds: float = Field(300.0, gt=0, le=900)
    embed_connect_timeout_seconds: float = Field(3.0, gt=0, le=60)
    embed_health_cache_seconds: float = Field(15.0, ge=0, le=600)
    # Texts per request to the local model (the service accepts at most 32).
    embed_batch_size: int = Field(16, ge=1, le=32)
    # Largest recording accepted, and the provider API's own cap (OpenAI: 25 MB).
    voice_upload_max_bytes: int = Field(200_000_000, ge=10_000, le=2_000_000_000)
    transcription_provider_max_bytes: int = Field(25_000_000, ge=10_000)
    # --- Semantic search and provider voice (through the owner's OpenAI provider) ----
    # Model names are defaults; the owner can change them in Settings → Voice & search.
    transcription_model: str = "gpt-4o-mini-transcribe"
    # --- Speech output (Sprint 15): the local service first (no key; its languages only),
    # else the owner's OpenAI provider, else the browser's own voice (in the app). The local
    # service is Kokoro (`tts`, model "kokoro") or Piper with Russian (`tts-ru`, #117, model
    # "piper").
    tts_url: str | None = None
    tts_local_model: str = "kokoro"
    tts_local_voice: str = "af_heart"
    # The local service's languages (ISO codes); text in another language goes to the
    # provider. Empty = the engine's own: Kokoro en,es,fr,hi,it,ja,pt,zh; Piper ru,en.
    tts_local_languages: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # Send the role's voice (coral, onyx…) to the local service, which picks a female or male
    # voice by it. Empty = only for Piper (Kokoro does not know those names).
    tts_local_role_voice: bool | None = None
    tts_provider_model: str = "gpt-4o-mini-tts"
    tts_provider_voice: str = "coral"
    tts_max_chars: int = Field(4000, ge=100, le=20_000)
    tts_timeout_seconds: float = Field(60.0, gt=0, le=600)
    # --- Video studio (#68): media volume, the `render` service (compose profile "video"),
    # stock clips. Empty RENDER_URL = rendering off (projects and scripts still work).
    media_root: str = "/data/media"
    render_url: str | None = None
    render_timeout_seconds: float = Field(1200.0, gt=0, le=7200)
    render_connect_timeout_seconds: float = Field(3.0, gt=0, le=60)
    render_progress_seconds: float = Field(2.0, gt=0, le=60)
    video_upload_max_bytes: int = Field(1_000_000_000, ge=1_000_000, le=20_000_000_000)
    video_max_scenes: int = Field(12, ge=1, le=40)
    video_scene_max_chars: int = Field(600, ge=50, le=4000)
    video_script_model: str = ""  # empty = the owner's default model
    video_script_max_tokens: int = Field(2000, ge=200, le=16_000)
    video_stock_max_bytes: int = Field(60_000_000, ge=1_000_000, le=1_000_000_000)
    video_stock_cache_seconds: int = Field(86_400, ge=0, le=604_800)  # Pixabay asks for 24 h
    video_cleanup_days: int = Field(30, ge=0, le=3650)  # 0 = keep stock clips forever
    pexels_api_key: SecretStr | None = None
    pixabay_api_key: SecretStr | None = None
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = Field(1536, ge=64, le=4096)
    search_chunk_chars: int = Field(1200, ge=200, le=8000)
    search_max_results: int = Field(8, ge=1, le=50)
    search_index_batch: int = Field(32, ge=1, le=256)
    # Chunks embedded per indexing pass (every 30 s): a backfill after switching the model
    # goes a pass at a time and never holds the worker for long.
    search_embed_chunks_per_pass: int = Field(32, ge=1, le=10_000)
    # Work history in search (finished tasks, agent↔agent messages, chat messages): how
    # many of them are (re)indexed per pass (a backfill goes newest first, a pass at a
    # time, so the worker never stalls) and how many chunks one of them may take.
    work_index_batch: int = Field(100, ge=1, le=2000)
    work_index_max_chunks: int = Field(20, ge=1, le=200)
    # --- Web Push (notifications while the app is closed) ---------------------------
    # Contact for the push services (VAPID "sub"): mailto:you@your-domain or an https:// URL.
    # While it is the placeholder, the site's own address (WEBAUTHN_ORIGINS) is used: Apple
    # refuses placeholder contacts.
    push_contact: str = "mailto:owner@moloko.invalid"
    push_ttl_seconds: int = Field(86_400, ge=60, le=2_419_200)
    # The outbox (Web Push, Telegram): how long a relay holds a notice it is sending, how many
    # tries before it gives up, and how many days settled notices are kept.
    outbox_lease_seconds: int = Field(120, ge=10, le=3600)
    outbox_max_attempts: int = Field(8, ge=1, le=50)
    outbox_keep_days: int = Field(7, ge=1, le=365)
    # Subscriptions may only point to these push services (no requests to anything else).
    push_allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "fcm.googleapis.com",
            "*.push.services.mozilla.com",
            "updates.push.services.mozilla.com",
            "web.push.apple.com",
            "*.notify.windows.com",
        ]
    )

    # github_checkout: a repository unpacked into the workspace (archive and its files).
    github_checkout_max_bytes: int = Field(300_000_000, ge=1_000_000, le=10_000_000_000)
    github_checkout_max_files: int = Field(10_000, ge=10, le=200_000)
    # github_commit_files: files in one commit, and their total size.
    github_commit_max_files: int = Field(300, ge=1, le=5000)
    github_commit_max_bytes: int = Field(20_000_000, ge=10_000, le=500_000_000)
    # How long one checkout or multi-file commit may take in all.
    github_transfer_timeout_seconds: float = Field(300.0, gt=0, le=3600)

    # The official GitHub MCP server (github/github-mcp-server, hosted by GitHub).
    github_mcp_url: str = "https://api.githubcopilot.com/mcp/"
    # «Войти через GitHub» (OAuth device flow): the Client ID of the owner's own OAuth App.
    # Empty = the one saved in Settings → Integrations → GitHub; set here, it overrides that.
    github_oauth_client_id: str = Field("", max_length=64)
    # Expiring sign-ins (8 h tokens): the worker renews one this many seconds before it ends.
    github_refresh_before_seconds: int = Field(3600, ge=60, le=6 * 3600)
    # A message in the moloko chat after every renewal (each) or only when one fails (failures).
    github_renewal_notices: Literal["each", "failures"] = "each"

    @field_validator("secret_key")
    @classmethod
    def _secret_key_strength(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError(
                "SECRET_KEY must be at least 32 characters (use: openssl rand -hex 32)"
            )
        return value

    @field_validator(
        "sandbox_url",
        "sandbox_runner_token",
        "searxng_url",
        "webauthn_rp_id",
        "stt_url",
        "embed_url",
        "codex_url",
        "codex_service_token",
        "render_url",
        "pexels_api_key",
        "pixabay_api_key",
        "claude_code_url",
        "claude_code_service_token",
        "chess_url",
        "chess_service_token",
        "tts_local_role_voice",
        "default_monthly_limit_usd",
        mode="before",
    )
    @classmethod
    def _empty_is_unset(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator(
        "cors_allowed_origins",
        "sandbox_allowed_commands",
        "sandbox_package_hosts",
        "workspace_untracked_dirs",
        "web_fetch_allowed_ports",
        "push_allowed_hosts",
        "webauthn_origins",
        "chat_recall_types",
        "tts_local_languages",
        "claude_code_models",
        "cli_egress_hosts",
        "chess_analyse_speeds",
        mode="before",
    )
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def _runs_leave_worker_slots(self) -> Self:
        if self.worker_max_runs >= self.worker_max_jobs:
            raise ValueError("WORKER_MAX_RUNS must be below WORKER_MAX_JOBS")
        return self

    @model_validator(mode="after")
    def _session_ttl_within_bounds(self) -> Self:
        if not (self.session_ttl_min_hours <= self.session_ttl_hours <= self.session_ttl_max_hours):
            raise ValueError(
                "SESSION_TTL_HOURS must lie between SESSION_TTL_MIN_HOURS and SESSION_TTL_MAX_HOURS"
            )
        return self

    @model_validator(mode="after")
    def _webauthn_consistent(self) -> Self:
        """Passkeys need both the RP ID and its origins; each origin must be an HTTPS origin
        (http only for localhost) on the RP ID or one of its subdomains. A wrong value
        fails at startup instead of failing silently in the browser."""
        if self.webauthn_rp_id is None and not self.webauthn_origins:
            return self
        if self.webauthn_rp_id is None or not self.webauthn_origins:
            raise ValueError("Set both WEBAUTHN_RP_ID and WEBAUTHN_ORIGINS, or neither")
        rp_id = self.webauthn_rp_id.strip().lower().rstrip(".")
        if not _HOSTNAME_RE.fullmatch(rp_id) or _IPV4_RE.fullmatch(rp_id):
            raise ValueError(
                "WEBAUTHN_RP_ID must be a domain name without scheme or port, "
                "e.g. moloko.tail1234.ts.net"
            )
        origins: list[str] = []
        for raw in self.webauthn_origins:
            origin = raw.strip().rstrip("/").lower()
            parsed = urlsplit(origin)
            host = parsed.hostname or ""
            secure = parsed.scheme == "https" or (parsed.scheme == "http" and host == "localhost")
            if (
                not secure
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.username is not None
                or not (host == rp_id or host.endswith("." + rp_id))
            ):
                raise ValueError(
                    f"WEBAUTHN_ORIGINS: {raw!r} must be an https:// origin on {rp_id} "
                    "(no path), e.g. https://" + rp_id
                )
            origins.append(origin)
        self.webauthn_rp_id = rp_id
        self.webauthn_origins = origins
        return self

    @property
    def passkeys_enabled(self) -> bool:
        return self.webauthn_rp_id is not None and bool(self.webauthn_origins)

    @property
    def is_development(self) -> bool:
        return self.environment == "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
