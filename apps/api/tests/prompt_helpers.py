"""Chat prompts always carry the GitHub line (here: not connected), and the clock opens the
message being answered; most tests care about what else is there."""

import re

from app.memory.prompt import MESSAGE_FOLLOWS
from app.providers.base import ChatRequest
from app.services.chat_github import GitHubState, instruction

_CLOCK = re.compile(r"^Current date and time for the owner: [^\n]*\n*", re.MULTILINE)
# What every chat is told while GitHub is not connected (services/chat_github.py).
NO_GITHUB = instruction(GitHubState("missing"), reads="none", hand_off=False)


def without_clock(system: str | None) -> str | None:
    """The system prompt without the clock line and the «GitHub is not connected» line; None
    when nothing else is left."""
    rest = _CLOCK.sub("", system or "")
    rest = rest.replace(f"\n\n{NO_GITHUB}", "").replace(NO_GITHUB, "").strip()
    return rest or None


def data_of(req: ChatRequest) -> str:
    """The clock and the fenced data that open the chat message being answered ("" when the
    newest owner message has none)."""
    last = next((m.content for m in reversed(req.messages) if m.role == "user"), "")
    data, follows, _ = last.rpartition(f"\n{MESSAGE_FOLLOWS}\n")
    return data if follows else ""
