"""What the agent-CLI drivers (Codex, Claude Code) share: they record a run's state, its steps,
its usage and the owner's notes the same way, so the task page shows either one alike."""

from __future__ import annotations

import asyncio
import contextlib
import time
import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol, Self
from urllib.parse import urlsplit

from app.agents.control import Interrupted, Signal
from app.agents.engine import (
    hold_unknown_outcome,
    lock_run,
    lock_task,
    raise_task_progress,
    step_progress,
)
from app.events import bus
from app.models.agent import Agent, AgentRun
from app.providers.base import ImagePart, ProviderError, Usage
from app.runtimes import turns
from app.sandbox.base import SandboxUnavailable
from app.sandbox.client import RunnerSandbox
from app.services.workspaces import cli_sessions_dir

if TYPE_CHECKING:
    from app.runtimes.base import RunContext
    from app.runtimes.native import RunSetup

EXCERPT = 2000
READY_SECONDS = 60  # a task's CLI container answers in about a second
# What a CLI is sent when its run goes on after it was cut off mid-turn (a worker restart, a
# pause): never the task again — what it already did (pushes, pull requests, new repositories)
# would happen twice.
RESUME_NOTE = (
    "Работа была прервана перезапуском. Проверь, что уже сделано, и продолжи с того места."  # noqa: RUF001
)


class CliClient(Protocol):
    url: str | None

    def at(self, url: str, token: str) -> Self: ...

    async def ready(self) -> bool: ...


@dataclass
class TaskService[C: CliClient]:
    """An agent's task's own copy of the CLI service: it sees only this task's folder."""

    client: C
    name: str
    sandbox: RunnerSandbox

    async def stop(self) -> None:
        # The container also ends itself when idle and Docker removes it then.
        with contextlib.suppress(SandboxUnavailable):
            await self.sandbox.stop_cli(self.name)


async def start_task_service[C: CliClient](
    ctx: RunContext, kind: str, workspace_id: uuid.UUID, client: C, *, provider: str
) -> TaskService[C]:
    """Starts the task's container through the sandbox runner (the only Docker user) and
    waits until it answers. ``client`` is the service's client; the result talks to the copy."""
    if client.url is None:
        raise ProviderError("unavailable", f"{kind} is not set up", provider=provider)
    cli_sessions_dir(ctx.settings, workspace_id).mkdir(parents=True, exist_ok=True)
    try:
        sandbox = RunnerSandbox(ctx.settings)
        name, token = await sandbox.start_cli(kind, workspace_id)
    except SandboxUnavailable as exc:
        raise ProviderError("unavailable", str(exc)[:300], provider=provider) from None
    service = TaskService(client.at(task_url(client.url, name), token), name, sandbox)
    deadline = time.monotonic() + READY_SECONDS
    while not await service.client.ready():
        if time.monotonic() > deadline:
            await service.stop()
            raise ProviderError(
                "unavailable", f"the task's {kind} container did not start", provider=provider
            )
        await asyncio.sleep(0.2)
    return service


def task_url(service_url: str, name: str) -> str:
    """The service's URL with the task container's name for its host (same network, port)."""
    parts = urlsplit(service_url)
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://{name}{port}"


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


def cut_off_turn(state: dict[str, Any] | None) -> dict[str, Any] | None:
    """The CLI turn this run was in when it was cut off (a restart, a pause), if any."""
    in_flight = (state or {}).get("in_flight")
    return in_flight if isinstance(in_flight, dict) and in_flight.get("cli") else None


async def first_prompt(ctx: RunContext, setup: RunSetup, session: str | None, task: str) -> str:
    """What the run's first CLI turn sends: the task — or, when this run was cut off in the
    middle of a turn, a short note into the same session. Without a session to go on in the
    outcome is unknown, and the task waits for the owner instead (Interrupted)."""
    cut_off = cut_off_turn(setup.run.state)
    if cut_off is None:
        return task
    if session:
        return RESUME_NOTE
    async with ctx.sessionmaker() as db:
        task_row = await lock_task(db, ctx.task_id)
        run = await lock_run(db, ctx.run_id)
        await hold_unknown_outcome(db, task_row, run, cut_off)
        await bus.commit(db)
    raise Interrupted(Signal.PAUSE)  # the run stops here; the task is waiting, not failed


async def open_cli_turn(
    ctx: RunContext,
    setup: RunSetup,
    prompt: str,
    pictures: Sequence[ImagePart] = (),
    *,
    cli: str,
    session: str | None,
) -> None:
    """One prompt to the CLI (the task, or the owner's notes) is one turn of the run. Until it
    ends, the run's checkpoint marks it in flight: it has side effects, and it can go on after
    a restart only in its session (``resumable``; set once the CLI names its session)."""
    async with ctx.sessionmaker() as db:
        run = await lock_run(db, ctx.run_id)
        run.state = {
            **(run.state or {}),
            "in_flight": {"cli": cli, "side_effects": True, "resumable": session is not None},
        }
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


async def session_started(ctx: RunContext, key: str, session: str) -> None:
    """The CLI named its session (``key`` in the run's state): the turn in flight can now go
    on in it after a restart."""
    async with ctx.sessionmaker() as db:
        run = await lock_run(db, ctx.run_id)
        state = {**(run.state or {}), key: session}
        if cut_off_turn(state) is not None:
            state["in_flight"] = {**state["in_flight"], "resumable": True}
        run.state = state
        await bus.commit(db)


async def guarded(
    ctx: RunContext, events: AsyncIterator[dict[str, Any]]
) -> AsyncIterator[dict[str, Any]]:
    """The CLI's events, given up as soon as the run is stopped or paused — also while the CLI
    is silent in a long command (RunControl.guard). Leaving the stream ends the CLI."""
    while True:
        try:
            event = await ctx.control.guard(anext(events))
        except StopAsyncIteration:
            return
        await ctx.control.check()  # a quick stream is checked event by event
        yield event


async def emit_step(
    ctx: RunContext, steps: int, kind: str, payload: dict[str, Any], *, elapsed: float
) -> None:
    """One step the task's chat shows; the run's time so far is saved with it, so a pause or a
    restart never gives the run its time back."""
    async with ctx.sessionmaker() as db:
        task = await lock_task(db, ctx.task_id)  # before the run (engine.py: lock order)
        run = await lock_run(db, ctx.run_id)
        run.steps = steps
        run.state = {**(run.state or {}), "elapsed_seconds": elapsed}
        message = str(payload.get("text") or "") if kind == "agent.message" else None
        await turns.add_item(db, ctx.run_id, payload, output=message)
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
        # the turn ended: nothing of it is in flight any more
        run.state = {k: v for k, v in (run.state or {}).items() if k != "in_flight"}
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
