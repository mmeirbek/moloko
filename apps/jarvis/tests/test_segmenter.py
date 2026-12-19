import numpy as np

from jarvis.ears import FRAME, RATE, Segmenter


def frames(seconds: float, level: float) -> list[np.ndarray]:
    rng = np.random.default_rng(1)
    n = int(seconds * RATE / FRAME)
    return [(rng.standard_normal(FRAME) * level).astype(np.float32) for _ in range(n)]


def feed(seg: Segmenter, chunks: list[np.ndarray]) -> list[np.ndarray]:
    return [p for f in chunks if (p := seg.push(f)) is not None]


def test_a_phrase_between_silences_comes_out_once() -> None:
    seg = Segmenter()
    out = feed(seg, frames(2, 0.001) + frames(1.5, 0.1) + frames(1, 0.001))
    assert len(out) == 1
    assert 1.5 * RATE <= len(out[0]) <= 2.6 * RATE  # + 0.3 s before, 0.75 s after


def test_silence_and_clicks_are_not_phrases() -> None:
    seg = Segmenter()
    click = frames(0.06, 0.2)
    assert feed(seg, frames(3, 0.001) + click + frames(2, 0.001)) == []


def test_a_long_monologue_is_cut_at_eight_seconds() -> None:
    seg = Segmenter()
    out = feed(seg, frames(1, 0.001) + frames(12, 0.1))
    assert len(out) == 1
    assert len(out[0]) >= 8 * RATE


def test_a_phrase_over_a_noisy_room_ends_when_the_voice_stops() -> None:
    """A TV or chatter keeps the room loud; the floor rises to it, so the phrase still ends."""
    seg = Segmenter()
    out = feed(seg, frames(30, 0.03) + frames(1.5, 0.3) + frames(3, 0.03))
    assert out, "the phrase never ended"
    assert len(out[-1]) < 4 * RATE


def test_the_speech_detector_decides_when_it_is_given() -> None:
    seg = Segmenter(lambda frame, active: float(np.abs(frame).mean()) > 0.05)
    out = feed(seg, frames(1, 0.01) + frames(1.0, 0.3) + frames(1, 0.01))
    assert len(out) == 1


def test_the_name_in_endless_room_speech_starts_its_own_phrase() -> None:
    """Room speech never pauses; the owner says the name at 6 s: the phrase starts there."""
    from jarvis.ears import AFTER_NAME_FRAMES, NameSpotter

    seg = Segmenter(lambda frame, active: True)  # always speech
    room, name = frames(6, 0.1), frames(1, 0.5)  # the name is louder
    spot = NameSpotter(lambda audio: "Джарвис" if np.abs(audio).max() > 1.2 else "бла", bool)
    spot.has_name = lambda text: text == "Джарвис"
    out = []
    for f in room + name + frames(10, 0.1):
        p = seg.push(f)
        if p is None:
            p = spot.step(seg)
        if p is not None:
            out.append(p)
            spot.reset()
    assert out, "nothing came out"
    first_with_name = next(p for p in out if np.abs(p).max() > 1.2)
    assert len(first_with_name) <= (AFTER_NAME_FRAMES + 1) * FRAME
