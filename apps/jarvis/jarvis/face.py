"""Jarvis's face: a tiny local web page (127.0.0.1 only) with the face, the diary and a graph of
what moloko remembers, shown in a floating window (``face_window.py``). State changes reach the
page over server-sent events; nothing repaints while Jarvis is idle."""

from __future__ import annotations

import json
import logging
import subprocess
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from jarvis.config import Config
from jarvis.memory import Diary, Moloko

log = logging.getLogger("jarvis.face")
PAGE = Path(__file__).parent / "face"
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript"}


def graph(snapshot: dict[str, object]) -> dict[str, list[dict[str, Any]]]:
    """Memories as a star: the owner in the middle, each fact a node, grouped by its title."""
    ctx = snapshot.get("context")
    facts = [str(f) for f in ctx.get("facts", [])] if isinstance(ctx, dict) else []
    nodes: list[dict[str, Any]] = [{"id": "me", "label": "Ты", "group": "me"}]
    links: list[dict[str, Any]] = []
    groups: dict[str, str] = {}
    for i, fact in enumerate(facts[:30]):
        title, _, body = fact.partition(":")
        key = title.split()[0].lower() if title.split() else "факт"
        if key not in groups:
            groups[key] = f"g{len(groups)}"
            nodes.append({"id": groups[key], "label": key, "group": "topic"})
            links.append({"source": "me", "target": groups[key]})
        nodes.append(
            {"id": f"f{i}", "label": title[:40], "text": body.strip()[:200], "group": "fact"}
        )
        links.append({"source": groups[key], "target": f"f{i}"})
    return {"nodes": nodes, "links": links}


class Face:
    def __init__(self, cfg: Config, diary: Diary, moloko: Moloko) -> None:
        self.cfg, self.diary, self.moloko = cfg, diary, moloko
        self.state = "idle"
        self.line = ""
        self.changed = threading.Condition()
        self.window: subprocess.Popen[bytes] | None = None
        threading.Thread(target=self._serve, name="face", daemon=True).start()

    def set(self, state: str | None = None, line: str | None = None) -> None:
        with self.changed:
            if state is not None:
                self.state = state
            if line is not None:
                self.line = line
            self.changed.notify_all()

    def show(self) -> None:
        """Open the window if it is not open (the owner may have closed it)."""
        if self.window is not None and self.window.poll() is None:
            return
        script = Path(__file__).with_name("face_window.py")
        url = f"http://127.0.0.1:{self.cfg.face_port}/"
        # System Python: it has GTK and WebKit (python-gobject, webkit2gtk-4.1).
        self.window = subprocess.Popen(["/usr/bin/python3", str(script), url])

    def _payload(self) -> bytes:
        return json.dumps({"state": self.state, "line": self.line}, ensure_ascii=False).encode()

    def _serve(self) -> None:
        face = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:
                pass

            def _send(self, body: bytes, kind: str, code: int = 200) -> None:
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                path = self.path.split("?")[0]
                if path == "/events":
                    self._events()
                elif path == "/api/diary":
                    day = self.path.partition("day=")[2][:10] or datetime.now().date().isoformat()
                    body = {
                        "day": day,
                        "days": face.diary.days()[:30],
                        "entries": face.diary.day(day),
                    }
                    self._send(json.dumps(body, ensure_ascii=False).encode(), "application/json")
                elif path == "/api/graph":
                    data = graph(face.moloko.snapshot())
                    self._send(json.dumps(data, ensure_ascii=False).encode(), "application/json")
                else:
                    name = "index.html" if path == "/" else path.lstrip("/")
                    file = (PAGE / name).resolve()
                    if file.parent != PAGE.resolve() or not file.is_file():
                        self._send(b"not found", "text/plain", 404)
                        return
                    self._send(
                        file.read_bytes(), TYPES.get(file.suffix, "application/octet-stream")
                    )

            def _events(self) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                try:
                    while True:
                        self.wfile.write(b"data: " + face._payload() + b"\n\n")
                        self.wfile.flush()
                        with face.changed:
                            face.changed.wait(timeout=25)
                except (BrokenPipeError, ConnectionResetError):
                    return

        ThreadingHTTPServer(("127.0.0.1", self.cfg.face_port), Handler).serve_forever()
