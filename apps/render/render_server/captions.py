"""Burned-in captions as an ASS subtitle file (rendered by libass inside ffmpeg).

* Captions: 2 or 3 words per line, the word being said in the accent colour (one event per
  word), white with a dark outline, placed in TikTok's safe zone — above the bottom quarter
  (caption, buttons) and clear of the right edge (like, comment, share).
  The word being said pops: it starts a little bigger and settles in a tenth of a second.
* Overlays: each scene's big on-screen text near the top, on a dark box, fading in.
"""

from __future__ import annotations

from dataclasses import dataclass

from render_server.edl import Edl, Word

MAX_WORDS = 3
MAX_CHARS = 22  # one line on a phone at this size
MAX_GAP = 0.6  # a pause this long starts a new line
HOLD = 0.35  # a line stays this long after its last word (unless the next one comes first)
ACCENT = "&H0000D4FF&"  # #FFD400 in ASS's BGR order
WHITE = "&H00FFFFFF&"
POP = "\\fscx118\\fscy118\\t(0,100,\\fscx108\\fscy108)"  # the said word: 118 % → 108 %
NORMAL = "\\fscx100\\fscy100"
FADE_IN = "{\\fad(150,0)}"


@dataclass(frozen=True)
class Event:
    start: float
    end: float
    style: str
    text: str


def ass_time(seconds: float) -> str:
    cs = max(0, round(seconds * 100))
    h, rest = divmod(cs, 360_000)
    m, rest = divmod(rest, 6000)
    s, cs = divmod(rest, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def escape(text: str) -> str:
    """Plain text for an ASS event: no override blocks, no line-break codes."""
    return (
        text.replace("\\", "/")
        .replace("{", "(")
        .replace("}", ")")
        .replace("\r", " ")
        .replace("\n", " ")
    )


def lines(words: list[Word]) -> list[list[Word]]:
    out: list[list[Word]] = []
    current: list[Word] = []
    for word in words:
        if current:
            chars = sum(len(w.w) + 1 for w in current) + len(word.w)
            ends_phrase = current[-1].w[-1:] in ".!?,:;…—"
            if (
                len(current) >= MAX_WORDS
                or chars > MAX_CHARS
                or word.s - current[-1].e > MAX_GAP
                or ends_phrase
            ):
                out.append(current)
                current = []
        current.append(word)
    if current:
        out.append(current)
    return out


def caption_events(words: list[Word], duration: float) -> list[Event]:
    events: list[Event] = []
    groups = lines(sorted(words, key=lambda w: w.s))
    for n, line in enumerate(groups):
        next_start = groups[n + 1][0].s if n + 1 < len(groups) else duration
        line_end = min(max(line[-1].e + HOLD, line[-1].e), next_start, duration)
        for k, word in enumerate(line):
            start = word.s
            end = line[k + 1].s if k + 1 < len(line) else line_end
            if end <= start:
                continue
            parts = []
            for j, other in enumerate(line):
                text = escape(other.w)
                parts.append(
                    f"{{\\c{ACCENT}{POP}}}{text}{{\\c{WHITE}{NORMAL}}}" if j == k else text
                )
            events.append(Event(start, end, "Caption", " ".join(parts)))
    return events


def overlay_events(edl: Edl) -> list[Event]:
    return [
        Event(scene.start, scene.end, "Overlay", FADE_IN + escape(scene.overlay))
        for scene in edl.scenes
        if scene.overlay.strip()
    ]


def build(edl: Edl, font: str) -> str:
    w, h = edl.size
    scale = h / 1920
    caption_size = round(84 * scale)
    overlay_size = round(68 * scale)
    # Safe zone: captions sit above the bottom ~30 %, both kinds keep off the right ~15 %.
    margin_l, margin_r = round(70 * scale), round(170 * scale)
    caption_v = round(h * 0.30)
    overlay_v = round(h * 0.11)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{font},{caption_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{round(7 * scale)},{round(2 * scale)},2,{margin_l},{margin_r},{caption_v},1
Style: Overlay,{font},{overlay_size},&H00FFFFFF,&H00FFFFFF,&H5A000000,&H5A000000,-1,0,0,0,100,100,0,0,3,{round(16 * scale)},0,8,{margin_l},{margin_r},{overlay_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""  # noqa: E501
    events = overlay_events(edl) + caption_events(edl.captions, edl.duration)
    body = "".join(
        f"Dialogue: 0,{ass_time(e.start)},{ass_time(e.end)},{e.style},,0,0,0,,{e.text}\n"
        for e in events
    )
    return header + body
