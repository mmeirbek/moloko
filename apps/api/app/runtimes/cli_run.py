"""What the agent-CLI drivers (Codex, Claude Code) share: they record a run's state, its steps,
its usage and the owner's notes the same way, so the task page shows either one alike."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.agents.engine import lock_run, lock_task, raise_task_progress, step_progress
from app.events import bus
from app.models.agent import Agent
from app.providers.base import Usage

if TYPE_CHECKING:
    from app.runtimes.base import RunContext
    from app.runtimes.native import RunSetup

EXCERPT = 2000


async def save_state(ctx: RunContext, values: dict[str, Any]) -> None:
    async with ctx.sessionmaker() as db:
        run = await lock_run(db, ctx.run_id)
        run.state = {**(run.state or {}), **values}
        await bus.commit(db)


async def emit_step(ctx: RunContext, steps: int, kind: str, payload: dict[str, Any]) -> None:
    async with ctx.sessionmaker() as db:
        run = await lock_run(db, ctx.run_id)
        run.steps = steps
        task = await lock_task(db, ctx.task_id)
        await raise_task_progress(
            db, task, step_progress(steps, ctx.settings.task_progress_half_steps)
        )
        await bus.emit(
            db,
            user_id=ctx.user_id,
            type=kind,
            agent_id=ctx.agent_id,
            task_id=ctx.task_id,
            run_id=ctx.run_id,
            payload=payload,
        )
        await bus.commit(db)


async def record_usage(ctx: RunContext, setup: RunSetup, usage: Usage) -> None:
    """Tokens of one CLI turn: counted like any model call (the plan's own limits, no price)."""
    from sqlalchemy import select

    from app.services import usage as ledger

    async with ctx.sessionmaker() as db:
        run = await lock_run(db, ctx.run_id)
        total = dict(run.usage or {})
        total["input_tokens"] = total.get("input_tokens", 0) + (usage.input_tokens or 0)
        total["output_tokens"] = total.get("output_tokens", 0) + (usage.output_tokens or 0)
        run.usage = total
        name = (await db.execute(select(Agent.name).where(Agent.id == ctx.agent_id))).scalar()
        await ledger.record(
            db,
            user_id=ctx.user_id,
            target=setup.target,
            usage=usage,
            source="agent",
            agent_id=ctx.agent_id,
            agent_name=name,
            task_id=ctx.task_id,
            run_id=ctx.run_id,
            agent_warn_percent=ctx.settings.agent_budget_warn_percent,
        )
        await bus.commit(db)


async def take_notes(ctx: RunContext) -> str:
    from app.runtimes.native import owner_note

    async with ctx.sessionmaker() as db:
        run = await lock_run(db, ctx.run_id)
        inbox = list((run.state or {}).get("owner_inbox") or [])
        if not inbox:
            return ""
        run.state = {**(run.state or {}), "owner_inbox": []}
        await bus.emit(
            db,
            user_id=ctx.user_id,
            type="task.owner_message_read",
            agent_id=ctx.agent_id,
            task_id=ctx.task_id,
            run_id=ctx.run_id,
            payload={"count": len(inbox)},
        )
        await bus.commit(db)
    return owner_note([str(m["text"]) for m in inbox])
