# moloko roadmap after the MVP: from "AI office" to a companion

> Owner's direction (2026-11-30): moloko should become a friend, mentor and teacher that
> knows its owner, remembers, reaches out on its own and helps with programming. Released as
> open source under **Apache-2.0**, self-hosted: every person runs their own moloko, so no one
> else holds their data. The "psychologist" role is **deferred** (see "Later").
>
> Same rules as `shvluup-spec.md` §1: sprint by sprint, each one done only when its
> "Done when" list passes; every choice the spec leaves open goes to `docs/decisions.md`;
> external repositories go through `docs/external-repositories.md` (USE / REFERENCE / AVOID,
> license and activity checked first). The spec's invariants (§3) still win.

## Changes to the MVP scope (owner decisions)

Spec §25.2 excluded these from the **MVP**; the owner now wants them after it:

| Was out of scope | Now | Sprint |
|---|---|---|
| Public distribution | Open source, one-command install, README in 15 languages | 10 |
| Complex scheduling | A proactive "heartbeat" that decides on its own whether to write | 14 |
| Local models (beyond speech) | Optional, through any OpenAI-compatible endpoint (Ollama) | 10 |

Still out: SaaS billing, multi-user teams, public registration. One moloko serves one person.

## Ideas borrowed from other projects

All of them are **REFERENCE** (ideas re-implemented in our code) unless the sprint says otherwise.
Licenses checked 2026-11-30.

| Idea | From | License |
|---|---|---|
| An LLM decides ADD / UPDATE / DELETE / NOOP for every new fact | `mem0ai/mem0` | Apache-2.0 |
| Facts with validity in time ("used to prefer X, now Y") | `getzep/graphiti` | Apache-2.0 |
| Core memory blocks the agent edits itself | `letta-ai/letta`, `letta-ai/letta-code` | Apache-2.0 |
| Memory organised by category that triggers suggestions | `NevaMind-AI/memU` | Apache-2.0 |
| Heartbeat check-ins; reaching the owner in a messenger | `openclaw/openclaw` | MIT |
| Finished tasks turned into reusable skills; built-in scheduler | `NousResearch/hermes-agent` | MIT |
| Local-first, cloud only when needed; morning digest | `open-jarvis/OpenJarvis` | Apache-2.0 |
| Persona ("soul") cards, voice and avatar | `moeru-ai/airi` | MIT |
| Realtime voice: interruptions, turn-taking | `pipecat-ai/pipecat` | BSD-2 |
| Local speech output over an OpenAI-compatible API | `remsky/Kokoro-FastAPI` | Apache-2.0 |
| Spaced repetition | `open-spaced-repetition/py-fsrs` | MIT (USE candidate) |
| Memory captured by hooks at session end | `thedotmack/claude-mem` | Apache-2.0 |
| Skill format `SKILL.md` | agentskills.io / `anthropics/skills` | spec open; some example skills are not open source, so check each |
| Spec → plan → tasks gate before code | `github/spec-kit`, `Fission-AI/OpenSpec` | MIT |
| Specialist modes (architect / code / debug) | `Kilo-Org/kilocode` | MIT |

**AVOID copying code** (ideas only): SillyTavern, basic-memory, OpenViking (AGPL-3.0); serena,
piper1-gpl (GPL-3.0); crush (FSL-1.1).

---

## Sprint 9 — Costs under control ✅ (2026-11-30)

Why: ~$140 of Claude usage never showed in Settings → Costs, so the monthly limit never fired.
Tasks: built-in price list; Anthropic prompt caching; cache tokens counted; unpriced models
refused when "stop at the limit" is on; `reprice-usage` for old rows.
**Done when:** a Claude call without owner prices has a cost; cache tokens are priced; the limit
stops an agent; tests pass. (See `docs/decisions.md` → Sprint 9.)

## Sprint 10 — Open-source foundation

Tasks:
- `LICENSE` (Apache-2.0) and `NOTICE`; headers stay short (no per-file boilerplate).
- **One-command install** `infrastructure/scripts/install.sh` (`curl … | bash`): checks Docker
  and Compose, clones a tagged release, writes `.env` with fresh secrets, picks the speech
  model by RAM (small / medium / large-v3-turbo, or none), builds, migrates, asks for the owner's
  name and password, prints the address. Tailscale optional (`--tailscale`); without it,
  moloko listens on `127.0.0.1` only. Re-running updates.
- README in 15 languages (`docs/i18n/README.<lang>.md`), a language bar at the top of README.
- `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, issue and PR templates.
- Optional local models: a provider preset for Ollama (`http://host.docker.internal:11434/v1`).
- Owner-specific defaults out of the code (the form of address and the owner's names become
  settings; the cow logo stays, it is moloko's brand).
**Done when:** on a clean Ubuntu or Manjaro machine with Docker, one command gives a working
moloko; CI runs the installer in a container; every README links to every other.

## Sprint 11 — Memory v2: moloko learns facts about the user ✅ (2026-11-30)

Tasks:
- After a chat answer (in the background, never while the user waits) a small model reads only
  **the user's own messages** and proposes facts. For each one it decides ADD / UPDATE /
  DELETE / NOOP against the existing memories (mem0 pattern). Tool output, web pages and
  files are never a source, so a page cannot plant "facts".
- Facts have `valid_from`, `valid_to` and `superseded_by` (Graphiti idea): a changed
  preference closes the old fact instead of deleting it, so "what was true in March" stays
  answerable.
- Settings → Memory shows "learned automatically" with the source message, one-tap undo, and a
  switch "learn about me automatically" (default on, per chat off).
- Cost: one cheap call per answer at most, batched; counted in the ledger as `memory`.
**Done when:** telling moloko "I moved from Python to Go at work" closes the Python fact, adds
the Go one, shows both in history; an injected instruction in a web page never becomes a fact.

## Sprint 12 — Profile the agent maintains itself ✅ (2026-11-30)

Tasks:
- Core blocks about the user (Letta idea): *who I am*, *goals*, *current projects*, *skills
  and gaps*, *how I like to be helped*. Each has a size limit and is always in the prompt,
  fenced as data (`app/memory/context.py`).
- A `profile_update` tool for moloko and agents: replace or append within a block; every
  change is a revision; the user can lock a block or roll back.
- A periodic job (hourly check, at most every `PROFILE_CONSOLIDATE_HOURS`, only after facts
  changed) rewrites the unlocked blocks from the current facts; facts themselves stay as they are.
**Done when:** after a week of normal use the profile reads like a correct short description of
the user; a locked block is never changed by an agent.

## Sprint 13 — Character and roles ✅ (2026-11-30)

Tasks:
- Persona cards: name, tone, values, what it never does, example replies (airi "soul" idea).
  Built in: **friend**, **mentor**, **teacher**, **coach**, **code reviewer**; the user can
  write their own.
- A chat chooses a persona; moloko can suggest switching ("this sounds like a mentor
  question"). Agents may carry a persona too.
- The persona is the owner's own instruction; memory and profile stay data.
**Done when:** the same question gets a different, consistent style per persona; persona
survives reload and works on the phone.

## Sprint 14 — moloko reaches out first ✅ (2026-11-30)

Tasks:
- A **heartbeat** (OpenClaw idea): every N minutes a cheap check reads the profile, goals,
  dated facts ("interview on Friday") and recent work, then decides *write or stay silent*.
  Silence is the default. Quiet hours, a daily cap and "don't write today".
- Kinds: follow-ups ("how did the interview go?"), reminders from the user's own words,
  morning digest (OpenJarvis idea: today's tasks, finished agent work, what's stuck).
- Channels: Web Push (exists) and **Telegram** (official Bot API, the user's own bot token).
  Replies in Telegram go into the same chat.
**Done when:** a dated fact produces exactly one well-timed follow-up; quiet hours and the cap
are respected after a restart; the heartbeat's cost shows in Costs.

## Sprint 15 — Voice both ways ✅ (2026-12-01; hands-free mode with voice activity detection is left for later)

Tasks:
- Speech output: an optional `tts` service (Kokoro-FastAPI, Apache-2.0, CPU) behind our own
  OpenAI-compatible interface, like `apps/stt`. "Read aloud" on any answer; voice per persona.
- Conversation mode: hold-to-talk first, then hands-free with voice activity detection and
  interruption (pipecat ideas).
- The installer asks which speech models to install; both can be off.
**Done when:** a spoken question gets a spoken answer on the phone in under ~3 s after the
model finishes; nothing leaves the server for speech.

## Sprint 16 — Teacher mode ✅ (2026-12-01)

Tasks:
- moloko notices what the user struggles with (repeated errors in chats, review comments, failed
  tests in agent work) and keeps a list of topics.
- Review cards scheduled with FSRS (`py-fsrs`, MIT — USE after the license and activity check),
  short quizzes in chat or Telegram, explanations with the user's own code.
- A weekly "what you learned" summary.
**Done when:** a topic the user got wrong comes back for review on schedule; answers update the
schedule; the summary matches what happened.

## Sprint 17 — moloko inside the IDE ✅ (2026-12-01)

Tasks:
- moloko as an **MCP server**: memory search, profile, tasks, "ask moloko", "hand this to an
  agent". Works with Claude Code, opencode, Cline, Kilo Code; token-protected, Tailscale-only.
- Session capture: an optional hook script for Claude Code that sends a short summary of each
  coding session to moloko's memory (claude-mem idea).
- Skills: import `SKILL.md` skills; after a task succeeds, moloko may propose saving how it was
  done as a skill (Hermes idea); the user approves.
**Done when:** in Claude Code, asking "what did I decide about auth last week?" answers from
moloko's memory; a saved skill is used by an agent on the next similar task.

## Sprint 18 — Spec-first coding tasks ✅ (2026-12-01)

Tasks:
- For coding tasks: spec → plan → tasks, each shown to the user before code (spec-kit /
  OpenSpec idea); the Orchestrator's reviewer checks the result against the spec.
- Specialist modes for coder agents: architect, code, debug, review (Kilo Code idea).
**Done when:** a coding task cannot start writing code before its plan is approved (unless the
user turned approvals off), and the review cites the spec.

## Sprint 19 — Retention: the daily loop and the comeback (owner request, 2026-12-01)

The product should make studying a habit, not a page one forgets. This sprint builds the
daily loop; the weekly review and the project loop follow.

Tasks:
- An append-only activity log (`learning_events`), study preferences (daily/weekly goals,
  reminder time, time zone, quiet hours), focus sessions, streak state with freeze tokens, and
  a log of every nudge (`notification_log`).
- `GET /learning/today`: due cards, reviews and minutes today, streak, the current week, the
  next useful action, the next reminder time.
- A deterministic reminder job (no model call): one a day, after the owner's time, outside
  quiet hours, only when there is something to review. Two missed days turn it into a
  five-minute comeback; three ignored nudges in a row silence it for a week.
- Learning page: streak and freezes, weekly goal, a five-minute focus session, reminder
  settings, and a push notification that opens `/learn` directly.
**Done when:** a review moves the streak and the goal; a missed day can be covered by a freeze;
after a break the owner gets a comeback, not a guilt trip; and the reminder never fires twice a
day or inside quiet hours.

Not in this sprint: the weekly review, the project loop, calendar/email delivery, and the
adaptive difficulty of the cards.

## Sprint 20 — Retention: the weekly loop and the plan (owner request, 2026-12-01)

The second loop: once a week, look back at what happened and decide the next week's goal and
focus. It turns the daily habit into a direction without adding a second reminder.

Tasks:
- A `weekly_plans` table (Monday `week_start`, goal days, focus topic or note) written by the
  review of the week before; the current plan sets the weekly goal on the Learning page.
- `GET /learning/weekly`: the week's days, minutes, reviews, best day, top topics and their
  due counts, the plan for this week and the next, and a suggested focus (most due topic, else
  the most reviewed one).
- `PUT /learning/weekly`: review the current or previous week and save the next week's plan.
- On the chosen weekday (Sunday by default) the daily nudge becomes a weekly review — only when
  the week had activity and the next plan is still missing. It reuses quiet hours, the one-a-day
  rule and the ignored-nudge backoff; the toast opens the week card directly.
**Done when:** a saved review changes the weekly goal and focus on the daily page; the weekly
nudge arrives instead of the daily one, once, and only when there is something to review; a
quiet week gets no weekly nudge; and old weeks cannot be rewritten.

Not in this sprint: the project loop, calendar/email delivery, and adaptive card difficulty.

## Sprint 21 — Retention: the project loop and shipping (owner request, 2026-12-01)

The third loop: the product is not only for remembering cards, it is for shipping one real
thing. A project turns the daily habit and the weekly plan into an outcome.

Tasks:
- `learning_projects` (a definition of done, a deadline, active/paused/shipped) and
  `project_milestones` (a step planned for a Monday-to-Sunday week, or for later).
- One active project by default (configurable), so a new plan cannot quietly replace the one
  being shipped; shipped projects are read-only.
- `GET/POST /learning/projects`, edit, delete, add/tick/delete a milestone, log work, ship.
- Every logged minute and every finished step is a `learning_events` row of kind `project`,
  so the streak, today's minutes and the week's minutes include project work.
- `GET /learning/today` returns the active project brief and `next_action="project"` when the
  week's step is the next useful action; the Learn page shows the project card under Today.
- `GET /learning/weekly` adds project minutes and actions to the week's numbers.
**Done when:** the owner can break a real goal into weekly steps, log time and see it move the
streak and the week; Today points at the current step when reviews are done; a shipped project
stays in the history and frees the slot for the next one.

Not in this sprint: model-generated milestones, project templates, GitHub integration,
project-specific reminders, and linking the weekly focus to a project.

---

## Later (not scheduled)

- **Support / "psychologist" role** (owner: later). Before building: input and output
  safety rules (NeMo Guardrails ideas), crisis detection with real hotline contacts, clear
  "not a therapist" wording, and a check of local laws: some places restrict AI therapy.
- Avatar (Live2D / VRM) in the office; desktop companion window.
- Mobile wrapper if the PWA hits limits.
