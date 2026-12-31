"""What happens at some points of Martian Dreams and of Savage Empire, from their ``MIDGAME``
files: a few steps, each with three lines of text and one or more pictures to go with it.

A step's lines come first among the entries of the library, then its pictures, Ultima VII
shapes. ``*END*`` stands for a line that isn't there, and an entry can be empty.
"""

from __future__ import annotations

__all__ = ["scene_parts", "scene_texts"]

from pathlib import Path
from typing import Iterator, Optional, Sequence

from titan._picture_list import Part, part_name, shape_frames
from titan.archives import open_archive
from titan.pictures import ColorTable, Frame
from titan.protocols import Palette
from titan.u7.shape import U7Shape

_LINES = 3
_NO_LINE = "*END*"
_QUOTE_END = "&"
"""The games' letters have marks for the start and the end of what is said."""


def _steps(
    path: Path, first: int, pictures: int
) -> Iterator[tuple[str, list[tuple[str, bytes]]]]:
    """What is said in each step, a line for each, and its pictures with their names. Entry
    *first* is the first that belongs to a step."""
    with open_archive(path) as library:
        entries = {entry.index: library.read(entry.index) for entry in library.entries}
        slots = library.slots
    for start in range(first, slots, _LINES + pictures):
        shown = start + _LINES
        lines = [
            entries.get(number, b"").split(b"\0")[0].decode("cp437").strip()
            for number in range(start, shown)
        ]
        yield (
            "\n".join(line for line in lines if line and line != _NO_LINE)
            .replace("^", "\n")
            .replace(_QUOTE_END, '"'),
            [
                (part_name(path, number, slots), entries.get(number, b""))
                for number in range(shown, shown + pictures)
            ],
        )


def scene_texts(path: Path, first: int = 0, pictures: int = 1) -> list[str]:
    """What is said in each step where something is."""
    return [said for said, _ in _steps(path, first, pictures) if said]


def scene_parts(
    path: Path, palette: Palette, first: int = 0, others: Sequence[str] = ()
) -> list[Part]:
    """The pictures of each step, with what is said there. After the main one come *others*,
    which have these notes instead."""
    parts = []
    for said, pictures in _steps(path, first, 1 + len(others)):
        notes = (" ".join(said.split()), *others)
        for (name, data), note in zip(pictures, notes):

            def draw(given: Optional[ColorTable], data: bytes = data) -> list[Frame]:
                return shape_frames(U7Shape.from_data(data), given or palette)

            count = U7Shape.count_frames_from_data(data)
            if count:
                parts.append(Part(name, draw, count, note))
    return parts
