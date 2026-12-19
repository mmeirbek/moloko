"""Jarvis speaks: one queue, sentence by sentence (the next one is synthesised while the current
one plays), at the day or night volume. ``speaking`` is set only while sound plays, so a phrase
said while an answer is still being synthesised is heard as a normal one. Common short phrases
are synthesised once at start and come from memory at once."""

from __future__ import annotations

import logging
import queue
import re
import subprocess
import tempfile
import threading
from collections.abc import Callable
from datetime import datetime

import httpx

from jarvis.config import Config
from jarvis.rules import volume_for

log = logging.getLogger("jarvis.mouth")
_SENTENCE = re.compile(r"(?<=[.!?…])\s+")
# Said often and right after the owner speaks: kept ready, so they cost no synthesis.
READY = (
    "Слушаю.",
    "Секунду.",
    "Сейчас.",
    "Так, думаю.",
    "Минуту.",
    "Сейчас сделаю.",
    "Открываю.",
    "Готово.",
    "Спрошу Claude, это непросто.",
    "Не расслышал. Повтори, пожалуйста.",
)


def sentences(text: str) -> list[str]:
    """Split for speaking; very short pieces are glued to the next one."""
    parts = [p.strip() for p in _SENTENCE.split(text.strip()) if p.strip()]
    out: list[str] = []
    for part in parts:
        if out and len(out[-1]) < 25:
            out[-1] = f"{out[-1]} {part}"
        else:
            out.append(part)
    return out


class Mouth:
    def __init__(self, cfg: Config, on_state: Callable[[str], None] = lambda s: None) -> None:
        self.cfg = cfg
        self.on_state = on_state
        self.speaking = threading.Event()
        self.saying = ""  # what is being said now (to tell our own voice from the owner's)
        self._queue: queue.Queue[tuple[str, float | None]] = queue.Queue()
        self._stop = threading.Event()
        self._player: subprocess.Popen[bytes] | None = None
        self._http = httpx.Client(timeout=60)
        self._ready: dict[str, bytes] = {}
        threading.Thread(target=self._run, name="mouth", daemon=True).start()
        threading.Thread(target=self._prepare, name="mouth-ready", daemon=True).start()

    def _prepare(self) -> None:
        for phrase in READY:
            for _ in range(30):  # the voice service may still be loading
                if wav := self._synth(phrase, quiet=True):
                    self._ready[phrase] = wav
                    break
                self._stop.wait(2)

    def say(self, text: str, volume: float | None = None) -> None:
        if text.strip():
            self._queue.put((text, volume))

    def stop(self) -> None:
        """Stop talking now and drop what was queued (the owner said «стоп»)."""
        self._stop.set()
        while not self._queue.empty():
            self._queue.get_nowait()
        if self._player and self._player.poll() is None:
            self._player.terminate()

    def _synth(self, text: str, quiet: bool = False) -> bytes | None:
        if text in self._ready:
            return self._ready[text]
        try:
            r = self._http.post(f"{self.cfg.tts_url}/v1/audio/speech", json={"input": text})
            r.raise_for_status()
            return r.content
        except httpx.HTTPError as exc:
            if not quiet:
                log.warning("voice service unavailable: %s", exc)
            return None

    def _synth_into(self, text: str, box: list[bytes | None]) -> None:
        box.append(self._synth(text))

    def _play(self, wav: bytes, volume: float) -> None:
        with tempfile.NamedTemporaryFile(suffix=".wav") as f:
            f.write(wav)
            f.flush()
            self.speaking.set()
            try:
                self._player = subprocess.Popen(["pw-play", f"--volume={volume:.2f}", f.name])
                self._player.wait()
            finally:
                self.speaking.clear()

    def _run(self) -> None:
        while True:
            text, volume = self._queue.get()
            self.saying = text
            self._stop.clear()
            self.on_state("speaking")
            try:
                parts = sentences(text)
                vol = volume if volume is not None else volume_for(datetime.now(), self.cfg)
                current = self._synth(parts[0]) if parts else None
                for i, part in enumerate(parts):
                    box: list[bytes | None] = []
                    ahead = None
                    if i + 1 < len(parts):
                        ahead = threading.Thread(target=self._synth_into, args=(parts[i + 1], box))
                        ahead.start()
                    if self._stop.is_set():
                        break
                    if current is None:
                        notify("Jarvis", part)  # no voice service: still show it
                    else:
                        self._play(current, vol)
                    if ahead is not None:
                        ahead.join()
                        current = box[0] if box else None
            finally:
                if self._queue.empty():
                    self.saying = ""
                    self.on_state("idle")


def notify(title: str, body: str) -> None:
    subprocess.run(["notify-send", "-a", "Jarvis", title, body], check=False)
