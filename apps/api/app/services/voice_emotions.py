"""Emotion tags of a voice-mode answer (issue #104).

In voice mode the orb shows the feeling of what moloko says as a colour. The model marks it
itself, in the same answer (no extra call): ``[[emotion:joy]]`` at the start and before a
sentence where the feeling changes. The tags are stripped here, on the server, so they never
reach the saved text, the history, the speech, other devices or Telegram; each one becomes an
event with the offset in the clean text where it applies.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

EMOTIONS = ("neutral", "joy", "fear", "anger", "sadness", "surprise", "care")

# Words a model may use instead of ours.
_SYNONYMS = {
    "happy": "joy",
    "happiness": "joy",
    "glad": "joy",
    "excited": "joy",
    "afraid": "fear",
    "scared": "fear",
    "anxiety": "fear",
    "anxious": "fear",
    "worry": "fear",
    "worried": "fear",
    "angry": "anger",
    "sad": "sadness",
    "surprised": "surprise",
    "warmth": "care",
    "warm": "care",
    "love": "care",
    "tender": "care",
    "calm": "neutral",
}

INSTRUCTION = (
    "This is a spoken conversation; your reply is read aloud. Start your reply with a hidden "
    "tag that names the feeling of what you say: [[emotion:X]], where X is one of "
    + ", ".join(EMOTIONS)
    + " (care = warmth and support). If the feeling clearly changes later, put a new tag "
    "right before that sentence. The tags are removed before anyone hears or sees the reply: "
    "never mention them, and use no other tags."
)

_TAG = re.compile(r"\[\[\s*emotion\s*:\s*([A-Za-z_-]*)\s*\]\][ \t]*", re.IGNORECASE)
_PREFIX = "emotion:"
_MAX_TAG = 40  # longer than any real tag: held-back text past this is ordinary text


def normalize(label: str) -> str:
    """A label from the model → one of ``EMOTIONS`` (unknown → neutral)."""
    word = label.strip().lower()
    word = _SYNONYMS.get(word, word)
    return word if word in EMOTIONS else "neutral"


def _could_be_tag(held: str) -> bool:
    """``held`` (starting with "[") may still grow into a complete tag."""
    if len(held) > _MAX_TAG:
        return False
    if held == "[":
        return True
    if not held.startswith("[["):
        return False
    rest = re.sub(r"\s", "", held[2:]).lower()
    if len(rest) <= len(_PREFIX):
        return _PREFIX.startswith(rest)
    return (
        rest.startswith(_PREFIX) and re.fullmatch(r"[a-z_-]*\]?", rest[len(_PREFIX) :]) is not None
    )


def strip(text: str) -> str:
    """The whole answer without tags (what is saved)."""
    return _TAG.sub("", text).lstrip()


@dataclass
class EmotionFilter:
    """Strips tags from a stream of text chunks. A tag may be split across chunks: text that
    could still become one is held back until it is clearly a tag or clearly not."""

    held: str = ""
    shown: bool = False  # visible text went out (leading whitespace is dropped before that)
    after_tag: bool = False  # spaces right after a tag are dropped (also in the next chunk)
    _out: list[tuple[str, str]] = field(default_factory=list)

    def feed(self, chunk: str) -> list[tuple[str, str]]:
        """Chunk in → ordered pieces out: ("text", clean text) or ("emotion", label)."""
        self._out = []
        data = self.held + chunk
        self.held = ""
        i = 0
        while i < len(data):
            start = data.find("[", i)
            if start < 0:
                self._text(data[i:])
                break
            self._text(data[i:start])
            match = _TAG.match(data, start)
            if match:
                self._out.append(("emotion", normalize(match.group(1))))
                self.after_tag = True
                i = match.end()
                continue
            if _could_be_tag(data[start:]):
                self.held = data[start:]  # wait for more
                break
            self._text("[")
            i = start + 1
        return self._out

    def flush(self) -> str:
        """The stream ended: whatever was held back is ordinary text."""
        self._out = []
        held, self.held = self.held, ""
        self._text(held)
        return "".join(t for kind, t in self._out if kind == "text")

    def _text(self, text: str) -> None:
        if self.after_tag:
            text = text.lstrip(" \t")
            if text:
                self.after_tag = False
        if not self.shown:
            text = text.lstrip()
        if text:
            self.shown = True
            self._out.append(("text", text))
