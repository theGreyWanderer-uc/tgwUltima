"""What is written in an Ultima IX install (``titan._meta.list_texts`` provider).

What people say is in ``static/text.flx`` in the order the game's makers wrote it down, and
``static/text.dat`` tells who says it. What leads to what isn't in any file: that is a part of
the game's program.
"""

from __future__ import annotations

__all__ = ["list_texts"]

import re
from functools import partial
from pathlib import Path
from typing import Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, TextSetInfo
from titan._text_list import pages, strings, talks, text_set, written
from titan.texts import Line, Text, TextSet
from titan.u9.activity import U9Activities
from titan.u9.books import U9Book, U9Books
from titan.u9.map_list import list_maps
from titan.u9.npc import U9Npcs
from titan.u9.story_list import trigger_owners
from titan.u9.text import U9TextArchive, U9TextBlock
from titan.u9.text_keys import UI_SPEAKER, U9TextKeyTable, reconstruct_keys
from titan.u9.trigger_listing import TriggerWords, trigger_text, what_it_does
from titan.u9.triggers import U9Triggers
from titan.u9.typename import U9TypeNames

_PROSE = re.compile(rb"[\x20-\x7e\r\n\t]{40,}")
"""What can be read in a file that isn't text."""
_WORDS = re.compile(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[A-Z])(?=[A-Z][a-z])")
"""Where the words of a name begin that is written as one."""


def _book(book: U9Book) -> Text:
    if book.is_embedded_document:
        found = b"\n".join(_PROSE.findall(book.body)).decode("ascii")
        return pages(found.replace("\r", "\n"))
    parts = [pages(part.replace("\r\n", "\n")).lines for part in book.pages]
    return Text(tuple(part for part in parts if part))


def _open_books(path: Path) -> TextSet:
    texts, names, notes = {}, {}, {}
    for book in U9Books.from_file(path).books():
        texts[book.book_id] = _book(book)
        names[book.book_id] = book.name
        if book.is_embedded_document:
            notes[book.book_id] = (
                "The makers put a Word document in the game by mistake"
            )
    return written(texts, names, notes)


def _open_messages(path: Path) -> TextSet:
    archive = U9TextArchive.from_file(path)
    return strings({entry.index: entry.text for entry in archive.entries()})


def _open_names(path: Path) -> TextSet:
    return strings(
        {entry.type_id: entry.name or "" for entry in U9TypeNames.from_file(path)}
    )


def _name(name: str) -> str:
    """``LordBritish`` as one writes it."""
    return _WORDS.sub(" ", name)


def _open_talks(path: Path, keys: Optional[Path], people: Optional[Path]) -> TextSet:
    text = U9TextArchive.from_file(path)
    blocks = {n: block for n, block in enumerate(text.blocks()) if block.lines}
    who: dict[int, str] = {}
    if keys is not None:
        table = U9TextKeyTable.from_file(keys)
        names = [npc.name for npc in U9Npcs.from_file(people)] if people else []
        found = reconstruct_keys(
            table, text, npc_names=[*filter(None, names)] if names else None
        )
        for item in table.items:
            key = found.get((item.bucket, item.position))
            if key is not None and key.speaker:
                journal = key.speaker == UI_SPEAKER
                who[item.text_index] = "Journal" if journal else _name(key.speaker)

    def town(block: U9TextBlock) -> str:
        return _name(block.source_path.split("\\")[-2])

    def read(number: int) -> Text:
        block = blocks[number]
        lines = (
            Line(line.text.strip(), "said", who=who.get(line.index, ""))
            for line in block.lines
            if line.text.strip()
        )
        return Text(
            (tuple(lines),), {"in": town(block), "order": "as the game stores them"}
        )

    return talks(
        {n: _name(block.name) for n, block in blocks.items()},
        read,
        {n: town(block) for n, block in blocks.items()},
    )


def _open_triggers(flavor: Flavor, config: dict, path: Path) -> TextSet:
    install = install_of(flavor, config)
    assert install is not None
    static, runtime = child(install.root, "static"), child(install.root, "runtime")
    assert static is not None
    maps = {int(info.key.partition(":")[2]): info for info in list_maps(flavor, config)}
    owners = trigger_owners(static, runtime, maps)
    kinds = next(map(U9TypeNames.from_file, files(static, "typename.flx")), None)
    people = next(map(U9Npcs.from_file, files(runtime, "NPC.FLX")), None)
    days = next(map(U9Activities.from_file, files(static, "activity.flx")), None)
    names = {npc.index: npc.name for npc in people or ()}

    def activity(person: int, number: int) -> str:
        found = days.activity(person) if days and person < days.num_entries else None
        title = (
            next((r.name for r in found.records if r.ordinal == number), "")
            if found
            else ""
        )
        name = _name(names.get(person, ""))
        return f"{title or f'activity {number}'} of {name}" if name else ""

    words = TriggerWords(
        lambda number: (kinds and kinds.name_for(number)) or "",
        lambda number: maps[number].title if number in maps else "",
        activity,
    )
    found = {t.trigger_id: t for t in U9Triggers.from_file(path).triggers()}
    found = {number: trigger for number, trigger in found.items() if trigger.records}

    def read(number: int) -> Text:
        by: dict[str, dict[str, None]] = {}
        for _, name, _, info in owners.get(number, ()):
            by.setdefault(name or "something unseen", {})[
                info.title if info else ""
            ] = None
        shown = (
            f"{name} ({', '.join(filter(None, titles))})" for name, titles in by.items()
        )
        return trigger_text(found[number], words, run_by="; ".join(shown))

    return talks(
        {n: next((o[1] for o in owners.get(n, ()) if o[1]), "") for n in found},
        read,
        {number: what_it_does(trigger) for number, trigger in found.items()},
        "Trigger",
    )


def list_texts(flavor: Flavor, config: dict) -> list[TextSetInfo]:
    install = install_of(flavor, config)
    static = child(install.root, "static") if install else None
    runtime = child(install.root, "runtime") if install else None
    found = []
    by_language = {
        path.stem.upper().removeprefix("BOOKS-"): path
        for path in files(static, "BOOKS-*.FLX")
    }
    for language in sorted(by_language, key=lambda name: (name != "EN", name)):
        path, english = by_language[language], language == "EN"
        found.append(
            text_set(
                "books",
                "books" if english else f"books-{language.lower()}",
                "Books and signs" if english else f"Books and signs, {language}",
                path,
                partial(_open_books, path),
            )
        )
    for path in files(static, "misctext.flx"):
        found.append(
            text_set(
                "text",
                "messages",
                "Messages",
                path,
                partial(_open_messages, path),
                noun="message",
            )
        )
    for path in files(static, "typename.flx"):
        found.append(
            text_set(
                "text",
                "objects",
                "Names of things",
                path,
                partial(_open_names, path),
                noun="name",
            )
        )
    keys, people = files(static, "text.dat"), files(runtime, "NPC.FLX")
    for path in files(static, "text.flx"):
        found.append(
            text_set(
                "conversations",
                "people",
                "Conversations",
                path,
                partial(
                    _open_talks, path, next(iter(keys), None), next(iter(people), None)
                ),
            )
        )
    for path in files(static, "triggers.flx"):
        found.append(
            text_set(
                "scripts",
                "triggers",
                "Triggers",
                path,
                partial(_open_triggers, flavor, config, path),
                noun="trigger",
            )
        )
    return found
