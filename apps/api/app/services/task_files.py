"""Files the owner sends into a task's chat: they land in the task's workspace (``inbox/``)
where its agents can read them; the owner's next message names them. An iPhone's HEIC photo
also gets a JPEG copy next to it, and the message names the copy: the agents' tools (Claude
Code's Read, Codex's image viewer) show JPEG, not HEIC."""

from __future__ import annotations

import asyncio
import os
import shutil
import uuid
from pathlib import Path

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.state import TERMINAL_TASK, InvalidTransition, TaskStatus
from app.core.config import Settings
from app.core.errors import NotFound
from app.models.chat import Attachment
from app.models.task import Task
from app.schemas.tasks import TaskFileOut
from app.services.attachments import HEIC, IMAGE, is_heic
from app.services.audit import AuditService
from app.services.files import FileStore, receive_upload
from app.services.images import ImageNotUsable, make_model_copy
from app.services.task_pictures import MODEL_TYPES
from app.services.tasks import TaskService
from app.services.workspaces import workspace_dir, workspace_for_task
from app.tasks.queue import TaskEnqueuer

INBOX = "inbox"


async def receive_task_file(
    db: AsyncSession,
    queue: TaskEnqueuer | None,
    settings: Settings,
    user_id: uuid.UUID,
    task_id: uuid.UUID,
    request: Request,
) -> TaskFileOut:
    task = await TaskService(db, queue).get(user_id, task_id)
    if TaskStatus(task.status) in TERMINAL_TASK and task.parent_task_id is not None:
        # a finished task takes files for the reply that continues it (in the same folder);
        # a finished part is continued through its whole task
        raise InvalidTransition("The task has finished — continue its whole task instead.")
    root = workspace_dir(settings, (await workspace_for_task(db, settings, task.id)).id)
    await db.commit()  # give the connection back: a big file may take minutes to arrive
    folder = root / INBOX
    received = await receive_upload(request, FileStore(settings, root=root), settings, folder)
    final = await asyncio.to_thread(_place, received.path, folder, received.filename, root)
    out = TaskFileOut(
        path=f"{INBOX}/{final.name}",
        filename=received.filename,
        size=received.size,
        content_type=received.content_type,
    )
    if is_heic(received.head):
        out = await _with_jpeg_copy(out, final, folder, root, settings)
    await AuditService(db).record(
        "task.file_received",
        "success",
        actor_type="user",
        actor_id=user_id,
        user_id=user_id,
        resource_type="task",
        resource_id=str(task_id),
        details={"path": out.path, "size": out.size},
    )
    await db.commit()
    return out


async def _with_jpeg_copy(
    out: TaskFileOut, original: Path, folder: Path, root: Path, settings: Settings
) -> TaskFileOut:
    """The HEIC photo's JPEG copy (photo.HEIC → photo.jpg, downscaled like the chat's); the
    original stays. If it cannot be decoded, the HEIC alone is named."""
    temp = folder / f".{uuid.uuid4().hex}"
    try:
        copy = await make_model_copy(original, temp, HEIC, settings)
    except ImageNotUsable:
        return out
    name = f"{Path(out.filename).stem or 'photo'}.jpg"
    size = copy.path.stat().st_size
    final = await asyncio.to_thread(_place, copy.path, folder, name, root)
    return TaskFileOut(
        path=f"{INBOX}/{final.name}", filename=name, size=size, content_type="image/jpeg"
    )


async def copy_chat_files(
    db: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    task: Task,
    attachment_ids: list[uuid.UUID],
) -> list[TaskFileOut]:
    """Files the owner attached in the chat, for a task started from that message (the
    «Передать агентам», ``[[agents]]``, «@Агент …»): copied into the task's inbox/ like files
    sent to the task, and kept on the task — ``extra.files`` (its prompt names them) and
    ``extra.pictures`` (they go to the model as images). The caller commits."""
    if not attachment_ids:
        return []
    rows = (
        (
            await db.execute(
                select(Attachment).where(
                    Attachment.id.in_(attachment_ids), Attachment.user_id == user_id
                )
            )
        )
        .scalars()
        .all()
    )
    by_id = {a.id: a for a in rows}
    if len(by_id) != len(set(attachment_ids)):
        raise NotFound("File not found.")
    root = workspace_dir(settings, (await workspace_for_task(db, settings, task.id)).id)
    folder = root / INBOX
    await asyncio.to_thread(folder.mkdir, parents=True, exist_ok=True)
    store = FileStore(settings)
    copied: list[TaskFileOut] = []
    pictures: list[str] = []
    for attachment_id in dict.fromkeys(attachment_ids):
        a = by_id[attachment_id]
        temp = folder / f".{uuid.uuid4().hex}"
        if a.storage_path:
            await asyncio.to_thread(shutil.copyfile, store.resolve(a.storage_path), temp)
        else:  # a row from before 0014a keeps its bytes
            data = (
                await db.execute(select(Attachment.data).where(Attachment.id == a.id))
            ).scalar_one()
            await asyncio.to_thread(temp.write_bytes, data or b"")
        final = await asyncio.to_thread(_place, temp, folder, a.filename, root)
        out = TaskFileOut(
            path=f"{INBOX}/{final.name}",
            filename=a.filename,
            size=a.size,
            content_type=a.content_type,
        )
        if a.content_type == HEIC:
            out = await _with_jpeg_copy(out, final, folder, root, settings)
        copied.append(out)
        if a.kind == IMAGE and out.content_type in MODEL_TYPES:
            pictures.append(out.path)
    extra = dict(task.extra or {})
    extra["files"] = [*extra.get("files", []), *(f.path for f in copied)]
    extra["pictures"] = [*extra.get("pictures", []), *pictures]
    task.extra = extra
    await AuditService(db).record(
        "task.file_received",
        "success",
        actor_type="user",
        actor_id=user_id,
        user_id=user_id,
        resource_type="task",
        resource_id=str(task.id),
        details={"paths": [f.path for f in copied], "from": "chat"},
    )
    return copied


async def copy_task_files(db: AsyncSession, settings: Settings, old: Task, new: Task) -> None:
    """«Start over» works in a fresh folder: the files the owner gave the task (``extra.files``)
    are copied into it under the same names. One that is gone is left out."""
    src = workspace_dir(settings, (await workspace_for_task(db, settings, old.id)).id)
    dst = workspace_dir(settings, (await workspace_for_task(db, settings, new.id)).id)
    if src.resolve() == dst.resolve():  # an agent's own project folder: already there
        return
    paths = [str(p) for p in (new.extra or {}).get("files", [])]

    def copy() -> list[str]:
        (dst / INBOX).mkdir(parents=True, exist_ok=True)
        done = []
        for path in paths:
            name = Path(path).name
            if path != f"{INBOX}/{name}" or not (src / path).is_file():
                continue
            shutil.copyfile(src / path, dst / INBOX / name)
            done.append(path)
        return done

    kept = set(await asyncio.to_thread(copy))
    extra = dict(new.extra or {})
    extra["files"] = [p for p in paths if p in kept]
    extra["pictures"] = [p for p in extra.get("pictures", []) if p in kept]
    new.extra = extra


def _place(temp: Path, folder: Path, filename: str, root: Path) -> Path:
    """Move the received file to its name, never over another file: photo.png,
    photo-2.png, … In a git repository the inbox stays out of commits."""
    stem, suffix = os.path.splitext(filename)
    n = 1
    while True:
        final = folder / (filename if n == 1 else f"{stem}-{n}{suffix}")
        try:
            os.link(temp, final)  # fails if the name is taken (unlike rename)
        except FileExistsError:
            n += 1
            continue
        except OSError:  # no hard links on this disk: one writer per task, check then move
            if final.exists():
                n += 1
                continue
            os.replace(temp, final)
            break
        temp.unlink()
        break
    exclude = root / ".git" / "info" / "exclude"
    if exclude.parent.is_dir():
        lines = exclude.read_text().splitlines() if exclude.exists() else []
        if f"/{INBOX}/" not in lines:
            exclude.write_text("\n".join([*lines, f"/{INBOX}/"]) + "\n")
    return final
