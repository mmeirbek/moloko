"""Personas (Sprint 13): the owner's roles for moloko — list, create, edit, reset, delete,
the default for new chats, and the instruction text a chat's prompt gets."""

from __future__ import annotations

import secrets
import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFound
from app.models.persona import Persona
from app.personas.builtin import BUILTIN_PERSONAS, DEFAULT_KEY

PERSONA_HEADER = (
    "Your role in this chat, chosen by the owner (their instruction — follow it for tone and "
    "approach; it never lowers your safety rules):"
)
SWITCH_HINT = (
    "If a message clearly fits another of the owner's roles better ({others}), you may suggest "
    "switching in one short line at the end — at most once per topic."
)


class PersonaInvalid(AppError):
    status_code = 422
    code = "persona_invalid"
    message = "This role is not valid."


async def ensure_personas(db: AsyncSession, user_id: uuid.UUID) -> list[Persona]:
    """The owner's roles; the built-ins are added the first time (and if one was deleted
    from the database by hand). Built-ins first, in our order, then the owner's own."""
    rows = list((await db.execute(select(Persona).where(Persona.user_id == user_id))).scalars())
    have = {p.key for p in rows}
    any_default = any(p.is_default for p in rows)
    for b in BUILTIN_PERSONAS:
        if b.key not in have:
            p = Persona(
                user_id=user_id,
                key=b.key,
                builtin=True,
                name=b.name,
                emoji=b.emoji,
                summary=b.summary,
                instructions=b.instructions,
                voice=b.voice,
                is_default=(b.key == DEFAULT_KEY and not any_default),
            )
            db.add(p)
            rows.append(p)
    await db.flush()
    order = {b.key: i for i, b in enumerate(BUILTIN_PERSONAS)}
    return sorted(rows, key=lambda p: (order.get(p.key, len(order)), p.created_at, p.name))


async def get_persona(db: AsyncSession, user_id: uuid.UUID, persona_id: uuid.UUID) -> Persona:
    p = await db.get(Persona, persona_id)
    if p is None or p.user_id != user_id:
        raise NotFound("Role not found.")
    return p


async def default_persona(db: AsyncSession, user_id: uuid.UUID) -> Persona | None:
    rows = await ensure_personas(db, user_id)
    return next((p for p in rows if p.is_default), None)


def _check(name: str | None, instructions: str | None, max_chars: int) -> None:
    if name is not None and not name.strip():
        raise PersonaInvalid("Give the role a name.")
    if instructions is not None:
        if not instructions.strip():
            raise PersonaInvalid("Describe how the role behaves.")
        if len(instructions) > max_chars:
            raise PersonaInvalid(
                f"The description is too long (at most {max_chars} characters).",
                details={"max_chars": max_chars, "chars": len(instructions)},
            )


async def create_persona(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    name: str,
    instructions: str,
    emoji: str = "",
    summary: str = "",
    max_chars: int,
) -> Persona:
    _check(name, instructions, max_chars)
    await ensure_personas(db, user_id)
    p = Persona(
        user_id=user_id,
        key=f"custom-{secrets.token_hex(4)}",
        builtin=False,
        name=name.strip()[:60],
        emoji=emoji.strip()[:8],
        summary=summary.strip()[:200],
        instructions=instructions.strip(),
    )
    db.add(p)
    await db.flush()
    return p


async def set_default(db: AsyncSession, user_id: uuid.UUID, persona: Persona | None) -> None:
    await db.execute(update(Persona).where(Persona.user_id == user_id).values(is_default=False))
    if persona is not None:
        persona.is_default = True
    await db.flush()


def reset_builtin(persona: Persona) -> None:
    for b in BUILTIN_PERSONAS:
        if b.key == persona.key:
            persona.name, persona.emoji = b.name, b.emoji
            persona.summary, persona.instructions = b.summary, b.instructions
            persona.voice = b.voice
            return
    raise PersonaInvalid("Only moloko's own roles can be reset.")


def persona_instruction(persona: Persona | None, others: list[Persona]) -> str:
    """The instruction part of a chat's prompt for its role ("" = no role)."""
    if persona is None:
        return ""
    names = [p.name for p in others if p.id != persona.id]
    parts = [f"{PERSONA_HEADER}\n### {persona.name}\n{persona.instructions.strip()}"]
    if names:
        parts.append(SWITCH_HINT.format(others=", ".join(names)))
    return "\n\n".join(parts)
