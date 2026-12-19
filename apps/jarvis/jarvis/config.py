"""Settings from the environment (the systemd unit loads ~/.config/moloko-jarvis/env)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _path(name: str, default: Path) -> Path:
    return Path(os.environ.get(name, str(default))).expanduser()


DATA = _path("JARVIS_DATA_DIR", Path.home() / ".local/share/moloko-jarvis")


@dataclass(frozen=True)
class Config:
    data_dir: Path = DATA
    tts_url: str = os.environ.get("JARVIS_TTS_URL", "http://127.0.0.1:8791")
    tts_port: int = int(os.environ.get("JARVIS_TTS_PORT", "8791"))
    tts_threads: int = int(os.environ.get("JARVIS_TTS_THREADS", "4"))
    voice_path: Path = _path("JARVIS_VOICE", DATA / "voice/jarvis.wav")
    moss_models: Path = _path("JARVIS_MOSS_MODELS", DATA / "models/moss")
    asr_models: Path = _path("JARVIS_ASR_MODELS", DATA / "models/gigaam-v4")
    ollama_url: str = os.environ.get("JARVIS_OLLAMA_URL", "http://127.0.0.1:11434")
    local_model: str = os.environ.get("JARVIS_LOCAL_MODEL", "qwen3.5:4b")
    moloko_url: str = os.environ.get("MOLOKO_URL", "http://127.0.0.1:8080")
    moloko_token: str = os.environ.get("MOLOKO_TOKEN", "")
    chat_model: str = os.environ.get("JARVIS_CHAT_MODEL", "haiku")
    # Who answers first: "claude" (fast, online) or "local" (Ollama at JARVIS_OLLAMA_URL,
    # e.g. the Mac over Tailscale). The other one answers when the first does not.
    brain: str = os.environ.get("JARVIS_BRAIN", "claude")
    claude_bin: str = os.environ.get("JARVIS_CLAUDE", str(Path.home() / ".local/bin/claude"))
    desktop_mcp: Path = _path("JARVIS_DESKTOP_MCP", DATA / "desktop-mcp.json")
    speaker_model: Path = _path(
        "JARVIS_SPEAKER_MODEL", DATA / "models/speaker/voxceleb_CAM++_LM.onnx"
    )
    vad_model: Path = _path("JARVIS_VAD_MODEL", DATA / "models/vad/silero_vad.onnx")
    voice_match: float = float(os.environ.get("JARVIS_VOICE_MATCH", "0.45"))
    face_port: int = int(os.environ.get("JARVIS_FACE_PORT", "8792"))
    day_volume: float = float(os.environ.get("JARVIS_DAY_VOLUME", "0.70"))
    night_volume: float = float(os.environ.get("JARVIS_NIGHT_VOLUME", "0.45"))
    night_from: int = int(os.environ.get("JARVIS_NIGHT_FROM", "23"))
    night_to: int = int(os.environ.get("JARVIS_NIGHT_TO", "7"))
    morning_from: int = int(os.environ.get("JARVIS_MORNING_FROM", "6"))
    city: str = os.environ.get("JARVIS_CITY", "")  # for the weather
    owner_name: str = os.environ.get("JARVIS_OWNER_NAME", "")
    extra: dict[str, str] = field(default_factory=dict)

    @property
    def brain_order(self) -> tuple[str, str]:
        return ("local", "claude") if self.brain == "local" else ("claude", "local")

    @property
    def state_dir(self) -> Path:
        return self.data_dir / "state"

    @property
    def diary_dir(self) -> Path:
        return self.data_dir / "diary"
