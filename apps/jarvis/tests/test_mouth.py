from jarvis.mouth import sentences


def test_sentences_split_and_glue_short_ones() -> None:
    text = "Слушаю. Открываю YouTube и ищу видео про шахматы. Готово!"
    assert sentences(text) == ["Слушаю. Открываю YouTube и ищу видео про шахматы.", "Готово!"]


def test_one_sentence() -> None:
    assert sentences("  Доброе утро  ") == ["Доброе утро"]
    assert sentences("") == []
