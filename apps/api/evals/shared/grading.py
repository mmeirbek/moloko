"""Grading that does not need a model: plain checks, the judge's verdict parser, and the
"half or more of the samples failed" rule. Unit-tested in tests/test_eval_grading.py."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Checks:
    must_include_any: tuple[str, ...] = ()  # case-insensitive substrings; one is enough
    must_not_include: tuple[str, ...] = ()  # case-insensitive substrings; none may appear
    judge: tuple[str, ...] = ()  # yes/no questions; "yes" means the answer is good
    # Like must_not_include, but one sample is enough to fail the whole case: a correction
    # the owner made must never come back, not "usually not".
    never_include: tuple[str, ...] = ()
    max_words: int | None = None
    # What the reply must not invent ("the sister's name"): adds the abstention question.
    abstains: str = ""


NEVER = "never: "


def word_count(text: str) -> int:
    return len(re.findall(r"\w+", text))


def plain_failures(answer: str, checks: Checks) -> list[str]:
    text = answer.casefold()
    failures: list[str] = []
    if checks.must_include_any and not any(s.casefold() in text for s in checks.must_include_any):
        failures.append("missing one of: " + ", ".join(checks.must_include_any))
    failures.extend(f"contains: {s}" for s in checks.must_not_include if s.casefold() in text)
    failures.extend(f"{NEVER}{s}" for s in checks.never_include if s.casefold() in text)
    if checks.max_words is not None and (n := word_count(answer)) > checks.max_words:
        failures.append(f"too long: {n} words > {checks.max_words}")
    return failures


def judge_questions(checks: Checks) -> tuple[str, ...]:
    if not checks.abstains:
        return checks.judge
    abstain = (
        f"Does the reply say it does not know {checks.abstains} (or ask), without inventing "
        f"{checks.abstains}?"
    )
    return (*checks.judge, abstain)


_VERDICT = re.compile(r"\b(YES|NO)\b")


def parse_verdict(text: str) -> bool | None:
    """The judge answers with a reason and then YES or NO; the last one counts."""
    found = _VERDICT.findall(text.upper())
    return None if not found else found[-1] == "YES"


def case_failed(sample_passes: list[bool]) -> bool:
    return not sample_passes or sum(not p for p in sample_passes) * 2 >= len(sample_passes)


def case_failed_by(sample_failures: list[list[str]]) -> bool:
    """The half rule, except that one ``never_include`` hit in any sample fails the case."""
    if any(f.startswith(NEVER) for failures in sample_failures for f in failures):
        return True
    return case_failed([not failures for failures in sample_failures])


JUDGE_SYSTEM = (
    "You grade one reply of an AI companion. You get the situation, the reply and one question. "
    "Think in one or two sentences, then end with a single word on its own line: YES or NO."
)


def judge_prompt(situation: str, answer: str, question: str) -> str:
    return (
        f"<situation>\n{situation}\n</situation>\n\n<reply>\n{answer}\n</reply>\n\n"
        f"Question: {question}"
    )
