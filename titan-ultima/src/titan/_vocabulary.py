"""One set of words for every game: what titan's commands are about, and what they do.

Each game names things its own way (a picture with frames is a *shape* in Ultima VII and
VIII, *art* in Ultima Online, an *icon* in Ultima IX), and its commands follow the game. This
module holds the common words: every command has one :class:`Subject` and one action
(``@meta(subject=..., action=...)``), so a front end can lay out all games alike and still
show the game's own word beside the common one (:meth:`Subject.term`). Command names don't
change with it.

Plain data: importing this loads nothing else. Use it through :mod:`titan._meta`.
"""

from __future__ import annotations

__all__ = ["ACTIONS", "SECTIONS", "SUBJECTS", "Subject", "get_subject"]

from dataclasses import dataclass, field
from typing import Mapping, Optional

SECTIONS: tuple[tuple[str, str], ...] = (
    ("art", "Art"),
    ("3d", "3D"),
    ("audio", "Audio"),
    ("world", "World"),
    ("characters", "Characters"),
    ("saves", "Saves"),
    ("text", "Text"),
    ("data", "Data"),
)
"""``(id, label)`` of the groups :data:`SUBJECTS` belong to, in display order."""

ACTIONS: tuple[tuple[str, str], ...] = (
    ("view", "View"),  # shows data: -dump, -info, -list, -show, -report
    ("browse", "Browse"),  # the terminal's interactive version of view
    ("search", "Search"),
    ("export", "Export"),  # writes files, one or many
    ("render", "Render"),  # draws a picture that isn't stored in the game
    ("compare", "Compare"),
    ("check", "Check"),  # reports what is wrong
    ("edit", "Edit"),  # imports, replaces or changes; into a new file
    ("create", "Create"),
    ("convert", "Convert"),  # to another game's format, or a remastered copy
    ("setup", "Set up"),
)
"""``(id, label)`` of what a command does, in display order."""


@dataclass(frozen=True)
class Subject:
    """What a command is about, in words that hold for every game."""

    id: str
    label: str
    section: str
    """From :data:`SECTIONS`."""
    terms: Mapping[str, str] = field(default_factory=dict)
    """``{command group: the game's own word}`` where it isn't the common one."""

    def term(self, cli_group: str) -> str:
        """What the game itself calls it (``"shapes"``), or ``""`` when that's :attr:`label`."""
        return self.terms.get(cli_group, "")


SUBJECTS: tuple[Subject, ...] = (
    # Pictures of things, with frames.
    Subject(
        "sprites", "Sprites", "art",
        {"u7": "shapes", "u8": "shapes", "uw2": "GR images", "uo": "art", "u9": "icons"},
    ),
    # Ground, walls and model skins.
    Subject("tiles", "Tiles & textures", "art", {"uw2": "terrain", "uo": "land"}),
    # What the game draws on the screen itself: windows, buttons, pointers, menus. Ultima
    # VII, VIII, IX and Online call them this.
    Subject("gumps", "Gumps", "art"),
    # What the introduction, the ending and other scenes are put together from; the films are
    # among the animations.
    Subject("scenes", "Story pictures", "art", {"u5laz": "stills"}),
    Subject("fonts", "Fonts", "art"),
    # Colours, and the tables that remap them.
    Subject("palettes", "Palettes", "art", {"uo": "hues"}),
    Subject("models", "3D models", "3d"),
    Subject("animations", "Animations", "3d"),
    Subject("music", "Music", "audio"),
    Subject("sounds", "Sounds & speech", "audio"),
    Subject(
        "maps", "Maps", "world",
        {"u5laz": "regions", "uw2": "levels", "uo": "facets", "u9": "regions"},
    ),
    Subject(
        "places", "Places & zones", "world",
        {"u5laz": "bookmarks", "u9": "spaces, areas", "uo": "regions, houses"},
    ),
    # Things placed on a map.
    Subject(
        "objects", "World objects", "world",
        {"u7": "IFIX, IREG", "u8": "fixed, nonfixed", "u9": "fixed, nonfixed", "uo": "statics"},
    ),
    Subject("containers", "Containers", "world"),
    # Invisible things that make something happen.
    Subject(
        "eggs", "Eggs & triggers", "world",
        {"u5laz": "triggers", "u6": "eggs", "se": "eggs", "md": "eggs", "uw1": "traps, triggers",
         "u7": "eggs", "uw2": "traps, triggers", "u8": "eggs", "u9": "triggers"},
    ),
    Subject("npcs", "NPCs", "characters", {"u6": "actors", "se": "actors", "md": "actors"}),
    Subject("schedules", "Schedules", "characters", {"u9": "activities"}),
    Subject("monsters", "Monsters", "characters"),
    Subject("saves", "Saves", "saves"),
    # Story progress.
    Subject(
        "flags",
        "Flags",
        "saves",
        {
            "u6": "talk, quest",
            "se": "talk",
            "md": "talk",
            "u7": "global",
            "u8": "global",
            "u9": "global game state",
        },
    ),
    Subject("conversations", "Conversations", "text"),
    Subject("books", "Books & signs", "text"),
    Subject("text", "Names & game text", "text"),
    # The game's own code.
    Subject(
        "scripts",
        "Scripts",
        "text",
        {"u5laz": "skrit", "u7": "usecode", "u8": "usecode", "u9": "triggers"},
    ),
    # What a kind of thing is: its size, weight, name, flags.
    Subject(
        "types", "Object types", "data",
        {"u5laz": "templates", "u6": "TILEFLAG", "se": "TILEFLAG", "md": "TILEFLAG",
         "uw1": "COMOBJ", "uw2": "COMOBJ",
         "u7": "TFA", "u8": "TYPEFLAG", "uo": "tiledata", "u9": "TYPES, TYPENAME"},
    ),
    # Numbered containers and their raw entries.
    Subject(
        "archives", "Archives", "data",
        {"u6": "libraries", "u7": "Flex", "u8": "Flex", "u9": "FLX"},
    ),
    Subject("setup", "Setup", "data"),
)  # fmt: skip
"""Every subject, in display order within its section."""

_BY_ID = {subject.id: subject for subject in SUBJECTS}


def get_subject(subject_id: str) -> Optional[Subject]:
    """The entry for *subject_id*, or ``None``."""
    return _BY_ID.get(subject_id)
