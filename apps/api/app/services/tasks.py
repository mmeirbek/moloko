"""Task Manager (spec 9): create, assign, start, cancel, retry, history."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.engine import (
    agent_payload,
    lock_agent,
    lock_run,
    lock_task,
    release_agent,
    set_agent_status,
    set_task_status,
    task_payload,
)
from app.agents.state import (
    ACTIVE_TASK,
    TERMINAL_TASK,
    AgentStatus,
    AgentType,
    InvalidTransition,
    TaskStatus,
    TaskType,
)
from app.core.config import Settings, get_settings
from app.core.errors import Conflict, NotFound
from app.events import bus
from app.models.agent import Agent, AgentRun, AgentTurn
from app.models.event import AgentEvent
from app.models.task import Task
from app.schemas.common import decode_cursor, encode_cursor
from app.schemas.tasks import TaskCreate, TaskFilter, TaskUpdate
from app.services.approvals import cancel_pending_for_task
from app.services.audit import AuditService
from app.services.system import ensure_engine_running
from app.tasks.queue import TaskEnqueuer


class AgentBusy(Conflict):
    code = "agent_busy"
    message = "This agent is already working on a task."


class AgentArchived(Conflict):
    code = "agent_archived"
    message = "This agent was deleted."


_FILTERS: dict[str, list[str]] = {
    "active": [s.value for s in ACTIVE_TASK],
    "completed": [TaskStatus.COMPLETED.value],
    "failed": [TaskStatus.FAILED.value],
    "cancelled": [TaskStatus.CANCELLED.value],
}


class TaskService:
    def __init__(
        self, db: AsyncSession, queue: TaskEnqueuer | None, settings: Settings | None = None
    ) -> None:
        self.db = db
        self.queue = queue
        self.settings = settings
        self.audit = AuditService(db)

    async def get(self, user_id: uuid.UUID, task_id: uuid.UUID) -> Task:
        task = await self.db.get(Task, task_id)
        if task is None or task.user_id != user_id:
            raise NotFound("Task not found.")
        return task

    async def list_tasks(
        self,
        user_id: uuid.UUID,
        *,
        status: TaskFilter,
        q: str | None,
        agent_id: uuid.UUID | None,
        parent_task_id: uuid.UUID | None,
        include_subtasks: bool,
        limit: int,
        cursor: str | None,
        starred: bool = False,
        project_id: uuid.UUID | None = None,
    ) -> tuple[list[Task], str | None]:
        query = select(Task).where(Task.user_id == user_id)
        if starred:
            query = query.where(Task.starred_at.is_not(None))
        if project_id is not None:
            query = query.where(Task.project_id == project_id)
        if status != "all":
            query = query.where(Task.status.in_(_FILTERS[status]))
        if q:
            pattern = f"%{q.replace('%', r'\%').replace('_', r'\_')}%"
            query = query.where(or_(Task.title.ilike(pattern), Task.description.ilike(pattern)))
        if agent_id is not None:
            query = query.where(Task.agent_id == agent_id)
        if parent_task_id is not None:
            query = query.where(Task.parent_task_id == parent_task_id)
        elif not include_subtasks:
            query = query.where(Task.parent_task_id.is_(None))
        if cursor:
            at, tid = decode_cursor(cursor)
            query = query.where(
                or_(Task.created_at < at, and_(Task.created_at == at, Task.id < tid))
            )
        rows = list(
            (
                await self.db.execute(
                    query.order_by(Task.created_at.desc(), Task.id.desc()).limit(limit + 1)
                )
            ).scalars()
        )
        next_cursor = None
        if len(rows) > limit:
            rows = rows[:limit]
            next_cursor = encode_cursor(rows[-1].created_at, rows[-1].id)
        return rows, next_cursor

    async def subtasks(self, task_id: uuid.UUID) -> list[Task]:
        rows = await self.db.execute(
            select(Task).where(Task.parent_task_id == task_id).order_by(Task.created_at)
        )
        return list(rows.scalars())

    async def run_of(self, task: Task) -> AgentRun | None:
        return await self.db.get(AgentRun, task.run_id) if task.run_id else None

    async def events(
        self, user_id: uuid.UUID, task_id: uuid.UUID, *, limit: int
    ) -> list[AgentEvent]:
        task = await self.get(user_id, task_id)
        conditions = [AgentEvent.task_id == task.id]
        if task.run_id:
            conditions.append(AgentEvent.run_id == task.run_id)
        rows = await self.db.execute(
            select(AgentEvent)
            .where(AgentEvent.user_id == user_id, or_(*conditions))
            .order_by(AgentEvent.seq)
            .limit(limit)
        )
        return list(rows.scalars())

    async def turns(self, user_id: uuid.UUID, task_id: uuid.UUID) -> list[AgentTurn]:
        """The turns of the task's run, in order (sprint 22)."""
        task = await self.get(user_id, task_id)
        if task.run_id is None:
            return []
        rows = await self.db.execute(
            select(AgentTurn).where(AgentTurn.run_id == task.run_id).order_by(AgentTurn.ordinal)
        )
        return list(rows.scalars())

    # --- create / edit -------------------------------------------------------------------

    async def _agent_for(self, user_id: uuid.UUID, agent_id: uuid.UUID) -> Agent:
        agent = await self.db.get(Agent, agent_id)
        if agent is None or agent.user_id != user_id:
            raise NotFound("Agent not found.")
        if agent.archived_at is not None:
            raise AgentArchived()
        return agent

    async def create(self, user_id: uuid.UUID, data: TaskCreate) -> Task:
        if data.agent_id is not None:
            await self._agent_for(user_id, data.agent_id)
        task = Task(
            user_id=user_id,
            title=data.title,
            description=data.description,
            task_type=TaskType.USER.value,
            status=TaskStatus.CREATED.value,
            priority=data.priority,
            deadline=data.deadline,
            agent_id=data.agent_id,
            created_by="user",
            depends_on=[],
            extra={},
        )
        self.db.add(task)
        await self.db.flush()
        if data.attachment_ids:  # before it starts: its first turn sees them
            from app.services.task_files import copy_chat_files  # task_files → tasks

            settings = self.settings or get_settings()
            await copy_chat_files(self.db, settings, user_id, task, data.attachment_ids)
        await bus.emit(
            self.db,
            user_id=user_id,
            type="task.created",
            task_id=task.id,
            agent_id=task.agent_id,
            payload={"task": task_payload(task)},
        )
        await bus.commit(self.db)
        if data.start and data.agent_id is not None:
            task, _ = await self.start(user_id, task.id)
        return task

    async def update(self, user_id: uuid.UUID, task_id: uuid.UUID, data: TaskUpdate) -> Task:
        task = await lock_task(self.db, task_id)
        if task.user_id != user_id:
            raise NotFound("Task not found.")
        if TaskStatus(task.status) not in ACTIVE_TASK:
            raise InvalidTransition("A finished task cannot be edited.")
        fields = data.model_fields_set
        if data.title is not None:
            task.title = data.title
        if data.description is not None:
            task.description = data.description
        if data.priority is not None:
            task.priority = data.priority
        if "deadline" in fields:
            task.deadline = data.deadline
        if "agent_id" in fields:
            if TaskStatus(task.status) != TaskStatus.CREATED:
                raise InvalidTransition("The agent can only be changed before the task starts.")
            if data.agent_id is not None:
                await self._agent_for(user_id, data.agent_id)
            task.agent_id = data.agent_id
        task.updated_at = datetime.now(UTC)
        await bus.emit(
            self.db,
            user_id=user_id,
            type="task.updated",
            task_id=task.id,
            agent_id=task.agent_id,
            run_id=task.run_id,
            payload={"reason": "edited", "task": task_payload(task)},
        )
        await bus.commit(self.db)
        return task

    # --- lifecycle -----------------------------------------------------------------------

    async def start(
        self,
        user_id: uuid.UUID,
        task_id: uuid.UUID,
        *,
        parent_run_id: uuid.UUID | None = None,
        conversation_id: uuid.UUID | None = None,
        enqueue: bool = True,
    ) -> tuple[Task, AgentRun | None]:
        """created → queued: reserve the agent, create the run, enqueue the job. A busy agent
        (an Orchestrator with all its plans under way) does not refuse the task: it waits in
        line and starts by itself when the agent is free (app/agents/waiting.py) — then the
        run is None."""
        from app.agents.waiting import put_in_line

        await ensure_engine_running(self.db, user_id)
        task = await lock_task(self.db, task_id)
        if task.user_id != user_id:
            raise NotFound("Task not found.")
        if conversation_id is not None:
            # The chat it came from: the owner's work list shows that chat, not the task twice.
            task.extra = {**(task.extra or {}), "conversation_id": str(conversation_id)}
        try:
            run = await prepare_start(
                self.db, task, parent_run_id=parent_run_id, conversation_id=conversation_id
            )
        except AgentBusy:
            if TaskStatus(task.status) != TaskStatus.CREATED or parent_run_id is not None:
                raise
            await put_in_line(self.db, task)
            await self.audit.record(
                "task.waiting_for_agent",
                "success",
                actor_type="user",
                actor_id=user_id,
                user_id=user_id,
                resource_type="task",
                resource_id=str(task.id),
                details={"agent_id": str(task.agent_id)},
            )
            await bus.commit(self.db)
            return task, None
        await self.audit.record(
            "agent.run_started",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="task",
            resource_id=str(task.id),
            details={"agent_id": str(task.agent_id), "run_id": str(run.id)},
        )
        await bus.commit(self.db)
        if enqueue and self.queue is not None:
            await self.queue.enqueue_task(task.id)
        return task, run

    async def cancel(
        self, user_id: uuid.UUID, task_id: uuid.UUID, *, reason: str = "cancelled_by_user"
    ) -> Task:
        task = await lock_task(self.db, task_id)
        if task.user_id != user_id:
            raise NotFound("Task not found.")
        await self._cancel_tree(task, reason)
        await self.audit.record(
            "task.cancelled",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="task",
            resource_id=str(task.id),
            details={"reason": reason},
        )
        await bus.commit(self.db)
        await after_cancel(self.db, self.queue, user_id)
        return task

    async def _cancel_tree(self, task: Task, reason: str) -> None:
        if TaskStatus(task.status) not in ACTIVE_TASK:
            raise InvalidTransition("This task is already finished.")
        for child in await self.subtasks(task.id):
            if TaskStatus(child.status) in ACTIVE_TASK:
                await self._cancel_tree(await lock_task(self.db, child.id), "parent_cancelled")
        run = await self.run_of(task)
        await set_task_status(self.db, task, TaskStatus.CANCELLED, reason=reason, run=run)
        await cancel_pending_for_task(self.db, task.id)
        if task.agent_id:
            agent = await lock_agent(self.db, task.agent_id)
            if agent.current_task_id == task.id:
                await release_agent(self.db, agent, to=AgentStatus.IDLE, reason=reason)

    async def retry(
        self,
        user_id: uuid.UUID,
        task_id: uuid.UUID,
        *,
        start: bool = True,
        after_result: bool = False,
    ) -> Task:
        """failed/cancelled → a NEW task (attempt + 1); the old one keeps its history.
        ``after_result``: also a completed one (a reply in its chat, continue_from_stop)."""
        old = await self.get(user_id, task_id)
        allowed = {TaskStatus.FAILED, TaskStatus.CANCELLED}
        if after_result:
            allowed.add(TaskStatus.COMPLETED)
        if TaskStatus(old.status) not in allowed:
            raise InvalidTransition("Only failed or cancelled tasks can be retried.")
        if old.parent_task_id is not None:
            raise InvalidTransition("Retry the parent task instead of a subtask.")
        task = Task(
            user_id=user_id,
            title=old.title,
            description=old.description,
            task_type=old.task_type,
            status=TaskStatus.CREATED.value,
            priority=old.priority,
            deadline=old.deadline,
            agent_id=old.agent_id,
            attempt=old.attempt + 1,
            retry_of_id=old.id,
            created_by="user",
            depends_on=[],
            # "Start over" works from scratch: a fresh workspace, not the stopped attempt's.
            extra={
                k: v
                for k, v in (old.extra or {}).items()
                if k
                not in (
                    "continued_from",
                    "workspace_task_id",
                    "continuation",
                    "continue_plan",
                    "in_line_since",
                    "chat_message_id",
                )
            },
        )
        self.db.add(task)
        await self.db.flush()
        if not after_result and (old.extra or {}).get("files"):
            # from scratch, but with the files the owner gave it (a fresh folder)
            from app.services.task_files import copy_task_files  # task_files → tasks

            await copy_task_files(self.db, self.settings or get_settings(), old, task)
        await bus.emit(
            self.db,
            user_id=user_id,
            type="task.created",
            task_id=task.id,
            agent_id=task.agent_id,
            payload={"task": task_payload(task), "retry_of": str(old.id)},
        )
        await bus.commit(self.db)
        if task.agent_id is not None and start:
            task, _ = await self.start(user_id, task.id)
        return task

    async def continue_from_stop(
        self,
        user_id: uuid.UUID,
        task_id: uuid.UUID,
        instruction: str | None = None,
        pictures: list[str] | None = None,
    ) -> Task:
        """A finished task → a NEW attempt that starts from the old run's saved progress (its
        conversation with the model, tool results included) instead of from scratch. Failed or
        cancelled: steps already done are not repeated and the agent is told why it stopped.
        Completed: the owner replied to the result in the task's chat (``instruction`` is
        required) and the agent goes on from its answer. An agent without a saved
        conversation (the Orchestrator) gets the chat so far in its task text instead; a failed or
        cancelled plan keeps its saved plan and finished parts (``continue_plan``)."""
        old = await self.get(user_id, task_id)
        status = TaskStatus(old.status)
        if status not in (TaskStatus.FAILED, TaskStatus.CANCELLED, TaskStatus.COMPLETED):
            raise InvalidTransition("Only a finished task can be continued.")
        if old.parent_task_id is not None:
            raise InvalidTransition("Continue the parent task instead of a subtask.")
        reply = (instruction or "").strip()
        if status == TaskStatus.COMPLETED and not reply:
            raise InvalidTransition("The task is done — write what to do next.")
        # the owner's photos with the reply: in the same folder the new attempt works in
        pictures = await self._pictures(old, pictures or [])
        old_run = await self.db.get(AgentRun, old.run_id) if old.run_id else None
        saved = (old_run.state or {}).get("messages") if old_run else None
        task = await self.retry(user_id, task_id, start=False, after_result=True)
        extra: dict[str, Any] = {
            **(task.extra or {}),
            "continued_from": str(old.id),
            # the files are part of where it stopped: keep working in the same folder
            "workspace_task_id": str((old.extra or {}).get("workspace_task_id") or old.id),
        }
        if reply:  # the task's chat: the answer it gave (if any) and the owner's reply
            settings = self.settings or get_settings()
            limit = settings.task_followup_answer_max_chars
            turns = [t for t in (old.extra or {}).get("follow_ups") or [] if isinstance(t, dict)]
            answer = (old.result or "")[:limit] if status == TaskStatus.COMPLETED else ""
            turns.append({"answer": answer, "reply": reply[:4000], "after": old.status})
            extra["follow_ups"] = turns[-settings.task_followup_turns :]
        if pictures:  # a fresh run sees every picture of the task's chat in its first turn
            extra["pictures"] = [*extra.get("pictures", []), *pictures]
            extra["files"] = list(dict.fromkeys([*extra.get("files", []), *pictures]))
        if (
            old_run is not None
            and status != TaskStatus.COMPLETED
            and await _has_parts(self.db, old)
        ):
            # a plan: the same plan goes on, only the parts that did not finish run again
            extra["continue_plan"] = str(old_run.id)
        elif old_run is not None and saved and old.agent_id is not None:
            # it goes on from the old run's conversation (set when the run is created, also
            # after waiting in line for its agent); otherwise a fresh run that knows the chat
            extra["continuation"] = {
                "run": str(old_run.id),
                "instruction": instruction,
                "pictures": pictures,
            }
        task.extra = extra
        if "continuation" not in extra and "continue_plan" not in extra:
            if task.agent_id is not None:
                task, _ = await self.start(user_id, task.id)
            else:
                await bus.commit(self.db)
            return task
        await self.audit.record(
            "task.continued",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="task",
            resource_id=str(task.id),
            details={"from_task": str(old.id), "with_instruction": bool(instruction)},
        )
        await bus.commit(self.db)
        task, _ = await self.start(user_id, task.id)
        return task

    async def _pictures(self, task: Task, paths: list[str]) -> list[str]:
        """The owner's pictures for a message to ``task``, checked against its folder."""
        if not paths:
            return []
        from app.services.task_pictures import picture_paths
        from app.services.workspaces import workspace_dir, workspace_for_task

        settings = self.settings or get_settings()
        workspace = await workspace_for_task(self.db, settings, task.id)
        root = workspace_dir(settings, workspace.id)
        return picture_paths(root, paths, settings.chat_images_per_request)

    async def message_agent(
        self,
        user_id: uuid.UUID,
        task_id: uuid.UUID,
        text: str,
        pictures: list[str] | None = None,
    ) -> Task:
        """The owner writes to the task at any time before it finishes. The note waits and the
        agent reads it before its next step (also after a pause or an approval); a task still
        waiting in line gets it when it starts. An Orchestrator's task passes it on to the
        parts at work and reads it itself when it plans and when it merges."""
        task = await lock_task(self.db, task_id)
        if task.user_id != user_id:
            raise NotFound("Task not found.")
        if TaskStatus(task.status) in TERMINAL_TASK:
            raise InvalidTransition("The task has finished — continue it instead.")
        if not text.strip():
            raise InvalidTransition("The message is empty.")
        note: dict[str, Any] = {"text": text, "at": datetime.now(UTC).isoformat()}
        if checked := await self._pictures(task, pictures or []):
            note["pictures"] = checked  # the parts share the folder: the same paths
        await deliver_note(self.db, task, note)
        agent = await self.db.get(Agent, task.agent_id) if task.agent_id else None
        if agent is not None and agent.agent_type == AgentType.ORCHESTRATOR.value:
            parts = (
                await self.db.execute(
                    select(Task)
                    .where(Task.parent_task_id == task.id, Task.status.in_(_UNFINISHED))
                    .order_by(Task.created_at)
                )
            ).scalars()
            for part in parts:
                await deliver_note(self.db, await lock_task(self.db, part.id), note)
        await bus.emit(
            self.db,
            user_id=user_id,
            type="task.owner_message",
            task_id=task.id,
            agent_id=task.agent_id,
            run_id=task.run_id,
            payload={"text": text, "delivered": False},
        )
        await bus.commit(self.db)
        return task


_UNFINISHED = tuple(s.value for s in ACTIVE_TASK)


async def deliver_note(db: AsyncSession, task: Task, note: dict[str, Any]) -> None:
    """Put an owner note where the task's agent reads it: its run's inbox, or — for a task
    that has not started (e.g. waiting in line) — the task, moved into the run at start."""
    if task.run_id is None:
        extra = dict(task.extra or {})
        extra["pending_inbox"] = [*extra.get("pending_inbox", []), note]
        task.extra = extra
        return
    run = await lock_run(db, task.run_id)
    inbox = list((run.state or {}).get("owner_inbox", []))
    inbox.append(note)
    run.state = {**(run.state or {}), "owner_inbox": inbox}


async def after_cancel(db: AsyncSession, queue: TaskEnqueuer | None, user_id: uuid.UUID) -> None:
    """Questions between agents (agent_ask): a cancelled question answers its asker with an
    error, a cancelled asker frees the agents it asked; plans whose parts ended or whose agents
    are free move on; the freed agent takes the next task waiting in line for it — now, not
    at the next sweep."""
    from app.agents import waiting
    from app.agents.team import after_change  # team → tasks at import time
    from app.orchestrator import scheduler  # scheduler → tasks at import time

    await after_change(db, queue, user_id)
    await scheduler.after_change(db, queue, user_id)
    await waiting.after_change(db, queue, user_id)


async def prepare_start(
    db: AsyncSession,
    task: Task,
    *,
    parent_run_id: uuid.UUID | None = None,
    conversation_id: uuid.UUID | None = None,
) -> AgentRun:
    """Inside the caller's transaction (task row locked): reserve the agent, create the
    run, move the task to ``queued``. The caller commits and then enqueues."""
    if task.agent_id is None:
        raise InvalidTransition("Assign an agent before starting the task.")
    from app.agents.waiting import has_room

    agent = await lock_agent(db, task.agent_id)
    if agent.archived_at is not None:
        raise AgentArchived()
    if not await has_room(db, agent, task):
        raise AgentBusy()
    if agent.agent_type != AgentType.SUBAGENT.value and AgentStatus(agent.status) in (
        AgentStatus.FAILED,
        AgentStatus.COMPLETED,
    ):
        await set_agent_status(db, agent, AgentStatus.IDLE, reason="new_task")
    run = AgentRun(
        user_id=task.user_id,
        agent_id=agent.id,
        task_id=task.id,
        status=TaskStatus.QUEUED.value,
        parent_run_id=parent_run_id,
        conversation_id=conversation_id,
        state={},
        usage={},
    )
    db.add(run)
    await db.flush()
    await _continue_from(db, task, run)
    _take_pending_notes(task, run)
    task.run_id = run.id
    agent.current_task_id = task.id
    if agent.agent_type == AgentType.ORCHESTRATOR.value:
        agent.run_id = run.id  # the root run of everything this orchestrator delegates
    # Reserved but still idle until a worker picks the run up: clients must see it as busy now,
    # or a second "Start" in that window is refused with "agent busy".
    await bus.emit(
        db,
        user_id=agent.user_id,
        type="agent.updated",
        agent_id=agent.id,
        task_id=task.id,
        run_id=run.id,
        payload={"changed": ["current_task_id"], "agent": agent_payload(agent)},
    )
    await set_task_status(db, task, TaskStatus.QUEUED, reason="started", run=run)
    return run


async def _has_parts(db: AsyncSession, task: Task) -> bool:
    """The task is a plan that gave out parts (an Orchestrator's delegated plan)."""
    row = await db.execute(
        select(Task.id)
        .where(Task.parent_task_id == task.id, Task.task_type == TaskType.SUBTASK.value)
        .limit(1)
    )
    return row.first() is not None


def _take_pending_notes(task: Task, run: AgentRun) -> None:
    """Notes the owner wrote while the task waited go to the run's inbox: the agent reads
    them before its first step."""
    extra = dict(task.extra or {})
    pending = extra.pop("pending_inbox", None)
    if not pending:
        return
    task.extra = extra
    inbox = list((run.state or {}).get("owner_inbox", []))
    run.state = {**(run.state or {}), "owner_inbox": [*inbox, *pending]}


async def _continue_from(db: AsyncSession, task: Task, run: AgentRun) -> None:
    """A continued attempt (``extra.continuation``, set by continue_from_stop) starts from
    the old run's conversation — set here, before the run is enqueued, also when the task
    waited in line for its agent."""
    from app.runtimes.native import (  # runtime → tasks at import time
        continuation_messages,
        note_pictures,
    )

    if (task.extra or {}).get("continue_plan"):  # a plan goes on (orchestrator/runtime.py)
        run.phase = "continue_plan"
        run.state = {**(run.state or {}), "continue_plan": task.extra["continue_plan"]}
        return
    plan = (task.extra or {}).get("continuation")
    if not isinstance(plan, dict) or not plan.get("run"):
        return
    old_run = await db.get(AgentRun, uuid.UUID(str(plan["run"])))
    old = await db.get(Task, old_run.task_id) if old_run is not None else None
    saved = (old_run.state or {}).get("messages") if old_run is not None else None
    if old_run is None or old is None or not saved:
        return
    run.state = {
        **(run.state or {}),
        "messages": continuation_messages(
            saved,
            old.status,
            old.error_code,
            old.error_message,
            plan.get("instruction"),
            [str(m["text"]) for m in old_run.state.get("owner_inbox", [])],
            [
                *[str(p) for p in plan.get("pictures") or []],
                *note_pictures(old_run.state.get("owner_inbox", [])),
            ],
        ),
        "continued_from_run": str(old_run.id),
    }
