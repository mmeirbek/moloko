# Evals

An eval runs a real model against moloko's real prompt-building code and scores what the model
does. Use one where a unit test cannot help: model output changes from run to run, and a small
prompt change can move it. Change a prompt (roles, memory layout, summaries, check-ins) → run the
eval that covers it, before and after.

| Eval | Measures |
|---|---|
| [companion](companion/) | Whether chat replies use what moloko knows (date, profile, facts, learning) the way a friend would, and ignore commands hidden in memory. |

## Run

Models come only from the environment; use a free platform or the cheapest model.

```sh
cd apps/api
export EVAL_BASE_URL=https://api.groq.com/openai/v1 EVAL_API_KEY=... EVAL_MODEL=...
uv run python -m evals.companion --out evals/runs/before --samples 3
# change the prompt code, then:
uv run python -m evals.companion --out evals/runs/after --baseline evals/runs/before/results.jsonl
```

`evals/runs/` is gitignored. Start with `--case <id> --samples 1` to check the setup.

## Rules for cases

- A case reproduces a real bad experience or guards a real good one. Name its `source`.
- Add the case before the fix: it must fail on the old code and pass on the new.
- Add controls (`control=True`): cases where ordinary work is right. They catch overcorrection.
- A case fails when half or more of its samples fail. Compare against a baseline on the same model.
- No real user data. Never copy prompt text into an eval: `prompt.py` builds it with `app` code.
- The grading logic is plain code with unit tests (`tests/test_eval_grading.py`); CI runs those,
  never the evals themselves (they call real models).
