"""Run: uv run python -m evals.companion --out evals/runs/<name> [--samples 3]
[--case id,id] [--model m] [--baseline evals/runs/<old>/results.jsonl]"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

import httpx

from evals.companion.cases import CASES, Case
from evals.companion.prompt import build
from evals.shared import llm
from evals.shared.grading import (
    JUDGE_SYSTEM,
    case_failed,
    judge_prompt,
    parse_verdict,
    plain_failures,
)


async def sample(
    client: httpx.AsyncClient, case: Case, model: str, judge: str
) -> dict[str, object]:
    system, messages = build(case)
    reply = await llm.chat(client, model, system, messages)
    failures = plain_failures(reply.text, case.checks)
    situation = f"The person wrote: {case.message}"
    for question in case.checks.judge:
        verdict = await llm.chat(
            client,
            judge,
            JUDGE_SYSTEM,
            [{"role": "user", "content": judge_prompt(situation, reply.text, question)}],
            temperature=0,
            max_tokens=200,
        )
        if parse_verdict(verdict.text) is not True:
            failures.append(f"judge: {question}")
    tokens = reply.input_tokens + reply.output_tokens
    return {"answer": reply.text, "failures": failures, "tokens": tokens}


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def read_baseline(path: str) -> dict[str, bool]:
    if not path:
        return {}
    rows = [json.loads(line) for line in Path(path).read_text().splitlines()]
    return {row["case"]: row["failed"] for row in rows}


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--case", default="")
    parser.add_argument("--model", default="")
    parser.add_argument("--baseline", default="")
    args = parser.parse_args()
    model = args.model or llm.env("EVAL_MODEL")
    judge = llm.env("EVAL_JUDGE_MODEL", model)
    wanted = {c for c in args.case.split(",") if c}
    cases = [c for c in CASES if not wanted or c.id in wanted]
    out = Path(args.out)

    rows = []
    async with httpx.AsyncClient() as client:
        for case in cases:
            samples = [await sample(client, case, model, judge) for _ in range(args.samples)]
            failed = case_failed([not s["failures"] for s in samples])
            rows.append({"case": case.id, "model": model, "failed": failed, "samples": samples})
            print(f"{'FAIL' if failed else 'pass'}  {case.id}")

    write(out / "results.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    before = read_baseline(args.baseline)
    lines = [f"# companion eval — {model}", "", "| case | now | before |", "|---|---|---|"]
    for r in rows:
        was = before.get(r["case"])
        lines.append(
            f"| {r['case']} | {'FAIL' if r['failed'] else 'pass'} | "
            f"{'' if was is None else ('FAIL' if was else 'pass')} |"
        )
    tokens = sum(s["tokens"] for r in rows for s in r["samples"])  # type: ignore[misc]
    lines += ["", f"Tokens used by the model under test: {tokens}"]
    write(out / "summary.md", "\n".join(lines) + "\n")
    print(f"→ {out / 'summary.md'}")


if __name__ == "__main__":
    asyncio.run(main())
