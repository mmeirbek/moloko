"""Work handed over from a chat posts its outcome back into that conversation.

Any agent's top-level run that a chat started (the Orchestrator's, or one agent's after
«@Кодер …») ends with its answer — or its failure — as an assistant message linked to the
run, so the work and its result stay in the one chat where the owner asked for it."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.state import AgentType, TaskStatus
from app.events import bus
from app.models.agent import Agent, AgentRun
from app.models.chat import Conversation, Message
from app.models.task import Task
from app.schemas.chat import MessageOut


async def report_to_chat(
    sessionmaker: async_sessionmaker[AsyncSession], run_id: uuid.UUID, task_id: uuid.UUID
) -> None:
    """Once per run: nothing when the run is not from a chat, is a part of a plan, has not
    finished, or has already reported."""
    async with sessionmaker() as db:
        run = await db.get(AgentRun, run_id)
        task = await db.get(Task, task_id)
        if run is None or task is None or run.conversation_id is None or task.parent_task_id:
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
        agent = await db.get(Agent, task.agent_id) if task.agent_id else None
        orchestrator = agent is None or agent.agent_type == AgentType.ORCHESTRATOR.value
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
            model="orchestrator" if orchestrator or agent is None else agent.name,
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
