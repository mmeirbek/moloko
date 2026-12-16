"""The short plan an agent keeps while it works on a task (owner request: a checklist on the
task page, like Claude Code's todo list).

Native agents write it with the ``plan_update`` tool; the agent-CLI adapters map Claude Code's
TodoWrite and Codex's plan updates into it. Each update replaces the whole list and writes a
``task.updated`` event in the same transaction, so the page follows it live and a reload shows
what is stored. It is the owner's view only: it never changes the task's status.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.engine import lock_task, progress_task_payload, utcnow
from app.agents.state import TERMINAL_TASK, TaskStatus
from app.events import bus
from app.models.task import Task

MAX_ITEMS = 20
MAX_TEXT = 200
STATUSES = ("pending", "in_progress", "done")


def clamp(items: Iterable[tuple[str, str]]) -> list[dict[str, str]]:
    """(text, status) pairs from an agent CLI's stream as a bounded checklist: blank lines and
    unknown statuses dropped, texts and the list cut to the limits."""
    out: list[dict[str, str]] = []
    for text, status in items:
        text = " ".join(str(text).split())[:MAX_TEXT]
        if text and status in STATUSES:
            out.append({"text": text, "status": status})
    return out[:MAX_ITEMS]


async def set_checklist(db: AsyncSession, task: Task, items: list[dict[str, str]]) -> bool:
    """Store the task's checklist (the task row locked by the caller). Nothing changes for the
    same list or a finished task. Returns whether it changed."""
    if TaskStatus(task.status) in TERMINAL_TASK or list(task.checklist or []) == items:
        return False
    task.checklist = items
    task.updated_at = utcnow()
    await bus.emit(
        db,
        user_id=task.user_id,
        type="task.updated",
        agent_id=task.agent_id,
        task_id=task.id,
        run_id=task.run_id,
        payload={"checklist": items, "task": progress_task_payload(task)},
    )
    return True


async def save_checklist(
    sessionmaker: async_sessionmaker[AsyncSession], task_id: uuid.UUID, items: list[dict[str, Any]]
) -> bool:
    async with sessionmaker() as db:
        task = await lock_task(db, task_id)
        changed = await set_checklist(db, task, items)
        await bus.commit(db)
    return changed
