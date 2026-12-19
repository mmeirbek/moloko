from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import FileResponse

from app.api.deps import ChatStreamsDep, CurrentAuth, DbSession, GatewayDep, QueueDep, SettingsDep
from app.api.sse import queue_events, sse_event, sse_response
from app.core.config import Settings
from app.models.chat import Conversation
from app.orchestrator.service import hand_off_chat
from app.schemas.agents import StartedRun
from app.schemas.chat import (
    AttachmentOut,
    CancelResult,
    ConversationCreate,
    ConversationOut,
    ConversationSummaryOut,
    ConversationUpdate,
    MessageCreate,
    MessageFeedbackOut,
    MessageOut,
)
from app.schemas.common import Page
from app.schemas.tasks import HandoffRequest, RunOut, TaskOut
from app.services.chat import ChatService
from app.services.files import receive_upload
from app.services.help import HelpService

router = APIRouter(prefix="/chats", tags=["chats"])


def conversation_out(conv: Conversation, settings: Settings) -> ConversationOut:
    out = ConversationOut.model_validate(conv)
    if not settings.chat_summary_enabled:  # the model does not get it: don't claim it does
        out = out.model_copy(update={"summary_updated_at": None, "summary_messages": 0})
    return out


SSE_DOC: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "Server-Sent Events: message.created, message.delta, "
        "message.completed | message.failed",
        "content": {"text/event-stream": {}},
    }
}


@router.get("", response_model=Page[ConversationOut])
async def list_chats(
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    gateway: GatewayDep,
    limit: int = Query(30, ge=1, le=100),
    cursor: str | None = None,
    starred: bool = Query(False, description="Only the favourites"),
    project_id: uuid.UUID | None = None,  # only this project's
) -> Page[ConversationOut]:
    rows, next_cursor = await ChatService(db, settings, gateway).list_conversations(
        ctx.user.id, limit=limit, cursor=cursor, starred=starred, project_id=project_id
    )
    return Page(items=[conversation_out(c, settings) for c in rows], next_cursor=next_cursor)


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
async def create_chat(
    body: ConversationCreate,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    gateway: GatewayDep,
) -> ConversationOut:
    return conversation_out(
        await ChatService(db, settings, gateway).create(ctx.user.id, body), settings
    )


@router.get("/{chat_id}", response_model=ConversationOut)
async def get_chat(
    chat_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep, gateway: GatewayDep
) -> ConversationOut:
    return conversation_out(
        await ChatService(db, settings, gateway).get(ctx.user.id, chat_id), settings
    )


@router.get("/{chat_id}/summary", response_model=ConversationSummaryOut)
async def get_chat_summary(
    chat_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep, gateway: GatewayDep
) -> ConversationSummaryOut:
    """The rolling summary of the chat's older messages — exactly what the model gets."""
    conv = await ChatService(db, settings, gateway).get(ctx.user.id, chat_id)
    if not settings.chat_summary_enabled:
        return ConversationSummaryOut(
            summary=None, summary_messages=0, summary_upto_at=None, summary_updated_at=None
        )
    return ConversationSummaryOut(
        summary=conv.summary,
        summary_messages=conv.summary_messages,
        summary_upto_at=conv.summary_upto_at,
        summary_updated_at=conv.summary_updated_at,
    )


@router.patch("/{chat_id}", response_model=ConversationOut)
async def update_chat(
    chat_id: uuid.UUID,
    body: ConversationUpdate,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    gateway: GatewayDep,
) -> ConversationOut:
    conv = await ChatService(db, settings, gateway).update(ctx.user.id, chat_id, body)
    return conversation_out(conv, settings)


@router.delete("/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat(
    chat_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep, gateway: GatewayDep
) -> Response:
    await ChatService(db, settings, gateway).delete(ctx.user.id, chat_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{chat_id}/messages", response_model=Page[MessageOut])
async def list_messages(
    chat_id: uuid.UUID,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    gateway: GatewayDep,
    limit: int = Query(50, ge=1, le=200),
    cursor: str | None = None,
) -> Page[MessageOut]:
    service = ChatService(db, settings, gateway)
    rows, next_cursor = await service.messages(ctx.user.id, chat_id, limit=limit, cursor=cursor)
    files = await service.attachments_by_message([m.id for m in rows])
    rated = await HelpService(db, settings).feedback(
        ctx.user.id, [m.id for m in rows if m.role == "assistant"]
    )
    items = [
        MessageOut.model_validate(m).model_copy(
            update={
                "attachments": [AttachmentOut.model_validate(a) for a in files.get(m.id, [])],
                "feedback": (
                    MessageFeedbackOut.model_validate(rated[m.id]) if m.id in rated else None
                ),
            }
        )
        for m in rows
    ]
    return Page(items=items, next_cursor=next_cursor)


UPLOAD_BODY: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "title": "AttachmentUpload",
                    "type": "object",
                    "properties": {
                        "file": {
                            "title": "File",
                            "type": "string",
                            "contentMediaType": "application/octet-stream",
                        }
                    },
                    "required": ["file"],
                }
            }
        },
    }
}


@router.post(
    "/{chat_id}/attachments",
    response_model=AttachmentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a file of any type and size to attach to the next message",
    openapi_extra=UPLOAD_BODY,
)
async def upload_attachment(
    chat_id: uuid.UUID,
    request: Request,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    gateway: GatewayDep,
) -> AttachmentOut:
    # The body is streamed to disk as it arrives (app/services/files.py), never into memory.
    user_id = ctx.user.id
    service = ChatService(db, settings, gateway)
    await service.get(user_id, chat_id)
    await db.commit()  # give the connection back: a big file may take minutes to arrive
    received = await receive_upload(
        request, service.store, settings, service.upload_folder(chat_id)
    )
    attachment = await service.store_upload(user_id, chat_id, received)
    return AttachmentOut.model_validate(attachment)


@router.get(
    "/{chat_id}/attachments/{attachment_id}/content",
    response_class=Response,
    responses={200: {"content": {"application/octet-stream": {}}}},
    summary="Download an attached file (pictures are shown inline)",
)
async def attachment_content(
    chat_id: uuid.UUID,
    attachment_id: uuid.UUID,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    gateway: GatewayDep,
    original: bool = Query(False, description="An HEIC photo as uploaded, not its JPEG copy"),
) -> Response:
    from urllib.parse import quote

    from app.services.attachments import HEIC

    service = ChatService(db, settings, gateway)
    attachment, content = await service.attachment_content(ctx.user.id, chat_id, attachment_id)
    inline = attachment.kind == "image"
    # Only types checked from the bytes are served as such; anything else is a download.
    media = {
        "image": attachment.content_type,
        "pdf": attachment.content_type,
        "text": "text/plain; charset=utf-8",
    }.get(attachment.kind, "application/octet-stream")
    filename = attachment.filename
    if attachment.content_type == HEIC and attachment.model_path and not original:
        # Most browsers cannot show HEIC: an iPhone photo is shown as its JPEG copy.
        content, media = service.store.resolve(attachment.model_path), "image/jpeg"
        filename = f"{Path(filename).stem or 'photo'}.jpg"
    disposition = "inline" if inline else "attachment"
    headers = {
        "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(filename)}",
        "Cache-Control": "private, max-age=86400",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    }
    if isinstance(content, Path):  # streamed from disk (supports Range)
        return FileResponse(content, media_type=media, headers=headers)
    return Response(content=content, media_type=media, headers=headers)


@router.post(
    "/{chat_id}/messages", responses=SSE_DOC, summary="Send a message (streams the answer)"
)
async def send_message(
    chat_id: uuid.UUID,
    body: MessageCreate,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    gateway: GatewayDep,
    streams: ChatStreamsDep,
    queue: QueueDep,
) -> Response:
    service = ChatService(db, settings, gateway)
    user_msg, assistant_msg, _ = await service.send(
        ctx.user.id,
        chat_id,
        body.content,
        body.model_config_id,
        streams,
        body.attachment_ids,
        queue=queue,
        emotion_tags=body.emotion_tags,
        voice=body.voice,
    )
    sent_files = (await service.attachments_by_message([user_msg.id])).get(user_msg.id, [])
    # Subscribe before yielding control so no token is missed. A message in line (an answer
    # is still being written) gets no stream now: it is answered right after.
    subscription = streams.subscribe(assistant_msg.id) if assistant_msg is not None else None
    created = {
        "user_message": MessageOut.model_validate(user_msg)
        .model_copy(update={"attachments": [AttachmentOut.model_validate(a) for a in sent_files]})
        .model_dump(mode="json"),
        "assistant_message": (
            MessageOut.model_validate(assistant_msg).model_dump(mode="json")
            if assistant_msg is not None
            else None
        ),
    }

    async def events() -> AsyncIterator[str]:
        yield sse_event("message.created", created)
        if subscription is None or assistant_msg is None:
            return
        queue, missed = subscription
        try:
            # The answer may have started while the request was still being read back from
            # the database: its first words were sent before we listened, so send them now.
            if missed:
                yield sse_event(
                    "message.delta", {"message_id": str(assistant_msg.id), "text": missed}
                )
            async for frame in queue_events(queue):
                yield frame
        finally:
            # The browser may leave; the generation keeps running and is saved anyway.
            streams.unsubscribe(assistant_msg.id, queue)

    return sse_response(events())


@router.get(
    "/{chat_id}/messages/{message_id}/stream",
    responses=SSE_DOC,
    summary="Re-attach to an answer that is still being generated",
)
async def attach_stream(
    chat_id: uuid.UUID,
    message_id: uuid.UUID,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    gateway: GatewayDep,
    streams: ChatStreamsDep,
) -> Response:
    message = await ChatService(db, settings, gateway).get_message(ctx.user.id, chat_id, message_id)
    subscription = streams.subscribe(message_id)
    final = MessageOut.model_validate(message).model_dump(mode="json")

    async def events() -> AsyncIterator[str]:
        if subscription is None:  # already finished: send the saved result
            name = "message.completed" if final["status"] == "completed" else "message.failed"
            yield sse_event(name, {"message": final})
            return
        queue, text_so_far = subscription
        try:
            yield sse_event(
                "message.snapshot", {"message_id": str(message_id), "text": text_so_far}
            )
            async for frame in queue_events(queue):
                yield frame
        finally:
            streams.unsubscribe(message_id, queue)

    return sse_response(events())


@router.post("/{chat_id}/messages/{message_id}/cancel", response_model=CancelResult)
async def cancel_message(
    chat_id: uuid.UUID,
    message_id: uuid.UUID,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    gateway: GatewayDep,
    streams: ChatStreamsDep,
) -> CancelResult:
    await ChatService(db, settings, gateway).get_message(ctx.user.id, chat_id, message_id)
    return CancelResult(cancelled=await streams.cancel(message_id, ctx.user.id))


@router.post(
    "/{chat_id}/handoff", response_model=StartedRun, summary="Hand the message off to agents"
)
async def handoff(
    chat_id: uuid.UUID,
    body: HandoffRequest,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    queue: QueueDep,
) -> StartedRun:
    _, task, run = await hand_off_chat(
        db,
        queue,
        ctx.user.id,
        chat_id,
        body.content,
        title_chars=settings.chat_title_max_chars,
        attachment_ids=body.attachment_ids,
        settings=settings,
        agent_id=body.agent_id,
    )
    return StartedRun(
        task=TaskOut.model_validate(task),
        run=RunOut.model_validate(run) if run is not None else None,
    )
