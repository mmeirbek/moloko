"""File tools inside the task's workspace (spec 15.6 File system).

read/list are ``read``; write/edit/move are ``write`` (a move that replaces an existing file is
``sensitive``); delete is always ``sensitive`` (needs approval).
"""

from __future__ import annotations

import asyncio
import os
import shutil
import stat
from pathlib import Path
from typing import Any

from app.services.workspaces import record_changes, workspace_dir
from app.tools.base import (
    BaseTool,
    OperationInfo,
    ScopeError,
    ToolCategory,
    ToolContext,
    ToolFailed,
    ToolOutput,
    object_schema,
    string_prop,
)
from app.workspaces.paths import relative, resolve

MAX_LIST = 500
MAX_READ_LINES = 2000
SNIPPET_LINES = 3  # lines of context around an edit in fs_edit's answer


async def _root(ctx: ToolContext) -> Path:
    ws = await ctx.workspace()
    return workspace_dir(ctx.settings, ws.id)


async def _record(ctx: ToolContext, changed: list[str], deleted: list[str]) -> None:
    ws = await ctx.workspace()
    async with ctx.sessionmaker() as db:
        await record_changes(
            db,
            ctx.settings,
            workspace=ws,
            changed=changed,
            deleted=deleted,
            task_id=ctx.task_id,
            agent_id=ctx.agent.id,
            tool_call_id=ctx.tool_call_id,
        )
        await db.commit()


class FsList(BaseTool):
    name = "fs_list"
    title = "List files"
    description = "List files and folders in the task workspace."
    group = "files"
    category = ToolCategory.READ
    input_schema = object_schema(
        {
            "path": string_prop("Folder relative to the workspace root", default="."),
            "recursive": {"type": "boolean", "default": False},
        },
        [],
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        resolve(await _root(ctx), args.get("path", "."))

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        root = await _root(ctx)
        base = resolve(root, args.get("path", "."), must_exist=True)
        recursive = bool(args.get("recursive"))

        def listing() -> list[str]:
            if not base.is_dir():
                raise ToolFailed("Not a folder.")
            out: list[str] = []
            walker = os.walk(base, followlinks=False) if recursive else [(str(base), *_one(base))]
            for dirpath, dirnames, filenames in walker:
                for d in sorted(dirnames):
                    out.append(relative(root, Path(dirpath) / d) + "/")
                for f in sorted(filenames):
                    full = Path(dirpath) / f
                    st = os.lstat(full)
                    kind = " -> (link)" if stat.S_ISLNK(st.st_mode) else f" ({st.st_size} bytes)"
                    out.append(relative(root, full) + kind)
                if len(out) >= MAX_LIST:
                    return [*out[:MAX_LIST], f"… more than {MAX_LIST} entries"]
            return out

        entries = await asyncio.to_thread(listing)
        return ToolOutput("\n".join(entries) if entries else "(empty)")


def _one(base: Path) -> tuple[list[str], list[str]]:
    dirs: list[str] = []
    files: list[str] = []
    for entry in os.scandir(base):
        (dirs if entry.is_dir(follow_symlinks=False) else files).append(entry.name)
    return dirs, files


class FsRead(BaseTool):
    name = "fs_read"
    title = "Read a file"
    description = (
        "Read a text file from the task workspace. For a big file give offset (first line, "
        f"from 1) and limit (number of lines, at most {MAX_READ_LINES}) to read it in slices."
    )
    group = "files"
    category = ToolCategory.READ
    input_schema = object_schema(
        {
            "path": string_prop("File relative to the workspace root"),
            "offset": {"type": "integer", "minimum": 1, "description": "First line (from 1)"},
            "limit": {"type": "integer", "minimum": 1, "maximum": MAX_READ_LINES},
        },
        ["path"],
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        resolve(await _root(ctx), args["path"])

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        path = resolve(await _root(ctx), args["path"], must_exist=True)
        limit = ctx.settings.workspace_max_file_bytes
        if "offset" in args or "limit" in args:
            first, count = args.get("offset", 1), args.get("limit", MAX_READ_LINES)
            return ToolOutput(await asyncio.to_thread(_read_lines, path, first, count, limit))

        def read() -> str:
            if not path.is_file():
                raise ToolFailed("Not a file.")
            if path.stat().st_size > limit:
                raise ToolFailed(
                    f"The file is larger than {limit} bytes: read it in slices with offset "
                    "and limit, or search it with fs_grep."
                )
            return _text(path.read_bytes())

        return ToolOutput(await asyncio.to_thread(read))


def _text(data: bytes) -> str:
    if b"\x00" in data[:8192]:
        raise ToolFailed("This looks like a binary file.")
    return data.decode("utf-8", errors="replace")


def _read_lines(path: Path, first: int, count: int, max_bytes: int) -> str:
    """Lines ``first``..``first + count - 1`` of a file of any size, at most ``max_bytes``."""
    if not path.is_file():
        raise ToolFailed("Not a file.")
    lines: list[str] = []
    size = 0
    more = False
    with path.open("rb") as fh:
        _text(fh.read(8192))
        fh.seek(0)
        for number, raw in enumerate(fh, 1):
            if number < first:
                continue
            if len(lines) >= count or size + len(raw) > max_bytes:
                more = True
                break
            lines.append(raw.decode("utf-8", errors="replace"))
            size += len(raw)
    if not lines:
        if more:
            raise ToolFailed(f"Line {first} alone is longer than {max_bytes} bytes.")
        return f"[the file has fewer than {first} lines]"
    last = first + len(lines) - 1
    tail = f"more follow: offset={last + 1}" if more else "end of file"
    return "".join(lines).rstrip("\n") + f"\n[lines {first}-{last}; {tail}]"


class FsWrite(BaseTool):
    name = "fs_write"
    title = "Write a file"
    description = (
        "Create or change a text file in the task workspace. mode: overwrite (default), "
        "append, or create (fails if the file exists). To change part of an existing file, "
        "use fs_edit instead of writing the whole file again."
    )
    group = "files"
    category = ToolCategory.WRITE
    input_schema = object_schema(
        {
            "path": string_prop("File relative to the workspace root"),
            "content": {"type": "string"},
            "mode": {
                "type": "string",
                "enum": ["overwrite", "append", "create"],
                "default": "overwrite",
            },
        },
        ["path", "content"],
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        resolve(await _root(ctx), args["path"])
        if len(args["content"].encode()) > ctx.settings.workspace_max_file_bytes:
            raise ScopeError(
                f"content is larger than {ctx.settings.workspace_max_file_bytes} bytes"
            )

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        mode = args.get("mode", "overwrite")
        return OperationInfo(
            summary=f"{'Append to' if mode == 'append' else 'Write'} file {args['path']} "
            f"({len(args['content'])} characters)",
            resources=[f"workspace:{args['path']}"],
            consequences="The file is created, or its current content is replaced."
            if mode != "append"
            else "Text is added to the end of the file.",
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        root = await _root(ctx)
        path = resolve(root, args["path"])
        mode = args.get("mode", "overwrite")
        content: str = args["content"]

        def write() -> str:
            if path.exists() and path.is_dir():
                raise ToolFailed("A folder with this name exists.")
            if mode == "create" and path.exists():
                raise ToolFailed("The file already exists.")
            path.parent.mkdir(parents=True, exist_ok=True)
            resolve(root, relative(root, path))  # re-check: no link appeared on the way
            flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW
            flags |= os.O_APPEND if mode == "append" else os.O_TRUNC
            fd = os.open(path, flags, 0o644)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(content)
            return relative(root, path)

        rel = await asyncio.to_thread(write)
        await _record(ctx, [rel], [])
        return ToolOutput(f"Wrote {rel} ({path.stat().st_size} bytes).")


class FsEdit(BaseTool):
    name = "fs_edit"
    title = "Edit a file"
    description = (
        "Change part of a text file in the task workspace: replace old_text with new_text. "
        "old_text must match the file exactly (spaces and line breaks too) and occur exactly "
        "once; include a few surrounding lines to make it unique, or set replace_all to "
        "change every occurrence. Prefer this to rewriting the whole file with fs_write."
    )
    group = "files"
    category = ToolCategory.WRITE
    input_schema = object_schema(
        {
            "path": string_prop("File relative to the workspace root"),
            "old_text": {"type": "string", "minLength": 1},
            "new_text": {"type": "string"},
            "replace_all": {"type": "boolean", "default": False},
        },
        ["path", "old_text", "new_text"],
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        resolve(await _root(ctx), args["path"])
        limit = ctx.settings.workspace_max_file_bytes
        if len(args["old_text"].encode()) > limit or len(args["new_text"].encode()) > limit:
            raise ScopeError(f"the text is larger than {limit} bytes")

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(
            summary=f"Edit file {args['path']} (replace {len(args['old_text'])} characters "
            f"with {len(args['new_text'])})",
            resources=[f"workspace:{args['path']}"],
            consequences="Every occurrence of the text is replaced."
            if args.get("replace_all")
            else "One exact piece of the file is replaced; the rest stays as it is.",
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        root = await _root(ctx)
        path = resolve(root, args["path"], must_exist=True)
        old: str = args["old_text"]
        new: str = args["new_text"]
        limit = ctx.settings.workspace_max_file_bytes

        def edit() -> str:
            if not path.is_file():
                raise ToolFailed("Not a file.")
            if path.stat().st_size > limit:
                raise ToolFailed(f"The file is larger than {limit} bytes.")
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as fh:
                data = fh.read()
            if b"\x00" in data[:8192]:
                raise ToolFailed("This looks like a binary file.")
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                raise ToolFailed("The file is not UTF-8 text; it cannot be edited.") from None
            found = text.count(old)
            if found == 0:
                raise ToolFailed(
                    "old_text was not found in the file. Read the file again and copy the "
                    "text exactly, with its spaces and line breaks."
                )
            if found > 1 and not args.get("replace_all"):
                raise ToolFailed(
                    f"old_text occurs {found} times. Add surrounding lines to make it unique, "
                    "or set replace_all to change every occurrence."
                )
            if old == new:
                raise ToolFailed("old_text and new_text are the same: nothing to change.")
            start = text.index(old)
            result = text.replace(old, new)
            encoded = result.encode()
            if len(encoded) > limit:
                raise ToolFailed(f"The edited file would be larger than {limit} bytes.")
            fd = os.open(path, os.O_WRONLY | os.O_TRUNC | os.O_NOFOLLOW)
            with os.fdopen(fd, "wb") as fh:
                fh.write(encoded)
            done = f"Edited {relative(root, path)}: {found} replacement(s)."
            return done + "\n" + _snippet(result, start, len(new.rstrip("\n")))

        out = await asyncio.to_thread(edit)
        await _record(ctx, [relative(root, path)], [])
        return ToolOutput(out)


def _snippet(text: str, start: int, length: int) -> str:
    """The first changed piece with a few lines around it, numbered, for the agent to check."""
    first = text.count("\n", 0, start) + 1
    last = first + text.count("\n", start, start + length)
    lines = text.split("\n")
    lo, hi = max(first - SNIPPET_LINES, 1), min(last + SNIPPET_LINES, len(lines))
    if hi - lo > 4 * SNIPPET_LINES:  # a long new_text: show its start only
        hi = lo + 4 * SNIPPET_LINES
    shown = [f"{n:>5}  {lines[n - 1][:200]}" for n in range(lo, hi + 1)]
    return "\n".join(shown)


class FsMove(BaseTool):
    name = "fs_move"
    title = "Move or rename"
    description = "Move or rename a file or folder inside the task workspace."
    group = "files"
    category = ToolCategory.WRITE
    input_schema = object_schema(
        {
            "source": string_prop("Current path"),
            "destination": string_prop("New path"),
            "overwrite": {"type": "boolean", "default": False},
        },
        ["source", "destination"],
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        root = await _root(ctx)
        resolve(root, args["source"], must_exist=True)
        resolve(root, args["destination"])

    async def category_for(self, ctx: ToolContext, args: dict[str, Any]) -> ToolCategory:
        dest = resolve(await _root(ctx), args["destination"])
        return ToolCategory.SENSITIVE if dest.exists() else ToolCategory.WRITE

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(
            summary=f"Move {args['source']} → {args['destination']}",
            resources=[f"workspace:{args['source']}", f"workspace:{args['destination']}"],
            consequences="If the destination exists it is replaced and its old content is lost."
            if args.get("overwrite")
            else "Fails if the destination exists.",
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        root = await _root(ctx)
        src = resolve(root, args["source"], must_exist=True)
        dest = resolve(root, args["destination"])

        def move() -> None:
            if dest.exists() and not args.get("overwrite"):
                raise ToolFailed("The destination exists (set overwrite to replace it).")
            if dest.is_dir():
                raise ToolFailed("The destination is a folder.")
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.replace(src, dest)  # same filesystem: atomic rename

        await asyncio.to_thread(move)
        await _record(ctx, [relative(root, dest)], [relative(root, src)])
        return ToolOutput(f"Moved {relative(root, src)} → {relative(root, dest)}.")


class FsDelete(BaseTool):
    name = "fs_delete"
    title = "Delete a file"
    description = (
        "Delete a file or folder in the task workspace. Needs the owner's approval "
        "(unless the owner gave this agent full access)."
    )
    group = "files"
    category = ToolCategory.SENSITIVE
    input_schema = object_schema(
        {"path": string_prop("File or folder"), "recursive": {"type": "boolean", "default": False}},
        ["path"],
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        path = resolve(await _root(ctx), args["path"], must_exist=True)
        if path == await _root(ctx):
            raise ScopeError("the workspace root cannot be deleted")

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        what = "folder and everything in it" if args.get("recursive") else "file"
        return OperationInfo(
            summary=f"Delete {args['path']}",
            resources=[f"workspace:{args['path']}"],
            consequences=f"The {what} is deleted permanently.",
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        root = await _root(ctx)
        path = resolve(root, args["path"], must_exist=True)

        def delete() -> list[str]:
            if path.is_dir():
                if not args.get("recursive"):
                    raise ToolFailed("This is a folder: set recursive to delete it.")
                files = [relative(root, Path(d) / f) for d, _, fs in os.walk(path) for f in fs]
                shutil.rmtree(path)
                return files
            path.unlink()
            return [relative(root, path)]

        removed = await asyncio.to_thread(delete)
        await _record(ctx, [], removed)
        return ToolOutput(f"Deleted {args['path']} ({len(removed)} file(s)).")


FILE_TOOLS: tuple[BaseTool, ...] = (
    FsList(),
    FsRead(),
    FsWrite(),
    FsEdit(),
    FsMove(),
    FsDelete(),
)
