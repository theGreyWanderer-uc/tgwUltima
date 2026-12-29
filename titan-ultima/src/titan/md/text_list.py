"""What is written in a Martian Dreams install (``titan._meta.list_texts`` provider)."""

from __future__ import annotations

__all__ = ["QUOTE_ENDS", "list_texts"]

from functools import partial
from pathlib import Path

from titan._archive_list import files, install_of
from titan._meta import Flavor, TextSetInfo
from titan._text_list import pages, text_set, written
from titan.md.flag_notes import KNOWN_FLAGS
from titan.md.game_profile import resolve_martian_directory
from titan.md.references import (
    MARTIAN_ACTIVITIES,
    read_martian_books,
    read_martian_names,
    read_martian_scenes,
)
from titan.md.story_list import read_scripts
from titan.texts import TextSet
from titan.u6.talk import TalkWords
from titan.u6.text_list import library_books, read_conversations, thing_names

QUOTE_ENDS = {"&": '"'}
"""The game's letters have marks for the start and the end of what is said."""
_NUMBERS = {
    0x0A: "the player's dexterity",
    0x0D: "the day",
    0x0E: "the player's experience",
    0x10: "the player's sex",
    0x11: "the hour",
    0x12: "the player's intelligence",
    0x16: "the month",
    0x17: "how many are in the party",
    0x18: "how many people are in sight",
    0x19: "the player's health",
    0x1C: "the player's strength",
    0x20: "what this person is doing",
}
"""The numbers the game has ready for its conversations. Unlike in Ultima VI, the party's
counts the player."""

_SCENES = (
    "Introduction: at home",
    "Introduction: Tesla's laboratory",
    "Introduction: the year 1895",
    "Ending",
    "Credits",
    "Doctor Freud's questions",
)


def _open_books(root: Path) -> TextSet:
    return library_books(
        text.replace("&", QUOTE_ENDS["&"]) for text in read_martian_books(root)
    )


def _open_talk(root: Path) -> TextSet:
    people, scripts = read_scripts(root)
    names = read_martian_names(root) if files(root, "LOOK.LZC") else None
    basetile = next(iter(files(root, "BASETILE")), None)
    words = TalkWords(
        flags=KNOWN_FLAGS,
        marks=QUOTE_ENDS,
        numbers=_NUMBERS,
        activities=MARTIAN_ACTIVITIES,
        address="sir or madam",
    )
    return read_conversations(people, scripts, names, basetile, words)


def _open_names(root: Path) -> TextSet:
    return thing_names(read_martian_names(root))


def _open_scenes(root: Path) -> TextSet:
    texts = read_martian_scenes(root)
    return written(
        {number: pages(text.replace("^", "\n")) for number, text in enumerate(texts)},
        dict(enumerate(_SCENES)) if len(texts) == len(_SCENES) else {},
    )


def list_texts(flavor: Flavor, config: dict) -> list[TextSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        root = resolve_martian_directory(install.root)
    except ValueError:
        return []
    found = [
        text_set(
            "books",
            "books",
            "Books and signs",
            path,
            partial(_open_books, root),
        )
        for path in files(root, "MDTEXT.LZC")
    ]
    found += [
        text_set(
            "text",
            "objects",
            "Names of things",
            path,
            partial(_open_names, root),
            noun="name",
        )
        for path in files(root, "LOOK.LZC")
    ]
    found += [
        text_set(
            "text",
            "scenes",
            "Story scenes",
            path,
            partial(_open_scenes, root),
            noun="scene",
        )
        for path in files(root, "SCENETXT.LZC")
    ]
    found += [
        text_set(
            "conversations", "people", "Conversations", path, partial(_open_talk, root)
        )
        for path in files(root, "TALK.LZC")
    ]
    return found
