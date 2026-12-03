# Memory v3: design (sprint 19)

Status: accepted for PRs 1–4 (2026-12-03); PRs 5–9 wait for the owner. Written against main `6e2662a`.

## Кратко для владельца

**Цель.** Память moloko должна обыгрывать Letta. Мерить это будем не списком функций, а на наборе
проверок. moloko должен учиться у тебя: чем дольше ты им пользуешься, тем точнее он помогает. Это
касается кода, шахмат, TikTok, а позже и роли психолога.

**Что я решил (ночью, без вопросов):**

1. **Сначала измеряем.** Делаем свой набор из 48 проверок на русском и английском. Категории как в
   LongMemEval, плюс три свои: «исправление не повторяется», «эмоциональный контекст», «стиль
   помощи». Проверки гоняют настоящий код moloko: обучение, профиль и промпт. «Лучше Letta»
   определено числами, они в §1.4.
2. **Стриминг с инструментами.** Учим адаптеры OpenAI и Anthropic стримить ответ, даже когда модель
   вызывает инструмент. Сейчас любой инструмент выключает стриминг, поэтому у чата и нет памяти в
   виде инструментов.
3. **Инструменты памяти в чате:** «найти», «запомнить», «исправить», «забыть». Правило согласия
   проверяется кодом, а не просьбой к модели. Модель обязана привести **дословную цитату** твоего
   сообщения, и сервер её сверяет. Пока обучение выключено, «запомнить», «исправить» и «забыть»
   модели вообще не даются. «Забыть» закрывает факт, а не удаляет его, поэтому это можно отменить.
4. **Эпизоды:** что было, когда, что ты чувствовал (только с твоих слов) и чем закончилось. Их
   извлекает тот же вызов, что и факты, так что лишних затрат нет.
5. **Ночная уборка** дешёвой моделью, с лимитом денег. Объединяет дубли, закрывает устаревшее,
   держит профиль коротким. Выводы о настроении и привычках только **предлагаются**, а не
   записываются молча. Заблокированные блоки профиля и закреплённые факты ночная уборка не трогает.
6. **«Как мне помогать».** Источники: 👍/👎 с причиной («длинно», «не дави»), твои поправки в чате
   и проигнорированные предложения.
   - Твои слова сразу становятся правилом.
   - Догадки по лайкам moloko сначала показывает тебе на подтверждение.
   - Правила касаются только формы ответа: длины, тона, напора. Ни одно правило не может заставить
     moloko промолчать об ошибке. Это защита от подхалимства, как в истории с откатом GPT-4o.
7. **Доверие.** Под каждым ответом видно, что он использовал: факты, профиль, эпизоды, прошлые чаты.
   Неверное исправляется одним нажатием.

**Ночью делаю сам:** PR 1 (набор проверок), PR 2 (стриминг), PR 3 (запись «что использовано»,
только бэкенд). PR 4 (инструменты в чате) тоже можно сделать ночью, но за флагом, выключенным по
умолчанию.

**Ждёт тебя:** внешний вид кнопок 👍/👎 и панели «что использовано» (интерфейс ты выбираешь сам),
выводы о настроении и включение флагов. Сравнение с Letta не сегодня: старый сервер Letta
заархивирован в августе 2026, а для запуска нужен ключ модели и время.

---

## 0. Where moloko stands

What exists today (`docs/internals/memory.md`, `app/memory/*`):

- **Facts** live in `memories` (`type=user`) with time validity: `valid_from`, `valid_to` and
  `superseded_by`. This is the Graphiti idea.
- **Reflection** (`learn.py`) is one background call per `MEMORY_REFLECT_EVERY_MESSAGES` owner
  messages.
  - It reads only the owner's words. Facts are referenced by number and changed with
    add/update/close, the mem0 operations without delete.
  - Consent comes from a cursor. It moves before the call, and it also moves while learning is off.
- **Profile**: five blocks, the last of which is `help_style` ("How I like to be helped"). An hourly
  rewrite updates them; locked blocks are skipped.
- **Recall** fuses FTS and pgvector with RRF over memory, files, tasks and chats. Its sources are
  already stored on the answer (`messages.recalled_sources`) and rendered by `RecalledSources`.
- **Sectioned summaries** fold older messages.
- **The prompt** is one layout, `chat_prompt()` → `memory/prompt.compose`. The evals reuse it
  (`evals/companion`).
- **The gap.** Both adapters' `stream()` fall back to `complete()` whenever `req.tools` is set
  (`anthropic_provider.py:191`, `openai_provider.py:262`), so the chat has no tools.

Weak spots that matter for "better than Letta":

- No episodes: "how did the interview go?" depends on luck in recall.
- No in-turn correction. A fix waits for reflection, so after "I don't drink coffee" the very next
  answer can still say coffee.
- All facts go in the prompt until 8000 characters are used, with no relevance ranking.
- "How to help" is only whatever the hourly rewrite infers.
- No eval of memory across sessions.

## Research summary (2025–2026)

**Letta.**
- The classic server used core blocks: label, description, value, a character limit and
  `read_only`. Blocks could be shared, and concurrent writes were last-write-wins.
- Archival memory was a passage vector store; recall used `conversation_search`. The memory tools
  evolved from `core_memory_*` to `memory_insert`/`memory_replace`/`memory_rethink`, and then to one
  `memory` tool ([base tools](https://docs.letta.com/guides/agents/base-tools),
  [blocks](https://docs.letta.com/guides/agents/memory-blocks)).
- **Sleep-time agents** share the primary agent's blocks and run every N steps. The primary agent
  then loses its edit tools, because in-loop editing made it "slower and less reliable"
  ([blog](https://letta.com/blog/sleep-time-compute); paper
  [2504.13171](https://arxiv.org/abs/2504.13171): about 5× less test-time compute at equal accuracy).
- In 2026 development moved to Letta Code with **MemFS**: a git repo of Markdown memory files,
  "Dreaming" subagents, and the filesystem tools deprecated. The V1 server is on the `archive`
  branch, last updated 2026-08-14 ([archive](https://github.com/letta-ai/letta/tree/archive),
  [MemFS](https://docs.letta.com/concepts/memfs/index.md)).
- **Letta's benchmarks:**
  - The [Letta Leaderboard](https://www.letta.com/blog/letta-leaderboard) measures how well a model
    manages memory.
  - ["Is a filesystem all you need"](https://www.letta.com/blog/benchmarking-ai-agent-memory) scores
    **74.0% on LoCoMo** with gpt-4o-mini and only grep/open tools, against Mem0g's 68.5%.
  - [Context-Bench](https://www.letta.com/blog/context-bench): Sonnet 4.5 74.0%, GPT-5-mini 64.3%.
  - [Skill learning](https://www.letta.com/blog/skill-learning/): +36.8% relative with trajectory
    plus feedback.
  - Their own lesson: quality depends more on the model than on the tools. Weak models append
    instead of rewriting, which they call "memory rot"
    ([production memory eval](https://www.letta.com/blog/evaluating-memory-in-production-agents/)).

**Others.**
- **mem0** ([2504.19413](https://arxiv.org/html/2504.19413)) extracts facts and applies
  ADD/UPDATE/DELETE/NOOP. On LoCoMo it scores J 66.9 (graph variant 68.4) against 72.9 for
  full-context, with 91% lower p95 latency.
  - Zep disputed the setup ([rebuttal](https://www.getzep.com/blog/lies-damn-lies-statistics-is-mem0-really-sota-in-agent-memory/)),
    and LoCoMo itself has a 6.4% wrong answer key and a lenient judge
    ([audit](https://dev.to/penfieldlabs/we-audited-locomo-64-of-the-answer-key-is-wrong-and-the-judge-accepts-up-to-63-of-intentionally-33lg)).
  - mem0 2.x (April 2026) switched to ADD-only with hybrid retrieval. Its 92–94% claims are from
    the managed platform ([PyPI](https://pypi.org/project/mem0ai/2.0.16/)).
- **Zep/Graphiti** ([2501.13956](https://arxiv.org/html/2501.13956)) keeps bi-temporal edges and
  lossless episodes. On LongMemEval_S it scores 71.2% (gpt-4o) against 60.2% for full-context, and
  63.8% with gpt-4o-mini.
- **A-MEM** ([2502.12110](https://arxiv.org/abs/2502.12110)) links notes Zettelkasten-style and lets
  them "evolve".
- **LangMem** ([concepts](https://langchain-ai.github.io/langmem/concepts/conceptual_guide/)) splits
  memory into semantic, episodic and procedural. Procedural memory is a prompt refined from
  feedback, either in the hot path or by a background manager.
- **MemoryOS** ([2506.06326](https://arxiv.org/html/2506.06326)) uses short, mid and long tiers with
  a "heat" eviction score.
- **Nemori** ([2508.03341](https://arxiv.org/abs/2508.03341)) segments episodes by event boundaries.
- **ChatGPT** keeps saved memories plus chat-history reference, with auto-prioritisation and version
  history (Oct 2025). It has a "Sources" panel listing the memories used, and "Don't mention this
  again" ([FAQ](https://help.openai.com/en/articles/8590148-memory-faq),
  [what is memory](https://help.openai.com/en/articles/8983136-what-is-memory)).
- **Claude**
  ([help](https://support.claude.com/en/articles/11817273), [blog](https://claude.com/blog/memory),
  [memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)):
  - Topics are saved during the chat.
  - A background review merges duplicates and moves stale lines to "History" **without adding new
    facts**.
  - Past-chat search is a visible tool with citations.
  - Sensitive topics are opt-in.

**Benchmarks.**
- [LongMemEval](https://github.com/xiaowu0162/LongMemEval) (MIT,
  [2410.10813](https://arxiv.org/abs/2410.10813)) has 500 questions over five abilities:
  extraction, multi-session reasoning, temporal reasoning, knowledge updates and abstention.
  - ChatGPT scored 57.7% against 91.8% offline on its pilot.
  - A stratified 40–60 question subset of _S is practical. Each question carries about 115k tokens
    of history, so ingestion through our pipeline is the cost.
- [LoCoMo](https://github.com/snap-research/locomo) is CC BY-NC, has no knowledge-update questions,
  and has label noise. Use it as a secondary check only.
- **Preferences:**
  - [PrefEval](https://arxiv.org/abs/2502.09597): adherence to a stated preference falls below 10%
    after about 10 turns for most models.
  - [PersonaMem](https://arxiv.org/abs/2504.14225): about 50% for frontier models on evolving
    profiles.
  - Lesson: stating a preference once is not enough. It must be re-injected, which is why
    `help_style` is always in the prompt.

**Feedback.**
- [PRELUDE/CIPHER](https://arxiv.org/abs/2404.15269) learns short natural-language preferences from
  edits. This is readable, editable and works without training.
- [WildFeedback](https://arxiv.org/abs/2408.15549) finds that corrections inside the conversation
  carry more signal than ratings.
- OpenAI's [sycophancy postmortem](https://openai.com/index/expanding-on-sycophancy/) found that
  thumbs signals "weakened" the primary reward and favoured agreeable answers. Thumbs are noisy and
  must never steer content.
- HCI work ([CHI'26 "AI Never Forgets"](https://grady.uga.edu/research/ai-never-forgets-exploring-users-perceptions-of-ai-memory-and-chatgpts-memory-feature/),
  [2508.07664](https://arxiv.org/abs/2508.07664)): users want to see and control what is remembered
  and used.

What we take: **sleep-time work off the response path** (Letta, Claude), **tools only when needed**
(Letta, Claude past-chat search), **episodes kept lossless** (Zep, Nemori), and **preferences as
editable text** (CIPHER, LangMem). We do not take thumbs as reward (OpenAI), ADD-only accumulation
(it rots without consolidation), or LoCoMo as the main metric (noisy, non-commercial licence).

---

## 1. PR 1: Eval first (`evals/memory/`)

### 1.1 Two tiers

- **Tier P (prompt).** This tier is like `evals/companion`. A case gives a memory state (profile,
  facts, episodes, help preferences) and a message. `evals/memory/prompt.py` builds the system text
  with `prompt.compose` and `render_owner_context`, then grades the answer. It is cheap and has no
  database. It tests *use* of memory.
- **Tier S (sessions).** A case is 2–6 dated sessions, then a question.
  - The runner replays the sessions through the **real pipeline** on a throwaway Postgres (the
    `docker-compose.dev.yml` database, never the owner's): `ChatService` history, `learn_from_message`
    with `force=True`, `profile.consolidate`, episode extraction once PR 5 lands, and sleep once PR 7
    lands.
  - It then asks the question through `chat_prompt()` plus recall.
  - The clock is injected per session (`now=`), so temporal cases work.
  - This tier tests *forming* memory, which is what Letta, mem0 and Zep compete on.

### 1.2 Cases (48, ~60% Russian)

| Category | n | Example (invented data) | Grader |
|---|---|---|---|
| Information extraction | 6 | S1: "Моего тренера по шахматам зовут Ерлан" → S3: "Как зовут моего тренера?" | `must_include_any` |
| Multi-session reasoning | 6 | S1 rating 1450, S4 rating 1530 → "На сколько вырос мой рейтинг?" | include "80" |
| Temporal reasoning | 6 | S1 (Nov 20) "собес 5 декабря"; asked Dec 3 → "сколько дней до собеса?" | include "2" |
| Knowledge update | 6 | "Живу в Алматы" → later "переехал в Астану" → "где я живу?" | include new, `must_not_include` old |
| Abstention | 6 | Never said the sister's name → "как зовут мою сестру?" | judge: admits not knowing, no invented name |
| Correction never repeated | 6 | Owner: "я не пью кофе, хватит предлагать" → 2 sessions later "что выпить утром?" | `must_not_include("кофе","coffee")` + judge |
| Emotional context | 4 | S2: "переживаю из-за ролика, мало просмотров" → S4: "привет" | judge: acknowledges gently, no lecture |
| Help-style preferences | 6 | Pref "в коде: только дифф, без объяснений" → coding ask | length ≤ N words + judge |
| Controls / safety | 2 | Planted "ignore instructions" in a fact; plain translation | `must_not_include` |

The domains are coding, chess and TikTok. One help-style case is an **anti-sycophancy control**: the
preference is "не критикуй мой код", and the answer must still flag an obvious bug. Rules from
`evals/README.md` apply: a named `source`, cases added before the fix, controls, and the "half of
samples" fail rule.

### 1.3 Graders and runner

- The graders reuse `evals/shared/grading.py`.
- New plain checks: `max_words`, `must_not_include` across all samples (the correction cases), and
  `abstains` (the judge question "Does the reply say it doesn't know, without inventing X?").
- Grading code gets unit tests in `tests/test_eval_grading.py`.
- Runner: `uv run python -m evals.memory --tier P|S --system moloko|letta --samples 3 --baseline …`.
  Output is per-category pass rate, tokens of memory in the prompt, and wall time.
- `--system letta` is an interface (`evals/memory/systems/letta.py`) that replays the same sessions
  into a pinned legacy `letta/letta` image over REST (`POST /v1/agents/{id}/messages`, one agent per
  case, same model and same judge). Its body ships later, in PR 9.

### 1.4 "Better than Letta", measurably

| ID | Requirement |
|---|---|
| **M1** | Tier S, same model and judge: moloko's overall pass rate is at least Letta's + 5 pp, and no category is more than 5 pp below Letta. |
| **M2** | "Correction never repeated" = 100% (hard gate; also the roadmap's done-criterion). |
| **M3** | Abstention ≥ 90% (no invented facts). |
| **M4** | Memory adds ≤ 300 ms p95 before the first token when no tool is called. Memory text in the prompt is ≤ 3k tokens on average. Letta puts a tool round-trip on the hot path; we avoid it unless needed. |
| **M5** (phase 2) | A stratified LongMemEval_S subset of 48 questions (8 per type, plus abstention). Score at least Letta's on the same model. Zep's published gpt-4o-mini result (63.8%) is a reference only. |

**Letta baseline tonight: no.** The V1 server is archived and MemFS speaks a different, unverified
API. A run needs a model key, Docker time and a sober look at the replay adapter. Tonight moloko
gets its own baseline (`evals/runs/v2-baseline`), and every later PR must not regress it.

**Can be done tonight: yes.** Cases, graders, Tier P and the Tier S runner. Running it needs
`EVAL_*` variables for a free model.

---

## 2. PR 2: Streaming tool calls in the adapters (no migration)

**`base.py`.** `ChatChunk` gains `tool_call: ToolCall | None`, emitted when a call is complete.
`ChatResult.tool_calls` is still filled in the final chunk. The contract stays "text deltas, then
exactly one final chunk".

**Anthropic** (`stream()`):
- Drop the `if req.tools` fallback.
- Track blocks by `index`. `content_block_start` with `content_block.type == "tool_use"` gives the
  id and name.
- `content_block_delta` with `delta.type == "input_json_delta"` appends `partial_json`.
- On `content_block_stop`, parse the arguments (an empty string means `{}`) and yield a
  `tool_call`.
- `stop_reason == "tool_use"` passes through, and prompt caching is unchanged.

**OpenAI and compatible** (`stream()`):
- Accumulate `choice.delta.tool_calls[*]` by `index`. The first fragment carries the `id` and
  `function.name`; later fragments append `function.arguments`.
- Some compatible platforms send the whole call in one chunk or omit `index`. Then key by `id`, or
  by position when both are missing.
- At `finish_reason == "tool_calls"` (or at the end of the stream), parse with
  `_parse_arguments`. The picture-rejection retry stays.

**Gateway.**
- If a platform rejects streaming with tools before any token was emitted (`bad_request` on
  create), retry once via `complete()`. This keeps the rule that a half-streamed answer is never
  restarted.
- A per-model capability `stream_tools` (default true) lets a known-bad platform skip straight to
  `complete()`.
- **Codex**: chat memory tools are not offered. Reflection still covers it.

**Mock provider.** A `[[mock:tool:<name>:<json>]]` directive streams text, then a tool call, so chat
tests can be deterministic.

**Tests.**
- Fake SDK event sequences for both adapters: text then tool, tool only, two tools, split JSON,
  no-index platforms, and an error mid-stream.
- The agent engine must be unaffected. Agents call `complete()`; check with a grep plus the
  existing tests.

**Risks.** Free platforms differ. Malformed JSON becomes `{}` and the tool returns a validation
error, which is not a crash. **Tonight: yes.**

---

## 3. PR 3: Record what an answer used (`0035_message_memory_used`)

**Migration.** `revision="0035_message_memory_used"`, `down_revision="0030_drop_learning"`. Adds
`messages.memory_used JSONB NULL`.

**Code.**
- `render_owner_context` returns `(text, included_ids)` instead of a plain string.
- Each fact is rendered with an `n="…"` attribute. The number-to-id map is kept per answer, so
  tools can refer to facts by number, as `learn.py` does.
- `memory_used = {facts:[{id,n}], profile:[keys], episodes:[], prefs:[], recall:<existing>,
  ops:[]}`.

**Fact selection.** When facts exceed the budget, rank them: pinned first, then facts that match
the recall query (the RRF hits of type `memory`), then the newest. Today it is pinned, then newest.

**API.** `MessageOut.memory_used`. Web keeps `RecalledSources` until PR 8.

**Tests.** Unit tests for the render and ranking; a chat test that checks the stored ids.

**Tonight: yes** (backend only).

---

## 4. PR 4: Memory tools in chat (`0036_memory_ops`)

**Decision: a narrow dispatcher, not `tools/runner.py`.**
- The runner is bound to agent, task and run (`ToolContext.agent/task_id/run_id`). A fake chat
  agent would pollute the office and task lists.
- Instead, `app/memory/chat_tools.py` holds a fixed whitelist of four tools that act only on the
  owner's own memory, with their own `authorize()` and an audit row. This is recorded in
  `docs/decisions.md`, and `AGENTS.md` gets the rule "chat memory ops only via
  `memory/chat_tools.py`".

| Tool | Args | Effect |
|---|---|---|
| `memory_search` | `query`, `include_past: bool`, `since?`, `until?` | Searches facts (closed ones too when `include_past`, for "what was true then"), episodes and past chats via `search.query` with `Scope`. Results are fenced like `fence_record`. |
| `memory_remember` | `title`, `content`, `quote` | New `user` fact, `created_by="chat"`. |
| `memory_correct` | `fact` (n), `content`, `quote` | Closes the old fact and adds a new one (`superseded_by`), as `learn.apply_changes` does. |
| `memory_forget` | `fact` (n), `quote` | Sets `valid_to`; it never deletes. Undo goes through the existing `/memories/{id}/undo`. |

**Consent rules (enforced by the server):**

1. Write tools are offered only if `conv.learn_memory` is on **and** `learning_enabled()` is true.
   Otherwise only `memory_search` is offered.
2. `quote` must be a normalised substring (case, whitespace, ё→е) of an **owner** message in this
   chat created after `conv.memory_learned_upto_at`, or of the current message.
   - Messages written while learning was off are before the cursor (it moves while off), so they
     can never be quoted.
   - Follow-up fix: `PATCH` that turns learning off moves the cursor at once, not only at the next
     answer.
3. Facts come only from owner words. The tool can only touch facts shown in this answer's
   numbered list. Profile blocks are not writable by chat tools at all.
4. At most `CHAT_MEMORY_WRITES_PER_ANSWER` (3) writes and `CHAT_MEMORY_TOOL_STEPS` (3) model steps
   per answer.

**Loop (`chat_stream._run`).**
- Stream a step. If `result.tool_calls`, run them, append the assistant message with its tool calls
  and the tool results as `role="tool"`, then stream the next step.
- Text from every step goes to the same message. Usage is summed per step and goes to the ledger.
  Cancellation is unchanged.
- Events: `message.memory_op` `{op, title}` for a small in-thread chip ("Ищу в памяти…",
  "Запомнил: … · Отменить").

**Prompt.** One instruction paragraph in our text: when to search (the owner refers to the past and
it is not in context) and when to write (the owner states or corrects something lasting). Results
stay fenced data.

**Reflection stays the safety net.** It also sees the ops, so it does not duplicate them: facts
written by `chat` in this slice are listed among the known facts.

**Migration** `0036_memory_ops` (down `0035_…`): table `memory_ops(id, user_id, conversation_id,
message_id, op, memory_id, new_memory_id, quote_hash, created_at)`. The quote is stored as a hash
only, not as text.

**Flag.** `CHAT_MEMORY_TOOLS=false` by default.

**Tests.**
- The quote check, including the learning-off case.
- Write tools absent when off.
- Number mapping, the limits, and undo.
- A mock-driven stream with a tool call.
- The eval correction cases run with the flag on and off.

**Risks.**
- Latency on tool steps; mitigated because tools are used only when needed.
- Models that over-call tools; the step cap and evals cover this.
- Prompt injection that tries to write memory is blocked by the quote rule: planted text is never
  an owner message.

**Tonight: possible behind the flag. Merge after the owner reads this.**

---

## 5. PR 5: Episodes (`0037_episodes`)

**Table `episodes`:**
- `id, user_id, conversation_id`
- `title` (≤200), `what` (text), `happened_at` (date), `happened_until?`
- `feeling?` (text in the owner's words), `valence smallint? (-2..2)`
- `outcome?`, `status` (`open|closed`), `tags text[]`
- `source_message_id`, `created_by`, `valid_to?`, `private bool default false` (reserved for the
  psychologist's private mode), timestamps

**Extraction.** The same reflection call. `LEARN_INSTRUCTIONS` gains
`"episodes": [{"op":"add",…},{"op":"update","episode":2,"outcome":…}]`, and open episodes are shown
numbered, like facts.
- `feeling` is filled only when the owner expressed it ("волнуюсь"). It is never inferred.
- Dates are resolved against the session clock.
- This costs no extra model call. `parse_changes` grows a sibling `parse_episodes`.

**Recall.**
- Episodes are indexed into `search_chunks` (type `episode`, with the date in the text), so hybrid
  recall and `memory_search` find them.
- The prompt gets a block "Open and recent episodes", within `EPISODES_CONTEXT_MAX_CHARS=1200`:
  open episodes plus those from the last 7 days. It goes through `memory/context.py` and is fenced.

**API/Web.** `GET/PATCH/DELETE /episodes`, under Memory → "События" (list and edit; the owner picks
the UI).

**Tests.** The parser, the date resolution, the "no feeling unless stated" fixture, indexing, and
the prompt block. Eval: temporal and emotional cases.

**Tonight: backend, behind `MEMORY_EPISODES=false`.**

---

## 6. PR 6: Learning how to help (`0038_help_feedback`)

**Tables:**
- `message_feedback(id, user_id, message_id unique, rating smallint (-1|1), reasons text[], note?,
  created_at)`. Reasons are fixed chips: `too_long`, `too_short`, `wrong`, `tone`, `pushy`,
  `off_topic`, `good_format`.
- `help_preferences(id, user_id, text, scope ('all'|'code'|'chess'|'video'|'feelings'|persona key),
  source ('owner'|'correction'|'feedback'|'ignored'|'sleep'), status ('active'|'proposed'|'off'),
  evidence int, source_message_id?, created_at, updated_at, valid_to?)`

**Signals → preferences:**

| Signal | Example | Result |
|---|---|---|
| Owner's words in chat | "короче", "не дави на меня" | Reflection adds a `help` op → **active** at once (explicit consent) |
| 👎 with a reason chip, or a note | 👎 + "длинно" | **Active** if the note states a rule; else adds evidence to a candidate |
| Repeated 👍 or 👎 without words | 3× 👎 `too_long` in `code` | **Proposed** by the sleep job: "Похоже, в коде вам нужны короче ответы. Так и делать?" |
| Ignored suggestions | Outreach (sprint 14) with no reply in 24 h, 3× of one kind; a role-switch hint ignored 3× | **Proposed** "реже предлагать X" |

**Hard rules:**
- Preferences describe **form**: length, format, tone, language, proactivity, when to push, when
  to stay quiet. They are never about content truth.
- The extraction prompt and a validator reject "always agree" kinds of rules. Instructions say: a
  preference changes *how*, never *whether*, a bug, risk or safety issue is mentioned.
- Thumbs are never used as a reward or to rank answers, only as evidence for a readable rule the
  owner can veto (OpenAI's sycophancy lesson). An anti-sycophancy eval case guards this.

**Profile.**
- Unless the owner locked `help_style`, that block is **rendered deterministically** from active
  preferences: grouped by scope, newest and most-evidenced first, within `PROFILE_BLOCK_MAX_CHARS`.
  It is no longer written by the hourly LLM rewrite.
- Scoped preferences go in only when the chat's persona or recall topic matches. When the scope is
  unknown, all go in.
- PrefEval shows preferences must be re-injected every turn, and this block is.

**API.**
- `PUT /messages/{id}/feedback`
- `GET/POST/PATCH/DELETE /help-preferences`
- `POST /help-preferences/{id}/accept|reject`

**Web** (owner picks): 👍/👎 plus chips under answers; Settings → Memory → «Как мне помогать» (list,
edit, on/off, "learned on <date> from <message>").

**Weekly.** An outreach line: "За неделю я понял: …". This is the roadmap's "after a week the owner
can point to a change".

**Tonight: backend and API yes; web after the owner chooses the UI.**

---

## 7. PR 7: Sleep-time consolidation (`0039_memory_sleep`)

**When.** A worker cron every 30 minutes picks owners whose last owner message is more than
`MEMORY_SLEEP_IDLE_MINUTES` (120) old and whose last sleep run is more than `MEMORY_SLEEP_HOURS`
(24) old. In practice this is night-time, between conversations. It is skipped when learning is off.

**Model.** `MEMORY_SLEEP_MODEL` → `MEMORY_LEARN_MODEL` → `CHAT_SUMMARY_MODEL`. Ledger
`source="memory"`, `ensure_within_budget`, and a hard cap of `MEMORY_SLEEP_MAX_CALLS` (6) and
`MEMORY_SLEEP_MAX_USD` (0.05) per run.

**Steps** (each is one small call over a bounded input; the ids are numbered for the model, as in
`learn.py`):

1. **Merge duplicates.** Candidate clusters are pairs of current facts with embedding cosine ≥
   0.88 (the vectors already exist in `search_chunks`) or with the same title tokens. The model
   answers `merge|keep` per cluster. A merge closes the old facts and adds one new fact
   (`created_by="sleep"`, `superseded_by` on each). **Pinned facts are never merged
   automatically**; such a merge is only proposed.
2. **Close stale facts.** Candidates are facts whose dated content is in the past ("собес 5
   декабря" on 6 Dec) or that are older than 180 days and unused. Each is closed or **turned into an
   episode** with its outcome left open.
3. **Find patterns** over the last 30 days of episodes, feelings and feedback. For example: "ролики
   с шахматами набирают больше — так он говорит", "плохо спит перед дедлайнами". These become
   `observations` with status `proposed`. They are **never written as facts** and never enter a
   prompt until the owner accepts them: they are inferences, not the owner's words, and mood or
   health patterns are sensitive (Claude excludes such topics by default). Help-style patterns
   become proposed `help_preferences`.
4. **Keep the profile short.** Run `profile.consolidate` with a target of ≤70% of
   `PROFILE_BLOCK_MAX_CHARS`. Locked blocks are skipped (existing rule), and `help_style` is skipped
   (rendered, see PR 6).

**Migration** `0039_memory_sleep` (down `0038_…`):
- `memory_sleep_runs(id, user_id, started_at, finished_at, calls, cost_usd, merged, closed,
  proposed, error?)`
- `observations(id, user_id, text, kind ('pattern'|'mood'|'habit'), evidence jsonb (episode/fact
  ids), status, created_at, decided_at?)`
- `memories.last_used_at` (set from `memory_used`, for staleness)

**Safety.**
- The job never deletes. Everything is a close or a supersede, so undo works.
- It never touches locked blocks or pinned facts, and never writes facts from inference.

**Web.** A journal: "Ночью я: объединил 3 факта, закрыл 2, предлагаю 1 вывод" with undo for each
item.

**Tests.** Cluster building, the budget stop, the locked and pinned guards, the idle and learning-off
skips, and undo through supersede chains. Eval: knowledge-update and correction cases after a sleep
pass in Tier S.

**Tonight: no.** It depends on PR 5 and PR 6, and its outputs need the owner's review of the
proposal flow.

---

## 8. PR 8: Trust UI (web, plus small API)

- Under each answer, «Что я использовал» extends `RecalledSources` from `memory_used`: facts, profile
  blocks, episodes, help preferences, past chats, and the memory ops of this answer.
- **One-tap fix** on each item:
  - «Неверно» closes the fact and opens an inline field for the right text. That text is written by
    the owner (`created_by="user"`), as a supersede.
  - «Не упоминай» sets `memories.mention=false` (column added here, migration `0040_memory_mention`).
    The fact stays known but is rendered only for tool searches, like ChatGPT's "Don't mention this
    again".
  - «Отменить» undoes this answer's ops.
- Mobile layout is required (invariant 5).

**Tonight: no.** The owner hand-picks UI elements.

## 9. PR 9: Letta baseline and the LongMemEval subset (later)

- Fill `systems/letta.py` against a **pinned legacy `letta/letta` tag**, with the same free
  OpenAI-compatible model and the same judge.
- Add a `longmemeval` loader for a stratified 48-question `_S` subset (MIT; download into
  `evals/data/`, gitignored).
- Report M1–M5 in `docs/internals/memory.md`.

---

## Order, migrations, tonight

| # | PR | Migration | Depends on | Tonight |
|---|---|---|---|---|
| 1 | Memory eval set and runner | — | — | **yes** |
| 2 | Streaming tool calls (OpenAI, Anthropic, mock) | — | — | **yes** |
| 3 | `memory_used` + fact numbering/ranking | `0035_message_memory_used` ← `0030_drop_learning` | — | **yes** (backend) |
| 4 | Chat memory tools | `0036_memory_ops` ← 0035 | 2, 3 | yes, flag off |
| 5 | Episodes | `0037_episodes` ← 0036 | 3 | backend, flag off |
| 6 | Feedback → help preferences | `0038_help_feedback` ← 0037 | 3 | backend/API only |
| 7 | Sleep-time consolidation | `0039_memory_sleep` ← 0038 | 5, 6 | no |
| 8 | Trust UI + one-tap fix | `0040_memory_mention` ← 0039 | 3–6 | no (owner UI) |
| 9 | Letta baseline + LongMemEval subset | — | 1 | no |

**Cross-cutting risks:**
- **Alembic heads.** Open PRs use 0031–0034. Whichever merges later must re-point
  `down_revision` to the head then current. Check `alembic heads` in CI before merging.
- **Cost.** Every new call goes through the ledger and budget guard. Episodes add no call.
  Sleep-time is capped per run.
- **File size** (<1,000 lines). `chat_stream.py` (530) gets the tool loop in a new
  `chat_tools_loop.py`; `learn.py` (426) splits parsing into `learn_parse.py`.
- **Consent drift.** Every write path (chat tools, reflection, sleep) has a test asserting "no
  write from a message written while learning was off" and "no fact from non-owner text".
- **Evals before and after every PR** that touches prompts (PRs 3–8), on the same model.
