"""«Одобрить всё»: one click approves the pending requests the owner saw, each exactly like a
single approve; answered, foreign and unknown requests are skipped, never approved."""

from __future__ import annotations

import uuid

import pytest
from fastapi import FastAPI

from app.models import Approval, User
from app.providers import mock_provider
from tests.conftest import (
    add_mock_model,
    create_agent,
    csrf_headers,
    drain,
    logged_in_client,
    run_agent,
)
from tests.test_tools_engine import task_of, tool_app  # noqa: F401 — fixture
from tests.tools_helpers import audit_actions, decide, scripted


async def test_approve_all_approves_only_listed_pending_owner_requests(
    tool_app: FastAPI,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        mock_provider,
        "_handlers",
        [scripted(("fs_write", {"path": "a.txt", "content": "A"}), "done")],
    )
    queue = tool_app.state.queue
    async with logged_in_client(tool_app) as client:
        headers = await csrf_headers(client)
        await add_mock_model(client)
        tasks = []
        for name in ("One", "Two", "Three", "Four"):
            agent = await create_agent(
                client, name=name, autonomy_level="supervised", allowed_tools=["fs_write"]
            )
            tasks.append((await run_agent(client, agent["id"], "Write")).json()["task"]["id"])
        await drain(tool_app, queue)
        pending = (await client.get("/api/v1/approvals?status=pending")).json()
        by_task = {p["task_id"]: p["id"] for p in pending}
        a, b, c, d = (by_task[t] for t in tasks)

        assert (await decide(client, b, "reject")).status_code == 200  # answered meanwhile
        await drain(tool_app, queue)
        async with tool_app.state.db.sessionmaker() as db:  # someone else's request
            other = User(username="other", password_hash="x")
            db.add(other)
            await db.flush()
            row = await db.get(Approval, uuid.UUID(c))
            assert row is not None
            row.user_id = other.id
            await db.commit()

        resp = await client.post(
            "/api/v1/approvals/approve-all",
            json={"ids": [a, b, c, d, str(uuid.uuid4()), a]},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json() == {"approved": 2, "skipped": 3, "failed": 0}

        # Like a single approve: the waiting tasks are re-queued and finish the approved write.
        assert (await task_of(tool_app, tasks[0])).status == "queued"
        assert (await task_of(tool_app, tasks[3])).status == "queued"
        await drain(tool_app, queue)
        assert (await task_of(tool_app, tasks[0])).status == "completed"
        assert (await task_of(tool_app, tasks[3])).status == "completed"
        assert (await task_of(tool_app, tasks[2])).status == "waiting_approval"
        async with tool_app.state.db.sessionmaker() as db:
            foreign = await db.get(Approval, uuid.UUID(c))
            assert foreign is not None and foreign.status == "pending"
        approved = await audit_actions(tool_app, "approval.approved")
        assert {r.resource_id for r in approved} == {a, d}
        # Approve-all never turns into «don't ask again».
        rules = (await client.get(f"/api/v1/agents/{pending[0]['agent_id']}")).json()
        assert not rules["permissions"].get("always")


async def test_approve_all_caps_the_list(tool_app: FastAPI) -> None:  # noqa: F811
    async with logged_in_client(tool_app) as client:
        headers = await csrf_headers(client)
        too_many = [str(uuid.uuid4()) for _ in range(201)]
        for ids in ([], too_many):
            resp = await client.post(
                "/api/v1/approvals/approve-all", json={"ids": ids}, headers=headers
            )
            assert resp.status_code == 422, resp.text
        resp = await client.post("/api/v1/approvals/approve-all", json={"ids": too_many[:3]})
        assert resp.status_code == 403  # CSRF as for any state change
