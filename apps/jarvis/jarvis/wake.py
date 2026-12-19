"""The wake word: GigaAM writes "Джарвис" in many ways (Дарвис, Жарвис, Джеррис…), so any word
close enough to it counts; anything after it is the command."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

_WORD = re.compile(r"[a-zа-яё]+", re.IGNORECASE)
# The name's own sound at the end (с or з, maybe with a case ending): keeps out «Дарвин», «джарв».
_ENDING = re.compile(r"[сзs](?:а|у|ом|е)?$")
_KNOWN = {"джеррис", "jarvis"}
_STOP = re.compile(r"^(?:стоп|хватит|замолчи|тихо|отмена|stop)[.!]*$", re.IGNORECASE)


def _is_name(word: str) -> bool:
    word = word.lower()
    if word in _KNOWN:
        return True
    if not 5 <= len(word) <= 9 or not _ENDING.search(word):
        return False
    return SequenceMatcher(None, word, "джарвис").ratio() >= 0.75


def find_command(text: str) -> str | None:
    """None when the wake word is not in ``text``; else what follows it ("" = just the name)."""
    for match in _WORD.finditer(text):
        if _is_name(match.group()):
            return text[match.end() :].strip(" ,.!?:")
    return None


def addressed(text: str, over_voice: bool, saying: str) -> str | None:
    """The command in a phrase, or None. A phrase heard while Jarvis spoke counts only when it
    has the name and Jarvis was not saying its own name (that would be its own voice)."""
    command = find_command(text)
    if over_voice and find_command(saying) is not None:
        return None
    return command


def is_stop(text: str) -> bool:
    return bool(_STOP.match(text.strip()))
