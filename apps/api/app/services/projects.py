"""The owner's projects (#128): list, create, rename, merge, delete; star a chat or a task and
move it to a project. moloko itself creates projects and sorts chats into them
(services/project_sorter.py) through the same ``attach`` and ``create``.

A project's name is the same string as ``memories.project``: renaming and merging rewrite the
memory's project too, so what moloko remembers and the project list agree."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound
from app.models.chat import Conversation
from app.models.memory import Memory
from app.models.project import Project
from app.models.task import Task
from app.schemas.projects import ItemKind, PlacementOut, PlacementUpdate, WorkProjectOut
from app.services.audit import AuditService

By = Literal["moloko", "owner"]


def same_name(a: str, b: str) -> bool:
    return a.casefold() == b.casefold()


class ProjectService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.audit = AuditService(db)

    async def _get(self, user_id: uuid.UUID, project_id: uuid.UUID) -> Project:
        project = await self.db.get(Project, project_id)
        if project is None or project.user_id != user_id:
            raise NotFound("Project not found.")
        return project

    async def by_name(self, user_id: uuid.UUID, name: str) -> Project | None:
        rows = await self.db.execute(
            select(Project).where(
                Project.user_id == user_id, func.lower(Project.name) == name.casefold()
            )
        )
        return rows.scalars().first()

    async def list_projects(self, user_id: uuid.UUID) -> list[WorkProjectOut]:
        chats = (
            select(Conversation.project_id, func.count().label("n"))
            .where(Conversation.user_id == user_id, Conversation.project_id.is_not(None))
            .group_by(Conversation.project_id)
            .subquery()
        )
        tasks = (
            select(Task.project_id, func.count().label("n"))
            .where(
                Task.user_id == user_id,
                Task.project_id.is_not(None),
                Task.parent_task_id.is_(None),
            )
            .group_by(Task.project_id)
            .subquery()
        )
        rows = await self.db.execute(
            select(Project, func.coalesce(chats.c.n, 0), func.coalesce(tasks.c.n, 0))
            .outerjoin(chats, chats.c.project_id == Project.id)
            .outerjoin(tasks, tasks.c.project_id == Project.id)
            .where(Project.user_id == user_id)
            .order_by(Project.updated_at.desc(), Project.id)
        )
        return [
            WorkProjectOut.model_validate(p).model_copy(update={"chats": c, "tasks": t})
            for p, c, t in rows.all()
        ]

    async def out(self, user_id: uuid.UUID, project_id: uuid.UUID) -> WorkProjectOut:
        for p in await self.list_projects(user_id):
            if p.id == project_id:
                return p
        raise NotFound("Project not found.")

    async def create(
        self, user_id: uuid.UUID, name: str, description: str = "", *, by: By = "owner"
    ) -> Project:
        if await self.by_name(user_id, name) is not None:
            raise Conflict("A project with this name already exists.")
        project = Project(user_id=user_id, name=name, description=description, created_by=by)
        self.db.add(project)
        await self.db.flush()
        await self._record("project.created", user_id, project.id, {"by": by})
        return project

    async def update(
        self, user_id: uuid.UUID, project_id: uuid.UUID, name: str | None, description: str | None
    ) -> Project:
        project = await self._get(user_id, project_id)
        if name is not None and name != project.name:
            other = await self.by_name(user_id, name)
            if other is not None and other.id != project.id:
                raise Conflict("A project with this name already exists.")
            await self._rename_memory(user_id, project.name, name)
            project.name = name
        if description is not None:
            project.description = description
        project.updated_at = datetime.now(UTC)
        await self._record("project.updated", user_id, project.id, {})
        return project

    async def delete(self, user_id: uuid.UUID, project_id: uuid.UUID) -> None:
        """The project goes; its chats and tasks stay, without a project (the FK sets NULL).
        The memory keeps its project name: it is the owner's knowledge, not a folder."""
        project = await self._get(user_id, project_id)
        await self.db.delete(project)
        await self._record("project.deleted", user_id, project_id, {})

    async def merge(self, user_id: uuid.UUID, project_id: uuid.UUID, into: uuid.UUID) -> Project:
        source = await self._get(user_id, project_id)
        target = await self._get(user_id, into)
        if source.id == target.id:
            raise Conflict("A project cannot be merged into itself.")
        for model in (Conversation, Task):
            await self.db.execute(
                update(model)
                .where(model.user_id == user_id, model.project_id == source.id)
                .values(project_id=target.id)
            )
        await self._rename_memory(user_id, source.name, target.name)
        target.updated_at = datetime.now(UTC)
        await self.db.delete(source)
        await self._record("project.merged", user_id, target.id, {"from": str(source.id)})
        return target

    async def _rename_memory(self, user_id: uuid.UUID, old: str, new: str) -> None:
        await self.db.execute(
            update(Memory)
            .where(Memory.user_id == user_id, Memory.project == old)
            .values(project=new[:100])
        )

    # --- chats and tasks --------------------------------------------------------------

    async def attach(self, chat: Conversation, project: Project | None) -> None:
        """Put a chat (and the tasks started from it) into a project, or take it out."""
        chat.project_id = project.id if project else None
        chat.project_checked_at = chat.project_checked_at or datetime.now(UTC)
        await self.db.execute(
            update(Task)
            .where(
                Task.user_id == chat.user_id,
                Task.extra["conversation_id"].astext == str(chat.id),
            )
            .values(project_id=chat.project_id)
        )
        if project is not None:
            project.updated_at = datetime.now(UTC)

    async def place(
        self, user_id: uuid.UUID, kind: ItemKind, item_id: uuid.UUID, data: PlacementUpdate
    ) -> PlacementOut:
        item: Conversation | Task | None = (
            await self.db.get(Conversation, item_id)
            if kind == "chat"
            else await self.db.get(Task, item_id)
        )
        if item is None or item.user_id != user_id:
            raise NotFound("Not found.")
        if data.starred is not None:
            item.starred_at = (item.starred_at or datetime.now(UTC)) if data.starred else None
        if "project_id" in data.model_fields_set:
            project = await self._get(user_id, data.project_id) if data.project_id else None
            if isinstance(item, Conversation):
                await self.attach(item, project)
            else:
                item.project_id = project.id if project else None
                item.project_checked_at = item.project_checked_at or datetime.now(UTC)
                if project is not None:
                    project.updated_at = datetime.now(UTC)
            await self._record(
                "project.item_moved",
                user_id,
                project.id if project else None,
                {"kind": kind, "item": str(item_id)},
            )
        return PlacementOut(
            kind=kind, id=item.id, project_id=item.project_id, starred_at=item.starred_at
        )

    async def _record(
        self, action: str, user_id: uuid.UUID, project_id: uuid.UUID | None, details: dict[str, str]
    ) -> None:
        await self.audit.record(
            action,
            "success",
            actor_type="user" if details.get("by", "owner") == "owner" else "system",
            actor_id=user_id,
            user_id=user_id,
            resource_type="project",
            resource_id=str(project_id) if project_id else None,
            details=details,
        )
