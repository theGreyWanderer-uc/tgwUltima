"""A copy of an Ultima VII save in which some story flags are set or cleared.

Both the original games' saves (``GAMEnn.U7``) and Exult's (``exultNN<bg|si>.sav``) hold the
flags in ``flaginit``, a byte for each. The original programs stop loading unless that file is
as long as the one a new game starts with, so its length never changes here, and everything
else in the save stays as it was, byte for byte (:func:`titan.u7.save_repack.repack_u7_save`).
Both take a save's title for their menus from its first 80 bytes; Exult also writes it as the
ZIP archive's comment.
"""

from __future__ import annotations

__all__ = [
    "FlagChange",
    "FlagEdit",
    "flag_writer",
    "game_of",
    "next_save",
    "read_flags",
    "write_flags",
]

import hashlib
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Optional

from titan.archives import format_entries
from titan.errors import InvalidDataError, UnsupportedError
from titan.placed import FlagWriter
from titan.u7.edit_plans import write_new_u7_output
from titan.u7.save import U7GlobalFlags, U7Identity, U7Save
from titan.u7.save_container import U7SaveMember
from titan.u7.save_repack import U7SaveReplacement, repack_u7_save
from titan.u7.save_repack_zip import u7_save_zip_start

TITLE_SIZE = 80
_ZIP_END = b"PK\x05\x06"
_SLOT = re.compile(r"(exult|game)(\d{2,})([a-z]*)(\.sav|\.u7)", re.IGNORECASE)
_DOS_SLOTS = 10
"""How many saves the original games' menus have."""
_IDENTITIES = {
    "ULTIMA7": "bg",
    "FORGE": "bg",
    "SERPENT ISLE": "si",
    "SILVER SEED": "si",
}


@dataclass(frozen=True)
class FlagChange:
    """One flag that was asked for."""

    flag: int
    before: int
    after: int


@dataclass(frozen=True)
class FlagEdit:
    """The new save, not written anywhere yet."""

    data: bytes = field(repr=False)
    title: str
    asked: tuple[FlagChange, ...]
    """Every flag that was asked for, by number."""

    @property
    def changes(self) -> tuple[FlagChange, ...]:
        """Those that weren't so already."""
        return tuple(flag for flag in self.asked if flag.before != flag.after)


def _flag_member(save: U7Save) -> U7SaveMember:
    found = [m for m in save.members if m.name.casefold() == "flaginit"]
    if len(found) != 1:
        raise InvalidDataError(
            "there are no story flags in it"
            if not found
            else f"it has {len(found)} lists of story flags, not one"
        )
    return found[0]


def read_flags(save: U7Save) -> U7GlobalFlags:
    """The story flags in *save*."""
    return U7GlobalFlags.from_bytes(_flag_member(save).data)


def game_of(save: U7Save, file_name: str = "") -> Optional[str]:
    """Which game *save* is of, ``"bg"`` or ``"si"``, as its ``identity`` says or else its
    *file_name*; ``None`` for a game made with Exult."""
    identity = U7Identity.from_bytes(save.get_data("identity") or b"").game.upper()
    match = _SLOT.fullmatch(file_name)
    named = match[3].casefold() if match else ""
    return _IDENTITIES.get(identity, named if named in ("bg", "si") else None)


def _retitled(data: bytes, title: str) -> bytes:
    """*data*, a save, with *title* in the games' menus."""
    text = title.strip()
    if not text or not text.isascii() or not text.isprintable():
        raise ValueError("a save's title needs plain letters, digits and signs")
    if len(text) >= TITLE_SIZE:
        raise ValueError(f"a save's title has at most {TITLE_SIZE - 1} letters")
    stored = text.encode("ascii")
    zipped = data[80:84] != struct.pack("<I", 0xFFFF1A00)
    if not zipped:
        return stored.ljust(TITLE_SIZE, b"\0") + data[TITLE_SIZE:]
    if u7_save_zip_start(data) != TITLE_SIZE:
        raise UnsupportedError("this save has no place for a title")
    # The archive's end record: its last two bytes are the comment's length.
    end = data.rfind(_ZIP_END)
    size = struct.unpack_from("<H", data, end + 20)[0]
    if size:
        rest = data[end + 22 + size :]
        data = data[: end + 20] + struct.pack("<H", len(stored)) + stored + rest
    return stored.ljust(TITLE_SIZE, b"\0") + data[TITLE_SIZE:]


def write_flags(
    data: bytes, values: Mapping[int, bool], title: Optional[str] = None
) -> FlagEdit:
    """The save *data* with the flags *values* names set or cleared, and called *title* if
    that is given. ``ValueError`` for a flag the save has no place for."""
    save = U7Save.from_bytes(data, strict=True)
    member = _flag_member(save)
    beyond = [number for number in values if not 0 <= number < len(member.data)]
    if beyond:
        raise ValueError(
            f"the save has no flag {format_entries(beyond)} (its flags are "
            f"0 to {len(member.data) - 1})"
        )
    flags = bytearray(member.data)
    asked = []
    for number in sorted(values):
        before = flags[number]
        if bool(before) != values[number]:
            flags[number] = int(values[number])
        asked.append(FlagChange(number, before, flags[number]))
    changed = repack_u7_save(
        data,
        [
            U7SaveReplacement(
                (member.index,), bytes(flags), hashlib.sha256(member.data).hexdigest()
            )
        ],
    ).data
    if title is not None:
        changed = _retitled(changed, title)
    edit = FlagEdit(changed, title.strip() if title else save.title, tuple(asked))
    _check(save, edit)
    return edit


def _check(before: U7Save, edit: FlagEdit) -> None:
    """Read the new save back: only the flags that were asked for may differ."""
    after = U7Save.from_bytes(edit.data, strict=True)
    flags = bytearray(_flag_member(before).data)
    for change in edit.asked:
        flags[change.flag] = change.after
    expected = [
        (m.name, bytes(flags) if m.name.casefold() == "flaginit" else m.data)
        for m in before.members
    ]
    if (
        [(m.name, m.data) for m in after.members] != expected
        or after.container_format != before.container_format
        or after.title != edit.title
    ):
        raise InvalidDataError("the new save would not be the same but for the flags")


def next_save(path: Path) -> Path:
    """The first free slot beside the save at *path*, named as its game names them."""
    match = _SLOT.fullmatch(path.name)
    if match is None:
        raise ValueError(
            f"{path.name} isn't one of the game's save slots; say where to write the new save"
        )
    start, digits, game, extension = match.groups()
    slots = _DOS_SLOTS if start.casefold() == "game" else 10 ** len(digits)
    taken = {other.name.casefold() for other in path.parent.iterdir()}
    for number in range(slots):
        name = f"{start}{number:0{len(digits)}}{game}{extension}"
        if name.casefold() not in taken:
            return path.with_name(name)
    raise ValueError(
        f"all {slots} save slots in {path.parent} are taken; say where to write the new save"
    )


def write_save(path: Path, edit: FlagEdit) -> None:
    """Write *edit* to *path*, which mustn't exist yet, and see that it arrived."""
    write_new_u7_output(path, edit.data)
    if path.read_bytes() != edit.data:
        raise OSError(f"{path}: not written as it should be")


def flag_writer(path: Path) -> FlagWriter:
    """What writes copies of the save at *path* for a front end."""

    def write(values: Mapping[int, bool], title: str) -> Path:
        edit = write_flags(path.read_bytes(), values, title)
        target = next_save(path)
        write_save(target, edit)
        return target

    original = path.suffix.casefold() == ".u7"
    return FlagWriter(
        path,
        lambda: U7Save.from_file(str(path)).title.strip(),
        lambda: next_save(path),
        write,
        TITLE_SIZE - 1,
        "Load it from the game's list of saves. "
        "Going on with the last game still takes the old one.",
        "Changed saves have been tried in Exult, but not in the original game yet. "
        "The old save stays as it is, so nothing is lost."
        if original
        else "",
    )
