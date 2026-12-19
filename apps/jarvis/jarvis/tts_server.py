"""Speech for Jarvis: MOSS-TTS-Nano (Apache-2.0, ONNX on the CPU) in Jarvis's voice.

An OpenAI-compatible ``POST /v1/audio/speech`` (``{"input": ...}`` → WAV) on 127.0.0.1, so
moloko's own TTS setting can point at it later. One synthesis at a time: the runtime is not
thread-safe and the CPU is the limit anyway."""

from __future__ import annotations

import json
import logging
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from jarvis.config import Config

log = logging.getLogger("jarvis.tts")
MAX_CHARS = 600


def _lean_sessions() -> None:
    """ONNX Runtime's memory arena grew the voice from 1.4 to 3.4 GB in four phrases and pushed
    the laptop into swap; without it the voice stays at ~1.7 GB at the same speed (measured)."""
    import onnxruntime as ort

    base = ort.SessionOptions

    class Lean(base):  # type: ignore[misc,valid-type]
        def __init__(self) -> None:
            super().__init__()
            self.enable_cpu_mem_arena = False
            self.enable_mem_pattern = False

    ort.SessionOptions = Lean  # the MOSS runtime makes its own options


class Voice:
    def __init__(self, cfg: Config) -> None:
        _lean_sessions()
        from onnx_tts_runtime import OnnxTtsRuntime

        if not cfg.voice_path.exists():
            raise SystemExit(f"Jarvis voice file missing: {cfg.voice_path}")
        self.cfg = cfg
        self.lock = threading.Lock()
        self.runtime = OnnxTtsRuntime(
            model_dir=str(cfg.moss_models),
            thread_count=cfg.tts_threads,
            max_new_frames=375,
            do_sample=True,
            sample_mode="fixed",
            execution_provider="cpu",
        )

    def wav(self, text: str) -> bytes:
        with self.lock, tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "speech.wav"
            self.runtime.synthesize(
                text=text,
                voice="",
                prompt_audio_path=str(self.cfg.voice_path),
                output_audio_path=str(out),
                sample_mode="fixed",
                do_sample=True,
                streaming=False,
                max_new_frames=375,
                voice_clone_max_text_tokens=75,
                enable_wetext=False,
                enable_normalize_tts_text=True,
                seed=7,
            )
            return out.read_bytes()


def serve(cfg: Config) -> None:
    voice = Voice(cfg)
    voice.wav("Готов.")  # warm up the sessions before the first real phrase

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: object) -> None:  # no request text in logs
            pass

        def _send(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/health":
                self._send(200, b'{"ok":true}', "application/json")
            else:
                self._send(404, b"{}", "application/json")

        def do_POST(self) -> None:
            if self.path != "/v1/audio/speech":
                self._send(404, b"{}", "application/json")
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                text = str(json.loads(self.rfile.read(size))["input"]).strip()[:MAX_CHARS]
            except (ValueError, KeyError, TypeError):
                self._send(400, b'{"error":"input required"}', "application/json")
                return
            if not text:
                self._send(400, b'{"error":"input required"}', "application/json")
                return
            try:
                self._send(200, voice.wav(text), "audio/wav")
            except Exception:  # a failed phrase must not kill the server
                log.exception("synthesis failed")
                self._send(500, b'{"error":"synthesis failed"}', "application/json")

    server = ThreadingHTTPServer(("127.0.0.1", cfg.tts_port), Handler)
    log.info("Jarvis voice ready on 127.0.0.1:%s", cfg.tts_port)
    server.serve_forever()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    serve(Config())
