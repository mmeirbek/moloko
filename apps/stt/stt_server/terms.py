"""Light post-processing for GigaAM: common dev terms from Cyrillic to Latin.

GigaAM writes what it hears in Russian letters ("пул реквест", "Клод Код"); the owner
types these in Latin. The list is a data file (``terms_ru.tsv``) so it can grow without
code changes, and ``STT_TERMS=0`` turns it off.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from pathlib import Path

DEFAULT_FILE = Path(__file__).with_name("terms_ru.tsv")


def parse(lines: Iterable[str]) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for raw in lines:
        line = raw.rstrip("\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        source, sep, target = line.partition("\t")
        if not sep or not source.strip() or not target.strip():
            raise ValueError(f"bad terms line: {line!r}")
        pairs.append((source.strip(), target.strip()))
    return pairs


class Terms:
    def __init__(self, pairs: list[tuple[str, str]]) -> None:
        self._rules: list[tuple[re.Pattern[str], str]] = []
        # Longest first: "клод код" before "клод".
        for source, target in sorted(pairs, key=lambda p: len(p[0]), reverse=True):
            words = [re.escape(w) for w in source.split()]
            body = r"[\s-]?".join(words)
            self._rules.append((re.compile(rf"(?<![\w-]){body}(?![\w-])", re.IGNORECASE), target))

    @classmethod
    def load(cls, path: Path = DEFAULT_FILE) -> Terms:
        with path.open(encoding="utf-8") as fh:
            return cls(parse(fh))

    def apply(self, text: str) -> str:
        for pattern, target in self._rules:
            text = pattern.sub(_keeping_capital(target), text)
        return text


def _keeping_capital(target: str) -> Callable[[re.Match[str]], str]:
    """A phrase that starts a sentence keeps its capital letter: "in main" -> "In main"."""

    def replace(found: re.Match[str]) -> str:
        if found.group(0)[:1].isupper() and target[:1].islower():
            return target[:1].upper() + target[1:]
        return target

    return replace
