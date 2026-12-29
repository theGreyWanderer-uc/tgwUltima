"""Read PRS files: how the bones of a model move.

A PRS is a run of tagged chunks behind a header with the bones' names. ``KLST`` has the keys of
one bone: at some moments its turn and place, relative to the bone it hangs on. ``NOTE`` marks
moments (``FIRE``: an arrow leaves the bow), ``RKEY`` is the way the whole model goes, and
``TRCR`` the trail a weapon leaves. ``AEND`` ends them; notes of the program that wrote the
file may follow. Moments are parts of the whole, from 0 to 1.
"""

from __future__ import annotations

__all__ = ["PrsMotion", "PrsTrack", "moved_bones", "parse_prs"]

import struct
from dataclasses import dataclass

import numpy as np

from titan.dungeon_siege.rotation import rotations
from titan.errors import InvalidDataError

_HEADER = struct.Struct("<4s4B2If3f4f4fI")
_TRAIL = 48
"""Bytes for each step of a trail."""


@dataclass(frozen=True)
class PrsTrack:
    """The keys of one bone."""

    bone: str
    turn_times: np.ndarray
    turns: np.ndarray
    """``(n, 4)`` quaternions, ``x, y, z, w``."""
    move_times: np.ndarray
    moves: np.ndarray
    """``(n, 3)``: where the bone starts, seen from the one it hangs on."""

    def at(self, moments: np.ndarray) -> np.ndarray:
        """``(n, 4, 4)``: the bone relative to the one it hangs on, at each of *moments*."""
        places = np.zeros((len(moments), 4, 4))
        places[:, 3, 3] = 1
        places[:, :3, :3] = rotations(_turned(self.turn_times, self.turns, moments))
        for axis in range(3):
            places[:, axis, 3] = np.interp(
                moments, self.move_times, self.moves[:, axis]
            )
        return places


@dataclass(frozen=True)
class PrsMotion:
    version: tuple[int, int]
    seconds: float
    """How long it takes."""
    way: tuple[float, float, float]
    """How far the whole model gets."""
    marks: tuple[tuple[float, str], ...]
    """Moments that mean something, with a word of four letters for what."""
    tracks: tuple[PrsTrack, ...]


def _turned(times: np.ndarray, turns: np.ndarray, moments: np.ndarray) -> np.ndarray:
    """The turns between the keys, each reached the shorter way around."""
    after = np.clip(np.searchsorted(times, moments), 1, max(len(times) - 1, 1))
    after = np.minimum(after, len(times) - 1)
    before = np.maximum(after - 1, 0)
    span = times[after] - times[before]
    part = (moments - times[before]) / np.where(span > 0, span, 1)
    part = np.clip(part, 0, 1)[:, None]
    first, last = turns[before], turns[after]
    dot = (first * last).sum(axis=1, keepdims=True)
    last = np.where(dot < 0, -last, last)
    angle = np.arccos(np.clip(np.abs(dot), 0, 1))
    whole = np.sin(angle)
    near = whole < 1e-4
    whole = np.where(near, 1, whole)
    return first * np.where(
        near, 1 - part, np.sin((1 - part) * angle) / whole
    ) + last * np.where(near, part, np.sin(part * angle) / whole)


def parse_prs(data: bytes, name: str = "PRS") -> PrsMotion:
    """Parse one ``.prs`` file; :class:`~titan.errors.InvalidDataError` if damaged."""
    try:
        return _parse(data, name)
    except (struct.error, ValueError, IndexError) as error:
        if isinstance(error, InvalidDataError):
            raise
        raise InvalidDataError(f"{name}: damaged or truncated PRS") from error


def moved_bones(data: bytes, name: str = "PRS") -> tuple[str, ...]:
    """The bones that the file *data* moves, without reading how."""
    if len(data) < _HEADER.size or data[:4] != b"ANIM":
        raise InvalidDataError(f"{name}: not a PRS file")
    end = _HEADER.size + _HEADER.unpack_from(data)[5]
    parts = data[_HEADER.size : end].split(b"\0")
    return tuple(part.decode("cp1252") for part in parts if part)


def _keys(data: bytes, at: int, count: int, width: int) -> np.ndarray:
    keys = np.frombuffer(data, "<f4", count * width, at).reshape(-1, width)
    return keys.astype(float)


def _parse(data: bytes, name: str) -> PrsMotion:
    if data[:4] != b"ANIM":
        raise InvalidDataError(f"{name}: not a PRS file")
    head = _HEADER.unpack_from(data)
    major, minor, text_size, bone_count, seconds = *head[1:3], *head[5:8]
    at = _HEADER.size + text_size
    bones = moved_bones(data, name)
    joined = major < 3
    """Whether a key has both a turn and a place, as older files do."""
    marks: list[tuple[float, str]] = []
    tracks = []
    while (tag := data[at : at + 4]) != b"AEND":
        if len(tag) < 4:
            raise InvalidDataError(f"{name}: the file is cut off")
        at += 8
        if tag == b"NOTE":
            (count,) = struct.unpack_from("<I", data, at)
            for moment, word in struct.iter_unpack(
                "<f4s", data[at + 4 : at + 4 + count * 8]
            ):
                marks.append((moment, word.rstrip(b"\0").decode("cp1252")))
            at += 4 + count * 8
        elif tag == b"TRCR":
            (count,) = struct.unpack_from("<I", data, at)
            at += 12 + count * _TRAIL
        elif tag in (b"KLST", b"RKEY"):
            bone = -1
            if tag == b"KLST":
                bone, _parent = struct.unpack_from("<2I", data, at)
                at += 8
            if joined:
                (count,) = struct.unpack_from("<I", data, at)
                keys = _keys(data, at + 4, count, 8)
                at += 4 + count * 32
                turns, moves = keys[:, :5], keys[:, [0, 5, 6, 7]]
            else:
                turn_count, move_count = struct.unpack_from("<2I", data, at)
                turns = _keys(data, at + 8, turn_count, 5)
                moves = _keys(data, at + 8 + turn_count * 20, move_count, 4)
                at += 8 + turn_count * 20 + move_count * 16
            if bone >= 0 and len(turns) and len(moves):
                tracks.append(
                    PrsTrack(
                        bones[bone],
                        turns[:, 0],
                        turns[:, 1:],
                        moves[:, 0],
                        moves[:, 1:],
                    )
                )
        else:
            raise InvalidDataError(f"{name}: unknown chunk {tag!r} at {at - 8:#x}")
    if len(bones) != bone_count:
        raise InvalidDataError(f"{name}: {len(bones)} names for {bone_count} bones")
    return PrsMotion((major, minor), seconds, head[8:11], tuple(marks), tuple(tracks))
