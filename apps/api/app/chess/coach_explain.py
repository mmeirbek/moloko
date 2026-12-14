"""The teacher's words (#127), streamed sentence by sentence. The engine work is done before the
stream starts (errors are ordinary HTTP errors); the stream only calls the model, checks every
sentence (``coach.SentenceGate``) and stores the result. One priced call per request, within the
monthly limit and the paid-keys switch; without a usable model the template is streamed.
"""

from __future__ import annotations

import contextlib
import logging
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.chess import coach, coach_service
from app.chess.client import CoachEngine
from app.chess.service import model_by_name, review_target
from app.core.config import Settings
from app.core.errors import AppError, NotFound
from app.events import bus
from app.memory.context import project_memory_context
from app.models.chess_coach import ChessCoachSession
from app.providers.base import ChatMessage, ChatRequest, ChatResult, ProviderError
from app.providers.gateway import ModelGateway, ModelTarget
from app.services import owner_settings

logger = logging.getLogger("moloko.chess")

PROJECT = "шахматы"
MEMORY_CHARS = 1500

Event = tuple[str, dict[str, Any]]


@dataclass
class Prepared:
    """Everything the stream needs, computed before it starts."""

    system: str
    data: str
    allowed: dict[int, set[str]]
    template: str
    facts: dict[str, Any]  # the first event: arrows, lines, verdict
    replay: tuple[str, str] | None = None  # (text, kind) already stored: no model call
    store: tuple[uuid.UUID, int, str] | None = None  # (game, ply, uci) to save the words on
    names: list[str] = field(default_factory=list)


async def coach_target(
    db: AsyncSession, gateway: ModelGateway, settings: Settings, user_id: uuid.UUID
) -> ModelTarget:
    """CHESS_COACH_MODEL → CHESS_REVIEW_MODEL → CHAT_SUMMARY_MODEL → the default model."""
    settings = await owner_settings.effective(db, user_id, settings)
    name = settings.chess_coach_model.strip()
    if name:
        return await model_by_name(db, gateway, user_id, name)
    return await review_target(db, gateway, settings, user_id)


async def model_name(
    db: AsyncSession, gateway: ModelGateway, settings: Settings, user_id: uuid.UUID
) -> str | None:
    if not (await owner_settings.effective(db, user_id, settings)).chess_coach_enabled:
        return None
    try:
        return (await coach_target(db, gateway, settings, user_id)).model
    except AppError:
        return None


# --- preparing ---------------------------------------------------------------------------------


def _tactic_names(*groups: list[dict[str, Any]]) -> set[str]:
    return {str(n) for group in groups for t in group for n in (t.get("names") or [])}


def prepare_comment(game: ChessCoachSession, ply: int, why: bool) -> Prepared:
    """The words on the owner's move at ``ply``: stored model words are replayed; a good move
    keeps its template unless the owner asked "why?"."""
    index = next((i for i, m in enumerate(game.moves) if m["ply"] == ply and m["by"] == "me"), None)
    if index is None:
        raise NotFound("Move not found.")
    move = game.moves[index]
    facts = {
        "ply": ply,
        "class": move["class"],
        "arrows": move.get("arrows") or [],
        "best_san": move.get("best_san") or "",
    }
    base = Prepared(system="", data="", allowed={}, template=move["comment"], facts=facts)
    if move.get("comment_kind") in ("model", "model_cut"):
        base.replay = (move["comment"], move["comment_kind"])
        return base
    if move["class"] in ("best", "good") and not why:
        base.replay = (move["comment"], "template")
        return base
    recent = [m["san"] for m in game.moves[max(0, index - coach_service.RECENT) : index]]
    verdict = coach.Verdict(
        move["class"],
        move["win_before"],
        move["win_after"],
        move.get("best_uci") or "",
        move.get("best_san") or "",
        move.get("lines_before") or [],
    )
    lines = [(ply, [move["san"]]), (ply + 1, move.get("threat_line") or [])]
    lines += [(ply, line["pv_san"]) for line in verdict.lines]
    if recent:
        lines.append((ply - len(recent), recent))
    allowed = coach.allowed_from(lines)
    allowed.setdefault(0, set()).update(
        _tactic_names(move.get("tactics") or [], move.get("best_tactics") or [])
    )
    base.system = coach.MOVE_INSTRUCTIONS
    base.data = coach.move_data(
        color=game.my_color,
        fen_before=move["fen_before"],
        ply=ply,
        played_san=move["san"],
        verdict=verdict,
        recent=recent,
        played_tactics=move.get("tactics") or [],
        best_tactics=move.get("best_tactics") or [],
        threat_line=move.get("threat_line") or [],
        material=move.get("material"),
    )
    base.allowed = allowed
    base.store = (game.id, ply, move["uci"])
    return base


async def prepare_ask(
    engine: CoachEngine,
    settings: Settings,
    *,
    fen: str | None,
    pgn: str | None,
    question: str,
) -> Prepared:
    """ "What to do here?" about a FEN or the end of a PGN: MultiPV 3 and the board's facts."""
    recent: list[str] = []
    if pgn:
        parsed = await engine.parse(pgn)
        fen = str(parsed["final_fen"])
        recent = [str(p["san"]) for p in parsed["plies"]][-coach_service.RECENT :]
    if not fen:
        from app.chess.client import ChessInvalid

        raise ChessInvalid("Give a FEN or a PGN.")
    position = (await engine.evaluate([fen], multipv=3, nodes=settings.chess_coach_ask_nodes))[0]
    fen = str(position["fen"])
    ply = coach.next_ply(fen)
    lines = coach.lines_of(position, ply)
    found = await engine.facts([{"fen": fen}] + [{"fen": fen, "uci": ln["uci"]} for ln in lines])
    facts = found[0]["position"]
    line_tactics = [f["move"]["tactics"] for f in found[1:]]
    arrows = [
        {"from": ln["uci"][:2], "to": ln["uci"][2:4], "kind": "good" if i == 0 else "idea"}
        for i, ln in enumerate(lines)
        if len(ln["uci"]) >= 4
    ]
    if lines:
        for t in coach.teaching_tactics(line_tactics[0])[:1]:
            arrows += [
                {"from": str(t["from"]), "to": str(target), "kind": "idea"}
                for target in t.get("targets") or []
            ]
    allowed = coach.allowed_from(
        [(ply, ln["pv_san"]) for ln in lines] + ([(ply - len(recent), recent)] if recent else [])
    )
    hanging = facts.get("hanging") or {}
    allowed.setdefault(0, set()).update(
        _tactic_names(*line_tactics) | set(hanging.get("w") or []) | set(hanging.get("b") or [])
    )
    return Prepared(
        system=coach.ASK_INSTRUCTIONS,
        data=coach.position_data(
            fen=fen,
            ply=ply,
            lines=lines,
            facts=facts,
            line_tactics=line_tactics,
            recent=recent,
            question=question,
        ),
        allowed=allowed,
        template=coach.template_position(lines, facts, ply),
        facts={
            "fen": fen,
            "ply": ply,
            "over": position.get("over"),
            "in_check": bool(facts.get("in_check")),
            "arrows": arrows[:6],
            "lines": [
                {
                    "san": ln["san"],
                    "uci": ln["uci"],
                    "win": ln["win"],
                    "line": coach.line_text(ply, ln["pv_san"][:8]),
                }
                for ln in lines
            ],
        },
    )


# --- streaming ---------------------------------------------------------------------------------


async def _template(prepared: Prepared, kind: str = "template") -> AsyncIterator[Event]:
    text = prepared.replay[0] if prepared.replay else prepared.template
    gate = coach.SentenceGate({})
    for sentence in [*gate.feed(text), *gate.flush()] if text else []:
        yield "delta", {"text": sentence}
    yield "done", {"kind": kind, "removed": 0, "model": None, "text": text}


async def stream(
    sessionmaker: async_sessionmaker[AsyncSession],
    gateway: ModelGateway,
    settings: Settings,
    user_id: uuid.UUID,
    prepared: Prepared,
) -> AsyncIterator[Event]:
    from app.services import usage as ledger
    from app.services.usage import ensure_within_budget

    yield "facts", prepared.facts
    if prepared.replay is not None:
        async for event in _template(prepared, prepared.replay[1]):
            yield event
        return
    target: ModelTarget | None = None
    memory = ""
    try:
        async with sessionmaker() as db:
            if (await owner_settings.effective(db, user_id, settings)).chess_coach_enabled:
                target = await coach_target(db, gateway, settings, user_id)
                await ensure_within_budget(db, user_id, target)
                memory = await project_memory_context(db, user_id, PROJECT, MEMORY_CHARS)
    except AppError as exc:
        logger.info("chess_coach_template", extra={"reason": type(exc).__name__})
        target = None
    if target is None:
        async for event in _template(prepared):
            yield event
        await _store(sessionmaker, user_id, prepared, prepared.template, "template")
        return
    content = f"{memory}\n\n{prepared.data}" if memory else prepared.data
    gate = coach.SentenceGate(prepared.allowed)
    kept: list[str] = []
    result: ChatResult | None = None
    incomplete = False
    try:
        async for chunk in gateway.stream(
            target,
            ChatRequest(
                model=target.model,
                system=prepared.system,
                messages=(ChatMessage(role="user", content=content),),
                max_tokens=settings.chess_coach_max_tokens,
            ),
        ):
            for sentence in gate.feed(chunk.text) if chunk.text else []:
                kept.append(sentence)
                yield "delta", {"text": sentence}
            if chunk.result is not None:
                result = chunk.result
        for sentence in gate.flush():
            kept.append(sentence)
            yield "delta", {"text": sentence}
    except ProviderError as exc:
        logger.info("chess_coach_model_failed", extra={"kind": exc.kind})
        incomplete = True
    if result is not None:
        async with sessionmaker() as db:
            await ledger.record(
                db, user_id=user_id, target=target, usage=result.usage, source="chess"
            )
            await bus.commit(db)
    if not kept:
        # Nothing trustworthy came back (the model failed or made up every move): the template.
        async for event in _template(prepared):
            yield event
        await _store(sessionmaker, user_id, prepared, prepared.template, "template")
        return
    text = " ".join(kept)
    kind = "model_cut" if gate.removed else "model"
    await _store(sessionmaker, user_id, prepared, text, kind)
    yield (
        "done",
        {
            "kind": kind,
            "removed": gate.removed,
            "model": target.model,
            "text": text,
            "incomplete": incomplete,
        },
    )


async def _store(
    sessionmaker: async_sessionmaker[AsyncSession],
    user_id: uuid.UUID,
    prepared: Prepared,
    text: str,
    kind: str,
) -> None:
    if prepared.store is None:
        return
    game_id, ply, uci = prepared.store
    async with sessionmaker() as db:
        with contextlib.suppress(NotFound):  # the game is gone
            await coach_service.set_comment(db, user_id, game_id, ply, uci, text, kind)
