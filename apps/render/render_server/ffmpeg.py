"""EDL → ffmpeg argv (a pure function, unit-tested without running ffmpeg).

Per scene: the input cut to its length, scaled to cover the frame and cropped, then a slow
zoom in or out over the whole scene when asked (stills and clips alike); scenes are
concatenated, the captions burned in (libass), the voice normalised to -14 LUFS (what TikTok
and YouTube play at). H.264 + AAC with ``+faststart`` so iOS starts playing before the whole
file is there.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from render_server.edl import Edl

Resolve = Callable[[str], Path]


def _seconds(value: float) -> str:
    return f"{value:.3f}"


ZOOM = 0.1  # how far a scene zooms (10 %), spread over its whole length


def _motion(motion: str, seconds: float, edl: Edl) -> str:
    """A slow zoom centred on the frame, from the first frame of the scene to its last. The
    frame is upscaled first so zoompan's whole-pixel steps do not shake the picture."""
    if motion == "none":
        return ""
    w, h = edl.size
    frames = max(1, round(seconds * edl.fps))
    zoom = f"1+{ZOOM}*on/{frames}" if motion == "zoom_in" else f"{1 + ZOOM}-{ZOOM}*on/{frames}"
    big_w, big_h = w * 3 // 2 // 2 * 2, h * 3 // 2 // 2 * 2
    return (
        f",scale={big_w}:{big_h},zoompan=z='{zoom}'"
        ":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":d=1:s={w}x{h}:fps={edl.fps}"
    )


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
            chain = f"[{index}:v]{cover},fps={fps}" + _motion(visual.motion, scene.length, edl)
        elif visual.kind == "image":
            assert visual.path is not None
            argv += ["-loop", "1", "-framerate", str(fps), "-t", length]
            argv += ["-i", str(resolve(visual.path))]
            chain = f"[{index}:v]{cover},fps={fps}" + _motion(visual.motion, scene.length, edl)
        else:
            top, bottom = visual.colors
            # A source filter inside the graph, not a lavfi input (see _one_decoder_thread).
            chain = (
                f"gradients=s={w}x{h}:r={fps}:c0={top}:c1={bottom}"
                f":x0=0:y0=0:x1={w}:y1={h}:speed=0.004:d={length},setsar=1"
            )
        chains.append(f"{chain},trim=duration={length},setpts=PTS-STARTPTS,format=yuv420p[v{n}]")
        if visual.kind != "color":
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
        chains.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={total}[aout]")
        audio = "[aout]"
    argv += ["-filter_complex_threads", str(threads)]
    argv += ["-filter_complex", ";".join(chains), "-map", "[vout]", "-map", audio]
    argv += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p"]
    argv += ["-r", str(fps), "-c:a", "aac", "-b:a", "160k", "-ar", "48000"]
    argv += ["-t", total, "-movflags", "+faststart", "-threads", str(threads), str(out)]
    return _one_decoder_thread(argv)


def _one_decoder_thread(argv: list[str]) -> list[str]:
    """``-threads 1`` before every input. By default each input gets a decoder thread pool as
    big as the host's CPU count; with a dozen scenes that passed the container's 256-thread
    limit and ffmpeg failed ("Resource temporarily unavailable"). The scenes decode in
    parallel anyway, and the encoder keeps its own ``-threads``. Gradients and silence are
    source filters in the graph for the same reason: a lavfi input ignores ``-threads`` and
    brings a whole filter graph with its own thread pool."""
    out: list[str] = []
    for arg in argv:
        if arg == "-i":
            out += ["-threads", "1"]
        out.append(arg)
    return out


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
