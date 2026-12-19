import numpy as np

from jarvis.voice_id import MATCH, similarity, voiceprint


def test_the_voiceprint_is_closer_to_the_owner_than_to_others() -> None:
    rng = np.random.default_rng(3)
    owner = rng.standard_normal(512)
    other = rng.standard_normal(512)
    phrases = [owner + rng.standard_normal(512) * 0.6 for _ in range(4)]
    print_ = voiceprint(phrases)
    assert similarity(owner + rng.standard_normal(512) * 0.6, print_) >= MATCH
    assert similarity(other, print_) < MATCH


def test_loud_and_quiet_phrases_weigh_the_same() -> None:
    a, b = np.eye(512)[0], np.eye(512)[1]
    print_ = voiceprint([a * 100, b * 0.01])
    assert abs(similarity(a, print_) - similarity(b, print_)) < 1e-6
