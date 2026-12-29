"""The pictures an Ultima V: Lazarus install has (``titan._meta.list_pictures`` provider):
the textures in the tanks of Dungeon Siege and of Lazarus, sorted by the folder they are in.

A texture has a name and no number, so a set numbers its own from 0, by name. Dungeon Siege
stores its images with the bottom row first; they are turned the right way up here. Many of
the mod's are Photoshop files, which the game reads as well: all portraits are, for one.

The pictures of the story are larger than a texture can be, so each is cut into pieces of
256x256, numbered from the top left, row by row. They are put together again here.
"""

from __future__ import annotations

__all__ = ["list_pictures"]

import io
import re
from pathlib import Path
from typing import Mapping, Optional

from PIL import Image

from titan._archive_list import install_of
from titan._meta import Flavor, PictureSetInfo
from titan._picture_list import picture_set
from titan.dungeon_siege.raw import decode_raw
from titan.dungeon_siege.scene_glb import texture_uses_alpha
from titan.dungeon_siege.tank import Tank, TankEntry
from titan.pictures import ColorTable, Frame, Picture, PictureSet

_TANKS = ("terrain", "objects", "britannia_art", "lazarus_art")
"""The tanks with textures, the later ones going over the earlier where they agree on a
name. The last two are the mod's."""
_ART = "art/bitmaps/"
_MOD_FOLDERS = ("britannia", "u6p", "uvl")
"""Folders of the mod's makers, which repeat the game's below them."""
_SETS = (
    ("items", "Things in the inventory", "sprites", ("inventory",)),
    ("portraits", "Portraits", "sprites", ("gui/portraits",)),
    ("ground", "Ground and buildings", "tiles", ("terrain",)),
    ("objects", "Things", "tiles", ("items", "objects", "weapons", "envmaps")),
    ("people", "People, creatures and armour", "tiles", ("characters", "armor")),
    ("effects", "Effects and marks", "tiles", ("sfx", "sfx_text", "decals")),
    (
        "windows",
        "Windows, panels and buttons",
        "gumps",
        (
            "gui",
            "gui/common",
            "gui/in_game",
            "gui/lorebook",
            "gui/convo",
            "gui/setup",
            "gui/misc",
            "gui/pocketwatch",
            "gui/spellcasting",
            "gui/spyglass",
        ),
    ),
    (
        "menu",
        "Main menu",
        "gumps",
        ("gui/front_end", "gui/cfe/main_menu", "gui/cfe/character_select"),
    ),
    ("pointers", "Mouse pointers", "gumps", ("gui/cursors",)),
    (
        "introduction",
        "Introduction",
        "scenes",
        ("stills/introduction", "stills/gypsy", "stills/codex"),
    ),
    ("ending-good", "Ending, if good wins", "scenes", ("stills/endgame_good",)),
    ("ending-evil", "Ending, if evil wins", "scenes", ("stills/endgame_evil",)),
    ("chapters", "Dungeon Siege's logos and chapters", "scenes", ("gui/nis",)),
)
"""Key, title, subject and the folders in it. The rest of ``gui`` is letters (``fonts``)."""
_PIECE = re.compile(r"(.+)_(\d\d)")
_LAYOUTS: dict[int, tuple[int, Optional[tuple[int, int]]]] = {
    12: (4, (800, 600)),
    6: (3, (640, 480)),
    4: (2, None),
}
"""How many pieces are side by side in a picture of that many, and the size of the screen it
fills. The pieces go on past the edge of that, white or black."""


def _folder(path: str) -> str:
    """Which of the folders of :data:`_SETS` the texture at *path* is in."""
    parts = path.removeprefix(_ART).split("/")[:-1]
    if parts and parts[0] in _MOD_FOLDERS:
        del parts[0]
    if parts[:1] == ["gui"]:
        if "inventory" in parts:
            return "inventory"
        if parts[1:3] == ["cfe", "stills"]:
            return "/".join(parts[2:4])
        return "/".join(parts[: 3 if "cfe" in parts else 2])
    return parts[0] if parts else ""


def _name(path: str) -> str:
    return path.rsplit("/", 1)[-1][:-4]


def _joined(names: Mapping[str, list[str]]) -> dict[str, list[str]]:
    """The textures that belong together, by what their names begin with: a picture's
    pieces in their order. The others stay alone."""
    found = {}
    for name, paths in names.items():
        if len(paths) in _LAYOUTS:
            found[name] = paths
        else:
            found.update({path: [path] for path in paths})
    return found


def _open(
    tanks: Mapping[str, Path], key: str, subject: str, folders: tuple[str, ...]
) -> PictureSet:
    indexes: dict[str, dict[str, TankEntry]] = {}
    owner: dict[str, str] = {}
    priority: dict[str, int] = {}
    for name, path in tanks.items():
        with Tank(path) as tank:
            indexes[name], priority[name] = tank.entries, tank.priority
    for name in sorted(tanks, key=lambda name: priority[name]):
        owner.update(dict.fromkeys(indexes[name], name))
    textures = sorted(
        (
            path
            for path in owner
            if path.startswith(_ART)
            and path.endswith((".raw", ".psd"))
            and _folder(path) in folders
            # A RAW wins over the PSD it was made from.
            and not (path.endswith(".psd") and f"{path[:-4]}.raw" in owner)
        ),
        key=lambda path: (_name(path), path),
    )

    pictures = [[path] for path in textures]
    if subject == "scenes":
        pieces: dict[str, list[str]] = {}
        for path in textures:
            piece = _PIECE.fullmatch(_name(path))
            pieces.setdefault(piece[1] if piece else path, []).append(path)
        pictures = list(_joined(pieces).values())

    def read(path: str) -> bytes:
        name = owner[path]
        with Tank(tanks[name], indexes[name]) as tank:
            return tank.read(path)

    def texture(path: str) -> Image.Image:
        photoshop = path.endswith(".psd")
        if photoshop:
            with Image.open(io.BytesIO(read(path))) as layers:
                image = layers.convert("RGBA")
        else:
            image = decode_raw(read(path), path)
        # The game ignores the ground's alpha unless a file beside it turns it on.
        if key == "ground":
            settings = path[:-4] + ".gas"
            name = _name(path)
            if settings not in owner or not texture_uses_alpha(read(settings), name):
                image.putalpha(255)
        if not photoshop:
            image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        return image

    def draw(number: int, _palette: Optional[ColorTable]) -> list[Frame]:
        images = [texture(path) for path in pictures[number]]
        if len(images) == 1:
            return [Frame(images[0])]
        across, screen = _LAYOUTS[len(images)]
        rows = [images[n : n + across] for n in range(0, len(images), across)]
        whole = Image.new(
            "RGBA",
            (
                max(sum(piece.width for piece in row) for row in rows),
                sum(max(piece.height for piece in row) for row in rows),
            ),
        )
        y = 0
        for row in rows:
            x = 0
            for piece in row:
                whole.paste(piece, (x, y))
                x += piece.width
            y += max(piece.height for piece in row)
        if screen:
            size = min(whole.width, screen[0]), min(whole.height, screen[1])
            whole = whole.crop((0, 0, *size))
        return [Frame(whole)]

    def picture(number: int, paths: list[str]) -> Picture:
        path = paths[0]
        name = _name(path)
        notes = ["From Lazarus"] if owner[path] in _TANKS[2:] else []
        if _folder(path) == "sfx_text":
            notes.append("Stored mirrored")
        if len(paths) > 1:
            name = name[: -len("_01")]
            # Its folder says in a word what the picture shows.
            place = path.split("/")[-2]
            notes = [place] if re.match(r"\d\d_", place) else []
            notes.append(f"{len(paths)} pieces")
        return Picture(number, name, note=", ".join(notes))

    return PictureSet((picture(n, p) for n, p in enumerate(pictures)), draw)


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    tanks = {
        name: install.resources[name]
        for name in _TANKS
        if install and name in install.resources and install.resources[name].is_file()
    }
    if not tanks:
        return []
    first, *more = tanks.values()
    note = f"And {len(more)} more tanks" if more else ""
    return [
        picture_set(
            key,
            title,
            first,
            lambda key=key, subject=subject, folders=folders: _open(  # type: ignore[misc]
                tanks, key, subject, folders
            ),
            note,
            subject=subject,
            noun="pointer" if key == "pointers" else "",
        )
        for key, title, subject, folders in _SETS
    ]
