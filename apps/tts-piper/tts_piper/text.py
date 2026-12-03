"""Language routing: which parts of a reply are Russian and which are English.

The reply is cut into sentences; a sentence with any Cyrillic letter is Russian (a Russian
sentence often has an English word in it — «открой README»), a sentence with Latin letters
only is English, and one without letters (numbers, symbols) joins its neighbour. Neighbours
in the same language are glued back together so Piper gets as few calls as possible.
"""

from __future__ import annotations

import re

_CYRILLIC = re.compile(r"[Ѐ-ӿ]")
_LATIN = re.compile(r"[A-Za-zÀ-ɏ]")
# After . ! ? … ; (and a closing quote/bracket) followed by space, or at a line break.
_SENTENCE = re.compile(r"(?<=[.!?…;])\s+|(?<=[.!?…;][\"»)\]])\s+|\s*\n+\s*")


def language_of(text: str) -> str | None:
    if _CYRILLIC.search(text):
        return "ru"
    if _LATIN.search(text):
        return "en"
    return None


def sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE.split(text) if part and part.strip()]


def segments(text: str, default_language: str = "ru") -> list[tuple[str, str]]:
    """[(language, text)] in reading order, neighbours in one language merged."""
    parts = sentences(text)
    first = next((lang for p in parts if (lang := language_of(p))), default_language)
    out: list[tuple[str, str]] = []
    for part in parts:
        lang = language_of(part) or (out[-1][0] if out else first)
        if out and out[-1][0] == lang:
            out[-1] = (lang, f"{out[-1][1]} {part}")
        else:
            out.append((lang, part))
    return out
