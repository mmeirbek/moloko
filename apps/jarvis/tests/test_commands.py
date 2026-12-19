from datetime import datetime

import pytest

from jarvis.commands import Action, parse, site_in

NOW = datetime(2026, 12, 19, 22, 15)


@pytest.mark.parametrize(
    ("said", "action"),
    [
        ("включи YouTube и открой видео про шахматы", Action("youtube", "шахматы")),
        ("Открой видео про дебют Каро-Канн.", Action("youtube", "дебют каро-канн")),
        ("найди на ютубе лофи музыку", Action("youtube", "лофи музыку")),
        ("открой гитхаб", Action("open_url", "https://github.com")),
        ("открой chess.com", Action("open_url", "https://www.chess.com")),
        ("открой lichess.org", Action("open_url", "https://lichess.org")),
        ("сколько времени?", Action("time")),
        ("стоп", Action("stop")),
        ("поставь будильник на 7 утра", Action("alarm", "2026-12-20T07:00")),
        ("поставь будильник на шесть тридцать", Action("alarm", "2026-12-20T06:30")),
        ("будильник на 23:00", Action("alarm", "2026-12-19T23:00")),
        ("поставь будильник через 15 минут", Action("alarm", "2026-12-19T22:30")),
        ("разбуди меня через час", Action("alarm", "2026-12-19T23:15")),
        (
            "поставь напоминание выпить воды через 40 минут",
            Action("alarm", "2026-12-19T22:55", "выпить воды"),
        ),
        ("включи спокойную музыку", Action("youtube", "спокойную музыку")),
    ],
)
def test_fast_commands(said: str, action: Action) -> None:
    assert parse(said, NOW) == action


def test_a_chess_game_goes_to_the_desktop_agent() -> None:
    said = "открой chess.com и начни партию на время 1 минута плюс 1 секунда"
    assert parse(said, NOW) == Action("desktop", said)


@pytest.mark.parametrize("said", ["как дела?", "расскажи анекдот", "", "будильник на сорок"])
def test_everything_else_goes_to_the_model(said: str) -> None:
    assert parse(said, NOW) is None


def test_site_for_a_desktop_task() -> None:
    assert site_in("открой chess.com и начни партию 1+1") == "https://www.chess.com/play/online"
    assert site_in("зайди на lichess.org и посмотри задачу дня") == "https://lichess.org"
    assert site_in("открой гитхаб и найди мой репозиторий moloko") == "https://github.com"
    assert site_in("закрой все окна кроме терминала") is None


def test_voice_commands() -> None:
    now = datetime(2026, 12, 19, 12, 0)
    assert parse("запомни мой голос", now) == Action("enroll")
    assert parse("забудь мой голос", now) == Action("forget_voice")
