"""An agent made from a built-in template is offered the template's newer tools and
instructions: GET/POST /agents/{id}/template-update and POST .../template-update/decline."""

from __future__ import annotations

import dataclasses
import uuid
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.agents.templates import BY_KEY
from app.models import AgentEvent, AuditLog, User
from tests.conftest import (
    RecordingQueue,
    add_mock_model,
    create_agent,
    csrf_headers,
    logged_in_client,
    make_client,
)

RESEARCHER = BY_KEY["researcher"]
NEW_PROMPT = "You are an even more careful researcher."


def url(agent_id: str, suffix: str = "") -> str:
    return f"/api/v1/agents/{agent_id}/template-update{suffix}"


async def from_template(client: httpx.AsyncClient, key: str = "researcher") -> dict[str, Any]:
    resp = await client.post(
        "/api/v1/agents/from-template",
        json={"template": key},
        headers=await csrf_headers(client),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def post(client: httpx.AsyncClient, path: str, version: str) -> httpx.Response:
    return await client.post(path, json={"version": version}, headers=await csrf_headers(client))


def ship_new_researcher(monkeypatch: pytest.MonkeyPatch) -> None:
    """moloko ships a researcher with a new prompt, one tool fewer and one tool more."""
    tools = (*(t for t in RESEARCHER.allowed_tools if t != "fs_write"), "skill_read")
    newer = dataclasses.replace(RESEARCHER, system_prompt=NEW_PROMPT, allowed_tools=tools)
    monkeypatch.setitem(BY_KEY, "researcher", newer)


async def rows(app: FastAPI, model: Any, **where: Any) -> list[Any]:
    async with app.state.db.sessionmaker() as s:
        query = select(model).filter_by(**where)
        return list((await s.execute(query)).scalars())


async def test_a_fresh_agent_has_nothing_to_update(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        agent = await from_template(client)
        assert agent["template_key"] == "researcher"
        diff = (await client.get(url(agent["id"]) + "?locale=en")).json()
        assert diff["available"] is False and diff["template_name"] == "Researcher"
        assert diff["tools_added"] == [] and diff["tools_removed"] == []
        assert diff["prompt_changed"] is False
        resp = await post(client, url(agent["id"]), diff["version"])
        assert resp.status_code == 409
        assert resp.json()["error"]["code"] == "template_update_unavailable"

        own = await create_agent(client, name="Mine")
        assert own["template_key"] is None
        diff = (await client.get(url(own["id"]))).json()
        assert diff["available"] is False and diff["template"] is None


async def test_apply_takes_tools_and_prompt_and_keeps_the_rest(
    app: FastAPI, owner: User, queue: RecordingQueue, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with logged_in_client(app) as client:
        agent = await from_template(client)
        model = await add_mock_model(client)
        custom = {
            "name": "Scout",
            "model_config_id": model["id"],
            "limits": {"max_steps": 7},
            "autonomy_level": "balanced",
            "monthly_budget_usd": "3.00",
            "tool_overrides": {"web_fetch": "approve"},
        }
        resp = await client.patch(
            f"/api/v1/agents/{agent['id']}", json=custom, headers=await csrf_headers(client)
        )
        assert resp.status_code == 200, resp.text
        before = resp.json()

        ship_new_researcher(monkeypatch)
        diff = (await client.get(url(agent["id"]))).json()
        assert diff["available"] is True
        assert diff["tools_added"] == ["skill_read"] and diff["tools_removed"] == ["fs_write"]
        assert diff["prompt_changed"] is True and diff["system_prompt"] == NEW_PROMPT

        resp = await post(client, url(agent["id"]), diff["version"])
        assert resp.status_code == 200, resp.text
        after = resp.json()
        assert after["system_prompt"] == NEW_PROMPT
        assert after["allowed_tools"] == list(BY_KEY["researcher"].allowed_tools)
        for field in (
            "name",
            "model_config_id",
            "limits",
            "autonomy_level",
            "monthly_budget_usd",
            "permissions",
            "memory_settings",
            "contacts",
        ):
            assert after[field] == before[field], field
        assert after["config_version"] == before["config_version"] + 1
        assert (await client.get(url(agent["id"]))).json()["available"] is False

    audit = await rows(app, AuditLog, action="agent.template_applied")
    assert len(audit) == 1 and audit[0].resource_id == agent["id"]
    assert audit[0].details["tools_added"] == ["skill_read"]
    assert audit[0].details["tools_removed"] == ["fs_write"]
    events = await rows(app, AgentEvent, type="agent.updated", agent_id=uuid.UUID(agent["id"]))
    assert sorted(events[-1].payload["changed"]) == ["allowed_tools", "system_prompt"]


async def test_a_stale_preview_is_refused(
    app: FastAPI, owner: User, queue: RecordingQueue, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with logged_in_client(app) as client:
        agent = await from_template(client)
        ship_new_researcher(monkeypatch)
        resp = await post(client, url(agent["id"]), "0123456789abcdef")
        assert resp.status_code == 409
        assert resp.json()["error"]["code"] == "template_changed_again"
        unchanged = (await client.get(f"/api/v1/agents/{agent['id']}")).json()
        assert unchanged["system_prompt"] == RESEARCHER.system_prompt


async def test_decline_keeps_the_agent_until_the_template_changes_again(
    app: FastAPI, owner: User, queue: RecordingQueue, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with logged_in_client(app) as client:
        agent = await from_template(client)
        ship_new_researcher(monkeypatch)
        diff = (await client.get(url(agent["id"]))).json()
        resp = await post(client, url(agent["id"], "/decline"), diff["version"])
        assert resp.status_code == 200, resp.text
        assert resp.json()["system_prompt"] == RESEARCHER.system_prompt
        assert resp.json()["allowed_tools"] == list(RESEARCHER.allowed_tools)
        assert (await client.get(url(agent["id"]))).json()["available"] is False

        # The next release of the template is offered again.
        newer = dataclasses.replace(BY_KEY["researcher"], system_prompt=NEW_PROMPT + " Again.")
        monkeypatch.setitem(BY_KEY, "researcher", newer)
        assert (await client.get(url(agent["id"]))).json()["available"] is True

    declined = await rows(app, AuditLog, action="agent.template_declined")
    assert len(declined) == 1 and declined[0].details["template"] == "researcher"


async def test_only_the_signed_in_owner_with_csrf(
    app: FastAPI, owner: User, queue: RecordingQueue, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with logged_in_client(app) as client:
        agent = await from_template(client)
        ship_new_researcher(monkeypatch)
        version = (await client.get(url(agent["id"]))).json()["version"]
        no_csrf = await client.post(url(agent["id"]), json={"version": version})
        assert no_csrf.status_code == 403
        missing = await post(client, url(str(uuid.uuid4())), version)
        assert missing.status_code == 404
    async with make_client(app) as anonymous:
        assert (await anonymous.get(url(agent["id"]))).status_code == 401
        resp = await anonymous.post(
            url(agent["id"]),
            json={"version": version},
            headers=await csrf_headers(anonymous),
        )
        assert resp.status_code == 401
