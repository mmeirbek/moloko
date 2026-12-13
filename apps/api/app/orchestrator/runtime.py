"""Orchestrator runtime (spec 14.3).

    planning ── direct answer ──────────────────────────────────────► completed
        │
        └─ delegate: new agents (if the plan needs them) + one part per agent,
           wait (task ``waiting``; the Orchestrator is free for other tasks) ─┐ scheduler
    aggregating ◄── all parts finished (re-queued when the Orchestrator is free) ◄┘
        └─ synthesis (checked critically when plan.review) → completed
           (failed instead, naming the parts, unless every part completed)

    «Продолжить» on a failed / cancelled plan (phase ``continue_plan``): the same plan, only
    the parts that did not finish run again; the finished ones' results go to the merge.

Every part goes to one of the owner's persistent agents (no temporary subagents). Limits
(parts, new agents, active parts, steps, time) are enforced in code.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.engine import lock_agent, lock_run, lock_task, release_agent, set_task_status
from app.agents.state import AgentStatus, TaskStatus, TaskType
from app.events import bus
from app.models.agent import Agent, AgentRun
from app.models.chat import Conversation, Message
from app.models.task import Task
from app.orchestrator.messaging import format_inputs, inbox, send_message
from app.orchestrator.parts import (
    cli_agents,
    create_subtasks,
    owner_agents,
    owner_models,
    redo_subtasks,
)
from app.orchestrator.plan import Plan, PlanError, parse_plan
from app.orchestrator.prompts import planning_system, synthesis_system
from app.orchestrator.scheduler import WAITING_FOR_SUBTASKS
from app.providers.base import ChatMessage, ChatRequest, ChatResult
from app.providers.gateway import ModelTarget
from app.runtimes.base import RunContext
from app.runtimes.native import (
    LimitExceeded,
    NativeRuntime,
    RunSetup,
    note_pictures,
    owner_note,
    task_pictures,
    task_prompt,
    with_context,
)
from app.schemas.chat import MessageOut
from app.services.task_pictures import refs
from app.tools.policy import ALWAYS_ALLOWED


async def _agent_names(db: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    rows = await db.execute(select(Agent.id, Agent.name).where(Agent.id.in_(ids)))
    return {i: n for i, n in rows.all()}


async def inputs_for(db: AsyncSession, agent: Agent, run_id: uuid.UUID) -> str:
    """The results sent to the Orchestrator within this run (its parts' results)."""
    messages = await inbox(db, agent, run_id=run_id)
    names = await _agent_names(db, {m.sender_agent_id for m in messages})
    return format_inputs(messages, names)


def _plan_of(stored: dict[str, Any] | None) -> Plan:
    return Plan.model_validate({k: v for k, v in (stored or {}).items() if k != "warnings"})


def with_owner_context(system: str, setup: RunSetup) -> str:
    """The Orchestrator's protocol prompt, then the owner's form of address (an instruction).
    Saved memory is data: it opens the conversation (``_call``)."""
    return "\n\n".join(p for p in (system, setup.address) if p)


class OrchestratorRuntime(NativeRuntime):
    name = "orchestrator"

    async def run(self, ctx: RunContext, segment_started: float) -> None:
        setup = await self.setup(ctx)
        async with asyncio.timeout(setup.remaining):
            if setup.run.phase in (None, "planning"):
                await self._plan(ctx, setup, segment_started)
            elif setup.run.phase == "approved":  # Sprint 18: the owner approved the plan
                await self._delegate(ctx, _plan_of(setup.run.plan))
            elif setup.run.phase == "continue_plan":
                if not await self._continue_plan(ctx, setup):
                    await self._aggregate(ctx, setup, segment_started)  # nothing left to redo
            else:
                await self._aggregate(ctx, setup, segment_started)

    # --- model calls ----------------------------------------------------------------------

    async def _call(
        self,
        ctx: RunContext,
        setup: RunSetup,
        system: str,
        transcript: list[ChatMessage],
        segment_started: float,
    ) -> ChatResult:
        await ctx.control.check()
        if setup.steps >= setup.max_steps:
            raise LimitExceeded(
                "max_steps_exceeded", f"The orchestrator used all {setup.max_steps} steps."
            )
        await self._ensure_working(ctx)
        request = ChatRequest(
            model=setup.target.model,
            messages=await self._with_pictures(ctx, with_context(transcript, setup.memory), {}),
            system=system,
            max_tokens=ctx.settings.agent_max_output_tokens,
        )
        reserved = await self._budget_gate(ctx, setup.target, request)
        await self._open_turn(ctx, setup.target, transcript)
        result: ChatResult = await self._model_call(ctx, setup.target, request, reserved)
        setup.steps += 1
        transcript.append(ChatMessage(role="assistant", content=result.text))
        await self._checkpoint(
            ctx,
            setup.target,
            transcript,
            setup.steps,
            result,
            setup.elapsed + time.monotonic() - segment_started,
            reserved,
        )
        return result

    # --- planning --------------------------------------------------------------------------

    async def _plan(self, ctx: RunContext, setup: RunSetup, segment_started: float) -> None:
        settings = ctx.settings
        agent, task = setup.agent, setup.task
        async with ctx.sessionmaker() as db:
            roster = await owner_agents(db, agent.user_id)
            models = await owner_models(
                db,
                agent.user_id,
                settings.orchestrator_max_models_listed,
                await cli_agents(db, agent.user_id, roster),
            )
        # A new agent may only get tools the Orchestrator itself may use; every agent has
        # the read-only history tools anyway (not part of the plan).
        tools = tuple(t.name for t in setup.tools if t.name not in ALWAYS_ALLOWED)
        notes, noted = await self._owner_notes(ctx)
        # The owner's pictures: the Orchestrator sees them and gives each part those it needs.
        pictures = [*task_pictures(task), *noted]
        system = planning_system(
            max_subtasks=settings.max_subtasks_per_plan,
            max_active=settings.max_active_parts_per_run,
            max_new_agents=settings.orchestrator_max_new_agents,
            tools=tools,
            agents=tuple((a.name, a.specialization or "", a.description) for a in roster),
            models=tuple(line for line, _ in models.values()),
            pictures=tuple(pictures),
        )
        system = with_owner_context(system, setup)
        async with ctx.sessionmaker() as db:
            inputs = await inputs_for(db, agent, ctx.run_id)
        prompt = task_prompt(task) + (f"\n\n{inputs}" if inputs else "")
        if notes:
            prompt += f"\n\n{notes}"
        transcript = [ChatMessage(role="user", content=prompt, images=refs(pictures))]
        attempts = 0
        while True:
            result = await self._call(ctx, setup, system, transcript, segment_started)
            try:
                plan, warnings = parse_plan(
                    result.text,
                    max_subtasks=settings.max_subtasks_per_plan,
                    agents=[a.name for a in roster],
                    max_new_agents=settings.orchestrator_max_new_agents,
                    tools=list(tools),
                    models={name: model_id for name, (_, model_id) in models.items()},
                )
                break
            except PlanError as exc:
                attempts += 1
                if attempts > settings.max_retries_per_step:
                    raise LimitExceeded(
                        "invalid_plan", f"The orchestrator could not produce a valid plan: {exc}"
                    ) from None
                transcript.append(
                    ChatMessage(
                        role="user",
                        content=f"Your reply was not a valid plan ({exc}). "
                        "Reply with ONE valid JSON object.",
                    )
                )

        await self._store_plan(ctx, plan, warnings)
        if plan.mode == "direct":
            await self._complete(ctx, plan.answer or "")
            return
        if plan.spec is not None and await self._gate(ctx):
            await self._wait_for_approval(ctx, plan)
            return
        await self._delegate(ctx, plan)

    async def _gate(self, ctx: RunContext) -> bool:
        from app.orchestrator.plan_approval import gate_enabled

        async with ctx.sessionmaker() as db:
            return await gate_enabled(db, ctx.user_id, ctx.settings)

    async def _wait_for_approval(self, ctx: RunContext, plan: Plan) -> None:
        """Sprint 18: no code before the owner's yes. The Orchestrator is free meanwhile."""
        from app.orchestrator.plan_approval import PLAN_APPROVAL

        async with ctx.sessionmaker() as db:
            agent = await lock_agent(db, ctx.agent_id)
            task = await lock_task(db, ctx.task_id)
            run = await lock_run(db, ctx.run_id)
            if TaskStatus(task.status) != TaskStatus.RUNNING:
                return
            run.phase = "awaiting_plan"
            # expires after PLAN_APPROVAL_TTL_HOURS (plan_approval.expire_plan_approvals)
            task.extra = {
                **(task.extra or {}),
                "plan_approval_since": datetime.now(UTC).isoformat(),
            }
            await set_task_status(db, task, TaskStatus.WAITING, reason=PLAN_APPROVAL, run=run)
            if agent.current_task_id == task.id:
                await release_agent(db, agent, to=AgentStatus.IDLE, reason="plan_needs_approval")
            await bus.emit(
                db,
                user_id=ctx.user_id,
                type="plan.approval_required",
                agent_id=ctx.agent_id,
                task_id=ctx.task_id,
                run_id=ctx.run_id,
                payload={
                    "task": {"id": str(task.id), "title": task.title},
                    "summary": plan.summary,
                    "spec": plan.spec.model_dump() if plan.spec is not None else None,
                },
            )
            await bus.commit(db)

    async def _store_plan(self, ctx: RunContext, plan: Plan, warnings: list[str]) -> None:
        async with ctx.sessionmaker() as db:
            run = await lock_run(db, ctx.run_id)
            run.plan = {**plan.model_dump(), "warnings": warnings}
            await bus.emit(
                db,
                user_id=ctx.user_id,
                type="agent.message",
                agent_id=ctx.agent_id,
                task_id=ctx.task_id,
                run_id=ctx.run_id,
                payload={
                    "kind": "plan",
                    "mode": plan.mode,
                    "summary": plan.summary,
                    "subtasks": [
                        {
                            "key": s.key,
                            "title": s.title,
                            "agent": s.agent,
                            "depends_on": s.depends_on,
                        }
                        for s in plan.subtasks
                    ],
                    "new_agents": [a.name for a in plan.new_agents],
                    "review": plan.review,
                    "spec": plan.spec.model_dump() if plan.spec is not None else None,
                    "warnings": warnings,
                },
            )
            await bus.commit(db)

    async def _delegate(self, ctx: RunContext, plan: Plan) -> None:
        async with ctx.sessionmaker() as db:
            agent = await lock_agent(db, ctx.agent_id)
            task = await lock_task(db, ctx.task_id)
            run = await lock_run(db, ctx.run_id)
            if TaskStatus(task.status) != TaskStatus.RUNNING:
                return
            await create_subtasks(db, orchestrator=agent, parent_task=task, plan=plan)
            run.phase = "delegating"
            # The run fixes the active-parts limit for the whole plan.
            run.state = {**run.state, "max_active_parts": ctx.settings.max_active_parts_per_run}
            await self._wait_for_subtasks(db, agent, task, run)
            await bus.commit(db)

    async def _continue_plan(self, ctx: RunContext, setup: RunSetup) -> bool:
        """The saved plan of the attempt this one continues: its finished parts are kept (their
        results go to this run's merge), the others run again. False: nothing to redo."""
        async with ctx.sessionmaker() as db:
            agent = await lock_agent(db, ctx.agent_id)
            task = await lock_task(db, ctx.task_id)
            run = await lock_run(db, ctx.run_id)
            if TaskStatus(task.status) != TaskStatus.RUNNING:
                return True
            old_run = await db.get(AgentRun, uuid.UUID(str(run.state["continue_plan"])))
            assert old_run is not None and old_run.plan is not None
            plan = _plan_of(old_run.plan)
            old_parts = list(
                (
                    await db.execute(
                        select(Task).where(
                            Task.parent_task_id == old_run.task_id,
                            Task.task_type == TaskType.SUBTASK.value,
                        )
                    )
                ).scalars()
            )
            # key → the finished task; earlier continuations' finished parts count too
            done: dict[str, str] = dict((old_run.state or {}).get("carried") or {})
            done |= {
                str(p.extra["key"]): str(p.id)
                for p in old_parts
                if p.status == TaskStatus.COMPLETED.value and (p.extra or {}).get("key")
            }
            for task_id in done.values():
                finished = await db.get(Task, uuid.UUID(task_id))
                sender = await db.get(Agent, finished.agent_id) if finished else None
                if finished is not None and sender is not None:
                    await send_message(
                        db,
                        sender=sender,
                        receiver=agent,
                        message_type="task_result",
                        summary=f"{finished.title}: completed (earlier attempt)",
                        result=finished.result,
                        task_id=finished.id,
                        tree_run=run.id,
                    )
            run.plan = old_run.plan
            run.state = {
                **run.state,
                "carried": done,
                "max_active_parts": ctx.settings.max_active_parts_per_run,
            }
            setup.run.plan, setup.run.state = run.plan, run.state
            redo = await redo_subtasks(
                db,
                orchestrator=agent,
                parent_task=task,
                plan=plan,
                done=done,
                earlier={str(p.extra["key"]): p.agent_id for p in old_parts if p.extra},
            )
            if redo:
                run.phase = "delegating"
                await self._wait_for_subtasks(db, agent, task, run)
            else:  # straight to the merge; a restart must not send the results twice
                run.phase = "aggregating"
            await bus.commit(db)
        return bool(redo)

    async def _wait_for_subtasks(
        self, db: AsyncSession, agent: Agent, task: Task, run: AgentRun
    ) -> None:
        """The plan waits for its parts; the Orchestrator does not: it is free for the next
        task meanwhile (owner: «оркестратор делает сразу несколько задач»). When the parts are
        done the scheduler gives the plan back to it to merge (app/agents/waiting.py)."""
        await set_task_status(db, task, TaskStatus.WAITING, reason=WAITING_FOR_SUBTASKS, run=run)
        if agent.current_task_id == task.id:
            await release_agent(db, agent, to=AgentStatus.IDLE, reason="parts_under_way")

    # --- aggregation -----------------------------------------------------------------------

    async def _aggregate(self, ctx: RunContext, setup: RunSetup, segment_started: float) -> None:
        async with ctx.sessionmaker() as db:
            children = list(
                (
                    await db.execute(
                        select(Task)
                        .where(Task.parent_task_id == ctx.task_id)
                        .order_by(Task.created_at)
                    )
                ).scalars()
            )
            plan = _plan_of(setup.run.plan)
            parts = [c for c in children if c.task_type == TaskType.SUBTASK.value]
            inputs = await inputs_for(db, setup.agent, ctx.run_id)
        # Invariant 10: a plan is completed only when every part is.
        carried = (setup.run.state or {}).get("carried") or {}
        unfinished = [p for p in parts if p.status != TaskStatus.COMPLETED.value]
        if unfinished or not (parts or carried):
            await self._fail_parts(ctx, parts, unfinished, len(carried))
            return

        async with ctx.sessionmaker() as db:
            run = await lock_run(db, ctx.run_id)
            run.phase = "aggregating"
            await bus.commit(db)
        prompt = f"{task_prompt(setup.task)}\n\n{inputs}"
        notes, _ = await self._owner_notes(ctx)  # the parts at work saw their pictures
        if notes:
            prompt += f"\n\n{notes}"
        transcript = [ChatMessage(role="user", content=prompt)]
        spec = plan.spec.render() if plan.spec is not None else ""
        system = with_owner_context(synthesis_system(review=plan.review, spec=spec), setup)
        result = await self._call(ctx, setup, system, transcript, segment_started)
        await self._complete(ctx, result.text)

    async def _fail_parts(
        self, ctx: RunContext, parts: list[Task], unfinished: list[Task], carried: int
    ) -> None:
        """Not every part finished: the plan fails (no merge is paid for), and says which
        parts did what. «Продолжить» runs only the unfinished ones again."""
        total = len(parts) + carried
        lines = [f"- {carried} part(s) completed in an earlier attempt"] if carried else []
        for p in parts:
            reason = (p.error_message or p.status_reason) if p in unfinished else None
            lines.append(f"- {p.title}: {p.status}" + (f" — {reason}" if reason else ""))
        names = ", ".join(f"«{p.title}»" for p in unfinished)
        message = f"{total - len(unfinished)} of {total} parts finished" + (
            f"; not finished: {names}" if names else ""
        )
        await self._fail(
            ctx, "subtasks_failed", message, result="Parts of the plan:\n" + "\n".join(lines)
        )

    async def _owner_notes(self, ctx: RunContext) -> tuple[str, list[str]]:
        """What the owner wrote to the whole task (the parts at work got it too), and the
        pictures with it: read when the Orchestrator plans and when it merges, then the
        inbox is empty."""
        async with ctx.sessionmaker() as db:
            run = await lock_run(db, ctx.run_id)
            inbox = list((run.state or {}).get("owner_inbox") or [])
            notes = [str(m["text"]) for m in inbox]
            if not notes:
                return "", []
            run.state = {**(run.state or {}), "owner_inbox": []}
            await bus.emit(
                db,
                user_id=ctx.user_id,
                type="task.owner_message_read",
                agent_id=ctx.agent_id,
                task_id=ctx.task_id,
                run_id=ctx.run_id,
                payload={"count": len(notes)},
            )
            await bus.commit(db)
        return owner_note(notes), note_pictures(inbox)

    # --- results -----------------------------------------------------------------------------

    async def _complete(self, ctx: RunContext, final: str) -> None:
        async with ctx.sessionmaker() as db:
            run = await lock_run(db, ctx.run_id)
            run.phase = "done"
            await bus.commit(db)
        await super()._complete(ctx, final)
        await self._report_to_chat(ctx)

    async def _fail(
        self,
        ctx: RunContext,
        code: str,
        message: str,
        *,
        error_id: str | None = None,
        result: str | None = None,
    ) -> None:
        await super()._fail(ctx, code, message, error_id=error_id, result=result)
        await self._report_to_chat(ctx)

    async def _report_to_chat(self, ctx: RunContext) -> None:
        """A run handed off from the chat posts its outcome back into that conversation."""
        async with ctx.sessionmaker() as db:
            run = await db.get(AgentRun, ctx.run_id)
            task = await db.get(Task, ctx.task_id)
            if (
                run is None
                or task is None
                or run.conversation_id is None
                or task.parent_task_id is not None
            ):
                return
            if task.status not in (TaskStatus.COMPLETED.value, TaskStatus.FAILED.value):
                return
            exists = await db.execute(
                select(Message.id)
                .where(Message.agent_run_id == run.id, Message.role == "assistant")
                .limit(1)
            )
            if exists.first() is not None:
                return
            now = datetime.now(UTC)
            ok = task.status == TaskStatus.COMPLETED.value
            message = Message(
                conversation_id=run.conversation_id,
                user_id=task.user_id,
                role="assistant",
                content=(task.result or "") if ok else "",
                status="completed" if ok else "failed",
                agent_run_id=run.id,
                provider_kind="agents",
                model="orchestrator",
                error_code=None if ok else task.error_code,
                error_message=None if ok else task.error_message,
                error_id=None if ok else task.error_id,
                completed_at=now,
                created_at=now,
            )
            db.add(message)
            await db.execute(
                update(Conversation)
                .where(Conversation.id == run.conversation_id)
                .values(last_message_at=now)
            )
            await db.flush()
            await bus.emit(
                db,
                user_id=task.user_id,
                type="chat.message_completed",
                run_id=run.id,
                task_id=task.id,
                payload={
                    "conversation_id": str(run.conversation_id),
                    "message": MessageOut.model_validate(message).model_dump(mode="json"),
                },
            )
            await bus.commit(db)


__all__ = ["ModelTarget", "OrchestratorRuntime"]
