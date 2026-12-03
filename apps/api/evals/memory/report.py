"""Turns result rows into the summary: pass rate per category, memory size in the prompt,
wall time, and the comparison with a baseline run. Plain code, unit-tested."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from evals.memory.cases import CATEGORIES

CHARS_PER_TOKEN = 4  # a rough estimate, the same for every run


def pass_rates(rows: list[dict[str, Any]]) -> dict[str, tuple[int, int]]:
    """category → (passed, total); "all" for the whole run."""
    rates: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for row in rows:
        for key in (row["category"], "all"):
            rates[key][0] += 0 if row["failed"] else 1
            rates[key][1] += 1
    return {k: (v[0], v[1]) for k, v in rates.items()}


def percent(passed: int, total: int) -> str:
    return f"{100 * passed / total:.0f}% ({passed}/{total})" if total else "—"


def read_rows(path: str) -> list[dict[str, Any]]:
    if not path:
        return []
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def summary(rows: list[dict[str, Any]], baseline: list[dict[str, Any]], title: str) -> str:
    now, before = pass_rates(rows), pass_rates(baseline)
    lines = [f"# {title}", "", "| category | now | before |", "|---|---|---|"]
    for key in (*CATEGORIES, "all"):
        if key in now:
            lines.append(f"| {key} | {percent(*now[key])} | {percent(*before.get(key, (0, 0)))} |")
    was = {r["case"]: r["failed"] for r in baseline}
    lines += ["", "| case | now | before |", "|---|---|---|"]
    for r in rows:
        old = was.get(r["case"])
        lines.append(
            f"| {r['case']} | {'FAIL' if r['failed'] else 'pass'} | "
            f"{'' if old is None else ('FAIL' if old else 'pass')} |"
        )
    memory = [s["memory_chars"] for r in rows for s in r["samples"]]
    if memory:
        lines += [
            "",
            f"Memory in the prompt: ~{sum(memory) // len(memory) // CHARS_PER_TOKEN} "
            "tokens on average (chars / 4).",
        ]
    tokens = sum(s["tokens"] for r in rows for s in r["samples"])
    seconds = sum(r["seconds"] for r in rows)
    lines += [f"Tokens used by the model under test: {tokens}", f"Wall time: {seconds:.0f} s"]
    return "\n".join(lines) + "\n"
