"""What the agent-CLI drivers (Codex, Claude Code) share: they record a run's state, its steps,
its usage and the owner's notes the same way, so the task page shows either one alike."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from app.agents.engine import lock_run, lock_task, raise_task_progress, step_progress
from app.events import bus
from app.models.agent import Agent, AgentRun
from app.providers.base import ImagePart, Usage
from app.runtimes import turns

if TYPE_CHECKING:
    from app.runtimes.base import RunContext
    from app.runtimes.native import RunSetup

EXCERPT = 2000


async def save_state(ctx: RunContext, values: dict[str, Any]) -> None:
    async with ctx.sessionmaker() as db:
        run = await lock_run(db, ctx.run_id)
        run.state = {**(run.state or {}), **values}
        await bus.commit(db)


async def turn_pictures(
    ctx: RunContext, workspace_id: Any, pictures: Sequence[str]
) -> tuple[ImagePart, ...]:
    """The owner's pictures for one CLI turn, read from the task's folder."""
    from app.services.task_pictures import load_pictures
    from app.services.workspaces import workspace_dir

    return await load_pictures(ctx.settings, workspace_dir(ctx.settings, workspace_id), pictures)


async def open_cli_turn(
    ctx: RunContext, setup: RunSetup, prompt: str, pictures: Sequence[ImagePart] = ()
) -> None:
    """One prompt to the CLI (the task, or the owner's notes) is one turn of the run."""
    async with ctx.sessionmaker() as db:
        await turns.open_turn(
            db,
            user_id=ctx.user_id,
            run_id=ctx.run_id,
            task_id=ctx.task_id,
            agent_id=ctx.agent_id,
            kind="cli",
            model=setup.target.model,
            input=[
                {
                    "role": "user",
                    "text": prompt[:EXCERPT],
                    **({"pictures": [i.ref for i in pictures]} if pictures else {}),
                }
            ],
        )
        await bus.commit(db)


async def emit_step(ctx: RunContext, steps: int, kind: str, payload: dict[str, Any]) -> None:
    async with ctx.sessionmaker() as db:
        run = await lock_run(db, ctx.run_id)
        run.steps = steps
        message = str(payload.get("text") or "") if kind == "agent.message" else None
        await turns.add_item(db, ctx.run_id, payload, output=message)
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


async def record_usage(
    ctx: RunContext, setup: RunSetup, usage: Usage, *, finish: bool = True
) -> None:
    """Tokens of one CLI turn: counted like any model call (the plan's own limits, no price).
    ``finish``: the CLI turn ended well, so the run's open turn is completed here."""
    from sqlalchemy import select

    from app.services import usage as ledger

    async with ctx.sessionmaker() as db:
        run = await lock_run(db, ctx.run_id)
        total = dict(run.usage or {})
        total["input_tokens"] = total.get("input_tokens", 0) + (usage.input_tokens or 0)
        total["output_tokens"] = total.get("output_tokens", 0) + (usage.output_tokens or 0)
        run.usage = total
        if finish:
            await turns.finish_turn(
                db,
                run_id=ctx.run_id,
                agent_id=ctx.agent_id,
                step=run.steps,
                output=None,
                usage={"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens},
            )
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


async def peek_notes(ctx: RunContext) -> tuple[int, str]:
    """The owner's unread notes (how many, and as one note) without taking them. Notes with
    pictures are not counted: they wait for the next turn, which carries the pictures."""
    from app.runtimes.native import owner_note

    async with ctx.sessionmaker() as db:
        run = await db.get(AgentRun, ctx.run_id)
        inbox = list(((run.state if run else None) or {}).get("owner_inbox") or [])
    if any(m.get("pictures") for m in inbox):
        return 0, ""
    return len(inbox), owner_note([str(m["text"]) for m in inbox]) if inbox else ""


async def drop_notes(ctx: RunContext, count: int) -> None:
    """The first ``count`` notes reached the agent: out of the inbox, marked read."""
    async with ctx.sessionmaker() as db:
        run = await lock_run(db, ctx.run_id)
        inbox = list((run.state or {}).get("owner_inbox") or [])
        run.state = {**(run.state or {}), "owner_inbox": inbox[count:]}
        await bus.emit(
            db,
            user_id=ctx.user_id,
            type="task.owner_message_read",
            agent_id=ctx.agent_id,
            task_id=ctx.task_id,
            run_id=ctx.run_id,
            payload={"count": min(count, len(inbox))},
        )
        await bus.commit(db)


async def take_notes(ctx: RunContext) -> tuple[str, list[str]]:
    """The owner's unread notes as one note, and the pictures sent with them."""
    from app.runtimes.native import note_pictures, owner_note

    async with ctx.sessionmaker() as db:
        run = await lock_run(db, ctx.run_id)
        inbox = list((run.state or {}).get("owner_inbox") or [])
        if not inbox:
            return "", []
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
    return owner_note([str(m["text"]) for m in inbox]), note_pictures(inbox)


async def skills_section(ctx: RunContext, setup: RunSetup, workspace_id: Any) -> str:
    """For an agent allowed to use skills (``skill_read``): the skills as workspace files and
    their list, to append to the CLI's instructions ("" otherwise)."""
    import asyncio

    from app.ide.skills import enabled_skills, write_skill_files
    from app.services.workspaces import workspace_dir

    if "skill_read" not in (setup.agent.allowed_tools or []):
        return ""
    async with ctx.sessionmaker() as db:
        skills = await enabled_skills(db, ctx.user_id)
    root = workspace_dir(ctx.settings, workspace_id)
    section = await asyncio.to_thread(write_skill_files, root, skills)
    return f"\n\n{section}" if section else ""
