"""Chat prompts always carry the clock line; most tests care about what follows it."""

import re

_CLOCK = re.compile(r"^Current date and time for the owner: [^\n]*\n*", re.MULTILINE)


def without_clock(system: str | None) -> str | None:
    """The system prompt without the clock line; None when nothing else is left."""
    rest = _CLOCK.sub("", system or "").strip()
    return rest or None
