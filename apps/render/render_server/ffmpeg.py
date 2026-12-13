"""EDL → ffmpeg argv (a pure function, unit-tested without running ffmpeg).

Per scene: the input cut to its length, scaled to cover the frame and cropped, stills get a
slow zoom; scenes are concatenated, the captions burned in (libass), the voice normalised to
-14 LUFS (what TikTok and YouTube play at). H.264 + AAC with ``+faststart`` so iOS starts
playing before the whole file is there.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from render_server.edl import Edl

Resolve = Callable[[str], Path]


def _seconds(value: float) -> str:
    return f"{value:.3f}"


def render_argv(
    edl: Edl, resolve: Resolve, ass_path: Path, fonts_dir: Path, out: Path, threads: int
) -> list[str]:
    w, h = edl.size
    fps = edl.fps
    argv = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error"]
    argv += ["-progress", "pipe:1", "-nostats"]
    chains: list[str] = []
    index = 0
    for n, scene in enumerate(edl.scenes):
        length = _seconds(scene.length)
        visual = scene.visual
        cover = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
        if visual.kind == "video":
            assert visual.path is not None
            argv += ["-stream_loop", "-1", "-ss", _seconds(visual.start), "-t", length]
            argv += ["-i", str(resolve(visual.path))]
            chain = f"[{index}:v]{cover},fps={fps}"
        elif visual.kind == "image":
            assert visual.path is not None
            argv += ["-loop", "1", "-framerate", str(fps), "-t", length]
            argv += ["-i", str(resolve(visual.path))]
            chain = f"[{index}:v]{cover}"
            if visual.motion == "zoom_in":
                big_w, big_h = w * 3 // 2 // 2 * 2, h * 3 // 2 // 2 * 2
                chain += (
                    f",scale={big_w}:{big_h},zoompan=z='min(1+0.0007*on,1.2)'"
                    ":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                    f":d=1:s={w}x{h}:fps={fps}"
                )
            else:
                chain += f",fps={fps}"
        else:
            top, bottom = visual.colors
            argv += ["-f", "lavfi", "-i"]
            argv.append(
                f"gradients=s={w}x{h}:r={fps}:c0={top}:c1={bottom}"
                f":x0=0:y0=0:x1={w}:y1={h}:speed=0.004:d={length}"
            )
            chain = f"[{index}:v]setsar=1"
        chains.append(f"{chain},trim=duration={length},setpts=PTS-STARTPTS,format=yuv420p[v{n}]")
        index += 1
    joined = "".join(f"[v{n}]" for n in range(len(edl.scenes)))
    chains.append(f"{joined}concat=n={len(edl.scenes)}:v=1:a=0[vc]")
    chains.append(f"[vc]ass={ass_path}:fontsdir={fonts_dir}[vout]")
    total = _seconds(edl.duration)
    if edl.voice is not None:
        argv += ["-i", str(resolve(edl.voice.path))]
        chains.append(
            f"[{index}:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,"
            "aformat=channel_layouts=stereo,apad[aout]"
        )
        audio = "[aout]"
    else:
        argv += ["-f", "lavfi", "-t", total, "-i", "anullsrc=r=48000:cl=stereo"]
        audio = f"{index}:a"
    argv += ["-filter_complex", ";".join(chains), "-map", "[vout]", "-map", audio]
    argv += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p"]
    argv += ["-r", str(fps), "-c:a", "aac", "-b:a", "160k", "-ar", "48000"]
    argv += ["-t", total, "-movflags", "+faststart", "-threads", str(threads), str(out)]
    return argv


def progress_of(line: bytes, duration: float) -> float | None:
    """0…0.99 from one ``-progress`` line (``out_time_us=…``); None for every other line.
    Never 1: the file is done only when ffmpeg exits and the poster is cut."""
    key, _, value = line.strip().partition(b"=")
    if key != b"out_time_us" or duration <= 0:
        return None
    try:
        seconds = int(value) / 1_000_000
    except ValueError:  # "N/A" before the first frame
        return None
    return min(0.99, max(0.0, seconds / duration))


def poster_argv(video: Path, at: float, out: Path) -> list[str]:
    return [
        "ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error",
        "-ss", _seconds(at), "-i", str(video), "-frames:v", "1", "-q:v", "3", str(out),
    ]  # fmt: skip


SILENCE = "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.15"


def voice_argv(src: Path, out: Path) -> list[str]:
    """Silence at both ends cut (pauses inside are the owner's timing), mono AAC."""
    return [
        "ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error",
        "-i", str(src), "-vn", "-af", f"{SILENCE},areverse,{SILENCE},areverse",
        "-ac", "1", "-ar", "48000", "-c:a", "aac", "-b:a", "160k", str(out),
    ]  # fmt: skip


def probe_argv(path: Path) -> list[str]:
    return [
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ]  # fmt: skip
