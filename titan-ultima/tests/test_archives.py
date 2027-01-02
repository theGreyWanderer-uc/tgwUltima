"""One way to read every archive (``titan.archives``), one list of them for every game
(``titan._meta.list_archives``), and the commands both share."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest
import typer.main
from typer.testing import CliRunner

from tests.test_dungeon_siege import make_tank
from tests.test_palette_list import _configured as _palette_install
from tests.test_palette_list import workspace as workspace
from tests.test_u6_lib import _lzw_encode
from tests.test_uo_map import _uop
from titan import _meta, _results
from titan.archives import (
    ARCHIVE_FORMATS,
    as_text,
    content_label,
    extract,
    format_entries,
    identify,
    open_archive,
    parse_entries,
)
from titan.cli import app
from titan.errors import InvalidDataError
from titan.flex import FlexArchive
from titan.u7.flex import U7FlexArchive
from titan.u9.flx_writer import write_flx
from titan.uw2.compression import decode_uw2_block

GAMES = ["u5laz", "u6", "se", "md", "uw1", "u7bg", "u7si", "uw2", "u8", "uo", "u9"]
FILES = {0: b"first", 2: b"the third one", 3: bytes(range(40))}
"""What each made-up archive holds; slot 1 is empty."""


# -- writers for the formats ----------------------------------------------------


def _flex(path: Path, files: dict[int, bytes] = FILES, *, u8: bool = False) -> Path:
    records = [files.get(index, b"") for index in range(max(files) + 1)]
    if u8:
        archive = FlexArchive()
        archive.records = records
        archive.save(str(path))
    else:
        older = U7FlexArchive()
        older.records = records
        older.save(str(path))
    return path


def _library(files: dict[int, bytes] = FILES, *, sized: bool = True, width: int = 4):
    count = max(files) + 1
    start = (4 if sized else 0) + count * width
    table, body = b"", b""
    for index in range(count):
        data = files.get(index, b"")
        table += (start + len(body) if data else 0).to_bytes(width, "little")
        body += data
    size = (start + len(body)).to_bytes(4, "little") if sized else b""
    return size + table + body


def _uw1_ark(files: dict[int, bytes] = FILES) -> bytes:
    count = max(files) + 1
    offsets, body = [], b""
    for index in range(count):
        data = files.get(index, b"")
        offsets.append(2 + 4 * count + len(body) if data else 0)
        body += data
    return struct.pack(f"<H{count}I", count, *offsets) + body


def _uw2_ark(files: dict[int, bytes] = FILES) -> bytes:
    count = max(files) + 1
    start, offsets, sizes, body = 6 + 16 * count, [], [], b""
    for index in range(count):
        data = files.get(index, b"")
        offsets.append(start + len(body) if data else 0)
        sizes.append(len(data))
        body += data
    tables = (*offsets, *[0] * count, *sizes, *sizes)
    return struct.pack(f"<HI{4 * count}I", count, 0, *tables) + body


def _write(kind: str, folder: Path) -> tuple[Path, dict[int, bytes]]:
    """An archive of *kind*, and what its entries hold."""
    dense = dict(enumerate(FILES.values()))
    if kind == "flex-u7":
        return _flex(folder / "TEXT.FLX"), FILES
    if kind == "flex-u8":
        return _flex(folder / "GLOB.FLX", u8=True), FILES
    if kind == "uop":
        path = folder / "soundLegacyMUL.uop"
        names = [f"build/soundlegacymul/{index:08d}.dat" for index in dense]
        path.write_bytes(_uop(list(zip(names, dense.values()))))
        return path, dense
    if kind == "tank":
        files = {f"art/{index}/file.raw": data for index, data in dense.items()}
        return make_tank(folder / "art.dsres", files, kind=1), dense
    path = folder / {"flx": "text.flx", "library16": "BOOK.DAT"}.get(kind, "LEV.ARK")
    if kind == "flx":
        write_flx(path, FILES, count=4)
    else:
        path.write_bytes(
            {
                "library": lambda: _library(),
                "library16": lambda: _library(sized=False, width=2),
                "ark-uw1": lambda: _uw1_ark(),
                "ark-uw2": lambda: _uw2_ark(),
            }[kind]()
        )
    return path, FILES


KINDS = [
    "flex-u7", "flex-u8", "flx", "library", "library16", "ark-uw1", "ark-uw2", "uop",
    "tank",
]  # fmt: skip


# -- reading ----------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_every_format_opens_the_same_way(kind: str, tmp_path: Path) -> None:
    path, files = _write(kind, tmp_path)
    expected = kind.partition("-")[0]
    slots = max(files) + 1
    if kind == "library16":  # nothing in the file says so
        assert identify(path) is None
    else:
        assert identify(path) == (expected, slots)
    given = kind if kind == "library16" else None
    with open_archive(path, given) as archive:
        assert archive.format == expected and expected in ARCHIVE_FORMATS
        assert archive.slots == slots
        assert {e.index: archive.read(e.index) for e in archive.entries} == files
        assert all(entry.size > 0 for entry in archive.entries)
        assert archive.read(1) == files.get(1, b"")
        for outside in (-1, slots):
            with pytest.raises(IndexError, match=f"no entry {outside}"):
                archive.read(outside)


def test_entries_carry_the_names_their_archive_or_titan_knows(tmp_path: Path) -> None:
    sound, _ = _write("uop", tmp_path)
    with open_archive(sound) as archive:
        assert archive.entries[0].name == "build/soundlegacymul/00000000.dat"
    with open_archive(sound, names=False) as archive:
        assert not any(entry.name for entry in archive.entries)
        assert archive.read(1) == FILES[2]
    tank, _ = _write("tank", tmp_path)
    with open_archive(tank) as archive:
        assert [entry.name for entry in archive.entries] == [
            f"art/{index}/file.raw" for index in range(3)
        ]
    levels = tmp_path / "LEV.ARK"
    levels.write_bytes(_uw2_ark({0: b"map", 81: b"textures", 319: b"notes"}))
    with open_archive(levels) as archive:
        assert [(entry.index, entry.name) for entry in archive.entries] == [
            (0, "level 1 map"),
            (81, "level 2 textures"),
            (319, "level 80 map notes"),
        ]


def test_an_ultima_6_library_is_recognized_through_its_compression(
    tmp_path: Path,
) -> None:
    """The VGA pictures are LZW-compressed as a whole, sized library inside."""
    path = tmp_path / "INTRO.SHP"
    path.write_bytes(_lzw_encode(_library()))
    assert identify(path) == ("library", 4)
    with open_archive(path) as archive:
        assert {e.index: archive.read(e.index) for e in archive.entries} == FILES


def test_a_plain_library_opens_when_its_whole_table_makes_sense(tmp_path: Path) -> None:
    path = tmp_path / "CONVERSE.A"
    path.write_bytes(_library(sized=False))
    assert identify(path) is None
    with open_archive(path) as archive:
        assert archive.format == "library" and archive.read(2) == FILES[2]


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\0",
        b"\1\0",
        bytes(400),
        b"\xff" * 400,
        bytes(range(256)) * 4,
        b"Text is not an archive, however long it goes on. " * 20,
        b"DSigTank",
        b"MYP\0",
        # A Flex header whose first entry isn't where a Flex keeps one (Cliloc.enu).
        b"\x1a" * 0x52 + struct.pack("<3I", 0, 2, 1) + bytes(0x22) + b"\1\0\0\0" * 40,
    ],
    ids=[
        "empty", "nul", "count", "zeros", "ones", "ramp", "text", "tank", "uop", "flex",
    ],
)  # fmt: skip
def test_other_files_are_not_archives(data: bytes, tmp_path: Path) -> None:
    path = tmp_path / "other.bin"
    path.write_bytes(data)
    assert identify(path) is None
    with pytest.raises(InvalidDataError, match="not an archive"):
        open_archive(path)


def test_an_unknown_format_is_a_mistake_in_the_call(tmp_path: Path) -> None:
    path, _ = _write("flx", tmp_path)
    with pytest.raises(ValueError, match="unknown archive format: zip"):
        open_archive(path, "zip")


@pytest.mark.parametrize("size", [0x7F, 0x90])
def test_a_flex_cut_off_in_its_table_is_bad_data(size: int, tmp_path: Path) -> None:
    whole = _flex(tmp_path / "TEXT.FLX").read_bytes()
    cut = tmp_path / "CUT.FLX"
    cut.write_bytes(whole[:size])
    with pytest.raises(InvalidDataError):
        FlexArchive.from_file(str(cut))
    with pytest.raises(InvalidDataError):
        FlexArchive.from_bytes(whole[:size])


def test_ultima_7_ground_tiles_are_not_read_as_a_name_table(tmp_path: Path) -> None:
    """Serpent Isle's first ground tiles look like the names an Ultima VIII file has."""
    tiles = {0: b"QPQQQOQO" * 8 * 4, 1: b"ABCDEFGH" * 8 * 4}
    path = _flex(tmp_path / "SHAPES.VGA", tiles)
    with open_archive(path) as archive:
        assert [entry.name for entry in archive.entries] == ["", ""]
        assert archive.file_name(archive.entries[1], tiles[1]).startswith("0001.")


def test_underworld_2_blocks_may_copy_from_before_their_start() -> None:
    """The window starts as zeros; the game's own LEV.ARK block 318 counts on it."""
    literal_then_copy = bytes([0b01, ord("A"), 0xED, 0xF0])  # copy 3 from position -1
    assert decode_uw2_block(bytes(4) + literal_then_copy) == b"A\0A\0"


# -- entry numbers ------------------------------------------------------------------


def test_entry_numbers_survive_the_command_line() -> None:
    assert parse_entries("3, 7-9,3") == [3, 7, 8, 9]
    assert format_entries([9, 3, 8, 7, 3]) == "3,7-9"
    assert format_entries([]) == ""
    for numbers in ([0], [0, 1], [5, 9, 10, 11, 40]):
        assert parse_entries(format_entries(numbers)) == numbers
    for text in ("", ",", "x", "-1", "9-7", "1.5", "0-99999999999"):
        with pytest.raises(ValueError):
            parse_entries(text)


# -- extracting -----------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_extract_writes_all_entries_or_the_ones_named(
    kind: str, tmp_path: Path
) -> None:
    path, files = _write(kind, tmp_path)
    with open_archive(path, kind if kind == "library16" else None) as archive:
        everything = extract(archive, tmp_path / "all")
        some = extract(archive, tmp_path / "some", [2])
        with pytest.raises(IndexError):
            extract(archive, tmp_path / "none", [2, 99])
    entries = [file for file in everything if file.name != "_manifest.txt"]
    assert sorted(file.read_bytes() for file in entries) == sorted(files.values())
    assert (len(entries) < len(everything)) == kind.startswith("flex")
    assert [file.read_bytes() for file in some] == [files[2]]
    assert not (tmp_path / "none").exists()


def test_extracted_flex_and_flx_files_pack_again(tmp_path: Path) -> None:
    for kind, pack in (("flex-u7", ["flex-create"]), ("flx", ["u9", "flx-pack"])):
        path, _ = _write(kind, tmp_path)
        with open_archive(path) as archive:
            extract(archive, tmp_path / kind)
        again = tmp_path / f"again-{path.name}"
        target = ["-o", str(again)] if kind == "flex-u7" else [str(again)]
        result = CliRunner().invoke(app, [*pack, str(tmp_path / kind), *target])
        assert result.exit_code == 0, result.output
        with open_archive(again) as archive:
            assert {e.index: archive.read(e.index) for e in archive.entries} == FILES


def test_an_archives_paths_cannot_leave_the_folder(tmp_path: Path) -> None:
    names = ["../../up.txt", "/root.txt", "C:/drive.txt", "a/./b/../c.txt", "nul:x?"]
    tank = make_tank(tmp_path / "bad.dsres", {name: b"x" for name in names})
    folder = tmp_path / "deep" / "out"
    with open_archive(tank) as archive:
        written = extract(archive, folder)
    assert len(written) == len(names)
    assert all(path.resolve().is_relative_to(folder.resolve()) for path in written)
    assert {p for p in tmp_path.rglob("*") if p.is_file()} == {tank, *written}


def test_a_damaged_entry_does_not_stop_the_others(tmp_path: Path) -> None:
    path = tmp_path / "gumpartLegacyMUL.uop"
    data = bytearray(_uop([("a", b"fine"), ("b", b"broken"), ("c", b"fine too")]))
    # The second entry says it's compressed, and isn't.
    struct.pack_into("<h", data, 28 + 12 + 34 + 32, 1)
    path.write_bytes(data)
    problems = []
    with open_archive(path) as archive:
        with pytest.raises(InvalidDataError, match="entry 1 is damaged"):
            extract(archive, tmp_path / "strict")
        written = extract(
            archive, tmp_path / "out", report=lambda e, error: problems.append(e.index)
        )
    assert problems == [1]
    assert sorted(file.read_bytes() for file in written) == [b"fine", b"fine too"]


# -- what an entry holds ----------------------------------------------------------------


def test_text_is_told_from_other_data() -> None:
    assert as_text(b"carpet\0") == "carpet"
    assert as_text(b"one\r\ntwo\0three\0\0") == "one\ntwo\nthree"
    assert as_text("Grüße, Avatar".encode("cp1252")) == "Grüße, Avatar"
    assert as_text("The gate is locked.\0".encode("utf-16-le")) == "The gate is locked."
    for data in (
        b"",
        b"\0\0\0\0",
        b"\xb4\0\0\0",
        bytes(range(64)),
        b"\x82\xc0\xb6" * 9,
    ):
        assert as_text(data) is None


def test_labels_say_what_an_entry_holds(tmp_path: Path) -> None:
    frame = struct.pack("<4h", 1, 0, 0, 1) + bytes(4)
    sprite = struct.pack("<2I", 8 + len(frame), 8) + frame
    contents = {
        0: (sprite, "Sprite"),
        1: (bytes(64) * 2, "Ground tiles"),
        2: (b"MThd" + bytes(20), "MIDI music"),
        3: (b"\1\2\3", ""),
    }
    path = _flex(
        tmp_path / "SHAPES.VGA", {i: data for i, (data, _) in contents.items()}
    )
    with open_archive(path) as archive:
        labels = [
            content_label(archive, e, archive.read(e.index)) for e in archive.entries
        ]
    assert labels == [label for _, label in contents.values()]
    path = _flex(tmp_path / "TEXT.FLX", {0: b"a sword\0", 1: b"\1\2\3\4\5"})
    with open_archive(path) as archive:
        labels = [
            content_label(archive, e, archive.read(e.index)) for e in archive.entries
        ]
    assert labels == ["Text", ""]


# -- each game's list -------------------------------------------------------------------


def _configured(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict, _meta.Flavor]:
    """An install of the game with archives in it, as the config file names it."""
    if game_id == "u5laz":
        import tomli_w

        from tests.test_u5_lazarus import make_game, make_lazarus
        from titan import _config, _stores

        monkeypatch.setattr(_stores, "drives", lambda: [])
        monkeypatch.setattr("titan.u5laz.install._installer_folders", lambda: [])
        base = make_game(workspace / "game")
        make_lazarus(base / "u5ll" / "Lazarus")
        for path in (*base.rglob("*.dsres"), *base.rglob("*.dsmap")):
            make_tank(path, {"world/a.gas": b"[a] {}", "art/b.raw": b"pixels"})
        document = {"u5laz": {"game": {"base": str(base)}, "paths": {}}}
        config_path = workspace / "titan.toml"
        config_path.write_text(tomli_w.dumps(document), encoding="utf-8")
        config = _config.load_config(str(config_path))
        flavors = _meta.list_flavors(game_id, config)
        return config_path, config, flavors[0]
    config_path, config, flavor = _palette_install(game_id, workspace)
    base = workspace / "game"
    if game_id == "u6":
        (base / "converse.a").write_bytes(_library(sized=False))
        (base / "BOOK.DAT").write_bytes(_library(sized=False, width=2))
    elif game_id == "md":
        (base / "MARTIAN" / "TALK.LZC").write_bytes(_library())
    elif game_id == "se":
        for name in ("TALK.LZC", "MIDGAME2.LZC"):
            (base / "SAVAGE" / name).write_bytes(_library())
    elif game_id in ("uw1", "uw2"):
        ark = _uw1_ark() if game_id == "uw1" else _uw2_ark()
        (base / "DATA" / "LEV.ARK").write_bytes(ark)
    elif game_id in ("u7bg", "u7si"):
        _flex(base / "STATIC" / "SHAPES.VGA")
        _flex(base / "STATIC" / "U7IFIX0A")
        _flex(base / "STATIC" / "TEXT.FLX")
    elif game_id == "u8":
        for name in ("STATIC/U8SHAPES.FLX", "SOUND/E44.FLX", "USECODE/EUSECODE.FLX"):
            (base / "ENGLISH" / name).parent.mkdir(exist_ok=True)
            _flex(base / "ENGLISH" / name, u8=True)
    elif game_id == "uo":
        _write("uop", base)
    else:
        write_flx(base / "static" / "text.flx", FILES, count=4)
        write_flx(base / "static" / "Tbrk.vl", FILES, count=4)
    return config_path, config, _meta.list_flavors(game_id, config)[0]


LISTED = {
    "u5laz": [
        ("u5ll/Lazarus/resources/", "tank", ("Lazarus",)),
        ("", "tank", ("Dungeon Siege",)),
    ],
    "u6": [
        ("BOOK.DAT", "library16", ("Books and signs",)),
        ("converse.a", "library", ("Conversations",)),
    ],
    "md": [("TALK.LZC", "library", ("Conversations",))],
    "se": [
        ("SAVAGE.PAL", "library", ("Palettes of the story",)),
        ("TALK.LZC", "library", ("Conversations",)),
        ("MIDGAME2.LZC", "library", ("Scene",)),
    ],
    "uw1": [("DATA/LEV.ARK", "ark", ("Levels",))],
    "uw2": [("DATA/LEV.ARK", "ark", ("Levels",))],
    "u7bg": [
        ("STATIC/PALETTES.FLX", "flex", ("Palettes",)),
        ("STATIC/SHAPES.VGA", "flex", ("Sprites and ground tiles",)),
        ("STATIC/TEXT.FLX", "flex", ("Names and messages",)),
        ("STATIC/U7IFIX0A", "flex", ("Fixed objects, superchunk 0A",)),
    ],
    "u8": [
        ("ENGLISH/STATIC/U8SHAPES.FLX", "flex", ("Sprites",)),
        ("ENGLISH/USECODE/EUSECODE.FLX", "flex", ("Usecode",)),
        ("ENGLISH/SOUND/E44.FLX", "flex", ("Speech",)),
    ],
    "uo": [("soundLegacyMUL.uop", "uop", ("Sounds",))],
    "u9": [
        ("static/Tbrk.vl", "flx", ("Conversation text, Valley-Speak",)),
        ("static/text.flx", "flx", ("Conversation text",)),
    ],
}
LISTED["u7si"] = LISTED["u7bg"]


def test_every_game_with_archives_lists_and_extracts_them() -> None:
    root = typer.main.get_command(app)
    listed = [game.id for game in _meta.GAMES if _meta.has_archives(game.id)]
    assert listed == ["akalabeth", *GAMES]
    for game in _meta.GAMES:
        command = _meta.archive_command(game.id)
        if not game.archives:
            assert command is None
            continue
        assert command == (game.cli_group, "archive-extract")
        group = root.commands[game.cli_group]
        assert {"archive-list", "archive-extract"} <= set(group.commands)
        assert {"file", "archive_format", "entries"} <= {
            param.name for param in group.commands["archive-extract"].params
        }
    for name in ("archive-list", "archive-extract"):  # so a front end fills in the mod
        assert _meta.command_meta("u7", name).params["mod"] == "mod"
    assert _meta.list_archives(_meta.Flavor("u3nes", "x", "x", "install"), {}) == []


@pytest.mark.parametrize("game_id", GAMES)
def test_a_games_archives_are_listed_and_open(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    found = _meta.list_archives(flavor, config)
    if game_id == "u5laz":
        assert found and {info.format for info in found} == {"tank"}
        notes = [info.notes[0] for info in found]
        assert notes == sorted(notes, reverse=True)  # Lazarus's own come first
        assert set(notes) == {"Lazarus", "Dungeon Siege"}
    else:
        assert [(i.key, i.format, i.notes) for i in found] == LISTED[game_id]
    assert len({info.key for info in found}) == len(found)
    for info in found:
        assert not info.error and info.size == info.path.stat().st_size
        assert dict(info.args)["entries"] == ""
        with open_archive(info.path, info.args["archive_format"] or None) as archive:
            assert archive.format == info.format
            assert info.slots in (0, archive.slots)
            assert all(archive.read(entry.index) for entry in archive.entries)


def test_a_missing_install_has_no_archives(workspace: Path) -> None:
    for game_id in GAMES:
        assert _meta.list_archives(_meta.Flavor(game_id, "x", "x", "install"), {}) == []


def test_a_mods_archives_come_before_the_games(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, base = _configured("u7si", workspace, monkeypatch)
    patch = workspace / "game" / "mods" / "mymod" / "patch"
    (patch / "map0A").mkdir(parents=True)
    _flex(patch / "shapes.vga")
    _flex(patch / "map0A" / "u7ifix01")
    (patch / "readme.txt").write_text("not an archive", encoding="utf-8")
    mod = _meta.ModInfo("mymod", "My Mod", "mod", True, {"patch": patch})
    monkeypatch.setattr("titan.u7.mods.list_mods", lambda config, game_id: [mod])
    flavor = _meta.Flavor(
        "u7si", "mod:mymod", "My Mod", "mod", base.install, "exult",
        args={"game": "si", "mod": "mymod"},
    )  # fmt: skip
    found = _meta.list_archives(flavor, config)
    assert [(info.key, info.title) for info in found] == [
        ("mods/mymod/patch/shapes.vga", "shapes.vga"),
        ("STATIC/PALETTES.FLX", "PALETTES.FLX"),
        ("STATIC/SHAPES.VGA", "SHAPES.VGA"),
        ("STATIC/TEXT.FLX", "TEXT.FLX"),
        # Fixed objects last: a game has over a hundred.
        ("mods/mymod/patch/map0A/u7ifix01", "map0A/u7ifix01"),
        ("STATIC/U7IFIX0A", "U7IFIX0A"),
    ]
    assert found[0].notes == ("Sprites and ground tiles", "From My Mod")


def test_an_archive_without_entries_says_so_and_is_not_first(
    workspace: Path,
) -> None:
    config_path, config, flavor = _palette_install("u7bg", workspace)
    static = workspace / "game" / "STATIC"
    empty = U7FlexArchive()
    empty.records = []
    empty.save(str(static / "COMBOS.FLX"))
    _flex(static / "TEXT.FLX")
    found = _meta.list_archives(flavor, config)
    assert [info.title for info in found] == ["PALETTES.FLX", "TEXT.FLX", "COMBOS.FLX"]
    assert [info.notes[-1:] == ("Empty",) for info in found] == [False, False, True]


def test_a_file_that_cannot_be_read_is_listed_with_its_error(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("uw1", workspace, monkeypatch)

    def refuse(path: Path) -> None:
        raise PermissionError(f"no access: {path.name}")

    monkeypatch.setattr("titan._archive_list.identify", refuse)
    [info] = _meta.list_archives(flavor, config)
    assert (info.title, info.format, info.error) == (
        "LEV.ARK",
        "",
        "no access: LEV.ARK",
    )


# -- the commands --------------------------------------------------------------------------


def _run(config: Path, *argv: str):
    return CliRunner().invoke(app, ["--config", str(config), *argv])


def _options(game_id: str) -> list[str]:
    option = _meta.get_game(game_id).game_option  # type: ignore[union-attr]
    return ["--game", option] if option else []


@pytest.mark.parametrize("game_id", GAMES)
def test_the_listed_arguments_extract_the_archive(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As a front end runs it: the listed parameters, entry numbers put in ``entries``."""
    config_path, config, flavor = _configured(game_id, workspace, monkeypatch)
    group, name = _meta.archive_command(game_id)  # type: ignore[misc]
    results = workspace / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    for info in _meta.list_archives(flavor, config)[:2]:
        given = info.args["archive_format"]
        with open_archive(info.path, given or None) as archive:
            last = archive.entries[-1]
            expected = archive.read(last.index)
        argv = [group, name, info.args["file"], *_options(game_id)]
        argv += ["--archive-format", given] if given else []
        result = _run(config_path, *argv, "--entries", str(last.index))
        assert result.exit_code == 0, result.output
        folder, *files = json.loads(results.read_text(encoding="utf-8"))["outputs"]
        # Named after the place in the install, so two files of one name stay apart.
        assert Path(folder).is_dir() and folder.endswith(
            f"/{group}/exports/archive-extract/{info.path.relative_to(flavor.install.root).as_posix()}"  # type: ignore[union-attr]
        )
        assert [Path(f).read_bytes() for f in files if Path(f).is_file()] == [expected]


def test_archive_list_shows_archives_and_entries(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("u6", workspace, monkeypatch)
    result = _run(config, "u6", "archive-list")
    assert result.exit_code == 0 and "converse.a" in result.output
    assert "Books and signs" in result.output
    rows = json.loads(_run(config, "u6", "archive-list", "--format", "json").output)
    assert [(row["key"], row["format"], row["slots"]) for row in rows] == [
        ("BOOK.DAT", "library16", None),  # only reading it would tell
        ("converse.a", "library", None),
    ]
    # A listed archive's name is enough, and brings the format it's known to have.
    result = _run(config, "u6", "archive-list", "book.dat", "--format", "json")
    document = json.loads(result.output)
    assert document["format"] == "library16" and document["slots"] == 4
    assert [entry["index"] for entry in document["entries"]] == [0, 2, 3]
    result = _run(config, "u6", "archive-list", str(workspace / "game" / "BOOK.DAT"))
    assert "3 of 4 slots used" in result.output


def test_archive_commands_take_a_file_without_an_install(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, _ = _write("ark-uw2", workspace)
    config = workspace / "empty.toml"
    config.write_text("", encoding="utf-8")
    result = _run(config, "uw2", "archive-extract", str(path), "-o", "out")
    assert result.exit_code == 0, result.output
    assert "Extracted 3 entries" in result.output
    assert (workspace / "out" / "0002.bin").read_bytes() == FILES[2]
    assert _run(config, "uw2", "archive-list").exit_code == 78


def test_archive_extract_says_what_went_wrong(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("u7si", workspace, monkeypatch)
    extract_text = ["u7", "archive-extract", "TEXT.FLX", "--game", "si", "-o", "out"]
    for entries in ("9", "x", "", "3-1"):
        result = _run(config, *extract_text, "--entries", entries)
        assert result.exit_code == 2, result.output
    assert not (workspace / "out").exists()
    result = _run(config, *extract_text, "--entries", "0-1")
    assert result.exit_code == 0
    assert "Entry 1 is empty" in result.output and "Extracted 1 entry" in result.output
    for name in ("NOTHERE.FLX", str(workspace / "nowhere" / "TEXT.FLX")):
        result = _run(config, "u7", "archive-extract", name, "--game", "si")
        assert result.exit_code == 66, result.output
    assert _run(config, "u7", "archive-list", "--mod", "nope").exit_code == 2
    other = workspace / "notes.txt"
    other.write_text("not an archive", encoding="utf-8")
    assert _run(config, "u7", "archive-extract", str(other)).exit_code == 65


def test_archive_extract_reports_a_damaged_entry_and_writes_the_rest(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("uo", workspace, monkeypatch)
    path = workspace / "broken.uop"
    data = bytearray(_uop([("a", b"fine"), ("b", b"broken")]))
    struct.pack_into("<h", data, 28 + 12 + 34 + 32, 1)
    path.write_bytes(data)
    result = _run(config, "uo", "archive-extract", str(path), "-o", "out")
    assert result.exit_code == 65
    assert "entry 1 is damaged" in result.output
    assert "Extracted 1 entry" in result.output
    assert len(list((workspace / "out").iterdir())) == 1
