"""The owner sends photos into the chats with agents: they land in the task's inbox/ and reach
the agent's model as images — from the chat (a task, [[agents]], a hand-off), with a note to a
working task and with a reply — for moloko's own loop, the Orchestrator and its parts, Claude
Code and Codex. Only paths are stored; the bytes are read for the request."""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.models.agent import AgentRun
from app.providers import mock_provider
from app.providers.base import ChatMessage, ChatRequest, ChatResult
from tests.conftest import AppFactory, csrf_headers, drain, logged_in_client, make_settings
from tests.conftest import run_agent as start_agent
from tests.test_chat_api import new_chat
from tests.test_chat_attachments import png, upload
from tests.test_chat_attachments import send as send_with_files
from tests.test_tools_engine import task_of, tool_app, ws_file  # noqa: F401 — fixture
from tests.tools_helpers import tool_agent

RED = png(4, 3, (200, 30, 30))
BLUE = png(5, 2, (30, 30, 200))


def pictures(req: ChatRequest) -> list[bytes]:
    return [base64.b64decode(i.data_b64) for m in req.messages for i in m.images]


async def chat_file(client: httpx.AsyncClient, data: bytes = RED, name: str = "photo.png") -> Any:
    chat = await new_chat(client)
    resp = await upload(client, chat["id"], name, data, "image/png")
    assert resp.status_code == 201, resp.text
    return chat, resp.json()


async def task_file(client: httpx.AsyncClient, task_id: str, name: str, data: bytes) -> str:
    resp = await client.post(
        f"/api/v1/tasks/{task_id}/files",
        files={"file": (name, data, "image/png")},
        headers=await csrf_headers(client),
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["path"])


def recorder(seen: list[ChatRequest], text: str = "Done.") -> Any:
    def model(req: ChatRequest) -> ChatResult:
        seen.append(req)
        return ChatResult(text=text)

    return model


async def test_a_photo_from_the_chat_goes_with_the_task_to_the_agents_model(
    tool_app: FastAPI,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[ChatRequest] = []
    monkeypatch.setattr(mock_provider, "_handlers", [recorder(seen)])
    async with logged_in_client(tool_app) as client:
        agent = await tool_agent(client, tools=["fs_read"])
        _, photo = await chat_file(client)
        resp = await client.post(
            "/api/v1/tasks",
            json={"title": "Фото", "agent_id": agent["id"], "attachment_ids": [photo["id"]]},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 201, resp.text
        task_id = resp.json()["id"]
        await drain(tool_app, tool_app.state.queue)
    task = await task_of(tool_app, task_id)
    assert task.status == "completed"
    assert task.extra["files"] == task.extra["pictures"] == ["inbox/photo.png"]
    [copy] = ws_file(tool_app, "inbox/photo.png")
    assert copy.read_bytes() == RED
    [first] = seen
    assert pictures(first) == [RED]
    assert "inbox/photo.png" in first.messages[0].content  # the prompt names the file too
    async with tool_app.state.db.sessionmaker() as db:
        run = await db.get(AgentRun, task.run_id)
        assert run is not None
    # the saved conversation keeps the path, never the picture
    assert run.state["messages"][0]["pictures"] == ["inbox/photo.png"]
    assert base64.b64encode(RED).decode() not in json.dumps(run.state)


async def test_a_note_and_a_reply_with_photos_reach_the_agent_and_stay_in_its_conversation(
    tool_app: FastAPI,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[ChatRequest] = []
    monkeypatch.setattr(mock_provider, "_handlers", [recorder(seen)])
    async with logged_in_client(tool_app) as client:
        headers = await csrf_headers(client)
        agent = await tool_agent(client, tools=["fs_read"])
        await start_agent(client, agent["id"], "One")
        second = (await start_agent(client, agent["id"], "Two")).json()["task"]["id"]
        # waiting in line: the note and its picture are read before its first step
        red = await task_file(client, second, "red.png", RED)
        resp = await client.post(
            f"/api/v1/tasks/{second}/message",
            json={"text": f"Вот фото: {red}", "pictures": [red]},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        await drain(tool_app, tool_app.state.queue)
        [first_step] = [r for r in seen if re.search(r"^# Task: Two", r.messages[0].content, re.M)]
        assert pictures(first_step) == [RED]

        # the task is done; a reply with another photo continues it in the same folder
        blue = await task_file(client, second, "blue.png", BLUE)
        assert blue == "inbox/blue.png"
        resp = await client.post(
            f"/api/v1/tasks/{second}/continue",
            json={"instruction": f"Теперь это: {blue}", "pictures": [blue]},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        seen.clear()
        await drain(tool_app, tool_app.state.queue)
    [reply_step] = seen
    # the earlier picture is still in the conversation, the reply's comes with the reply
    assert pictures(reply_step) == [RED, BLUE]
    assert pictures(ChatRequest(model="m", messages=reply_step.messages[-1:])) == [BLUE]


async def test_only_pictures_in_the_tasks_inbox_go_as_images(
    tool_app: FastAPI,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(mock_provider, "_handlers", [recorder([])])
    async with logged_in_client(tool_app) as client:
        headers = await csrf_headers(client)
        agent = await tool_agent(client, tools=["fs_read"])
        await start_agent(client, agent["id"], "One")
        task_id = (await start_agent(client, agent["id"], "Two")).json()["task"]["id"]
        resp = await client.post(
            f"/api/v1/tasks/{task_id}/files",
            files={"file": ("notes.txt", b"hello", "text/plain")},
            headers=headers,
        )
        assert resp.status_code == 201
        for bad in ("inbox/notes.txt", "inbox/missing.png", "../../etc/passwd", "photo.png"):
            resp = await client.post(
                f"/api/v1/tasks/{task_id}/message",
                json={"text": "look", "pictures": [bad]},
                headers=headers,
            )
            assert (resp.status_code, resp.json()["error"]["code"]) == (422, "not_a_picture"), bad
    assert "pending_inbox" not in (await task_of(tool_app, task_id)).extra


async def test_handing_a_chat_message_with_a_photo_to_the_agents_takes_the_photo_along(
    tool_app: FastAPI,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.orchestrator.mock_script import scripted
    from app.orchestrator.prompts import PROTOCOL_PLAN

    seen: list[ChatRequest] = []

    def plan_with_pictures(req: ChatRequest) -> ChatResult | None:
        seen.append(req)
        result = scripted(req)
        if result is None or PROTOCOL_PLAN not in (req.system or ""):
            return result
        # the Orchestrator gives the part the picture it needs
        plan = json.loads(result.text)
        for part in plan["subtasks"]:
            part["pictures"] = ["inbox/photo.png", "../outside.png"]
        return ChatResult(text=json.dumps(plan), model=req.model)

    monkeypatch.setattr(mock_provider, "_handlers", [plan_with_pictures])
    async with logged_in_client(tool_app) as client:
        await tool_agent(client, tools=["fs_read"])  # a model for the Orchestrator
        chat, photo = await chat_file(client)
        resp = await client.post(
            f"/api/v1/chats/{chat['id']}/handoff",
            json={"content": "Опиши фото [[mock:plan:1]]", "attachment_ids": [photo["id"]]},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200, resp.text
        task_id = resp.json()["task"]["id"]
        messages = (await client.get(f"/api/v1/chats/{chat['id']}/messages")).json()["items"]
        # the chat shows the photo with the message it was sent with
        assert [a["id"] for a in messages[0]["attachments"]] == [photo["id"]]
        await drain(tool_app, tool_app.state.queue)
    task = await task_of(tool_app, task_id)
    assert task.extra["pictures"] == ["inbox/photo.png"]
    [plan] = [r for r in seen if PROTOCOL_PLAN in (r.system or "")]
    assert pictures(plan) == [RED] and "inbox/photo.png" in (plan.system or "")
    [part] = [
        r for r in seen if r.messages and re.search(r"^# Task: Part", r.messages[0].content, re.M)
    ]
    assert pictures(part) == [RED]


async def test_work_the_chat_hands_to_the_agents_by_itself_keeps_its_photo(
    tool_app: FastAPI,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.chat_handoff import HANDOFF_MARKER

    seen: list[ChatRequest] = []

    def model(req: ChatRequest) -> ChatResult:
        seen.append(req)
        if req.system and HANDOFF_MARKER in req.system:  # the chat: this is work
            return ChatResult(text=HANDOFF_MARKER, model=req.model)
        return ChatResult(text="Готово.", model=req.model)

    monkeypatch.setattr(mock_provider, "_handlers", [model])
    async with logged_in_client(tool_app) as client:
        await tool_agent(client, tools=["fs_read"])
        chat, photo = await chat_file(client)
        status, events = await send_with_files(
            client, chat["id"], "Сверстай как на фото", [photo["id"]]
        )
        assert status == 200, events
        assert events[-1][0] == "message.handed_off", events[-1]
        task_id = events[-1][1]["task_id"]
        await drain(tool_app, tool_app.state.queue)
    assert (await task_of(tool_app, task_id)).extra["pictures"] == ["inbox/photo.png"]
    assert any(
        pictures(r) == [RED] for r in seen if re.search(r"^# Task", r.messages[0].content, re.M)
    )


async def test_start_over_keeps_the_photos_in_its_fresh_folder(
    tool_app: FastAPI,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[ChatRequest] = []
    monkeypatch.setattr(mock_provider, "_handlers", [recorder(seen)])
    async with logged_in_client(tool_app) as client:
        headers = await csrf_headers(client)
        agent = await tool_agent(client, tools=["fs_read"])
        _, photo = await chat_file(client)
        task_id = (
            await client.post(
                "/api/v1/tasks",
                json={"title": "Фото", "agent_id": agent["id"], "attachment_ids": [photo["id"]]},
                headers=headers,
            )
        ).json()["id"]
        assert (await client.post(f"/api/v1/tasks/{task_id}/cancel", headers=headers)).is_success
        again = await client.post(f"/api/v1/tasks/{task_id}/retry", headers=headers)
        assert again.status_code == 200, again.text
        await drain(tool_app, tool_app.state.queue)
    copies = ws_file(tool_app, "inbox/photo.png")
    assert len(copies) == 2 and len({c.parent.parent for c in copies}) == 2
    assert [pictures(r) for r in seen] == [[RED]]


async def test_a_request_carries_the_newest_pictures_within_its_limits(tmp_path: Path) -> None:
    from app.services.task_pictures import refs, with_pictures

    (tmp_path / "inbox").mkdir()
    (tmp_path / "inbox" / "a.png").write_bytes(RED)
    (tmp_path / "inbox" / "b.png").write_bytes(BLUE)
    (tmp_path / "outside.png").write_bytes(RED)
    (tmp_path / "inbox" / "link.png").symlink_to(tmp_path / "outside.png")
    messages = [
        ChatMessage(role="user", content="1", images=refs(["inbox/a.png", "inbox/gone.png"])),
        ChatMessage(role="assistant", content="ok"),
        ChatMessage(role="user", content="2", images=refs(["inbox/link.png", "inbox/b.png"])),
    ]
    out = await with_pictures(make_settings(), tmp_path, messages)
    assert [[base64.b64decode(i.data_b64) for i in m.images] for m in out] == [[RED], [], [BLUE]]
    # one picture per request: the newest
    one = await with_pictures(make_settings(chat_images_per_request=1), tmp_path, messages)
    assert [len(m.images) for m in one] == [0, 0, 1]
    assert one[2].images[0].ref == "inbox/b.png"
    # a big picture goes as a smaller JPEG copy
    (tmp_path / "inbox" / "big.png").write_bytes(png(3000, 10))
    [msg] = await with_pictures(
        make_settings(), tmp_path, [ChatMessage(role="user", images=refs(["inbox/big.png"]))]
    )
    [big] = msg.images
    assert big.media_type == "image/jpeg" and big.ref == "inbox/big.png"


def test_a_plan_part_keeps_only_pictures_named_in_the_inbox() -> None:
    from app.orchestrator.plan import SubtaskSpec

    spec = SubtaskSpec(
        key="a",
        title="A",
        pictures=["inbox/a.png", "inbox/a.png", "/etc/passwd", "inbox/x/y.png", "photo.png"],
    )
    assert spec.pictures == ["inbox/a.png"]


# --- Claude Code and Codex ------------------------------------------------------------------


async def test_claude_code_gets_the_photos_in_the_first_turn_and_with_a_note(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.test_claude_code import SIGNED_IN, TURN, _agent, _app, _fake_service

    runs: list[dict[str, Any]] = []
    app = await _app(app_factory, tmp_path, monkeypatch, _fake_service(runs, [TURN], SIGNED_IN))
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        agent = await _agent(client)
        _, photo = await chat_file(client)
        task_id = (
            await client.post(
                "/api/v1/tasks",
                json={"title": "Макет", "agent_id": agent["id"], "attachment_ids": [photo["id"]]},
                headers=headers,
            )
        ).json()["id"]
        blue = await task_file(client, task_id, "blue.png", BLUE)
        resp = await client.post(
            f"/api/v1/tasks/{task_id}/message",
            json={"text": f"И это: {blue}", "pictures": [blue]},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        await drain(app, app.state.queue)
    first, note = runs
    assert [base64.b64decode(i["data"]) for i in first["images"]] == [RED]
    assert note["session_id"] == "ses-1" and "И это" in note["prompt"]
    assert [base64.b64decode(i["data"]) for i in note["images"]] == [BLUE]
    assert all(i["media_type"] == "image/png" for i in [*first["images"], *note["images"]])


async def test_codex_gets_the_photos_and_a_note_with_one_waits_for_the_next_turn(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.test_codex import TURN, _codex_agent, _codex_app, _fake_service

    runs: list[dict[str, Any]] = []
    app = await _codex_app(app_factory, tmp_path, monkeypatch, _fake_service(runs, [TURN]))
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        agent = await _codex_agent(client)
        task_id = (await start_agent(client, agent["id"], "Почини вёрстку")).json()["task"]["id"]
        red = await task_file(client, task_id, "screen.png", RED)
        resp = await client.post(
            f"/api/v1/tasks/{task_id}/message",
            json={"text": f"Скриншот: {red}", "pictures": [red]},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        await drain(app, app.state.queue)
    first, note = runs
    assert "images" not in first
    assert note["thread_id"] == "th-9" and re.search(r"Скриншот: inbox/screen\.png", note["prompt"])
    assert [base64.b64decode(i["data"]) for i in note["images"]] == [RED]
