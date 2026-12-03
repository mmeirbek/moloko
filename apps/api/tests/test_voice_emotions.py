"""Emotion tags of a voice-mode answer (issue #104): stripped by the server, never kept."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi import FastAPI

from app.models.chat import Message
from app.models.user import User
from app.services.voice_emotions import INSTRUCTION, EmotionFilter, normalize, strip
from tests.conftest import add_mock_model, csrf_headers, logged_in_client
from tests.test_chat_api import new_chat, read_sse


def run(chunks: list[str]) -> tuple[str, list[tuple[int, str]]]:
    """Feed chunks like a stream: (clean text, [(offset, emotion)])."""
    f = EmotionFilter()
    text, marks = "", []
    for chunk in chunks:
        for kind, piece in f.feed(chunk):
            if kind == "text":
                text += piece
            else:
                marks.append((len(text), piece))
    return text + f.flush(), marks


def test_tag_at_start_is_removed_with_its_space() -> None:
    assert run(["[[emotion:joy]] Hello there."]) == ("Hello there.", [(0, "joy")])


@pytest.mark.parametrize(
    "chunks",
    [
        ["[", "[emotion:fear]] Careful."],
        ["[[", "emo", "tion", ":fe", "ar", "]", "]", " Careful."],
        ["[[emotion:fear]]", " ", "Careful."],
        list("[[emotion:fear]] Careful."),  # one character at a time
    ],
)
def test_a_tag_split_across_chunks_never_leaks(chunks: list[str]) -> None:
    assert run(chunks) == ("Careful.", [(0, "fear")])


def test_feeling_changes_mid_answer() -> None:
    text, marks = run(["[[emotion:joy]] Great news! [[emo", "tion:sadness]] But she left."])
    assert text == "Great news! But she left."
    assert marks == [(0, "joy"), (len("Great news! "), "sadness")]


def test_ordinary_brackets_pass_through() -> None:
    for sample in ["See [2] and [link](http://x).", "a [[b]] c", "list[0] = [[1, 2]]", "x ["]:
        assert run(list(sample)) == (sample, [])
        assert run([sample]) == (sample, [])


def test_an_unfinished_tag_at_the_end_is_text() -> None:
    assert run(["Hi [[emotion:jo"]) == ("Hi [[emotion:jo", [])


def test_unknown_labels_and_synonyms() -> None:
    assert normalize("JOY") == "joy"
    assert normalize("happy") == "joy"
    assert normalize("anxious") == "fear"
    assert normalize("melancholy") == "neutral"
    assert normalize("") == "neutral"
    assert run(["[[ Emotion : Angry ]] No."]) == ("No.", [(0, "anger")])
    assert run(["[[emotion:bored]]Meh."]) == ("Meh.", [(0, "neutral")])


def test_strip_matches_the_stream() -> None:
    sample = "[[emotion:joy]]\tGreat! [[emotion:care]] Take care [[emotion:x]]now."
    assert strip(sample) == run(list(sample))[0] == "Great! Take care now."


def test_instruction_names_every_emotion() -> None:
    for e in ("neutral", "joy", "fear", "anger", "sadness", "surprise", "care"):
        assert e in INSTRUCTION


async def send(client: Any, chat_id: str, content: str, **extra: Any) -> list[Any]:
    body = {"content": content, **extra}
    url = f"/api/v1/chats/{chat_id}/messages"
    async with client.stream("POST", url, json=body, headers=await csrf_headers(client)) as resp:
        assert resp.status_code == 200
        return await read_sse(resp)


async def test_voice_answer_streams_emotions_and_saves_clean_text(
    app: FastAPI, owner: User
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        chat = await new_chat(client)
        # The mock model echoes the message, so the "model" writes these tags.
        events = await send(
            client, chat["id"], "[[emotion:joy]] Great [[emotion:sad]] news", emotion_tags=True
        )
    deltas = "".join(d["text"] for n, d in events if n == "message.delta")
    emotions = [(d["emotion"], d["at"]) for n, d in events if n == "message.emotion"]
    assert "[[" not in deltas and deltas == "Echo: Great news"
    assert emotions == [("joy", len("Echo: ")), ("sadness", len("Echo: Great "))]
    final = next(d["message"] for n, d in events if n == "message.completed")
    assert final["content"] == "Echo: Great news"
    async with app.state.db.sessionmaker() as db:
        row = await db.get(Message, uuid.UUID(final["id"]))
    assert row is not None and row.content == "Echo: Great news"


async def test_without_the_flag_nothing_changes(app: FastAPI, owner: User) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        chat = await new_chat(client)
        events = await send(client, chat["id"], "[[emotion:joy]] hi")
    assert not [n for n, _ in events if n == "message.emotion"]
    final = next(d["message"] for n, d in events if n == "message.completed")
    assert final["content"] == "Echo: [[emotion:joy]] hi"
