"""Artifacts: pages agents and the chat make for the owner (services/artifacts.py)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import CurrentAuth, DbSession, SettingsDep
from app.schemas.artifacts import ArtifactOut, ArtifactVersionOut
from app.services.artifacts import VIEW_HEADERS, ArtifactService, Origin, view_document

router = APIRouter(prefix="/artifacts", tags=["artifacts"])


@router.get("", response_model=list[ArtifactOut], summary="Artifacts, newest change first")
async def list_artifacts(
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    archived: bool = False,
    task_id: Annotated[
        uuid.UUID | None, Query(description="Only those with a version made in this task")
    ] = None,
    conversation_id: Annotated[
        uuid.UUID | None, Query(description="Only those with a version made in this chat")
    ] = None,
) -> list[ArtifactOut]:
    # In a task or chat the card stays after archiving: it shows as archived there.
    scoped = task_id is not None or conversation_id is not None
    return await ArtifactService(db, settings).list_artifacts(
        ctx.user.id,
        archived=None if scoped else archived,
        task_id=task_id,
        conversation_id=conversation_id,
    )


@router.get("/{artifact_id}", response_model=ArtifactOut)
async def get_artifact(
    artifact_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ArtifactOut:
    return await ArtifactService(db, settings).out(ctx.user.id, artifact_id)


@router.get("/{artifact_id}/versions/{version}", response_model=ArtifactVersionOut)
async def get_artifact_version(
    artifact_id: uuid.UUID, version: int, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ArtifactVersionOut:
    _, row = await ArtifactService(db, settings).version(ctx.user.id, artifact_id, version)
    return ArtifactVersionOut.model_validate(row)


@router.get(
    "/{artifact_id}/versions/{version}/view",
    summary="The version as a document for a sandboxed frame (strict CSP, no network)",
    response_class=Response,
    responses={200: {"content": {"text/html": {}, "text/plain": {}}}},
)
async def view_artifact_version(
    artifact_id: uuid.UUID, version: int, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> Response:
    artifact, row = await ArtifactService(db, settings).version(ctx.user.id, artifact_id, version)
    media_type, body = view_document(artifact.kind, row.content)
    return Response(content=body, media_type=media_type, headers=VIEW_HEADERS)


@router.post("/{artifact_id}/archive", response_model=ArtifactOut)
async def archive_artifact(
    artifact_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ArtifactOut:
    return await _set_archived(artifact_id, True, ctx, db, settings)


@router.post("/{artifact_id}/restore", response_model=ArtifactOut)
async def restore_artifact(
    artifact_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ArtifactOut:
    return await _set_archived(artifact_id, False, ctx, db, settings)


async def _set_archived(
    artifact_id: uuid.UUID, archived: bool, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ArtifactOut:
    service = ArtifactService(db, settings)
    await service.set_archived(ctx.user.id, artifact_id, archived, Origin("user"))
    await service.commit()
    return await service.out(ctx.user.id, artifact_id)
