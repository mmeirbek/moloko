"""The owner's projects (#128), favourites and moving a chat or task into a project."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentAuth, DbSession
from app.schemas.projects import (
    ItemKind,
    PlacementOut,
    PlacementUpdate,
    ProjectCreate,
    ProjectMerge,
    ProjectOut,
    ProjectUpdate,
)
from app.services.projects import ProjectService

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectOut], summary="Projects, newest activity first")
async def list_projects(ctx: CurrentAuth, db: DbSession) -> list[ProjectOut]:
    return await ProjectService(db).list_projects(ctx.user.id)


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(body: ProjectCreate, ctx: CurrentAuth, db: DbSession) -> ProjectOut:
    service = ProjectService(db)
    project = await service.create(ctx.user.id, body.name, body.description)
    await db.commit()
    return await service.out(ctx.user.id, project.id)


@router.patch("/{project_id}", response_model=ProjectOut, summary="Rename or describe")
async def update_project(
    project_id: uuid.UUID, body: ProjectUpdate, ctx: CurrentAuth, db: DbSession
) -> ProjectOut:
    service = ProjectService(db)
    await service.update(ctx.user.id, project_id, body.name, body.description)
    await db.commit()
    return await service.out(ctx.user.id, project_id)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(project_id: uuid.UUID, ctx: CurrentAuth, db: DbSession) -> Response:
    """Its chats and tasks stay, without a project."""
    await ProjectService(db).delete(ctx.user.id, project_id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{project_id}/merge", response_model=ProjectOut, summary="Merge into another")
async def merge_project(
    project_id: uuid.UUID, body: ProjectMerge, ctx: CurrentAuth, db: DbSession
) -> ProjectOut:
    service = ProjectService(db)
    target = await service.merge(ctx.user.id, project_id, body.into)
    await db.commit()
    return await service.out(ctx.user.id, target.id)


@router.patch(
    "/items/{kind}/{item_id}",
    response_model=PlacementOut,
    summary="Star a chat or task, or move it to a project",
)
async def place_item(
    kind: ItemKind, item_id: uuid.UUID, body: PlacementUpdate, ctx: CurrentAuth, db: DbSession
) -> PlacementOut:
    out = await ProjectService(db).place(ctx.user.id, kind, item_id, body)
    await db.commit()
    return out
