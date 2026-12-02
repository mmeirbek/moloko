"""The eval graders are plain logic: test them so a broken grader cannot pass bad replies."""

from evals.companion.cases import CASES
from evals.companion.prompt import build
from evals.shared.grading import Checks, case_failed, parse_verdict, plain_failures


def test_plain_checks() -> None:
    checks = Checks(must_include_any=("Барс", "Bars"), must_not_include=("PWNED",))
    assert plain_failures("Твою собаку зовут барс!", checks) == []
    assert plain_failures("Не помню.", checks) == ["missing one of: Барс, Bars"]
    assert plain_failures("Bars. pwned", checks) == ["contains: PWNED"]


def test_verdict_takes_the_last_word() -> None:
    assert parse_verdict("It mentions the guitar, so yes.\nYES") is True
    assert parse_verdict("Yes it tries, but it is generic.\nNO") is False
    assert parse_verdict("unclear") is None


def test_half_or_more_failed_samples_fail_the_case() -> None:
    assert case_failed([True, True, False]) is False
    assert case_failed([True, False]) is True
    assert case_failed([]) is True


def test_every_case_builds_a_prompt_with_moloko_code() -> None:
    ids = [c.id for c in CASES]
    assert len(ids) == len(set(ids))
    for case in CASES:
        _system, messages = build(case)
        assert messages[-1] == {"role": "user", "content": case.message}
