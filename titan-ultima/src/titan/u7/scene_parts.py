"""Read what Black Gate's ``ENDGAME.DAT`` and Serpent Isle's ``INTRO.DAT`` hold: the films,
speech, fonts and pictures of those scenes.

Both are IFF files: ``FORM``, the size of the rest, what the file is (``ENDG``, ``INTR``), then
its parts. A part has four letters for its kind and its size, then what it holds; an empty byte
follows a part of odd size. Sizes are big-endian. The kinds are ``FLIC`` (a film), ``VOCF``
(speech or a sound, as a Creative Voice file), ``FONT`` and ``SHAP`` (a shape). All start with
eight bytes for a name. The program asks for a part by its number among all of them.
"""

from __future__ import annotations

__all__ = ["FILM", "RECORDING", "SHAPE", "read_scene_parts"]

import struct

from titan.errors import InvalidDataError

FILM = b"FLIC"
RECORDING = b"VOCF"
SHAPE = b"SHAP"
_PART = struct.Struct(">4sI")
_FIRST_PART = 12
_NAME = 8


def read_scene_parts(data: bytes, kind: bytes) -> dict[int, tuple[str, bytes]]:
    """Number -> name and data of each part of *kind* in the file *data*."""
    if len(data) < _FIRST_PART or data[:4] != b"FORM":
        raise InvalidDataError("not a file of scenes")
    parts = {}
    at = _FIRST_PART
    number = 0
    while at + _PART.size <= len(data):
        found, size = _PART.unpack_from(data, at)
        at += _PART.size
        if at + size > len(data):
            raise InvalidDataError(f"part {number} of the scenes is cut off")
        if found == kind:
            name = data[at : at + _NAME].split(b"\0")[0].decode("ascii", "replace")
            parts[number] = name, data[at + _NAME : at + size]
        at += size + size % 2
        number += 1
    return parts
