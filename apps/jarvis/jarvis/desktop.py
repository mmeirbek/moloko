"""Small desktop helpers: what is on screen (Hyprland), opening links, YouTube's first video."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field

import httpx

from jarvis.commands import youtube_search_url

_VIDEO = re.compile(r'"videoId":"([A-Za-z0-9_-]{11})"')


def _hyprctl(what: str) -> object:
    out = subprocess.run(["hyprctl", "-j", what], capture_output=True, text=True, check=False)
    try:
        return json.loads(out.stdout or "null")
    except ValueError:
        return None


@dataclass
class Observer:
    """Each ``look()``: the focused window and whether the owner did anything since last time.
    Only the cursor counts: titles and windows also change by themselves (agents, xdg-open),
    and a morning greeting must not fire for a sleeping owner. No screenshots, nothing stored."""

    last: object = field(default=None)

    def look(self) -> tuple[str, bool]:
        win = _hyprctl("activewindow")
        window = ""
        if isinstance(win, dict):
            window = f"{win.get('class', '')} — {win.get('title', '')}"
        cursor = _hyprctl("cursorpos")
        active = self.last is not None and cursor is not None and cursor != self.last
        self.last = cursor
        return window, active


def open_url(url: str) -> None:
    subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def first_video(query: str) -> str:
    """The first video of a YouTube search, else the search page itself."""
    url = youtube_search_url(query)
    try:
        html = httpx.get(url, timeout=8, headers={"Accept-Language": "ru"}).text
    except httpx.HTTPError:
        return url
    m = _VIDEO.search(html)
    return f"https://www.youtube.com/watch?v={m.group(1)}" if m else url
