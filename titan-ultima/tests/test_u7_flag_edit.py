"""Setting story flags in a new copy of an Ultima VII save (titan.u7.flag_edit) and
``titan u7 flags-set``."""

from __future__ import annotations

import io
import struct
import zipfile
from pathlib import Path

import pytest

from tests.test_palette_list import workspace as workspace
from tests.test_placed import _run, _u7_start
from tests.test_story import _game
from tests.test_u7_save_repack import _flex_save, _level2_group, _zip_save
from titan import _meta
from titan.errors import InvalidDataError, UnsupportedError
from titan.u7.flag_edit import FlagChange, game_of, next_save, read_flags, write_flags
from titan.u7.flavors import flavor_of_save
from titan.u7.save import U7Save

FLAGS = bytes([0, 1, 0, 1, 0, 0, 0, 0])
MEMBERS = [("npc.dat", b"people"), ("flaginit", FLAGS), ("identity", b"FORGE\r\n\x1a")]

SAVES = {
    "exult": _zip_save(MEMBERS, prefix=True),
    "exult, in groups": _zip_save(
        [("exult.ver", b"1"), ("GAMEDAT", _level2_group(MEMBERS))], prefix=True
    ),
    "exult, not packed": _flex_save(MEMBERS),
    "original": _flex_save([(name.upper(), data) for name, data in MEMBERS] + [None]),
}


# -- the save --------------------------------------------------------------------------------


@pytest.mark.parametrize("raw", SAVES.values(), ids=list(SAVES))
@pytest.mark.parametrize("title", [None, "After Trinsic"])
def test_only_the_flags_and_the_title_change(raw: bytes, title: str | None) -> None:
    before = U7Save.from_bytes(raw, strict=True)
    edit = write_flags(raw, {7: True, 1: False, 3: True}, title)
    after = U7Save.from_bytes(edit.data, strict=True)
    assert edit.asked == (
        FlagChange(1, 1, 0), FlagChange(3, 1, 1), FlagChange(7, 0, 1),
    )  # fmt: skip
    assert [change.flag for change in edit.changes] == [1, 7]
    assert read_flags(after).raw == bytes([0, 0, 0, 1, 0, 0, 0, 1])
    assert after.title == edit.title == (title or before.title)
    assert after.container_format == before.container_format
    kept = [m for m in before.members if m.name.casefold() != "flaginit"]
    assert [(m.name, m.data) for m in after.members if m.name.casefold() != "flaginit"] == [
        (m.name, m.data) for m in kept
    ]  # fmt: skip
    if before.container_format == "zip":
        comment = title.encode() if title else before.zip_comment
        assert after.zip_comment == comment
        with zipfile.ZipFile(io.BytesIO(edit.data[80:])) as archive:
            assert archive.testzip() is None and archive.comment == comment
    else:
        # Nothing moves, so it's the same file but for the title and two bytes.
        assert len(edit.data) == len(raw)
        there = [n for n in range(80, len(raw)) if raw[n] != edit.data[n]]
        assert len(there) == 2 and there[1] - there[0] == 6


def test_a_save_as_it_is() -> None:
    for raw in SAVES.values():
        edit = write_flags(raw, {1: True, 2: False})
        assert (edit.data, edit.changes) == (raw, ())
        assert read_flags(U7Save.from_bytes(raw)).set_flags == [1, 3]


def test_a_flag_that_is_on_keeps_its_value() -> None:
    raw = _flex_save([("flaginit", bytes([5, 5]))])
    edit = write_flags(raw, {0: True, 1: False})
    assert read_flags(U7Save.from_bytes(edit.data)).raw == bytes([5, 0])


def test_a_zip_without_a_comment_gets_none() -> None:
    edit = write_flags(_u7_start(flaginit=FLAGS), {0: True}, "New")
    after = U7Save.from_bytes(edit.data, strict=True)
    assert (after.title, after.zip_comment) == ("New", b"")


def test_what_cant_be_changed() -> None:
    raw = SAVES["original"]
    with pytest.raises(ValueError, match=r"no flag 8-9,12 \(its flags are 0 to 7\)"):
        write_flags(raw, {8: True, 9: False, 12: True, 3: True})
    with pytest.raises(InvalidDataError, match="no story flags"):
        write_flags(_flex_save([("npc.dat", b"x")]), {1: True})
    twice = _flex_save([("flaginit", FLAGS), ("FLAGINIT", FLAGS)])
    with pytest.raises(InvalidDataError, match="2 lists of story flags"):
        write_flags(twice, {1: True})
    with pytest.raises(InvalidDataError):
        write_flags(raw[:200], {1: True})
    for title in ("", "  ", "Caf\N{LATIN SMALL LETTER E WITH ACUTE}", "a\nb"):
        with pytest.raises(ValueError, match="plain letters"):
            write_flags(raw, {1: True}, title)
    with pytest.raises(ValueError, match="at most 79"):
        write_flags(raw, {1: True}, "a" * 80)
    assert write_flags(raw, {1: True}, "a" * 79).title == "a" * 79
    with pytest.raises(UnsupportedError, match="no place for a title"):
        write_flags(_zip_save(MEMBERS), {1: True}, "New")


def test_which_game_a_save_is_of() -> None:
    def of(identity: bytes | None, name: str = "") -> str | None:
        files = {} if identity is None else {"identity": identity}
        return game_of(U7Save.from_bytes(_u7_start(flaginit=FLAGS, **files)), name)

    assert (
        of(b"ULTIMA7\r\n") == "bg" and of(b"FORGE\r\n\r\n\x1a", "exult00si.sav") == "bg"
    )
    assert of(b"SILVER SEED\x1a") == "si" and of(b"SERPENT ISLE\n") == "si"
    assert of(b"mygame\n", "exult00dev.sav") is None and of(None) is None
    assert of(b"mymod\n", "Exult00SI.sav") == "si" and of(None, "GAME00.U7") is None


# -- where it goes ---------------------------------------------------------------------------


def test_the_next_free_slot(tmp_path: Path) -> None:
    save = tmp_path / "exult00bg.sav"
    for name in ("exult00bg.sav", "EXULT01BG.SAV", "exult03bg.sav", "exult02si.sav"):
        (tmp_path / name).write_bytes(b"")
    assert next_save(save).name == "exult02bg.sav"
    assert next_save(tmp_path / "exult02si.sav").name == "exult00si.sav"
    for number in range(9):
        (tmp_path / f"GAME{number:02}.U7").write_bytes(b"")
    assert next_save(tmp_path / "GAME03.U7") == tmp_path / "GAME09.U7"
    (tmp_path / "GAME09.U7").write_bytes(b"")
    with pytest.raises(ValueError, match="all 10 save slots"):
        next_save(tmp_path / "GAME03.U7")
    with pytest.raises(ValueError, match="isn't one of the game's save slots"):
        next_save(tmp_path / "backup.sav")


# -- the command -----------------------------------------------------------------------------


def test_flags_set(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config_path, config, _, save = _game("u7bg", workspace, monkeypatch)
    raw = save.read_bytes()

    def run(*argv: str) -> list[str]:
        result = _run(config_path, "u7", "flags-set", *argv)
        assert result.exit_code == 0, result.output
        return result.output.splitlines()

    new = save.with_name("exult01bg.sav")
    changes = [
        'exult00bg.sav "A save"',
        "      2  off -> on",
        "      5  on -> off    Met Iolo",
        "      6  off -> on    Set by Function 0900",
        "      9  already on   Flag 9",
    ]
    asked = (str(save), "--on", "2,6,9", "--off", "5")
    assert run(*asked, "--dry-run") == [*changes, f"Would write: {new}"]
    assert not new.exists()
    said = run(*asked, "--title", "Without Iolo")
    assert said[:6] == [*changes, f'Wrote: {new} "Without Iolo"'] and len(said) == 7
    assert save.read_bytes() == raw
    assert read_flags(U7Save.from_file(str(new))).set_flags == [2, 6, 9]
    # By its title, and to a place of one's own.
    own = workspace / "saves" / "mine.sav"
    assert f'Wrote: {own} "A save"' in run("a save", "--off", "9", "-o", str(own))
    assert read_flags(U7Save.from_file(str(own))).set_flags == [5]
    assert "no new save was written" in run(str(save), "--on", "5")[-1]
    found = flavor_of_save(save, config, "u7bg", "u7si")
    assert found is not None and found.game_id == "u7bg"
    assert flavor_of_save(own, config, "u7bg", "u7si") is None


def test_flags_set_says_whats_wrong(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_path, _, _, save = _game("u7bg", workspace, monkeypatch)
    broken = workspace / "broken.sav"
    broken.write_bytes(b"nonsense")
    other = workspace / "mine.sav"
    other.write_bytes(save.read_bytes())
    files = sorted(workspace.rglob("*"))
    for code, words, argv in (
        (2, "no flag 10", (str(save), "--on", "10")),
        (2, "flag 5 can't be both", (str(save), "--on", "5", "--off", "4-6")),
        (2, "with --on or --off", (str(save),)),
        (2, "not a number", (str(save), "--on", "five")),
        (2, "is a folder", (str(save.parent), "--on", "5")),
        (2, "no save called", ("nothing", "--on", "5")),
        (2, "is there already", (str(save), "--on", "1", "-o", str(save))),
        (2, "isn't one of the", (str(other), "--on", "1")),
        (2, "plain letters", (str(save), "--on", "1", "--title", "")),
        (65, "broken.sav", (str(broken), "--on", "1")),
    ):
        result = _run(config_path, "u7", "flags-set", *argv)
        assert result.exit_code == code, (argv, result.output)
        assert words in " ".join(result.output.replace("|", " ").split()), argv
    assert sorted(workspace.rglob("*")) == files


def test_flags_set_without_the_game(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An original save is enough: titan's own names are shown then."""
    monkeypatch.setattr("titan.u7.cli.flags.flavor_of_save", lambda *a: None)
    monkeypatch.setattr("titan.u7.cli.flags.list_flavors", lambda game_id: [])
    config = tmp_path / "titan.toml"
    config.write_text("", encoding="utf-8")
    save = tmp_path / "GAME00.U7"
    entries = [("IDENTITY", b"FORGE\r\n\x1a"), ("FLAGINIT", bytes(837))]
    save.write_bytes(_flex_save(entries))
    result = _run(config, "u7", "flags-set", str(save), "--on", "44,836")
    assert result.exit_code == 0, result.output
    assert "44  off -> on    Finnigan Asked" in result.output
    assert read_flags(U7Save.from_file(str(tmp_path / "GAME01.U7"))).set_flags == [
        44,
        836,
    ]
    assert (
        struct.unpack_from("<I", (tmp_path / "GAME01.U7").read_bytes(), 80)[0]
        == 0xFFFF1A00
    )


def test_the_commands_metadata() -> None:
    known = _meta.command_meta("u7", "flags-set")
    assert known is not None
    assert (known.subject, known.action, known.results) == ("flags", "edit", ("file",))
    assert known.params["save"] == "save" and known.params["output"] == "output-file"
