"""GigaAM in front of Whisper: routing, Whisper's lazy load and idle unload, health,
the GigaAM engine's own steps (with a stand-in model) and the dev-terms dictionary."""

from __future__ import annotations

import io
import json
import wave
from pathlib import Path
from typing import Any, BinaryIO, ClassVar

import pytest
from fastapi.testclient import TestClient

from stt_server import catalog
from stt_server.app import create_app
from stt_server.catalog import CATALOG, UnknownModel, spec
from stt_server.config import Config
from stt_server.engine import GigaamEngine, NotReady, Router, Transcription, script_language
from stt_server.terms import DEFAULT_FILE, Terms, parse
from tests.test_app import config, mark_downloaded, wait_for


class Named:
    """A stand-in engine that says which engine answered."""

    made: ClassVar[list[str]] = []

    def __init__(self, name: str) -> None:
        self.name = name
        Named.made.append(name)

    def transcribe(
        self, audio: BinaryIO, language: str | None, prompt: str | None, words: bool = False
    ) -> Transcription:
        return Transcription(self.name, language, 1.0)


def router(tmp_path: Path, clock: Any = None, **overrides: Any) -> Router:
    Named.made = []
    cfg = config(tmp_path, ru_engine="gigaam", **overrides)
    kwargs: dict[str, Any] = {} if clock is None else {"clock": clock}
    return Router(cfg, lambda _: Named("whisper"), lambda _: Named("gigaam"), **kwargs)


def said(r: Router, language: str | None = None, words: bool = False) -> str:
    return r.transcribe(io.BytesIO(b"x"), language, None, words).text


def test_russian_and_english_go_to_gigaam_the_rest_to_whisper(tmp_path: Path) -> None:
    mark_downloaded(tmp_path, "small")
    r = router(tmp_path)
    assert said(r) == "gigaam"  # STT_LANGUAGES=ru,en: no detection needed
    assert said(r, "ru") == "gigaam"
    assert said(r, "en") == "gigaam"
    assert said(r, "kk") == "whisper"
    assert said(r, "ru", words=True) == "whisper"  # word timestamps: video captions
    assert said(router(tmp_path, languages=("ru",))) == "gigaam"
    assert said(router(tmp_path, languages=("ru", "kk"))) == "whisper"
    assert said(router(tmp_path, languages=())) == "whisper"  # any language


def test_whisper_only_mode_loads_whisper_at_once_and_keeps_it(tmp_path: Path) -> None:
    Named.made = []
    r = Router(config(tmp_path), lambda _: Named("whisper"), lambda _: Named("gigaam"))
    assert Named.made == ["whisper"]
    assert said(r, "ru") == "whisper"
    assert r.unload_idle() is False
    assert list(r.engines()) == ["whisper"]


def test_whisper_loads_on_first_use_and_unloads_when_idle(tmp_path: Path) -> None:
    now = [100.0]
    r = router(tmp_path, clock=lambda: now[0], whisper_idle_seconds=600.0)
    assert Named.made == ["gigaam"]  # Whisper is not in memory at start
    assert r.engines()["whisper"]["state"] == "unloaded"

    with pytest.raises(NotReady):  # not downloaded yet: the API answers 503
        said(r, words=True)
    mark_downloaded(tmp_path, "small")
    assert said(r, words=True) == "whisper"
    assert said(r, words=True) == "whisper"
    assert Named.made == ["gigaam", "whisper"]  # loaded once
    assert r.engines()["whisper"]["state"] == "loaded"

    now[0] += 599
    assert r.unload_idle() is False
    now[0] += 2
    assert r.unload_idle() is True
    assert r.engines() == {
        "gigaam": {"model": "gigaam-v4-e2e-rnnt", "state": "loaded"},
        "whisper": {"model": "small", "state": "unloaded", "downloaded": True},
    }
    assert said(r, "kk") == "whisper"  # and back again when needed
    assert Named.made == ["gigaam", "whisper", "whisper"]


def test_idle_seconds_zero_keeps_whisper(tmp_path: Path) -> None:
    mark_downloaded(tmp_path, "small")
    now = [0.0]
    r = router(tmp_path, clock=lambda: now[0], whisper_idle_seconds=0.0)
    said(r, words=True)
    now[0] += 10_000
    assert r.unload_idle() is False


def make_router(cfg: Config) -> Router:
    return Router(cfg, lambda _: Named("whisper"), lambda _: Named("gigaam"))


def test_the_service_is_ready_with_gigaam_alone(tmp_path: Path) -> None:
    cfg = config(tmp_path, ru_engine="gigaam")
    with TestClient(create_app(cfg, make_router)) as client:
        assert wait_for(client, "missing")["model"] == "gigaam-v4-e2e-rnnt"
        mark_downloaded(tmp_path, "gigaam-v4-e2e-rnnt")
        body = wait_for(client, "ready")
        assert body["engines"] == {
            "gigaam": {"model": "gigaam-v4-e2e-rnnt", "state": "loaded"},
            "whisper": {"model": "small", "state": "unloaded", "downloaded": False},
        }
        ok = client.post("/v1/audio/transcriptions", files={"file": ("a.webm", b"a")})
        assert ok.json()["text"] == "gigaam"
        # Captions need Whisper, which is not downloaded: "not ready", not a crash.
        timed = client.post(
            "/v1/audio/transcriptions",
            files={"file": ("a.webm", b"a")},
            data={"response_format": "verbose_json", "timestamp_granularities[]": "word"},
        )
        assert timed.status_code == 503 and timed.json()["error"]["type"] == "not_ready"
        ids = [m["id"] for m in client.get("/v1/models").json()["data"]]
        assert ids == ["gigaam-v4-e2e-rnnt", "small"]


def test_a_whisper_name_is_not_a_gigaam_model(tmp_path: Path) -> None:
    cfg = config(tmp_path, ru_engine="gigaam", gigaam_model="small")
    with TestClient(create_app(cfg, make_router)) as client:
        body = wait_for(client, "error")
        assert "small" in str(body["detail"]) and "gigaam-v4-e2e-rnnt" in str(body["detail"])
    with pytest.raises(UnknownModel):
        spec("gigaam-v4-e2e-rnnt", "whisper")


def test_settings_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("STT_RU_ENGINE", "STT_GIGAAM_MODEL", "STT_WHISPER_IDLE_SECONDS", "STT_TERMS"):
        monkeypatch.delenv(name, raising=False)
    cfg = Config.from_env()
    assert (cfg.ru_engine, cfg.gigaam_model, cfg.whisper_idle_seconds, cfg.terms) == (
        "gigaam",
        "gigaam-v4-e2e-rnnt",
        600.0,
        True,
    )
    monkeypatch.setenv("STT_RU_ENGINE", "Whisper")
    monkeypatch.setenv("STT_TERMS", "0")
    cfg = Config.from_env()
    assert not cfg.gigaam and not cfg.terms
    monkeypatch.setenv("STT_RU_ENGINE", "vosk")
    with pytest.raises(ValueError, match="STT_RU_ENGINE"):
        Config.from_env()


def wav(seconds: float) -> io.BytesIO:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x10\x00" * int(16000 * seconds))
    buf.seek(0)
    return buf


class FakeOnnxModel:
    def __init__(self, text: str) -> None:
        self.text = text
        self.lengths: list[int] = []

    def recognize(self, samples: Any) -> str:
        self.lengths.append(len(samples))
        return self.text


def gigaam(tmp_path: Path, text: str, **overrides: Any) -> GigaamEngine:
    engine = GigaamEngine.__new__(GigaamEngine)  # no ONNX model to load in CI
    engine.config = config(tmp_path, ru_engine="gigaam", vad=False, **overrides)
    engine.model = FakeOnnxModel(text)
    engine.terms = Terms.load() if engine.config.terms else None
    return engine


def test_gigaam_engine_cleans_terms_and_names_the_language(tmp_path: Path) -> None:
    result = gigaam(tmp_path, "Открой пул реквест и попроси Клодкод.").transcribe(
        wav(1.0), None, "a Whisper prompt is ignored"
    )
    assert result == Transcription("Открой pull request и попроси Claude Code.", "ru", 1.0)
    english = gigaam(tmp_path, "Run the tests.").transcribe(wav(1.0), None, None)
    assert english.language == "en" and english.text == "Run the tests."
    raw = gigaam(tmp_path, "пул реквест", terms=False).transcribe(wav(1.0), "ru", None)
    assert raw.text == "пул реквест"


def test_gigaam_engine_cuts_long_audio_and_skips_silence(tmp_path: Path) -> None:
    engine = gigaam(tmp_path, "раз")
    result = engine.transcribe(wav(45.0), None, None)
    assert result.text == "раз раз раз" and result.duration == 45.0
    assert max(engine.model.lengths) <= 20 * 16000
    assert gigaam(tmp_path, "x").transcribe(wav(0.1), "ru", None).text == ""


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Run the tests.", "en"),
        ("Запусти тесты в GitHub.", "ru"),
        ("", "ru"),
    ],
)
def test_script_language(text: str, expected: str) -> None:
    assert script_language(text) == expected


@pytest.mark.parametrize(
    ("heard", "written"),
    [
        ("Открой пул реквест.", "Открой pull request."),
        ("попроси Клод Код, а потом клод-код", "попроси Claude Code, а потом Claude Code"),
        ("Запусти докер компоуз.", "Запусти Docker Compose."),
        ("В мейн пушни.", "В main пушни."),
        ("в гитхабе посмотри", "в гитхабе посмотри"),  # inflected forms stay Russian
        ("Докеры и клодик", "Докеры и клодик"),
    ],
)
def test_terms_turn_dev_words_latin(heard: str, written: str) -> None:
    assert Terms.load().apply(heard) == written


def test_terms_file_parses_and_rejects_bad_lines() -> None:
    assert len(parse(DEFAULT_FILE.read_text(encoding="utf-8").splitlines())) > 20
    with pytest.raises(ValueError):
        parse(["пул реквест pull request"])  # no tab


def test_download_checks_every_weights_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import hashlib

    import huggingface_hub

    good = hashlib.sha256(b"weights").hexdigest()
    model = catalog.ModelSpec("org/repo", "rev1", {"a.onnx": good, "b.onnx": good}, ("c.txt",), 1)
    monkeypatch.setitem(CATALOG, "test-model", model)
    contents = {"a.onnx": b"weights", "b.onnx": b"weights", "c.txt": b"vocab"}

    def fake_download(repo: str, filename: str, revision: str, local_dir: Path) -> str:
        assert repo == "org/repo" and revision == CATALOG["test-model"].revision
        (Path(local_dir) / filename).write_bytes(contents[filename])
        return str(Path(local_dir) / filename)

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", fake_download)
    target = catalog.download(tmp_path, "test-model")
    assert json.loads((target / catalog.COMPLETE).read_text())["revision"] == "rev1"
    assert catalog.is_complete(tmp_path, "test-model")

    contents["b.onnx"] = b"tampered"
    newer = catalog.ModelSpec("org/repo", "rev2", model.sha256, model.files, 1)
    monkeypatch.setitem(CATALOG, "test-model", newer)
    with pytest.raises(RuntimeError, match=r"b\.onnx"):
        catalog.download(tmp_path, "test-model")
    assert catalog.is_complete(tmp_path, "test-model") is False  # rev1 stays, rev2 never lands
