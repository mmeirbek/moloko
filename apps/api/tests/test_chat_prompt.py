"""The chat prompt's layout: instructions apart from the clock and the data blocks, the
recall query and which facts are shown (with their numbers)."""

import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from app.memory import prompt
from app.memory.context import (
    HEADER,
    OwnerContext,
    rank_facts,
    render_entry,
    render_owner_context,
)
from app.models.memory import Memory
from app.search.query import Hit, fuse
from app.services.chat_memory import recall_queries


def test_instructions_alone_then_clock_and_data_open_the_message() -> None:
    now = datetime(2026, 12, 2, 14, 30, tzinfo=UTC).astimezone(ZoneInfo("Asia/Almaty"))
    system, context = prompt.compose(
        prompt.ChatPrompt(instructions="ROLE", now=now, owner="OWNER", recall="RECALL")
    )
    assert system == "ROLE"
    message = prompt.with_context(context, "Hi")
    assert (
        message.index("Wednesday, 02 December 2026, 19:30")
        < message.index("OWNER")
        < message.index("RECALL")
        < message.index("Hi")
    )


def test_a_short_message_is_also_searched_with_the_ones_before_it() -> None:
    long = "Compare two laptops for work on the road: Lenovo ThinkPad T14 and MacBook Air M4"
    assert recall_queries([long, "and the second?"]) == [
        "and the second?",
        f"{long} and the second?",
    ]
    assert recall_queries(["older", long]) == [long]
    assert recall_queries(["   ", "ok"]) == ["ok"]
    assert recall_queries([]) == []


def _hit(name: str) -> Hit:
    return Hit("memory", uuid.uuid5(uuid.NAMESPACE_DNS, name), name, "", 0.5, "words")


def test_fusion_puts_results_found_both_ways_first() -> None:
    a, b, c, d = (_hit(n) for n in "abcd")
    fused = fuse([[a, b, c], [d, c]])
    assert [h.title for h in fused] == ["c", "a", "d", "b"]
    assert fuse([[], [b]]) == [b]


def test_history_budget_keeps_the_newest_that_fit() -> None:
    from app.services.chat_memory import history_budget, newest_within
    from tests.conftest import make_settings

    assert newest_within([10, 10, 10, 10], 25) == 2
    assert newest_within([100, 100, 100], 50) == 2  # never fewer than two
    assert newest_within([5, 5], 1000) == 2
    settings = make_settings(chat_history_max_chars=60_000)
    assert history_budget(settings, {}) == 60_000
    assert history_budget(settings, {"context_window": 8000}) == int(8000 * 0.4 * 3.0)


def _fact(title: str, *, pinned: bool = False) -> Memory:
    return Memory(
        id=uuid.uuid5(uuid.NAMESPACE_DNS, title),
        memory_type="user",
        title=title,
        content=f"{title} " * 20,
        pinned=pinned,
    )


def test_facts_are_numbered_in_the_order_shown_and_mapped_to_their_ids() -> None:
    facts = [_fact("pinned", pinned=True), _fact("newest"), _fact("older")]
    ctx = render_owner_context("PROFILE", facts, 8000, profile_keys=["about"])
    assert ctx.facts == {1: facts[0].id, 2: facts[1].id, 3: facts[2].id}
    assert ctx.text.index('n="1" type="user" title="pinned"') < ctx.text.index('n="3" ')
    assert ctx.text.startswith("PROFILE") and ctx.profile == ("about",)
    used = ctx.used([{"type": "memory", "id": "x"}])
    assert used["facts"] == [{"id": str(f.id), "n": n} for n, f in enumerate(facts, start=1)]
    assert used["profile"] == ["about"] and used["recall"] == [{"type": "memory", "id": "x"}]
    assert used["episodes"] == used["prefs"] == used["ops"] == []
    assert render_owner_context("", [], 8000) == OwnerContext()


def test_when_facts_do_not_fit_pinned_then_relevant_then_newest_are_kept() -> None:
    pinned, newest, middle, relevant = (
        _fact("pinned", pinned=True),
        _fact("newest"),
        _fact("middle"),
        _fact("wanted"),  # same length as the others
    )
    facts = [pinned, newest, middle, relevant]  # pinned first, then newest first
    assert rank_facts(facts) == facts
    assert rank_facts(facts, [relevant.id, middle.id]) == [pinned, relevant, middle, newest]

    entry = len(render_entry(pinned, 9)) + 1
    room = len(HEADER) + 2 * entry  # two facts fit
    assert list(render_owner_context("", facts, room).facts.values()) == [pinned.id, newest.id]
    ctx = render_owner_context("", facts, room, relevant=[relevant.id])
    assert ctx.facts == {1: pinned.id, 2: relevant.id}  # numbered as shown: 1, 2
    assert 'n="2" type="user" title="wanted"' in ctx.text and "newest" not in ctx.text
