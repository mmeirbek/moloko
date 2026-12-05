"""Chat prompts always carry the clock line, and the GitHub line (here: not connected); most
tests care about what follows them."""

import re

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
