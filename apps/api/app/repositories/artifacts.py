from __future__ import annotations

import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.models.artifact import Artifact, ArtifactVersion
from app.models.task import Task


class ArtifactRepository:
    """Every read is scoped to the owner: another user's artifact is simply not there."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get(
        self, user_id: uuid.UUID, artifact_id: uuid.UUID, *, for_update: bool = False
    ) -> Artifact | None:
        query = select(Artifact).where(Artifact.id == artifact_id, Artifact.user_id == user_id)
        if for_update:
            query = query.with_for_update()
        return (await self.db.execute(query)).scalar_one_or_none()

    async def find(
        self,
        user_id: uuid.UUID,
        *,
        archived: bool | None = False,
        task_id: uuid.UUID | None = None,
        conversation_id: uuid.UUID | None = None,
        limit: int = 200,
    ) -> list[Artifact]:
        query = select(Artifact).where(Artifact.user_id == user_id)
        if archived is not None:
            query = query.where(
                Artifact.archived_at.is_not(None) if archived else Artifact.archived_at.is_(None)
            )
        if task_id is not None or conversation_id is not None:
            made = select(ArtifactVersion.artifact_id).where(ArtifactVersion.user_id == user_id)
            if task_id is not None:  # the task and its parts (subtasks)
                parts = select(Task.id).where(
                    Task.user_id == user_id, Task.parent_task_id == task_id
                )
                made = made.where(
                    or_(ArtifactVersion.task_id == task_id, ArtifactVersion.task_id.in_(parts))
                )
            if conversation_id is not None:
                made = made.where(ArtifactVersion.conversation_id == conversation_id)
            query = query.where(Artifact.id.in_(made))
        query = query.order_by(Artifact.updated_at.desc(), Artifact.id).limit(limit)
        return list((await self.db.execute(query)).scalars())

    async def versions(
        self, user_id: uuid.UUID, artifact_ids: list[uuid.UUID]
    ) -> list[ArtifactVersion]:
        """Versions of these artifacts without loading their content, oldest first."""
        if not artifact_ids:
            return []
        rows = await self.db.execute(
            select(ArtifactVersion)
            .options(defer(ArtifactVersion.content, raiseload=True))
            .where(
                ArtifactVersion.user_id == user_id, ArtifactVersion.artifact_id.in_(artifact_ids)
            )
            .order_by(ArtifactVersion.artifact_id, ArtifactVersion.version)
        )
        return list(rows.scalars())

    async def version(
        self, user_id: uuid.UUID, artifact_id: uuid.UUID, version: int
    ) -> ArtifactVersion | None:
        rows = await self.db.execute(
            select(ArtifactVersion)
            .where(
                ArtifactVersion.user_id == user_id,
                ArtifactVersion.artifact_id == artifact_id,
                ArtifactVersion.version == version,
            )
            # Overrides a content-less copy ``versions`` may have put in the session.
            .execution_options(populate_existing=True)
        )
        return rows.scalar_one_or_none()
