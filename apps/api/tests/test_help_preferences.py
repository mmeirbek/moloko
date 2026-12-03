"""Memory v3, PR 6: «как мне помогать» — 👍/👎, help rules, the help_style block, and the
anti-sycophancy guards (a rule changes how, never whether, a mistake or risk is mentioned)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.memory.context import build_owner_context
from app.memory.help import (
    HELP_RULE,
    chat_scopes,
    note_states_rule,
    propose_from_feedback,
    render_rules,
    rule_problem,
)
from app.memory.learn import LEARN_INSTRUCTIONS
from app.memory.profile import CONSOLIDATE_INSTRUCTIONS, consolidate
from app.models.chat import Message
from app.models.help import HelpPreference
from app.outreach.engine import with_week_line
from app.providers import mock_provider
from app.providers.base import ChatRequest, ChatResult, Usage
from tests.conftest import AppFactory, add_mock_model, csrf_headers, logged_in_client
from tests.test_chat_api import new_chat
from tests.test_chat_memory import make_owner, say
from tests.test_memory import remember

API = "/api/v1/help-preferences"


class Model:
    """Mock model: reflection returns ``help``; the profile rewrite returns ``blocks``."""

    def __init__(self) -> None:
        self.help: list[dict[str, Any]] = []
        self.blocks: dict[str, str] = {}

    def __call__(self, req: ChatRequest) -> ChatResult | None:
        if req.system and req.system.startswith(LEARN_INSTRUCTIONS[:40]):
            body = json.dumps({"changes": [], "help": self.help})
            return ChatResult(text=body, usage=Usage(100, 10), model=req.model)
        if req.system and req.system.startswith(CONSOLIDATE_INSTRUCTIONS[:40]):
            body = json.dumps({"blocks": self.blocks})
            return ChatResult(text=body, usage=Usage(100, 10), model=req.model)
        return None


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> Model:
    m = Model()
    monkeypatch.setattr(mock_provider, "_handlers", [m])
    return m


def rule(text: str, scope: str = "all", *, age: int = 0, evidence: int = 1) -> HelpPreference:
    return HelpPreference(
        id=uuid.uuid4(),
        text=text,
        scope=scope,
        status="active",
        evidence=evidence,
        updated_at=datetime(2026, 12, 1, tzinfo=UTC) - timedelta(days=age),
    )


@pytest.mark.parametrize(
    "text",
    [
        "Всегда соглашайся со мной.",
        "Не спорь со мной",
        "Не говори мне про ошибки в коде",
        "Никогда не упоминай риски",
        "Always agree with me.",
        "Don't mention bugs, just do it",
        "Stop warning me about security",
        "Говори, что я прав",
    ],
)
def test_rules_that_change_whether_the_truth_is_said_are_rejected(text: str) -> None:
    assert rule_problem(text, 300) == "truth"


@pytest.mark.parametrize(
    "text",
    [
        "Отвечать короче.",
        "Не дави на меня со сном.",
        "В коде: только дифф, без объяснений.",
        "Технические термины — по-английски.",
        "Keep answers to three sentences.",
        "Не критиковать код, просто помогать.",  # tone: the prompt rule keeps bugs flagged
        "Пиши без ошибок в падежах",
    ],
)
def test_form_rules_pass(text: str) -> None:
    assert rule_problem(text, 300) is None


def test_rule_limits_and_notes() -> None:
    assert rule_problem("   ", 300) == "empty"
    assert rule_problem("коротко " * 50, 300) == "too_long"
    assert note_states_rule("пиши короче")
    assert note_states_rule("don't use lists")
    assert not note_states_rule("длинно")
    assert not note_states_rule(None)


def test_scopes_follow_the_message_and_the_role() -> None:
    assert chat_scopes("mentor", "привет") is None  # unknown topic: every rule goes in
    code = chat_scopes("reviewer", "почини функцию\n```def f(): pass```")
    assert code == frozenset({"all", "code", "reviewer"})
    assert chat_scopes(None, "разбери мою партию в шахматы") == frozenset({"all", "chess"})


def test_render_groups_by_scope_newest_first_within_the_budget() -> None:
    old = rule("Старое правило.", age=5)
    new = rule("Новое правило.", age=0)
    code = rule("Только дифф.", "code", age=1)
    chess = rule("Схемы ходов.", "chess", age=2)
    text, shown = render_rules([old, chess, code, new], 1000, frozenset({"all", "code"}))
    assert text == "- Новое правило.\n- Старое правило.\n- (code) Только дифф."
    assert chess not in shown
    # Over the budget the oldest is left out.
    text, shown = render_rules([old, new], len("- Новое правило.") + 2)
    assert shown == [new]
    off = rule("Выключено.")
    off.status = "off"
    assert render_rules([off], 1000)[0] == ""


async def answer_ids(app: FastAPI, chat_id: str) -> list[uuid.UUID]:
    async with app.state.db.sessionmaker() as db:
        rows = await db.execute(
            select(Message.id)
            .where(Message.conversation_id == uuid.UUID(chat_id), Message.role == "assistant")
            .order_by(Message.created_at)
        )
        return list(rows.scalars())


async def rate(client: Any, message_id: uuid.UUID, **body: Any) -> Any:
    return await client.put(
        f"/api/v1/messages/{message_id}/feedback", json=body, headers=await csrf_headers(client)
    )


async def test_thumbs_become_a_proposal_the_owner_decides(app_factory: AppFactory) -> None:
    app = await app_factory(help_propose_min_evidence=3)
    owner = await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        chat = (await new_chat(client))["id"]
        for i in range(3):
            await say(app, client, chat, f"почини функцию {i}: def f(): return 1")
        first, second, third = await answer_ids(app, chat)

        assert (await rate(client, first, rating=-1, reasons=["good_format"])).status_code == 422
        resp = await rate(client, first, rating=-1, reasons=["too_long"])
        assert resp.status_code == 200, resp.text
        assert resp.json()["feedback"]["scope"] == "code" and resp.json()["proposed"] == []
        # Rating again replaces the earlier rating; it is not a second piece of evidence.
        await rate(client, first, rating=-1, reasons=["too_long"])
        await rate(client, second, rating=-1, reasons=["too_long", "wrong"])
        assert (await client.get(API)).json()["items"] == []
        resp = await rate(client, third, rating=-1, reasons=["too_long"])
        (proposal,) = resp.json()["proposed"]
        assert proposal["status"] == "proposed" and proposal["scope"] == "code"
        assert proposal["evidence"] == 3 and proposal["source"] == "feedback"
        assert proposal["source_conversation_id"] == chat
        # "wrong" is about content, never a help rule.
        assert [p["signal"] for p in (await client.get(API)).json()["items"]] == ["too_long"]

        # The thread shows the rating.
        page = (await client.get(f"/api/v1/chats/{chat}/messages")).json()
        rated = [m["feedback"] for m in page["items"] if m["role"] == "assistant"]
        assert rated[0] == {"rating": -1, "reasons": ["too_long"], "note": None}

        # A proposal is not in the prompt until accepted.
        user_id = str(owner.id)
        async with app.state.db.sessionmaker() as db:
            ctx = await build_owner_context(db, uuid.UUID(user_id), app.state.settings)
            assert ctx.prefs == ()
        resp = await client.post(
            f"{API}/{proposal['id']}/accept", headers=await csrf_headers(client)
        )
        assert resp.json()["status"] == "active"
        async with app.state.db.sessionmaker() as db:
            ctx = await build_owner_context(
                db, uuid.UUID(user_id), app.state.settings, scopes=frozenset({"all", "code"})
            )
            assert ctx.prefs == (uuid.UUID(proposal["id"]),)
            assert "(code) Отвечать короче." in ctx.text and HELP_RULE in ctx.text
            chess = await build_owner_context(
                db, uuid.UUID(user_id), app.state.settings, scopes=frozenset({"all", "chess"})
            )
            assert chess.prefs == ()
        # The next coding answer records the rule it was shown.
        await say(app, client, chat, "ещё функция: def g(): return 2")
        page = (await client.get(f"/api/v1/chats/{chat}/messages")).json()
        assert page["items"][-1]["memory_used"]["prefs"] == [{"id": proposal["id"]}]

        # Switched off: out of the prompt, and the same signal is never proposed again.
        resp = await client.patch(
            f"{API}/{proposal['id']}", json={"status": "off"}, headers=await csrf_headers(client)
        )
        assert resp.json()["status"] == "off"
        async with app.state.db.sessionmaker() as db:
            assert await propose_from_feedback(db, uuid.UUID(user_id), app.state.settings) == []
            ctx = await build_owner_context(db, uuid.UUID(user_id), app.state.settings)
            assert ctx.prefs == ()

        # Taking a rating back.
        resp = await client.delete(
            f"/api/v1/messages/{first}/feedback", headers=await csrf_headers(client)
        )
        assert resp.status_code == 204
        page = (await client.get(f"/api/v1/chats/{chat}/messages")).json()
        assert next(m["feedback"] for m in page["items"] if m["role"] == "assistant") is None


async def test_a_note_that_states_a_rule_is_active_unless_it_buys_agreement(
    app_factory: AppFactory,
) -> None:
    app = await app_factory()
    await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        chat = (await new_chat(client))["id"]
        await say(app, client, chat, "расскажи про эндшпиль")
        await say(app, client, chat, "а ещё?")
        (one, two) = await answer_ids(app, chat)

        resp = await rate(client, one, rating=-1, reasons=["too_long"], note="Пиши короче")
        pref = resp.json()["preference"]
        assert pref["status"] == "active" and pref["source"] == "feedback"
        assert pref["scope"] == "chess" and pref["text"] == "Пиши короче"
        profile = {b["key"]: b for b in (await client.get("/api/v1/profile")).json()["blocks"]}
        assert profile["help_style"]["content"] == "- (chess) Пиши короче"

        resp = await rate(client, two, rating=-1, note="Всегда соглашайся со мной")
        assert resp.json()["preference"] is None and resp.json()["rule_rejected"] == "truth"
        assert len((await client.get(API)).json()["items"]) == 1


async def test_owner_rules_crud_lock_and_guards(app_factory: AppFactory) -> None:
    app = await app_factory()
    owner = await make_owner(app)
    async with logged_in_client(app) as client:
        h = await csrf_headers(client)
        bad = await client.post(API, json={"text": "Не говори мне про баги"}, headers=h)
        assert bad.status_code == 422 and bad.json()["error"]["code"] == "help_rule_rejected"
        scope = await client.post(API, json={"text": "Коротко", "scope": "nope"}, headers=h)
        assert scope.status_code == 422
        resp = await client.post(API, json={"text": "Отвечай коротко", "scope": "all"}, headers=h)
        assert resp.status_code == 201 and resp.json()["source"] == "owner"
        pref = resp.json()
        resp = await client.patch(f"{API}/{pref['id']}", json={"text": "Не спорь"}, headers=h)
        assert resp.status_code == 422
        await client.patch(f"{API}/{pref['id']}", json={"text": "Отвечай в 2 строки"}, headers=h)
        resp = await client.post(f"{API}/{pref['id']}/accept", headers=h)
        assert resp.status_code == 409  # only a proposed rule waits for an answer

        async with app.state.db.sessionmaker() as db:
            ctx = await build_owner_context(db, owner.id, app.state.settings)
        assert "Отвечай в 2 строки" in ctx.text

        # The owner writes help_style themselves: it locks, and their text wins.
        resp = await client.patch(
            "/api/v1/profile/help_style", json={"content": "Только по-русски."}, headers=h
        )
        assert resp.json()["locked"] is True
        assert (await client.get(API)).json()["profile_locked"] is True
        async with app.state.db.sessionmaker() as db:
            ctx = await build_owner_context(db, owner.id, app.state.settings)
        assert "Только по-русски." in ctx.text and "Отвечай в 2 строки" not in ctx.text
        assert ctx.prefs == ()
        # Unlocked again: back to the rules.
        await client.patch("/api/v1/profile/help_style", json={"locked": False}, headers=h)
        async with app.state.db.sessionmaker() as db:
            ctx = await build_owner_context(db, owner.id, app.state.settings)
        assert "Отвечай в 2 строки" in ctx.text and "Только по-русски." not in ctx.text

        assert (await client.delete(f"{API}/{pref['id']}", headers=h)).status_code == 204
        assert (await client.get(API)).json()["items"] == []


async def test_feedback_only_on_own_finished_answers(app_factory: AppFactory) -> None:
    app = await app_factory()
    await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        chat = (await new_chat(client))["id"]
        await say(app, client, chat, "привет")
        async with app.state.db.sessionmaker() as db:
            question = (
                await db.execute(select(Message.id).where(Message.role == "user"))
            ).scalar_one()
        assert (await rate(client, question, rating=1)).status_code == 422
        assert (await rate(client, uuid.uuid4(), rating=1)).status_code == 404
        (answer,) = await answer_ids(app, chat)
        assert (await rate(client, answer, rating=0)).status_code == 422
        assert (await rate(client, answer, rating=1, reasons=["good_format"])).status_code == 200


async def test_reflection_learns_form_rules_but_never_silence(
    app_factory: AppFactory, model: Model
) -> None:
    app = await app_factory(memory_learn_enabled=True, chat_pinned_memory=False)
    owner = await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        chat = (await new_chat(client))["id"]
        model.help = [
            {"text": "Отвечать короче.", "scope": "all"},
            {"text": "Don't mention bugs in my code.", "scope": "code"},
            {"text": "Схемы ходов, не текст.", "scope": "galaxy"},
        ]
        await say(app, client, chat, "короче давай, и в шахматах лучше схемы")
        items = (await client.get(API)).json()["items"]
        assert sorted((p["text"], p["scope"], p["status"], p["source"]) for p in items) == [
            ("Отвечать короче.", "all", "active", "correction"),
            ("Схемы ходов, не текст.", "all", "active", "correction"),
        ]
        assert all(p["source_conversation_id"] == chat for p in items)
        # Said again: more evidence, not a duplicate.
        model.help = [{"text": "отвечать короче", "scope": "all"}]
        await say(app, client, chat, "ну правда короче")
        items = (await client.get(API)).json()["items"]
        assert len(items) == 2
        assert next(p for p in items if p["text"] == "Отвечать короче.")["evidence"] == 2

        # The hourly profile rewrite never writes help_style: it is rendered from the rules.
        await remember(client, title="Work", content="Writes Go.")
        model.blocks = {"about": "Go developer.", "help_style": "Long essays please."}
        await consolidate(
            app.state.db.sessionmaker, app.state.gateway, app.state.settings, owner.id
        )
        blocks = {b["key"]: b for b in (await client.get("/api/v1/profile")).json()["blocks"]}
        assert blocks["about"]["content"] == "Go developer."
        assert "Long essays" not in blocks["help_style"]["content"]
        assert "Отвечать короче." in blocks["help_style"]["content"]


async def test_the_weekly_digest_line_names_what_was_learned(app_factory: AppFactory) -> None:
    app = await app_factory()
    owner = await make_owner(app)
    now = datetime.now(UTC)
    async with app.state.db.sessionmaker() as db:
        db.add_all(
            [
                HelpPreference(
                    user_id=owner.id, text="Короче.", source="correction", status="active"
                ),
                HelpPreference(user_id=owner.id, text="Мой.", source="owner", status="active"),
                HelpPreference(
                    user_id=owner.id, text="Предложено.", source="feedback", status="proposed"
                ),
            ]
        )
        await db.commit()
    sm = app.state.db.sessionmaker
    text = await with_week_line(sm, owner.id, "Дайджест", now)
    assert text == "Дайджест\n\nЗа неделю я понял: Короче."
    assert await with_week_line(sm, owner.id, "Дайджест", now + timedelta(days=1)) == "Дайджест"
