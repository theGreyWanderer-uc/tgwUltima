"""Read Dungeon Siege tanks: ``.dsres`` resources and ``.dsmap`` maps.

A tank is a directory tree and a file table in front of the data. Files are raw
or zlib, the compressed ones in chunks (16 KiB as a rule). A compressed
chunk may end in a few *extra* bytes stored raw, which let the engine decompress
in place; a chunk whose two sizes agree is stored raw whole.
"""

from __future__ import annotations

__all__ = ["Tank", "TankEntry", "TankSet"]

import mmap
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator, Optional

from titan.errors import InvalidDataError, UnsupportedError

RAW, ZLIB = 0, 1  # 2 is LZO, which no Dungeon Siege or Lazarus tank uses
_INVALID_FILE = 0x8000


@dataclass(frozen=True)
class TankEntry:
    """One file in a tank."""

    path: str
    """Lower case, ``/``-separated, no leading slash: ``"art/terrain/.../a.sno"``."""
    size: int
    offset: int
    """From the start of the tank's data."""
    crc32: int
    format: int
    chunks: tuple[tuple[int, int, int, int], ...] = ()
    """``(size, compressed size, extra bytes, offset)`` for compressed files."""


class Tank:
    """One open tank. Use as a context manager, or :meth:`close` it.

    Reading the index takes a tenth of a second. *entries*, from an earlier look at the same
    tank, opens it again without.
    """

    def __init__(
        self, path: str | Path, entries: Optional[dict[str, TankEntry]] = None
    ) -> None:
        self.path = Path(path)
        self._stream = open(self.path, "rb")
        try:
            self._data = mmap.mmap(self._stream.fileno(), 0, access=mmap.ACCESS_READ)
        except (OSError, ValueError) as error:
            self._stream.close()
            raise InvalidDataError(f"{self.path}: not a Dungeon Siege tank") from error
        try:
            if self._data[:8] != b"DSigTank":
                raise InvalidDataError(f"{self.path}: not a Dungeon Siege tank")
            (self.priority,) = struct.unpack_from("<I", self._data, 0x34)
            (self._base,) = struct.unpack_from("<I", self._data, 24)
            self.entries = self._read_index() if entries is None else entries
        except (struct.error, IndexError, KeyError, RecursionError) as error:
            self.close()
            raise InvalidDataError(f"{self.path}: damaged tank index") from error
        except InvalidDataError:
            self.close()
            raise

    def __enter__(self) -> Tank:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._data.close()
        self._stream.close()

    # -- index ---------------------------------------------------------------

    def _name(self, at: int) -> tuple[str, int]:
        """A length-prefixed name and where the next field starts: the length, the
        characters and a terminator are padded to four bytes together."""
        (length,) = struct.unpack_from("<H", self._data, at)
        name = self._data[at + 2 : at + 2 + length].decode("cp1252")
        return name, at + (2 + length + 1 + 3) // 4 * 4

    def _read_index(self) -> dict[str, TankEntry]:
        data = self._data
        dirs_at, files_at = struct.unpack_from("<2I", data, 12)

        (count,) = struct.unpack_from("<I", data, dirs_at)
        parents: dict[int, tuple[int, str]] = {}
        for offset in struct.unpack_from(f"<{count}I", data, dirs_at + 4):
            (parent,) = struct.unpack_from("<I", data, dirs_at + offset)
            parents[offset] = (parent, self._name(dirs_at + offset + 16)[0])

        folders: dict[int, str] = {0: ""}

        def folder(offset: int) -> str:
            if offset not in folders:
                parent, name = parents[offset]
                folders[offset] = folder(parent) + name + "/" if parent else ""
            return folders[offset]

        (count,) = struct.unpack_from("<I", data, files_at)
        entries: dict[str, TankEntry] = {}
        for offset in struct.unpack_from(f"<{count}I", data, files_at + 4):
            at = files_at + offset
            parent, size, start, crc = struct.unpack_from("<4I", data, at)
            kind, flags = struct.unpack_from("<2H", data, at + 24)
            name, at = self._name(at + 28)
            if flags & _INVALID_FILE:
                continue
            chunks: tuple[tuple[int, int, int, int], ...] = ()
            if kind != RAW and size:
                (_total, chunk_size) = struct.unpack_from("<2I", data, at)
                number = -(-size // chunk_size) if chunk_size else 0
                values = struct.unpack_from(f"<{number * 4}I", data, at + 8)
                chunks = tuple(zip(*[iter(values)] * 4))
            path = (folder(parent) + name).lower()
            entries[path] = TankEntry(path, size, start, crc, kind, chunks)
        return entries

    # -- contents --------------------------------------------------------------

    def read(self, path: str) -> bytes:
        """The contents of *path*; ``KeyError`` if the tank has no such file."""
        entry = self.entries[path.lower().lstrip("/")]
        start = self._base + entry.offset
        if not entry.chunks:
            result = self._data[start : start + entry.size]
        else:
            try:
                result = b"".join(
                    self._chunk(entry, start + offset, size, packed, extra)
                    for size, packed, extra, offset in entry.chunks
                )
            except (zlib.error, IndexError) as error:
                raise InvalidDataError(
                    f"{self.path.name}: {entry.path} is damaged"
                ) from error
        if len(result) != entry.size:
            raise InvalidDataError(f"{self.path.name}: {entry.path} is truncated")
        return result

    def _chunk(
        self, entry: TankEntry, at: int, size: int, packed: int, extra: int
    ) -> bytes:
        if size == packed:
            return self._data[at : at + size]
        body = self._data[at : at + packed]
        tail = self._data[at + packed : at + packed + extra]
        if entry.format == ZLIB:
            return zlib.decompress(body) + tail
        raise UnsupportedError(f"{entry.path}: LZO compression is not supported")


class TankSet:
    """Several tanks read as one tree. Where two have the same file, the tank with the
    higher :attr:`Tank.priority` wins, as in the game; between equals, the one given first.
    The game goes through a folder's tanks by name.

    A closed set can still be read: that opens a tank for one file at a time, which suits a
    list kept for long, of which little is looked at.
    """

    def __init__(self, paths: Iterable[str | Path]) -> None:
        self.tanks: list[Tank] = []
        self._owner: dict[str, Tank] = {}
        self._closed = False
        try:
            for path in paths:
                self.tanks.append(Tank(path))
        except BaseException:
            self.close()
            raise
        for tank in sorted(reversed(self.tanks), key=lambda tank: tank.priority):
            self._owner.update(dict.fromkeys(tank.entries, tank))

    def __enter__(self) -> TankSet:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._closed = True
        for tank in self.tanks:
            tank.close()

    def __contains__(self, path: str) -> bool:
        return path.lower().lstrip("/") in self._owner

    def __iter__(self) -> Iterator[str]:
        return iter(self._owner)

    def read(self, path: str) -> bytes:
        """The contents of *path*; ``KeyError`` if no tank has it."""
        path = path.lower().lstrip("/")
        tank = self._owner[path]
        if not self._closed:
            return tank.read(path)
        with Tank(tank.path, tank.entries) as again:
            return again.read(path)

    def owner(self, path: str) -> Optional[Tank]:
        """The tank *path* is read from."""
        return self._owner.get(path.lower().lstrip("/"))
