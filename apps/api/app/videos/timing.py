"""Word timing for captions and scene cuts.

Whisper tells when each word was said; the script tells how the owner spells it. The words
are aligned so the captions show the script's spelling at Whisper's times. When the owner
said something quite different (fewer than half the script's words found), the captions show
what was actually said. Without any timing (no local speech model) the words are spread over
the voice by their length — rough, but the video still works.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from app.schemas.videos import Scene
from app.videos.script import SILENT_SCENE_SECONDS, WORDS_PER_SECOND

_NOT_WORD = re.compile(r"[^\w]+", re.UNICODE)
MIN_MATCH = 0.5


@dataclass(frozen=True)
class Word:
    w: str
    s: float
    e: float


def norm(token: str) -> str:
    return _NOT_WORD.sub("", token.lower().replace("\u0451", "\u0435"))  # yo -> ie


def scene_words(scenes: list[Scene]) -> list[list[str]]:
    return [s.say.split() for s in scenes]


def spread(tokens: list[str], start: float, end: float) -> list[Word]:
    """Words placed one after another between start and end, by their length."""
    if not tokens:
        return []
    weights = [len(t) + 2 for t in tokens]  # +2: a short word still takes a moment
    span = max(end - start, 0.0)
    total = sum(weights)
    out: list[Word] = []
    at = start
    for token, weight in zip(tokens, weights, strict=True):
        length = span * weight / total
        out.append(Word(token, round(at, 3), round(at + length, 3)))
        at += length
    return out


def align(script: list[str], heard: list[Word], duration: float) -> list[Word] | None:
    """The script's words with the heard words' times; gaps are filled between the nearest
    timed neighbours. None when fewer than half of the script's words were heard."""
    if not script or not heard:
        return None
    a = [norm(t) for t in script]
    b = [norm(h.w) for h in heard]
    times: list[tuple[float, float] | None] = [None] * len(a)
    matched = 0
    for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        # Equal words, and a same-length stretch heard slightly differently ("первая" →
        # "первое"), take Whisper's times one to one.
        if op == "equal" or (op == "replace" and i2 - i1 == j2 - j1):
            for k in range(i2 - i1):
                h = heard[j1 + k]
                times[i1 + k] = (h.s, h.e)
            if op == "equal":
                matched += i2 - i1
    if matched < MIN_MATCH * len(a):
        return None
    out: list[Word] = []
    i = 0
    while i < len(a):
        known = times[i]
        if known is not None:
            out.append(Word(script[i], known[0], known[1]))
            i += 1
            continue
        j = i
        while j < len(a) and times[j] is None:
            j += 1
        left = out[-1].e if out else 0.0
        after = times[j] if j < len(a) else None
        right = after[0] if after is not None else max(duration, left)
        out.extend(spread(script[i:j], left, right))
        i = j
    return out


@dataclass(frozen=True)
class Timeline:
    words: list[Word]  # every caption word, in order
    bounds: list[tuple[float, float]]  # (start, end) per scene; (x, x) = no time of its own
    duration: float


def _cut(per_scene: list[int], words: list[Word], duration: float) -> list[tuple[float, float]]:
    """Scene i starts when its first word starts (the first scene at 0) and ends where the
    next one starts; the last ends with the voice."""
    starts: list[float | None] = []
    index = 0
    for count in per_scene:
        starts.append(words[index].s if count and index < len(words) else None)
        index += count
    bounds: list[tuple[float, float]] = []
    for i, start in enumerate(starts):
        begin = 0.0 if i == 0 else (start if start is not None else bounds[-1][1])
        later = next((s for s in starts[i + 1 :] if s is not None), None)
        end = later if later is not None else duration
        bounds.append((begin, max(begin, end)))
    return bounds


def with_voice(scenes: list[Scene], heard: list[Word] | None, duration: float) -> Timeline:
    tokens = scene_words(scenes)
    flat = [t for ts in tokens for t in ts]
    per_scene = [len(ts) for ts in tokens]
    words = align(flat, heard or [], duration)
    if words is None and heard:
        # Said differently from the script: captions show what was said, scenes split by
        # their share of the script's words.
        words = list(heard)
        total = max(len(flat), 1)
        per_scene = [round(len(words) * n / total) for n in per_scene]
        per_scene[-1] = max(0, len(words) - sum(per_scene[:-1]))
    if words is None:
        words = spread(flat, 0.0, duration)
    return Timeline(words, _cut(per_scene, words, duration), duration)


def silent(scenes: list[Scene]) -> Timeline:
    """No voice (a draft to look at): each scene as long as reading it takes."""
    words: list[Word] = []
    bounds: list[tuple[float, float]] = []
    at = 0.0
    for tokens in scene_words(scenes):
        length = len(tokens) / WORDS_PER_SECOND if tokens else SILENT_SCENE_SECONDS
        words.extend(spread(tokens, at, at + length))
        bounds.append((at, at + length))
        at += length
    return Timeline(words, bounds, round(at, 3))
