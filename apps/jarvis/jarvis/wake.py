"""The wake word: GigaAM writes "Джарвис" in several ways; anything after it is the command."""

from __future__ import annotations

import re

_WAKE = re.compile(
    r"(?:^|[\s,.!?])(?:эй[,\s]+)?(?:джарвис|джервис|жарвис|джарвиз|джарви|jarvis|чарвис)"
    r"(?:[,.!?:\s]+|$)",
    re.IGNORECASE,
)
_STOP = re.compile(r"^(?:стоп|хватит|замолчи|тихо|отмена|stop)[.!]*$", re.IGNORECASE)


def find_command(text: str) -> str | None:
    """None when the wake word is not in ``text``; else what follows it ("" = just the name)."""
    match = _WAKE.search(text)
    if match is None:
        return None
    return text[match.end() :].strip(" ,.!?")


def is_stop(text: str) -> bool:
    return bool(_STOP.match(text.strip()))
