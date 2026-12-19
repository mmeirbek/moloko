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
    assert context_text({}, [], []) == "Данных о владельце пока нет."


def test_graph_groups_facts_by_topic() -> None:
    snap = {"context": {"facts": ["Работа: Miracle", "Работа: moloko", "Спорт: зал в 7"]}}
    g = graph(snap)
    assert [n["label"] for n in g["nodes"] if n["group"] == "topic"] == ["работа", "спорт"]
    assert len([n for n in g["nodes"] if n["group"] == "fact"]) == 3
