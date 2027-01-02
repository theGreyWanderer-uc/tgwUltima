"""What is in an Ultima VI save, and the game's story flags (``titan._meta.list_placed``
provider).

``OBJLIST`` has the day, the party and the flags. Nearly all of the story is in eight flags of
each of the 256 people (:mod:`titan.u6.flags`), which only the conversations set, and check but
for two (:mod:`titan.u6.flag_notes`): what each is for shows in who does so, and what is said
then. Two more are the game's own: whether the Avatar is on a sacred quest, and whether they
know Gargish. Martian Dreams and Savage Empire work the same way and use :func:`engine_story`
too; in the second, each person has sixteen flags.
"""

from __future__ import annotations

__all__ = ["EngineStory", "engine_story", "list_story", "read_scripts"]

from collections import Counter
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Callable, Iterator, Mapping, Optional, Sequence, Union

from titan._archive_list import files, install_of
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import SaveState, Uses, flag, flag_set, quoted, save_sets, words
from titan.archives import open_archive
from titan.placed import Thing
from titan.u6.actor import NUM_ACTORS, OFFSET_TALK_FLAGS
from titan.u6.converse import U6ConverseInstruction, U6ConverseTextRun, disassemble
from titan.u6.flag_edit import (
    KNOWS_GARGISH,
    ON_QUEST,
    flag_writer,
    switch_game_flag,
    switch_talk_flag,
)
from titan.u6.flag_notes import ABOUT_FLAGS, KNOWN_FLAGS, KNOWS_ABOUT, QUEST_ABOUT
from titan.u6.game_profile import U6_PROFILE, U6GameProfile
from titan.u6.gamestate import OFFSET_GARGISH_LANG, OFFSET_QUEST_FLAG, U6GameState
from titan.u6.object import U6WorldObjects
from titan.u6.picture_list import (
    avatar_and_strangers,
    portrait_numbers,
    speaker_names,
)

Script = Sequence[Union[U6ConverseInstruction, U6ConverseTextRun]]
_AVATAR = 1
_SPEAKER = 235
"""In a conversation, whoever it is with."""
_PER_TABLE = 8
_MET = 0
_SETF, _CLEARF, _DECL, _ASSIGN = 0xA4, 0xA5, 0xA6, 0xA8
_FLAG, _VAR = 0xAB, 0xB2
_KEYWORDS, _ENDANSWER = 0xEF, 0xEE
_ENDIF, _JUMP = 0xA2, 0xB0


@dataclass(frozen=True)
class EngineStory:
    """What differs between the games with this engine."""

    root: Path
    talk: Sequence[str]
    """The files with the conversations."""
    scripts: Callable[[], tuple[Mapping[int, str], Mapping[int, Script]]]
    """Reads what people are called, and the conversations, by who they are with. Several people
    can have the same one."""
    state: Callable[[bytes], SaveState]
    """What an ``OBJLIST`` says of the game."""
    talk_flags: tuple[int, ...] = (OFFSET_TALK_FLAGS,)
    """Where people's flags are in it: tables with eight for each person."""
    known: Mapping[tuple[int, int], str] = field(default_factory=dict)
    """Flags known by more than whose they are."""
    about: Mapping[tuple[int, int], str] = field(default_factory=dict)
    """What the game's program does with some flags, besides what people say."""
    variables: Mapping[int, tuple[str, int, str]] = field(default_factory=dict)
    """The game's own flags, by the numbers conversations have for them: what each is, where
    it is in ``OBJLIST``, and what the program does with it."""
    faces: Sequence[str] = ()
    """The files with a portrait of each person."""
    first_face: int = 0
    """Whose the first portrait is."""
    shared_faces: Callable[[bytes], Mapping[int, Optional[int]]] = lambda objlist: {}
    """Who has another's portrait, or none, by an ``OBJLIST``
    (:func:`titan.u6.picture_list.portrait_numbers`)."""
    profile: U6GameProfile = U6_PROFILE

    def objlist(self, save: Optional[Path]) -> bytes:
        if save is not None:
            return U6WorldObjects.from_savegame(save).objlist_tail
        return U6WorldObjects.from_directory(
            self.root, profile=self.profile
        ).objlist_tail

    def read_talk(self, save: Optional[Path]) -> Iterator[tuple[int, Thing]]:
        """Each flag of a person that a conversation or the program uses, or that is set."""
        there = self.objlist(save)
        names, scripts = self.scripts()
        each = _PER_TABLE * len(self.talk_flags)
        uses, _ = _uses_of(scripts, names, each)
        faces = portrait_numbers(
            files(self.root, *self.faces), self.first_face, self.shared_faces(there)
        )
        for number in range(NUM_ACTORS * each):
            person, bit = divmod(number, each)
            table = self.talk_flags[bit // _PER_TABLE]
            value = there[table + person] >> bit % _PER_TABLE & 1
            found = uses.of(number)
            about = self.about.get((person, bit))
            if not found and not value and not about:
                continue
            unnamed = "Avatar" if person == _AVATAR else f"Person {person}"
            name = names.get(person) or unnamed
            known = self.known.get((person, bit)) or (
                "met" if bit == _MET else f"flag {bit}"
            )
            face = (faces[person], 0) if person in faces else None
            yield (
                number,
                flag(
                    number,
                    value,
                    found,
                    f"{name}: {known}",
                    face,
                    person=name,
                    about=about,
                ),
            )

    def read_variables(self, save: Optional[Path]) -> Iterator[tuple[int, Thing]]:
        there = self.objlist(save)
        names, scripts = self.scripts()
        _, uses = _uses_of(scripts, names, _PER_TABLE * len(self.talk_flags))
        for number, (name, at, about) in self.variables.items():
            found = uses.of(number)
            yield number, flag(number, there[at], found, name, about=about)


def _uses_of(
    scripts: Mapping[int, Script], names: Mapping[int, str], each: int
) -> tuple[Uses, Uses]:
    """Where conversations set and check people's flags, of which everyone has *each*, and the
    game's own variables."""
    talk, variables = Uses(), Uses()
    speakers = Counter(map(id, scripts.values()))
    heard: set[int] = set()
    for speaker, script in scripts.items():
        # What a conversation of several people does to others is said once.
        again = id(script) in heard
        heard.add(id(script))
        name = names.get(speaker) or f"Person {speaker}"
        asked = said = ""
        written = None

        def add(
            uses: Uses, number: int, sets: str = "", *, near: tuple[str, str]
        ) -> None:
            own = uses is talk and number // each == speaker
            if again and not own:
                return
            others = speakers[id(script)] - 1
            uses.add(
                number,
                speaker,
                name if own or not others else f"{name} and {others} others",
                sets,
                "" if sets else "checks it",
                when_told=near[0],
                says=near[1],
            )

        for item in script:
            if isinstance(item, U6ConverseTextRun):
                said = quoted(item.text) or said
                continue
            code = item.opcode
            if code == _KEYWORDS:
                asked = (item.text or "").replace(",", ", ").strip()
                said = ""
            elif code == _ENDANSWER:
                asked = said = ""
            near = (asked, said)
            if code in (_ENDIF, _JUMP):
                said = ""
            plain = [o.value for o in item.operands if not o.is_op]
            if code in (_SETF, _CLEARF):
                if len(plain) == 2 and len(item.operands) == 4 and plain[1] < each:
                    person = speaker if plain[0] == _SPEAKER else plain[0]
                    does = "turns it on" if code == _SETF else "turns it off"
                    add(talk, person * each + plain[1], does, near=near)
                continue
            if code == _ASSIGN and written is not None:
                value = plain[0] if len(plain) == 1 else None
                does = {None: "sets it", 0: "turns it off", 1: "turns it on"}
                add(variables, written, does.get(value, f"sets it to {value}"), near=near)  # fmt: skip
            written = None
            for at, operand in enumerate(item.operands):
                if not operand.is_op or at < 1 or item.operands[at - 1].is_op:
                    continue
                last = item.operands[at - 1].value
                if operand.value == _VAR:
                    if code == _DECL:
                        written = last
                    else:
                        add(variables, last, near=near)
                elif operand.value == _FLAG and at > 1 and last < each:
                    person = item.operands[at - 2]
                    if not person.is_op and person.value < NUM_ACTORS:
                        whose = speaker if person.value == _SPEAKER else person.value
                        add(talk, whose * each + last, near=near)
    return talk, variables


def engine_story(
    game: EngineStory, flavor: Flavor, config: dict, save: Optional[Path]
) -> list[PlacedSetInfo]:
    """The saves of *game* and its flags."""
    start = files(game.root, "LZDNGBLK") if files(game.root, "LZOBJBLK") else []
    path = save or next(iter(start), None)
    faces = "portraits" if files(game.root, *game.faces) else ""
    found = save_sets(
        flavor,
        config,
        save,
        lambda path: game.state(game.objlist(path)),
        avatar=_AVATAR,
        pictures="objects",
        portraits=faces,
    )
    if path is None or not files(game.root, *game.talk):
        return found
    note = f"Save {save.name}" if save else ""
    switch_talk = partial(switch_talk_flag, tables=game.talk_flags)
    sets = [("talk", "Talk flags", game.read_talk, faces, switch_talk)]
    if game.variables:
        sets.append(("quest", "Quest flags", game.read_variables, "", switch_game_flag))
    for key, title, read, portraits, switch in sets:
        found.append(
            flag_set(
                path,
                lambda read=read: read(save),
                note,
                key=key,
                title=title,
                portraits=portraits,
                writer=flag_writer(save, switch) if save else None,
            )
        )
    return found


def read_scripts(
    paths: Sequence[Path],
) -> tuple[Mapping[int, str], Mapping[int, Script]]:
    """What people are called, and the conversations, by who they are with."""
    found: dict[int, Script] = {}
    for path in paths:
        with open_archive(path, "library") as library:
            for entry in library.entries:
                # One conversation, Ed's, has four empty bytes before it.
                script = library.read(entry.index).lstrip(b"\0")
                if script[:1] == b"\xff" and len(script) > 1:
                    found[script[1]] = disassemble(script)
    return speaker_names(paths), found


def _state(objlist: bytes) -> SaveState:
    game = U6GameState.parse(objlist)
    player = game.player
    day = f"{game.clock.date_string()}, {game.clock.time_string()}"
    return SaveState(
        words(
            game_time=day,
            karma=player.karma,
            avatar=player.gender_word,
            wind=game.wind_direction or "calm",
            alcohol=player.alcohol or None,
        ),
        day,
    )


def list_story(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """The game's saves, and its flags."""
    install = install_of(flavor, config)
    if install is None:
        return []
    talk = ("CONVERSE.A", "CONVERSE.B")
    return engine_story(
        EngineStory(
            install.root,
            talk,
            lambda: read_scripts(files(install.root, *talk)),
            _state,
            variables={
                ON_QUEST: ("On a sacred quest", OFFSET_QUEST_FLAG, QUEST_ABOUT),
                KNOWS_GARGISH: ("Knows Gargish", OFFSET_GARGISH_LANG, KNOWS_ABOUT),
            },
            faces=("PORTRAIT.A", "PORTRAIT.B", "PORTRAIT.Z"),
            first_face=1,
            shared_faces=avatar_and_strangers,
            known=KNOWN_FLAGS,
            about=ABOUT_FLAGS,
        ),
        flavor,
        config,
        save,
    )
