# Memory

How moloko remembers the owner and how that reaches a model. Ideas from Letta (core memory
blocks, background reflection, sectioned summaries, hybrid recall), re-implemented on
PostgreSQL.

## One prompt layout

Every chat answer — web, Telegram, IDE — gets its system prompt from `chat_prompt()`
(`app/services/chat.py`) → `app/memory/prompt.py`: instructions (role, form of address,
hand-off rule), the owner's local date and time, then fenced DATA: profile and facts
(`memory/context.py`), learning topics and due cards, the summary of older messages, recall.
Never assemble a chat prompt another way: the three surfaces drifted apart before (Telegram had
no summary, recall or learning). Evals build the same text through `evals/companion/prompt.py` and `evals/memory/prompt.py`.
Run `evals/memory` (Tier P and S, see `evals/README.md`) before and after any change to how
memory is formed or shown; "correction never repeated" must stay at 100%.

Memory is not "muted". The old header told the model never to mention memory unless asked, so
the companion ignored what it knew. Now it brings a fact up when it matters and never recites.

## Learning is reflection, not per-message extraction

`memory/learn.py` runs in the background once `MEMORY_REFLECT_EVERY_MESSAGES` owner messages are
new in a chat, and immediately after older messages are folded into the summary (they are about
to leave the model's view). It reads the slice since `conversations.memory_learned_upto_at`.
Facts come only from the owner's own words; assistant replies are context.

- The cursor moves before the model call: a failure is not retried on the same messages.
- While learning is off (chat or owner switch) the cursor still moves, so those messages are
  never read when it is turned back on. Keep it that way: it is a consent rule.
- The model refers to facts by number in the list it was shown, never by id.

The profile (five blocks) is rewritten from facts by the hourly worker when facts changed
(`PROFILE_CONSOLIDATE_HOURS`, default 1). Locked blocks are never touched.

## Why the chat has no memory tools (yet)

Letta lets the agent edit memory with tools mid-answer. Our OpenAI and Anthropic adapters stop
streaming when a request carries tools (`stream()` falls back to `complete()`), so tools in
every chat answer would make replies appear all at once. Reflection covers corrections, and
recall covers lookup. Revisit only together with streaming tool calls in the adapters.

## History, summary, recall

- What an answer sees of earlier messages is bounded by count (`CHAT_CONTEXT_MAX_MESSAGES`) and
  by characters (`CHAT_HISTORY_MAX_CHARS`, at most `CHAT_HISTORY_CONTEXT_SHARE` of the model's
  context window). The summary folds messages by the same two limits, so nothing leaves the
  view without first being summarised.
- The summary has sections (goals, what happened, details, open, lookup hints).
- Search fuses full-text and vector rankings with reciprocal rank fusion
  (`search/query.py:fuse`). Recall searches the newest message and, when it is short, the
  newest message together with the ones before it, and fuses those too.
