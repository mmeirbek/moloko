"""Personal access tokens for the IDE bridge (Sprint 17). Session-protected."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Response, status
from sqlalchemy import select

from app.api.deps import CurrentAuth, DbSession
from app.core.errors import NotFound
from app.ide.tokens import create_token
from app.models.ide import AccessToken
from app.schemas.ide import TokenCreate, TokenCreated, TokenOut
from app.services.audit import AuditService

router = APIRouter(prefix="/tokens", tags=["ide"])


@router.get("", response_model=list[TokenOut])
async def list_tokens(ctx: CurrentAuth, db: DbSession) -> list[TokenOut]:
    rows = await db.execute(
        select(AccessToken)
        .where(AccessToken.user_id == ctx.user.id)
        .order_by(AccessToken.created_at.desc())
    )
    return [TokenOut.model_validate(r) for r in rows.scalars()]


@router.post("", response_model=TokenCreated, status_code=status.HTTP_201_CREATED)
async def new_token(body: TokenCreate, ctx: CurrentAuth, db: DbSession) -> TokenCreated:
    row, token = await create_token(db, ctx.user.id, body.name)
    await AuditService(db).record(
        "token.created",
        "success",
        actor_type="user",
        actor_id=ctx.user.id,
        user_id=ctx.user.id,
        resource_type="access_token",
        resource_id=str(row.id),
    )
    await db.commit()
    await db.refresh(row)
    return TokenCreated(**TokenOut.model_validate(row).model_dump(), token=token)


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke")
async def revoke(token_id: uuid.UUID, ctx: CurrentAuth, db: DbSession) -> Response:
    row = await db.get(AccessToken, token_id)
    if row is None or row.user_id != ctx.user.id:
        raise NotFound("Token not found.")
    if row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
        await AuditService(db).record(
            "token.revoked",
            "success",
            actor_type="user",
            actor_id=ctx.user.id,
            user_id=ctx.user.id,
            resource_type="access_token",
            resource_id=str(row.id),
        )
        await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
