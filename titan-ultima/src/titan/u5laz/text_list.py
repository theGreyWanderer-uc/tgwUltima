"""What is written in Ultima V: Lazarus (``titan._meta.list_texts`` provider).

Its books are scripts, one each, that put the text together line by line, and so are the
conversations (:mod:`titan.u5laz.talk`). The names of things are those of the templates they are
made from. Dungeon Siege has templates and scripts too, some of which Lazarus uses: they are in
sets of their own, after Lazarus's, and both number them together.
"""

from __future__ import annotations

__all__ = ["list_texts"]

import re
from functools import partial
from typing import Iterator

from titan._meta import (
    Flavor,
    Installation,
    TextSetInfo,
    configured_install,
    flavor_config,
)
from titan._text_list import (
    pages,
    script_text,
    strings,
    talks,
    text_set,
    written,
)
from titan.texts import TextSet
from titan.u5laz.goods import Templates
from titan.u5laz.maps import LazarusMap
from titan.u5laz.talk import TalkWords, has_talk, read_talk

_BOOKS = "world/global/lorebooks/"
_TALKS = "world/global/conversations/"
_GAMES = "From Dungeon Siege"
_PERSON = "_npc"
"""What the names of people's templates end with."""
_QUOTED = r'"((?:[^"\\]|\\.)*)"'
_TITLE = re.compile(rf'SetString\(\s*"varLoreBookTitle"\s*,\s*{_QUOTED}')
_PART = re.compile(rf"stringTool\.Append\(\s*varContent\$\s*,\s*{_QUOTED}")
_ESCAPED = re.compile(r"\\(.)")


def _plain(quoted: str) -> str:
    """A text as a script has it between quotes, without its escapes."""
    return _ESCAPED.sub(
        lambda found: {"n": "\n", "t": " "}.get(found[1], found[1]), quoted
    )


def _scripts(lazarus: LazarusMap, folder: str) -> Iterator[tuple[str, str]]:
    """The scripts in *folder*, by name."""
    for name in sorted(lazarus.files):
        if name.startswith(folder) and name.endswith(".skrit"):
            stem = name[len(folder) : -len(".skrit")]
            yield stem, lazarus.files.read(name).decode("cp1252", "replace")


def _open_books(install: Installation) -> TextSet:
    texts, names = {}, {}
    with LazarusMap(install) as lazarus:
        for number, (stem, script) in enumerate(_scripts(lazarus, _BOOKS)):
            title = _TITLE.search(script)
            text = _plain("".join(_PART.findall(script)))
            texts[number] = pages(text, book=stem.removeprefix("lore_laz-"))
            if title:
                names[number] = _plain(title[1])
    return written(texts, names)


def _open_names(install: Installation, own: bool) -> TextSet:
    """The names of Lazarus's things if *own*, else of Dungeon Siege's."""
    with LazarusMap(install) as lazarus:
        templates = Templates(lazarus)
        numbers = {
            number: name
            for name, number in templates.numbers.items()
            if lazarus.is_own(templates.set.file(name)) is own
        }
        return strings(
            {
                number: templates.get(name).get("common:screen_name", "").strip()
                for number, name in numbers.items()
            },
            numbers,
        )


def _open_talks(install: Installation) -> TextSet:
    with LazarusMap(install) as lazarus:
        templates = Templates(lazarus)
        scripts = {
            stem: script
            for stem, script in _scripts(lazarus, _TALKS)
            if has_talk(script)
        }
        screen = {
            name: templates.get(name).get("common:screen_name", "").strip()
            for name in templates.numbers
        }

    def person(name: str) -> str:
        name = name.casefold().removesuffix(_PERSON)
        return screen.get(name + _PERSON) or screen.get(name) or name.title()

    def thing(template: str) -> str:
        return screen.get(template.casefold()) or template

    stems = [stem.removeprefix("conversation_") for stem in scripts]
    found = dict(enumerate(scripts.values()))
    return talks(
        {number: person(stem) for number, stem in enumerate(stems)},
        lambda number: read_talk(found[number], TalkWords(person, thing)),
        dict(enumerate(stems)),
    )


def _open_scripts(install: Installation, own: bool) -> TextSet:
    """Lazarus's scripts if *own*, else Dungeon Siege's."""
    with LazarusMap(install) as lazarus:
        scripts = {
            number: (stem, script)
            for number, (stem, script) in enumerate(_scripts(lazarus, ""))
            if lazarus.is_own(f"{stem}.skrit") is own
        }
    return talks(
        {n: stem.rpartition("/")[2] for n, (stem, _) in scripts.items()},
        lambda number: script_text(
            scripts[number][1].replace("\r\n", "\n").replace("\t", "    "),
            file=f"{scripts[number][0]}.skrit",
        ),
        {n: stem.rpartition("/")[0] for n, (stem, _) in scripts.items()},
    )


def list_texts(flavor: Flavor, config: dict) -> list[TextSetInfo]:
    install = configured_install("u5laz", flavor_config(flavor, config))
    path = install.resources.get("map") if install else None
    if install is None or path is None:
        return []
    logic = install.resources.get("lazarus_logic", path)
    game = install.resources.get("logic", path)
    return [
        text_set(
            "books", "books", "Books and signs", logic, partial(_open_books, install)
        ),
        text_set(
            "text",
            "objects",
            "Names of things",
            logic,
            partial(_open_names, install, own=True),
            noun="name",
        ),
        text_set(
            "text",
            "dungeon-siege",
            _GAMES,
            game,
            partial(_open_names, install, own=False),
            noun="name",
        ),
        text_set(
            "conversations",
            "people",
            "Conversations",
            logic,
            partial(_open_talks, install),
        ),
        text_set(
            "scripts",
            "skrit",
            "Skrit",
            logic,
            partial(_open_scripts, install, own=True),
        ),
        text_set(
            "scripts",
            "dungeon-siege",
            _GAMES,
            game,
            partial(_open_scripts, install, own=False),
        ),
    ]
