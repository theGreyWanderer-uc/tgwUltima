"""What is written in an Ultima Online client (``titan._meta.list_texts`` provider).

Books, and what people say, are the server's.
"""

from __future__ import annotations

__all__ = ["list_texts"]

from functools import partial
from pathlib import Path
from typing import Mapping, Sequence

from titan._archive_list import files, install_of
from titan._meta import Flavor, TextSetInfo
from titan._text_list import strings, text_set
from titan.errors import InvalidDataError
from titan.texts import TextSet
from titan.uo.localization import (
    UOCliloc,
    UOSkills,
    UOSpeech,
    find_localized_text_files,
    parse_iff_text_file,
)
from titan.uo.tiledata import UOTileData

_LANGUAGES: Mapping[str, str] = {
    "enu": "",
    "deu": "German",
    "fra": "French",
    "esp": "Spanish",
    "jpn": "Japanese",
    "kor": "Korean",
    "chs": "Chinese, simplified",
    "cht": "Chinese, traditional",
}
"""The ending of a language's files -> its name; English is what titan shows first."""
_FILE = 1000
"""How far apart the numbers of two of the interface's files start."""


def _open_messages(path: Path) -> TextSet:
    entries = UOCliloc.from_file(path).entries
    if not entries:
        raise InvalidDataError(f"{path.name} has no messages titan can read")
    return strings({number: entry.text for number, entry in sorted(entries.items())})


def _open_objects(path: Path) -> TextSet:
    return strings({t.tile_id: t.singular for t in UOTileData.from_file(path).statics})


def _open_ground(path: Path) -> TextSet:
    return strings({t.tile_id: t.name.strip() for t in UOTileData.from_file(path).land})


def _open_words(path: Path) -> TextSet:
    """The words the client tells the server it heard, by what they stand for: a word has the
    same number in every language."""
    found: dict[int, dict[str, None]] = {}
    for entry in UOSpeech.from_file(path).entries:
        word = entry.text.strip("* ")
        if word:
            found.setdefault(entry.keyword_id, {}).setdefault(word)
    return strings(
        {
            # Those in our letters first, where English is.
            number: ", ".join(sorted(words, key=lambda word: not word.isascii()))
            for number, words in sorted(found.items())
        }
    )


def _open_skills(index: Path, data: Path) -> TextSet:
    skills = UOSkills.from_files(index, data).entries
    return strings(
        {skill.skill_id: skill.name for skill in skills},
        {skill.skill_id: "has a button" for skill in skills if skill.action},
    )


def _open_interface(paths: Sequence[Path]) -> TextSet:
    found, notes = {}, {}
    for number, path in enumerate(paths):
        for entry in parse_iff_text_file(path):
            index = number * _FILE + entry.index
            found[index], notes[index] = entry.text, path.name
    return strings(found, notes)


def list_texts(flavor: Flavor, config: dict) -> list[TextSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    root = install.root
    found = []
    by_language = {path.suffix[1:].lower(): path for path in files(root, "cliloc.*")}
    for language, name in _LANGUAGES.items():
        if language in by_language:
            found.append(
                text_set(
                    "text",
                    f"messages-{language}" if name else "messages",
                    f"Messages, {name}" if name else "Messages",
                    by_language[language],
                    partial(_open_messages, by_language[language]),
                    noun="message",
                )
            )
    for path in files(root, "tiledata.mul"):
        found.insert(
            1,
            text_set(
                "text",
                "objects",
                "Names of things",
                path,
                partial(_open_objects, path),
                noun="name",
            ),
        )
        found.insert(
            2,
            text_set(
                "text",
                "ground",
                "Names of the ground",
                path,
                partial(_open_ground, path),
                noun="name",
            ),
        )
    skills = files(root, "skills.idx"), files(root, "skills.mul")
    if all(skills):
        found.insert(
            3,
            text_set(
                "text",
                "skills",
                "Skills",
                skills[1][0],
                partial(_open_skills, skills[0][0], skills[1][0]),
                noun="skill",
            ),
        )
    for path in files(root, "speech.mul"):
        found.insert(
            4,
            text_set(
                "text",
                "words",
                "Words the game listens for",
                path,
                partial(_open_words, path),
                noun="word",
            ),
        )
    interface = [
        path
        for path in find_localized_text_files(root)
        if path.suffix.lower() == ".enu"
    ]
    if interface:
        found.insert(
            5,
            text_set(
                "text",
                "interface",
                "The client's windows",
                interface[0],
                partial(_open_interface, interface),
                f"And {len(interface) - 1} more files" if len(interface) > 1 else "",
            ),
        )
    return found
