"""What differs in the made-up installs of the three games with Ultima VI's engine: Ultima VI,
Martian Dreams and Savage Empire."""

import struct
from pathlib import Path

from tests.md_fixtures import initial_martian_objlist, resource_library
from titan.se.gamestate import SE_STATE_REQUIRED_SIZE
from titan.u6.object import pack_position

ENGINE_GAMES = ("u6", "md", "se")
EGGS = {"u6": 335, "md": 466, "se": 230}
"""The number of the object that is an egg."""
FIRST_TALK = {"u6": 5, "md": 0, "se": 2}
"""Whose is the first conversation of the library: the next ones are of those after them. In
Ultima VI a script says whose it is, and all of the tests are Iolo's, person 5."""


def engine_folder(base: Path, game_id: str) -> Path:
    """Where an install has the game's files."""
    return base / {"u6": ".", "md": "MARTIAN", "se": "SAVAGE"}[game_id]


def look_file(game_id: str) -> str:
    return "LOOK.LZD" if game_id == "u6" else "LOOK.LZC"


def packed_file(game_id: str, data: bytes) -> bytes:
    """A file with a single thing in it: compressed, or the only entry of a library."""
    from tests.test_pictures import _lzw

    return _lzw(data) if game_id == "u6" else resource_library(data)


def initial_savage_objlist() -> bytearray:
    """The Avatar and Triolo, at half past eight of the first day."""
    state = bytearray(SE_STATE_REQUIRED_SIZE)
    struct.pack_into("<4BH", state, 0x1CF3, 30, 8, 1, 1, 0)
    state[0xFF0], state[0x1D6A] = 2, 0xFF
    for index, (name, person) in enumerate(((b"Avatar", 1), (b"Triolo", 9))):
        state[0xF00 + index * 14 : 0xF00 + index * 14 + len(name)] = name
        state[0xFE0 + index] = person
        state[0x100 + person * 3 : 0x103 + person * 3] = pack_position(index, 0, 0)
        for table in (0x400, 0x16F1):
            struct.pack_into("<H", state, table + person * 2, 10)
        state[0x800 + person] = 0x80
    return state


def new_objlist(game_id: str) -> bytearray:
    """The people of a new game."""
    if game_id == "u6":
        return bytearray(0x1C72)
    return initial_martian_objlist() if game_id == "md" else initial_savage_objlist()
