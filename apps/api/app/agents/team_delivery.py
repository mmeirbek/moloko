"""What travels between agents: the stored message, its fence, and workspace files.

Files travel as references (path, size, hash) and are copied into the receiver's workspace,
under ``incoming/<sender>/``, only if unchanged since they were sent.
"""

from __future__ import annotations

import asyncio
import re
import shutil
import stat
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.engine import (
    utcnow,
)
from app.core.config import Settings
from app.core.fence import neutralise
from app.events import bus
from app.models.agent import Agent
from app.models.agent_message import AgentMessage
from app.models.tooling import Workspace
from app.services.workspaces import record_changes, sha256_of, workspace_dir
from app.tools.base import ScopeError
from app.workspaces.paths import relative, resolve

INCOMING = "incoming"  # receivers find files from colleagues under incoming/<sender>/
SUMMARY_CHARS = 500


# --- files ------------------------------------------------------------------------------------


def slug(name: str) -> str:
    cleaned = re.sub(r"[^\w.-]+", "_", name).strip("._")
    return cleaned[:40] or "agent"


def check_text(settings: Settings, label: str, text: str) -> None:
    if len(text) > settings.agent_message_max_chars:
        raise ScopeError(f"{label} is longer than {settings.agent_message_max_chars} characters")


def file_refs(settings: Settings, workspace: Workspace, paths: list[str]) -> list[dict[str, Any]]:
    """Validate files in the sender's workspace (path rules of spec 16) and describe them."""
    if len(paths) > settings.agent_message_max_files:
        raise ScopeError(f"at most {settings.agent_message_max_files} files per message")
    root = workspace_dir(settings, workspace.id)
    refs: list[dict[str, Any]] = []
    for rel in dict.fromkeys(paths):
        full = resolve(root, rel, must_exist=True)
        st = full.lstat()
        if not stat.S_ISREG(st.st_mode):
            raise ScopeError(f"'{rel}' is not a file")
        if st.st_size > settings.workspace_max_file_bytes:
            raise ScopeError(f"'{rel}' is larger than {settings.workspace_max_file_bytes} bytes")
        refs.append(
            {
                "path": relative(root, full),
                "size": st.st_size,
                "sha256": sha256_of(full, settings.workspace_max_file_bytes),
                "workspace_id": str(workspace.id),
            }
        )
    return refs


def _copy(
    settings: Settings, refs: list[dict[str, Any]], dest: Workspace, prefix: str
) -> tuple[list[str], list[str]]:
    """Copy unchanged files into ``dest`` under ``prefix``. Returns (copied, not copied)."""
    dst_root = workspace_dir(settings, dest.id)
    copied: list[str] = []
    missing: list[str] = []
    for ref in refs:
        src_id = uuid.UUID(str(ref["workspace_id"]))
        if src_id == dest.id:  # the same folder (siblings of one run): nothing to copy
            copied.append(str(ref["path"]))
            continue
        try:
            src = resolve(workspace_dir(settings, src_id), str(ref["path"]), must_exist=True)
            if not stat.S_ISREG(src.lstat().st_mode) or (
                ref.get("sha256")
                and sha256_of(src, settings.workspace_max_file_bytes) != ref["sha256"]
            ):
                missing.append(str(ref["path"]))
                continue
            rel = f"{prefix}/{ref['path']}"
            dst = resolve(dst_root, rel)
            dst.parent.mkdir(parents=True, exist_ok=True)
            resolve(dst_root, rel)  # the folders just created are plain folders, never links
            shutil.copyfile(src, dst, follow_symlinks=False)
            copied.append(rel)
        except (ScopeError, OSError):
            missing.append(str(ref["path"]))
    return copied, missing


async def copy_files(
    db: AsyncSession,
    settings: Settings,
    refs: list[dict[str, Any]],
    *,
    dest: Workspace,
    sender: Agent,
    task_id: uuid.UUID,
    tool_call_id: uuid.UUID | None = None,
) -> tuple[list[str], list[str]]:
    if not refs:
        return [], []
    prefix = f"{INCOMING}/{slug(sender.name)}"
    copied, missing = await asyncio.to_thread(_copy, settings, refs, dest, prefix)
    new = [p for p in copied if p.startswith(prefix + "/")]
    if new:
        await record_changes(
            db,
            settings,
            workspace=dest,
            changed=new,
            deleted=[],
            task_id=task_id,
            agent_id=sender.id,
            tool_call_id=tool_call_id,
        )
    return copied, missing


# --- messages ---------------------------------------------------------------------------------


async def deliver(
    db: AsyncSession,
    *,
    sender: Agent,
    receiver: Agent,
    message_type: str,
    text: str,
    run_id: uuid.UUID | None,
    task_id: uuid.UUID | None,
    read: bool,
    extra: dict[str, Any] | None = None,
    summary: str | None = None,
) -> AgentMessage:
    """Store a delivered message and announce it (the office flies an envelope). The summary
    is the text's first line unless given."""
    if summary is None:
        summary = text.strip().splitlines()[0] if text.strip() else ""
    content: dict[str, Any] = {
        "summary": summary[:SUMMARY_CHARS],
        "result": text,
        "artifacts": [],
        "notes": [],
        **(extra or {}),
    }
    message = AgentMessage(
        user_id=sender.user_id,
        run_id=run_id or uuid.uuid4(),
        sender_agent_id=sender.id,
        receiver_agent_id=receiver.id,
        task_id=task_id,
        message_type=message_type,
        content=content,
        status="delivered",
        read_at=utcnow() if read else None,
    )
    db.add(message)
    await db.flush()
    await bus.emit(
        db,
        user_id=sender.user_id,
        type="agent.message",
        agent_id=sender.id,
        task_id=task_id,
        run_id=run_id,
        payload={
            "kind": "agent_to_agent",
            "message_id": str(message.id),
            "message_type": message_type,
            "sender_agent_id": str(sender.id),
            "receiver_agent_id": str(receiver.id),
            "summary": content["summary"],
            "task_id": str(task_id) if task_id else None,
        },
    )
    return message


def fence_attr(value: str) -> str:
    return value.replace('"', "'").replace("<", "(").replace(">", ")")[:100]


def fenced(tag: str, who: str, text: str, **attrs: str) -> str:
    extra = "".join(f' {k}="{fence_attr(v)}"' for k, v in attrs.items())
    return f'<{tag} from="{fence_attr(who)}"{extra}>\n{neutralise(text)}\n</{tag}>'
