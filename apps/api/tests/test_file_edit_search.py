"""fs_edit, fs_grep, fs_glob and fs_read slices: confined to the workspace, bounded output."""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.models.agent import Agent
from app.tools.base import BaseTool, ScopeError, ToolContext, ToolFailed
from app.tools.builtin import files as files_module
from app.tools.builtin import files_search
from app.tools.registry import BUILTIN
from tests.conftest import make_settings

WS_ID = uuid.uuid4()


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    async def no_record(*_: Any) -> None:
        return None

    monkeypatch.setattr(files_module, "_record", no_record)
    ws = tmp_path / "ws" / str(WS_ID)
    ws.mkdir(parents=True)
    (tmp_path / "secret.txt").write_text("password = hunter2\n")
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "s.py").write_text("password = hunter2\n")
    return ws


def ctx(root: Path, **settings: Any) -> ToolContext:
    async def workspace() -> Any:
        return SimpleNamespace(id=WS_ID)

    return ToolContext(
        user_id=uuid.uuid4(),
        agent=Agent(id=uuid.uuid4(), name="A", allowed_tools=[]),
        task_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        settings=make_settings(workspace_root=str(root.parent), **settings),
        sessionmaker=None,  # type: ignore[arg-type]
        workspace=workspace,
        sandbox=None,
    )


async def call(root: Path, name: str, args: dict[str, Any], **settings: Any) -> str:
    """Like the runner: the scope check, then the call."""
    tool: BaseTool = BUILTIN[name]
    c = ctx(root, **settings)
    await tool.check_scope(c, args)
    return (await tool.run(c, args)).text


ESCAPES = {
    "fs_edit": lambda p: {"path": p, "old_text": "password", "new_text": "x"},
    "fs_read": lambda p: {"path": p, "offset": 1, "limit": 5},
    "fs_grep": lambda p: {"pattern": "password", "path": p},
    "fs_glob": lambda p: {"pattern": "*", "path": p},
}


@pytest.mark.parametrize("tool", list(ESCAPES))
async def test_new_file_tools_stay_in_the_workspace(root: Path, tool: str) -> None:
    os.symlink(root.parent.parent / "secret.txt", root / "link.txt")
    os.symlink(root.parent.parent / "outside", root / "out")
    for path in ("../../secret.txt", "/etc/passwd", "link.txt", "out", "out/s.py"):
        with pytest.raises(ScopeError):
            await call(root, tool, ESCAPES[tool](path))
    assert (root.parent.parent / "secret.txt").read_text() == "password = hunter2\n"


async def test_search_never_follows_a_link_out_of_the_workspace(root: Path) -> None:
    (root / "src").mkdir()
    (root / "src" / "a.py").write_text("password = 1\n")
    os.symlink(root.parent.parent / "secret.txt", root / "src" / "link.py")
    os.symlink(root.parent.parent / "outside", root / "src" / "out")
    grep = await call(root, "fs_grep", {"pattern": "password"})
    assert grep == "src/a.py:1:password = 1"
    assert await call(root, "fs_glob", {"pattern": "*.py"}) == "src/a.py"


async def test_edit_replaces_exactly_one_occurrence(root: Path) -> None:
    (root / "a.py").write_text("x = 1\ny = 1\nx = 1\n")
    with pytest.raises(ToolFailed, match="2 times"):
        await call(root, "fs_edit", {"path": "a.py", "old_text": "x = 1", "new_text": "x = 2"})
    with pytest.raises(ToolFailed, match="not found"):
        await call(root, "fs_edit", {"path": "a.py", "old_text": "z = 1", "new_text": "z"})
    assert (root / "a.py").read_text() == "x = 1\ny = 1\nx = 1\n"

    out = await call(
        root, "fs_edit", {"path": "a.py", "old_text": "y = 1\nx = 1", "new_text": "y = 3\nx = 3"}
    )
    assert (root / "a.py").read_text() == "x = 1\ny = 3\nx = 3\n"
    assert "    2  y = 3" in out


async def test_edit_replace_all_and_crlf_kept(root: Path) -> None:
    (root / "a.txt").write_bytes(b"old\r\nold\r\nkeep\r\n")
    await call(
        root,
        "fs_edit",
        {"path": "a.txt", "old_text": "old", "new_text": "new", "replace_all": True},
    )
    assert (root / "a.txt").read_bytes() == b"new\r\nnew\r\nkeep\r\n"


async def test_edit_refuses_binary_files(root: Path) -> None:
    (root / "b.bin").write_bytes(b"\x00\x01old")
    with pytest.raises(ToolFailed, match="binary"):
        await call(root, "fs_edit", {"path": "b.bin", "old_text": "old", "new_text": "new"})


async def test_grep_is_bounded_and_skips_binary_and_large_files(root: Path) -> None:
    (root / "many.txt").write_text("hit\n" * 30)
    (root / "b.bin").write_bytes(b"\x00hit\n")
    (root / "big.txt").write_text("hit\n" + "x" * 2000)
    (root / "node_modules").mkdir()
    (root / "node_modules" / "m.txt").write_text("hit\n")
    out = await call(
        root,
        "fs_grep",
        {"pattern": "HIT", "ignore_case": True, "max_results": 5},
        workspace_max_file_bytes=1000,
    )
    lines = out.splitlines()
    assert lines[:5] == [f"many.txt:{n}:hit" for n in range(1, 6)]
    assert lines[5].startswith("[stopped at 5 matches")
    assert "1 binary file(s) skipped" in lines[5] and "1 file(s) over 1000 bytes" in lines[5]
    assert len(lines) == 6

    out = await call(root, "fs_grep", {"pattern": "hit", "glob": "m.txt", "path": "node_modules"})
    assert out == "node_modules/m.txt:1:hit"


async def test_grep_stops_a_catastrophic_pattern(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(files_search, "GREP_SECONDS", 0.5)
    (root / "a.txt").write_text("a" * 40 + "b\n")
    with pytest.raises(ToolFailed, match="longer than"):
        await call(root, "fs_grep", {"pattern": "(a+)+$"})


async def test_grep_rejects_an_invalid_pattern_before_running(root: Path) -> None:
    with pytest.raises(ScopeError, match="regular expression"):
        await call(root, "fs_grep", {"pattern": "(unclosed"})


async def test_glob_patterns(root: Path) -> None:
    (root / "src" / "deep").mkdir(parents=True)
    for rel in ("top.ts", "src/a.ts", "src/deep/b.ts", "src/deep/c.py"):
        (root / rel).write_text("")
    os.utime(root / "src/a.ts", (1, 1))
    assert (await call(root, "fs_glob", {"pattern": "*.ts"})).splitlines()[-1] == "src/a.ts"
    assert sorted((await call(root, "fs_glob", {"pattern": "src/**/*.ts"})).splitlines()) == [
        "src/a.ts",
        "src/deep/b.ts",
    ]
    assert await call(root, "fs_glob", {"pattern": "*.py", "path": "src/deep"}) == "src/deep/c.py"


async def test_read_in_slices(root: Path) -> None:
    (root / "big.txt").write_text("".join(f"line {n}\n" for n in range(1, 3001)))
    with pytest.raises(ToolFailed, match="offset"):
        await call(root, "fs_read", {"path": "big.txt"}, workspace_max_file_bytes=10_000)

    out = await call(root, "fs_read", {"path": "big.txt", "offset": 10, "limit": 3})
    assert out == "line 10\nline 11\nline 12\n[lines 10-12; more follow: offset=13]"
    out = await call(root, "fs_read", {"path": "big.txt", "offset": 2999})
    assert out == "line 2999\nline 3000\n[lines 2999-3000; end of file]"
    # the byte limit bounds a slice too
    out = await call(
        root, "fs_read", {"path": "big.txt", "limit": 2000}, workspace_max_file_bytes=1000
    )
    assert out.endswith("more follow: offset=124]")
