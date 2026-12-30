"""What is in an Exult save, and Ultima VII's story flags (``titan._meta.list_placed``
provider).

A save has the day in ``gamewin.dat``, when it was written in ``saveinfo.dat``, a small picture
of the game in ``scrnshot.shp``, and newer ones the player's notebook. The global flags are in
its ``flaginit``, or in the ``INITGAME.DAT`` a new game starts from; what they are for is in
the usecode (:mod:`titan.u7.flag_uses`).

Exult still has the functions a mod leaves as they are, and their flags with them, so a mod's own
flags come first (:class:`ModFlags`).
"""

from __future__ import annotations

__all__ = ["flag_names", "list_story"]

import re
from dataclasses import replace
from functools import cached_property
from pathlib import Path
from typing import Collection, Iterable, Iterator, Mapping, Optional, Sequence

from titan._archive_list import files
from titan._meta import Flavor, PlacedSetInfo, list_pictures, list_texts
from titan._picture_list import joined, shape_parts
from titan._placed_list import (
    SaveState,
    Uses,
    flag,
    flag_set,
    named_by,
    quoted,
    save_sets,
    titled,
    words,
)
from titan.errors import InvalidDataError
from titan.pictures import PictureSet
from titan.placed import FlagTalk, Reaction, StoryStage, Thing
from titan.u7.flag_edit import flag_writer
from titan.u7.flag_talk import flag_reactions, job_of
from titan.u7.flag_uses import (
    FlagName,
    FlagUse,
    find_flag_uses,
    flag_towns,
    read_flag_names,
    read_flag_notes,
    read_story_stages,
)
from titan.u7.function_names import (
    FunctionNames,
    flavor_usecode,
    is_over_the_game,
    mod_functions,
    nameless,
)
from titan.u7.map_list import GAME_TITLES
from titan.u7.placed_list import World, flavor_world
from titan.u7.save import (
    U7GameState,
    U7GlobalFlags,
    U7Identity,
    U7Keyring,
    U7Save,
    U7SaveInfo,
)
from titan.u7.shape import U7Shape
from titan.u7.shape_browser import load_palette
from titan.u7.usecode_analysis import U7UsecodeWorld

_AVATAR = 0
_EXPANSIONS = {"FORGE": "Forge of Virtue", "SILVER SEED": "Silver Seed"}
"""What ``identity`` says of a game with an expansion."""
_NOTE = re.compile(r"<note>(.*?)</note>", re.DOTALL)


def _person_name(name: str) -> str:
    """How to write somebody's name: some have a line where others have a space."""
    return name.replace("_", " ")


_SPOKEN_OF = frozenset({"Christopher", "Mom"})
"""People that flags are called after, though one never meets them."""


def _flag_title(known: FlagName, people: Collection[str], towns: Iterable[str]) -> str:
    """What to call a flag: ``"Unlocked Christopher's Chest"``. Its symbol has no
    apostrophes, so they are put back in what *people* have and in the names of *towns*."""
    said = titled(known.name or known.symbol)
    people = {*people, *_SPOKEN_OF}
    for town in towns:
        said = said.replace(town.replace("'", ""), town)
    return " ".join(
        f"{word[:-1]}'s"
        if word.endswith("s") and word[:-1] in people and word not in people
        else word
        for word in said.split(" ")
    )


class _People:
    """Whose each flag is, and whose each conversation."""

    def __init__(
        self,
        functions: FunctionNames,
        callers: Mapping[int, frozenset[int]],
        faces: Collection[int],
    ) -> None:
        self.functions, self.callers, self.faces = functions, callers, faces

    def of(self, function: int) -> list[int]:
        """The functions of the people *function* belongs to, or who call it."""
        owners = self.functions.owners(function, self.callers)
        return [owner for owner in owners if owner in self.functions.people]

    def owner(self, uses: Sequence[FlagUse], name: str) -> Optional[int]:
        """The function of the person a flag called *name* is about: who sets it or, if no
        person does, who checks it. ``None`` when that could be several, unless the name says
        which."""
        for sets in (True, False):
            found = dict.fromkeys(
                owner
                for use in uses
                if use.sets == sets
                for owner in self.of(use.function)
            )
            named = [
                owner
                for owner in found
                if self.name(owner).casefold() in name.casefold()
            ]
            for only in (named, list(found)):
                if len(only) == 1:
                    return only[0]
            if found:
                return None
        return None

    def name(self, function: int) -> str:
        return _person_name(self.functions.people[function])

    def portrait(self, function: Optional[int]) -> Optional[tuple[int, int]]:
        face = self.functions.faces.get(function) if function is not None else None
        return (face, 0) if face in self.faces else None


class _Story:
    def __init__(
        self,
        flavor: Flavor,
        config: dict,
        world: World,
        save: Optional[Path],
        names: bool,
    ) -> None:
        self.flavor, self.config = flavor, config
        self.world, self.save, self.named = world, save, names

    @cached_property
    def usecode(self) -> U7UsecodeWorld:
        return flavor_usecode(self.world)

    @cached_property
    def uses(self) -> tuple[list[FlagUse], Mapping[int, frozenset[int]]]:
        """Every use of a flag, and for each function those that call it."""
        return find_flag_uses(self.usecode)

    @cached_property
    def mod(self) -> Optional[ModFlags]:
        """Of a mod with scripts of its own, which flags are whose."""
        if not self.named or not files(self.world.patch, "USECODE"):
            return None
        return ModFlags(self.world, self.uses[0])

    @cached_property
    def own(self) -> Collection[int]:
        """The flags to have before the others: a mod's own."""
        if self.mod is None or not is_over_the_game(self.flavor, self.world):
            return ()
        return self.mod.own

    def _faces(self) -> set[int]:
        """The numbers of the portraits there are."""
        for info in list_pictures(self.flavor, self.config, subject="sprites"):
            if info.key == "portraits":
                return {picture.index for picture in info.open().pictures}
        return set()

    def _game_towns(self) -> tuple[str, ...]:
        return flag_towns(self.world.params.game) if self.named else ()

    @property
    def _left(self) -> str:
        return f"From {GAME_TITLES[self.flavor.game_id]}"

    def towns(self) -> tuple[str, ...]:
        """The towns the flags belong to; a mod's own flags belong to the mod."""
        if not self.own:
            return self._game_towns()
        assert self.mod is not None
        others = (self._left,) if self.mod.other_story else self._game_towns()
        return (self.flavor.title, *others)

    def _town(self, number: int, known: FlagName) -> str:
        """Which of :meth:`towns` the flag *number* belongs to. One of the game's that a mod
        with the same story uses too stays where it is in the game."""
        if not self.own:
            return known.town
        assert self.mod is not None
        if self.mod.other_story:
            return self._left if number in self.mod.left else self.flavor.title
        return known.town or (self.flavor.title if number in self.own else "")

    def stages(self) -> Sequence[StoryStage]:
        """How far the story can be. Of a mod, only while its story is the game's."""
        if self.mod is not None:
            return self.mod.stages
        return read_story_stages(self.world.params.game) if self.named else ()

    def talk(self) -> FlagTalk:
        """What people say with each flag off and on."""
        functions = FunctionNames(self.world, self.usecode)
        people = _People(functions, self.uses[1], self._faces())
        names = self._names()

        def flag_name(number: int) -> str:
            known = names.get(number, FlagName())
            title = _flag_title(known, functions.everyone, self._game_towns())
            return title or f"Flag {number}"

        found: dict[int, list[Reaction]] = {}
        jobs: dict[str, str] = {}
        for info in list_texts(self.flavor, self.config, subject="conversations"):
            texts = info.open()
            for entry in texts.entries:
                text = texts.read(entry.index)
                own = people.of(entry.index)
                who = entry.name
                if len(own) == 1:
                    who = people.name(own[0])
                    if own[0] == entry.index:
                        jobs[who] = job_of(text)
                elif who == nameless(entry.index) and entry.note:
                    who = entry.note.removeprefix("called by ")
                for number, reaction in flag_reactions(
                    who,
                    entry.index,
                    text,
                    flag_name,
                    people.portrait(own[0]) if len(own) == 1 else None,
                ):
                    found.setdefault(number, []).append(reaction)
        return FlagTalk(
            {number: tuple(reactions) for number, reactions in found.items()},
            {who: job for who, job in jobs.items() if job},
        )

    def _names(self) -> Mapping[int, FlagName]:
        return flag_names(self.world, self.uses[0], self.named, self.mod)

    def flags(self) -> Iterator[tuple[int, Thing]]:
        """Each flag the scripts use or that is set, a mod's own first."""
        path = self.save or self.world.start
        assert path is not None
        stored = U7Save.from_file(str(path)).get_data("flaginit")
        if stored is None:
            raise InvalidDataError(f"{path}: there are no flags in it")
        now = U7GlobalFlags.from_bytes(stored)
        found, callers = self.uses
        functions = FunctionNames(self.world, self.usecode)
        people = _People(functions, callers, self._faces())
        by_mod = self.mod.functions if self.mod and self.own else frozenset()
        used_by: dict[int, list[FlagUse]] = {}
        labels: dict[int, tuple[str, str]] = {}
        uses = Uses()
        for used in sorted(found, key=lambda use: use.function not in by_mod):
            if used.function not in labels:
                labels[used.function] = functions.label(used.function, callers)
            name, called_by = labels[used.function]
            used_by.setdefault(used.flag, []).append(used)
            does = {None: "sets it", 0: "turns it off", 1: "turns it on"}
            uses.add(
                used.flag,
                used.function,
                name,
                does.get(used.value, f"sets it to {used.value}") if used.sets else "",
                "" if used.sets else "checks it",
                when_told=used.when_told,
                says=quoted(used.says),
                called_by=called_by,
                function=""
                if name == nameless(used.function)
                else f"{used.function:04X}",
            )
        names = self._names()
        first = self.towns()[0] if self.own else None
        numbers = sorted({*uses, *now.set_flags})
        towns = {n: self._town(n, names.get(n, FlagName())) for n in numbers}
        for number in sorted(numbers, key=lambda n: (towns[n] != first, n)):
            known = names.get(number, FlagName())
            called = _flag_title(known, functions.everyone, self._game_towns())
            using, there = used_by.get(number, []), uses.of(number)
            if self.mod and self.mod.other_story:
                # It is about what the mod does with it, not what is left of the game.
                using = [use for use in using if use.function in by_mod] or using
                mine = [thing for thing in there if thing.kind in by_mod]
                called = called or named_by(mine)
            owner = people.owner(using, called)
            yield (
                number,
                flag(
                    number,
                    now.get(number) if number < now.count else 0,
                    there,
                    called,
                    people.portrait(owner),
                    town=towns[number],
                    person=people.name(owner) if owner is not None else None,
                    symbol=known.symbol,
                    notebook=known.note,
                    about=known.about,
                ),
            )

    def state(self, path: Path) -> SaveState:
        """What the save at *path* says."""
        save = U7Save.from_file(str(path))
        read = save.get_data
        game = U7GameState.from_bytes(read("gamewin.dat") or b"")
        day = f"day {game.clock_day}, {game.clock_hour:02}:{game.clock_minute:02}"
        stored = read("saveinfo.dat")
        info = U7SaveInfo.from_bytes(stored) if stored else None
        identity = read("identity")
        which = U7Identity.from_bytes(identity).game if identity else ""
        version = (read("exult.ver") or b"").decode("latin-1").split("\n")[0]
        return SaveState(
            words(
                game_time=day,
                saved=f"{info.real_year}-{info.real_month:02}-{info.real_day:02} "
                f"{info.real_hour:02}:{info.real_minute:02}"
                if info and info.real_year
                else None,
                times_saved=info.save_count if info else None,
                expansion=_EXPANSIONS.get(which.upper()),
                exult=version.replace("Exult version", "").strip(),
                armageddon=game.armageddon,
                in_combat=game.combat,
            ),
            day,
            [
                *_notebook(read("notebook.xml") or b""),
                *_keys(read("keyring.dat") or b""),
            ],
            self._screen(read("scrnshot.shp") or b""),
        )

    def _screen(self, shape: bytes) -> Optional[PictureSet]:
        if not shape:
            return None
        palette, _ = load_palette(self.world.target)
        return joined(shape_parts(U7Shape.from_data(shape), palette, lambda _n: ""))


class ModFlags:
    """Which flags are whose in a mod with functions of its own, whose *uses* of flags are those
    of all functions it has: its own, and the game's that it leaves as they are."""

    def __init__(self, world: World, uses: Iterable[FlagUse]) -> None:
        self.functions = mod_functions(world)
        """Those that are the mod's."""
        game, _ = find_flag_uses(flavor_usecode(world, patched=False))
        in_game = {(use.flag, use.function) for use in game}
        own, left, same, own_same = set(), set(), set(), set()
        for use in uses:
            mine = use.function in self.functions
            (own if mine else left).add(use.flag)
            if (use.flag, use.function) in in_game:
                same.add(use.flag)
                if mine:
                    own_same.add(use.flag)
        self.own = frozenset(own)
        """The flags its own functions use."""
        self.left = frozenset(left - own)
        """Those that only functions of the game use."""
        self.stages = tuple(
            stage
            for known in read_story_stages(world.params.game)
            if (stage := _in_a_mod(known, own | left, same)) is not None
        )
        """The stages of the game's story it has too."""
        self.other_story = not self.stages
        """Whether it tells another story than the game."""
        self.as_in_game = frozenset(
            (same - own) | own_same if self.other_story else same
        )
        """The flags that mean what they mean in the game: the same function has them there. In
        another story, one the mod uses is only that if a function of the mod does."""


def _in_a_mod(
    stage: StoryStage, used: Collection[int], same: Collection[int]
) -> Optional[StoryStage]:
    """*stage* in a mod whose scripts have the flags *used*, *same* of them as the game does.
    A few it no longer has are left out, as a fix may do without them. None if it has one for
    something else, or lacks more than one in twenty: then it tells another story."""
    lacks = stage.flags.keys() - used
    if len(lacks) * 20 > len(stage.flags) or stage.flags.keys() - lacks - same:
        return None
    return replace(
        stage,
        flags={n: on for n, on in stage.flags.items() if n not in lacks},
        left_off={n: why for n, why in stage.left_off.items() if n in used},
    )


def flag_names(
    world: World,
    uses: Iterable[FlagUse],
    exults: bool = True,
    mod: Optional[ModFlags] = None,
) -> Mapping[int, FlagName]:
    """What a mod says of the flags, and if *exults*, what Exult and titan know of the game's.
    Those a mod uses for something else (:attr:`ModFlags.as_in_game`) are left out; *mod* is
    what is known of that already."""
    own = read_flag_names(*files(world.patch, "autonotes.txt"))
    exult = world.params.exult_flx_path
    if not exults:
        return own
    names = read_flag_notes(
        world.params.game, read_flag_names(Path(exult) if exult else None)
    )
    if files(world.patch, "USECODE"):
        kept = (mod or ModFlags(world, uses)).as_in_game
        names = {number: name for number, name in names.items() if number in kept}
    return {**names, **own}


def _notebook(text: bytes) -> Iterable[Thing]:
    """What the player wrote, or Exult for them, as one thing with each note in it."""
    notes = []
    for number, match in enumerate(_NOTE.finditer(text.decode("utf-8", "replace"))):
        said = {
            name: " ".join(value.split())
            for name, value in re.findall(r"<(\w+)>(.*?)</\1>", match[1], re.DOTALL)
        }
        if not said.get("text"):
            continue
        when = said.get("time", "").split(":")
        flag_number = said.get("gflag", "")
        notes.append(
            Thing(
                number,
                _plain(said["text"]),
                role="text",
                details=words(flag=int(flag_number) if flag_number.isdigit() else None),
                when="day {}, {:0>2}:{:0>2}".format(*when) if len(when) == 3 else "",
            )
        )
    if notes:
        yield Thing(0, "Notebook", role="text", contents=tuple(notes))


def _plain(text: str) -> str:
    for escaped, char in (
        ("&lt;", "<"),
        ("&gt;", ">"),
        ("&quot;", '"'),
        ("&apos;", "'"),
    ):
        text = text.replace(escaped, char)
    return text.replace("&amp;", "&")


def _keys(stored: bytes) -> Iterable[Thing]:
    keys = U7Keyring.from_bytes(stored).unique_keys
    if keys:
        yield Thing(
            0,
            "Key ring",
            role="text",
            contents=tuple(Thing(key, f"Key {key}", role="text") for key in keys),
        )


def list_story(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """The flavor's saves, and the global flags."""
    world = flavor_world(flavor, config)
    if world is None:
        return []
    # A game made with Exult has its own story: Exult's names are of Ultima VII's flags.
    story = _Story(flavor, config, world, save, flavor.kind != "exult-game")
    found = save_sets(
        flavor,
        config,
        save,
        story.state,
        avatar=_AVATAR,
        pictures="objects",
        portraits="portraits",
    )
    path = save or world.start
    if path is not None and files(world.patch or world.static, "USECODE") + files(
        world.static, "USECODE"
    ):
        found.append(
            flag_set(
                path,
                story.flags,
                f"Save {save.name}" if save else "",
                portraits="portraits",
                towns=story.towns,
                talk=story.talk,
                stages=story.stages,
                writer=flag_writer(save) if save and save.is_file() else None,
            )
        )
    return found
