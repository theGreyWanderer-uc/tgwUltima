"""A flavor's usecode, and what to call its functions.

Functions have numbers and no names. Those of shapes have the shape's number, and each person
in a new game has the number of theirs, so both can be called after those; what is left is
known by who calls it.
"""

from __future__ import annotations

__all__ = [
    "FunctionNames",
    "flavor_usecode",
    "function_shape",
    "is_over_the_game",
    "mod_functions",
    "nameless",
]

from typing import Mapping

from titan._archive_list import files
from titan._meta import Flavor
from titan._picture_list import listed_names
from titan.u7.npc_browser import Source, load_session
from titan.u7.people_list import name_finder
from titan.u7.placed_list import World
from titan.u7.usecode import U7UsecodeFile
from titan.u7.usecode_analysis import U7UsecodeWorld

FIRST_FAR_SHAPE = 0x1000
"""The functions of shapes from 0x400 on start here."""
_FIRST_PERSON = 0x400
_CLASS = 4


def flavor_usecode(world: World, patched: bool = True) -> U7UsecodeWorld:
    """The game's functions, with those of a mod over them if it's to be *patched*."""
    found = U7UsecodeWorld()
    for folder, patch in (
        (world.static, False),
        (world.patch if patched else None, True),
    ):
        for path in files(folder, "USECODE"):
            stream = U7UsecodeFile.from_file(str(path))
            found.add_stream(stream, source=str(path), patch=patch)
    return found


def mod_functions(world: World) -> frozenset[int]:
    """The functions that are a mod's: its new ones, and those it has instead of the game's."""
    return frozenset(
        record.func_id
        for path in files(world.patch, "USECODE")
        for record in U7UsecodeFile.from_file(str(path)).functions
    )


def is_over_the_game(flavor: Flavor, world: World) -> bool:
    """Whether *flavor* is a mod with functions of its own over the game's. Exult still has
    those the mod leaves as they are, though a mod with a story of its own may use none."""
    static = flavor.install.resources.get("static") if flavor.install else None
    return (
        flavor.kind == "mod"
        and world.static == static  # not a STATIC of the mod's own
        and bool(files(world.static, "USECODE") and files(world.patch, "USECODE"))
    )


def function_shape(number: int) -> int:
    """The shape whose things run function *number* when they're used; -1 for others."""
    if number < _FIRST_PERSON:
        return number
    if number >= FIRST_FAR_SHAPE:
        return number - FIRST_FAR_SHAPE + _FIRST_PERSON
    return -1


def nameless(function: int) -> str:
    return f"Function {function:04X}"


class FunctionNames:
    """What the functions of *usecode*, which is *world*'s, are called."""

    def __init__(self, world: World, usecode: U7UsecodeWorld) -> None:
        self.own = {
            symbol.value: symbol.name
            for symbol in usecode.symbols
            if symbol.kind != _CLASS
        }
        """The names a mod made with Exult's compiler still has."""
        self.people: dict[int, str] = {}
        """Whose function it is."""
        self.numbers: dict[int, int] = {}
        """Which person that is, by number."""
        self.faces: dict[int, int] = {}
        """The number of that person's portrait."""
        self.everyone: frozenset[str] = frozenset()
        """The names of all people of a new game."""
        self.by_number: dict[int, str] = {}
        """The same, by the person's number, of those the game has a use for."""
        if world.start is not None:
            session = load_session(
                world.target,
                Source(world.start, "initial"),
                world.params.game,
                exult_flx=world.params.exult_flx_path,
            )
            npcs = session.npcs.npcs if session.npcs else []
            self.everyone = frozenset(npc.name for npc in npcs if npc.name)
            self.by_number = {
                n.npc_num: n.name for n in npcs if n.name and not n.unused
            }
            for npc in npcs:
                if npc.metadata is None:
                    continue
                number = npc.metadata.resolve_usecode(usecode.symbol_values)
                if number is not None and npc.name and not npc.unused:
                    if self.people.setdefault(number, npc.name) == npc.name:
                        self.numbers.setdefault(number, npc.npc_num)
                        self.faces.setdefault(number, npc.face_num)
        self._shape_name = name_finder(world)

    def of(self, number: int) -> str:
        """The person or the thing the function belongs to; ``""`` when it's nobody's."""
        if number in self.people:
            return self.people[number]
        if number < _FIRST_PERSON:
            return self._shape_name(number) or f"Shape {number}"
        if number >= FIRST_FAR_SHAPE and number not in self.own:
            return self._shape_name(function_shape(number))
        return ""

    def label(
        self, number: int, callers: Mapping[int, frozenset[int]]
    ) -> tuple[str, str]:
        """What to call a function, and who calls it if it's nobody's own."""
        name = self.of(number)
        if name:
            return name, ""
        name = self.own.get(number, "") or nameless(number)
        found = dict.fromkeys(map(self.of, self.owners(number, callers)))
        return name, listed_names(found, shown=4)

    def owners(self, number: int, callers: Mapping[int, frozenset[int]]) -> list[int]:
        """The functions of people and things that *number* belongs to: itself, or those that
        call it, perhaps through others that are nobody's."""
        if self.of(number):
            return [number]
        seen, near = {number}, [number]
        found: list[int] = []
        while near:
            calling = sorted({c for n in near for c in callers.get(n, ())} - seen)
            seen.update(calling)
            near = []
            for caller in calling:
                (found if self.of(caller) else near).append(caller)
        return found
