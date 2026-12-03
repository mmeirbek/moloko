# Evals

An eval runs a real model against moloko's real prompt-building code and scores what the model
does. Use one where a unit test cannot help: model output changes from run to run, and a small
prompt change can move it. Change a prompt (roles, memory layout, summaries, check-ins) → run the
eval that covers it, before and after.

| Eval | Measures |
|---|---|
| [companion](companion/) | Whether chat replies use what moloko knows (date, profile, facts) the way a friend would, and ignore commands hidden in memory. |
| [memory](memory/) | Whether moloko forms memory across dated sessions and uses it: extraction, multi-session and temporal reasoning, updates, abstention, corrections, emotional context, help style. Tier P (prompt only) and Tier S (real pipeline on a throwaway database). |

## Run

Models come only from the environment; use a free platform or the cheapest model.

```sh
cd apps/api
export EVAL_BASE_URL=https://api.groq.com/openai/v1 EVAL_API_KEY=... EVAL_MODEL=...
uv run python -m evals.companion --out evals/runs/before --samples 3
# change the prompt code, then:
uv run python -m evals.companion --out evals/runs/after --baseline evals/runs/before/results.jsonl
```

Memory, Tier P (the memory state is given, only the answer is tested):

```sh
uv run python -m evals.memory --tier P --out evals/runs/p-before --samples 3
```

Memory, Tier S (sessions are replayed through reflection, the profile rewrite, the search
index and recall). It needs a **throwaway** PostgreSQL with pgvector — never the owner's
database; the runner migrates it and creates one `eval-…` owner per case, deleted afterwards:

```sh
docker run -d --rm --name eval-pg -p 127.0.0.1:55432:5432 \
  -e POSTGRES_USER=eval -e POSTGRES_PASSWORD=eval -e POSTGRES_DB=eval \
  pgvector/pgvector:0.8.1-pg17-trixie
export EVAL_DATABASE_URL=postgresql+asyncpg://eval:eval@127.0.0.1:55432/eval
uv run python -m evals.memory --tier S --out evals/runs/s-before --samples 3
docker stop eval-pg
```

The summary gives the pass rate per category, the memory size in the prompt and wall time.
`--sleep` adds one nightly tidy-up (`memory/sleep.py`) after each case's sessions; compare
`--category update,correction` with and without it: the tidy-up must not lose an update or a
correction.
`--system letta` is the comparison interface; it is filled in later (design PR 9).

`evals/runs/` is gitignored. Start with `--case <id> --samples 1` to check the setup.

## Rules for cases

- A case reproduces a real bad experience or guards a real good one. Name its `source`.
- Add the case before the fix: it must fail on the old code and pass on the new.
- Add controls (`control=True`): cases where ordinary work is right. They catch overcorrection.
- A case fails when half or more of its samples fail. Compare against a baseline on the same model.
- No real user data. Never copy prompt text into an eval: `prompt.py` builds it with `app` code.
- The grading logic is plain code with unit tests (`tests/test_eval_grading.py`); CI runs those,
  never the evals themselves (they call real models).
