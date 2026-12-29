"""Books, names, conversations and scripts without a window: titan's lists, and how the page says
what is in a text (:mod:`titan_desktop.adapter.texts`)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from titan_desktop.adapter import screens
from titan_desktop.adapter import texts as tx


def _talk():
    """A person's conversation as titan has it: two parts, and a line that leads to the second."""
    from titan.texts import Line, Text

    return Text(
        (
            (
                Line("Hail,\ntraveller <b>.", "said"),
                Line("name", "asked"),
                Line("I am Ann.", "said", 1, "Bo"),
                Line("goes on", "does", 1, to=4),
            ),
            (Line("The end of   all.", "said"),),
        ),
        {"quality": 4, "usecode_class": "ANN"},
    )


def _set(*names, short=False):
    from titan.texts import TextEntry, TextSet

    entries = [
        TextEntry(10 + n, name, "a note" if n else "") for n, name in enumerate(names)
    ]
    return tx.open_set(
        screens.TextSet(
            "s",
            "Set",
            open=lambda: TextSet(
                entries, None if short else lambda n: _talk(), short=short
            ),
        )
    )


def test_texts_come_from_titan(monkeypatch, tmp_path):
    from titan import _meta

    path = tmp_path / "BOOK.DAT"
    path.write_bytes(b"12345")
    args = {"text_set": "signs", "numbers": ""}
    sets = [
        _meta.TextSetInfo(
            "signs",
            "Signs",
            path,
            lambda: None,
            noun="sign",
            args=args,
            notes=("BOOK.DAT",),
        ),
        _meta.TextSetInfo(
            "people",
            "Conversations",
            path,
            lambda: None,
            subject="conversations",
            noun="conversation",
        ),
    ]
    monkeypatch.setattr(
        _meta,
        "list_texts",
        lambda flavor, config, subject: [s for s in sets if s.subject == subject],
    )
    flavor = SimpleNamespace(titan=object())
    [signs] = screens.texts(flavor, {}, "books").items
    [people] = screens.texts(flavor, {}, "conversations").items
    assert (signs.title, signs.noun, signs.args, signs.notes) == (
        "Signs",
        "sign",
        args,
        ("BOOK.DAT",),
    )
    assert people.key == "people" and not screens.texts(flavor, {}, "scripts").items
    assert signs.path == str(path) and signs.stamp[1] == 5
    path.write_bytes(b"123456")
    assert (
        screens.texts(flavor, {}, "books").items[0] != signs
    )  # the file changed: read it again
    assert screens.text_command("u7si", "books") == ("u7", "bookset-export")
    assert screens.text_command("uw1", "conversations") == ("uw1", "talkset-export")
    assert screens.text_command("uo", "scripts") is None  # they are the server's
    assert screens.text_command("", "books") is None


def test_the_lines_of_a_text():
    texts = _set("Ann\nof  Minoc", "Bo")
    assert [(e.number, e.name, e.note) for e in texts.entries] == [
        (10, "Ann of Minoc", ""),
        (11, "Bo", "a note"),
    ]
    shown = tx.preview(texts, texts.entries[1])
    assert (shown["number"], shown["name"], shown["note"], shown["first"]) == (
        11,
        "Bo",
        "a note",
        0,
    )
    assert shown["facts"] == [
        {"name": "Quality", "value": "4"},
        {"name": "Usecode class", "value": "ANN"},
    ]
    rows = [shown["lines"].row(n) for n in range(len(shown["lines"]))]
    assert [(r["role"], r["who"], r["depth"], r["to"], r["page"]) for r in rows] == [
        ("said", "", 0, -1, False),
        ("asked", "", 0, -1, False),
        ("said", "Bo", 1, -1, False),
        ("does", "", 1, 4, False),
        ("said", "", 0, -1, True),
    ]
    assert (
        all(row["pieces"] == [] for row in rows)
        and rows[0]["text"] == "Hail,\ntraveller <b>."
    )
    assert len(tx.Lines()) == 0 and tx.Lines().first == 0


@pytest.mark.parametrize("words, first, pieces", [
    ("OF all", 4, ["The end ", "of   all", "."]),  # as titan finds it: the space between words doesn't matter
    ("hail, traveller", 0, ["", "Hail,\ntraveller", " <b>."]),
    ("a", 0, ["H", "a", "il,\ntr", "a", "veller <b>."]),
    ("I am Ann. goes", 0, []),  # over two lines: nothing to mark
    ("(", 0, []),
])  # fmt: skip
def test_words_that_were_looked_for_are_marked(words, first, pieces):
    lines = tx.Lines(_talk(), words)
    assert lines.first == first and lines.row(first)["pieces"] == pieces


def test_looking_through_the_texts():
    texts = _set("Ann", "Bo")
    assert {number: hit.count for number, hit in texts.find("the end").items()} == {
        10: 1,
        11: 1,
    }
    found = texts.find("an")
    assert found[10].count == 1 and "Ann" in found[10].excerpt
    assert texts.find("no such words") == {}


def test_titan_can_be_held_up_between_two_texts():
    texts, calls = _set("Ann", "Bo"), []
    assert (
        set(texts.find("the end", lambda: calls.append(1))) == {10, 11}
        and len(calls) == 2
    )
    assert (
        set(texts.find("an", lambda: calls.append(1))) == {10, 11} and len(calls) == 2
    )  # all are read by now


def test_a_message_is_whole_in_the_list():
    texts = _set("Thou canst\nnot.", short=True)
    shown = tx.preview(texts, texts.entries[0])
    assert texts.short and texts.entries[0].name == "Thou canst not."
    assert shown["text"] == "Thou canst\nnot." and len(shown["lines"]) == 0
