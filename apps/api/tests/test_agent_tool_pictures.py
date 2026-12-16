"""Agents see pictures their tools show them (a screenshot, ``view_image`` on a file in the
workspace): each adapter sends them as images, a text-only model is told it cannot see them,
image tokens count toward the money, and the owner sees workspace pictures through the
authenticated raw route with safe headers."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.models.usage import UsageRecord
from app.providers import anthropic_provider, openai_provider
from app.providers.base import (
    ChatMessage,
    ChatRequest,
    ImagePart,
    ToolCall,
    image_tokens,
    worst_case_usage,
)
from app.providers.openai_provider import OpenAIProvider
from tests.conftest import drain, logged_in_client, make_settings, run_agent
from tests.test_agent_pictures import task_file
from tests.test_chat_attachments import png
from tests.test_provider_adapters import mock_client, openai_completion
from tests.test_tools_engine import task_of, tool_app  # noqa: F401 — fixture
from tests.tools_helpers import scripted, tool_agent, tool_calls

CHART = png(300, 250, (30, 120, 30))
B64 = base64.b64encode(CHART).decode()


def after_tools() -> ChatRequest:
    """Two tool calls in one turn, the first showed a picture."""
    return ChatRequest(
        model="m",
        messages=(
            ChatMessage(role="user", content="Look at the site"),
            ChatMessage(
                role="assistant",
                tool_calls=(
                    ToolCall("c1", "browser_screenshot", {}),
                    ToolCall("c2", "fs_read", {}),
                ),
            ),
            ChatMessage(
                role="tool",
                tool_call_id="c1",
                content="Screenshot saved",
                images=(ImagePart("image/png", B64),),
            ),
            ChatMessage(role="tool", tool_call_id="c2", content="text"),
        ),
    )


def test_a_picture_a_tool_showed_goes_as_an_image_to_each_provider() -> None:
    # Anthropic: the image sits inside that tool's result, both results in one user turn.
    [_, _, turn] = anthropic_provider._messages(after_tools())
    first, second = turn["content"]
    assert first["type"] == "tool_result" and first["tool_use_id"] == "c1"
    assert [b["type"] for b in first["content"]] == ["text", "image"]
    assert first["content"][1]["source"]["data"] == B64
    assert second["content"] == "text"
    # OpenAI: tool messages take text only — the results stay together, the picture follows.
    out = openai_provider._messages(after_tools())
    assert [m["role"] for m in out] == ["user", "assistant", "tool", "tool", "user"]
    image = out[-1]["content"][1]
    assert image["image_url"]["url"] == f"data:image/png;base64,{B64}"


async def test_a_text_only_model_is_told_it_cannot_see_the_tools_picture() -> None:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if any(isinstance(m["content"], list) for m in body["messages"]):
            return httpx2.Response(400, json={"error": {"message": "content must be a string"}})
        return httpx2.Response(200, json=openai_completion(content="I cannot see it."))

    provider = OpenAIProvider("sk-test", http_client=mock_client(handler))
    result = await provider.complete(after_tools())
    await provider.aclose()
    assert result.text == "I cannot see it."
    assert len(bodies) == 2
    tool = next(m for m in bodies[1]["messages"] if m.get("tool_call_id") == "c1")
    assert "cannot see pictures" in tool["content"]
    assert [m["role"] for m in bodies[1]["messages"]] == ["user", "assistant", "tool", "tool"]


def test_the_worst_case_of_a_call_counts_its_pictures() -> None:
    plain = ChatRequest(model="m", messages=(ChatMessage(role="user", content="hi"),))
    shown = ChatRequest(
        model="m",
        messages=(ChatMessage(role="user", content="hi", images=(ImagePart("image/png", B64),)),),
    )
    assert image_tokens(ImagePart("image/png", B64)) == 100  # 300x250 / 750
    assert (worst_case_usage(shown).input_tokens or 0) - (
        worst_case_usage(plain).input_tokens or 0
    ) == 100


async def test_only_the_latest_tool_pictures_go_with_each_step(tmp_path: Path) -> None:
    from app.services.task_pictures import refs, with_pictures

    (tmp_path / "shots").mkdir()
    for name in ("a", "b", "c"):
        (tmp_path / "shots" / f"{name}.png").write_bytes(CHART)
    messages = [
        ChatMessage(role="tool", content=name, images=refs([f"shots/{name}.png"]))
        for name in ("a", "b", "c")
    ]
    out = await with_pictures(make_settings(agent_tool_images=2), tmp_path, messages)
    assert [len(m.images) for m in out] == [0, 1, 1]


async def test_an_agent_looks_at_a_picture_in_its_folder_and_pays_for_it(
    tool_app: FastAPI,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = json.dumps(
        [["view_image", {"path": "inbox/chart.png"}], ["view_image", {"path": "inbox/fake.png"}]]
    )
    async with logged_in_client(tool_app) as client:
        agent = await tool_agent(client, tools=["fs_read"])  # view_image needs no listing
        resp = await run_agent(client, agent["id"], f"[[mock:tools]]{script}[[/mock:tools]]")
        task_id = resp.json()["task"]["id"]
        await task_file(client, task_id, "chart.png", CHART)
        # an HTML page named .png: not a picture, whatever its name says
        await task_file(client, task_id, "fake.png", b"<html><script>x()</script></html>")
        await drain(tool_app, tool_app.state.queue)
        result = (await client.get(f"/api/v1/tasks/{task_id}")).json()["task"]["result"]
    assert (await task_of(tool_app, task_id)).status == "completed"
    calls = await tool_calls(tool_app, task_id)
    assert [(c.tool_name, c.status) for c in calls] == [
        ("view_image", "succeeded"),
        ("view_image", "failed"),
    ]
    assert "Not a picture" in (calls[1].result or "")
    # the offline mock saw exactly the real picture, and billed it like a vision model
    assert result.endswith("[saw 1 pictures: image/png 300x250]")
    async with tool_app.state.db.sessionmaker() as db:
        rows = (
            await db.execute(
                select(UsageRecord.input_tokens).where(UsageRecord.cost_basis != "estimate")
            )
        ).scalars()
        assert max(rows) >= 100


async def test_the_screenshot_reaches_the_agents_next_step(
    tool_app: FastAPI,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests import test_browser

    seen: list[ChatRequest] = []
    script = scripted(("browser_screenshot", {"url": "https://example.org/"}), "Seen.")

    def capture(req: ChatRequest) -> Any:
        seen.append(req)
        return script(req)

    monkeypatch.setattr(test_browser, "scripted", lambda *steps: capture)
    _, detail, call = await test_browser._browse_task(
        tool_app, monkeypatch, tmp_path, "<html><title>x</title></html>"
    )
    assert detail["task"]["status"] == "completed" and call.status == "succeeded"
    [tool] = [m for m in seen[-1].messages if m.role == "tool"]
    [image] = tool.images
    assert image.media_type == "image/png" and image.ref.startswith("screenshots/example.org-")
    assert base64.b64decode(image.data_b64) == test_browser.PNG


async def test_workspace_pictures_are_served_safely_and_only_to_the_owner(
    tool_app: FastAPI,  # noqa: F811
) -> None:
    webp = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 24
    async with logged_in_client(tool_app) as client:
        agent = await tool_agent(client, tools=["fs_read"])
        task_id = (await run_agent(client, agent["id"], "x")).json()["task"]["id"]
        for name, data in (
            ("a.webp", webp),
            ("b.png", b"<html><script>x()</script></html>"),
            ("c.svg", b"<svg onload='x()'/>"),
            ("d.gif", CHART),  # a PNG named .gif
        ):
            await task_file(client, task_id, name, data)
        ws = (await client.get(f"/api/v1/tasks/{task_id}/workspace")).json()
        url = f"/api/v1/workspaces/{ws['id']}/raw"
        ok = await client.get(url, params={"path": "inbox/a.webp"})
        assert ok.status_code == 200 and ok.content == webp
        assert ok.headers["content-type"] == "image/webp"
        assert ok.headers["x-content-type-options"] == "nosniff"
        assert ok.headers["content-disposition"].startswith("inline")
        for bad in ("inbox/b.png", "inbox/c.svg", "inbox/d.gif", "../../etc/passwd"):
            resp = await client.get(url, params={"path": bad})
            assert resp.status_code == 422, bad
        client.cookies.clear()
        assert (await client.get(url, params={"path": "inbox/a.webp"})).status_code == 401
