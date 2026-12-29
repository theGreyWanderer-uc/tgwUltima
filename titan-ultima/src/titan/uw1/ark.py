"""Ultima Underworld ARK files: ``LEV.ARK`` (levels) and ``CNV.ARK`` (conversations).

A 16-bit block count, a 32-bit offset per block (0 for an empty one), then the
blocks, stored as they are. Underworld II's ARK (:mod:`titan.uw2.ark`) adds sizes,
flags and compression. This one has no sizes: a block runs to the next one, which
in the retail ``LEV.ARK`` gives nine blocks each of 31752, 384 and 122 bytes.
"""

from __future__ import annotations

__all__ = ["UW1ArkArchive", "UW1ArkBlock"]

import struct
from dataclasses import dataclass
from pathlib import Path

from titan.errors import InvalidDataError


@dataclass(frozen=True)
class UW1ArkBlock:
    """One slot: where its data starts and how long it is; both 0 for an empty one."""

    index: int
    offset: int
    size: int


class UW1ArkArchive:
    """Reader for an Ultima Underworld ARK file."""

    def __init__(self, data: bytes) -> None:
        if len(data) < 2:
            raise InvalidDataError("too small to be an Ultima Underworld ARK file")
        (count,) = struct.unpack_from("<H", data)
        start = 2 + count * 4
        if not count or start > len(data):
            raise InvalidDataError(
                f"not an Ultima Underworld ARK file: {count} blocks in {len(data)} bytes"
            )
        offsets = struct.unpack_from(f"<{count}I", data, 2)
        used = sorted({offset for offset in offsets if offset})
        if not used or used[0] != start or used[-1] > len(data):
            raise InvalidDataError(
                "not an Ultima Underworld ARK file: its blocks don't follow the table"
            )
        ends = dict(zip(used, [*used[1:], len(data)]))
        self._data = data
        self.blocks = [
            UW1ArkBlock(index, offset, ends[offset] - offset if offset else 0)
            for index, offset in enumerate(offsets)
        ]

    @classmethod
    def from_file(cls, path: str | Path) -> UW1ArkArchive:
        return cls(Path(path).read_bytes())

    @property
    def entry_count(self) -> int:
        """Number of slots, used or not (:class:`titan.protocols.IndexedArchive`)."""
        return len(self.blocks)

    def read(self, index: int) -> bytes | None:
        """Slot *index*'s bytes, or ``None`` for an empty slot
        (:class:`titan.protocols.IndexedArchive`)."""
        if not 0 <= index < self.entry_count:
            raise IndexError(
                f"ARK block index {index} out of range (0..{self.entry_count - 1})"
            )
        block = self.blocks[index]
        return self._data[block.offset : block.offset + block.size] or None
