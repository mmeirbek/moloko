"""Tier P: build the chat prompt for a case's memory state with moloko's own code (the same
calls as ``chat_prompt()``), so the eval always tests the current text. Never copy prompt
text here.

A case's episodes are free text with the date inside ("28.11.2026 выложил ролик…"), so they
are still rendered as facts: turning them into episode rows would need a structured date the
cases don't have (Tier S forms real episodes through reflection). Until help preferences
(PR 6) exist, a case's preferences go into the ``help_style`` profile block — where the
owner's words about help land today."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.memory import prompt
from app.memory.context import render_owner_context
from app.memory.profile import render_profile
from app.models.memory import Memory
from app.models.persona import Persona
from app.models.profile import ProfileBlock
from app.personas.builtin import BUILTIN_PERSONAS
from app.personas.service import persona_instruction
from evals.memory.cases import Case

MAX_CONTEXT_CHARS = 8000  # MEMORY_CONTEXT_MAX_CHARS default


@dataclass(frozen=True)
class Built:
    system: str
    messages: list[dict[str, Any]]
    memory_chars: int  # the owner block: profile, facts (what memory adds to the prompt)


def _personas() -> list[Persona]:
    return [
        Persona(id=uuid.uuid4(), key=b.key, name=b.name, instructions=b.instructions)
        for b in BUILTIN_PERSONAS
    ]


def build(case: Case) -> Built:
    personas = _personas()
    persona = next((p for p in personas if p.key == case.persona), None)
    blocks = dict(case.profile)
    if case.prefs:
        blocks["help_style"] = "\n".join(
            part for part in (blocks.get("help_style", ""), *case.prefs) if part
        )
    profile = render_profile({k: ProfileBlock(key=k, content=v) for k, v in blocks.items()})
    facts = [
        Memory(memory_type="user", title=f[:60], content=f, project=None, pinned=False)
        for f in (*case.facts, *case.episodes)
    ]
    owner = render_owner_context(profile, facts, MAX_CONTEXT_CHARS).text
    system = prompt.compose(
        prompt.ChatPrompt(
            instructions=persona_instruction(persona, personas),
            now=datetime.fromisoformat(case.now),
            owner=owner,
        )
    )
    return Built(system, [{"role": "user", "content": case.question}], len(owner))
