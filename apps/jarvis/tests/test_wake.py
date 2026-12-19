import pytest

from jarvis.wake import find_command, is_stop


@pytest.mark.parametrize(
    ("text", "command"),
    [
        ("Джарвис, включи YouTube.", "включи YouTube"),
        ("джарвис открой chess.com", "открой chess.com"),
        ("Эй, Джарвис!", ""),
        ("Jarvis, сколько времени?", "сколько времени"),
        ("Слушай, Джервис, поставь будильник на семь", "поставь будильник на семь"),
        ("Дарвис открой YouTube.", "открой YouTube"),
        ("Слушай, Джеррис, сколько сейчас времени?", "сколько сейчас времени"),
        ("Жарвис, стоп", "стоп"),
        ("Чарвис, будильник на семь", "будильник на семь"),
    ],
)
def test_command_after_the_name(text: str, command: str) -> None:
    assert find_command(text) == command


@pytest.mark.parametrize("text", ["Включи музыку", "Джарвисович пришёл", "", "джарв", "Дарвин открыл эволюцию", "Это Харрис"])
def test_no_name_no_command(text: str) -> None:
    assert find_command(text) is None


def test_stop_words() -> None:
    assert is_stop("Стоп!")
    assert is_stop("хватит")
    assert not is_stop("стоп-кран сломан")
