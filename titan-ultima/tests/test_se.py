"""What only Savage Empire does, in the lists and the commands every game has: its palettes, who
shares a conversation, how many an egg brings, sixteen flags for everyone, its large creatures,
and its own commands. The lists themselves are tested with those of the other games."""

from __future__ import annotations

import json
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image
from typer.testing import CliRunner

from tests.engine_fixtures import engine_folder, initial_savage_objlist, packed_file
from tests.md_fixtures import martian_library
from tests.test_animations import _basetile
from tests.test_palette_list import _vga
from tests.test_palette_list import workspace as workspace
from tests.test_people import _configured
from tests.test_placed import _run, _u6_block, _u6_object
from titan import _meta
from titan.animations import AnimationSet
from titan.cli import app
from titan.errors import InstallNotFoundError, InvalidDataError
from titan.pictures import Frame
from titan.se.actor import CREATURE_TALKS, parse_savage_actors, savage_faces
from titan.se.cli import se_app
from titan.se.gamestate import SavageClock, SavageGameState
from titan.se.palette import read_savage_palettes
from titan.se.placed_list import EGG_OBJ_N, comes
from titan.se.references import (
    SavageDialogue,
    face_names,
    first_speakers,
    read_savage_dialogue,
    savage_people,
)
from titan.u6.actor import STATUS_DEAD
from titan.u6.animation_list import Gait, Part, _open_creatures, _placed
from titan.u6.map_layers import build_u6_object_stacks
from titan.u6.midgame import scene_texts
from titan.u6.object import U6Object
from titan.u6.palette import U6PaletteError
from titan.u6.picture_list import object_frames
from titan.u6.tileflag import U6TileFlagEntry

# -- palettes --------------------------------------------------------------------------------


def test_a_file_with_three_palettes_and_one_with_one(tmp_path: Path) -> None:
    """The three have colours up to 255, the game's own up to 63."""
    path = tmp_path / "SAVAGE.PAL"
    colors = [bytes((n + i) % 256 for i in range(768)) for n in (0, 50, 100)]
    path.write_bytes(martian_library([b"".join(colors) + b"\0\0\0"]))
    found = read_savage_palettes(path)
    assert [bytes(sum(p.colors, ())) for p in found] == colors
    path.write_bytes(martian_library([colors[0][:500]]))
    with pytest.raises(U6PaletteError, match="no palette in it"):
        read_savage_palettes(path)
    own = tmp_path / "SEPAL"
    own.write_bytes(_vga() + bytes(256))
    [palette] = read_savage_palettes(own)
    assert palette.colors[255] == (255, 255, 255)


def test_a_palette_with_moved_colours_has_a_name_of_its_own(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("se", workspace, monkeypatch)
    out = workspace / "out"
    argv = ("se", "palette-export", "--palette-tick", "3", "-o", str(out))
    result = _run(config, *argv)
    assert result.exit_code == 0, result.output
    assert sorted(path.name for path in out.iterdir()) == [
        "sepal_tick3.png",
        "sepal_tick3.txt",
    ]


# -- people ----------------------------------------------------------------------------------


def test_everyone_has_sixteen_flags() -> None:
    """The second eight are where Ultima VI has an actor's magic."""
    state = initial_savage_objlist()
    state[0x18F1 + 9], state[0x12F1 + 9] = 1 << 2, 1 << 7
    state[0x11F1 + 9], state[0x15F1 + 9] = 0x8F, 12
    triolo = parse_savage_actors(bytes(state))[9]
    assert triolo.talk_flags == 1 << 2 | 1 << 15 and triolo.magic == 0
    assert [n for n in range(16) if triolo.has_talk_flag(n)] == [2, 15]
    assert (triolo.worktype, triolo.movement_points) == (0x8F, 12)
    with pytest.raises(ValueError, match="0-15"):
        triolo.has_talk_flag(16)


def test_who_has_somebody_elses_portrait() -> None:
    state = initial_savage_objlist()
    naguard = 0x140
    for person in (0xBF, 0xC0, 0xC1):
        struct.pack_into("<H", state, 0x400 + 2 * person, naguard)
    struct.pack_into("<H", state, 0x400 + 2 * 0xC2, 0x143)
    faces = savage_faces(bytes(state))
    assert not faces.keys() & set(range(0x40))  # theirs go by their numbers
    # Four of a tribe have the same.
    assert [faces[n] for n in (0x40, 0x43, 0x44, 0x97, 0x98)] == [63, 63, 64, 84, None]
    # Of those who come and go, the kind counts.
    own = CREATURE_TALKS[naguard].face
    assert [faces[n] for n in (0xBF, 0xC0, 0xC1, 0xC2)] == [None, own, own, None]


def test_what_the_state_says_of_the_game() -> None:
    state = initial_savage_objlist()
    found = SavageGameState.parse(bytes(state))
    assert [(who.name, who.actor_id) for who in found.party] == [
        ("Avatar", 1),
        ("Triolo", 9),
    ]
    assert found.solo_party_index is None and not found.has_character
    state[0x1D6A], state[0x1D72], state[0x1D17], state[0x1CFB] = 1, 7, 3, 1
    found = SavageGameState.parse(bytes(state))
    assert (found.solo_party_index, found.drinks, found.active_party_index) == (1, 3, 1)
    assert found.has_character
    with pytest.raises(InvalidDataError, match="too short"):
        SavageGameState.parse(bytes(state[:-1]))
    state[0xFF0] = 17
    with pytest.raises(InvalidDataError, match="party size: 17"):
        SavageGameState.parse(bytes(state))


def test_the_time_of_the_game() -> None:
    assert SavageClock(5, 14, 9, 7, 0).text() == "month 7, day 9, 14:05"
    assert SavageClock(5, 14, 9, 7, 2).text() == "year 2, month 7, day 9, 14:05"
    # What a new game has until the first talk.
    assert SavageClock(5, 14, 9, 7, 161).text() == "month 7, day 9, 14:05"


# -- conversations ---------------------------------------------------------------------------


def _of_a_tribe(own_names: bytes = b"") -> bytes:
    """The Barrab's: who one talks with gets a name from a list at the end."""
    head = b"\xff\x41Barrab\xf1a native.\xf2"
    says = b'"I am $N."\xb6'
    if not own_names:
        return head + says

    def script(at: int) -> bytes:
        name = b"\xa6\x17\xb3\xa8\xd2" + struct.pack("<I", at) + b"\x17\xb2\xb4\xa7"
        return head + name + says

    return script(len(script(0))) + own_names


def _talks(folder: Path, items: dict[int, bytes]) -> list[SavageDialogue]:
    scripts = [items.get(number) for number in range(max(items) + 1)]
    (folder / "TALK.LZC").write_bytes(martian_library(scripts))
    return read_savage_dialogue(folder)


def test_who_has_which_conversation(tmp_path: Path) -> None:
    naguard = 0x140
    items = {
        0: b"\xff\5Mocca\xf1a man.\xf2\xb6",  # the number isn't whose it is
        62: _of_a_tribe(),
        63: _of_a_tribe(b"Kawiut\0Tuolai\0"),
        CREATURE_TALKS[naguard].item: b"\xff\x40Naguard\xf1a warrior.\xf2\xb6",
    }
    talks = _talks(tmp_path, items)
    assert [(talk.item, talk.people[0], len(talk.people)) for talk in talks] == [
        (0, 2, 1),
        (62, 0x40, 8),
        (63, 0x48, 8),
        (0x49, naguard, 1),
    ]
    assert [talk.is_shared for talk in talks] == [False, True, True, True]
    people = savage_people(talks)
    assert people[2] == "Mocca" and people[naguard] == "Naguard"
    assert people[0x40] == people[0x47] == people[0x4F] == "Barrab"
    assert (people[0x48], people[0x49]) == ("Kawiut (Barrab)", "Tuolai (Barrab)")
    assert [*first_speakers(talks)] == [2, 0x40, 0x48, naguard]
    faces = face_names(talks)
    assert faces[1] == "Mocca" and faces[CREATURE_TALKS[naguard].face] == "Naguard"
    assert [faces[n] for n in range(63, 67)] == ["Barrab"] * 4


def test_a_shared_conversation_is_listed_once(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In it, who speaks goes by "their name", and in the lists of flags what it does to others
    is said once, but what it does to the speaker for each of them."""
    _, config, flavor = _configured("se", workspace, monkeypatch)
    folder = engine_folder(workspace / "game", "se")
    script = _of_a_tribe()[:-1]
    script += b"\xa4\xd3\xeb\xa7\x09\xa7" + b"\xa4\x06\xa7\x03\xa7" + b"\xb6"
    _talks(folder, {62: script})
    [info] = _meta.list_texts(flavor, config, "conversations")
    [entry] = (texts := info.open()).entries
    assert (entry.index, entry.name) == (0x40, "Barrab")
    assert "I am [their name]." in texts.read(0x40).plain

    [talk] = [i.open() for i in _meta.list_placed(flavor, config, "flags")]
    [others] = talk.read(6 * 16 + 3)
    assert [use.name for use in others.contents] == ["Barrab and 7 others"]
    for person in (0x40, 0x47):
        [own] = talk.read(person * 16 + 9)
        assert [(use.name, use.does) for use in own.contents] == [
            ("Barrab", "turns it on")
        ]


def test_what_the_program_does_for_a_conversation(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("se", workspace, monkeypatch)
    folder = engine_folder(workspace / "game", "se")
    script = b"\xff\5Fabozz\xf1a man.\xf2" + b"\xd1\x0a\xa7" + b"\xd1\x4d\xa7\xb6"
    _talks(folder, {3: script})
    [info] = _meta.list_texts(flavor, config, "conversations")
    said = [line.text for line in info.open().read(5).lines]
    assert said[1:3] == ["the game ends", "the game's own action 77"]


# -- flags -----------------------------------------------------------------------------------


def test_a_flag_of_the_second_eight_is_written_where_it_belongs(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("se", workspace, monkeypatch)
    save = engine_folder(workspace / "game", "se") / "SAVEGAME"
    before = (save / "OBJLIST").read_bytes()
    [info] = _meta.list_placed(flavor, config, "flags", str(save))
    assert info.writer is not None
    copy = info.writer.write({5 * 16 + 2: True, 5 * 16 + 15: True}, "")
    after = (copy / "OBJLIST").read_bytes()
    assert [(at, new) for at, (old, new) in enumerate(zip(before, after)) if old != new] == [
        (0x12F1 + 5, 1 << 7),
        (0x18F1 + 5, 1 << 2),
    ]  # fmt: skip
    assert (save / "OBJLIST").read_bytes() == before


# -- eggs ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "many", "chance", "level", "said"),
    [
        (0x11C, 6, 100, 0, ""),  # an animal comes alone, whatever the egg has
        (0x13A, 6, 100, 0, "up to 6"),
        (0x13A, 6, 101, 0, "6"),
        (0x13A, 1, 50, 0, ""),
        (0x7F, 1, 100, 0, "10 to 20"),
        (0x143, 3, 100, 0, "3"),
        (0x143, 1, 100, 1, "5 to 15"),  # in the nest
        (0x143, 3, 100, 2, "3"),
    ],
)
def test_how_many_an_egg_brings(
    kind: int, many: int, chance: int, level: int, said: str
) -> None:
    egg = U6Object(0, 7, 8, level, EGG_OBJ_N, 0, chance, 0)
    assert comes(egg, U6Object(8, 0, 0, 0, kind, 0, many, 0)) == said


def test_eggs_have_no_time_of_day(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The number that means "by day" in Ultima VI means nothing here."""
    _, config, flavor = _configured("se", workspace, monkeypatch)
    surface = _u6_block(
        _u6_object(3, 4, EGG_OBJ_N, qty=60, quality=12),
        _u6_object(0, 0, 0x13A, qty=3, inside=0),
    )
    data = packed_file("se", surface + _u6_block() * 63)
    (engine_folder(workspace / "game", "se") / "LZOBJBLK").write_bytes(data)
    [info, *_] = _meta.list_placed(flavor, config, "eggs")
    [entry] = (placed := info.open()).entries
    assert entry.note == "up to 3 junk, 60% of the time"
    [egg] = placed.read(entry.index)
    assert dict(egg.details) == {"chance_percent": 60, "quality": 12}


def test_which_tile_the_map_hides() -> None:
    """Each game with this engine has another object for its eggs."""
    bases = [0] * 1024
    bases[EGG_OBJ_N], bases[335] = 900, 700
    flags = [U6TileFlagEntry(i, 0, 0, 0, 0) for i in range(2048)]
    things = [
        U6Object(0, x, 5, 0, number, 0, 1, 0)
        for x, number in enumerate((EGG_OBJ_N, 335))
    ]
    stacks = build_u6_object_stacks(things, bases, flags, egg=EGG_OBJ_N)
    assert [[c.tile_num for c in stack.overlays] for stack in stacks.values()] == [
        [700]
    ]
    shown = build_u6_object_stacks(
        things, bases, flags, egg=EGG_OBJ_N, show_invisible=True
    )
    assert len(shown) == 2


# -- creatures and things --------------------------------------------------------------------


def test_the_second_half_of_a_creature_is_south_or_east() -> None:
    """Whichever way it looks: only its frames say at which end the head is."""
    one = [(0, 0, 7)]
    after = {side: [*_placed(one, Part(along=1), side)] for side in range(4)}
    north, east, south, west = range(4)
    assert after[north] == after[south] == [(0, 1, 7)]
    assert after[east] == after[west] == [(1, 0, 7)]
    behind = {side: [*_placed(one, Part(ahead=-1), side)] for side in range(4)}
    assert behind[north] == [(0, 1, 7)] and behind[south] == [(0, -1, 7)]


def test_a_part_that_never_moves() -> None:
    """The queen's body stays while her head moves over it."""
    drawn: list[list[int]] = []

    def frame(cells: list[tuple[int, int, int]]) -> Frame:
        drawn.append([tile for _x, _y, tile in cells])
        return Frame(Image.new("RGBA", (16, 16)))

    engine = SimpleNamespace(
        frames={9: [[(0, 0, tile)] for tile in range(100, 105)]},
        basetile={9: 100},
        name=lambda tile: "queen",
        frame=frame,
    )

    def queen(frames: tuple[int, ...], body: Part) -> AnimationSet:
        gait = Gait("move", frames, 0, (body, Part()))
        return _open_creatures(engine, {9: (gait,)})  # type: ignore[arg-type]

    found = queen((1, 2, 3, 4), Part(still=True))
    assert [figure.name for figure in found.figures] == ["queen"]
    found.read(9, 0)
    assert drawn == [[100, 101], [100, 102], [100, 103], [100, 104]]
    # Without all of its frames it isn't one of this game's.
    assert not queen((1, 2, 3, 5), Part(still=True)).figures
    assert not queen((1, 2, 3, 4), Part(frame=1)).figures


def test_numbers_that_stand_for_nothing() -> None:
    """Unused ones start at the last tile, which another object has, or repeat a start."""
    flags = [U6TileFlagEntry(n, 0, 0, 0, 0) for n in range(12)]
    basetile = (0, 4, 6, 11, 6, 8, 11, 8)
    found = object_frames(basetile, flags)
    assert {number: len(frames) for number, frames in found.items()} == {
        1: 2,
        2: 2,
        5: 4,
    }
    # A single object there is one like any other.
    assert object_frames((0, 4, 11), flags).keys() == {1, 2}


def test_what_a_scene_tells(tmp_path: Path) -> None:
    path = tmp_path / "MIDGAME1.LZC"
    scene = [b"One^two\0", b"*END*\0", b"Three.&\0 rest", b"picture"]
    path.write_bytes(martian_library([*scene, None, b"*END*\0", None, None]))
    assert scene_texts(path) == ['One\ntwo\nThree."']
    # With something before the first step, and two pictures in each.
    path.write_bytes(martian_library([b"x", *scene, None, b"Four\0"]))
    assert scene_texts(path, 1, 2) == ['One\ntwo\nThree."', "Four"]


# -- its own commands ------------------------------------------------------------------------


def _map_install(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """One with a map: all of it is tile 16, and object 4 stands at 3, 4 on an egg."""
    config, _, _ = _configured("se", workspace, monkeypatch)
    folder = engine_folder(workspace / "game", "se")
    (folder / "MAP").write_bytes(bytes(32256))
    (folder / "CHUNKS").write_bytes(bytes([16]) * 64)
    starts = {0: 0, 1: 512, 2: 514, 4: 518, 5: 519, EGG_OBJ_N: 700, 231: 701}
    (folder / "BASETILE").write_bytes(_basetile(starts))
    surface = _u6_block(_u6_object(3, 4, 4), _u6_object(5, 4, EGG_OBJ_N, qty=9))
    data = packed_file("se", surface + _u6_block() * 63)
    (folder / "LZOBJBLK").write_bytes(data)
    return config, folder


def test_a_map_with_what_is_on_it(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, folder = _map_install(workspace, monkeypatch)

    def drawn(*argv: str) -> Image.Image:
        path = workspace / "map.png"
        result = _run(config, "se", "map-render", *argv, "-o", str(path))
        assert result.exit_code == 0, result.output
        with Image.open(path) as image:
            return image.convert("RGB")

    region = ("--region", "0,0,16,24")
    plain = drawn(*region)
    assert plain.size == (256, 384)

    def changed(*argv: str) -> set[tuple[int, int]]:
        image = drawn(*region, *argv)
        return {
            (x, y)
            for x in range(16)
            for y in range(24)
            if image.getpixel((x * 16, y * 16)) != plain.getpixel((x * 16, y * 16))
        }

    assert changed("--objects") == {(3, 4)}
    assert changed("--objects", "--show-invisible") == {(3, 4), (5, 4)}
    # The Avatar and Triolo at the edge, and Iolo at 10, 20.
    people = {(0, 0), (1, 0), (10, 20)}
    assert changed("--actors") == people
    assert changed("--objects", "--actors") == {*people, (3, 4)}
    # Who died, isn't here yet or is held below isn't drawn.
    save = folder / "SAVEGAME"
    state = bytearray((save / "OBJLIST").read_bytes())
    state[0x800 + 1] |= STATUS_DEAD
    state[0x1AF1 + 9] |= 0x10
    (save / "OBJLIST").write_bytes(state)
    assert changed("--actors", "--save", str(save)) == {(10, 20)}

    below = drawn("--region", "0,0,8,8", "--dungeon", "0", "--actors")
    assert below.getpixel((3 * 16, 4 * 16)) != below.getpixel((0, 0))  # the dragon
    assert drawn("--dungeon", "2", "--resolution", "25").size == (1024, 1024)


@pytest.mark.parametrize(
    ("argv", "says"),
    [
        ([], "--region x,y,width,height, --dungeon or --full"),
        (["--region", "1,2,3"], "four integers"),
        (["--region", "0,0,1,1", "--full"], "Choose --region or --full"),
        (["--full", "--show-invisible"], "requires --objects"),
        (["--region", "1020,0,8,8"], "beyond the 1024x1024 map"),
        (["--region", "-1,0,8,8"], "a place on the map"),
    ],
)
def test_a_map_that_cannot_be_drawn(
    argv: list[str], says: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _ = _map_install(workspace, monkeypatch)
    monkeypatch.setenv("COLUMNS", "200")
    result = _run(config, "se", "map-render", *argv)
    assert result.exit_code != 0 and says in result.output
    assert isinstance(result.exception, SystemExit)


def test_what_the_files_say_in_full(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("se", workspace, monkeypatch)
    folder = engine_folder(workspace / "game", "se")

    def shown(*argv: str) -> str:
        result = _run(config, "se", *argv)
        assert result.exit_code == 0, result.output
        return result.output

    people = json.loads(shown("actor-list"))
    assert [(who["actor_id"], who["name"]) for who in people] == [
        (1, "Avatar"), (5, "Iolo Arbalest"), (6, ""), (9, "Triolo"),
    ]  # fmt: skip
    assert "magic" not in people[0] and people[0]["talk_flags"] == 0
    [one] = json.loads(shown("actor-list", "--actor", "200"))
    assert one["actor_id"] == 200

    save = folder / "SAVEGAME"
    state = bytearray((save / "OBJLIST").read_bytes())
    state[0x1D17] = 4
    (save / "OBJLIST").write_bytes(state)
    assert json.loads(shown("gamestate-dump"))["drinks"] == 0
    said = json.loads(shown("gamestate-dump", "--save", str(save)))
    assert (said["drinks"], said["game_time"]) == (4, "month 1, day 1, 08:30")

    out = workspace / "new" / "talk.txt"
    assert "Saved:" in shown("converse-dump", "--item", "3", "-o", str(out))
    text = out.read_text(encoding="utf-8")
    assert text.startswith("TALK.LZC item 3: Iolo Arbalest\n") and "SIDENT" in text
    result = _run(config, "se", "converse-dump", "--item", "99")
    assert result.exit_code != 0 and "no conversation 99" in result.output


def test_commands_without_the_game(workspace: Path) -> None:
    config = workspace / "titan.toml"
    config.write_text("", encoding="utf-8")
    for command in ("map-render", "palette-export", "actor-list", "gamestate-dump"):
        argv = ["--full"] if command == "map-render" else []
        result = _run(config, "se", command, *argv)
        assert result.exit_code == InstallNotFoundError.exit_code, result.output
        assert "[se.game] base" in result.output


def test_every_command_has_help() -> None:
    result = CliRunner().invoke(app, ["se", "--help"])
    assert result.exit_code == 0 and "Savage Empire" in result.output
    for command in se_app.registered_commands:
        assert command.name is not None
        result = CliRunner().invoke(se_app, [command.name, "--help"])
        assert result.exit_code == 0, result.output
