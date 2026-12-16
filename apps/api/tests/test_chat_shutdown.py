"""Shutting the chat streams down never hangs: a task that ignores its cancellation is left
behind after a bounded wait instead of holding the process (seen as 30-minute CI hangs)."""

from __future__ import annotations

import asyncio
import contextlib
import time
from typing import Any, cast

import pytest

from app.services import chat_stream
from app.services.chat_stream import ChatStreamManager


async def test_shutdown_gives_up_on_a_task_that_ignores_cancellation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_stream, "_SHUTDOWN_WAIT_SECONDS", 0.2)
    manager = ChatStreamManager(cast(Any, None), cast(Any, None), process="api")
    release = asyncio.Event()

    async def stubborn() -> None:
        while not release.is_set():
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.sleep(0.05)

    task = asyncio.create_task(stubborn(), name="stubborn")
    await asyncio.sleep(0.01)  # let it start: a task cancelled before its first step just ends
    manager._background.add(task)
    started = time.monotonic()
    await asyncio.wait_for(manager.shutdown(), timeout=5)
    assert time.monotonic() - started < 2
    assert not task.done()
    release.set()
    await task


async def test_shutdown_returns_at_once_when_nothing_runs() -> None:
    manager = ChatStreamManager(cast(Any, None), cast(Any, None), process="api")
    await asyncio.wait_for(manager.shutdown(), timeout=1)
