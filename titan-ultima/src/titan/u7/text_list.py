"""What is written in an Ultima VII flavor (``titan._meta.list_texts`` provider).

Books and signs are in the usecode (:mod:`titan.u7.books`), and so are the conversations
(:mod:`titan.u7.talk`); the names of things and the messages are in ``TEXT.FLX``, or in a mod's
``textmsg.txt``.

Exult puts a mod's functions over the game's one by one, so it still has those the mod leaves as
they are. A mod may tell a story of its own, with none of the people they are for, so what it
changes or adds comes first, and what is still the game's is in a set of its own, ``unchanged``.
"""

from __future__ import annotations

__all__ = ["list_texts"]

from functools import cached_property, partial
from pathlib import Path
from typing import Callable, Collection, Iterable, Mapping, Optional, Sequence

from titan._archive_list import files
from titan._meta import Flavor, TextSetInfo
from titan._text_list import pages, script_text, strings, talks, text_set, written
from titan.archives import open_archive
from titan.errors import InvalidDataError, TitanError
from titan.texts import Text, TextSet
from titan.u7 import install
from titan.u7.books import BookKind, Reading, read_books, text_there
from titan.u7.flag_uses import find_flag_uses
from titan.u7.function_names import (
    FunctionNames,
    flavor_usecode,
    function_shape,
    is_over_the_game,
    mod_functions,
    nameless,
)
from titan.u7.map_list import GAME_TITLES
from titan.u7.names import format_u7_name
from titan.u7.people_list import name_finder
from titan.u7.placed_list import World, flavor_world
from titan.u7.story_list import flag_names
from titan.u7.talk import PORTRAIT_NAMES, TalkReader, TalkWords
from titan.u7.text_names import load_u7_text_names
from titan.u7.usecode import load_u7_intrinsic_names
from titan.u7.usecode_analysis import U7UsecodeWorld
from titan.u7.usecode_run import UsecodeRunner

_KINDS: Mapping[str, tuple[str, str, tuple[str, ...]]] = {
    "books": ("Books", "book", ("book",)),
    "scrolls": ("Scrolls", "scroll", ("scroll",)),
    "signs": ("Signs", "sign", ("sign",)),
    "plaques": ("Plaques", "plaque", ("plaque",)),
    "graves": ("Gravestones", "gravestone", ("tomb", "grave")),
}
"""Key -> title, what one is called, and what the names of its shapes have in them."""
_NAMES: Mapping[str, tuple[str, str, str]] = {
    "objects": ("Names of things", "name", "shapes"),
    "variants": ("Names of a thing's variants", "name", "misc"),
    "messages": ("Messages", "message", "messages"),
}


def _kind(name: str) -> str:
    """The key of the set for books of shapes called *name*."""
    low = name.casefold()
    return next(
        (key for key, (_, _, words) in _KINDS.items() if any(w in low for w in words)),
        "books",
    )


def _portrait_names(world: World) -> dict[int, str]:
    """Whose the portraits are: the game's own, not those a mod has pictures of its own for."""
    if world.params.custom_game:
        return {}
    others: set[int] = set()
    for path in files(world.patch, "FACES.VGA"):
        try:
            with open_archive(path) as archive:
                others.update(entry.index for entry in archive.entries)
        except (InvalidDataError, OSError):
            return {}  # what people say can still be read
    names = PORTRAIT_NAMES.get(world.params.game, {})
    return {number: name for number, name in names.items() if number not in others}


class _Scripts:
    """The usecode of a flavor. Reading it takes a moment, so what has read it once is kept as
    long as its sets are."""

    def __init__(self, world: World) -> None:
        self.world = world

    @cached_property
    def usecode(self) -> U7UsecodeWorld:
        return flavor_usecode(self.world)

    @cached_property
    def by_mod(self) -> frozenset[int]:
        """The functions that are the mod's, not the game's as they were."""
        return mod_functions(self.world)

    @cached_property
    def books(self) -> Mapping[str, list[BookKind]]:
        found: dict[str, list[BookKind]] = {}
        names = name_finder(self.world)
        for kind in read_books(self.usecode, self.world.params.game, names):
            found.setdefault(_kind(kind.name), []).append(kind)
        return found

    @cached_property
    def new_books(self) -> Mapping[str, Collection[Reading]]:
        """Those of :attr:`books` that the mod has written, without the kinds it has none of.
        One function has all plaques, so a mod with one more has a copy of the game's too:
        they aren't among these."""
        runner = UsecodeRunner(self.usecode, self.world.params.game)
        if not any(map(runner.shows, self.by_mod)):
            return {}
        game = UsecodeRunner(
            flavor_usecode(self.world, patched=False), self.world.params.game
        )
        found = {
            key: {
                reading
                for kind in kinds
                for reading in kind.texts.values()
                if reading.function in self.by_mod
                and reading.text != text_there(game, reading)
            }
            for key, kinds in self.books.items()
        }
        return {key: new for key, new in found.items() if new}

    @cached_property
    def names(self) -> FunctionNames:
        return FunctionNames(self.world, self.usecode)

    def labels(self, functions: Iterable[int]) -> tuple[dict[int, str], dict[int, str]]:
        """What to call *functions*, and notes for those that are nobody's own."""
        _, callers = find_flag_uses(self.usecode)
        names, notes = {}, {}
        for number in functions:
            names[number], callers_names = self.names.label(number, callers)
            if callers_names:
                notes[number] = f"called by {callers_names}"
            elif number not in self.names.people and function_shape(number) >= 0:
                notes[number] = "for all that look like it"
        return names, notes

    @cached_property
    def talk_reader(self) -> TalkReader:
        names = self.names
        uses, _ = find_flag_uses(self.usecode)
        flags = {
            number: name.symbol.replace("_", " ").lower()
            for number, name in flag_names(self.world, uses).items()
            if name.symbol
        }
        return TalkReader(
            self.usecode,
            self.world.params.game,
            TalkWords(
                people=names.by_number
                | {n: names.people[f] for f, n in names.numbers.items()},
                owners=names.numbers,
                shape=name_finder(self.world),
                flags=flags,
                function=lambda n: names.of(n) or names.own.get(n) or nameless(n),
                portraits=_portrait_names(self.world),
            ),
        )

    @cached_property
    def talk_functions(self) -> Sequence[int]:
        return self.talk_reader.talks()

    def talks(self, by_mod: Optional[bool] = None) -> TextSet:
        """The conversations: all, or only those that are the mod's or, if *by_mod* is false,
        only those that are still the game's."""
        functions = self._whose(self.talk_functions, by_mod)
        return talks(*self._read(functions, self.talk_reader.read))

    def scripts(self, by_mod: Optional[bool] = None) -> TextSet:
        """The functions, all or as :meth:`talks`."""
        path = install.resolve_ucxt_intrinsics_data(self.world.params.game)
        engine = load_u7_intrinsic_names(path) if path else None

        def read(number: int) -> Text:
            found = self.usecode.definitions[number]
            code = found.disassemble(annotate=True, intrinsic_names=engine)
            return script_text(
                code.partition("\n")[
                    2
                ],  # without the heading, which has the file's path
                function=f"{number:04X}",
                values=found.record.num_args,
                variables=found.record.num_locals,
                changed="by the mod" if number in self.by_mod else None,
            )

        functions = self._whose(sorted(self.usecode.definitions), by_mod)
        return talks(*self._read(functions, read))

    def _whose(self, functions: Iterable[int], by_mod: Optional[bool]) -> list[int]:
        return [n for n in functions if by_mod is None or (n in self.by_mod) == by_mod]

    def _read(
        self, functions: Iterable[int], read: Callable[[int], Text]
    ) -> tuple[dict[int, str], Callable[[int], Text], dict[int, str]]:
        names, notes = self.labels(functions)
        return names, read, notes


def _open_books(
    scripts: _Scripts, keys: Sequence[str], by_mod: Optional[bool] = None
) -> TextSet:
    """The books of the sets *keys*, all or as :meth:`_Scripts.talks`. If they are several,
    each says what it is."""
    texts, notes = {}, {}
    for key in keys:
        new = scripts.new_books.get(key, ()) if by_mod is not None else ()
        for kind in scripts.books.get(key, ()):
            for number, reading in kind.texts.items():
                if by_mod is not None and (reading in new) != by_mod:
                    continue
                while number in texts:
                    number += 10_000
                texts[number] = pages(
                    reading.text,
                    "*",
                    quality=reading.quality,
                    shape=", ".join(map(str, kind.shapes)) or None,
                    function=f"{reading.function:04X}",
                )
                if len(keys) > 1:
                    notes[number] = _KINDS[key][1]
    return written(texts, notes=notes)


def _open_names(world: World, bank: str) -> TextSet:
    names = load_u7_text_names(
        world.static,
        patch_dirs=[world.patch] if world.patch else [],
        exult_flx_path=world.params.exult_flx_path,
        game=world.params.game,
    )
    found: Sequence[str] = getattr(names.banks, bank) if names.banks else ()
    if bank == "messages":
        return strings(enumerate(found))
    shown = {number: format_u7_name(raw, bare=True) for number, raw in enumerate(found)}
    return strings(
        shown, {n: raw for n, raw in enumerate(found) if shown[n] != raw.strip()}
    )


def _file(world: World, *names: str) -> tuple[Optional[Path], str]:
    """The file the game reads, and whose it is if it isn't the game's."""
    for name in names:
        for path in files(world.patch, name):
            return path, "Changed by the mod"
    return next(
        (path for name in names for path in files(world.static, name)), None
    ), ""


_LEFT = "Not changed by the mod, which may not use them"


def _of_scripts(
    flavor: Flavor, world: World, usecode: Path, note: str
) -> Iterable[TextSetInfo]:
    """What is in the scripts, *usecode*: books, conversations and the scripts themselves. Of a
    mod, first what is its own, then what is still the game's."""
    scripts = _Scripts(world)
    apart = is_over_the_game(flavor, world)
    game = files(world.static, "USECODE")
    # Serpent Isle's gravestones are plaques.
    kinds = [key for key in _KINDS if key != "graves" or flavor.game_id != "u7si"]

    def left(subject: str, load: Callable[[], TextSet], noun: str = "") -> TextSetInfo:
        title = f"From {GAME_TITLES[flavor.game_id]}"
        return text_set(subject, "unchanged", title, game[0], load, _LEFT, noun=noun)

    # A mod has a set only of what it has written, so that takes a look into its scripts now.
    own: list[str] = []
    if apart:
        try:
            own = [key for key in kinds if key in scripts.new_books]
        except (TitanError, OSError):
            apart = False  # to open a set says what is wrong
    path, about = (game[0], _LEFT) if apart and not own else (usecode, note)
    for key in own or kinds:
        title, noun, _ = _KINDS[key]
        load = partial(_open_books, scripts, [key], True if own else None)
        yield text_set("books", key, title, path, load, about, noun=noun)
    if own:
        yield left("books", partial(_open_books, scripts, kinds, False), "text")
    for subject, key, title, read in (
        ("conversations", "people", "Conversations", scripts.talks),
        ("scripts", "usecode", "Usecode", scripts.scripts),
    ):
        mine = True if apart else None
        yield text_set(subject, key, title, usecode, partial(read, mine), note)
        if apart:
            yield left(subject, partial(read, False))


def list_texts(flavor: Flavor, config: dict) -> list[TextSetInfo]:
    world = flavor_world(flavor, config)
    if world is None:
        return []
    found: list[TextSetInfo] = []
    usecode, note = _file(world, "USECODE")
    if usecode is not None:
        found += _of_scripts(flavor, world, usecode, note)
    text, note = _file(world, "textmsg.txt", "TEXT.FLX")
    if text is not None:
        for key, (title, noun, bank) in _NAMES.items():
            found.append(
                text_set(
                    "text",
                    key,
                    title,
                    text,
                    partial(_open_names, world, bank),
                    note,
                    noun=noun,
                )
            )
    return found
