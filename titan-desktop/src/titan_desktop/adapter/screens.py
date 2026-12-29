"""What a page with a screen of its own lists: a flavor's maps, palettes, archives,
sprites, tiles, gumps, story pictures, fonts, 3D models, animations, sounds, music, what is placed on
its maps, its kinds of things, its places, and its texts.

titan gives each list (``titan._meta.list_maps``, ``list_palettes``, ...): items with a
title, notes, and the parameter values that make the page's titan command work on
that item. Everything the pages share works on :class:`Choice`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from titan_desktop.adapter.flavors import Flavor


@dataclass(frozen=True)
class Choice:
    """One item of a list."""

    key: str
    title: str
    # The command's parameter values for this item; "" = leave that one out, it would
    # choose another item.
    args: dict[str, str] = field(default_factory=dict)
    notes: tuple[str, ...] = ()

    def to_qml(self) -> dict:
        return {"key": self.key, "title": self.title, "notes": list(self.notes)}


@dataclass(frozen=True)
class Listing:
    """A list titan gave, and the values that make its command work on all of it."""

    items: tuple[Choice, ...] = ()
    all_args: dict[str, str] | None = None  # None = the command takes one at a time


# -- maps --------------------------------------------------------------------
def map_command(game_id: str) -> tuple[str, ...] | None:
    """The command that renders one of the game's maps, e.g. ``("u7", "map-render")``."""
    from titan import _meta

    return _meta.map_command(game_id) if _meta.get_game(game_id) else None


def map_options(game_id: str) -> tuple[str, ...]:
    """The map command's parameters worth offering first (titan's ``map_options``)."""
    from titan import _meta

    return _meta.map_options(game_id) if _meta.get_game(game_id) else ()


def maps(flavor: Flavor, config: dict) -> Listing:
    """The flavor's maps, in the game's order."""
    from titan import _meta

    return Listing(
        tuple(
            Choice(m.key, m.title, dict(m.args), tuple(m.notes))
            for m in _meta.list_maps(flavor.titan, config)
        )
    )


# -- palettes ----------------------------------------------------------------
@dataclass(frozen=True)
class PaletteChoice(Choice):
    """A palette with its colours (``titan._meta.PaletteInfo``), as ``#rrggbb``."""

    colors: tuple[str, ...] = ()
    roles: dict[int, str] = field(
        default_factory=dict
    )  # entries that aren't plain colours
    cycles: tuple[tuple[int, int, str], ...] = ()  # first entry, how many, name or ""
    frames: tuple[
        dict[int, str], ...
    ] = ()  # one round of the cycling: what each step changes
    frame_ms: int = 0  # 0 = titan doesn't know the speed
    error: str = ""  # why titan can't read it

    def to_qml(self) -> dict:
        return {**super().to_qml(), "error": self.error}

    def detail(self) -> dict:
        """Everything the swatch grid shows."""
        return {
            **self.to_qml(),
            "colors": list(self.colors),
            "roles": {str(index): role for index, role in self.roles.items()},
            "cycles": [
                {"start": start, "end": start + length - 1, "name": name}
                for start, length, name in self.cycles
            ],
            "frames": [
                {str(index): color for index, color in frame.items()}
                for frame in self.frames
            ],
            "frameMs": self.frame_ms,
        }


def hex_color(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def palette_command(game_id: str) -> tuple[str, ...] | None:
    """The command that exports the game's palettes, e.g. ``("u7", "palette-export")``."""
    from titan import _meta

    return _meta.palette_command(game_id) if _meta.get_game(game_id) else None


def palettes(flavor: Flavor, config: dict) -> Listing:
    """The flavor's palettes, in the game's order, with their colours."""
    from titan import _meta

    items = tuple(
        PaletteChoice(
            p.key,
            p.title,
            dict(p.args),
            tuple(p.notes),
            colors=tuple(map(hex_color, p.colors)),
            roles=dict(p.roles),
            cycles=tuple((c.start, c.length, c.name) for c in p.cycles),
            frames=tuple(
                {i: hex_color(rgb) for i, rgb in frame.items()} for frame in p.frames
            ),
            frame_ms=p.frame_ms,
            error=p.error,
        )
        for p in _meta.list_palettes(flavor.titan, config)
    )
    return Listing(
        items, _meta.all_palettes_args(flavor.titan, config) if len(items) > 1 else None
    )


# -- archives ----------------------------------------------------------------
TEXT_LIMIT = 64 * 1024  # how much of an entry a preview shows
HEX_LIMIT = 4 * 1024


@dataclass(frozen=True)
class ArchiveChoice(Choice):
    """A container file (``titan._meta.ArchiveInfo``)."""

    path: str = ""
    kind: str = ""  # what its format is called: "Flex", "Library"
    size: int = 0
    error: str = ""  # why titan can't read it

    def to_qml(self) -> dict:
        return {**super().to_qml(), "error": self.error}


@dataclass(frozen=True)
class Entry:
    number: int
    size: int  # bytes it takes in the file
    name: str = ""


@dataclass(frozen=True)
class ArchiveContents:
    slots: int = 0  # places for entries, used or not
    entries: tuple[Entry, ...] = ()


def size_text(size: int) -> str:
    """``"890 B"``, ``"12.4 KB"``, ``"290 MB"``."""
    if size < 1024:
        return f"{size} B"
    value, unit = size / 1024, "KB"
    if value >= 1024:
        value, unit = value / 1024, "MB"
    return f"{value:.1f} {unit}" if value < 100 else f"{value:,.0f} {unit}"


def archive_command(game_id: str) -> tuple[str, ...] | None:
    """The command that extracts an archive, e.g. ``("u7", "archive-extract")``."""
    from titan import _meta

    return _meta.archive_command(game_id) if _meta.get_game(game_id) else None


def archives(flavor: Flavor, config: dict) -> Listing:
    """The flavor's archives, a mod's before its game's."""
    from titan import _meta
    from titan.archives import ARCHIVE_FORMATS

    return Listing(
        tuple(
            ArchiveChoice(
                a.key,
                a.title,
                dict(a.args),
                tuple(a.notes),
                path=str(a.path),
                kind=ARCHIVE_FORMATS.get(a.format, ""),
                size=a.size,
                error=a.error,
            )
            for a in _meta.list_archives(flavor.titan, config)
        )
    )


def _open(archive: ArchiveChoice, *, names: bool):
    # Opened for each look and closed again: the game's files stay free to change.
    from titan.archives import open_archive

    return open_archive(
        archive.path, archive.args.get("archive_format") or None, names=names
    )


def archive_contents(archive: ArchiveChoice) -> ArchiveContents:
    """What's in *archive*. Takes a second or two for the largest (names)."""
    with _open(archive, names=True) as opened:
        return ArchiveContents(
            opened.slots, tuple(Entry(e.index, e.size, e.name) for e in opened.entries)
        )


def entries_text(numbers: Iterable[int]) -> str:
    """Entry numbers as the extract command takes them: ``"3,7-9"``."""
    from titan.archives import format_entries

    return format_entries(numbers)


def entry_preview(archive: ArchiveChoice, entry: Entry) -> dict:
    """What *entry* holds: its text, or its first bytes in hexadecimal."""
    from titan.archives import as_text, content_label

    with _open(archive, names=False) as opened:
        data = opened.read(entry.number)
        label = content_label(
            opened, next(e for e in opened.entries if e.index == entry.number), data
        )
    text = as_text(data) if label in ("", "Text") else None
    limit = HEX_LIMIT if text is None else TEXT_LIMIT
    size = size_text(len(data)) + (" unpacked" if len(data) > entry.size else "")
    return {
        "number": entry.number,
        "name": entry.name,
        "label": label,
        "size": size,
        "isText": text is not None,
        "error": "",
        "body": hex_dump(data[:limit]) if text is None else text[:limit],
        "narrow": hex_dump(data[:limit], 8) if text is None else "",
        "cut": f"The first {size_text(limit)}"
        if len(data if text is None else text) > limit
        else "",
    }


def hex_dump(data: bytes, width: int = 16) -> str:
    """*width* bytes a line: where, the bytes, and the same as text."""
    lines = []
    for at in range(0, len(data), width):
        row = data[at : at + width]
        text = "".join(chr(b) if 32 <= b < 127 else "." for b in row)
        lines.append(f"{at:06X}  {row.hex(' ').upper():<{width * 3 - 1}}  {text}")
    return "\n".join(lines)


# -- sprites, tiles, gumps, story pictures and fonts -------------------------
@dataclass(frozen=True)
class PictureSet(Choice):
    """A set of pictures (``titan._meta.PictureSetInfo``), to open with
    ``adapter.pictures.open_set``."""

    noun: str = (
        "sprite"  # what titan calls one picture of it ("tile", "texture", "character")
    )
    path: str = ""
    stamp: tuple[int, int] = (
        0,
        0,
    )  # the file's time and size: another one, read it again
    # Key of the palette it is drawn with; "" = it has colours of its own; one that isn't among
    # its palettes = each picture in the one the game shows it in.
    palette: str = ""
    palettes: tuple[PaletteChoice, ...] = ()  # what it can be drawn with instead
    open: Callable[[], Any] = field(default=lambda: None, repr=False, compare=False)


def _stamp(path: Path) -> tuple[int, int]:
    try:
        stat = path.stat()
    except OSError:
        return 0, 0
    return stat.st_mtime_ns, stat.st_size


def picture_command(game_id: str, subject: str) -> tuple[str, ...] | None:
    """The command that exports a set of *subject*, e.g. ``("u7", "sprite-export")`` for
    ``"sprites"``."""
    from titan import _meta

    return _meta.picture_command(game_id, subject) if _meta.get_game(game_id) else None


def pictures(flavor: Flavor, config: dict, subject: str) -> Listing:
    """The flavor's sets of *subject* (``"sprites"``, ``"tiles"``, ``"gumps"``, ``"scenes"``), the most useful
    first, or its ``"fonts"``."""
    from titan import _meta

    found = _meta.list_pictures(flavor.titan, config, subject)
    usable = (
        tuple(
            p
            for p in palettes(flavor, config).items
            if isinstance(p, PaletteChoice) and p.colors
        )
        if any(s.palette for s in found)
        else ()
    )

    return Listing(
        tuple(
            PictureSet(
                s.key,
                s.title,
                dict(s.args),
                tuple(s.notes),
                noun=s.noun,
                path=str(s.path),
                stamp=_stamp(s.path),
                palette=s.palette,
                palettes=usable if s.palette else (),
                open=s.open,
            )
            for s in found
        )
    )


# -- 3D models and animations -------------------------------------------------
@dataclass(frozen=True)
class ModelSet(Choice):
    """A set of 3D models (``titan._meta.ModelSetInfo``), to open with
    ``adapter.figures.open_models``."""

    noun: str = "model"  # what titan calls one of it ("piece")
    path: str = ""
    stamp: tuple[int, int] = (
        0,
        0,
    )  # the file's time and size: another one, read it again
    open: Callable[[], Any] = field(default=lambda: None, repr=False, compare=False)


@dataclass(frozen=True)
class AnimationSet(Choice):
    """A set of figures that move (``titan._meta.AnimationSetInfo``), to open with
    ``adapter.figures.open_animations``."""

    noun: str = "figure"  # what titan calls one of it ("creature", "cutscene")
    solid: bool = False  # they are 3D models, to be seen from any side
    path: str = ""
    stamp: tuple[int, int] = (0, 0)
    open: Callable[[], Any] = field(default=lambda: None, repr=False, compare=False)


def model_command(game_id: str) -> tuple[str, ...] | None:
    """The command that exports a set of 3D models, e.g. ``("u9", "modelset-export")``."""
    from titan import _meta

    return _meta.model_command(game_id) if _meta.get_game(game_id) else None


def models(flavor: Flavor, config: dict) -> Listing:
    """The flavor's sets of 3D models, the most useful first."""
    from titan import _meta

    return Listing(
        tuple(
            ModelSet(
                s.key,
                s.title,
                dict(s.args),
                tuple(s.notes),
                noun=s.noun,
                path=str(s.path),
                stamp=_stamp(s.path),
                open=s.open,
            )
            for s in _meta.list_models(flavor.titan, config)
        )
    )


def animation_command(game_id: str) -> tuple[str, ...] | None:
    """The command that exports a set of animations, e.g. ``("uo", "animset-export")``."""
    from titan import _meta

    return _meta.animation_command(game_id) if _meta.get_game(game_id) else None


def animations(flavor: Flavor, config: dict) -> Listing:
    """The flavor's sets of what moves, the most useful first."""
    from titan import _meta

    return Listing(
        tuple(
            AnimationSet(
                s.key,
                s.title,
                dict(s.args),
                tuple(s.notes),
                noun=s.noun,
                solid=s.solid,
                path=str(s.path),
                stamp=_stamp(s.path),
                open=s.open,
            )
            for s in _meta.list_animations(flavor.titan, config)
        )
    )


# -- sounds and music --------------------------------------------------------
@dataclass(frozen=True)
class SoundSet(Choice):
    """A set of sounds or songs (``titan._meta.SoundSetInfo``), to open with
    ``adapter.sounds.open_set``."""

    noun: str = "sound"  # what titan calls one of it ("recording", "song")
    path: str = ""
    stamp: tuple[int, int] = (
        0,
        0,
    )  # the file's time and size: another one, read it again
    mt32: bool = False  # music with the instrument numbers of that device
    open: Callable[[], Any] = field(default=lambda: None, repr=False, compare=False)


def sound_command(game_id: str, subject: str) -> tuple[str, ...] | None:
    """The command that exports a set of *subject*, e.g. ``("u7", "track-export")`` for
    ``"music"``."""
    from titan import _meta

    return _meta.sound_command(game_id, subject) if _meta.get_game(game_id) else None


def sounds(flavor: Flavor, config: dict, subject: str) -> Listing:
    """The flavor's sets of *subject* (``"sounds"``, ``"music"``)."""
    from titan import _meta

    return Listing(
        tuple(
            SoundSet(
                s.key,
                s.title,
                dict(s.args),
                tuple(s.notes),
                noun=s.noun,
                path=str(s.path),
                stamp=_stamp(s.path),
                mt32=s.mt32,
                open=s.open,
            )
            for s in _meta.list_sounds(flavor.titan, config, subject)
        )
    )


# -- what is on the maps, the people and monsters, the saves and flags, the kinds of things, the places
@dataclass(frozen=True)
class PlacedSet(Choice):
    """The objects, containers or eggs of one map, the game's people, schedules, monsters, flags,
    kinds of things or places, or one save (``titan._meta.PlacedSetInfo``), to open with
    ``adapter.placed.open_set``."""

    noun: str = "object"  # what titan calls a line of it ("container", "trigger", "person", "flag")
    units: str = ""  # what its places are in: "tiles", "world units", "metres"
    pictures: str = ""  # key of the set of sprites or tiles with its things' pictures; "" = there are none
    portraits: str = ""  # the same for the people's portraits
    path: str = ""
    stamp: tuple[int, ...] = (
        0,
        0,
    )  # the file's time and size, and the save's: others, read it again
    open: Callable[[], Any] = field(default=lambda: None, repr=False, compare=False)
    writer: Any = field(default=None, repr=False, compare=False)
    """Of a save's flags: titan's ``FlagWriter``, which writes a copy with others set; else ``None``."""


def _save_stamp(save: Path) -> tuple[int, int]:
    """As ``_stamp``. A save can be a folder, whose files change without it."""
    files = map(_stamp, save.iterdir()) if save.is_dir() else [_stamp(save)]
    times, sizes = zip(*files, (0, 0))
    return max(times), sum(sizes)


def placed_command(game_id: str, subject: str) -> tuple[str, ...] | None:
    """The command that exports a set of *subject*, e.g. ``("u7", "eggset-export")`` for
    ``"eggs"``."""
    from titan import _meta

    return _meta.placed_command(game_id, subject) if _meta.get_game(game_id) else None


def placed(flavor: Flavor, config: dict, subject: str, save: str = "") -> Listing:
    """The flavor's maps with their *subject* (``"objects"``, ``"containers"``, ``"eggs"``), its
    sets of people (``"npcs"``, ``"schedules"``, ``"monsters"``) or of ``"flags"``, as a new game
    starts or as it is in *save*; or its ``"saves"``, its ``"types"`` or its ``"places"``."""
    from titan import _meta

    found = _meta.list_placed(flavor.titan, config, subject, save or None)
    where = (
        _meta.resolve_save(
            flavor.game_id, save, _meta.flavor_config(flavor.titan, config)
        )
        if save
        else None
    )
    saved = _save_stamp(where) if where else ()
    stamp = _save_stamp if subject == "saves" else _stamp
    return Listing(
        tuple(
            PlacedSet(
                s.key,
                s.title,
                dict(s.args),
                tuple(s.notes),
                noun=s.noun,
                units=s.units,
                pictures=s.pictures,
                portraits=s.portraits,
                path=str(s.path),
                stamp=(*stamp(s.path), *saved),
                open=s.open,
                writer=s.writer,
            )
            for s in found
        )
    )


# -- what is written and said ------------------------------------------------
@dataclass(frozen=True)
class TextSet(Choice):
    """A set of books, names, conversations or scripts (``titan._meta.TextSetInfo``), to open with
    ``adapter.texts.open_set``."""

    noun: str = "text"  # what titan calls one of it ("book", "sign", "conversation")
    path: str = ""
    stamp: tuple[int, int] = (
        0,
        0,
    )  # the file's time and size: another one, read it again
    open: Callable[[], Any] = field(default=lambda: None, repr=False, compare=False)


def text_command(game_id: str, subject: str) -> tuple[str, ...] | None:
    """The command that exports a set of *subject*, e.g. ``("u7", "bookset-export")`` for
    ``"books"``."""
    from titan import _meta

    return _meta.text_command(game_id, subject) if _meta.get_game(game_id) else None


def texts(flavor: Flavor, config: dict, subject: str) -> Listing:
    """The flavor's sets of *subject* (``"books"``, ``"text"``, ``"conversations"``, ``"scripts"``)."""
    from titan import _meta

    return Listing(
        tuple(
            TextSet(
                s.key,
                s.title,
                dict(s.args),
                tuple(s.notes),
                noun=s.noun,
                path=str(s.path),
                stamp=_stamp(s.path),
                open=s.open,
            )
            for s in _meta.list_texts(flavor.titan, config, subject)
        )
    )
