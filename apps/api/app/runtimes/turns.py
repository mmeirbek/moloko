"""Turns of a run (sprint 22, the T3 Code model): the run is the thread, each model call of
moloko's own loop or each turn of an agent CLI is a row in ``agent_turns``.

A turn is opened before the call and closed in the same transaction as the run's checkpoint.
A turn still open when its run starts again was cut off (the worker died or stopped): it is
closed as ``interrupted`` and the run goes on from its checkpoint — never replayed blind.
Callers commit (``bus.commit``), so the ``turn.updated`` events go out with the state.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.events import bus
from app.models.agent import AgentTurn
from app.providers.base import ChatMessage

EXCERPT = 2000
RUNNING = "running"


def turn_payload(turn: AgentTurn) -> dict[str, Any]:
    from app.schemas.tasks import TurnOut  # schemas → models only; kept out of import time

    return TurnOut.model_validate(turn).model_dump(mode="json")


async def _announce(db: AsyncSession, turn: AgentTurn, agent_id: uuid.UUID | None) -> None:
    await db.flush()
    await bus.emit(
        db,
        user_id=turn.user_id,
        type="turn.updated",
        agent_id=agent_id,
        task_id=turn.task_id,
        run_id=turn.run_id,
        payload={"turn": turn_payload(turn)},
    )


async def open_turns(db: AsyncSession, run_id: uuid.UUID) -> list[AgentTurn]:
    rows = await db.execute(
        select(AgentTurn)
        .where(AgentTurn.run_id == run_id, AgentTurn.status == RUNNING)
        .order_by(AgentTurn.ordinal)
        .with_for_update()
    )
    return list(rows.scalars())


async def close_open(
    db: AsyncSession,
    run_id: uuid.UUID,
    status: str,
    *,
    agent_id: uuid.UUID | None = None,
    error_code: str | None = None,
) -> int:
    """Close the run's open turns (interrupted / failed). Returns how many."""
    turns = await open_turns(db, run_id)
    for turn in turns:
        turn.status = status
        turn.error_code = error_code
        turn.finished_at = datetime.now(UTC)
        await _announce(db, turn, agent_id)
    return len(turns)


def new_input(transcript: list[ChatMessage]) -> list[dict[str, Any]]:
    """What a model call answers that the previous one did not see: everything after the last
    assistant message (the task, tool results, the owner's notes), in excerpts."""
    start = 0
    for i in range(len(transcript) - 1, -1, -1):
        if transcript[i].role == "assistant":
            start = i + 1
            break
    return [
        {
            "role": m.role,
            "text": m.content[:EXCERPT],
            **({"tool_call_id": m.tool_call_id} if m.tool_call_id else {}),
            **({"is_error": True} if m.is_error else {}),
        }
        for m in transcript[start:]
    ]


async def open_turn(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    run_id: uuid.UUID,
    task_id: uuid.UUID,
    agent_id: uuid.UUID | None,
    kind: str,
    model: str | None,
    input: list[dict[str, Any]],
) -> AgentTurn:
    """Start the next turn. A turn left open by an earlier attempt is closed as interrupted
    first, so a run never has two open turns."""
    await close_open(db, run_id, "interrupted", agent_id=agent_id, error_code="restarted")
    last = (
        await db.execute(select(func.max(AgentTurn.ordinal)).where(AgentTurn.run_id == run_id))
    ).scalar()
    turn = AgentTurn(
        user_id=user_id,
        run_id=run_id,
        task_id=task_id,
        ordinal=int(last or 0) + 1,
        kind=kind,
        status=RUNNING,
        model=model,
        input=input,
        started_at=datetime.now(UTC),
    )
    db.add(turn)
    await _announce(db, turn, agent_id)
    return turn


async def finish_turn(
    db: AsyncSession,
    *,
    run_id: uuid.UUID,
    agent_id: uuid.UUID | None,
    step: int,
    output: str | None,
    tool_calls: list[dict[str, Any]] | None = None,
    usage: dict[str, Any] | None = None,
    cost: Decimal | None = None,
) -> AgentTurn | None:
    """Close the run's open turn as completed (None when there is no open turn)."""
    turns = await open_turns(db, run_id)
    if not turns:
        return None
    turn = turns[-1]
    turn.status = "completed"
    turn.step = step
    if output is not None:
        turn.output = output[: EXCERPT * 10]
    if tool_calls is not None:
        turn.tool_calls = tool_calls
    if usage is not None:
        turn.usage = {**(turn.usage or {}), **usage}
    if cost is not None:
        turn.cost_usd = cost
    turn.finished_at = datetime.now(UTC)
    await _announce(db, turn, agent_id)
    return turn


async def add_item(
    db: AsyncSession, run_id: uuid.UUID, item: dict[str, Any], *, output: str | None = None
) -> None:
    """A CLI turn's finished step (a command, a file edit…) or its latest message."""
    turns = await open_turns(db, run_id)
    if not turns:
        return
    turn = turns[-1]
    if output is not None:
        turn.output = output[: EXCERPT * 10]
    else:
        turn.items = [*(turn.items or []), item]
