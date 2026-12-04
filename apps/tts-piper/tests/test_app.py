"""The HTTP API with a stand-in engine (no Piper, no voice files needed)."""

from __future__ import annotations

import array
import io
import math
import wave
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tts_piper.app import create_app
from tts_piper.audio import encode, read_wav, resample
from tts_piper.config import Config
from tts_piper.engine import EngineError

RATE = 22050


def tone(seconds: float, rate: int = RATE) -> bytes:
    count = int(seconds * rate)
    return array.array(
        "h", (int(8000 * math.sin(2 * math.pi * 440 * i / rate)) for i in range(count))
    ).tobytes()


class FakeEngine:
    def __init__(self, config: Config) -> None:
        self.calls: list[tuple[str, str, float | None, float]] = []
        self.fail = False

    async def synthesize(
        self, text: str, voice_id: str, length_scale: float | None, sentence_silence: float
    ) -> tuple[bytes, int]:
        if self.fail:
            raise EngineError("down")
        self.calls.append((text, voice_id, length_scale, sentence_silence))
        return tone(0.1), RATE

    async def aclose(self) -> None:
        return None


def install(folder: Path, config: Config) -> None:
    for voice_id in config.voice_ids():
        (folder / f"{voice_id}.onnx").write_bytes(b"x")
        (folder / f"{voice_id}.onnx.json").write_text("{}")


@pytest.fixture
def setup(tmp_path: Path):
    config = replace(Config(), voices_dir=tmp_path, sentence_silence=0.0)
    install(tmp_path, config)
    engines: list[FakeEngine] = []

    def make(c: Config) -> FakeEngine:
        engines.append(FakeEngine(c))
        return engines[-1]

    with TestClient(create_app(config, make)) as client:
        yield client, engines[0]


def test_health_ready(setup) -> None:
    client, _ = setup
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ready"
    assert resp.json()["voices"]["ru"]["male"] == "ru_RU-denis-medium"


def test_missing_voice_files_make_health_fail(tmp_path: Path) -> None:
    config = replace(Config(), voices_dir=tmp_path)
    with TestClient(create_app(config, FakeEngine)) as client:
        resp = client.get("/health")
        assert resp.status_code == 503
        assert "not installed" in resp.json()["detail"]
        assert client.post("/v1/audio/speech", json={"input": "Привет"}).status_code == 503


def test_mp3_by_default_with_language_routing(setup) -> None:
    client, engine = setup
    resp = client.post(
        "/v1/audio/speech",
        json={"model": "piper", "input": "Привет! Run the tests. Готово.", "voice": "coral"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "audio/mpeg"
    assert resp.headers["x-languages"] == "ru,en,ru"
    assert resp.content[:3] == b"ID3" or resp.content[0] == 0xFF
    assert [(c[0], c[1]) for c in engine.calls] == [
        ("Привет!", "ru_RU-irina-medium"),
        ("Run the tests.", "en_US-ljspeech-medium"),
        ("Готово.", "ru_RU-irina-medium"),
    ]
    assert engine.calls[0][2] is None  # speed 1 → the voice's own length scale


def test_wav_and_pcm_and_speed(setup) -> None:
    client, engine = setup
    resp = client.post(
        "/v1/audio/speech",
        json={"input": "Hello.", "voice": "onyx", "response_format": "wav", "speed": 2.0},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "audio/wav"
    pcm, rate = read_wav(resp.content)
    assert rate == RATE and len(pcm) == len(tone(0.1))
    assert engine.calls[-1][1:3] == ("en_US-norman-medium", 0.5)
    raw = client.post("/v1/audio/speech", json={"input": "Да.", "response_format": "pcm"})
    assert raw.headers["x-sample-rate"] == str(RATE)
    assert len(raw.content) == len(tone(0.1))


@pytest.mark.parametrize(
    "body",
    [
        {"input": ""},
        {"input": "Привет", "response_format": "opus"},
        {"input": "Привет", "speed": 10},
        {"input": "x" * 4001},
        {"voice": "coral"},
    ],
)
def test_bad_requests_get_openai_shaped_400(setup, body) -> None:
    client, _ = setup
    resp = client.post("/v1/audio/speech", json=body)
    assert resp.status_code == 400
    assert resp.json()["error"]["type"] == "invalid_request_error"


def test_extra_openai_fields_are_ignored(setup) -> None:
    client, _ = setup
    resp = client.post(
        "/v1/audio/speech",
        json={"input": "Привет.", "instructions": "весело", "stream_format": "audio"},
    )
    assert resp.status_code == 200


def test_engine_failure_is_502(setup) -> None:
    client, engine = setup
    engine.fail = True
    resp = client.post("/v1/audio/speech", json={"input": "Привет."})
    assert resp.status_code == 502


def test_voices_listing(setup) -> None:
    client, _ = setup
    assert "ru_RU-denis-medium" in client.get("/v1/audio/voices").json()["voices"]


def test_encode_and_resample() -> None:
    pcm = tone(0.2)
    with wave.open(io.BytesIO(encode(pcm, RATE, "wav")), "rb") as wav:
        assert wav.getframerate() == RATE
    assert len(encode(pcm, RATE, "mp3")) > 100
    assert len(resample(pcm, RATE, 2 * RATE)) == 2 * len(pcm)
    assert resample(pcm, RATE, RATE) is pcm
