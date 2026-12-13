"""The render service: EDL validation, captions, the ffmpeg command, and (when ffmpeg is
installed — CI installs it) one real tiny render checked with ffprobe."""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from render_server import captions, ffmpeg
from render_server.app import create_app, summarize_probe
from render_server.config import Config
from render_server.edl import Edl, Word

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"
HAVE_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def edl(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "size": [240, 428],
        "fps": 15,
        "duration": 1.0,
        "scenes": [
            {
                "start": 0,
                "end": 0.5,
                "visual": {"kind": "color", "colors": ["#1f2a44", "#3b5b92"]},
                "overlay": "Хук {\\b1}",
            },
            {
                "start": 0.5,
                "end": 1.0,
                "visual": {"kind": "image", "path": "p/a.png", "motion": "zoom_in"},
            },
        ],
        "voice": None,
        "captions": [
            {"w": "Три", "s": 0.05, "e": 0.2},
            {"w": "ошибки,", "s": 0.25, "e": 0.4},
            {"w": "раз", "s": 0.45, "e": 0.6},
            {"w": "два", "s": 1.5, "e": 1.6},
        ],
    }
    base.update(overrides)
    return base


def config(root: Path) -> Config:
    return Config(
        media_root=root,
        threads=2,
        timeout_seconds=60,
        fonts_dir=Path("/usr/share/fonts"),
        font="Montserrat",
    )


def test_edl_refuses_gaps_bad_colours_and_paths_outside() -> None:
    Edl.model_validate(edl())
    gap = edl()
    gap["scenes"][1]["start"] = 0.6
    with pytest.raises(ValidationError):
        Edl.model_validate(gap)
    colour = edl()
    colour["scenes"][0]["visual"]["colors"] = ["red; drop", "#000000"]
    with pytest.raises(ValidationError):
        Edl.model_validate(colour)
    escape = edl()
    escape["scenes"][1]["visual"]["path"] = "p/a.png:fontsdir=/etc"
    with pytest.raises(ValidationError):
        Edl.model_validate(escape)


def test_captions_highlight_one_word_at_a_time_and_break_on_pauses_and_commas() -> None:
    words = [Word.model_validate(w) for w in edl()["captions"]]
    assert [[w.w for w in line] for line in captions.lines(words)] == [
        ["Три", "ошибки,"],
        ["раз"],
        ["два"],
    ]
    events = captions.caption_events(words, 1.0)
    assert [e.start for e in events] == [0.05, 0.25, 0.45]  # "два" starts after the end
    assert events[0].text.count(captions.ACCENT) == 1 and events[0].text.index("Три") > events[
        0
    ].text.index(captions.ACCENT)
    assert events[1].end <= events[2].start


def test_ass_text_cannot_carry_override_tags() -> None:
    ass = captions.build(Edl.model_validate(edl()), "Montserrat")
    overlay = next(line for line in ass.splitlines() if ",Overlay," in line)
    assert overlay.endswith("Хук (/b1)")
    assert "PlayResY: 428" in ass


def test_ffmpeg_command_resolves_media_and_adds_silence_without_a_voice(tmp_path: Path) -> None:
    parsed = Edl.model_validate(edl())
    argv = ffmpeg.render_argv(
        parsed, lambda p: tmp_path / p, tmp_path / "c.ass", Path("/f"), tmp_path / "o.mp4", 2
    )
    assert str(tmp_path / "p/a.png") in argv
    graph = argv[argv.index("-filter_complex") + 1]
    assert "anullsrc=r=48000:cl=stereo" in graph
    assert "concat=n=2" in graph and "zoompan" in graph and "gradients=" in graph
    # Generated pictures and silence are filters, not inputs: every lavfi input started its own
    # filter graph with a thread pool as big as the host's CPU count.
    assert "lavfi" not in argv
    assert argv[-1] == str(tmp_path / "o.mp4") and "+faststart" in argv
    voiced = Edl.model_validate(edl(voice={"path": "p/v.m4a"}))
    argv = ffmpeg.render_argv(
        voiced, lambda p: tmp_path / p, tmp_path / "c.ass", Path("/f"), tmp_path / "o.mp4", 2
    )
    assert "loudnorm=I=-14" in argv[argv.index("-filter_complex") + 1]


def test_videos_move_too_and_zoom_spans_the_whole_scene(tmp_path: Path) -> None:
    moving = edl()
    moving["scenes"][0]["visual"] = {"kind": "video", "path": "p/c.mp4", "motion": "zoom_out"}
    argv = ffmpeg.render_argv(
        Edl.model_validate(moving),
        lambda p: tmp_path / p,
        tmp_path / "c.ass",
        Path("/f"),
        tmp_path / "o.mp4",
        2,
    )
    chains = argv[argv.index("-filter_complex") + 1].split(";")
    # 0.5 s at 15 fps = 8 frames: the zoom reaches its end on the scene's last frame.
    assert "zoompan=z='1.1-0.1*on/8'" in chains[0]
    assert "zoompan=z='1+0.1*on/8'" in chains[1]


def test_every_input_decodes_on_one_thread_so_many_scenes_stay_under_the_pids_limit(
    tmp_path: Path,
) -> None:
    # The container allows 256 threads; ffmpeg's default (a decoder thread pool per input,
    # each as big as the host's CPU count) went past it at about 9 scenes and failed with
    # "Resource temporarily unavailable".
    many = edl(voice={"path": "p/v.m4a"})
    argv = ffmpeg.render_argv(
        Edl.model_validate(many),
        lambda p: tmp_path / p,
        tmp_path / "c.ass",
        Path("/f"),
        tmp_path / "o.mp4",
        3,
    )
    inputs = [i for i, a in enumerate(argv) if a == "-i"]
    assert inputs and all(argv[i - 2 : i] == ["-threads", "1"] for i in inputs)
    assert argv[argv.index("-filter_complex_threads") + 1] == "3"


def test_the_word_being_said_pops_and_overlays_fade_in() -> None:
    ass = captions.build(Edl.model_validate(edl()), "Montserrat")
    first = next(line for line in ass.splitlines() if ",Caption," in line)
    assert "\\t(0," in first and "\\fscx" in first
    overlay = next(line for line in ass.splitlines() if ",Overlay," in line)
    assert "\\fad(" in overlay


def test_probe_summary_swaps_sides_of_a_rotated_phone_clip() -> None:
    data = {
        "format": {"duration": "3.5"},
        "streams": [
            {
                "codec_type": "video",
                "width": 1920,
                "height": 1080,
                "side_data_list": [{"rotation": -90}],
            },
            {"codec_type": "audio"},
        ],
    }
    assert summarize_probe(data) == {
        "duration_s": 3.5,
        "width": 1080,
        "height": 1920,
        "has_video": True,
        "has_audio": True,
    }


def test_paths_outside_the_media_volume_are_refused(tmp_path: Path) -> None:
    client = TestClient(create_app(config(tmp_path)))
    resp = client.post("/v1/probe", json={"path": "../etc/passwd"})
    assert resp.status_code == 400
    resp = client.post("/v1/render", json={"edl": edl(), "out": "p/o.mp4", "poster": "p/o.jpg"})
    assert resp.status_code == 422 and "missing" in resp.json()["error"]["message"]
    bad = client.post(
        "/v1/render", json={"edl": {"scenes": []}, "out": "p/o.mp4", "poster": "p/o.jpg"}
    )
    assert bad.status_code == 422 and "Bad edit list" in bad.json()["error"]["message"]


@pytest.mark.skipif(not HAVE_FFMPEG, reason="ffmpeg is not installed")
def test_a_real_render_of_a_dozen_gradient_scenes_without_a_voice(tmp_path: Path) -> None:
    n, length = 12, 0.2
    scenes = [
        {
            "start": round(i * length, 3),
            "end": round((i + 1) * length, 3),
            "visual": {"kind": "color", "colors": ["#1f2a44", "#3b5b92"]},
            "overlay": f"{i}",
        }
        for i in range(n)
    ]
    body = edl(scenes=scenes, duration=round(n * length, 3), captions=[])
    client = TestClient(create_app(config(tmp_path)))
    resp = client.post("/v1/render", json={"edl": body, "out": "p/o.mp4", "poster": "p/o.jpg"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["duration_s"] == pytest.approx(n * length, abs=0.1)
    assert resp.json()["has_audio"]


@pytest.mark.skipif(not HAVE_FFMPEG, reason="ffmpeg is not installed")
def test_a_real_tiny_render(tmp_path: Path) -> None:
    (tmp_path / "p").mkdir()
    subprocess.run(
        [FFMPEG, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=64x48:d=0.1",
         "-frames:v", "1", str(tmp_path / "p/a.png")],
        check=True,
    )  # fmt: skip
    subprocess.run(
        [FFMPEG, "-loglevel", "error", "-f", "lavfi", "-i", "aevalsrc=0:d=0.6", "-f", "lavfi",
         "-i", "sine=f=300:d=0.6", "-filter_complex", "[0][1]concat=n=2:v=0:a=1",
         "-c:a", "aac", str(tmp_path / "p/v.m4a")],
        check=True,
    )  # fmt: skip
    client = TestClient(create_app(config(tmp_path)))
    voice = client.post("/v1/voice", json={"src": "p/v.m4a", "dst": "p/v2.m4a"})
    assert voice.status_code == 200, voice.text
    assert voice.json()["has_audio"] and voice.json()["duration_s"] < 1.2  # leading silence cut
    resp = client.post(
        "/v1/render",
        json={"edl": edl(voice={"path": "p/v2.m4a"}), "out": "p/o.mp4", "poster": "p/o.jpg"},
    )
    assert resp.status_code == 200, resp.text
    probe = json.loads(
        subprocess.run(
            [
                FFPROBE,
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_streams",
                str(tmp_path / "p/o.mp4"),
            ],
            check=True,
            capture_output=True,
        ).stdout
    )
    video = next(s for s in probe["streams"] if s["codec_type"] == "video")
    audio = next(s for s in probe["streams"] if s["codec_type"] == "audio")
    assert (video["width"], video["height"], video["codec_name"]) == (240, 428, "h264")
    assert audio["codec_name"] == "aac" and audio["sample_rate"] == "48000"
    assert (tmp_path / "p/o.jpg").stat().st_size > 0
    assert not list((tmp_path / "p").glob(".*part*"))


def test_progress_lines_give_a_share_of_the_duration_that_never_claims_done() -> None:
    assert ffmpeg.progress_of(b"out_time_us=5000000\n", 20.0) == 0.25
    assert ffmpeg.progress_of(b"out_time_us=40000000\n", 20.0) == 0.99  # done only when it is
    assert ffmpeg.progress_of(b"out_time_us=N/A\n", 20.0) is None
    assert ffmpeg.progress_of(b"out_time_us=-12\n", 20.0) == 0.0
    assert ffmpeg.progress_of(b"frame=12\n", 20.0) is None
    parsed = Edl.model_validate(edl())
    argv = ffmpeg.render_argv(parsed, lambda p: Path(p), Path("c.ass"), Path("/f"), Path("o"), 2)
    assert argv[argv.index("-progress") + 1] == "pipe:1"


def test_unknown_jobs_are_404(tmp_path: Path) -> None:
    client = TestClient(create_app(config(tmp_path)))
    assert client.get("/v1/jobs/nope").status_code == 404
    assert client.post("/v1/jobs/nope/cancel").status_code == 404


@pytest.mark.skipif(not HAVE_FFMPEG, reason="ffmpeg is not installed")
def test_cancel_stops_a_running_render_and_leaves_no_files(tmp_path: Path) -> None:
    long = edl(
        size=[1080, 1920],
        fps=30,
        duration=600.0,
        scenes=[
            {
                "start": 0,
                "end": 600.0,
                "visual": {"kind": "color", "colors": ["#000000", "#ffffff"]},
            }
        ],
        captions=[],
    )
    with TestClient(create_app(config(tmp_path))) as client, ThreadPoolExecutor(1) as pool:
        started = time.monotonic()
        pending = pool.submit(
            client.post,
            "/v1/render",
            json={"edl": long, "out": "p/o.mp4", "poster": "p/o.jpg", "job": "r1"},
        )
        progress = 0.0
        while progress <= 0 and not pending.done():  # the job's first progress report
            resp = client.get("/v1/jobs/r1")
            progress = resp.json()["progress"] if resp.status_code == 200 else 0.0
        assert 0 < progress < 0.5
        assert client.post("/v1/jobs/r1/cancel").status_code == 200
        resp = pending.result(timeout=30)
        assert resp.status_code == 409, resp.text
        assert time.monotonic() - started < 30
        assert not list((tmp_path / "p").glob("*"))
        assert client.get("/v1/jobs/r1").status_code == 404  # forgotten once answered
