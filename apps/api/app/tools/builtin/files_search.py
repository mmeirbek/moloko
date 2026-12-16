"""Finding files and text in the task's workspace: ``fs_glob`` and ``fs_grep`` (both ``read``).

Both walk without following symbolic links and skip ``.git`` and ``node_modules`` (search
inside them by giving that folder as ``path``). The regular expression runs in a separate
process that is killed after ``GREP_SECONDS`` (see ``grep_worker.py``).
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import stat
import sys
from pathlib import Path, PurePosixPath
from typing import Any

from app.tools.base import (
    BaseTool,
    ScopeError,
    ToolCategory,
    ToolContext,
    ToolFailed,
    ToolOutput,
    object_schema,
    string_prop,
)
from app.tools.builtin.files import _root
from app.workspaces.paths import relative, resolve

MAX_GLOB = 500
MAX_GREP = 200  # matching lines per call
MAX_PATTERN = 1000
GREP_SECONDS = 10.0
SKIP_DIRS = (".git", "node_modules")
WORKER = Path(__file__).with_name("grep_worker.py")

_GLOB_PROP = string_prop(
    "File pattern: *, ? and ** (any folders). Without a '/', it matches file names "
    "anywhere (e.g. *.py); with one, paths under `path` (e.g. src/**/*.ts)."
)


def glob_regex(pattern: str) -> tuple[str, bool]:
    """A regular expression for a glob, and whether it matches only the file name."""
    if not pattern or len(pattern) > MAX_PATTERN or "\x00" in pattern:
        raise ScopeError("invalid glob")
    pattern = pattern.strip().removeprefix("./")
    out: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:[^/]*/)*")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return "".join(out), "/" not in pattern


class FsGlob(BaseTool):
    name = "fs_glob"
    title = "Find files"
    description = (
        "Find files in the task workspace by name pattern, newest first "
        f"(at most {MAX_GLOB}). Skips .git and node_modules unless `path` is inside them."
    )
    group = "files"
    category = ToolCategory.READ
    input_schema = object_schema(
        {
            "pattern": _GLOB_PROP,
            "path": string_prop("Folder to search, relative to the workspace root", default="."),
        },
        ["pattern"],
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        resolve(await _root(ctx), args.get("path", "."))
        glob_regex(args["pattern"])

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        root = await _root(ctx)
        base = resolve(root, args.get("path", "."), must_exist=True)
        source, name_only = glob_regex(args["pattern"])
        rx = re.compile(source)

        def find() -> list[tuple[float, str]]:
            if not base.is_dir():
                raise ToolFailed("Not a folder.")
            found: list[tuple[float, str]] = []
            for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
                dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
                for f in filenames:
                    full = Path(dirpath) / f
                    target = f if name_only else str(PurePosixPath(full.relative_to(base)))
                    if not rx.fullmatch(target):
                        continue
                    st = os.lstat(full)
                    if stat.S_ISREG(st.st_mode):
                        found.append((st.st_mtime, relative(root, full)))
            found.sort(key=lambda e: (-e[0], e[1]))
            return found

        found = await asyncio.to_thread(find)
        if not found:
            return ToolOutput("No files match.")
        lines = [rel for _, rel in found[:MAX_GLOB]]
        if len(found) > MAX_GLOB:
            lines.append(f"… {len(found) - MAX_GLOB} more: narrow the pattern or the path")
        return ToolOutput("\n".join(lines))


class FsGrep(BaseTool):
    name = "fs_grep"
    title = "Search in files"
    description = (
        "Search text files in the task workspace with a regular expression (Python syntax). "
        f"Answers path:line:text, at most max_results lines (up to {MAX_GREP}). Skips binary "
        "and very large files, .git and node_modules (unless `path` is inside them)."
    )
    group = "files"
    category = ToolCategory.READ
    input_schema = object_schema(
        {
            "pattern": string_prop("Regular expression", minLength=1, maxLength=MAX_PATTERN),
            "path": string_prop("File or folder, relative to the workspace root", default="."),
            "glob": _GLOB_PROP,
            "ignore_case": {"type": "boolean", "default": False},
            "max_results": {"type": "integer", "minimum": 1, "maximum": MAX_GREP, "default": 50},
        },
        ["pattern"],
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        resolve(await _root(ctx), args.get("path", "."))
        if args.get("glob"):
            glob_regex(args["glob"])
        try:
            re.compile(args["pattern"])
        except re.error as exc:
            raise ScopeError(f"invalid regular expression: {exc}") from None

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        root = await _root(ctx)
        base = resolve(root, args.get("path", "."), must_exist=True)
        name_re, name_only = glob_regex(args["glob"]) if args.get("glob") else ("", False)
        job = {
            "root": str(root),
            "base": str(base),
            "pattern": args["pattern"],
            "ignore_case": bool(args.get("ignore_case")),
            "name_re": name_re,
            "name_only": name_only,
            "max_results": args.get("max_results", 50),
            "max_file_bytes": ctx.settings.workspace_max_file_bytes,
            "skip_dirs": SKIP_DIRS,
        }
        seconds = min(GREP_SECONDS, ctx.settings.tool_timeout_seconds / 2)
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-I",
            str(WORKER),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            out, _ = await asyncio.wait_for(proc.communicate(json.dumps(job).encode()), seconds)
        except TimeoutError:
            raise ToolFailed(
                f"The search took longer than {seconds:g} seconds and was stopped. Use a "
                "simpler pattern (avoid nested repeats like (a+)+) or narrow path or glob."
            ) from None
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
        if proc.returncode != 0:
            raise ToolFailed("The search failed.")
        result = json.loads(out)
        lines: list[str] = result["matches"] or ["No matches."]
        notes = []
        if result["truncated"]:
            notes.append(f"stopped at {job['max_results']} matches: narrow the search")
        if result["skipped_binary"]:
            notes.append(f"{result['skipped_binary']} binary file(s) skipped")
        if result["skipped_large"]:
            notes.append(f"{result['skipped_large']} file(s) over {job['max_file_bytes']} bytes")
        if notes:
            lines.append(f"[{'; '.join(notes)}]")
        return ToolOutput("\n".join(lines))


FILE_SEARCH_TOOLS: tuple[BaseTool, ...] = (FsGlob(), FsGrep())
