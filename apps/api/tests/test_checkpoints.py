"""Sprint 22: git checkpoints of a task's workspace — per turn, a diff per turn, revert."""

from __future__ import annotations

import subprocess
import uuid
from pathlib import Path

import pytest
from fastapi import FastAPI
from sqlalchemy import select, update

from app.models import AgentTurn, Task, WorkspaceCheckpoint
from app.providers import mock_provider
from app.services.users import UserService
from app.workspaces import checkpoints as git
from tests.conftest import (
    OWNER_PASSWORD,
    OWNER_USERNAME,
    AppFactory,
    RecordingQueue,
    csrf_headers,
    drain,
    logged_in_client,
    run_agent,
)
from tests.tools_helpers import scripted, tool_agent


def run_git(cwd: Path, *args: str) -> str:
    return subprocess.run(  # noqa: S603 — fixed program, test arguments
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


async def test_capture_and_restore_leave_the_projects_own_git_alone(tmp_path: Path) -> None:
    ws_id = uuid.uuid4()
    tree = tmp_path / str(ws_id)
    tree.mkdir()
    run_git(tree, "init", "-q")
    (tree / "app.py").write_text("print(1)\n")
    run_git(tree, "add", ".")
    run_git(tree, "commit", "-qm", "own")
    own_head = run_git(tree, "rev-parse", "HEAD")
    (tree / "node_modules").mkdir()
    (tree / "node_modules" / "big.js").write_text("x")

    first = await git.capture(tmp_path, ws_id, tree)
    assert first is not None and [f.path for f in first.files] == ["app.py"]  # no .git, no deps
    assert await git.capture(tmp_path, ws_id, tree) is None  # nothing changed

    (tree / "app.py").write_text("print(2)\n")
    (tree / "new.md").write_text("hi\n")
    second = await git.capture(tmp_path, ws_id, tree)
    assert second is not None and second.parent == first.commit
    assert {(f.path, f.status, f.additions, f.deletions) for f in second.files} == {
        ("app.py", "M", 1, 1),
        ("new.md", "A", 1, 0),
    }
    text, truncated = await git.patch(tmp_path, ws_id, tree, second.parent, second.commit, "app.py")
    assert "-print(1)" in text and "+print(2)" in text and not truncated

    before, after = await git.restore(tmp_path, ws_id, tree, first.commit)
    assert before is None  # the current state already was the newest checkpoint
    assert after is not None and after.parent == second.commit  # the revert is a checkpoint too
    assert (tree / "app.py").read_text() == "print(1)\n" and not (tree / "new.md").exists()
    assert (tree / "node_modules" / "big.js").exists()  # excluded files are never touched
    # The project's own repository: same HEAD, same index; it only sees the file change.
    assert run_git(tree, "rev-parse", "HEAD") == own_head
    assert run_git(tree, "status", "--porcelain") == "?? node_modules/"  # as before
    assert not (tree / ".git" / "refs" / "moloko").exists()


@pytest.fixture
async def coding_app(app_factory: AppFactory, tmp_path: Path) -> FastAPI:
    app = await app_factory(workspace_root=str(tmp_path / "ws"))
    async with app.state.db.sessionmaker() as db:
        await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    app.state.queue = RecordingQueue()
    return app


async def test_each_turn_that_changes_files_is_a_checkpoint_the_owner_can_go_back_to(
    coding_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        mock_provider,
        "_handlers",
        [
            scripted(
                ("fs_write", {"path": "main.py", "content": "v1\n"}),
                ("fs_read", {"path": "main.py"}),  # changes nothing: no checkpoint
                ("fs_write", {"path": "main.py", "content": "v2\n"}),
                "Done.",
            )
        ],
    )
    async with logged_in_client(coding_app) as client:
        agent = await tool_agent(client, tools=["fs_write", "fs_read"])
        task_id = (await run_agent(client, agent["id"], "Code")).json()["task"]["id"]
        await drain(coding_app, coding_app.state.queue)
        points = (await client.get(f"/api/v1/tasks/{task_id}/checkpoints")).json()
        assert [(p["kind"], p["files_changed"]) for p in points] == [("turn", 1), ("turn", 1)]
        first, second = points
        async with coding_app.state.db.sessionmaker() as db:
            turns = {t.id: t.ordinal for t in (await db.execute(select(AgentTurn))).scalars()}
        assert [turns[uuid.UUID(p["turn_id"])] for p in points] == [1, 3]

        files = (
            await client.get(f"/api/v1/tasks/{task_id}/checkpoints/{second['id']}/files")
        ).json()
        assert files == [{"path": "main.py", "status": "M", "additions": 1, "deletions": 1}]
        patch = (
            await client.get(
                f"/api/v1/tasks/{task_id}/checkpoints/{second['id']}/patch",
                params={"path": "main.py"},
            )
        ).json()
        assert "-v1" in patch["patch"] and "+v2" in patch["patch"]
        bad = await client.get(
            f"/api/v1/tasks/{task_id}/checkpoints/{second['id']}/patch",
            params={"path": "../etc/passwd"},
        )
        assert bad.status_code == 422

        # While an agent works in that folder, going back is refused.
        async with coding_app.state.db.sessionmaker() as db:
            await db.execute(
                update(Task).where(Task.id == uuid.UUID(task_id)).values(status="running")
            )
            await db.commit()
        url = f"/api/v1/tasks/{task_id}/checkpoints/{first['id']}/revert"
        busy = await client.post(url, headers=await csrf_headers(client))
        assert busy.status_code == 409 and busy.json()["error"]["code"] == "workspace_busy"
        async with coding_app.state.db.sessionmaker() as db:
            await db.execute(
                update(Task).where(Task.id == uuid.UUID(task_id)).values(status="completed")
            )
            await db.commit()

        reverted = await client.post(url, headers=await csrf_headers(client))
        assert reverted.status_code == 200, reverted.text
        assert reverted.json()["kind"] == "revert"
        ws = (await client.get(f"/api/v1/tasks/{task_id}/workspace")).json()
        root = Path(coding_app.state.settings.workspace_root) / ws["id"]
        assert (root / "main.py").read_text() == "v1\n"

        # The revert is a checkpoint too: going "back" to it again restores v2.
        points = (await client.get(f"/api/v1/tasks/{task_id}/checkpoints")).json()
        assert [p["kind"] for p in points] == ["turn", "turn", "revert"]
        url = f"/api/v1/tasks/{task_id}/checkpoints/{second['id']}/revert"
        assert (await client.post(url, headers=await csrf_headers(client))).status_code == 200
        assert (root / "main.py").read_text() == "v2\n"
    async with coding_app.state.db.sessionmaker() as db:
        rows = (await db.execute(select(WorkspaceCheckpoint))).scalars().all()
    assert len(rows) == 4
