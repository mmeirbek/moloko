# moloko roadmap: the owner's personal assistant

> **Owner's direction (2026-12-03):** moloko is the owner's **personal** project: one place for
> their work and life, and a full personal assistant: friend, psychologist, mentor and helper. It
> **learns from the owner over time**: the more they use it, the better it knows what they need
> and how they like to be helped. It **writes first** without being asked.
>
> Learning (topics, cards, FSRS) moved to a separate product, **[moloko
> learn](https://github.com/mmeirbek/moloko-learn)**, that a teammate develops. The teacher and coach
> roles were removed (2026-12-03). MCP and the IDE integration stay.
>
> **No longer goals:** public distribution, installs for other people, translated READMEs. What
> already exists (the installer, `docs/i18n`, CONTRIBUTING) stays as it is until it gets in the
> way; no new work goes into it. Earlier direction (2026-11-30, "a companion for everyone,
> open source") is kept below as history.
>
> How work is done is unchanged: [AGENTS.md](../AGENTS.md) (fix and finish before adding, one
> request per pull request, the invariants there always win). Each sprint below starts with a
> design discussion with the owner. External repositories go through
> `docs/external-repositories.md` (USE / REFERENCE / AVOID, licence and activity checked first).

## Plan, in order

| # | Sprint | Why it comes here |
|---|---|---|
| 19 | Memory v3: better than Letta, and learning from the owner | The base: friend and psychologist are only as good as what moloko knows and understands |
| 20 | Psychologist role | Needs memory first; needs the most care |
| 21 | Hands-free voice | Talking like on a call is what makes a friend feel present |
| 22 | Agents on the T3 Code architecture | Reliable, resumable agent work |
| 23 | Agents at a glance | Always see which agent works right now, without opening a page |
| 24 | Avatar | A face for the voice |
| 25 | Desktop companion window | moloko one hotkey away, outside the browser |
| 26 | Mobile wrapper | Reliable notifications, background microphone, widgets |

## Sprint 19 — Memory v3: better than Letta, and learning from the owner

Why: moloko must know the owner better every week. Today (see `docs/internals/memory.md`) it
learns facts and a five-block profile from the owner's messages, recalls with hybrid search and
folds long chats into sectioned summaries. Letta goes further in places: the agent edits its own
memory mid-conversation, keeps a searchable archive and runs "sleep-time" agents that reorganise
memory between conversations.

To design with the owner:
- **Measure first.** An eval set of real situations ("what did I decide about X?", "how am I
  feeling about the move?", a contradicted fact, a fact that expired) scored on moloko and, where
  possible, on Letta. "Better than Letta" means winning on that set, not on a feature list.
- **Memory tools in the chat**, once the OpenAI and Anthropic adapters stream tool calls.
- **Sleep-time work:** between conversations a background job merges duplicate facts, closes
  stale ones, finds patterns (sleep, mood, what helps), and keeps the profile short and true.
- **Episodes, not only facts:** what happened, when, how the owner felt, how it ended.
- **Learning from the owner:** reactions to answers (explicit 👍/👎, corrections, "too long",
  ignored suggestions) become preferences about *how* to help: length, tone, when to push,
  when to stay quiet. The owner sees and edits them like facts.
- **Recall the owner can trust:** every answer shows what it used; wrong memories are one tap
  to fix.

Done when: moloko beats the baseline on the eval set; a correction is never repeated; after a
week the owner can point to a way moloko changed how it helps them.

## Sprint 20 — Psychologist role

Why: the owner wants moloko to also be a psychologist, and wants it done very well. Before it
was deferred: this is the role where a careless answer can hurt.

To design with the owner (research first, cited in the design doc):
- **Method:** evidence-based approaches that work in conversation (CBT and its thought records,
  ACT, motivational interviewing, problem-solving therapy), active listening, one question at a
  time, no advice before understanding.
- **Continuity:** uses memory v3: what was discussed, what helped, mood over time, homework
  from last time. A private mode: what is said there can stay out of the other roles' context.
- **Safety:** crisis detection (self-harm, harm to others, abuse) on input and output; a calm
  switch to real help with hotline numbers for the owner's country; clear "I am not a therapist"
  boundaries; no diagnoses, no medication advice. Guardrail ideas from NeMo Guardrails.
- **Quality:** an eval set of hard conversations reviewed by the owner, ideally also by a
  professional.

Done when: the eval set passes, crisis messages always get the safe path, and the owner
prefers it over a plain chat for a hard evening.

## Sprint 21 — Hands-free voice (like ChatGPT voice mode)

> **Status (2026-12-03):** voice mode built in #94 (draft PR): energy VAD in the browser,
> sentence-by-sentence speech while streaming, barge-in, iOS interruptions; waiting for the
> owner's check on the iPhone. Decisions: `docs/decisions.md` → Sprint 21.

Why: today the owner holds the microphone button and waits for the whole answer. ChatGPT-style
voice is a conversation: open it and talk.

- Voice activity detection decides when the owner starts and stops talking; no buttons.
- The owner can interrupt: moloko stops speaking at once and listens.
- Answers are spoken while they are generated (sentence by sentence), so the first words come
  fast.
- Works on the phone with the screen locked as far as the PWA allows (full background audio
  comes with sprint 26).
- Ideas from `pipecat-ai/pipecat` (BSD-2): turn-taking, interruptions; speech stays on the
  server (Whisper, Kokoro) when installed.

Done when: a back-and-forth conversation runs without touching the screen; interrupting works
within ~300 ms; the first spoken word comes within ~1.5 s after the owner stops (with a fast
model).

## Sprint 22 — Agents on the T3 Code architecture

Why: agent work should survive restarts, be resumable and easy to follow. #50 started it
(runtime drivers, Codex as the first driver).

- Threads and turns as first-class tables; every agent step is a turn the owner can follow.
- An outbox for events, so the UI and Telegram never miss or duplicate one.
- Git checkpoints for coding work: every step can be inspected and rolled back.
- `codex app-server` instead of one-shot runs; a Claude Code driver (needs an auth decision).

Done when: a restart in the middle of a task resumes it; the owner can roll a coding task back
to any checkpoint.

Status (2026-12-03): threads and turns (#98), outbox (#99), git checkpoints (#100), `codex
app-server` with mid-turn notes (#101) in review; Claude Code mid-turn notes — follow-up.

## Sprint 23 — Agents at a glance

Why: the owner never looked at the pixel office. What he wants is what Claude Code has: a chip
with a dot that always says how many agents work, and one tap to see what each does and how the
work is linked.

- A chip in the top bar of every page, desktop and phone: green = working, amber = waits for the
  owner, red = failed and not seen, grey = idle.
- Its panel: each piece of work with its agent, state, current step and time; the Orchestrator's
  parts under its task and who waits for whom; links to the tasks and the approvals.
- The pixel office is removed.

Done when: the owner can tell at a glance, from any page, which agent is working right now.

Status (2026-12-19): built on branch `feat/agents-chip`; waiting for the owner's look.

## Sprint 24 — Avatar

What it is: an animated face for moloko, either a 2D character (Live2D) or a 3D model (VRM).
It moves its lips with the voice, shows emotions (happy, thinking, concerned), blinks and looks
at the owner. With hands-free voice (sprint 21) it feels like talking to someone. Ideas:
`moeru-ai/airi` (MIT).

- The owner chooses the look (a cow fits the brand).
- Lip sync from the speech audio; emotion from the answer.
- Shown in the voice mode and the chat; light enough for the phone.

Done when: in voice mode the avatar speaks in sync and its mood matches the answer.

## Sprint 25 — Desktop companion window

What it is: a small moloko window that lives on the desktop outside the browser: always on top
when wanted, opened with a global hotkey for a quick question, showing notifications and the
avatar. Mac Island (`apps/mac-island`) already does part of this on macOS.

- One app for Linux (the owner's Manjaro machine), and macOS/Windows if cheap: Tauri (MIT /
  Apache-2.0) wrapping the existing web app.
- Hotkey → ask → answer in the small window; open the full app from it.
- Native notifications from moloko writing first.

Done when: on the owner's desktop, a hotkey opens moloko, a question gets an answer, and
"moloko writes first" pops up as a desktop notification.

Status (2026-12-03): built for Linux in issue #97 (`apps/desktop`, Tauri 2, page `/quick`);
waits for the owner's try on the Manjaro laptop. Avatar in the window waits for sprint 24.

## Sprint 26 — Mobile wrapper

What it is: today moloko on the phone is a PWA (a site installed as an app). A wrapper turns it
into a real app around the same web code, e.g. with Capacitor (MIT).

Why: reliable push notifications (especially on iPhone), the microphone in the background for
hands-free voice, home-screen widgets ("moloko wrote", today's plan), share-to-moloko from other
apps.

Done when: notifications arrive reliably with the app closed; hands-free voice keeps working with
the screen locked; sharing a link or photo to moloko works.

Status (2026-12-03): the wrapper is built in issue #105 (`apps/mobile`, Capacitor 8): address
screen, only moloko pages inside, share text and links (Android share menu, iPhone Shortcut),
microphone, status bar in the theme, Android back. Android debug APK builds in Docker; iOS
builds unsigned in GitHub Actions and is installed with SideStore (free Apple ID, 7-day
refresh). **Not done:** notifications in the app (iPhone needs APNs = the $99 Apple account;
until then the PWA keeps Web Push), microphone with the screen locked (needs a native audio
module), photos in shares, widgets. Waits for the owner's try on the iPhone.

---

## History: the companion direction (2026-11-30)

> Owner's direction then: moloko should become a friend, mentor and teacher that knows its
> owner, remembers, reaches out on its own and helps with programming, released as open source
> under Apache-2.0, self-hosted. Replaced on 2026-12-03 by the personal-project direction above.

### Changes to the MVP scope (owner decisions)

Spec §25.2 excluded these from the **MVP**; the owner now wants them after it:

| Was out of scope | Now | Sprint |
|---|---|---|
| Public distribution | Open source, one-command install, README in 15 languages | 10 |
| Complex scheduling | A proactive "heartbeat" that decides on its own whether to write | 14 |
| Local models (beyond speech) | Optional, through any OpenAI-compatible endpoint (Ollama) | 10 |

Still out: SaaS billing, multi-user teams, public registration. One moloko serves one person.

### Ideas borrowed from other projects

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

### Sprint 9 — Costs under control ✅ (2026-11-30)

Why: ~$140 of Claude usage never showed in Settings → Costs, so the monthly limit never fired.
Tasks: built-in price list; Anthropic prompt caching; cache tokens counted; unpriced models
refused when "stop at the limit" is on; `reprice-usage` for old rows.
**Done when:** a Claude call without owner prices has a cost; cache tokens are priced; the limit
stops an agent; tests pass. (See `docs/decisions.md` → Sprint 9.)

### Sprint 10 — Open-source foundation (installer and READMEs exist; dropped as a goal on 2026-12-03)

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

### Sprint 11 — Memory v2: moloko learns facts about the user ✅ (2026-11-30)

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

### Sprint 12 — Profile the agent maintains itself ✅ (2026-11-30)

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

### Sprint 13 — Character and roles ✅ (2026-11-30; teacher and coach removed 2026-12-03)

Tasks:
- Persona cards: name, tone, values, what it never does, example replies (airi "soul" idea).
  Built in: **friend**, **mentor**, **teacher**, **coach**, **code reviewer**; the user can
  write their own.
- A chat chooses a persona; moloko can suggest switching ("this sounds like a mentor
  question"). Agents may carry a persona too.
- The persona is the owner's own instruction; memory and profile stay data.
**Done when:** the same question gets a different, consistent style per persona; persona
survives reload and works on the phone.

### Sprint 14 — moloko reaches out first ✅ (2026-11-30)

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

### Sprint 15 — Voice both ways ✅ (2026-12-01; hands-free mode → sprint 21)

Tasks:
- Speech output: an optional `tts` service (Kokoro-FastAPI, Apache-2.0, CPU) behind our own
  OpenAI-compatible interface, like `apps/stt`. "Read aloud" on any answer; voice per persona.
- Conversation mode: hold-to-talk first, then hands-free with voice activity detection and
  interruption (pipecat ideas).
- The installer asks which speech models to install; both can be off.
**Done when:** a spoken question gets a spoken answer on the phone in under ~3 s after the
model finishes; nothing leaves the server for speech.

### Sprint 16 — Teacher mode ✅ (2026-12-01) → moved to [moloko learn](https://github.com/mmeirbek/moloko-learn) on 2026-12-02

Tasks:
- moloko notices what the user struggles with (repeated errors in chats, review comments, failed
  tests in agent work) and keeps a list of topics.
- Review cards scheduled with FSRS (`py-fsrs`, MIT — USE after the license and activity check),
  short quizzes in chat or Telegram, explanations with the user's own code.
- A weekly "what you learned" summary.
**Done when:** a topic the user got wrong comes back for review on schedule; answers update the
schedule; the summary matches what happened.

### Sprint 17 — moloko inside the IDE ✅ (2026-12-01)

Tasks:
- moloko as an **MCP server**: memory search, profile, tasks, "ask moloko", "hand this to an
  agent". Works with Claude Code, opencode, Cline, Kilo Code; token-protected, Tailscale-only.
- Session capture: an optional hook script for Claude Code that sends a short summary of each
  coding session to moloko's memory (claude-mem idea).
- Skills: import `SKILL.md` skills; after a task succeeds, moloko may propose saving how it was
  done as a skill (Hermes idea); the user approves.
**Done when:** in Claude Code, asking "what did I decide about auth last week?" answers from
moloko's memory; a saved skill is used by an agent on the next similar task.

### Sprint 18 — Spec-first coding tasks ✅ (2026-12-01)

Tasks:
- For coding tasks: spec → plan → tasks, each shown to the user before code (spec-kit /
  OpenSpec idea); the Orchestrator's reviewer checks the result against the spec.
- Specialist modes for coder agents: architect, code, debug, review (Kilo Code idea).
**Done when:** a coding task cannot start writing code before its plan is approved (unless the
user turned approvals off), and the review cites the spec.

---

## Later (not scheduled)

- Anything the owner adds after sprints 19–26.
