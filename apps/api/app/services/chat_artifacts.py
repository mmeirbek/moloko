"""Artifacts in the chat: moloko makes or changes a page for the owner mid-answer ("сделай
график расходов", "сделай график синим").

Offered and run next to the memory and planner tools through the chat's narrow dispatcher
(``memory/chat_tools.py``; ``tools/runner.py`` is bound to an agent and a task), with the
agents' tool schemas and operations (``tools/builtin/artifacts.py``). No consent quote: an
artifact only changes moloko's own pages, every version is kept and the owner can archive it.
A version made here is linked to the chat and the answer, so the answer shows its card.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.providers.base import ToolCall, ToolSpec
from app.services.artifacts import ArtifactService, Origin
from app.tools.base import ScopeError
from app.tools.builtin import artifacts as tools
from app.tools.policy import schema_error

SPECS: tuple[ToolSpec, ...] = tuple(
    ToolSpec(t.name, t.description, t.input_schema) for t in tools.ARTIFACT_TOOLS
)
NAMES = frozenset(tools.NAMES)

INSTRUCTION = (
    "Artifacts: when the owner asks for a page, chart, dashboard, report, small app or "
    "document — or one would show the answer much better than text — make it with "
    "artifact_create; it appears under your answer and the owner opens it in moloko. When "
    "they ask to change one, call artifact_list / artifact_read, then artifact_update with "
    "the full new content. Say in a sentence what you made; don't repeat its content."
)


@dataclass(frozen=True)
class Result:
    content: str
    is_error: bool = False


async def run(
    sessionmaker: async_sessionmaker[AsyncSession],
    settings: Settings,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    message_id: uuid.UUID | None,
    call: ToolCall,
) -> Result:
    """One call of a chat answer. Never raises for a refused or invalid call."""
    tool = next((t for t in tools.ARTIFACT_TOOLS if t.name == call.name), None)
    args = call.arguments if isinstance(call.arguments, dict) else None
    if tool is None or args is None:
        return Result("Refused: unknown tool or arguments.", is_error=True)
    error = schema_error(tool.input_schema, args)
    if error:
        return Result(f"Refused: invalid arguments: {error}", is_error=True)
    origin = Origin("system", conversation_id=conversation_id, message_id=message_id)
    async with sessionmaker() as db:
        service = ArtifactService(db, settings)
        try:
            if call.name == "artifact_create":
                text = await tools.run_create(service, user_id, args, origin)
            elif call.name == "artifact_update":
                text = await tools.run_update(service, user_id, args, origin)
            elif call.name == "artifact_read":
                text = await tools.run_read(service, user_id, args)
            else:
                text = await tools.run_list(service, user_id, args)
        except (AppError, ScopeError) as exc:
            return Result(f"Refused: {getattr(exc, 'message', exc)}", is_error=True)
    return Result(text)
