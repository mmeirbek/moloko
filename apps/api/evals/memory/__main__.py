"""Run: uv run python -m evals.memory --tier P|S --out evals/runs/<name>
[--system moloko|letta] [--samples 3] [--case id,id] [--category c,c] [--model m]
[--baseline evals/runs/<old>/results.jsonl]

Tier P needs EVAL_BASE_URL, EVAL_API_KEY, EVAL_MODEL. Tier S also needs EVAL_DATABASE_URL, a
throwaway PostgreSQL with pgvector (see evals/README.md). Never run in CI."""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

import httpx

from evals.memory.cases import CASES, Case
from evals.memory.prompt import build
from evals.memory.report import read_rows, summary
from evals.memory.systems import Answer, System
from evals.shared import llm
from evals.shared.grading import (
    JUDGE_SYSTEM,
    case_failed_by,
    judge_prompt,
    judge_questions,
    parse_verdict,
    plain_failures,
)


def write(out: Path, rows: list[dict[str, object]], text: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    lines = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    (out / "results.jsonl").write_text(lines)
    (out / "summary.md").write_text(text)


async def grade(client: httpx.AsyncClient, case: Case, answer: Answer, judge: str) -> list[str]:
    failures = plain_failures(answer.text, case.checks)
    situation = "\n".join(p for p in (case.situation, f"The person wrote: {case.question}") if p)
    for question in judge_questions(case.checks):
        verdict = await llm.chat(
            client,
            judge,
            JUDGE_SYSTEM,
            [{"role": "user", "content": judge_prompt(situation, answer.text, question)}],
            temperature=0,
            max_tokens=200,
        )
        if parse_verdict(verdict.text) is not True:
            failures.append(f"judge: {question}")
    return failures


async def answer_p(client: httpx.AsyncClient, case: Case, model: str) -> Answer:
    built = build(case)
    reply = await llm.chat(client, model, built.system, built.messages)
    return Answer(reply.text, built.memory_chars, reply.input_tokens + reply.output_tokens)


def system_for(name: str, model: str, sleep: bool = False) -> System:
    if name == "letta":
        from evals.memory.systems.letta import LettaSessions

        return LettaSessions()
    from evals.memory.systems.moloko import MolokoSessions

    return MolokoSessions(
        llm.env("EVAL_DATABASE_URL"),
        llm.env("EVAL_BASE_URL"),
        llm.env("EVAL_API_KEY"),
        model,
        sleep=sleep,
    )


async def run_case(
    client: httpx.AsyncClient,
    case: Case,
    args: argparse.Namespace,
    model: str,
    judge: str,
    system: System | None,
) -> dict[str, object]:
    started = time.monotonic()
    samples = []
    prepared = await system.prepare(case) if system else None
    try:
        for _ in range(args.samples):
            answer = (
                await system.ask(prepared, case) if system else await answer_p(client, case, model)
            )
            failures = await grade(client, case, answer, judge)
            samples.append(
                {
                    "answer": answer.text,
                    "failures": failures,
                    "tokens": answer.tokens,
                    "memory_chars": answer.memory_chars,
                }
            )
    finally:
        if system and prepared is not None:
            await system.forget(prepared)
    failed = case_failed_by([s["failures"] for s in samples])  # type: ignore[misc]
    return {
        "case": case.id,
        "category": case.category,
        "model": model,
        "failed": failed,
        "seconds": round(time.monotonic() - started, 1),
        "samples": samples,
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tier", choices=("P", "S"), required=True)
    parser.add_argument("--system", choices=("moloko", "letta"), default="moloko")
    parser.add_argument("--out", required=True)
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--case", default="")
    parser.add_argument("--category", default="")
    parser.add_argument("--model", default="")
    parser.add_argument("--baseline", default="")
    parser.add_argument(
        "--sleep", action="store_true", help="Tier S: run the nightly tidy-up after the sessions"
    )
    args = parser.parse_args()
    if args.tier == "P" and args.system != "moloko":
        raise SystemExit("Tier P builds moloko's prompt; compare systems on --tier S.")
    model = args.model or llm.env("EVAL_MODEL")
    judge = llm.env("EVAL_JUDGE_MODEL", model)
    ids = {c for c in args.case.split(",") if c}
    categories = {c for c in args.category.split(",") if c}
    cases = [
        c
        for c in CASES
        if args.tier in c.tiers
        and (not ids or c.id in ids)
        and (not categories or c.category in categories)
    ]
    system: System | None = None
    if args.tier == "S":
        system = system_for(args.system, model, args.sleep)
        if args.system == "moloko":
            from evals.memory.systems.moloko import migrate

            await migrate(llm.env("EVAL_DATABASE_URL"))

    rows = []
    try:
        async with httpx.AsyncClient() as client:
            for case in cases:
                row = await run_case(client, case, args, model, judge, system)
                rows.append(row)
                print(f"{'FAIL' if row['failed'] else 'pass'}  {case.category:<14} {case.id}")
    finally:
        if system:
            await system.close()

    out = Path(args.out)
    system_name = args.system + (" + sleep" if args.sleep else "")
    title = f"memory eval — tier {args.tier}, {system_name}, {model}"
    write(out, rows, summary(rows, read_rows(args.baseline), title))
    print(f"→ {out / 'summary.md'}")


if __name__ == "__main__":
    asyncio.run(main())
