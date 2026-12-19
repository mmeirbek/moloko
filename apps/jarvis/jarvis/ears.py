"""Jarvis listens: the default microphone through PipeWire (``pw-record``), an energy VAD that
cuts phrases, GigaAM v4 (MIT, onnx-asr, int8 on the CPU) for the text. It keeps listening while
Jarvis speaks; such phrases are marked so only «Джарвис…» counts in them."""

from __future__ import annotations

import logging
import subprocess
import threading
from collections import deque
from collections.abc import Callable

import numpy as np

from jarvis.config import Config

log = logging.getLogger("jarvis.ears")
RATE = 16000
FRAME = 480  # 30 ms
START_FRAMES = 4  # 120 ms of voice starts a phrase
END_FRAMES = 25  # 750 ms of quiet ends it
PREROLL = 10  # keep 300 ms before the start
MAX_SECONDS = 8
MIN_SECONDS = 0.35


class Segmenter:
    """Energy VAD with an adaptive noise floor. ``push`` a frame; get a phrase or None.

    The floor follows the quiet dips of the room: it drops at once to a quieter frame and creeps
    up (doubling in about 10 s) while it stays loud, so a TV or chatter in the room raises it
    and phrases still end."""

    def __init__(self) -> None:
        self.floor = 0.003
        self.voiced = 0
        self.quiet = 0
        self.active = False
        self.frames: list[np.ndarray] = []
        self.pre: deque[np.ndarray] = deque(maxlen=PREROLL)

    def reset(self) -> None:
        self.voiced = self.quiet = 0
        self.active = False
        self.frames = []
        self.pre.clear()

    def push(self, frame: np.ndarray) -> np.ndarray | None:
        rms = float(np.sqrt(np.mean(frame * frame)) + 1e-9)
        loud = rms > max(self.floor * 3.0, 0.006)
        self.floor = 0.9 * self.floor + 0.1 * rms if rms < self.floor else self.floor * 1.002
        if not self.active:
            self.pre.append(frame)
            self.voiced = self.voiced + 1 if loud else 0
            if self.voiced >= START_FRAMES:
                self.active = True
                self.frames = list(self.pre)
                self.quiet = 0
            return None
        self.frames.append(frame)
        self.quiet = 0 if loud else self.quiet + 1
        too_long = len(self.frames) * FRAME >= MAX_SECONDS * RATE
        if self.quiet >= END_FRAMES or too_long:
            audio = np.concatenate(self.frames)
            self.reset()
            if len(audio) >= MIN_SECONDS * RATE:
                return audio
        return None


class Ears:
    def __init__(
        self,
        cfg: Config,
        speaking: threading.Event,
        on_text: Callable[[str, bool, np.ndarray], None],
    ) -> None:
        import onnx_asr
        import onnxruntime as rt

        options = rt.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.model = onnx_asr.load_model(
            "gigaam-v4-e2e-rnnt", str(cfg.asr_models), quantization="int8", sess_options=options
        )
        self.speaking = speaking
        self.on_text = on_text
        threading.Thread(target=self._run, name="ears", daemon=True).start()

    def _run(self) -> None:
        while True:
            try:
                self._listen()
            except Exception:  # the mic went away: try again
                log.exception("listening failed; retrying in 5 s")
            threading.Event().wait(5)

    def _listen(self) -> None:
        proc = subprocess.Popen(
            # --raw: to stdout pw-record otherwise writes a Sun AU stream (a header and
            # big-endian samples), which reads as loud noise.
            ["pw-record", "--raw", "--rate", str(RATE), "--channels", "1", "--format", "s16", "-"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        assert proc.stdout is not None
        seg = Segmenter()
        # Jarvis keeps listening while it speaks, so «Джарвис» can cut it off; such a phrase
        # is marked, and only the name counts in it (the rest is likely its own voice).
        over_voice = False
        try:
            while chunk := proc.stdout.read(FRAME * 2):
                if len(chunk) < FRAME * 2:
                    continue
                over_voice = over_voice or self.speaking.is_set()
                frame = np.frombuffer(chunk, dtype=np.int16).astype(np.float32) / 32768.0
                phrase = seg.push(frame)
                if phrase is None:
                    if not seg.active:
                        over_voice = self.speaking.is_set()
                    continue
                text = str(self.model.recognize(phrase)).strip()
                log.info("phrase %.1f s → %d chars", len(phrase) / RATE, len(text))
                if text:
                    self.on_text(text, over_voice, phrase)
                over_voice = self.speaking.is_set()
        finally:
            proc.terminate()
