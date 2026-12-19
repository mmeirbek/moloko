import pytest

from jarvis.wake import addressed, find_command, is_stop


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


@pytest.mark.parametrize(
    "text",
    ["Включи музыку", "Джарвисович пришёл", "", "джарв", "Дарвин открыл эволюцию", "Это Харрис"],
)
def test_no_name_no_command(text: str) -> None:
    assert find_command(text) is None


def test_stop_words() -> None:
    assert is_stop("Стоп!")
    assert is_stop("хватит")
    assert not is_stop("стоп-кран сломан")


def test_while_jarvis_speaks_only_the_name_counts() -> None:
    saying = "Сейчас двенадцать часов. Всё в порядке."
    assert addressed("Джарвис, стоп", over_voice=True, saying=saying) == "стоп"
    assert addressed("Джарвис", over_voice=True, saying=saying) == ""
    assert addressed("Всё в порядке.", over_voice=True, saying=saying) is None


def test_jarvis_saying_its_own_name_does_not_wake_itself() -> None:
    saying = "Я Джарвис, твой помощник."
    assert addressed("Я Джарвис, твой помощник.", over_voice=True, saying=saying) is None
    assert addressed("Джарвис, сколько времени", over_voice=False, saying="") == "сколько времени"
