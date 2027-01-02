"""Open any archive titan knows, the same way for every game.

An archive is one file holding many entries: Ultima VII's and VIII's Flex files,
Ultima IX's FLX, Ultima VI's and Martian Dreams' libraries, the Underworlds' ARK,
Ultima Online's UOP, Dungeon Siege's tanks and Akalabeth's datafile. Each game keeps its own reader
(:class:`titan.protocols.IndexedArchive` and friends); :func:`open_archive` finds
the right one and gives its entries a number, a size and, where the archive or
titan knows one, a name.

Example::

    from titan.archives import open_archive

    with open_archive("STATIC/U8SHAPES.FLX") as archive:
        for entry in archive.entries:
            print(entry.index, entry.size, entry.name)
        data = archive.read(150)
"""

from __future__ import annotations

__all__ = [
    "ARCHIVE_FORMATS",
    "Archive",
    "ArchiveEntry",
    "as_text",
    "content_label",
    "extract",
    "format_entries",
    "identify",
    "open_archive",
    "parse_entries",
]

import mmap
import re
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Iterable, Optional, Sequence, cast

from titan.errors import InvalidDataError, TitanError

ARCHIVE_FORMATS: dict[str, str] = {
    "flex": "Flex",
    "flx": "FLX",
    "library": "Library",
    "library16": "Library",
    "ark": "ARK",
    "uop": "UOP",
    "tank": "Tank",
    "allegro": "Datafile",
}
"""``{format id: what to call it}``. ``library16`` is a library with 16-bit offsets,
which only Ultima VI's ``BOOK.DAT`` is; a file doesn't say so itself."""

_TABLE = 0x80  # where a Flex's and an FLX's directory starts
_LIBRARY_LIMIT = 4 << 20
_PACKED_LIMIT = 256 << 10
"""Larger files aren't tried as libraries, or as compressed ones: telling means
reading, or decompressing, all of it. Ultima VI's largest is 82 KB."""


@dataclass(frozen=True)
class ArchiveEntry:
    """One entry that holds something; empty slots aren't listed."""

    index: int
    """Its slot, or its place in the file for a format without slots (UOP, tanks)."""
    size: int
    """Bytes it takes in the file; more once read, where the format compresses."""
    name: str = ""
    """Its name or ``/``-separated path in the archive, or ``""``."""


class Archive:
    """One open archive. Use as a context manager, or :meth:`close` it: a large one
    is read from disk as needed."""

    def __init__(
        self,
        path: Path,
        archive_format: str,
        slots: int,
        entries: Iterable[ArchiveEntry],
        read: Callable[[int], bytes | None],
        file_name: Callable[[ArchiveEntry, bytes], str],
        close: Callable[[], None] = lambda: None,
        source: Any = None,
    ) -> None:
        self.path = path
        self.format = archive_format
        self.slots = slots
        """Number of slots, used or not."""
        self.entries: tuple[ArchiveEntry, ...] = tuple(entries)
        self._read = read
        self._file_name = file_name
        self._close = close
        self._source = source  # the format's own reader

    def __enter__(self) -> Archive:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._close()

    def read(self, index: int) -> bytes:
        """Entry *index*'s bytes as the game uses them, ``b""`` for an empty slot.
        ``IndexError`` outside the archive, ``InvalidDataError`` for a damaged entry."""
        if not 0 <= index < self.slots:
            raise IndexError(
                f"{self.path.name} has no entry {index} (0-{self.slots - 1})"
            )
        try:
            return self._read(index) or b""
        except TitanError:
            raise
        except (zlib.error, struct.error, IndexError, ValueError) as error:
            raise InvalidDataError(
                f"{self.path.name}: entry {index} is damaged ({error})"
            ) from error

    def file_name(self, entry: ArchiveEntry, data: bytes) -> str:
        """The relative path :func:`extract` writes *entry* to: what the game's own pack
        command expects (``0012.shp``, ``00012.bin``), or its path in the archive."""
        return self._file_name(entry, data)


# -- telling formats apart ----------------------------------------------------


def _library_offset(data: bytes, start: int, width: int) -> int:
    """The first item's offset if *data* starts with a plausible library table, else 0."""
    mask = 0xFFFFFF if width == 4 else 0xFFFF
    limit = min(len(data), start + 8192 * width)
    for at in range(start, limit - width + 1, width):
        offset = int.from_bytes(data[at : at + width], "little") & mask
        if offset:
            fits = offset > start and (offset - start) % width == 0
            return offset if fits and at < offset <= len(data) else 0
    return 0


def _library_data(path: Path, size: int) -> tuple[bytes, bool] | None:
    """A library's bytes, and whether they start with their size; ``None`` if the file
    isn't one that says so. Ultima VI's pictures are LZW-compressed as a whole."""
    from titan.u6.lzw import U6Lzw

    if not 8 <= size <= _LIBRARY_LIMIT:
        return None
    with open(path, "rb") as stream:
        head = stream.read(8)
        sized = int.from_bytes(head[:4], "little") == size
        if not sized and not (size <= _PACKED_LIMIT and U6Lzw.is_valid(head)):
            return None
        data = head + stream.read()
    if not sized:
        try:
            data = U6Lzw.decompress_buffer(data)
        except (ValueError, IndexError, KeyError):
            return None  # not LZW after all
        if int.from_bytes(data[:4], "little") != len(data):
            return None
    return (data, True) if _library_offset(data, 4, 4) else None


def _ark_slots(head: bytes, path: Path, size: int) -> int:
    """How many blocks an ARK declares, or 0 if *path* isn't one of either game."""
    count = int.from_bytes(head[:2], "little")
    if not count:
        return 0
    with open(path, "rb") as stream:
        table = stream.read(min(size, 6 + count * 16))
    offsets = [
        int.from_bytes(table[at : at + 4], "little")
        for at in range(2, min(len(table) - 3, 2 + count * 4), 4)
    ]
    used = [offset for offset in offsets if offset]
    if len(offsets) == count and used:  # Ultima Underworld: offsets, then the data
        if min(used) == 2 + count * 4 and max(used) <= size:
            return count
    if len(table) != 6 + count * 16:
        return 0
    first, _flags, sizes, _room = (  # Underworld II: four tables
        struct.unpack_from(f"<{count}I", table, 6 + count * 4 * part)
        for part in range(4)
    )
    blocks = [(at, length) for at, length in zip(first, sizes) if at and length]
    fits = all(len(table) <= at and at + length <= size for at, length in blocks)
    return count if blocks and fits else 0


def identify(path: str | Path) -> tuple[str, int] | None:
    """``(format id, number of slots)`` of the archive at *path*, or ``None`` if titan
    doesn't recognize one. Reads the header only, except for a library's.

    Ultima VI's plain libraries (``CONVERSE.A``, ``BOOK.DAT``) carry no mark of their
    own, so they aren't recognized: :func:`open_archive` takes the format for them.
    A lone Ultima VII shape is built like a library of its frames, and is taken for one.
    """
    path = Path(path)
    size = path.stat().st_size
    with open(path, "rb") as stream:
        head = stream.read(_TABLE)
        if head[:8] == b"DSigTank" and len(head) >= 28:
            stream.seek(struct.unpack_from("<I", head, 16)[0])
            count = stream.read(4)
            return ("tank", struct.unpack("<I", count)[0]) if len(count) == 4 else None
    from titan.akalabeth.datafile import count_objects

    if (objects := count_objects(head)) is not None:
        return "allegro", objects
    if head[:4] == b"MYP\0" and len(head) >= 28:
        return "uop", struct.unpack_from("<I", head, 24)[0]

    def slots_fit(count: int) -> bool:
        """Whether *count* slots fit the file and the first one used points into it:
        other files can pass a Flex's or FLX's thin signature."""
        end = _TABLE + count * 8
        if end > size:
            return False
        with open(path, "rb") as stream:
            stream.seek(_TABLE)
            table = stream.read(count * 8)
        used = (slot for slot in struct.iter_unpack("<II", table) if all(slot))
        offset, length = next(used, (end, 0))
        return end <= offset and offset + length <= size

    if len(head) == _TABLE:
        from titan.flex import FlexArchive
        from titan.u9.flx_archive import FORMAT_VERSION

        slots, version = struct.unpack_from("<2I", head, 0x50)
        if FlexArchive._validate_header(head):
            # Its count is where an FLX has its version.
            return ("flex", version) if slots_fit(version) else None
        if version == FORMAT_VERSION and slots_fit(slots):
            return "flx", slots
    library = _library_data(path, size)
    if library:
        return "library", (_library_offset(library[0], 4, 4) - 4) // 4
    slots = _ark_slots(head, path, size)
    return ("ark", slots) if slots else None


# -- one opener per format ----------------------------------------------------


def _open_flex(path: Path) -> Archive:
    from titan.flex import FlexArchive, get_extension_for_flex

    archive = FlexArchive.from_file(str(path))

    def file_name(entry: ArchiveEntry, data: bytes) -> str:
        stem = FlexArchive._safe_filename(entry.name) if entry.name else ""
        stem = f"{entry.index:04d}_{stem}" if stem else f"{entry.index:04d}"
        return stem + get_extension_for_flex(path.name, data)

    return Archive(
        path,
        "flex",
        archive.entry_count,
        (
            ArchiveEntry(index, len(record), archive.get_record_name(index))
            for index, record in enumerate(archive.records)
            if record
        ),
        archive.read,
        file_name,
        source=archive,
    )


def _open_flx(path: Path) -> Archive:
    from titan.u9.flx_archive import U9FlxArchive

    # Up to 300 MB: mapped, not read.
    stream = open(path, "rb")
    try:
        data = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
    except (OSError, ValueError) as error:
        stream.close()
        raise InvalidDataError(f"{path}: not an FLX archive") from error

    def close() -> None:
        data.close()
        stream.close()

    try:
        archive = U9FlxArchive(cast(bytes, data))
    except BaseException:
        close()
        raise
    return Archive(
        path,
        "flx",
        archive.entry_count,
        (
            ArchiveEntry(entry.index, entry.length)
            for entry in archive.entries
            if entry.is_used
        ),
        archive.read,
        lambda entry, _data: f"{entry.index:05d}.bin",
        close,
    )


def _open_library(path: Path, width: int = 4) -> Archive:
    from titan.u6.lib import U6Library

    known = _library_data(path, path.stat().st_size) if width == 4 else None
    data, sized = known or (path.read_bytes(), False)
    if not known and not _library_offset(data, 0, width):
        raise InvalidDataError(f"{path}: not an Ultima VI library")
    archive = U6Library(data, entry_size=width, has_size_header=sized)
    return Archive(
        path,
        "library" if width == 4 else "library16",
        archive.entry_count,
        (ArchiveEntry(item.index, item.size) for item in archive.items if item.size),
        archive.read,
        lambda entry, _data: f"{entry.index:04d}_{path.name}.bin",
    )


_LEVEL_BLOCKS = {
    # Ultima Underworld: nine levels, one kind of block after another.
    135: (9, ("map", "animations", "textures", "automap", "map notes")),
    # Underworld II: 80 level slots.
    320: (80, ("map", "textures", "automap", "map notes")),
}
"""Blocks in ``LEV.ARK`` -> how many levels, and what each run of blocks holds."""


def _open_ark(path: Path) -> Archive:
    from titan.uw1.ark import UW1ArkArchive
    from titan.uw2.ark import ArkArchive

    sizes: dict[int, int]
    try:
        first = UW1ArkArchive.from_file(path)
        source: Any = first
        sizes = {block.index: block.size for block in first.blocks}
    except InvalidDataError:
        source = ArkArchive.from_file(path)
        sizes = {b.index: b.data_size if b.available else 0 for b in source.blocks}
    levels, kinds = _LEVEL_BLOCKS.get(source.entry_count, (1, ()))
    if path.name.casefold() != "lev.ark":
        kinds = ()

    def name(index: int) -> str:
        kind = index // levels
        return f"level {index % levels + 1} {kinds[kind]}" if kind < len(kinds) else ""

    def file_name(entry: ArchiveEntry, _data: bytes) -> str:
        suffix = "_" + entry.name.replace(" ", "_") if entry.name else ""
        return f"{entry.index:04d}{suffix}.bin"

    return Archive(
        path,
        "ark",
        source.entry_count,
        (
            ArchiveEntry(index, size, name(index))
            for index, size in sizes.items()
            if size
        ),
        source.read,
        file_name,
    )


_UOP_NAMES = {
    # Archive -> its entries' paths, for those titan's readers know, and how many to try.
    "animationsequence": ("build/animationsequence/{0:08d}.bin", 4096),
    "multicollection": ("build/multicollection/{0:06d}.bin", 0x4000),
}


def _uop_names(path: Path) -> tuple[str, int]:
    stem = path.stem.lower()
    if stem in _UOP_NAMES:
        return _UOP_NAMES[stem]
    if stem.startswith("map") and stem.endswith("legacymul"):
        # A "map0x" file keeps the unsuffixed name inside.
        stem = re.sub(r"x(?=legacymul$)", "", stem)
        return f"build/{stem}/{{0:08d}}.dat", 4096
    if stem == "soundlegacymul":
        return f"build/{stem}/{{0:08d}}.dat", 0x1000
    if stem.endswith("legacymul"):
        return f"build/{stem}/{{0:08d}}.tga", 0x14000
    return "", 0


def _open_uop(path: Path, names: bool = True) -> Archive:
    from titan.uo.uop import UOPArchive, hash_uop_path

    archive = UOPArchive(path)
    pattern, tries = _uop_names(path) if names else ("", 0)
    virtual = (pattern.format(number) for number in range(tries))
    known = {hash_uop_path(name): name for name in virtual}
    entries = [
        ArchiveEntry(index, entry.compressed_length, known.get(entry.path_hash, ""))
        for index, entry in enumerate(archive.entries)
    ]
    # The file's own order means nothing.
    entries.sort(key=lambda entry: (not entry.name, entry.name))
    return Archive(
        path,
        "uop",
        len(archive.entries),
        entries,
        lambda index: archive.read_entry(archive.entries[index]),
        lambda entry, _data: (
            entry.name or f"{archive.entries[entry.index].path_hash:016x}.bin"
        ),
    )


def _open_tank(path: Path) -> Archive:
    from titan.dungeon_siege.tank import Tank

    tank = Tank(path)
    files = list(tank.entries.values())
    return Archive(
        path,
        "tank",
        len(files),
        (
            ArchiveEntry(
                index,
                sum(packed + extra for _size, packed, extra, _at in file.chunks)
                if file.chunks
                else file.size,
                file.path,
            )
            for index, file in enumerate(files)
        ),
        lambda index: tank.read(files[index].path),
        lambda entry, _data: entry.name,
        tank.close,
    )


_ALLEGRO_FONT = "FONT"


def _open_allegro(path: Path) -> Archive:
    from titan.akalabeth.datafile import Datafile

    objects = Datafile.from_file(path).objects

    def file_name(entry: ArchiveEntry, data: bytes) -> str:
        extension = "bin"
        if objects[entry.index].kind != _ALLEGRO_FONT and as_text(data) is not None:
            extension = "txt"
        return f"{entry.index:04d}_{entry.name}.{extension}"

    return Archive(
        path,
        "allegro",
        len(objects),
        (
            ArchiveEntry(index, len(one.data), one.name)
            for index, one in enumerate(objects)
            if one.data
        ),
        lambda index: objects[index].data,
        file_name,
        source=objects,
    )


_OPENERS: dict[str, Callable[[Path], Archive]] = {
    "flex": _open_flex,
    "flx": _open_flx,
    "library": _open_library,
    "library16": lambda path: _open_library(path, 2),
    "ark": _open_ark,
    "uop": _open_uop,
    "tank": _open_tank,
    "allegro": _open_allegro,
}


def open_archive(
    path: str | Path, archive_format: Optional[str] = None, *, names: bool = True
) -> Archive:
    """The archive at *path*, in the format named (from :data:`ARCHIVE_FORMATS`) or
    the one titan recognizes. ``InvalidDataError`` when it isn't an archive.

    UOP files hold only hashes of their entries' names; finding the names takes a
    second or two for the largest. ``names=False`` skips it, to read an entry whose
    number is known.
    """
    path = Path(path)
    if archive_format is None:
        found = identify(path)
        # A plain Ultima VI library is only told by its table making sense.
        archive_format = found[0] if found else "library"
        if not found:
            data = path.read_bytes() if path.stat().st_size <= _LIBRARY_LIMIT else b""
            if not _plain_library(data):
                raise InvalidDataError(f"{path}: not an archive titan knows")
    if archive_format not in _OPENERS:
        raise ValueError(f"unknown archive format: {archive_format}")
    if archive_format == "uop":
        return _open_uop(path, names)
    return _OPENERS[archive_format](path)


def _plain_library(data: bytes) -> bool:
    """Whether *data* is a library in every offset, not just the first."""
    end = _library_offset(data, 0, 4)
    if end < 8:
        return False
    table = struct.unpack_from(f"<{end // 4}I", data)
    offsets = [value & 0xFFFFFF for value in table if value & 0xFFFFFF]
    return offsets == sorted(offsets) and offsets[-1] <= len(data)


# -- entries by number, and extracting -----------------------------------------


def parse_entries(text: str) -> list[int]:
    """The entry numbers *text* names: ``"3"``, ``"3,7-9"``. ``ValueError`` for
    anything else."""
    chosen: dict[int, None] = {}
    for part in filter(None, (piece.strip() for piece in text.split(","))):
        match = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", part)
        first = int(match[1]) if match else 0
        last = int(match[2] or first) if match else -1
        if last < first or last > 0xFFFFFF:
            raise ValueError(f"not a number or a range like 7-9: {part!r}")
        chosen.update(dict.fromkeys(range(first, last + 1)))
    if not chosen:
        raise ValueError("no numbers given")
    return list(chosen)


def format_entries(indices: Iterable[int]) -> str:
    """:func:`parse_entries`' shortest text for *indices*: ``"3,7-9"``."""
    runs: list[list[int]] = []
    for index in sorted(set(indices)):
        if runs and index == runs[-1][1] + 1:
            runs[-1][1] = index
        else:
            runs.append([index, index])
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in runs)


def _safe_path(name: str) -> PurePosixPath:
    """*name* as a path that stays inside the folder it is written to."""
    parts = [
        re.sub(r'[<>:"|?*\x00-\x1f]', "_", part).rstrip(". ") or "_"
        for part in name.replace("\\", "/").split("/")
        if part not in ("", ".", "..")
    ]
    return PurePosixPath(*parts) if parts else PurePosixPath("_")


def extract(
    archive: Archive,
    folder: str | Path,
    indices: Optional[Sequence[int]] = None,
    report: Callable[[ArchiveEntry, Exception], None] | None = None,
) -> list[Path]:
    """Write entries to *folder* and return the files: those *indices* name, or all
    (a Flex archive then also gets the ``_manifest.txt`` ``flex-create`` rebuilds it
    from). Empty slots are skipped.

    A damaged entry goes to *report*, and the rest are still written; without it, it
    raises. ``IndexError`` for an entry the archive doesn't have, before writing any.
    """
    entries = archive.entries
    if indices is not None:
        for index in indices:
            if not 0 <= index < archive.slots:
                raise IndexError(
                    f"{archive.path.name} has no entry {index} (0-{archive.slots - 1})"
                )
        by_index = {entry.index: entry for entry in archive.entries}
        entries = tuple(by_index[index] for index in indices if index in by_index)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for entry in entries:
        try:
            data = archive.read(entry.index)
        except InvalidDataError as error:
            if report is None:
                raise
            report(entry, error)
            continue
        target = folder / _safe_path(archive.file_name(entry, data))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        written.append(target)
    if indices is None and archive.format == "flex":
        manifest = folder / "_manifest.txt"
        archive._source.write_manifest(manifest, archive.path)
        written.append(manifest)
    return written


# -- what an entry holds --------------------------------------------------------

_MAGIC = (
    (b"FORM", "XMIDI music"),
    (b"RIFF", "WAV sound"),
    (b"Creative Voice File", "VOC sound"),
    (b"MThd", "MIDI music"),
    (b"DDS ", "DDS texture"),
    (b"\x89PNG", "PNG picture"),
    (b"BM", "BMP picture"),
)
_FLEX_LABELS = {"shape": "Sprite", "audio": "Sonarc sound", "usecode": "Usecode"}


def content_label(archive: Archive, entry: ArchiveEntry, data: bytes) -> str:
    """What *entry* seems to hold (``"Sprite"``, ``"WAV sound"``, ``"Text"``), or ``""``
    when titan can't tell from the bytes."""
    for magic, label in _MAGIC:
        if data.startswith(magic):
            return label
    if archive.format == "allegro" and archive._source[entry.index].kind == (
        _ALLEGRO_FONT
    ):
        return "Font"
    if _is_u7_shape(data):
        return "Sprite"
    if archive.format == "flex":
        from titan.flex import KNOWN_FLEX_FILES, detect_record_type

        name = archive.path.name.upper()
        if name.endswith(".VGA"):
            return "Ground tiles" if data and len(data) % 64 == 0 else ""
        known = KNOWN_FLEX_FILES.get(name, {}).get("content")
        kind = known if known in ("shape", "usecode") else detect_record_type(data)
        if kind in _FLEX_LABELS:
            return _FLEX_LABELS[kind]
    return "Text" if as_text(data) is not None else ""


def _is_u7_shape(data: bytes) -> bool:
    """Whether *data* is a sprite as Ultima VII and Martian Dreams store them: its own
    size, then where each frame starts."""
    if len(data) < 12:
        return False
    size, first = struct.unpack_from("<II", data)
    return size == len(data) and first % 4 == 0 and 8 <= first < size


def as_text(data: bytes) -> Optional[str]:
    """*data* as text if that's what it is, else ``None``. NULs may end or separate the
    text, which is Windows-1252, or UTF-16 as in Ultima IX."""
    body = data.rstrip(b"\0")
    wide = len(body) > 3 and body[1::2].count(0) * 4 > len(body[1::2]) * 3
    if wide:
        text = data[: len(data) // 2 * 2].decode("utf-16-le", "replace")
    else:
        text = body.decode("cp1252", "replace")
        if text.count("\0") * 4 > len(text):
            return None
    text = text.rstrip("\0")
    if not text or any(
        char < " " and char not in "\0\t\n\r\x1a" or char in "\x7f\ufffd"
        for char in text
    ):
        return None
    if sum(char.isascii() for char in text) * 4 < len(text) * 3:
        return None
    return text.replace("\r\n", "\n").replace("\0", "\n")
