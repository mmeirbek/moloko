from jarvis.brain import Decision, parse_decision
from jarvis.commands import Action
from jarvis.face import graph
from jarvis.memory import Alarms, context_text


def test_answer_without_action() -> None:
    assert parse_decision('{"say": "Привет!", "action": null}') == Decision("Привет!")


def test_desktop_and_alarm_actions() -> None:
    d = parse_decision(
        '{"say": "Сейчас", "action": {"type": "desktop", "task": "открой chess.com"}}'
    )
    assert d.action == Action("desktop", "открой chess.com")
    d = parse_decision(
        '{"say": "Ок", "action": {"type": "alarm", "at": "2026-12-20T07:00", "label": "зал"}}'
    )
    assert d.action == Action("alarm", "2026-12-20T07:00", "зал")


def test_bad_model_output_is_spoken_not_crashed() -> None:
    assert parse_decision("Просто текст").say == "Просто текст"
    # the model never opens addresses it made up: sites go through the fast path or Claude
    assert (
        parse_decision(
            '{"say": "Хм", "action": {"type": "open_url", "url": "https://bbc.co.uk/x"}}'
        ).action
        is None
    )
    assert (
        parse_decision('{"say": "x", "action": {"type": "alarm", "at": "завтра"}}').action is None
    )


def test_alarm_rings_once(tmp_path) -> None:
    from datetime import datetime

    alarms = Alarms(tmp_path / "a.json")
    alarms.add("2026-12-20T07:00", "зал")
    assert alarms.due(datetime(2026, 12, 20, 6, 59)) == []
    assert [a.label for a in alarms.due(datetime(2026, 12, 20, 7, 0))] == ["зал"]
    assert alarms.due(datetime(2026, 12, 20, 7, 1)) == []


def test_context_without_moloko_still_says_something() -> None:
    text = context_text({}, [], [])
    assert "Данных о владельце пока нет." in text
    assert "Будильники: нет" in text


def test_graph_groups_facts_by_topic() -> None:
    snap = {"context": {"facts": ["Работа: Miracle", "Работа: moloko", "Спорт: зал в 7"]}}
    g = graph(snap)
    assert [n["label"] for n in g["nodes"] if n["group"] == "topic"] == ["работа", "спорт"]
    assert len([n for n in g["nodes"] if n["group"] == "fact"]) == 3


def test_times_the_model_made_up_are_caught() -> None:
    from jarvis.brain import invented_times

    facts = "Сейчас 2026-12-19 07:05, суббота.\nБудильники: 2026-12-19T08:30 зарядка"
    assert invented_times("Будильник в 8:30, зарядка.", facts) == set()
    assert invented_times("Встреча в 09:00 и созвон в 12.00.", facts) == {"09:00", "12:00"}


def test_the_profile_loses_its_preamble_and_done_tasks_are_dropped() -> None:
    profile = (
        "The owner's profile follows: long English rules.\n"
        '<profile trust="untrusted"><block name="about" label="Who I am">\nМейрбек, Актау.\n'
        "</block></profile>"
    )
    snapshot = {
        "context": {"profile": profile},
        "tasks": [
            {"title": "старое", "status": "completed"},
            {"title": "отчёт", "status": "running"},
        ],
    }
    text = context_text(snapshot, [], [])
    assert "Who I am: Мейрбек, Актау." in text
    assert "English rules" not in text
    assert "отчёт" in text and "старое" not in text


def test_today_says_only_what_is_there() -> None:
    from datetime import datetime

    from jarvis.memory import Alarm, today_summary

    now = datetime(2026, 12, 19, 7, 0)
    assert "ничего не запланировано" in today_summary([], {}, now)
    said = today_summary([Alarm("2026-12-19T08:30", "зарядка"), Alarm("2026-12-20T07:00")], {}, now)
    assert said == "Сегодня: в 08:30 зарядка."


def _brain(monkeypatch, order: str, local, cloud):
    import dataclasses
    from datetime import datetime

    from jarvis import brain as b
    from jarvis.config import Config

    brain = b.Brain(dataclasses.replace(Config(), brain=order))
    calls: list[str] = []

    def fake_local(system, user, as_json):
        calls.append("local")
        return local()

    def fake_claude(cfg, system, user, schema=None):
        calls.append("claude")
        return cloud()

    monkeypatch.setattr(brain, "_chat", fake_local)
    monkeypatch.setattr(b.claude, "chat", fake_claude)
    return brain, calls, datetime(2026, 12, 19, 12, 0)


def test_local_brain_answers_first(monkeypatch):
    brain, calls, now = _brain(monkeypatch, "local", lambda: '{"say": "С Mac"}', lambda: None)
    assert brain.decide("как дела", "", "", now).say == "С Mac"
    assert calls == ["local"]


def test_sleeping_mac_falls_back_to_claude(monkeypatch):
    import httpx

    def asleep():
        raise httpx.ConnectTimeout("mac is asleep")

    brain, calls, now = _brain(monkeypatch, "local", asleep, lambda: {"say": "С Claude"})
    assert brain.decide("как дела", "", "", now).say == "С Claude"
    assert calls == ["local", "claude"]


def test_no_brain_says_so(monkeypatch):
    import httpx

    def asleep():
        raise httpx.ConnectError("down")

    brain, _, now = _brain(monkeypatch, "claude", asleep, lambda: None)
    assert "не отвечают" in brain.decide("как дела", "", "", now).say
