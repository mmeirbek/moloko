"""A plan's state stays honest and never gets stuck: parts that end without a run, partly
failed plans, continuing a plan, plans waiting for the owner's yes, money gates."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
from fastapi import FastAPI
from sqlalchemy import select, update

from app.models import AgentEvent, AgentMessage, AgentRun, ModelConfig, Task, User
from app.models.provider import Provider
from app.models.usage import UsageRecord
from app.services.usage import Budget, set_budget
from tests.conftest import (
    AppFactory,
    RecordingQueue,
    add_mock_model,
    create_agent,
    csrf_headers,
    drain,
    executor_for,
    logged_in_client,
    run_agent,
)
from tests.test_orchestrator import start_run, tree


async def _post(client: httpx.AsyncClient, path: str, **body: Any) -> httpx.Response:
    return await client.post(path, json=body, headers=await csrf_headers(client))


async def _plan_with_part_waiting_for_writer(
    app: FastAPI, client: httpx.AsyncClient, queue: RecordingQueue
) -> tuple[dict[str, Any], str, dict[str, Any]]:
    """Writer is busy with its own job; the plan's part-1 is done, part-2 waits for Writer."""
    await add_mock_model(client)
    writer = await create_agent(client, name="Writer")
    own = (await run_agent(client, writer["id"], "Own job")).json()["task"]["id"]
    queue.enqueued.remove(uuid.UUID(own))  # Writer stays busy with it
    started = await start_run(client, "Report", "[[mock:plan:2]] [[mock:assign:Writer]]")
    await drain(app, queue)  # plans, part-1 runs; part-2 waits for Writer
    parts = {p["extra"]["key"]: p for p in (await tree(client, started["run"]["id"]))["subtasks"]}
    assert (parts["part-1"]["status"], parts["part-2"]["status"]) == ("completed", "created")
    return started, own, parts["part-2"]


# --- a part that ends without a run still moves its plan on ------------------------------


async def test_cancelling_a_waiting_part_lets_the_plan_finish(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        started, _, part = await _plan_with_part_waiting_for_writer(app, client, queue)
        assert (await _post(client, f"/api/v1/tasks/{part['id']}/cancel")).status_code == 200
        await drain(app, queue)
        t = await tree(client, started["run"]["id"])
    assert t["task"]["status"] == "failed"  # merged honestly: one part did not finish
    assert t["task"]["error_code"] == "subtasks_failed"


async def test_freeing_the_agent_through_the_api_starts_the_waiting_part(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        started, own, _ = await _plan_with_part_waiting_for_writer(app, client, queue)
        assert (await _post(client, f"/api/v1/tasks/{own}/cancel")).status_code == 200
        await drain(app, queue)
        t = await tree(client, started["run"]["id"])
    assert t["task"]["status"] == "completed"


async def test_the_sweep_moves_a_plan_whose_agent_was_freed_without_a_hook(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    from app.orchestrator.scheduler import sweep_plans
    from app.services.tasks import TaskService

    async with logged_in_client(app) as client:
        started, own, part = await _plan_with_part_waiting_for_writer(app, client, queue)
        async with app.state.db.sessionmaker() as db:  # a missed hook: no scheduling pass
            service = TaskService(db, None)
            await service._cancel_tree(await service.get(owner.id, uuid.UUID(own)), "test")
            await db.commit()
        await sweep_plans(app.state.db.sessionmaker, queue)
        assert uuid.UUID(part["id"]) in queue.enqueued
        await drain(app, queue)
        t = await tree(client, started["run"]["id"])
    assert t["task"]["status"] == "completed"


# --- a partly failed plan is not "completed"; continue re-runs only what failed --------------


async def test_a_partly_failed_plan_fails_and_says_which_parts_did_what(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        started = await start_run(client, "Mostly fine", "[[mock:plan:3]] [[mock:failpart:2]]")
        await drain(app, queue)
        t = await tree(client, started["run"]["id"])
    task = t["task"]
    assert (task["status"], task["error_code"]) == ("failed", "subtasks_failed")
    assert "2 of 3" in task["error_message"]
    assert "Part 1" in task["result"] and "Part 2" in task["result"]
    async with app.state.db.sessionmaker() as db:
        ticks = [
            e.payload
            for e in (
                await db.execute(
                    select(AgentEvent)
                    .where(AgentEvent.task_id == uuid.UUID(task["id"]))
                    .order_by(AgentEvent.seq)
                )
            ).scalars()
            if "progress" in e.payload
        ]
    progress = [tick["progress"] for tick in ticks]
    assert progress and progress == sorted(progress)  # the bar moved as parts finished
    # Ticks are stored for good: they never repeat the task's long texts.
    assert not any({"description", "result"} & tick["task"].keys() for tick in ticks)


async def test_continuing_a_failed_plan_reruns_only_the_parts_that_did_not_finish(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        started = await start_run(
            client, "Chain", "[[mock:plan:3]] [[mock:chain]] [[mock:failpart:2]]"
        )
        await drain(app, queue)
        first = await tree(client, started["run"]["id"])
        assert first["task"]["status"] == "failed"
        # The failure was passing (e.g. a provider hiccup): part 2 would work now.
        async with app.state.db.sessionmaker() as db:
            run = await db.get(AgentRun, uuid.UUID(started["run"]["id"]))
            assert run is not None and run.plan is not None
            plan = dict(run.plan)
            plan["subtasks"] = [
                {**s, "instructions": s["instructions"].replace("[[mock:error:bad_request]]", "")}
                for s in plan["subtasks"]
            ]
            await db.execute(update(AgentRun).where(AgentRun.id == run.id).values(plan=plan))
            await db.commit()
        resp = await _post(client, f"/api/v1/tasks/{started['task']['id']}/continue")
        assert resp.status_code == 200, resp.text
        new_task = resp.json()
        await drain(app, queue)
        detail = (await client.get(f"/api/v1/tasks/{new_task['id']}")).json()
        second = await tree(client, detail["run"]["id"])
    assert second["task"]["status"] == "completed", second["task"]
    redone = {s["extra"]["key"]: s for s in second["subtasks"]}
    assert sorted(redone) == ["part-2", "part-3"]  # part-1 was not done again
    assert all(s["status"] == "completed" for s in redone.values())
    # part-2 got the earlier part-1's result as its input
    assert '<input from="Researcher" type="task_result">' in redone["part-2"]["description"]
    async with app.state.db.sessionmaker() as db:
        merged = (
            await db.execute(
                select(AgentMessage.task_id).where(
                    AgentMessage.run_id == uuid.UUID(detail["run"]["id"]),
                    AgentMessage.message_type == "task_result",
                )
            )
        ).scalars()
        old_part_1 = next(s for s in first["subtasks"] if s["extra"]["key"] == "part-1")
    # the merge got all three results: the earlier part-1's and the two done now
    assert sorted(str(t) for t in merged) == sorted(
        [old_part_1["id"], redone["part-2"]["id"], redone["part-3"]["id"]]
    )
    async with app.state.db.sessionmaker() as db:
        kept = await db.get(Task, uuid.UUID(old_part_1["id"]))
    assert kept is not None and kept.parent_task_id == uuid.UUID(started["task"]["id"])


# --- a plan waiting for the owner's yes --------------------------------------------------------


async def test_a_plan_waiting_for_approval_holds_no_slot_and_expires(
    app_factory: AppFactory,
) -> None:
    from app.orchestrator.plan_approval import expire_plan_approvals
    from app.services.users import UserService
    from tests.conftest import OWNER_PASSWORD, OWNER_USERNAME

    app = await app_factory(orchestrator_max_tasks_at_once=1, plan_approval_ttl_hours=24)
    queue = RecordingQueue()
    app.state.queue = queue
    async with app.state.db.sessionmaker() as db:
        await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        plan = await start_run(client, "Login form", "[[mock:plan:2]] [[mock:spec]]")
        await drain(app, queue)
        task_id = plan["task"]["id"]
        waiting = (await client.get(f"/api/v1/tasks/{task_id}")).json()["task"]
        assert (waiting["status"], waiting["status_reason"]) == ("waiting", "plan_approval")
        other = await start_run(client, "Quick question")
        assert other["task"]["status"] == "queued"  # not in line behind the unanswered plan

        sessionmaker = app.state.db.sessionmaker
        settings = app.state.settings
        soon = datetime.now(UTC) + timedelta(hours=23)
        assert await expire_plan_approvals(sessionmaker, settings, now=soon) == 0
        later = datetime.now(UTC) + timedelta(hours=25)
        assert await expire_plan_approvals(sessionmaker, settings, now=later) == 1
        expired = (await client.get(f"/api/v1/tasks/{task_id}")).json()["task"]
    assert (expired["status"], expired["status_reason"]) == ("cancelled", "plan_approval_expired")


# --- money: the Orchestrator's gate knows its model --------------------------------------------


async def test_a_free_orchestrator_model_runs_over_the_monthly_limit(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with app.state.db.sessionmaker() as db:
        db.add(
            UsageRecord(
                user_id=owner.id,
                source="chat",
                model="claude-opus-5-5",
                provider_kind="anthropic",
                input_tokens=1000,
                output_tokens=100,
                cost_usd=Decimal("9"),
                cost_basis="live",
            )
        )
        await set_budget(db, owner.id, Budget(monthly_limit_usd=Decimal(5), hard_stop=True))
        await db.commit()
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        async with app.state.db.sessionmaker() as db:  # the owner priced the model at 0: free
            await db.execute(
                update(ModelConfig).values(input_price_per_mtok=0, output_price_per_mtok=0)
            )
            await db.commit()
        started = await start_run(client, "Quick question")
        await drain(app, queue)
        task = (await client.get(f"/api/v1/tasks/{started['task']['id']}")).json()["task"]
    assert task["status"] == "completed", task


async def test_an_unpriced_orchestrator_model_is_refused_under_a_hard_limit(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with app.state.db.sessionmaker() as db:
        await set_budget(db, owner.id, Budget(monthly_limit_usd=Decimal(5), hard_stop=True))
        await db.commit()
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        async with app.state.db.sessionmaker() as db:  # the mock is free: stand in a paid one
            await db.execute(update(Provider).values(kind="openai", base_url=None))
            await db.commit()
        started = await start_run(client, "Quick question")
        await executor_for(app).execute(queue.enqueued.pop(0))
        task = (await client.get(f"/api/v1/tasks/{started['task']['id']}")).json()["task"]
    assert (task["status"], task["error_code"]) == ("failed", "model_unpriced")


async def test_falling_back_to_the_agents_own_model_passes_the_money_gate(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with app.state.db.sessionmaker() as db:
        await set_budget(db, owner.id, Budget(monthly_limit_usd=Decimal(5), hard_stop=True))
        await db.commit()
    async with logged_in_client(app) as client:
        own = await add_mock_model(client)
        await add_mock_model(client, name="Other")
        models = (await client.get("/api/v1/models")).json()
        picked = next(m for m in models if m["provider_id"] != own["provider_id"])
        async with app.state.db.sessionmaker() as db:  # the picked model is free, its own is not
            await db.execute(
                update(ModelConfig)
                .where(ModelConfig.id == uuid.UUID(picked["id"]))
                .values(input_price_per_mtok=0, output_price_per_mtok=0)
            )
            # the mock is free: the agent's own model stands in for a paid one with no price
            await db.execute(
                update(Provider)
                .where(Provider.id == uuid.UUID(own["provider_id"]))
                .values(kind="openai", base_url=None)
            )
            await db.commit()
        writer = await create_agent(client, name="Writer", model_config_id=own["id"])
        task_id = (
            await run_agent(client, writer["id"], "Part", "[[mock:error:bad_request]]")
        ).json()["task"]["id"]
        async with app.state.db.sessionmaker() as db:  # as if the Orchestrator picked it
            task = await db.get(Task, uuid.UUID(task_id))
            assert task is not None
            task.extra = {**(task.extra or {}), "model_config_id": picked["id"]}
            await db.commit()
        await drain(app, queue)
        task_now = (await client.get(f"/api/v1/tasks/{task_id}")).json()["task"]
    assert (task_now["status"], task_now["error_code"]) == ("failed", "model_unpriced")
