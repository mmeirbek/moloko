"""Sprint 18: coding plans carry a spec — parts work to it, the merge checks against it."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from pydantic import ValidationError
from sqlalchemy import select

from app.models import Task, User
from app.orchestrator.parts import with_spec
from app.orchestrator.plan import CodeSpec, Plan
from app.orchestrator.prompts import synthesis_system
from tests.conftest import RecordingQueue, add_mock_model, csrf_headers, drain, logged_in_client
from tests.test_orchestrator import start_run, tree


def _plan(**spec: object) -> Plan:
    return Plan.model_validate(
        {
            "mode": "delegate",
            "subtasks": [{"key": "a", "title": "A", "agent": "X"}],
            "spec": {"goal": "Login form", **spec},
        }
    )


def test_a_spec_forces_review_and_needs_acceptance_criteria() -> None:
    plan = _plan(acceptance=["Errors are shown", " "])
    assert plan.review is True and plan.spec is not None
    assert plan.spec.acceptance == ["Errors are shown"]
    with pytest.raises(ValidationError):
        _plan(acceptance=[])
    text = plan.spec.render()
    assert text.startswith("Goal: Login form") and "1. Errors are shown" in text
    assert "Errors are shown" in with_spec("Do part A.", plan)
    no_spec = Plan.model_validate(
        {"mode": "delegate", "subtasks": [{"key": "a", "title": "A", "agent": "X"}]}
    )
    assert with_spec("Do part A.", no_spec) == "Do part A."


def test_the_merge_checks_every_criterion() -> None:
    prompt = synthesis_system(review=True, spec=CodeSpec(goal="g", acceptance=["c1"]).render())
    assert "Acceptance" in prompt and "1. c1" in prompt
    assert "Acceptance" not in synthesis_system(review=True)


async def test_parts_of_a_coding_plan_get_the_spec(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        # The approval step is tested in test_plan_approval.py; here the plan runs at once.
        await client.put(
            "/api/v1/coding/spec-gate", json={"enabled": False}, headers=await csrf_headers(client)
        )
        started = await start_run(client, "Login form", "[[mock:plan:2]] [[mock:spec]]")
        await drain(app, queue)
        await tree(client, started["run"]["id"])
    async with app.state.db.sessionmaker() as db:
        parts = (
            (await db.execute(select(Task).where(Task.parent_task_id.is_not(None)))).scalars().all()
        )
    descriptions = [p.description for p in parts if p.task_type == "subtask"]
    assert descriptions and all("Wrong password shows an error" in d for d in descriptions)
