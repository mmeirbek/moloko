"""Jarvis listens: the default microphone through PipeWire (``pw-record``), Silero VAD that
cuts phrases, GigaAM v4 (MIT, onnx-asr, int8 on the CPU) for the text. It keeps listening while
Jarvis speaks; such phrases are marked so only «Джарвис…» counts in them."""

from __future__ import annotations

import logging
import subprocess
import threading
from collections import deque
from collections.abc import Callable
from pathlib import Path

import numpy as np

from jarvis.config import Config
from jarvis.wake import find_command

log = logging.getLogger("jarvis.ears")
RATE = 16000
FRAME = 512  # 32 ms, the chunk Silero VAD takes at 16 kHz
START_FRAMES = 4  # 128 ms of voice starts a phrase
END_FRAMES = 22  # 700 ms without voice ends it
PREROLL = 10  # keep 320 ms before the start
MAX_SECONDS = 8
MIN_SECONDS = 0.35
WINDOW_FRAMES = round(2.5 * RATE / FRAME)  # the name is looked for in the last 2.5 s
EVERY_FRAMES = round(1.0 * RATE / FRAME)  # once a second
AFTER_NAME_FRAMES = round(5.0 * RATE / FRAME)  # the command after the name: at most 5 s


class SileroVad:
    """Silero VAD v5 (MIT, ONNX, 2 MB): the chance a 32 ms frame is speech, so a TV's music, a
    fan or clatter do not keep a phrase open the way they do for a loudness check."""

    START, KEEP = 0.5, 0.35  # a phrase starts above START and goes on while above KEEP

    def __init__(self, model: Path) -> None:
        import onnxruntime as rt

        options = rt.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.session = rt.InferenceSession(str(model), sess_options=options)
        self.state = np.zeros((2, 1, 128), dtype=np.float32)
        self.context = np.zeros(64, dtype=np.float32)
        self.sr = np.array(RATE, dtype=np.int64)

    def __call__(self, frame: np.ndarray, active: bool) -> bool:
        chunk = np.concatenate([self.context, frame.astype(np.float32)])[None]
        prob, self.state = self.session.run(
            None, {"input": chunk, "state": self.state, "sr": self.sr}
        )
        self.context = frame[-64:].astype(np.float32)
        return float(prob[0][0]) >= (self.KEEP if active else self.START)


class Segmenter:
    """Cuts phrases out of the mic. ``push`` a frame; get a phrase or None.

    ``is_speech`` (Silero VAD) decides what is voice; without it an energy check with an adaptive
    floor does: the floor drops at once to a quieter frame and creeps up (doubling in ~10 s)
    while it stays loud, so a loud room raises it and phrases still end."""

    def __init__(self, is_speech: Callable[[np.ndarray, bool], bool] | None = None) -> None:
        self.is_speech = is_speech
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
        if self.is_speech is not None:
            loud = self.is_speech(frame, self.active)
        else:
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
            return self.cut()
        return None

    def cut(self) -> np.ndarray | None:
        """End the phrase now: its audio, or None when it is too short to be words."""
        audio = np.concatenate(self.frames) if self.frames else np.zeros(0, np.float32)
        self.reset()
        return audio if len(audio) >= MIN_SECONDS * RATE else None


class NameSpotter:
    """When people or a TV talk around the owner a phrase never ends, and «Джарвис» drowned in
    8 s of other speech was mostly lost. In a phrase longer than the window it looks for the name
    in the last 2.5 s once a second; once found, what came before is dropped, so the phrase
    starts at the name and ends at most 5 s later."""

    def __init__(
        self, recognize: Callable[[np.ndarray], str], has_name: Callable[[str], bool]
    ) -> None:
        self.recognize = recognize
        self.has_name = has_name
        self.reset()

    def reset(self) -> None:
        self.checked = 0
        self.found = False

    def step(self, seg: Segmenter) -> np.ndarray | None:
        if not seg.active:
            self.reset()
            return None
        n = len(seg.frames)
        if self.found:
            return seg.cut() if n >= AFTER_NAME_FRAMES else None
        if n < WINDOW_FRAMES or n - self.checked < EVERY_FRAMES:
            return None
        self.checked = n
        window = seg.frames[-WINDOW_FRAMES:]
        if self.has_name(self.recognize(np.concatenate(window))):
            seg.frames = list(window)
            seg.quiet = 0
            self.found = True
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
        self.vad: SileroVad | None = None
        if cfg.vad_model.exists():
            self.vad = SileroVad(cfg.vad_model)
        else:
            log.warning("no Silero VAD at %s; phrases are cut by loudness", cfg.vad_model)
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
        seg = Segmenter(self.vad)
        spot = NameSpotter(
            lambda audio: str(self.model.recognize(audio)),
            lambda text: find_command(text) is not None,
        )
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
                    phrase = spot.step(seg)
                if phrase is None:
                    if not seg.active:
                        over_voice = self.speaking.is_set()
                    continue
                spot.reset()
                text = str(self.model.recognize(phrase)).strip()
                log.info("phrase %.1f s → %d chars", len(phrase) / RATE, len(text))
                if text:
                    self.on_text(text, over_voice, phrase)
                over_voice = self.speaking.is_set()
        finally:
            proc.terminate()
