"""Memory v3, PR 7: the nightly tidy-up — duplicate groups, stale facts, proposed patterns, a
short profile; the caps, the skips and the lock; undo of every change, also along supersede
chains; observations stay out of prompts until accepted."""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select, text, update

from app.memory.context import build_owner_context
from app.memory.help import propose_from_ignored
from app.memory.learn import set_learning_enabled
from app.memory.profile import CONSOLIDATE_INSTRUCTIONS, ensure_blocks, write_block
from app.memory.sleep import claim, is_due, run_sleep, sleep_due
from app.memory.sleep_steps import (
    MERGE_INSTRUCTIONS,
    PATTERN_INSTRUCTIONS,
    STALE_INSTRUCTIONS,
    Decided,
    build_groups,
    dates_in,
    parse_groups,
    parse_observations,
    stale_reason,
)
from app.models import (
    AgentEvent,
    AuditLog,
    Conversation,
    Episode,
    HelpPreference,
    Memory,
    MemorySleepRun,
    Message,
    ModelConfig,
    Observation,
    SearchChunk,
    UsageRecord,
    User,
)
from app.models.provider import Provider
from app.models.search import vector_literal
from app.providers import mock_provider
from app.providers.base import ChatRequest, ChatResult, ProviderError, Usage
from tests.conftest import AppFactory, add_mock_model, csrf_headers, logged_in_client
from tests.test_chat_memory import make_owner

API = "/api/v1/memory-sleep"
NOW = datetime(2026, 12, 3, 3, 0, tzinfo=UTC)


class Sleeper:
    """Mock model for the tidy-up: merges every group, decides stale facts by ``stale``
    (a word in the fact → decision), notices ``noticed``, rewrites the profile to ``blocks``."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.stale: dict[str, str] = {}
        self.noticed: list[dict[str, Any]] = []
        self.blocks: dict[str, str] = {}
        self.fail = False

    def __call__(self, req: ChatRequest) -> ChatResult | None:
        system, body = req.system or "", req.messages[-1].content
        if self.fail:
            raise ProviderError("auth_failed")
        if system.startswith(MERGE_INSTRUCTIONS[:40]):
            self.calls.append("merge")
            n = body.count("<group ")
            groups = [
                {"group": i, "decision": "merge", "title": f"Merged {i}", "content": f"All {i}"}
                for i in range(1, n + 1)
            ]
            return self._reply({"groups": groups})
        if system.startswith(STALE_INSTRUCTIONS[:40]):
            self.calls.append("stale")
            facts = []
            for n, line in re.findall(r'<fact n="(\d+)"[^>]*>(.*?)</fact>', body):
                decision = next((d for w, d in self.stale.items() if w in line), "keep")
                facts.append({"fact": int(n), "decision": decision})
            return self._reply({"facts": facts})
        if system.startswith(PATTERN_INSTRUCTIONS[:40]):
            self.calls.append("pattern")
            return self._reply({"observations": self.noticed})
        if system.startswith(CONSOLIDATE_INSTRUCTIONS[:40]):
            self.calls.append("profile:" + system)
            return self._reply({"blocks": self.blocks})
        return None

    @staticmethod
    def _reply(data: dict[str, Any]) -> ChatResult:
        return ChatResult(text=json.dumps(data, ensure_ascii=False), usage=Usage(1000, 100))


@pytest.fixture
def sleeper(monkeypatch: pytest.MonkeyPatch) -> Sleeper:
    s = Sleeper()
    monkeypatch.setattr(mock_provider, "_handlers", [s])
    return s


async def setup(app_factory: AppFactory, **overrides: Any) -> tuple[FastAPI, User]:
    app = await app_factory(memory_learn_enabled=True, **overrides)
    owner = await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
    await price(app, Decimal(0))  # a free model
    return app, owner


async def price(app: FastAPI, per_mtok: Decimal) -> None:
    async with app.state.db.sessionmaker() as db:
        await db.execute(
            update(ModelConfig).values(
                input_price_per_mtok=per_mtok, output_price_per_mtok=per_mtok
            )
        )
        await db.commit()


async def fact(
    app: FastAPI,
    owner: User,
    title: str,
    content: str,
    *,
    pinned: bool = False,
    age_days: int = 1,
    vector: list[float] | None = None,
) -> uuid.UUID:
    async with app.state.db.sessionmaker() as db:
        m = Memory(
            user_id=owner.id,
            memory_type="user",
            title=title,
            content=content,
            pinned=pinned,
            created_by="learned",
            valid_from=NOW - timedelta(days=age_days),
        )
        db.add(m)
        await db.flush()
        if vector is not None:
            chunk = SearchChunk(
                user_id=owner.id,
                source_type="memory",
                source_id=m.id,
                memory_type="user",
                title=title,
                chunk_index=0,
                text=content,
                content_hash="x",
                model="embed",
            )
            db.add(chunk)
            await db.flush()
            await db.execute(
                text("UPDATE search_chunks SET embedding = CAST(:v AS vector) WHERE id = :id"),
                {"v": vector_literal(vector), "id": chunk.id},
            )
        await db.commit()
        return m.id


async def get(app: FastAPI, model: type[Any], row_id: uuid.UUID | None) -> Any:
    assert row_id is not None
    async with app.state.db.sessionmaker() as db:
        return await db.get(model, row_id)


async def current(app: FastAPI, ids: list[uuid.UUID]) -> bool:
    rows = [await get(app, Memory, i) for i in ids]
    return all(m.valid_to is None for m in rows)


async def runs(app: FastAPI) -> list[MemorySleepRun]:
    async with app.state.db.sessionmaker() as db:
        rows = await db.execute(select(MemorySleepRun).order_by(MemorySleepRun.started_at))
        return list(rows.scalars())


async def act(client: Any, path: str) -> Any:
    return await client.post(f"/api/v1{path}", headers=await csrf_headers(client))


# --- candidates and parsing (untrusted model output) -----------------------------------------


def test_dates_in_facts_and_what_makes_a_fact_stale() -> None:
    written = date(2026, 11, 20)
    assert dates_in("Собес 5 декабря в 10:00", written) == [date(2026, 12, 5)]
    assert dates_in("Exam on January 10", written) == [date(2027, 1, 10)]  # the next one
    assert dates_in("Trip 2026-02-30 and 2026-03-01", written) == [date(2026, 3, 1)]
    today, now = date(2026, 12, 6), datetime(2026, 12, 6, tzinfo=UTC)
    m = Memory(
        title="Собес", content="Собес 5 декабря", valid_from=datetime(2026, 11, 20, tzinfo=UTC)
    )
    assert stale_reason(m, today, now) == ("date", date(2026, 12, 5))
    m.content = "Собес 7 декабря"
    assert stale_reason(m, today, now) is None
    m.content, m.valid_from = "Likes tea", now - timedelta(days=200)
    assert stale_reason(m, today, now) == ("unused", None)
    m.mention = False  # "don't mention": never shown, so never used — not stale for that
    assert stale_reason(m, today, now) is None
    m.mention = True
    m.last_used_at = now - timedelta(days=3)
    assert stale_reason(m, today, now) is None


def test_groups_join_near_vectors_and_same_titles_but_not_settled_pairs() -> None:
    a, b, c, d, e = (
        Memory(id=uuid.uuid4(), title=t, content="x")
        for t in ("Кофе", "кофе!", "Work", "Job", "City")
    )
    pairs = {(c.id, d.id)}
    groups = build_groups([a, b, c, d, e], pairs, Decided([], set()))
    assert [[m.title for m in g] for g in groups] == [["Кофе", "кофе!"], ["Work", "Job"]]
    settled = Decided([frozenset({str(a.id), str(b.id)})], set())
    assert [[m.title for m in g] for g in build_groups([a, b, c, d, e], pairs, settled)] == [
        ["Work", "Job"]
    ]


def test_parsers_drop_what_they_cannot_trust() -> None:
    assert parse_groups("no json", 2) == {}
    got = parse_groups(
        '{"groups": [{"group": 1, "decision": "merge", "title": "", "content": "x"},'
        '{"group": 9, "decision": "keep"}, {"group": 2, "decision": "keep"},'
        '{"group": 2, "decision": "merge", "title": "t", "content": "c"}]}',
        2,
    )
    assert list(got) == [2] and not got[2].merge
    noticed = parse_observations(
        '{"observations": [{"text": "one episode", "episodes": [1]},'
        '{"text": "Плохо спит перед дедлайнами", "kind": "mood", "episodes": [1, 2, 7]},'
        '{"text": "плохо спит перед дедлайнами.", "episodes": [1, 2]},'
        '{"text": "Known", "episodes": [1, 2]},'
        '{"text": "x", "kind": "evil", "episodes": [2, 3]}]}',
        3,
        ["known"],
    )
    assert [(o.text, o.kind, o.episodes) for o in noticed] == [
        ("Плохо спит перед дедлайнами", "mood", [1, 2]),
        ("x", "pattern", [2, 3]),
    ]


# --- a whole night --------------------------------------------------------------------------


async def test_a_night_merges_closes_proposes_and_every_change_can_be_undone(
    app_factory: AppFactory, sleeper: Sleeper
) -> None:
    app, owner = await setup(app_factory)
    coffee = [
        await fact(app, owner, "Coffee", "Doesn't drink coffee", age_days=10, vector=[1, 0, 0]),
        await fact(
            app, owner, "Drinks", "Quit coffee in November", age_days=9, vector=[0.98, 0.1, 0]
        ),
    ]
    work = [
        await fact(app, owner, "Работа", "Бэкенд в финтехе", pinned=True, age_days=5),
        await fact(app, owner, "работа", "Пишет на Go", pinned=True, age_days=4),
    ]
    interview = await fact(app, owner, "Interview", "Interview at Kaspi on 2026-11-20")
    trip = await fact(app, owner, "Trip", "Trip to Almaty 2026-11-01 for the weekend")
    birthday = await fact(app, owner, "Birthday", "Born on 1995-04-02")
    sleeper.stale = {"Kaspi": "episode", "Almaty": "close"}
    async with app.state.db.sessionmaker() as db:
        episodes = []
        for i in range(3):
            e = Episode(
                user_id=owner.id,
                title=f"Deadline {i}",
                what="A release deadline",
                feeling="плохо спал",
                happened_at=NOW.date() - timedelta(days=3 + i),
                created_by="learned",
            )
            db.add(e)
            episodes.append(e)
        await db.commit()
    sleeper.noticed = [{"text": "Плохо спит перед дедлайнами", "kind": "mood", "episodes": [1, 3]}]

    run_id = await run_sleep(
        app.state.db.sessionmaker, app.state.gateway, app.state.settings, owner.id, now=NOW
    )
    assert run_id is not None
    run = await get(app, MemorySleepRun, run_id)
    assert (run.merged, run.closed, run.proposed) == (1, 2, 2)
    assert run.finished_at is not None and run.error is None and run.stopped is None
    assert run.calls == 3 and sleeper.calls == ["merge", "stale", "pattern"]

    # Merged: the old facts closed and pointing at one new fact by moloko.
    olds = [await get(app, Memory, i) for i in coffee]
    merged = await get(app, Memory, olds[0].superseded_by)
    assert all(o.valid_to is not None and o.superseded_by == merged.id for o in olds)
    assert merged.created_by == "sleep" and merged.valid_to is None
    # Pinned facts are never merged by the job: only proposed.
    assert await current(app, work)
    # Stale: the interview became an open episode, the trip closed, the birthday stays.
    assert (await get(app, Memory, interview)).valid_to is not None
    assert (await get(app, Memory, trip)).valid_to is not None
    assert (await get(app, Memory, birthday)).valid_to is None
    async with app.state.db.sessionmaker() as db:
        made = (await db.execute(select(Episode).where(Episode.created_by == "sleep"))).scalar_one()
        assert made.happened_at == date(2026, 11, 20) and made.status == "open"
        assert made.outcome is None
        audit = (
            await db.execute(select(AuditLog).where(AuditLog.action == "memory.sleep"))
        ).scalar_one()
        assert audit.outcome == "success" and audit.details["merged"] == 1

    # The observation is not in a prompt until the owner accepts it, nor after a reject.
    async def prompt() -> str:
        async with app.state.db.sessionmaker() as db:
            return (await build_owner_context(db, owner.id, app.state.settings)).text

    assert "Плохо спит" not in await prompt()
    async with app.state.db.sessionmaker() as db:
        assert not (await db.execute(select(Memory).where(Memory.content.contains("спит")))).first()

    async with logged_in_client(app) as client:
        journal = (await client.get(API)).json()
        assert journal["enabled"] is True
        items = {i["kind"]: i for i in journal["runs"][0]["items"]}
        assert set(items) == {"merge", "merge_proposed", "close", "episode", "observation"}
        assert items["merge"]["memory"]["title"] == "Merged 1" and items["merge"]["can_undo"]
        observation = items["observation"]["observation"]
        assert observation["status"] == "proposed" and len(observation["episode_ids"]) == 2

        resp = await act(client, f"/observations/{observation['id']}/accept")
        assert resp.status_code == 200 and resp.json()["status"] == "accepted"
        assert "Плохо спит перед дедлайнами" in await prompt()
        await act(client, f"/observations/{observation['id']}/reject")
        assert "Плохо спит" not in await prompt()

        base = f"/memory-sleep/runs/{run_id}/items"
        # Undo the merge: the owner's two facts are back, moloko's merged fact is gone.
        resp = await act(client, f"{base}/{items['merge']['id']}/undo")
        assert resp.status_code == 200, resp.text
        assert await current(app, coffee)
        assert await get(app, Memory, merged.id) is None
        after = {i["kind"]: i for i in resp.json()["items"]}["merge"]
        assert after["status"] == "undone" and after["memory"]["title"] == "Merged 1"
        assert (await act(client, f"{base}/{items['merge']['id']}/undo")).status_code == 409
        # Undo the episode and the close.
        await act(client, f"{base}/{items['episode']['id']}/undo")
        await act(client, f"{base}/{items['close']['id']}/undo")
        assert (await get(app, Memory, interview)).valid_to is None
        assert (await get(app, Memory, trip)).valid_to is None
        assert (await get(app, Episode, made.id)).valid_to is not None
        # The owner accepts the proposed merge of pinned facts; it can be undone as well.
        resp = await act(client, f"{base}/{items['merge_proposed']['id']}/accept")
        proposal = next(i for i in resp.json()["items"] if i["kind"] == "merge_proposed")
        assert proposal["status"] == "accepted" and proposal["can_undo"]
        pinned = await get(app, Memory, uuid.UUID(proposal["memory"]["id"]))
        assert pinned.pinned and pinned.content == "All 2"
        await act(client, f"{base}/{proposal['id']}/undo")
        assert await current(app, work)
        undone = (await client.get(API)).json()["runs"][0]["items"]
        assert not any(i["can_undo"] for i in undone)

    # Undone and kept decisions are remembered: the next night asks nothing about them.
    sleeper.calls.clear()
    later = NOW + timedelta(hours=25)
    await run_sleep(
        app.state.db.sessionmaker, app.state.gateway, app.state.settings, owner.id, now=later
    )
    assert "merge" not in sleeper.calls and "stale" not in sleeper.calls


async def test_undo_follows_the_supersede_chain(app_factory: AppFactory, sleeper: Sleeper) -> None:
    app, owner = await setup(app_factory)
    a = await fact(app, owner, "Город", "Живёт в Алматы")
    b = await fact(app, owner, "город", "Переехал в Алматы")
    sm, gw, st = app.state.db.sessionmaker, app.state.gateway, app.state.settings
    first = await run_sleep(sm, gw, st, owner.id, now=NOW)
    c = (await get(app, Memory, a)).superseded_by
    d = await fact(app, owner, "Merged 1", "Live in Almaty, moved there")  # same title as c
    second = await run_sleep(sm, gw, st, owner.id, now=NOW + timedelta(hours=25))
    e = (await get(app, Memory, c)).superseded_by
    assert e is not None and (await get(app, Memory, d)).superseded_by == e

    async with logged_in_client(app) as client:
        journal = (await client.get(API)).json()["runs"]
        newer, older = journal[0]["items"][0], journal[1]["items"][0]
        # The older merge's fact was merged again since: undo the newer one first.
        resp = await act(client, f"/memory-sleep/runs/{first}/items/{older['id']}/undo")
        assert resp.status_code == 409 and resp.json()["error"]["code"] == "sleep_item_changed"
        assert (
            await act(client, f"/memory-sleep/runs/{second}/items/{newer['id']}/undo")
        ).status_code == 200
        assert (await get(app, Memory, c)).valid_to is None
        assert (await get(app, Memory, d)).valid_to is None
        assert (
            await act(client, f"/memory-sleep/runs/{first}/items/{older['id']}/undo")
        ).status_code == 200
    assert (await get(app, Memory, a)).valid_to is None and (
        await get(app, Memory, b)
    ).valid_to is None
    assert await get(app, Memory, c) is None


# --- money ----------------------------------------------------------------------------------


async def test_the_call_cap_stops_the_run_cleanly(
    app_factory: AppFactory, sleeper: Sleeper
) -> None:
    app, owner = await setup(app_factory, memory_sleep_max_calls=1)
    await fact(app, owner, "Кофе", "Не пьёт кофе")
    await fact(app, owner, "кофе", "Бросил кофе")
    await fact(app, owner, "Trip", "Trip on 2026-01-01")
    run_id = await run_sleep(
        app.state.db.sessionmaker, app.state.gateway, app.state.settings, owner.id, now=NOW
    )
    run = await get(app, MemorySleepRun, run_id)
    assert run.stopped == "max_calls" and run.error is None and run.finished_at is not None
    assert run.calls == 1 and run.merged == 1 and sleeper.calls == ["merge"]
    async with app.state.db.sessionmaker() as db:
        ledger = list((await db.execute(select(UsageRecord))).scalars())
    assert [r.source for r in ledger] == ["memory"]


async def test_the_dollar_cap_is_checked_before_a_call(
    app_factory: AppFactory, sleeper: Sleeper
) -> None:
    app, owner = await setup(app_factory, memory_sleep_max_usd=0.05)
    await price(app, Decimal(100))  # $100 per million tokens: one call could cost more than $0.05
    await fact(app, owner, "Кофе", "Не пьёт кофе")
    await fact(app, owner, "кофе", "Бросил кофе")
    run_id = await run_sleep(
        app.state.db.sessionmaker, app.state.gateway, app.state.settings, owner.id, now=NOW
    )
    run = await get(app, MemorySleepRun, run_id)
    assert run.stopped == "max_usd" and run.calls == 0 and sleeper.calls == []
    await price(app, Decimal("0.5"))
    later = NOW + timedelta(hours=25)
    run = await get(
        app,
        MemorySleepRun,
        await run_sleep(
            app.state.db.sessionmaker, app.state.gateway, app.state.settings, owner.id, now=later
        ),
    )
    assert run.calls == 1 and run.cost_usd == Decimal("0.000550")


async def test_an_unpriced_model_is_not_used(app_factory: AppFactory, sleeper: Sleeper) -> None:
    app, owner = await setup(app_factory)
    async with app.state.db.sessionmaker() as db:
        await db.execute(
            update(ModelConfig).values(input_price_per_mtok=None, output_price_per_mtok=None)
        )
        # The mock itself is free: stand it in for a paid provider without a listed price.
        await db.execute(update(Provider).values(kind="openai", base_url=None))
        await db.commit()
    await fact(app, owner, "Кофе", "Не пьёт кофе")
    await fact(app, owner, "кофе", "Бросил кофе")
    run_id = await run_sleep(
        app.state.db.sessionmaker, app.state.gateway, app.state.settings, owner.id, now=NOW
    )
    assert (await get(app, MemorySleepRun, run_id)).stopped == "model_unpriced"
    assert sleeper.calls == []


async def test_an_error_is_stored_as_an_error(app_factory: AppFactory, sleeper: Sleeper) -> None:
    app, owner = await setup(app_factory)
    await fact(app, owner, "Кофе", "Не пьёт кофе")
    await fact(app, owner, "кофе", "Бросил кофе")
    sleeper.fail = True
    run_id = await run_sleep(
        app.state.db.sessionmaker, app.state.gateway, app.state.settings, owner.id, now=NOW
    )
    run = await get(app, MemorySleepRun, run_id)
    assert run.error and run.finished_at is not None and run.merged == 0
    async with app.state.db.sessionmaker() as db:
        audit = (
            await db.execute(select(AuditLog).where(AuditLog.action == "memory.sleep"))
        ).scalar_one()
    assert audit.outcome == "failure"


# --- when it runs ---------------------------------------------------------------------------


async def test_due_only_when_quiet_learning_on_and_not_run_lately(
    app_factory: AppFactory, sleeper: Sleeper
) -> None:
    app, owner = await setup(app_factory)
    sm, st = app.state.db.sessionmaker, app.state.settings
    async with sm() as db:
        conv = Conversation(user_id=owner.id, title="t")
        db.add(conv)
        await db.flush()
        db.add(
            Message(
                conversation_id=conv.id,
                user_id=owner.id,
                role="user",
                content="hi",
                status="completed",
                created_at=NOW - timedelta(minutes=30),
            )
        )
        await db.commit()
        assert not await is_due(db, owner.id, st, NOW)  # the owner is talking
        assert await is_due(db, owner.id, st, NOW + timedelta(hours=3))
        await set_learning_enabled(db, owner.id, False)
        await db.commit()
        assert not await is_due(db, owner.id, st, NOW + timedelta(hours=3))
        await set_learning_enabled(db, owner.id, True)
        await db.commit()

    later = NOW + timedelta(hours=3)
    assert await sleep_due(sm, app.state.gateway, st, later) == 1
    assert await sleep_due(sm, app.state.gateway, st, later + timedelta(hours=1)) == 0
    off = app.state.settings.model_copy(update={"memory_sleep_enabled": False})
    assert await sleep_due(sm, app.state.gateway, off, later + timedelta(days=2)) == 0


async def test_two_workers_never_run_the_same_owner_twice(app_factory: AppFactory) -> None:
    app, owner = await setup(app_factory)
    sm, st = app.state.db.sessionmaker, app.state.settings
    got = await asyncio.gather(*(claim(sm, st, owner.id, NOW) for _ in range(4)))
    assert len([g for g in got if g is not None]) == 1
    # A run a stopped worker left unfinished is marked, and a new one can start a day later.
    assert await claim(sm, st, owner.id, NOW + timedelta(hours=25)) is not None
    first = (await runs(app))[0]
    assert first.error == "interrupted" and first.finished_at is not None


# --- profile and help -----------------------------------------------------------------------


async def test_a_long_profile_is_rewritten_short_but_locked_blocks_never(
    app_factory: AppFactory, sleeper: Sleeper
) -> None:
    app, owner = await setup(app_factory, profile_block_max_chars=1000)
    await fact(app, owner, "Work", "Backend developer")
    async with app.state.db.sessionmaker() as db:
        blocks = await ensure_blocks(db, owner.id)
        write_block(db, blocks["about"], "a" * 900, by="moloko", settings=app.state.settings)
        write_block(db, blocks["goals"], "g" * 900, by="user", settings=app.state.settings)
        blocks["goals"].locked = True
        await db.commit()
    sleeper.blocks = {"about": "Short about.", "goals": "Overwritten."}
    run_id = await run_sleep(
        app.state.db.sessionmaker, app.state.gateway, app.state.settings, owner.id, now=NOW
    )
    asked = next(c for c in sleeper.calls if c.startswith("profile:"))
    assert "at most 700 characters" in asked
    async with app.state.db.sessionmaker() as db:
        blocks = await ensure_blocks(db, owner.id)
        assert blocks["about"].content == "Short about." and blocks["goals"].content == "g" * 900
    async with logged_in_client(app) as client:
        item = (await client.get(API)).json()["runs"][0]["items"][0]
        assert item["kind"] == "profile" and item["blocks"] == ["about"]
        resp = await act(client, f"/memory-sleep/runs/{run_id}/items/{item['id']}/undo")
        assert resp.status_code == 200, resp.text
    async with app.state.db.sessionmaker() as db:
        assert (await ensure_blocks(db, owner.id))["about"].content == "a" * 900


async def test_ignored_first_messages_become_a_proposal(app_factory: AppFactory) -> None:
    app, owner = await setup(app_factory)
    st = app.state.settings
    async with app.state.db.sessionmaker() as db:
        conv = Conversation(user_id=owner.id, title="moloko")
        db.add(conv)
        await db.flush()

        def reached(days: int, kind: str = "heartbeat") -> AgentEvent:
            return AgentEvent(
                type="moloko.reached_out",
                user_id=owner.id,
                created_at=NOW - timedelta(days=days),
                payload={"kind": kind, "conversation_id": str(conv.id)},
            )

        db.add_all([reached(2), reached(3), reached(4), reached(5, "digest")])
        # The owner answered the one of 4 days ago within a day.
        db.add(
            Message(
                conversation_id=conv.id,
                user_id=owner.id,
                role="user",
                content="ok",
                status="completed",
                created_at=NOW - timedelta(days=4) + timedelta(hours=2),
            )
        )
        db.add(reached(0))  # too fresh to be called ignored
        await db.commit()
        assert await propose_from_ignored(db, owner.id, st, NOW) == []
        db.add(reached(6))
        await db.flush()
        proposed = await propose_from_ignored(db, owner.id, st, NOW)
        assert [(p.signal, p.status, p.source, p.evidence) for p in proposed] == [
            ("ignored_heartbeat", "proposed", "ignored", 3)
        ]
        db.add(reached(7))
        await db.flush()
        assert await propose_from_ignored(db, owner.id, st, NOW) == []  # idempotent
        rows = list((await db.execute(select(HelpPreference))).scalars())
        assert len(rows) == 1 and rows[0].evidence == 4
        rows[0].status = "off"  # the owner rejected it: it stays rejected
        await db.flush()
        assert await propose_from_ignored(db, owner.id, st, NOW) == []


async def test_a_chat_answer_marks_the_facts_it_was_shown_as_used(app_factory: AppFactory) -> None:
    from tests.test_chat_api import new_chat
    from tests.test_chat_memory import say

    app, owner = await setup(app_factory)
    shown = await fact(app, owner, "Work", "Backend developer")
    before = (await get(app, Memory, shown)).updated_at
    async with logged_in_client(app) as client:
        chat = await new_chat(client)
        await say(app, client, chat["id"], "hello")
    m = await get(app, Memory, shown)
    assert m.last_used_at is not None and m.updated_at == before


async def test_observations_api_lists_and_checks_the_owner(app_factory: AppFactory) -> None:
    app, owner = await setup(app_factory)
    async with app.state.db.sessionmaker() as db:
        o = Observation(user_id=owner.id, text="Ролики про шахматы набирают больше", kind="pattern")
        db.add(o)
        await db.commit()
    async with logged_in_client(app) as client:
        listed = (await client.get("/api/v1/observations?status=proposed")).json()
        assert [x["id"] for x in listed] == [str(o.id)]
        assert (await act(client, f"/observations/{uuid.uuid4()}/accept")).status_code == 404
        missing = await act(client, f"/memory-sleep/runs/{uuid.uuid4()}/items/x/undo")
        assert missing.status_code == 404
