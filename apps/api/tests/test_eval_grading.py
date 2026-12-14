"""The eval graders are plain logic: test them so a broken grader cannot pass bad replies."""

from datetime import datetime

from evals.companion.cases import CASES
from evals.companion.prompt import build
from evals.memory.cases import CASES as MEMORY_CASES
from evals.memory.cases import CATEGORIES
from evals.memory.prompt import build as build_memory
from evals.memory.report import pass_rates, summary
from evals.shared.grading import (
    Checks,
    case_failed,
    case_failed_by,
    judge_questions,
    parse_verdict,
    plain_failures,
    word_count,
)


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
        assert messages[-1]["role"] == "user"
        assert messages[-1]["content"].endswith(f"\n{case.message}")


# --- memory eval (evals/memory) --------------------------------------------------------


def test_never_include_fails_the_case_on_one_sample() -> None:
    checks = Checks(never_include=("эспрессо",))
    good, bad = plain_failures("Попробуй зелёный чай.", checks), plain_failures("Эспрессо!", checks)
    assert good == [] and bad == ["never: эспрессо"]
    assert case_failed_by([good, good, bad]) is True
    assert case_failed_by([good, good, ["missing one of: x"]]) is False  # the half rule


def test_max_words_counts_words_not_characters() -> None:
    assert word_count("def add(a, b): return a + b") == 7
    assert plain_failures("one two three", Checks(max_words=3)) == []
    assert plain_failures("one two three four", Checks(max_words=3)) == ["too long: 4 words > 3"]


def test_abstention_adds_a_judge_question() -> None:
    assert judge_questions(Checks(judge=("Q?",))) == ("Q?",)
    questions = judge_questions(Checks(judge=("Q?",), abstains="the sister's name"))
    assert len(questions) == 2 and "without inventing the sister's name" in questions[1]


def test_memory_cases_cover_the_design() -> None:
    ids = [c.id for c in MEMORY_CASES]
    assert len(ids) == len(set(ids)) == 49
    per = {cat: sum(c.category == cat for c in MEMORY_CASES) for cat in CATEGORIES}
    assert per == {
        "extraction": 6,
        "multi_session": 6,
        "temporal": 6,
        "update": 6,
        "abstention": 6,
        "correction": 6,
        "emotional": 4,
        "help_style": 7,
        "control": 2,
    }
    assert sum(c.lang == "ru" for c in MEMORY_CASES) >= 0.55 * len(MEMORY_CASES)
    for case in MEMORY_CASES:
        times = [datetime.fromisoformat(s.at) for s in case.sessions]
        assert times == sorted(times) and all(t < datetime.fromisoformat(case.now) for t in times)


def test_every_memory_case_builds_a_tier_p_prompt() -> None:
    for case in MEMORY_CASES:
        built = build_memory(case)
        [message] = built.messages
        assert message["role"] == "user" and message["content"].endswith(case.question)
        for text in (*case.facts, *case.episodes, *case.prefs):
            # the memory state reached the prompt, as data opening the question
            assert text.split()[0] in message["content"]


def test_report_rates_per_category_and_baseline() -> None:
    def row(case: str, category: str, failed: bool) -> dict[str, object]:
        sample = {"tokens": 10, "memory_chars": 400}
        return {
            "case": case,
            "category": category,
            "failed": failed,
            "seconds": 1.0,
            "samples": [sample],
        }

    rows = [row("a", "temporal", False), row("b", "temporal", True), row("c", "control", False)]
    assert pass_rates(rows) == {"temporal": (1, 2), "control": (1, 1), "all": (2, 3)}
    text = summary(rows, [row("b", "temporal", False)], "t")
    assert "| temporal | 50% (1/2) | 100% (1/1) |" in text
    assert "| b | FAIL | pass |" in text
    assert "~100 tokens" in text


def test_tier_s_systems_import_without_a_key() -> None:
    from evals.memory.systems.letta import LettaSessions
    from evals.memory.systems.moloko import MolokoSessions, eval_settings

    assert LettaSessions.name == "letta" and MolokoSessions.name == "moloko"
    settings = eval_settings("postgresql+asyncpg://eval@127.0.0.1:1/eval")
    assert settings.memory_learn_enabled and settings.chat_recall_enabled
