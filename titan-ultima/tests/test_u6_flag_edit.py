"""Copies of saves of Ultima VI and Martian Dreams with other story flags
(``titan.u6.flag_edit``), and saves that GOG's version keeps apart from the game's own folder."""

from __future__ import annotations

from functools import partial
from pathlib import Path

import pytest

from titan import _dos_saves, _meta
from titan._dos_saves import copy_save, next_folder
from titan._files import game_file
from titan.md.actor import MD_ACTOR_LAYOUT
from titan.se.actor import TALK_FLAGS
from titan.placed import FlagWriter
from titan.u6.flag_edit import flag_writer, switch_game_flag, switch_talk_flag
from titan.u6.flags import compare_flags
from titan.u6.gamestate import REQUIRED_SIZE
from titan.u6.object import SAVE_FILES, U6WorldObjects


def _save(folder: Path, *names: str) -> Path:
    """A save, or only the files *names* of one. Each block has other bytes after its end."""
    folder.mkdir(parents=True)
    for number, name in enumerate(SAVE_FILES):
        if not names or name in names:
            objlist = name == "OBJLIST"
            data = bytes(REQUIRED_SIZE) if objlist else bytes([0, 0, number])
            (folder / name).write_bytes(data)
    return folder


def _files(folder: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def _changes(before: Path, after: Path) -> list[str]:
    flags = [game_file(save, "OBJLIST").read_bytes() for save in (before, after)]
    return [str(change) for change in compare_flags(*flags)]


def test_a_copy_has_other_flags_and_nothing_else(tmp_path: Path) -> None:
    save = _save(tmp_path / "SAVEGAME")
    (save / "OBJBLKAA.TMP").write_bytes(b"left over")
    before = _files(save)
    writer = flag_writer(save, switch_talk_flag)
    assert (writer.title(), writer.longest_title) == ("", 0)
    assert writer.next_path() == tmp_path / "SAVEGAME.001"
    copy = writer.write({5 * 8: True, 5 * 8 + 7: True, 6 * 8: False}, "")
    assert copy == tmp_path / "SAVEGAME.001" and _files(save) == before
    assert _changes(save, copy) == [
        "actor 5 talk_flag bit 0 set",
        "actor 5 talk_flag bit 7 set",
    ]
    written = _files(copy)
    assert set(written) == set(SAVE_FILES)  # what the game left behind isn't in it
    assert all(written[name] == before[name] for name in SAVE_FILES[:-1])
    # The next one, of the copy, goes beside them both.
    again = flag_writer(copy, switch_talk_flag).write({5 * 8: False}, "")
    assert again.name == "SAVEGAME.002"
    assert _changes(save, again) == ["actor 5 talk_flag bit 7 set"]
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "SAVEGAME", "SAVEGAME.001", "SAVEGAME.002",
    ]  # fmt: skip


def test_the_games_own_flags(tmp_path: Path) -> None:
    writer = flag_writer(_save(tmp_path / "SAVEGAME"), switch_game_flag)
    copy = writer.write({0x1A: True, 0x15: True}, "")
    assert _changes(tmp_path / "SAVEGAME", copy) == [
        "quest_flag changed 0 -> 1",
        "gargish_flag changed 0 -> 1",
    ]


def test_martian_dreams_has_its_flags_elsewhere(tmp_path: Path) -> None:
    """In the same file: flag 2 of person 115, the power, is a bit of byte 0x1964."""
    save = _save(tmp_path / "SAVEGAME")
    before = bytes(range(251)) * 30
    (save / "OBJLIST").write_bytes(before)
    switch = partial(switch_talk_flag, tables=(MD_ACTOR_LAYOUT.talk_flags,))
    for on in (True, False):
        copy = flag_writer(save, switch).write({115 * 8 + 2: on}, "")
        after = (copy / "OBJLIST").read_bytes()
        expected = before[0x1964] | 4 if on else before[0x1964] & ~4
        assert after == before[:0x1964] + bytes([expected]) + before[0x1965:]


def test_savage_empire_has_two_bytes_of_flags_for_everyone(tmp_path: Path) -> None:
    save = _save(tmp_path / "SAVEGAME")
    before = bytes(range(251)) * 30
    (save / "OBJLIST").write_bytes(before)
    switch = partial(switch_talk_flag, tables=TALK_FLAGS)
    for flag, at in ((2, 0x18F1 + 40), (10, 0x12F1 + 40)):
        bit = 1 << 2
        for on in (True, False):
            copy = flag_writer(save, switch).write({40 * 16 + flag: on}, "")
            after = (copy / "OBJLIST").read_bytes()
            expected = before[at] | bit if on else before[at] & ~bit
            assert after == before[:at] + bytes([expected]) + before[at + 1 :]


def test_what_cannot_be_written_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    save = _save(tmp_path / "SAVEGAME")
    talk = flag_writer(save, switch_talk_flag)

    def refused(writer: FlagWriter, values: dict, title: str = "") -> None:
        with pytest.raises((ValueError, OSError)):
            writer.write(values, title)
        assert [path.name for path in tmp_path.iterdir()] == ["SAVEGAME"]

    refused(talk, {256 * 8: True})
    refused(talk, {-1: True})
    refused(talk, {5: True}, "A title")
    refused(flag_writer(save, switch_game_flag), {5: True})
    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", lambda *_: (_ for _ in ()).throw(OSError("no")))
        refused(talk, {5: True})
    with monkeypatch.context() as patch:
        patch.setattr(_dos_saves, "_COPIES", 0)
        refused(talk, {5: True})
    (save / "OBJBLKBB").unlink()
    refused(talk, {5: True})


def test_a_copy_never_goes_over_another_folder(tmp_path: Path) -> None:
    (tmp_path / "savegame.001").mkdir()
    save = _save(tmp_path / "SAVEGAME")
    assert next_folder(save).name == "SAVEGAME.002"
    assert next_folder(tmp_path / "SAVEGAME.old").name == "SAVEGAME.002"
    with pytest.raises(FileExistsError):
        copy_save({"OBJLIST": b""}, tmp_path / "SAVEGAME")
    assert len(_files(save)) == len(SAVE_FILES)
    assert len(list(tmp_path.iterdir())) == 2


# -- GOG's version ---------------------------------------------------------------------------


@pytest.mark.parametrize("inside", ["", "MARTIAN"])
def test_a_save_of_gogs_version_is_found_and_whole(tmp_path: Path, inside: str) -> None:
    """The game there writes only what changed, into a folder laid over its own."""
    base = tmp_path / inside
    config = {"md": {"game": {"base": base.as_posix()}}}
    own = _save(base / "SAVEGAME")
    (tmp_path / "cloud_saves").mkdir()
    assert [save.path for save in _meta.list_saves("md", config)] == [own]
    kept = _save(tmp_path / "cloud_saves" / inside / "SAVEGAME", "OBJLIST", "OBJBLKBA")
    (kept / "OBJBLKBA").write_bytes(b"\0\0new")
    found = _meta.list_saves("md", config)
    assert [(save.path, save.name) for save in found] == [
        (kept, "GOG cloud save"),
        (own, ""),
    ]
    assert game_file(kept, "OBJBLKBA") == kept / "OBJBLKBA"
    assert game_file(kept, "OBJBLKAB") == own / "OBJBLKAB"
    assert game_file(kept, "NOTHING") == kept / "NOTHING"
    assert len(U6WorldObjects.from_savegame(kept).surface_objects) == 64

    copy = flag_writer(kept, switch_talk_flag).write({40: True}, "")
    assert copy == kept.with_name("SAVEGAME.001")
    expected = {**_files(own), "OBJBLKBA": b"\0\0new"}
    del expected["OBJLIST"]
    assert {n: d for n, d in _files(copy).items() if n != "OBJLIST"} == expected
    assert [save.path for save in _meta.list_saves("md", config)] == [kept, copy, own]


def test_copies_are_listed_with_the_save(tmp_path: Path) -> None:
    config = {"u6": {"game": {"base": tmp_path.as_posix()}}}
    for name in ("SAVEGAME.002", "SAVEGAME - before the shrine", "Savegame", "OTHER"):
        _save(tmp_path / name, "OBJLIST")
    (tmp_path / "SAVEGAME.003").mkdir()  # nothing in it
    (tmp_path / "SAVEGAME.txt").write_bytes(b"")
    assert [save.path.name for save in _meta.list_saves("u6", config)] == [
        "Savegame", "SAVEGAME - before the shrine", "SAVEGAME.002",
    ]  # fmt: skip
    config["u6"]["paths"] = {"savegame": "cloud_saves/SAVEGAME"}  # as somebody set it
    assert _meta.list_saves("u6", config) == []
    _save(tmp_path / "cloud_saves" / "SAVEGAME", "OBJLIST")
    [save] = _meta.list_saves("u6", config)
    assert save.name == "GOG cloud save" and save.slot == str(save.path)
