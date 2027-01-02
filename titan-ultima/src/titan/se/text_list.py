"""What is written in a Savage Empire install (``titan._meta.list_texts`` provider). It has no
books; what is said in its introduction and ending is in the program and isn't read."""

from __future__ import annotations

__all__ = ["list_texts"]

from functools import partial
from pathlib import Path

from titan._archive_list import files, install_of
from titan._meta import Flavor, TextSetInfo
from titan._picture_list import more_files
from titan._text_list import pages, text_set, written
from titan.se.flag_notes import KNOWN_FLAGS
from titan.se.game_profile import resolve_savage_directory
from titan.se.references import (
    SAVAGE_ACTIVITIES,
    first_speakers,
    read_savage_dialogue,
    read_savage_names,
    savage_people,
)
from titan.texts import TextSet
from titan.u6.midgame import scene_texts
from titan.u6.talk import TalkWords
from titan.u6.text_list import read_conversations, thing_names

_SCENES = {
    1: "Aiela is freed",
    2: "The way to the underground city opens",
    3: "The end of the city",
    4: "The great drum",
    5: "The end of the Myrmidex",
}
_NUMBERS = {
    0x0D: "the day",
    0x11: "the hour",
    0x16: "the month",
    0x17: "which of the eight this is",
    0x18: "how many others are in the party",
    0x1B: "who was brought back to life",
    0x1D: "whether it could be given (1: yes)",
    0x20: "what this person is doing",
    0x21: "how far east the party is",
    0x22: "how far south the party is",
    0x23: "which level the party is on",
}
"""The numbers the game has ready for its conversations."""
_WARRIORS = "2 to 10 hostile warriors come"
_MYRMIDEX = "5 to 10 Myrmidex come, unless the generators are destroyed"
_ACTIONS = {
    1: _WARRIORS,
    2: _MYRMIDEX,
    3: _WARRIORS,
    4: _WARRIORS,
    5: _MYRMIDEX,
    10: "the game ends",
    0x95: "the party gets drunker",
    0x96: "a drum appears",
    0xAF: "Fabozz leaves, and the tyrannosaurus calms down",
    0xDE: "the doors of the city open",
}
"""What the program does for a conversation, by the numbers they have for it (as the public
project ``u6se-decompiled`` has it)."""
_NOBODY = dict.fromkeys(range(253, 256), "")
"""Those portraits aren't a person's: what is told then is said by nobody."""


def _open_talk(root: Path) -> TextSet:
    talks = read_savage_dialogue(root)
    first = first_speakers(talks)
    shared = {number: talk.name for number, talk in first.items() if talk.is_shared}
    names = read_savage_names(root) if files(root, "LOOK.LZC") else None
    basetile = next(iter(files(root, "BASETILE")), None)
    words = TalkWords(
        flags=KNOWN_FLAGS,
        marks={"&": '"'},
        numbers=_NUMBERS,
        activities=SAVAGE_ACTIVITIES,
        actions=_ACTIONS,
        shared=shared,
    )
    return read_conversations(
        {**savage_people(talks), **shared, **_NOBODY},
        {number: talk.instructions for number, talk in first.items()},
        names,
        basetile,
        words,
    )


def _open_names(root: Path) -> TextSet:
    return thing_names(read_savage_names(root))


def _open_scenes(paths: list[Path]) -> TextSet:
    numbered = {int(path.stem[-1]): path for path in paths}
    return written(
        {
            number: pages("\0".join(scene_texts(path)), "\0")
            for number, path in numbered.items()
        },
        {number: _SCENES[number] for number in numbered},
    )


def list_texts(flavor: Flavor, config: dict) -> list[TextSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        root = resolve_savage_directory(install.root)
    except ValueError:
        return []
    found = [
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
    scenes = files(root, *(f"MIDGAME{number}.LZC" for number in _SCENES))
    if scenes:
        found.append(
            text_set(
                "text",
                "scenes",
                "Story scenes",
                scenes[0],
                partial(_open_scenes, scenes),
                more_files(len(scenes) - 1),
                noun="scene",
            )
        )
    found += [
        text_set(
            "conversations", "people", "Conversations", path, partial(_open_talk, root)
        )
        for path in files(root, "TALK.LZC")
    ]
    return found
