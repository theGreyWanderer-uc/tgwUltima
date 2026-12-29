"""Ultima Online UOP archive reader."""

from __future__ import annotations

__all__ = ["UOPArchive", "UOPEntry", "hash_uop_path"]

from dataclasses import dataclass
from pathlib import Path
from array import array
import struct
from typing import Any, Iterator, Sequence
import zlib

import numpy as np

from titan.errors import InvalidDataError

_U32_MASK = 0xFFFFFFFF
_UOP_MAGIC = 0x0050594D


@dataclass(frozen=True)
class UOPEntry:
    """A single UOP table entry."""

    offset: int
    header_length: int
    compressed_length: int
    decompressed_length: int
    path_hash: int
    data_hash: int
    compression: int

    @property
    def payload_offset(self) -> int:
        return self.offset + self.header_length


def _u32(value: Any) -> Any:
    return value & _U32_MASK


def _rot(value: Any, count: int) -> Any:
    return _u32((value << count) | (value >> (32 - count)))


def _hash(characters: Sequence[Any]) -> Any:
    """The hash of a name in lower case. Each character is its code, or an array with
    the codes many names of the same length have there."""
    length = len(characters)
    a = b = c = _u32(0xDEADBEEF + length)

    def word(at: int) -> Any:
        """Four characters as a number; those after the name's end count as 0."""
        value: Any = 0
        for shift, code in zip((0, 8, 16, 24), characters[at : at + 4]):
            value = value + (code << shift)
        return value

    k = 0
    while length - k > 12:
        a = _u32(a + word(k))
        b = _u32(b + word(k + 4))
        c = _u32(c + word(k + 8))

        a = _u32(a - c) ^ _rot(c, 4)
        c = _u32(c + b)
        b = _u32(b - a) ^ _rot(a, 6)
        a = _u32(a + c)
        c = _u32(c - b) ^ _rot(b, 8)
        b = _u32(b + a)
        a = _u32(a - c) ^ _rot(c, 16)
        c = _u32(c + b)
        b = _u32(b - a) ^ _rot(a, 19)
        a = _u32(a + c)
        c = _u32(c - b) ^ _rot(b, 4)
        b = _u32(b + a)
        k += 12

    if length > k:
        a = _u32(a + word(k))
        b = _u32(b + word(k + 4))
        c = _u32(c + word(k + 8))

        c = _u32((c ^ b) - _rot(b, 14))
        a = _u32((a ^ c) - _rot(c, 11))
        b = _u32((b ^ a) - _rot(a, 25))
        c = _u32((c ^ b) - _rot(b, 16))
        a = _u32((a ^ c) - _rot(c, 4))
        b = _u32((b ^ a) - _rot(a, 14))
        c = _u32((c ^ b) - _rot(b, 24))

    return (b << 32) | c


def hash_uop_path(path: str) -> int:
    """Return the UOP path hash used by Mythic/EA UOP archives."""
    return _hash(path.lower().encode("latin-1"))


def _bwt_decompress(buffer: bytes) -> bytes:
    """Undo the step before the compression that sorts bytes: move-to-front codes from
    offset 4 (the last isn't used), then how often each byte occurs, and their order."""
    if len(buffer) < 1029:
        return b""

    # Code 0 means the same byte again, and most codes are 0.
    codes = np.frombuffer(buffer, np.uint8, len(buffer) - 5, 4)
    changes = codes != 0
    table = list(range(256))
    # Collected in arrays, not lists: numpy takes tens of milliseconds to read a long list,
    # and no other thread runs meanwhile.
    values = bytearray(1)
    for code in codes[changes].tobytes():
        value = table.pop(code)
        table.insert(0, value)
        values.append(value)
    decoded = np.frombuffer(values, np.uint8)[np.cumsum(changes)]

    counts = decoded[:1024].view("<u4").tolist()
    out_len = sum(counts)
    payload = decoded[1024:]
    if out_len <= 0 or out_len > len(payload):
        return b""

    # The bytes that occur, the most frequent first. Each has a stretch of the payload,
    # which starts with its place in the order.
    frequency = sorted(
        (value for value, count in enumerate(counts) if count),
        key=lambda value: counts[value],
        reverse=True,
    )
    symbols = [0] * len(frequency)
    moves: dict[int, Iterator[tuple[int, int]]] = {}
    last = [0] * 256
    cursor = 0
    for value in frequency:
        place = int(payload[cursor])
        if place >= len(symbols):
            return b""
        symbols[place] = value
        # The rest of the stretch says how far back the byte goes in the order after each
        # use. 0 = it stays first and comes again, so only the others are steps.
        stretch = payload[cursor + 1 : cursor + counts[value]]
        steps = np.flatnonzero(stretch)
        again = np.diff(steps, prepend=-1)
        moves[value] = zip(again.tolist(), stretch[steps].tobytes())
        # What is left when the steps run out, before the byte leaves the order.
        last[value] = counts[value] - int(again.sum())
        cursor += counts[value]

    order = bytearray()
    times = array("q")
    while symbols:
        value = symbols.pop(0)
        order.append(value)
        count, back = next(moves[value], (last[value], None))
        times.append(count)
        if back is not None:
            symbols.insert(back, value)
    repeated = np.repeat(np.frombuffer(order, np.uint8), np.frombuffer(times, np.int64))
    return repeated[:out_len].tobytes()


class UOPArchive:
    """Read entries from a UOP archive."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.entries = self._read_entries()
        self.entries_by_hash = {entry.path_hash: entry for entry in self.entries}

    def read_entry(self, entry: UOPEntry) -> bytes:
        """Read and decompress an entry payload."""
        with self.path.open("rb") as stream:
            stream.seek(entry.payload_offset)
            data = stream.read(entry.compressed_length)

        if len(data) != entry.compressed_length:
            raise InvalidDataError("short UOP payload read")

        if entry.compression == 0:
            if len(data) != entry.decompressed_length:
                raise InvalidDataError("uncompressed UOP length mismatch")
            return data

        if entry.compression in (1, 3):
            out = zlib.decompress(data)
            if len(out) != entry.decompressed_length:
                raise InvalidDataError("decompressed UOP length mismatch")
            if entry.compression == 3:
                return _bwt_decompress(out)
            return out

        raise InvalidDataError(f"unsupported UOP compression flag: {entry.compression}")

    def read_hashed_path(self, path: str) -> bytes | None:
        """Read an entry by generated virtual UOP path."""
        entry = self.entries_by_hash.get(hash_uop_path(path))
        return None if entry is None else self.read_entry(entry)

    def numbered(self, folder: str, extension: str, count: int) -> dict[int, UOPEntry]:
        """The entries called ``<folder>/<number><extension>``, for numbers of eight digits
        below *count*. An archive has only hashes of its entries' names, so this tries
        them all, at once."""
        digits = np.arange(count, dtype=np.uint64)[:, None] // 10 ** np.arange(
            7, -1, -1, dtype=np.uint64
        ) % np.uint64(10) + np.uint64(ord("0"))
        name = (
            *f"{folder}/".lower().encode("latin-1"),
            *digits.T,
            *extension.lower().encode("latin-1"),
        )
        hashes = np.broadcast_to(_hash(name), count).tolist()
        return {
            number: self.entries_by_hash[found]
            for number, found in enumerate(hashes)
            if found in self.entries_by_hash
        }

    def _read_entries(self) -> list[UOPEntry]:
        size = self.path.stat().st_size
        entries: list[UOPEntry] = []

        with self.path.open("rb") as stream:
            header = stream.read(28)
            if len(header) != 28:
                raise InvalidDataError("short UOP header")
            magic, _version, _signature, next_block, _capacity, _count = struct.unpack(
                "<IIIQII", header
            )
            if magic != _UOP_MAGIC:
                raise InvalidDataError(f"not a UOP archive: {self.path}")

            seen_blocks: set[int] = set()
            while next_block:
                if next_block in seen_blocks:
                    raise InvalidDataError("loop detected in UOP block chain")
                if next_block < 0 or next_block + 12 > size:
                    raise InvalidDataError("UOP block offset outside archive")
                seen_blocks.add(next_block)

                stream.seek(next_block)
                block_header = stream.read(12)
                if len(block_header) != 12:
                    raise InvalidDataError("short UOP block header")
                files_in_block, next_block = struct.unpack("<IQ", block_header)

                for _ in range(files_in_block):
                    raw = stream.read(34)
                    if len(raw) != 34:
                        raise InvalidDataError("short UOP file record")
                    values = struct.unpack("<QIIIQIh", raw)
                    entry = UOPEntry(*values)
                    if entry.offset == 0:
                        continue
                    if entry.payload_offset < 0 or entry.payload_offset > size:
                        raise InvalidDataError("UOP payload offset outside archive")
                    if (
                        entry.compressed_length < 0
                        or entry.payload_offset + entry.compressed_length > size
                    ):
                        raise InvalidDataError("UOP payload extent outside archive")
                    entries.append(entry)

        return entries
