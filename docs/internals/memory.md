# Memory

How moloko remembers the owner and how that reaches a model. Ideas from Letta (core memory
blocks, background reflection, sectioned summaries, hybrid recall), re-implemented on
PostgreSQL.

## One prompt layout

Every chat answer — web, Telegram, IDE — gets its prompt from `chat_prompt()`
(`app/services/chat.py`) → `app/memory/prompt.py`. The system part holds only instructions
(role, form of address, hand-off rule, tools, citing). The owner's local date and time and the
fenced DATA — profile and facts (`memory/context.py`), learning topics and due cards, the
summary of older messages, recall — open the message being answered (`BuiltPrompt.message`),
only in the request; the stored message stays the owner's words. Memory is untrusted, so it
never goes into the system part, and a profile block is memory too, even one the owner wrote;
only the form of address (`users.address_as`, a setting) is an instruction. Putting the data
last also keeps the system part and the earlier messages a stable prefix for prompt caching:
the clock and recall change every turn.
Never assemble a chat prompt another way: the three surfaces drifted apart before (Telegram had
no summary, recall or learning). Evals build the same text through `evals/companion/prompt.py` and `evals/memory/prompt.py`.
Run `evals/memory` (Tier P and S, see `evals/README.md`) before and after any change to how
memory is formed or shown; "correction never repeated" must stay at 100%.

Memory is not "muted". The old header told the model never to mention memory unless asked, so
the companion ignored what it knew. Now it brings a fact up when it matters and never recites.

## What an answer used

Each fact in the prompt carries a number (`<memory n="3" …>`), and every web and Telegram
answer stores what it was shown in `messages.memory_used` (`OwnerContext.used()`): the facts
with their numbers, the profile blocks, the recall sources. That number → id map is how chat
memory tools will refer to facts, by number like reflection does, never by id. Episodes in
the prompt are numbered the same way, on their own (`<episode n="1" …>`), and stored in
`memory_used.episodes` as `{id, n}`. When not all facts fit into `MEMORY_CONTEXT_MAX_CHARS`,
pinned facts are kept first, then those recall found for this message, then the newest; the
kept ones are shown in the usual order (pinned, newest), so a prompt where everything fits does
not change.

The web chat asks the model to cite a numbered source as `[n]` (our instruction text; the
numbers sit on the fenced data). Recall sources are numbered after the facts, so one `[n]`
names one source; episodes are not cited. The web turns only an exact `[digits]` naming a
source of that answer into a link to «Что я использовал», never inside code or links.

A fact with `mention=false` («Не упоминай») is known but never brought up by itself: the fact
list, recall, the profile rewrite, check-ins and the IDE context skip it
(`current_user_facts(mentionable=True)`), and only `memory_search` returns it. Reflection
still sees it, so it is not learned twice. Any new path that puts facts into a prompt must
skip it too.

## Learning is reflection, not per-message extraction

`memory/learn.py` runs in the background once `MEMORY_REFLECT_EVERY_MESSAGES` owner messages are
new in a chat, and immediately after older messages are folded into the summary (they are about
to leave the model's view). It reads the slice since `conversations.memory_learned_upto_at`.
Facts come only from the owner's own words; assistant replies are context.

- The cursor moves before the model call: a failure is not retried on the same messages.
- While learning is off (chat or owner switch) the cursor still moves, so those messages are
  never read when it is turned back on. Keep it that way: it is a consent rule.
- The model refers to facts by number in the list it was shown, never by id.

## Episodes

An episode is something that happened to the owner: what, when, what they felt and how it ended
(`memory/episodes.py`, `MEMORY_EPISODES`). Reflection proposes them in the same call as facts,
so they cost nothing extra; the open ones and those of the last 7 days are shown to it numbered
(`<known_episodes>`), and also form the chat prompt's episode block
(`EPISODES_CONTEXT_MAX_CHARS`, after the facts).

- `feeling` is the owner's words. The parser drops a feeling whose words the owner did not
  write (compared by their first letters, so "волнуюсь" / "волнуется" match) and the valence
  with it. Don't loosen this into "the model knows best": a guessed feeling stored as the
  owner's is exactly what the owner forbade.
- Dates are resolved by the model against the local time each message carries (`at="…"`);
  the parser accepts only `YYYY-MM-DD` and today / yesterday / tomorrow, and falls back to the
  day of the newest message.
- Episodes are indexed for search (type `episode`, date in the text), so recall finds older
  ones. `private` rows are reserved for a private mode: never shown, listed or indexed.

The profile (five blocks) is rewritten from facts by the hourly worker when facts changed
(`PROFILE_CONSOLIDATE_HOURS`, default 1). Locked blocks are never touched, and `help_style`
never: see the next section.

## How to help: rules, not rewards

`memory/help.py` keeps readable rules about the *form* of help (length, format, tone, language,
how proactive). The owner's words in chat become an active rule through a `help` op in the same
reflection call; a 👍/👎 note that states a rule becomes one too; reason chips without such a
note are only evidence, and a chip repeated `HELP_PROPOSE_MIN_EVIDENCE` times in a scope is
*proposed* (`propose_from_feedback`, idempotent, for the sleep job as well; the sleep job also
proposes from ignored first messages, `propose_from_ignored`). Unless the owner
locked `help_style`, that block is rendered from the active rules on every turn, filtered by
the message's topic and the chat's role (`chat_scopes`; unknown topic = all rules), and its
stored text only mirrors them (`sync_help_style`).

- A rule never decides *whether* a mistake, a bug, a risk or a safety issue is mentioned.
  `rule_problem` rejects "always agree" / "don't tell me about errors" kinds on every write
  path, and `HELP_RULE` says so next to the block. The eval keeps two anti-sycophancy controls.
- Thumbs are never a reward or a ranking signal: they only feed a rule the owner can read,
  switch off or reject. An `off` rule is never proposed again from the same signal.
- `wrong` is about content, so it is never evidence for a help rule.

## Memory tools in the chat

The chat searches memory and, while learning is on, remembers, corrects and forgets facts in
the answer itself (`memory/chat_tools.py`, the loop in `services/chat_tools_loop.py`; Claude
Code calls them over MCP, `services/chat_mcp_memory.py`). Every chat memory op goes through
that dispatcher; never write memory from the chat another way.

- Consent is the server's, not the model's: `quote` must be the owner's words in this chat
  since the learning cursor, writing needs learning on at the moment of the call, and only
  facts numbered in this answer's prompt can change. Keep all three when changing the tools.
- Search covers facts (closed ones too with `include_past`, read from the table so they are
  never missed), episodes and other chats (the search index, so also by meaning).
- Search results return to the model fenced like any record (`fence_record`); the tool
  instruction is our text in the instruction part, results never are.
- Reflection stays the safety net: what the chat saved is a current fact, so the next
  reflection sees it among the known facts and does not add it again.

IDE writes (`moloko_remember`, the session-log hook) go through
`MemoryService.save_from_ide`: learning must be on, it writes the audit row and
`created_by="ide"`, and the owner sees and undoes it in Settings. The IDE model reads
untrusted repositories; never add an IDE write path that skips it.

## The nightly tidy-up

`memory/sleep.py` (runner, caps, lock) and `memory/sleep_steps.py` (the steps). A worker cron
every 30 minutes takes owners who are quiet (`MEMORY_SLEEP_IDLE_MINUTES`) and due
(`MEMORY_SLEEP_HOURS`); a Postgres advisory lock per owner makes claiming one step across
workers. Each step is one bounded call with numbered items, like reflection.

- Candidates are chosen without a model: duplicates from existing vectors (cosine ≥ 0.88 of the
  first chunks, same embedding model) or equal title words; stale facts by a passed date in
  their text or by age with no use (`last_used_at`). Keep it so: the model only decides.
- Every change goes to the run's journal in the same transaction as the change, so a run that
  dies halfway still leaves an undoable record. The row is finished on error too (`error`),
  and a row a stopped worker left behind is marked `interrupted` by the next claim.
- Observations are inferences: they never become facts, and `context.py` renders only accepted
  ones. Don't add a path that writes a fact from a pattern.
- The profile step calls `profile.consolidate` with a shorter `max_chars` and the run's
  `Allowance` as its guard, so it counts against the same caps.

Eval: `--sleep` on Tier S runs one pass after the sessions; update and correction cases must
pass with it as without it.

## History, summary, recall

- What an answer sees of earlier messages is bounded by count (`CHAT_CONTEXT_MAX_MESSAGES`) and
  by characters (`CHAT_HISTORY_MAX_CHARS`, at most `CHAT_HISTORY_CONTEXT_SHARE` of the model's
  context window). The summary folds messages by the same two limits, so nothing leaves the
  view without first being summarised.
- The summary has sections (goals, what happened, details, open, lookup hints).
- Search fuses full-text and vector rankings with reciprocal rank fusion
  (`search/query.py:fuse`). Recall searches the newest message and, when it is short, the
  newest message together with the ones before it, and fuses those too.
