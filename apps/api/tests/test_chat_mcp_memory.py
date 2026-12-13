"""Claude Code chat answers reach the chat's memory and day-planner tools over moloko's MCP
endpoint, bound to the answer's key: the same dispatcher (memory/chat_tools.py) with its
consent rules, memory_ops rows and undo. A fake claude-code service calls the endpoint while
the answer runs, as the CLI would."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.claude_code import client as cc_client
from app.memory import chat_tools
from app.models import User
from app.models.chat import Message
from app.models.memory import MemoryOp
from app.outreach import telegram_chat
from app.planner import chat_tools as planner_tools
from app.services import chat_github
from tests.conftest import (
    OWNER_PASSWORD,
    OWNER_USERNAME,
    AppFactory,
    RecordingQueue,
    csrf_headers,
    logged_in_client,
)
from tests.test_chat_github import ask, chat_with_claude_code, mcp
from tests.test_chat_memory_tools import patch_chat
from tests.test_claude_code import SIGNED_IN, _streamed

MEMORY = {"memory_search", "memory_remember", "memory_correct", "memory_forget"}
WRITES = MEMORY - {"memory_search"}
Script = Callable[[str], Awaitable[None]]


class Service:
    """The claude-code service: records each run; ``script(key)`` plays the CLI's tool calls."""

    def __init__(self) -> None:
        self.runs: list[dict[str, Any]] = []
        self.script: Script | None = None

    async def handler(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.path in ("/v1/status", "/v1/check", "/v1/logout"):
            return httpx2.Response(200, json=SIGNED_IN)
        body = json.loads(request.content)
        self.runs.append(body)
        if self.script is not None and body.get("mcp"):
            await self.script(body["mcp"]["key"])
        events = _streamed("Готово.")
        text = "".join(json.dumps(e) + "\n" for e in events)
        return httpx2.Response(200, text=text, headers={"content-type": "application/x-ndjson"})


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> Service:
    fake = Service()
    original = cc_client.ClaudeCodeClient.__init__

    def with_transport(self: Any, settings: Any, transport_: Any = None) -> None:
        original(self, settings, httpx2.MockTransport(fake.handler))

    monkeypatch.setattr(cc_client.ClaudeCodeClient, "__init__", with_transport)
    return fake


async def make_app(app_factory: AppFactory, tmp_path: Path, **settings: Any) -> FastAPI:
    from app.services.users import UserService

    app = await app_factory(
        claude_code_url="http://claude-code.test",
        claude_code_service_token="t",
        workspace_root=str(tmp_path / "ws"),
        chat_memory_tools=True,
        memory_learn_enabled=True,
        memory_reflect_every_messages=100,  # no reflection run in the way
        chat_auto_handoff=False,
        chat_recall_enabled=False,
        **settings,
    )
    async with app.state.db.sessionmaker() as db:
        await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    app.state.queue = RecordingQueue()
    return app


async def tool_names(app: FastAPI, key: str) -> set[str]:
    listed = (await mcp(app, key, "tools/list")).json()["result"]["tools"]
    return {t["name"] for t in listed}


async def call(app: FastAPI, key: str, name: str, **args: Any) -> dict[str, Any]:
    resp = await mcp(app, key, "tools/call", {"name": name, "arguments": args})
    return dict(resp.json())


async def ops(app: FastAPI) -> list[MemoryOp]:
    async with app.state.db.sessionmaker() as db:
        return list((await db.execute(select(MemoryOp))).scalars())


async def test_claude_code_saves_a_fact_over_mcp_and_the_owner_can_undo_it(
    app_factory: AppFactory, tmp_path: Path, service: Service
) -> None:
    app = await make_app(app_factory, tmp_path)
    seen: dict[str, Any] = {}

    async def cli(key: str) -> None:
        seen["names"] = await tool_names(app, key)
        seen["saved"] = await call(
            app,
            key,
            "memory_remember",
            title="Город",
            content="Живёт в Алматы",
            quote="я переехал в Алматы",
        )

    service.script = cli
    async with logged_in_client(app) as client:
        chat = await chat_with_claude_code(client)
        await ask(client, chat, "Кстати, я переехал в Алматы в ноябре, запомни")
        [run] = service.runs
        assert "memory_remember" in run["prompt"]
        assert MEMORY | set(planner_tools.NAMES) <= seen["names"]
        assert not any(n.startswith("github_") for n in seen["names"])  # GitHub not connected
        assert not seen["saved"]["result"]["isError"], seen["saved"]

        [row] = await ops(app)
        async with app.state.db.sessionmaker() as db:
            answer = await db.get(Message, row.message_id)
        assert answer is not None and answer.role == "assistant"
        assert str(answer.conversation_id) == chat == str(row.conversation_id)
        assert answer.memory_used is not None
        [op] = answer.memory_used["ops"]
        assert op["op"] == "remember"

        undone = await client.post(
            f"/api/v1/memories/{op['undo']}/undo", headers=await csrf_headers(client)
        )
        assert undone.status_code == 200, undone.text
        [row] = await ops(app)
        assert row.undone_at is not None


async def test_with_learning_off_the_answer_can_only_search(
    app_factory: AppFactory, tmp_path: Path, service: Service
) -> None:
    app = await make_app(app_factory, tmp_path)
    seen: dict[str, Any] = {}

    async def cli(key: str) -> None:
        seen["names"] = await tool_names(app, key)
        seen["write"] = await call(
            app, key, "memory_remember", title="Город", content="Алматы", quote="я переехал"
        )

    service.script = cli
    async with logged_in_client(app) as client:
        chat = await chat_with_claude_code(client)
        await patch_chat(client, chat, learn_memory=False)
        await ask(client, chat, "Я переехал в Алматы")
        assert "memory_search" in seen["names"] and not seen["names"] & WRITES
        assert seen["write"]["error"]["code"] == -32602
        assert await ops(app) == []


async def test_a_key_of_one_answer_cannot_touch_another_chat(
    app_factory: AppFactory, tmp_path: Path, service: Service
) -> None:
    app = await make_app(app_factory, tmp_path)
    keys: list[str] = []

    async def cli(key: str) -> None:
        keys.append(key)

    service.script = cli
    async with logged_in_client(app) as client:
        other = await chat_with_claude_code(client)
        await ask(client, other, "Я люблю зелёный чай по утрам")
        model = (await client.get(f"/api/v1/chats/{other}")).json()["model_config_id"]
        created = await client.post(
            "/api/v1/chats", json={"model_config_id": model}, headers=await csrf_headers(client)
        )
        await ask(client, created.json()["id"], "Привет, как дела?")
    key = keys[-1]
    # The owner's words in the other chat are not words of this one.
    stolen = await call(
        app, key, "memory_remember", title="Чай", content="Любит чай", quote="люблю зелёный чай"
    )
    assert stolen["result"]["isError"] and "not the owner's words" in str(stolen)
    # Only facts numbered in this answer's prompt (none here) can change.
    forget = await call(app, key, "memory_forget", fact=1, quote="Привет, как дела")
    assert forget["result"]["isError"]
    assert await ops(app) == []
    # A key the server did not sign opens nothing.
    forged = key.rsplit(".", 1)[0] + ".AAAA"
    assert (await mcp(app, forged, "tools/list")).status_code in (401, 403)
    # A GitHub-only key (no answer bound to it) has no memory tools.
    async with app.state.db.sessionmaker() as db:
        owner = (await db.execute(select(User.id))).scalar_one()
    plain = chat_github.mint_key(app.state.settings, owner)
    assert not (await tool_names(app, plain)) & MEMORY
    assert (await call(app, plain, "memory_search", query="чай"))["error"]["code"] == -32602


async def test_without_the_tools_the_prompt_says_nothing_can_be_saved(
    app_factory: AppFactory, tmp_path: Path, service: Service
) -> None:
    app = await make_app(app_factory, tmp_path, chat_mcp_url="")
    async with logged_in_client(app) as client:
        chat = await chat_with_claude_code(client)
        await ask(client, chat, "Запомни: я переехал в Алматы")
    [run] = service.runs
    assert run.get("mcp") is None
    assert chat_tools.INSTRUCTION_NONE in run["prompt"]
    assert "memory_remember" not in run["prompt"]


async def test_telegram_answers_by_claude_code_get_the_same_tools(
    app_factory: AppFactory, tmp_path: Path, service: Service
) -> None:
    app = await make_app(app_factory, tmp_path)
    saved: list[dict[str, Any]] = []

    async def cli(key: str) -> None:
        saved.append(
            await call(
                app,
                key,
                "memory_remember",
                title="Спорт",
                content="Бегает",
                quote="бегаю каждое утро",
            )
        )

    service.script = cli
    async with logged_in_client(app) as client:
        await chat_with_claude_code(client)  # Claude Code is the only model
    async with app.state.db.sessionmaker() as db:
        owner = (await db.execute(select(User.id))).scalar_one()
    reply = await telegram_chat.answer_from_telegram(
        app.state.db.sessionmaker,
        app.state.gateway,
        app.state.settings,
        app.state.chat_streams,
        owner,
        "Теперь я бегаю каждое утро",
    )
    assert reply == "Готово."
    assert saved and not saved[0]["result"]["isError"], saved
    [row] = await ops(app)
    async with app.state.db.sessionmaker() as db:
        answer = await db.get(Message, row.message_id)
    assert answer is not None and answer.role == "assistant"
    assert answer.memory_used is not None
    assert [o["op"] for o in answer.memory_used["ops"]] == ["remember"]
