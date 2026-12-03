"""Git checkpoints of a workspace (sprint 22, after T3 Code's per-turn checkpoints).

Each workspace gets a shadow git directory *next to* it, ``<root>/.checkpoints/<id>.git``,
with the workspace as its work tree. It is outside the task's own folder, so an agent's sandbox
(which mounts only that folder) never sees it, and a repository the agent cloned keeps its own
``.git``, index and HEAD untouched. ``refs/moloko/head`` is the newest checkpoint; checkpoints
form one chain (each the parent of the next), so all of them stay reachable.

* capture: ``git add -A`` into the shadow index (the workspace's ``.gitignore`` files apply, plus
  ``EXCLUDES``), ``write-tree``, ``commit-tree``, ``update-ref``. An unchanged tree is no new
  checkpoint. Nested repositories are stored by git as gitlinks: their files are not included.
* restore: the target tree is written into the work tree from a temporary index
  (``read-tree`` + ``checkout-index``), then files the target does not have are deleted. Ignored
  and excluded files are never touched.

Git runs with no system or global configuration and no hooks; one capture or restore per
workspace at a time (a file lock, shared by the API and the worker on the same volume).
"""

from __future__ import annotations

import asyncio
import contextlib
import fcntl
import os
import shutil
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from app.workspaces.paths import resolve

HEAD = "refs/moloko/head"
EXCLUDES = ("node_modules/", ".venv/", "venv/", "__pycache__/", ".cache/", ".next/", ".git")
TIMEOUT = 120.0
PATCH_LIMIT = 200_000
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


class CheckpointError(Exception):
    pass


@dataclass(frozen=True)
class FileChange:
    path: str
    status: str  # A added, M modified, D deleted, T type changed
    additions: int | None  # None: binary
    deletions: int | None


@dataclass(frozen=True)
class Snapshot:
    commit: str
    parent: str | None
    files: tuple[FileChange, ...]

    @property
    def additions(self) -> int:
        return sum(f.additions or 0 for f in self.files)

    @property
    def deletions(self) -> int:
        return sum(f.deletions or 0 for f in self.files)


def shadow_dir(root: str | Path, workspace_id: uuid.UUID) -> Path:
    return Path(root) / ".checkpoints" / f"{workspace_id}.git"


def _env(git_dir: Path, index: Path | None = None) -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(git_dir),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_AUTHOR_NAME": "moloko",
        "GIT_AUTHOR_EMAIL": "checkpoints@moloko.local",
        "GIT_COMMITTER_NAME": "moloko",
        "GIT_COMMITTER_EMAIL": "checkpoints@moloko.local",
        "LC_ALL": "C",
    }
    if index is not None:
        env["GIT_INDEX_FILE"] = str(index)
    return env


async def _git(
    git_dir: Path, work_tree: Path, *args: str, index: Path | None = None, check: bool = True
) -> tuple[int, bytes]:
    proc = await asyncio.create_subprocess_exec(
        "git",
        f"--git-dir={git_dir}",
        f"--work-tree={work_tree}",
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "core.autocrlf=false",
        "-c",
        "core.quotepath=false",
        "-c",
        "safe.directory=*",
        *args,
        cwd=str(work_tree),
        env=_env(git_dir, index),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(), TIMEOUT)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        raise CheckpointError(f"git {args[0]} timed out") from None
    if check and proc.returncode != 0:
        raise CheckpointError(f"git {args[0]}: {err.decode(errors='replace').strip()[-300:]}")
    return proc.returncode or 0, out


@contextlib.asynccontextmanager
async def _locked(git_dir: Path) -> AsyncIterator[None]:
    """One capture or restore per workspace, across the API and the worker (same volume)."""

    def acquire() -> TextIO:
        git_dir.mkdir(parents=True, exist_ok=True)
        fh = open(git_dir / "moloko.lock", "w")  # noqa: SIM115 — closed in release
        fcntl.flock(fh, fcntl.LOCK_EX)
        return fh

    def release(fh: TextIO) -> None:
        fcntl.flock(fh, fcntl.LOCK_UN)
        fh.close()

    fh = await asyncio.to_thread(acquire)
    try:
        yield
    finally:
        await asyncio.to_thread(release, fh)


async def _ensure(git_dir: Path, work_tree: Path) -> None:
    if (git_dir / "HEAD").exists():
        return
    proc = await asyncio.create_subprocess_exec(
        "git",
        "init",
        "--quiet",
        "--bare",
        str(git_dir),
        env=_env(git_dir),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, err = await proc.communicate()
    if proc.returncode != 0:
        raise CheckpointError(f"git init: {err.decode(errors='replace').strip()[-300:]}")
    await asyncio.to_thread(_write_excludes, git_dir)


def _write_excludes(git_dir: Path) -> None:
    (git_dir / "info").mkdir(exist_ok=True)
    (git_dir / "info" / "exclude").write_text("\n".join(EXCLUDES) + "\n")


async def _head(git_dir: Path, work_tree: Path) -> str | None:
    code, out = await _git(
        git_dir, work_tree, "rev-parse", "--verify", "--quiet", f"{HEAD}^{{commit}}", check=False
    )
    return out.decode().strip() if code == 0 else None


async def changes(git_dir: Path, work_tree: Path, old: str | None, new: str) -> list[FileChange]:
    """Files that differ from ``old`` (None: nothing) to ``new``, with line counts."""
    base = old or EMPTY_TREE
    _, status = await _git(
        git_dir, work_tree, "diff-tree", "-r", "-z", "--no-renames", "--name-status", base, new
    )
    _, numstat = await _git(
        git_dir, work_tree, "diff-tree", "-r", "-z", "--no-renames", "--numstat", base, new
    )
    kinds: dict[str, str] = {}
    parts = status.decode(errors="replace").split("\0")
    for i in range(0, len(parts) - 1, 2):
        kinds[parts[i + 1]] = parts[i][:1]
    out: list[FileChange] = []
    for record in numstat.decode(errors="replace").split("\0"):
        fields = record.split("\t", 2)
        if len(fields) != 3:
            continue
        added, deleted, path = fields
        out.append(
            FileChange(
                path=path,
                status=kinds.get(path, "M"),
                additions=None if added == "-" else int(added),
                deletions=None if deleted == "-" else int(deleted),
            )
        )
    return out


async def _capture(git_dir: Path, work_tree: Path) -> Snapshot | None:
    await _ensure(git_dir, work_tree)
    parent = await _head(git_dir, work_tree)
    # The shadow index lives in the shadow directory and always matches the newest checkpoint,
    # so git only re-reads files whose size or time changed.
    await _git(git_dir, work_tree, "add", "--all", "--ignore-errors", "--", ".", check=False)
    _, tree_out = await _git(git_dir, work_tree, "write-tree")
    tree = tree_out.decode().strip()
    if parent is not None:
        _, parent_tree = await _git(git_dir, work_tree, "rev-parse", f"{parent}^{{tree}}")
        if parent_tree.decode().strip() == tree:
            return None
    args = ["commit-tree", tree, "-m", "moloko checkpoint"]
    if parent is not None:
        args += ["-p", parent]
    _, commit_out = await _git(git_dir, work_tree, *args)
    commit = commit_out.decode().strip()
    await _git(git_dir, work_tree, "update-ref", HEAD, commit)
    return Snapshot(commit, parent, tuple(await changes(git_dir, work_tree, parent, commit)))


async def capture(root: str | Path, workspace_id: uuid.UUID, work_tree: Path) -> Snapshot | None:
    """A new checkpoint of the workspace, or None when nothing changed since the last one."""
    if not await asyncio.to_thread(work_tree.is_dir):
        return None
    git_dir = shadow_dir(root, workspace_id)
    async with _locked(git_dir):
        return await _capture(git_dir, work_tree)


async def patch(
    root: str | Path, workspace_id: uuid.UUID, work_tree: Path, old: str | None, new: str, path: str
) -> tuple[str, bool]:
    """One file's unified diff between two checkpoints (text, cut at PATCH_LIMIT: truncated)."""
    git_dir = shadow_dir(root, workspace_id)
    _, out = await _git(
        git_dir,
        work_tree,
        "diff-tree",
        "-p",
        "--no-color",
        "--no-renames",
        "--no-ext-diff",
        old or EMPTY_TREE,
        new,
        "--",
        path,
    )
    text = out.decode(errors="replace")
    return text[:PATCH_LIMIT], len(text) > PATCH_LIMIT


async def restore(
    root: str | Path, workspace_id: uuid.UUID, work_tree: Path, target: str
) -> tuple[Snapshot | None, Snapshot | None]:
    """Put the workspace back to ``target``. Returns (checkpoint of the state before, checkpoint
    of the state after) — the first makes the restore itself undoable."""
    git_dir = shadow_dir(root, workspace_id)
    await asyncio.to_thread(work_tree.mkdir, parents=True, exist_ok=True)
    async with _locked(git_dir):
        before = await _capture(git_dir, work_tree)
        current = await _head(git_dir, work_tree)
        _, kind = await _git(git_dir, work_tree, "cat-file", "-t", target)
        if kind.decode().strip() != "commit":
            raise CheckpointError("not a checkpoint")
        # Files the target does not have go first, so a file and a folder of the same name
        # can swap places.
        if current is not None:
            diff = await changes(git_dir, work_tree, current, target)
            gone = [c.path for c in diff if c.status == "D"]
            await asyncio.to_thread(_remove_all, work_tree, gone)
        temp = git_dir / f"restore-{uuid.uuid4().hex}.index"
        try:
            await _git(git_dir, work_tree, "read-tree", target, index=temp)
            await _git(git_dir, work_tree, "checkout-index", "--all", "--force", index=temp)
        finally:
            temp.unlink(missing_ok=True)
        after = await _capture(git_dir, work_tree)
    return before, after


def _remove_all(work_tree: Path, paths: list[str]) -> None:
    for rel in paths:
        _remove(work_tree, rel)


def _remove(work_tree: Path, rel: str) -> None:
    """Delete one file the target checkpoint does not have; never through a symlink."""
    try:
        path = resolve(work_tree, rel)
    except Exception:  # noqa: BLE001 — a path we must not touch: leave it
        return
    if path.is_symlink() or path.is_file():
        path.unlink(missing_ok=True)
    elif path.is_dir():  # a gitlink (nested repository) the target did not have: keep it
        return
    parent = path.parent
    while parent != work_tree and parent.is_dir() and not any(parent.iterdir()):
        parent.rmdir()
        parent = parent.parent


def forget(root: str | Path, workspace_id: uuid.UUID) -> None:
    """Delete a workspace's checkpoints (its files were cleaned up)."""
    shutil.rmtree(shadow_dir(root, workspace_id), ignore_errors=True)
