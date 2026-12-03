"""Language routing: Russian for Cyrillic, English for Latin-only sentences."""

from __future__ import annotations

from tts_piper.text import language_of, segments, sentences


def test_language_of() -> None:
    assert language_of("Привет, мир") == "ru"
    assert language_of("Открой README") == "ru"  # a Russian sentence with an English word
    assert language_of("Hello there") == "en"
    assert language_of("Ёжик") == "ru"
    assert language_of("2 + 2 = 4") is None


def test_sentences_split_on_punctuation_and_lines() -> None:
    assert sentences("Один. Два!  Три?\nЧетыре… Five; six") == [
        "Один.",
        "Два!",
        "Три?",
        "Четыре…",
        "Five;",
        "six",
    ]
    assert sentences("«Готово.» Дальше.") == ["«Готово.»", "Дальше."]
    assert sentences("   ") == []


def test_segments_merge_neighbours_in_one_language() -> None:
    text = "Привет! Я moloko. This part is English. And this. А это снова по-русски."
    assert segments(text) == [
        ("ru", "Привет! Я moloko."),
        ("en", "This part is English. And this."),
        ("ru", "А это снова по-русски."),
    ]


def test_sentences_without_letters_join_their_neighbour() -> None:
    assert segments("Ответ: 42. 2 + 2 = 4.") == [("ru", "Ответ: 42. 2 + 2 = 4.")]
    assert segments("2026. Hello.") == [("en", "2026. Hello.")]
    assert segments("12:30.", default_language="en") == [("en", "12:30.")]
    assert segments("12:30.") == [("ru", "12:30.")]
