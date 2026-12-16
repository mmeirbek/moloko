"""Artifacts: agents and the chat make pages for the owner; every version is kept; the owner
archives and restores them; the served document is locked down (CSP sandbox, no network) and
only the signed-in owner reaches their own artifacts."""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.events import bus
from app.models import AgentEvent, User
from app.models.artifact import ArtifactVersion
from app.providers import mock_provider
from app.providers.base import ChatRequest, ChatResult
from app.services.agent_github import TaskKey, mcp_names
from app.services.artifacts import ArtifactService, ArtifactTooLarge, Origin
from app.services.users import UserService
from app.tools.base import ToolCategory
from app.tools.builtin.artifacts import NAMES
from app.tools.policy import ALWAYS_ALLOWED
from app.tools.registry import BUILTIN
from tests.conftest import (
    OWNER_PASSWORD,
    OWNER_USERNAME,
    AppFactory,
    RecordingQueue,
    add_mock_model,
    csrf_headers,
    drain,
    logged_in_client,
    make_client,
    run_agent,
)
from tests.test_chat_api import new_chat
from tests.test_chat_memory_tools import TOOLS, Model, calls, say, tool_results
from tests.tools_helpers import approvals, audit_actions, scripted, tool_agent, tool_calls

PAGE = "<!doctype html><h1>Расходы</h1><script>document.title='x'</script>"
API = "/api/v1/artifacts"


@pytest.fixture
async def tool_app(app_factory: AppFactory, tmp_path: Path) -> FastAPI:
    app = await app_factory(workspace_root=str(tmp_path / "ws"), artifact_max_bytes=2000)
    async with app.state.db.sessionmaker() as db:
        await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    app.state.queue = RecordingQueue()
    return app


def test_artifact_tools_are_writes_without_approval_and_reads() -> None:
    assert {n: BUILTIN[n].category for n in NAMES} == {
        "artifact_create": ToolCategory.WRITE,
        "artifact_update": ToolCategory.WRITE,
        "artifact_read": ToolCategory.READ,
        "artifact_list": ToolCategory.READ,
    }
    assert {n for n in NAMES if BUILTIN[n].no_approval} == {"artifact_create", "artifact_update"}
    assert set(NAMES) <= set(ALWAYS_ALLOWED)


def test_a_cli_tasks_mcp_offers_the_artifact_tools() -> None:
    from app.services.agent_github import Running

    grant = Running(TaskKey(uuid.uuid4(), uuid.uuid4(), uuid.uuid4()), agent=None)  # type: ignore[arg-type]
    assert set(NAMES) <= mcp_names(grant)


async def test_a_supervised_agent_makes_and_changes_a_page_without_approval(
    tool_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[ChatRequest] = []
    state: dict[str, Any] = {}

    def handler(req: ChatRequest) -> ChatResult | None:
        seen.append(req)
        turn = sum(1 for m in req.messages if m.role == "assistant")
        if turn == 0:
            return scripted(
                ("artifact_create", {"title": "Расходы", "kind": "html", "content": PAGE})
            )(req)
        if turn == 1:
            found = re.search(r"Created artifact ([0-9a-f-]{36})", req.messages[-1].content)
            assert found is not None
            state["id"] = found.group(1)
            args = {
                "artifact_id": state["id"],
                "content": PAGE.replace("h1", "h2"),
                "note": "синий",
            }
            return scripted(("artifact_update", args))(req)
        if turn == 2:
            return scripted(("artifact_read", {"artifact_id": state["id"], "version": 1}))(req)
        return ChatResult(text="Готово")

    monkeypatch.setattr(mock_provider, "_handlers", [handler])
    async with logged_in_client(tool_app) as client:
        # Supervised, and with no artifact tool in its list: they are always allowed.
        agent = await tool_agent(client, autonomy="supervised", tools=[])
        task_id = (await run_agent(client, agent["id"], "Сделай страницу")).json()["task"]["id"]
        await drain(tool_app, tool_app.state.queue)
        task = (await client.get(f"/api/v1/tasks/{task_id}")).json()["task"]
        listed = (await client.get(API, params={"task_id": task_id})).json()
    assert task["status"] == "completed", task
    assert [(c.tool_name, c.status) for c in await tool_calls(tool_app, task_id)] == [
        ("artifact_create", "succeeded"),
        ("artifact_update", "succeeded"),
        ("artifact_read", "succeeded"),
    ]
    assert not await approvals(tool_app, task_id)
    [artifact] = listed
    assert artifact["id"] == state["id"] and artifact["version"] == 2
    assert [(v["version"], v["note"], v["task_id"]) for v in artifact["versions"]] == [
        (1, "", task_id),
        (2, "синий", task_id),
    ]
    # The old version read back: fenced as untrusted data, unchanged.
    read = [m.content for m in seen[-1].messages if m.role == "tool"][-1]
    assert 'trust="untrusted"' in read and "<h1>Расходы</h1>" in read and 'version="1"' in read
    # Audited and evented (the UI updates live).
    assert [a.action for a in await audit_actions(tool_app, "artifact.")] == [
        "artifact.created",
        "artifact.updated",
    ]
    async with tool_app.state.db.sessionmaker() as db:
        types = (
            await db.execute(select(AgentEvent.type).where(AgentEvent.type.like("artifact.%")))
        ).scalars()
        assert sorted(types) == ["artifact.created", "artifact.updated"]


async def test_the_owner_can_still_block_artifacts_for_an_agent(
    tool_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    create = ("artifact_create", {"title": "x", "kind": "markdown", "content": "# x"})
    monkeypatch.setattr(mock_provider, "_handlers", [scripted(create, "ok")])
    async with logged_in_client(tool_app) as client:
        agent = await tool_agent(client, tools=[], tool_overrides={"artifact_create": "deny"})
        task_id = (await run_agent(client, agent["id"], "x")).json()["task"]["id"]
        await drain(tool_app, tool_app.state.queue)
        assert (await client.get(API)).json() == []
    [call] = await tool_calls(tool_app, task_id)
    assert call.status == "denied"


async def test_a_page_over_the_size_limit_is_refused(
    tool_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    big = ("artifact_create", {"title": "big", "kind": "html", "content": "x" * 2001})
    monkeypatch.setattr(mock_provider, "_handlers", [scripted(big, "ok")])
    async with logged_in_client(tool_app) as client:
        agent = await tool_agent(client, tools=[])
        task_id = (await run_agent(client, agent["id"], "big")).json()["task"]["id"]
        await drain(tool_app, tool_app.state.queue)
        assert (await client.get(API)).json() == []
    [call] = await tool_calls(tool_app, task_id)
    assert call.status == "failed" and "ARTIFACT_MAX_BYTES" in (call.result or "")
    async with tool_app.state.db.sessionmaker() as db:
        owner = (await db.execute(select(User))).scalar_one()
        service = ArtifactService(db, tool_app.state.settings)
        made = await service.create(owner.id, "ok", "html", "x" * 2000, Origin())
        with pytest.raises(ArtifactTooLarge):
            await service.update(owner.id, made.id, "x" * 2001, "", Origin())


async def _made(app: FastAPI, user_id: uuid.UUID, kind: str = "html", content: str = PAGE) -> str:
    async with app.state.db.sessionmaker() as db:
        service = ArtifactService(db, app.state.settings)
        artifact = await service.create(user_id, "Страница", kind, content, Origin())
        await bus.commit(db)
        return str(artifact.id)


async def test_the_served_page_is_sandboxed_and_only_for_its_signed_in_owner(
    tool_app: FastAPI,
) -> None:
    async with tool_app.state.db.sessionmaker() as db:
        owner = (await db.execute(select(User))).scalar_one()
        other = User(username="other", password_hash="x")
        db.add(other)
        await db.commit()
    mine = await _made(tool_app, owner.id)
    svg = await _made(tool_app, owner.id, "svg", '<svg xmlns="http://www.w3.org/2000/svg"/>')
    theirs = await _made(tool_app, other.id)
    async with make_client(tool_app) as anonymous:
        assert (await anonymous.get(f"{API}/{mine}/versions/1/view")).status_code == 401
    async with logged_in_client(tool_app) as client:
        page = await client.get(f"{API}/{mine}/versions/1/view")
        drawing = await client.get(f"{API}/{svg}/versions/1/view")
        for path in ("", "/versions/1", "/versions/1/view"):
            assert (await client.get(f"{API}/{theirs}{path}")).status_code == 404
        archive = await client.post(f"{API}/{theirs}/archive", headers=await csrf_headers(client))
        assert archive.status_code == 404
        assert [a["id"] for a in (await client.get(API)).json()] == [svg, mine]
    assert page.status_code == 200 and page.text == PAGE
    assert page.headers["content-type"].startswith("text/html")
    csp = {d.split()[0]: d.split()[1:] for d in page.headers["content-security-policy"].split("; ")}
    assert csp["sandbox"] == ["allow-scripts"]  # an opaque origin even when opened directly
    assert csp["default-src"] == ["'none'"] and csp["connect-src"] == ["'none'"]
    assert csp["frame-ancestors"] == ["'self'"] and csp["form-action"] == ["'none'"]
    assert page.headers["x-content-type-options"] == "nosniff"
    assert drawing.headers["content-type"].startswith("text/html") and "<svg" in drawing.text


async def test_archive_and_restore(tool_app: FastAPI) -> None:
    async with tool_app.state.db.sessionmaker() as db:
        owner = (await db.execute(select(User))).scalar_one()
    made = await _made(tool_app, owner.id)
    async with logged_in_client(tool_app) as client:
        headers = await csrf_headers(client)
        archived = (await client.post(f"{API}/{made}/archive", headers=headers)).json()
        assert archived["archived_at"] is not None
        assert (await client.get(API)).json() == []
        assert [a["id"] for a in (await client.get(API, params={"archived": True})).json()] == [
            made
        ]
        async with tool_app.state.db.sessionmaker() as db:
            service = ArtifactService(db, tool_app.state.settings)
            with pytest.raises(Exception, match="archived"):
                await service.update(owner.id, uuid.UUID(made), PAGE, "", Origin())
        restored = (await client.post(f"{API}/{made}/restore", headers=headers)).json()
        assert restored["archived_at"] is None
        assert [a["id"] for a in (await client.get(API)).json()] == [made]
    assert [a.action for a in await audit_actions(tool_app, "artifact.")] == [
        "artifact.created",
        "artifact.archived",
        "artifact.restored",
    ]


async def test_the_chat_makes_a_page_under_its_answer(
    app_factory: AppFactory, model: Model
) -> None:
    app = await app_factory(**TOOLS)
    async with app.state.db.sessionmaker() as db:
        await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    create = ("artifact_create", {"title": "График", "kind": "svg", "content": "<svg></svg>"})
    model.script = lambda req: calls(create) if req.messages[-1].role == "user" else None
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        chat = (await new_chat(client))["id"]
        await say(app, client, chat, "нарисуй график")
        assert "artifact_create" in {t.name for t in model.chat[0].tools}
        [result] = tool_results(model.chat[-1])
        assert result.startswith("Created artifact")
        [artifact] = (await client.get(API, params={"conversation_id": chat})).json()
        messages = (await client.get(f"/api/v1/chats/{chat}/messages")).json()["items"]
    answer = next(m for m in messages if m["role"] == "assistant")
    assert artifact["versions"][0]["message_id"] == answer["id"]
    async with app.state.db.sessionmaker() as db:
        row = (await db.execute(select(ArtifactVersion))).scalar_one()
        assert row.conversation_id == uuid.UUID(chat)


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> Model:
    m = Model()
    monkeypatch.setattr(mock_provider, "_handlers", [m])
    return m
