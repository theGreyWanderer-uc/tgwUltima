"""The tiles of Ultima IV, and what they show: 256 of 16x16 pixels, in ``SHAPES.EGA`` with four
bits a pixel and in ``SHAPES.CGA`` with two.
"""

from __future__ import annotations

__all__ = ["FRAMES", "TILE_NAMES", "read_tiles"]

from pathlib import Path

from titan._dos_pixels import CGA, EGA, Sheet, packed2, packed4, rows_of
from titan._early_install import file_in

SIDE, TILES = 16, 256

_SINGLE = {
    0x00: "Deep water", 0x01: "Water", 0x02: "Shallow water", 0x03: "Swamp",
    0x04: "Grass", 0x05: "Scrub", 0x06: "Forest", 0x07: "Hills", 0x08: "Mountains",
    0x09: "Dungeon", 0x0A: "Town", 0x0B: "Castle", 0x0C: "Village",
    0x0D: "Lord British's castle, west", 0x0E: "Lord British's castle, entrance",
    0x0F: "Lord British's castle, east", 0x16: "Tiled floor", 0x17: "Bridge",
    0x18: "Balloon", 0x19: "Bridge, north end", 0x1A: "Bridge, south end",
    0x1B: "Ladder up", 0x1C: "Ladder down", 0x1D: "Ruins", 0x1E: "Shrine",
    0x1F: "The Avatar", 0x30: "Column", 0x31: "Shore", 0x32: "Shore", 0x33: "Shore",
    0x34: "Shore", 0x35: "Ship's mast", 0x36: "Ship's wheel", 0x37: "Rocks",
    0x38: "Someone asleep", 0x39: "Stones", 0x3A: "Locked door", 0x3B: "Door",
    0x3C: "Chest", 0x3D: "Ankh", 0x3E: "Brick floor", 0x3F: "Wooden floor",
    0x44: "Poison field", 0x45: "Energy field", 0x46: "Fire field",
    0x47: "Sleep field", 0x48: "Ship's rail", 0x49: "Secret door", 0x4A: "Altar",
    0x4B: "Campfire", 0x4C: "Lava", 0x4D: "Missile", 0x4E: "Magic bolt",
    0x4F: "Hit", 0x7A: "Letter, blank", 0x7B: "Counter, right end",
    0x7C: "Counter, left end", 0x7D: "Counter", 0x7E: "Black", 0x7F: "Wall",
}  # fmt: skip

FRAMES: dict[int, tuple[str, int]] = {
    0x10: ("Ship", 4), 0x14: ("Horse", 2), 0x20: ("Mage", 2), 0x22: ("Bard", 2),
    0x24: ("Fighter", 2), 0x26: ("Druid", 2), 0x28: ("Tinker", 2),
    0x2A: ("Paladin", 2), 0x2C: ("Ranger", 2), 0x2E: ("Shepherd", 2),
    0x40: ("Moongate", 4), 0x50: ("Guard", 2), 0x52: ("Merchant", 2),
    0x54: ("Minstrel", 2), 0x56: ("Jester", 2), 0x58: ("Beggar", 2),
    0x5A: ("Child", 2), 0x5C: ("Bull", 2), 0x5E: ("Lord British", 2),
    0x80: ("Pirate ship", 4), 0x84: ("Nixie", 2), 0x86: ("Squid", 2),
    0x88: ("Sea serpent", 2), 0x8A: ("Seahorse", 2), 0x8C: ("Whirlpool", 2),
    0x8E: ("Twister", 2),
    **{0x90 + 4 * n: (name, 4) for n, name in enumerate((
        "Rat", "Bat", "Spider", "Ghost", "Slime", "Troll", "Gremlin", "Mimic",
        "Reaper", "Insect swarm", "Gazer", "Phantom", "Orc", "Skeleton", "Rogue",
        "Python", "Ettin", "Headless", "Cyclops", "Wisp", "Evil mage", "Lich",
        "Lava lizard", "Zorn", "Daemon", "Hydra", "Dragon", "Balron",
    ))},
}  # fmt: skip
"""First tile -> name and number of pictures, of what has several: who walks about, ships
(one for each way they go) and moongates."""

TILE_NAMES: dict[int, str] = {
    **_SINGLE,
    **{0x60 + n: f"Letter {chr(ord('A') + n)}" for n in range(26)},
    **{first + n: name for first, (name, count) in FRAMES.items()
       for n in range(count)},
}  # fmt: skip
"""Tile number -> what it shows."""


def read_tiles(root: Path, graphics: str = "ega") -> Sheet:
    """The 256 tiles, in 16 colours (``ega``) or four (``cga``)."""
    name = f"SHAPES.{graphics.upper()}"
    path = file_in(root, name)
    if path is None:
        raise FileNotFoundError(f"File not found: {root / name}")
    data = path.read_bytes()
    if graphics == "cga":
        return Sheet.cut(packed2(rows_of(data, 4, SIDE * TILES)), SIDE, CGA)
    return Sheet.cut(packed4(rows_of(data, 8, SIDE * TILES)), SIDE, EGA)
