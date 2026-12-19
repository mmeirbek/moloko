from datetime import datetime, timedelta

from jarvis.config import Config
from jarvis.rules import Observation, State, evaluate, volume_for

CFG = Config()
YT = "firefox — Шахматы: лучшие партии - YouTube"


def run(state: State, start: datetime, minutes: int, window: str, step: int = 1) -> list[str]:
    events: list[str] = []
    for i in range(0, minutes + 1, step):
        events += evaluate(state, Observation(start + timedelta(minutes=i), window, True), CFG)
    return events


def test_morning_greeting_once_a_day_and_survives_restart(tmp_path) -> None:
    state = State()
    assert run(state, datetime(2026, 12, 19, 6, 40), 3, "code") == ["morning"]
    state.save(tmp_path / "s.json")
    again = State.load(tmp_path / "s.json")
    assert run(again, datetime(2026, 12, 19, 9, 0), 2, "code") == []
    assert run(again, datetime(2026, 12, 20, 7, 5), 0, "code") == ["morning"]


def test_no_greeting_before_six() -> None:
    assert run(State(), datetime(2026, 12, 19, 5, 30), 10, "code") == []


def test_night_youtube_says_sleep_after_20_minutes_then_every_30() -> None:
    state = State(greeted="2026-12-20")
    events = run(state, datetime(2026, 12, 20, 0, 40), 75, YT)  # 00:40 … 01:55
    assert events == ["sleep", "sleep"]  # 01:00 and 01:30
    assert state.last_sleep_nudge == "2026-12-20T01:30:00"


def test_youtube_in_the_evening_is_fine() -> None:
    assert "sleep" not in run(State(), datetime(2026, 12, 19, 21, 0), 90, YT)


def test_leaving_youtube_resets_the_timer() -> None:
    state = State(greeted="2026-12-20")
    run(state, datetime(2026, 12, 20, 1, 0), 15, YT)
    run(state, datetime(2026, 12, 20, 1, 16), 2, "code")
    assert run(state, datetime(2026, 12, 20, 1, 19), 15, YT) == []


def test_break_after_two_hours_of_work_not_after_a_pause() -> None:
    state = State(greeted="2026-12-19")
    assert run(state, datetime(2026, 12, 19, 13, 0), 119, "code") == []
    assert run(state, datetime(2026, 12, 19, 15, 0), 0, "code") == ["break"]
    fresh = State(greeted="2026-12-19")
    run(fresh, datetime(2026, 12, 19, 13, 0), 60, "code")
    run(fresh, datetime(2026, 12, 19, 14, 30), 89, "code")  # 30 min away = a break
    assert "break" not in run(fresh, datetime(2026, 12, 19, 16, 0), 0, "code")


def test_volume_day_and_night() -> None:
    assert volume_for(datetime(2026, 12, 19, 7, 0), CFG) == 0.70
    assert volume_for(datetime(2026, 12, 19, 22, 59), CFG) == 0.70
    assert volume_for(datetime(2026, 12, 19, 23, 0), CFG) == 0.45
    assert volume_for(datetime(2026, 12, 20, 6, 59), CFG) == 0.45
