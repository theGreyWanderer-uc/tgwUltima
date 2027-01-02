"""Plain-data facts about titan for front ends (no Typer/Click objects).

Front ends import this the way they import :mod:`titan._config`: it loads no
command modules, so it is cheap enough to read before the CLI tree is built.
A front end checks :data:`CONTRACT` once instead of probing symbols with ``hasattr``.
"""

from __future__ import annotations

__all__ = [
    "ANY_PARAM",
    "ACTIONS",
    "CONTRACT",
    "PARAM_KINDS",
    "PATH_KINDS",
    "RECIPE_TYPES",
    "RESULT_KINDS",
    "RecipeField",
    "RecipeSpec",
    "SECTIONS",
    "SUBJECTS",
    "Subject",
    "ModInfo",
    "SaveInfo",
    "GAMES",
    "CommandMeta",
    "GameMeta",
    "InstallSource",
    "Installation",
    "STORE_LABELS",
    "StoreInstall",
    "command_meta",
    "command_metas",
    "discover_installs",
    "find_installs",
    "get_game",
    "get_subject",
    "has_install_support",
    "has_mods",
    "has_saves",
    "inspect_install",
    "install_candidates",
    "configure_install",
    "configured_install",
    "install_config",
    "refresh_installs",
    "store_installs",
    "MapInfo",
    "has_maps",
    "list_maps",
    "map_command",
    "map_options",
    "PaletteCycle",
    "PaletteInfo",
    "all_palettes_args",
    "has_palettes",
    "list_palettes",
    "palette_command",
    "ArchiveInfo",
    "archive_command",
    "has_archives",
    "list_archives",
    "PictureSetInfo",
    "SoundSetInfo",
    "OWN_PALETTE",
    "PICTURE_COMMANDS",
    "has_pictures",
    "list_pictures",
    "picture_command",
    "has_sounds",
    "list_sounds",
    "sound_command",
    "PLACED_COMMANDS",
    "PlacedSetInfo",
    "has_placed",
    "list_placed",
    "placed_command",
    "TEXT_COMMANDS",
    "TextSetInfo",
    "has_texts",
    "list_texts",
    "text_command",
    "MODEL_COMMAND",
    "ModelSetInfo",
    "has_models",
    "list_models",
    "model_command",
    "ANIMATION_COMMAND",
    "AnimationSetInfo",
    "has_animations",
    "list_animations",
    "animation_command",
    "Flavor",
    "bare_flavor",
    "default_flavors",
    "families",
    "flavor_config",
    "flavor_saves",
    "known_installs",
    "list_flavors",
    "list_mods",
    "list_saves",
    "meta",
    "path_kind",
    "resolve_save",
]

import os
from dataclasses import dataclass, field, replace
from functools import lru_cache
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Iterable, Mapping, Optional, TypeVar

from titan._vocabulary import ACTIONS, SECTIONS, SUBJECTS, Subject, get_subject
from titan.errors import InvalidDataError, TitanError, UnsupportedError

if TYPE_CHECKING:
    from titan.animations import AnimationSet
    from titan.audio import SoundSet
    from titan.models import ModelSet
    from titan.pictures import PictureSet
    from titan.placed import FlagWriter, PlacedSet
    from titan.texts import TextSet

CONTRACT = 65
"""Version of the front-end contract: this module, ``titan._config``, ``titan._results``,
``titan.errors`` exit codes, ``titan._version``'s update check and the ``@meta`` tags.

Bump it in the same change as anything a front end could depend on (an entry in
``reference/desktop-impact-log.md``), and update that log's "Current contract" line.
Independent of the package version: a dev build carries a new contract before any
release, so a front end can require it without one. Releases up to 0.8.0 have no
``CONTRACT``; treat a missing one as 0.
"""


@dataclass(frozen=True)
class GameMeta:
    """One game on one platform that titan reads."""

    id: str
    """Stable id; equals ``config_section`` when the game has one."""
    game: str
    """Groups platform versions of one game (``u3`` and ``u3nes``
    both use ``"u3"``). Equals ``id`` for single-platform games."""
    cli_group: str
    """titan command group, e.g. ``"u7"``."""
    platform: str
    """``"dos"``, ``"windows"``, ``"nes"``, ..."""
    config_section: Optional[str]
    """``titan.toml`` section; ``None`` means the game has no install paths
    and every input is a command parameter."""
    game_option: Optional[str] = None
    """Value for commands in a shared group that take ``--game`` (``bg``/``si``)."""
    install: Optional[str] = None
    """Module with the install protocol (``install_candidates``, ``discover_installs``,
    ``install_config``, optionally ``configured_install`` and ``base_correction``);
    ``None`` when titan finds no installs for the game."""
    saves: Optional[str] = None
    """Module with ``list_saves`` and ``resolve_save``, when titan lists saves."""
    mods: Optional[str] = None
    """Module with ``list_mods``, when the game has mods."""
    path_kinds: Optional[str] = None
    """Name of the ``[<section>.paths]`` key -> kind table in :attr:`install`."""
    family: str = ""
    """Groups games a front end shows together (U7's two parts are ``"u7"``);
    empty means the game is its own family (:attr:`game`). See :func:`families`."""
    flavors: Optional[str] = None
    """Module with ``list_flavors`` (and optionally ``flavor_saves``) when the
    game has more flavors than its installs; others get the default
    (:func:`list_flavors`)."""
    maps: Optional[str] = None
    """Module with ``MAP_COMMAND`` and ``list_maps(flavor, config)``, when titan
    lists the game's maps (:func:`list_maps`)."""
    palettes: Optional[str] = None
    """Module with ``PALETTE_COMMAND``, ``list_palettes(flavor, config)`` and
    ``all_palettes_args(flavor, config)``, when titan lists the game's palettes
    (:func:`list_palettes`)."""
    archives: Optional[str] = None
    """Module with ``list_archives(flavor, config)``, when titan lists the game's
    archives (:func:`list_archives`)."""
    pictures: Optional[str] = None
    """Module with ``list_pictures(flavor, config)``, when titan lists the game's sprites,
    tiles, gumps and story pictures (:func:`list_pictures`)."""
    picture_subjects: tuple[str, ...] = ("sprites", "tiles", "gumps")
    """What :attr:`pictures` lists, for a game with more kinds or fewer: ``"scenes"`` are the
    pictures its story is told with."""
    fonts: Optional[str] = None
    """Module with ``list_fonts(flavor, config)``, when titan lists the game's fonts
    (:func:`list_pictures`)."""
    sounds: Optional[str] = None
    """Module with ``list_sounds(flavor, config)``, when titan lists the game's sounds,
    speech and music (:func:`list_sounds`)."""
    sound_subjects: tuple[str, ...] = ("sounds", "music")
    """What :attr:`sounds` lists, for a game with music alone."""
    placed: Optional[str] = None
    """Module with ``list_placed(flavor, config, save)``, when titan lists what is on the
    game's maps: objects, containers, eggs and triggers (:func:`list_placed`). *save* is the
    file or folder of a save, for a game with :attr:`saves`, else ``None``."""
    placed_subjects: tuple[str, ...] = ("objects", "containers", "eggs")
    """What :attr:`placed` lists, for a game without some of them."""
    people: Optional[str] = None
    """Module with ``list_people(flavor, config, save)``, like :attr:`placed`, when titan
    lists the game's people, their schedules or its monsters (:func:`list_placed`)."""
    people_subjects: tuple[str, ...] = ("npcs", "schedules", "monsters")
    """What :attr:`people` lists, for a game without some of them."""
    story: Optional[str] = None
    """Module with ``list_story(flavor, config, save)``, like :attr:`placed`, when titan
    says what is in the game's saves and lists its story flags (:func:`list_placed`)."""
    story_subjects: tuple[str, ...] = ("saves", "flags")
    """What :attr:`story` lists, for a game whose saves keep no flags."""
    writes_flags: bool = False
    """Whether titan can write a copy of a save with other story flags set: then the flags of a
    save have a :attr:`PlacedSetInfo.writer`."""
    types: Optional[str] = None
    """Module with ``list_types(flavor, config, save)``, like :attr:`placed`, when titan says
    what the game's kinds of things are: what they weigh, what they're for
    (:func:`list_placed`)."""
    places: Optional[str] = None
    """Module with ``list_places(flavor, config, save)``, like :attr:`placed`, when titan
    lists the places on the game's maps: towns, zones, houses (:func:`list_placed`)."""
    texts: Optional[str] = None
    """Module with ``list_texts(flavor, config)``, when titan lists the game's books and signs,
    its names and messages, its conversations or its scripts (:func:`list_texts`)."""
    text_subjects: tuple[str, ...] = ("books", "text", "conversations", "scripts")
    """What :attr:`texts` lists, for a game without some of them."""
    models: Optional[str] = None
    """Module with ``list_models(flavor, config)``, when the game has 3D models and titan
    lists them (:func:`list_models`)."""
    animations: Optional[str] = None
    """Module with ``list_animations(flavor, config)``, when titan lists what moves in the
    game (:func:`list_animations`)."""


GAMES: tuple[GameMeta, ...] = (
    GameMeta(
        "akalabeth", "akalabeth", "akalabeth", "dos", "akalabeth",
        install="titan.akalabeth.install", saves="titan.akalabeth.saves",
        maps="titan.akalabeth.map_list", palettes="titan.akalabeth.palette_list",
        archives="titan.akalabeth.archive_list", pictures="titan.akalabeth.picture_list",
        picture_subjects=("sprites", "tiles"),
        fonts="titan.akalabeth.font_list", types="titan.akalabeth.type_list",
        places="titan.akalabeth.place_list",
        sounds="titan.akalabeth.sound_list", sound_subjects=("music",),
        placed="titan.akalabeth.placed_list", placed_subjects=("objects",),
        people="titan.akalabeth.people_list", people_subjects=("monsters",),
        story="titan.akalabeth.story_list", story_subjects=("saves",),
        texts="titan.akalabeth.text_list",
        text_subjects=("books", "text", "conversations"),
    ),
    GameMeta(
        "u1", "u1", "u1", "dos", "u1",
        install="titan.u1.install", maps="titan.u1.map_list",
        palettes="titan.u1.palette_list", pictures="titan.u1.picture_list",
        picture_subjects=("sprites", "tiles", "scenes"),
    ),
    GameMeta(
        "u2", "u2", "u2", "dos", "u2",
        install="titan.u2.install", maps="titan.u2.map_list",
        palettes="titan.u2.palette_list", pictures="titan.u2.picture_list",
        picture_subjects=("sprites", "tiles", "scenes"),
    ),
    GameMeta(
        "u3", "u3", "u3", "dos", "u3", game_option="dos",
        install="titan.u3.install", maps="titan.u3.map_list",
        palettes="titan.u3.palette_list", pictures="titan.u3.picture_list",
        picture_subjects=("sprites", "tiles", "scenes"),
        fonts="titan.u3.font_list",
    ),
    GameMeta(
        "u3nes", "u3", "u3", "nes", None, game_option="nes",
        maps="titan.u3.nes_map_list",
    ),
    GameMeta(
        "u4", "u4", "u4", "dos", "u4",
        install="titan.u4.install", maps="titan.u4.map_list",
        palettes="titan.u4.palette_list", pictures="titan.u4.picture_list",
        picture_subjects=("sprites", "tiles", "gumps", "scenes"),
        fonts="titan.u4.font_list",
    ),
    GameMeta(
        "u5", "u5", "u5", "dos", "u5",
        install="titan.u5.install", maps="titan.u5.map_list",
        palettes="titan.u5.palette_list", pictures="titan.u5.picture_list",
        picture_subjects=("sprites", "tiles", "gumps", "scenes"),
        fonts="titan.u5.font_list",
    ),
    # Ultima V: Lazarus, the Dungeon Siege remake; family "u5" so it shares Ultima V's card.
    GameMeta(
        "u5laz", "u5laz", "u5laz", "windows", "u5laz",
        install="titan.u5laz.install", path_kinds="U5LAZ_PATH_KINDS", family="u5",
        maps="titan.u5laz.map_list", archives="titan.u5laz.archive_list",
        pictures="titan.u5laz.picture_list",
        picture_subjects=("sprites", "tiles", "gumps", "scenes"),
        fonts="titan.u5laz.font_list", types="titan.u5laz.type_list",
        places="titan.u5laz.place_list",
        sounds="titan.u5laz.sound_list",
        placed="titan.u5laz.placed_list", people="titan.u5laz.people_list",
        texts="titan.u5laz.text_list", models="titan.u5laz.model_list", animations="titan.u5laz.animation_list",
    ),
    GameMeta(
        "u6", "u6", "u6", "dos", "u6",
        install="titan.u6.install", saves="titan.u6.saves", path_kinds="U6_PATH_KINDS",
        maps="titan.u6.map_list", palettes="titan.u6.palette_list",
        archives="titan.u6.archive_list", pictures="titan.u6.picture_list",
        picture_subjects=("sprites", "tiles", "gumps", "scenes"),
        fonts="titan.u6.font_list", types="titan.u6.type_list",
        sounds="titan.u6.sound_list", sound_subjects=("music",),
        placed="titan.u6.placed_list",
        people="titan.u6.people_list",
        story="titan.u6.story_list", writes_flags=True,
        texts="titan.u6.text_list", text_subjects=("books", "text", "conversations"),
        animations="titan.u6.animation_list",
    ),
    GameMeta(
        "se", "se", "se", "dos", "se",
        install="titan.se.install", saves="titan.se.saves", path_kinds="SE_PATH_KINDS",
        maps="titan.se.map_list", palettes="titan.se.palette_list",
        archives="titan.se.archive_list", pictures="titan.se.picture_list",
        picture_subjects=("sprites", "tiles", "gumps", "scenes"),
        fonts="titan.se.font_list", types="titan.se.type_list",
        sounds="titan.se.sound_list", sound_subjects=("music",),
        placed="titan.se.placed_list",
        people="titan.se.people_list",
        story="titan.se.story_list", writes_flags=True,
        texts="titan.se.text_list", text_subjects=("text", "conversations"),
        animations="titan.se.animation_list",
    ),
    GameMeta(
        "md", "md", "md", "dos", "md",
        install="titan.md.install", saves="titan.md.saves", path_kinds="MD_PATH_KINDS",
        maps="titan.md.map_list", palettes="titan.md.palette_list",
        archives="titan.md.archive_list", pictures="titan.md.picture_list",
        picture_subjects=("sprites", "tiles", "gumps", "scenes"),
        fonts="titan.md.font_list", types="titan.md.type_list",
        sounds="titan.md.sound_list", sound_subjects=("music",),
        placed="titan.md.placed_list",
        people="titan.md.people_list",
        story="titan.md.story_list", writes_flags=True,
        texts="titan.md.text_list", text_subjects=("books", "text", "conversations"),
        animations="titan.md.animation_list",
    ),
    GameMeta("uw1", "uw1", "uw1", "dos", "uw1", install="titan.uw1.install",
             maps="titan.uw1.map_list",
             palettes="titan.uw1.palette_list", archives="titan.uw1.archive_list", pictures="titan.uw1.picture_list",
             fonts="titan.uw1.font_list", types="titan.uw1.type_list",
             sounds="titan.uw1.sound_list", placed="titan.uw1.placed_list",
             people="titan.uw1.people_list", people_subjects=("npcs", "monsters"),
             texts="titan.uw1.text_list", models="titan.uw1.model_list",
             animations="titan.uw1.animation_list"),
    GameMeta(
        "u7bg", "u7bg", "u7", "dos", "u7bg", game_option="bg",
        install="titan.u7.install", saves="titan.u7.saves", mods="titan.u7.mods",
        path_kinds="U7_PATH_KINDS", family="u7", flavors="titan.u7.flavors",
        maps="titan.u7.map_list", palettes="titan.u7.palette_list",
        archives="titan.u7.archive_list", pictures="titan.u7.picture_list",
        picture_subjects=("sprites", "tiles", "gumps", "scenes"),
        fonts="titan.u7.font_list", types="titan.u7.type_list",
 places="titan.u7.place_list",
        sounds="titan.u7.sound_list",
        placed="titan.u7.placed_list", people="titan.u7.people_list",
        story="titan.u7.story_list", writes_flags=True, texts="titan.u7.text_list",
        animations="titan.u7.animation_list",
    ),
    GameMeta(
        "u7si", "u7si", "u7", "dos", "u7si", game_option="si",
        install="titan.u7.install", saves="titan.u7.saves", mods="titan.u7.mods",
        path_kinds="U7_PATH_KINDS", family="u7", flavors="titan.u7.flavors",
        maps="titan.u7.map_list", palettes="titan.u7.palette_list",
        archives="titan.u7.archive_list", pictures="titan.u7.picture_list",
        picture_subjects=("sprites", "tiles", "gumps", "scenes"),
        fonts="titan.u7.font_list", types="titan.u7.type_list",
 places="titan.u7.place_list",
        sounds="titan.u7.sound_list",
        placed="titan.u7.placed_list", people="titan.u7.people_list",
        story="titan.u7.story_list", writes_flags=True, texts="titan.u7.text_list",
        animations="titan.u7.animation_list",
    ),
    GameMeta("uw2", "uw2", "uw2", "dos", "uw2", install="titan.uw2.install",
             maps="titan.uw2.map_list", palettes="titan.uw2.palette_list",
             archives="titan.uw2.archive_list", pictures="titan.uw2.picture_list",
             picture_subjects=("sprites", "tiles", "gumps", "scenes"),
             fonts="titan.uw2.font_list", types="titan.uw2.type_list",
             sounds="titan.uw2.sound_list", placed="titan.uw2.placed_list",
             people="titan.uw2.people_list", people_subjects=("npcs", "monsters"),
             texts="titan.uw2.text_list", models="titan.uw2.model_list",
             animations="titan.uw2.animation_list"),
    GameMeta(
        "u8", "u8", "u8", "dos", "u8",
        install="titan.u8.install", saves="titan.u8.saves", path_kinds="U8_PATH_KINDS",
        flavors="titan.u8.flavors", maps="titan.u8.map_list",
        palettes="titan.u8.palette_list",
        archives="titan.u8.archive_list", pictures="titan.u8.picture_list",
        fonts="titan.u8.font_list", types="titan.u8.type_list",
        sounds="titan.u8.sound_list",
        placed="titan.u8.placed_list",
        people="titan.u8.people_list", people_subjects=("npcs", "monsters"),
        story="titan.u8.story_list", texts="titan.u8.text_list",
        animations="titan.u8.animation_list",
        picture_subjects=("sprites", "gumps"),  # its ground is made of shapes too
    ),
    GameMeta(
        "uo", "uo", "uo", "windows", "uo",
        install="titan.uo.installs", flavors="titan.uo.flavors", maps="titan.uo.map_list",
        palettes="titan.uo.palette_list",
        archives="titan.uo.archive_list", pictures="titan.uo.picture_list",
        fonts="titan.uo.font_list", types="titan.uo.type_list",
 places="titan.uo.place_list",
        sounds="titan.uo.sound_list",
        placed="titan.uo.placed_list", placed_subjects=("objects",),
        texts="titan.uo.text_list", text_subjects=("text",),
        animations="titan.uo.animation_list",
    ),
    GameMeta(
        "u9", "u9", "u9", "windows", "u9",
        install="titan.u9.install", saves="titan.u9.saves", path_kinds="U9_PATH_KINDS",
        maps="titan.u9.map_list", palettes="titan.u9.palette_list",
        archives="titan.u9.archive_list", pictures="titan.u9.picture_list",
        fonts="titan.u9.font_list", types="titan.u9.type_list",
 places="titan.u9.place_list",
        sounds="titan.u9.sound_list",
        placed="titan.u9.placed_list", people="titan.u9.people_list",
        story="titan.u9.story_list", texts="titan.u9.text_list",
        models="titan.u9.model_list", animations="titan.u9.animation_list",
    ),
)  # fmt: skip
"""Every game and platform titan supports. A game absent here is unsupported.

Each row also names the modules that support it (installs, saves, mods, config
path kinds), so a game is registered in one place. They are imported only when
called; a module two rows share (U7 BG and SI) gets the game id."""


def _shared(field_name: str, module: Optional[str]) -> bool:
    return sum(getattr(entry, field_name) == module for entry in GAMES) > 1


_BY_ID = {entry.id: entry for entry in GAMES}


def get_game(game_id: str) -> Optional[GameMeta]:
    """Return the entry for *game_id*, or ``None`` if titan doesn't support it."""
    return _BY_ID.get(game_id)


# --- commands ------------------------------------------------------------

ANY_PARAM = "*"
"""``batch_with`` entry meaning: any parameter other than ``game``."""

PARAM_KINDS = frozenset(
    {
        "save",  # a save slot, save file or save folder for this game
        "mod",  # a mod or Exult custom game key for this game (list_mods)
        "palette",  # a palette file
        "install-file",  # a file inside the game install
        "install-dir",  # a folder of the game install: its root, STATIC, a patch folder
        "input-file",
        "input-dir",
        "output-file",
        "output-dir",
        "working-dir",  # extracted intermediate data, e.g. U8 shapes/ and globs/
        "recipe",  # a TOML recipe that replaces a wizard
        "format",  # picks the output format: a choice (csv -> table, json -> json,
        # anything else -> text) or a --json flag (set -> json, unset -> text)
    }
)
"""What a tagged parameter can mean; front ends pick a widget per kind."""

RESULT_KINDS = frozenset(
    {
        "image",  # an image at the output-file parameter
        "table",  # CSV rows, in the output file or on stdout
        "json",  # one JSON document, in the output file or on stdout
        "text",  # plain text, in the output file or on stdout
        "files",  # new files in the output-dir parameter
        "file",  # one file a front end can't preview (archive, shape, model, save)
    }
)
"""What a command can produce; a ``format`` parameter picks between several."""

_ATTR = "__titan_meta__"
_F = TypeVar("_F", bound=Callable[..., object])


@dataclass(frozen=True)
class CommandMeta:
    """What a command's parameters can't say about it."""

    interactive: bool = False
    """Prompts or opens an interactive UI, so it needs a terminal with stdin."""
    batch_with: tuple[str, ...] = ()
    """For an ``interactive`` command: parameter names that each make it run
    without prompting. Empty means it always prompts. ``ANY_PARAM`` means any
    parameter other than ``game``."""
    params: Mapping[str, str] = field(default_factory=dict)
    """``{parameter name: kind}``, e.g. ``{"nonfixed": "save"}``; kinds are
    from :data:`PARAM_KINDS`."""
    results: tuple[str, ...] = ()
    """What the command can produce, from :data:`RESULT_KINDS`. Empty means
    unknown: show the log."""
    recipe: Optional[str] = None
    """``"module:function"`` returning the :class:`RecipeSpec` its ``recipe``
    parameter reads; use :meth:`recipe_spec`. Named, not imported, so tagging
    a command doesn't load the wizard."""
    resources: Mapping[str, str] = field(default_factory=dict)
    """``{parameter name: install resource}`` for ``install-file``,
    ``install-dir``, ``working-dir`` and ``palette`` parameters a front end can fill from a
    detected install: a key of :attr:`Installation.resources` (and of the
    game's ``[<section>.paths]``), or ``"root"`` for :attr:`Installation.root`.
    A parameter without one is still from the install; titan just can't name
    which file (any FLX, say)."""
    subject: str = ""
    """What the command is about, the id of one of :data:`SUBJECTS`; front ends
    group commands by it. Every visible command has one."""
    action: str = ""
    """What the command does with it, an id from :data:`ACTIONS`. Every visible
    command has one."""
    advanced: bool = False
    """For studying the game's files rather than using what's in them (opcode
    counts, derived caches, tables only an authoring tool reads). Front ends keep
    it out of the way until asked."""
    option_groups: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    """``{parameter: options that only matter once it is set}`` (a flag on, a
    value given), e.g. ``{"grid": ("grid_size",)}``. Front ends show them under
    it, and only while it is set."""
    option_alternatives: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    """``{flag: options used instead of it}``, shown while the flag is off, e.g.
    ``{"full": ("superchunk", ...)}``."""
    defaults: Mapping[str, str] = field(default_factory=dict)
    """``{parameter: what leaving it out amounts to}``, where the signature's
    default can't say because the command works it out (``"true"``/``"false"``
    for a flag). Within an :attr:`option_groups` entry, the value while its
    parent is set."""
    labels: Mapping[str, str] = field(default_factory=dict)
    """``{parameter: what a form calls it}`` where the option's name doesn't say it
    well (``{"exclude": "Render exclusions"}``)."""
    option_sets: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    """``{title: options}`` shown together behind one switch of that title, for
    options with no parent of their own (U8's ``--no-*`` type-flag exclusions, UW2's
    geometry tuning). Off, none of them is sent."""
    game: str = ""
    """The one game it is for, by :attr:`GameMeta.id`, where games that share its group
    have no use for it (``u3 map-create`` makes a map of the NES version, ``"u3nes"``).
    Empty means the group's games in general, those that need no install aside: they
    have only the commands that name them."""

    def recipe_spec(self) -> Optional[RecipeSpec]:
        """The recipe this command reads, or ``None``. Imports the recipe module."""
        if not self.recipe:
            return None
        module, _, name = self.recipe.partition(":")
        return getattr(import_module(module), name)()

    def prompts(self, given: Iterable[str]) -> bool:
        """Whether a run with the parameters named in *given* will prompt.

        A parameter named ``interactive`` (an explicit ``--interactive``)
        always asks for prompts.
        """
        if not self.interactive:
            return False
        names = set(given) - {"game"}
        if "interactive" in names:
            return True
        if not self.batch_with:
            return True
        if ANY_PARAM in self.batch_with:
            return not names
        return not names & set(self.batch_with)


def meta(
    *,
    interactive: bool = False,
    batch_with: Iterable[str] = (),
    params: Optional[Mapping[str, str]] = None,
    results: Iterable[str] = (),
    recipe: Optional[str] = None,
    resources: Optional[Mapping[str, str]] = None,
    subject: str = "",
    action: str = "",
    advanced: bool = False,
    option_groups: Optional[Mapping[str, Iterable[str]]] = None,
    option_alternatives: Optional[Mapping[str, Iterable[str]]] = None,
    defaults: Optional[Mapping[str, str]] = None,
    labels: Optional[Mapping[str, str]] = None,
    option_sets: Optional[Mapping[str, Iterable[str]]] = None,
    game: str = "",
) -> Callable[[_F], _F]:
    """Attach :class:`CommandMeta` to a command function.

    The command's path comes from where the function sits in titan's command
    tree, not from its name, so one function registered twice gets both paths.
    Common inputs (``--gamedir``, U9's configured FILE arguments, U8 options
    named like ``[u8.paths]`` keys, ...) get their kind and resource from
    :mod:`titan._input_kinds`; tag only what those rules don't cover.
    """
    info = CommandMeta(
        interactive,
        tuple(batch_with),
        dict(params or {}),
        tuple(results),
        recipe,
        dict(resources or {}),
        subject,
        action,
        advanced,
        {key: tuple(names) for key, names in (option_groups or {}).items()},
        {key: tuple(names) for key, names in (option_alternatives or {}).items()},
        dict(defaults or {}),
        dict(labels or {}),
        {title: tuple(names) for title, names in (option_sets or {}).items()},
        game,
    )

    def decorate(fn: _F) -> _F:
        setattr(fn, _ATTR, info)
        return fn

    return decorate


@lru_cache(maxsize=1)
def command_metas() -> dict[tuple[str, ...], CommandMeta]:
    """Every tagged command, keyed by its full path, e.g. ``("u7", "shape-create")``.

    ``params`` and ``resources`` include what :mod:`titan._input_kinds` works
    out for common inputs; explicit tags win. Builds titan's command tree on
    first call (about two seconds).
    """
    import typer.main

    from titan._input_kinds import merge_inputs
    from titan.cli import app

    found: dict[tuple[str, ...], CommandMeta] = {}

    def walk(command: object, path: tuple[str, ...]) -> None:
        children = getattr(command, "commands", None)
        if children:
            for name, child in children.items():
                walk(child, (*path, name))
            return
        info = getattr(getattr(command, "callback", None), _ATTR, None)
        if isinstance(info, CommandMeta):
            params, resources = merge_inputs(path, command.params, info)
            found[path] = replace(info, params=params, resources=resources)

    walk(typer.main.get_command(app), ())
    return found


def command_meta(*path: str) -> Optional[CommandMeta]:
    """Metadata for the command at *path* (``"u7", "shape-create"``), or ``None``."""
    return command_metas().get(path)


# --- recipes -------------------------------------------------------------

RECIPE_TYPES = frozenset({"str", "int", "bool", "path", "int-list"})
"""Value types a :class:`RecipeField` can hold."""


@dataclass(frozen=True)
class RecipeField:
    """One ``[section] key`` of a wizard's TOML recipe."""

    section: str
    key: str
    type: str
    """From :data:`RECIPE_TYPES`."""
    default: object = None
    """What the command uses when the field is left out. ``None`` means the
    command works it out (from a preset, the archive, Exult's config, ...);
    ``help`` says how."""
    help: str = ""
    choices: tuple[object, ...] = ()
    """Allowed values; with ``open`` they are suggestions and any value is allowed."""
    open: bool = False
    """``choices`` are named presets; a path (of ``kind``) is also accepted."""
    kind: Optional[str] = None
    """For paths, what the path is, from :data:`PARAM_KINDS`."""
    required: bool = False
    when: Optional[tuple[str, tuple[object, ...]]] = None
    """``("section.key", values)``: the field only matters when that field has
    one of *values*. A front end shows it while that field is still unset."""

    @property
    def name(self) -> str:
        """``"section.key"``, the name :meth:`RecipeSpec.to_toml` takes."""
        return f"{self.section}.{self.key}"


@dataclass(frozen=True)
class RecipeSpec:
    """The recipe a wizard command reads with its ``param`` option.

    Relative paths in a recipe are relative to the recipe file, so a front end
    that writes one to a temporary folder should pass absolute paths.
    """

    param: str
    """The command parameter that takes the recipe file (``"config"``)."""
    fields: tuple[RecipeField, ...]

    def field(self, name: str) -> Optional[RecipeField]:
        """The field called ``"section.key"``, or ``None``."""
        return next((f for f in self.fields if f.name == name), None)

    def to_toml(self, values: Mapping[str, object]) -> str:
        """A recipe holding *values* (``{"section.key": value}``); ``None`` values
        are left out. Raises ``ValueError`` for unknown fields or bad values."""
        import tomli_w

        data: dict[str, dict[str, object]] = {}
        for name, value in values.items():
            spec = self.field(name)
            if spec is None:
                raise InvalidDataError(f"Unknown recipe field: {name}")
            if value is None:
                continue
            data.setdefault(spec.section, {})[spec.key] = _recipe_value(spec, value)
        missing = [
            f.name
            for f in self.fields
            if f.required and f.key not in data.get(f.section, {})
        ]
        if missing:
            raise InvalidDataError(f"Missing recipe fields: {', '.join(missing)}")
        return tomli_w.dumps(data)


def _recipe_value(spec: RecipeField, value: object) -> object:
    def bad() -> ValueError:
        return ValueError(f"{spec.name}: expected {spec.type}, got {value!r}")

    if spec.type == "bool":
        if not isinstance(value, bool):
            raise bad()
        return value
    if spec.type == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise bad()
        result: object = value
    elif spec.type == "int-list":
        if not isinstance(value, (list, tuple)) or any(
            isinstance(v, bool) or not isinstance(v, int) for v in value
        ):
            raise bad()
        return list(value)
    elif isinstance(value, Path):
        result = value.as_posix()
    elif isinstance(value, str) and value:
        result = value
    else:
        raise bad()
    if spec.choices and not spec.open and result not in spec.choices:
        choices = ", ".join(map(str, spec.choices))
        raise InvalidDataError(f"{spec.name}: {value!r} is not one of {choices}")
    return result


# --- saves ---------------------------------------------------------------


@dataclass(frozen=True)
class SaveInfo:
    """One save a front end can offer for a game's ``save`` parameters."""

    slot: str
    """The value to pass to this game's ``save`` parameters, unchanged. Each
    game decides what it is: U8 uses the slot number (``"3"``); games whose
    commands take paths use the full path."""
    path: Path
    name: str
    """The in-game description, or ``""``."""
    modified: float
    """File modification time (``st_mtime``)."""


_SAVE_PROVIDERS = {
    entry.id: (entry.saves, _shared("saves", entry.saves))
    for entry in GAMES
    if entry.saves
}
"""From :data:`GAMES`: game id -> (module, takes game id). The module has ``list_saves(config)`` and
``resolve_save(value, config)``; a shared module (U7 BG and SI) also gets the
game id: ``list_saves(config, game_id)``."""


def has_saves(game_id: str) -> bool:
    """Whether titan can list saves for *game_id*."""
    return game_id in _SAVE_PROVIDERS


def _save_provider(game_id: str):
    entry = _SAVE_PROVIDERS.get(game_id)
    return import_module(entry[0]) if entry else None


def _loaded_config(config: Optional[dict]) -> dict:
    if config is not None:
        return config
    from titan._config import get_config

    return get_config()


def list_saves(
    game_id: str, config: Optional[dict] = None, mod: Optional[str] = None
) -> list[SaveInfo]:
    """Saves for *game_id* found through titan's config; ``[]`` if none or unsupported.

    *config* is a loaded config (:func:`titan._config.load_config`); by default
    the one titan already loaded. *mod* (a :func:`list_mods` key) lists that
    mod's saves instead; ``[]`` for a game without mods.
    """
    provider = _save_provider(game_id)
    if provider is None or (mod and not has_mods(game_id)):
        return []
    extra = (game_id,) if _SAVE_PROVIDERS[game_id][1] else ()
    if mod:
        return provider.list_saves(_loaded_config(config), *extra, mod=mod)
    return provider.list_saves(_loaded_config(config), *extra)


@dataclass(frozen=True)
class ModInfo:
    """One mod (or Exult custom game) a front end can offer for ``mod`` parameters."""

    key: str
    """The value to pass to ``mod`` parameters (``--mod``)."""
    title: str
    kind: str
    """``"mod"`` or ``"exult-game"``."""
    played: bool
    """Whether it has live game state (a GAMEDAT with ``npc.dat``)."""
    paths: Mapping[str, Path] = field(default_factory=dict)
    """What was found: ``install_dir``, ``profile_dir``, ``patch``, ``static``,
    ``gamedat``, ``saves``, ``archive`` (only those it has)."""
    problems: Mapping[str, str] = field(default_factory=dict)
    """Configured path key -> ``"NOT FOUND"``."""


_MOD_PROVIDERS = {entry.id: entry.mods for entry in GAMES if entry.mods}
"""From :data:`GAMES`: game id -> module with ``list_mods(config, game_id)``."""


def has_mods(game_id: str) -> bool:
    """Whether titan can list mods for *game_id* (U7 BG and SI)."""
    return game_id in _MOD_PROVIDERS


def list_mods(game_id: str, config: Optional[dict] = None) -> list[ModInfo]:
    """Mods and Exult custom games for *game_id*, sorted by title; ``[]`` if unsupported.

    *config* is a loaded config; by default the one titan already loaded.
    """
    module = _MOD_PROVIDERS.get(game_id)
    if module is None:
        return []
    return import_module(module).list_mods(_loaded_config(config), game_id)


def resolve_save(
    game_id: str, value: Optional[str], config: Optional[dict] = None
) -> Optional[Path]:
    """The save file or folder a ``save`` parameter value means, or ``None``."""
    provider = _save_provider(game_id)
    if provider is None:
        return Path(value).expanduser() if value else None
    return provider.resolve_save(value, _loaded_config(config))


# --- installs ------------------------------------------------------------

STORE_LABELS = {
    "steam": "Steam",
    "gog": "GOG",
    "lutris": "Lutris",
    "ea": "EA",
    "origin": "UO client registry",
    "windows": "Windows installer",
    "folder": "search folder",
}
""":attr:`InstallSource.store` -> a name to show people."""


@dataclass(frozen=True)
class InstallSource:
    """Where a store or launcher records a game folder (see :mod:`titan._stores`)."""

    store: str
    """``"steam"``, ``"gog"``, ``"lutris"`` (a Lutris game from no store) or
    ``"folder"`` (a ``[search] folders`` entry)."""
    store_id: str
    """The store's id for the product (Steam app id, GOG product id), or ``""``."""
    title: str
    """The product's name as the store records it (may be a bundle's)."""
    path: Path
    """The folder the store records; the game may sit a level or two inside."""
    found_by: str
    """The record read: ``"steam-manifest"``, ``"gog-registry"``,
    ``"heroic-manifest"``, ``"lutris-db"`` or ``"search-folder"``."""

    @property
    def label(self) -> str:
        """``"Steam"``, ``"GOG"``, ...; Heroic's GOG installs say ``"GOG (Heroic)"``."""
        name = STORE_LABELS.get(self.store, self.store)
        if self.found_by == "heroic-manifest":
            return f"{name} (Heroic)"
        if self.found_by == "lutris-db" and self.store != "lutris":
            return f"{name} (Lutris)"
        return name


@dataclass(frozen=True)
class Installation:
    """One game install titan found, and what it found in it."""

    game_id: str
    """The :data:`GAMES` id this install belongs to."""
    root: Path
    """The folder ``[<section>.game] base`` names."""
    resources: Mapping[str, Path] = field(default_factory=dict)
    """Files and folders found, keyed like ``[<section>.paths]`` where the game
    has that section (UW1, UW2 and UO name their own keys)."""
    problems: Mapping[str, str] = field(default_factory=dict)
    """Resource key -> what's wrong (``"NOT FOUND"``, ``"INVALID: ..."``) for
    the files a valid install needs. Empty for a usable install. The key ``"root"``
    says the game isn't there at all: :attr:`root` doesn't exist (``"NOT FOUND"``) or
    holds none of its files."""
    settings: Mapping[str, str] = field(default_factory=dict)
    """Other facts ``[<section>.game]`` records, e.g. U8 ``language``."""
    configured: frozenset[str] = frozenset()
    """For :func:`configured_install`: the resource keys ``[<section>.paths]``
    sets explicitly (the rest were detected). Empty for a detected install."""
    source: Optional[InstallSource] = None
    """For :func:`find_installs` and :func:`store_installs`: the store record
    whose folder holds this install; ``None`` when it was found by looking in
    the usual folders, or for :func:`configured_install`."""

    @property
    def valid(self) -> bool:
        """Whether every file the game needs is present and readable."""
        return not self.problems


@dataclass(frozen=True)
class StoreInstall:
    """A store record that may hold a game, and what titan found there."""

    source: InstallSource
    status: str
    """``"verified"`` (a valid install is there), ``"registered"`` (the store
    lists it but titan found no complete install: :attr:`install` says what's
    wrong when titan found the game at all) or ``"missing"`` (the folder the
    store records doesn't exist)."""
    install: Optional[Installation] = None


_INSTALL_PROVIDERS = {
    entry.id: (entry.install, _shared("install", entry.install))
    for entry in GAMES
    if entry.install
}
"""From :data:`GAMES`: game id -> (module, takes game id). The module has
``install_candidates(config)``, ``discover_installs(path)`` and
``install_config(install)``; a shared module (U7 BG and SI) also gets the game
id as the last argument of the first two."""


def has_install_support(game_id: str) -> bool:
    """Whether titan can find and check installs of *game_id*."""
    return game_id in _INSTALL_PROVIDERS


def _install_provider(game_id: str):
    entry = _INSTALL_PROVIDERS.get(game_id)
    if entry is None:
        raise KeyError(f"titan finds no installs for {game_id!r}")
    return import_module(entry[0]), ((game_id,) if entry[1] else ())


def install_candidates(game_id: str, config: Optional[dict] = None) -> list[Path]:
    """Folders worth checking for *game_id*: the configured base first, then
    the folders stores and launchers record for it (:mod:`titan._stores`), then
    the usual GOG, Steam and manual locations. Most guesses won't exist."""
    from titan import _stores

    provider, extra = _install_provider(game_id)
    loaded = _loaded_config(config)
    game = get_game(game_id)
    section = (
        loaded.get(game.config_section, {}) if game and game.config_section else {}
    )
    base = section.get("game", {}).get("base") if isinstance(section, dict) else None
    configured = [Path(str(base)).expanduser()] if base else []
    stored = [record.path for record in _stores.matching(game_id, loaded)]
    return list(
        dict.fromkeys(
            [*configured, *stored, *provider.install_candidates(loaded, *extra)]
        )
    )


def _source_for(root: Path, records: list[InstallSource]) -> Optional[InstallSource]:
    """The store record whose folder is *root* or holds it (the nearest one)."""

    def key(path: Path) -> str:
        return os.path.normcase(os.path.abspath(path))

    target = key(root)
    best: Optional[InstallSource] = None
    for record in records:
        folder = key(record.path)
        if target == folder or target.startswith(folder.rstrip("\\/") + os.sep):
            if best is None or len(folder) > len(key(best.path)):
                best = record
    return best


def discover_installs(game_id: str, path: Path) -> list[Installation]:
    """Installs of *game_id* at or a few levels below *path*, valid or not.

    ``[]`` means nothing there looks like the game. An install with
    :attr:`Installation.problems` is the game, but incomplete or damaged.
    """
    provider, extra = _install_provider(game_id)
    return provider.discover_installs(Path(path).expanduser(), *extra)


def inspect_install(game_id: str, path: Path) -> Optional[Installation]:
    """The install of *game_id* at *path* (preferring a valid one), or ``None``."""
    found = discover_installs(game_id, path)
    return next((item for item in found if item.valid), found[0] if found else None)


def find_installs(game_id: str, config: Optional[dict] = None) -> list[Installation]:
    """Every install of *game_id* in :func:`install_candidates`, each root once.

    An install inside a folder a store records carries that record as
    :attr:`Installation.source`.
    """
    from titan import _stores

    records = _stores.matching(game_id, _loaded_config(config))
    found: dict[Path, Installation] = {}
    for candidate in install_candidates(game_id, config):
        for install in discover_installs(game_id, candidate):
            if install.root not in found:
                found[install.root] = replace(
                    install, source=_source_for(install.root, records)
                )
    return list(found.values())


def store_installs(game_id: str, config: Optional[dict] = None) -> list[StoreInstall]:
    """What each store record that may hold *game_id* actually holds.

    One entry per record (a bundle can hold several games, so one folder can
    appear for several ids). A ``[search] folders`` entry is listed only when
    the game is there. No network access: records come from the launchers'
    own files (:mod:`titan._stores`).
    """
    from titan import _stores

    results = []
    for record in _stores.matching(game_id, _loaded_config(config)):
        if not record.path.is_dir():
            if record.store != "folder":
                results.append(StoreInstall(record, "missing"))
            continue
        found = [
            replace(item, source=record)
            for item in discover_installs(game_id, record.path)
        ]
        valid = next((item for item in found if item.valid), None)
        if valid is not None:
            results.append(StoreInstall(record, "verified", valid))
        elif found or record.store != "folder":
            results.append(
                StoreInstall(record, "registered", found[0] if found else None)
            )
    return results


def install_config(install: Installation) -> dict:
    """The ``titan.toml`` section that selects *install*, as
    ``{section: {"game": {...}, "paths": {...}, ...}}``."""
    provider, _ = _install_provider(install.game_id)
    section = get_game(install.game_id).config_section  # type: ignore[union-attr]
    return {section: provider.install_config(install)}


def configure_install(install: Installation, path: Path) -> Optional[Path]:
    """Make *install* the one the ``titan.toml`` at *path* selects for its game.

    What ``titan setup`` does for one game, without questions: *install* comes from
    :func:`find_installs` or, for a folder someone chose, :func:`inspect_install`.
    Everything else in the file stays (its comments don't); paths set inside the old
    folder become the new install's. Returns the backup of the file as it was, or
    ``None`` when there was no file yet.

    Raises :class:`~titan.errors.InvalidDataError` for an install with
    :attr:`Installation.problems`, and :class:`~titan.errors.ConfigFileError` for a
    file titan can't read; neither changes anything.
    """
    from titan._setup_config import configure_install as configure

    return configure(install, path)


def refresh_installs() -> None:
    """Read the stores' and launchers' records again on the next question about
    installs, to notice a game installed or removed since. They are kept for half a
    minute otherwise."""
    from titan import _stores

    _stores.refresh()


def configured_install(
    game_id: str, config: Optional[dict] = None
) -> Optional[Installation]:
    """The install *config* selects for *game_id*: what commands use by default.

    ``root`` is ``[<section>.game] base`` as configured. ``resources`` are
    what :func:`inspect_install` finds there, with each ``[<section>.paths]``
    key on top (relative paths are under the base). A configured path that
    doesn't exist is left out of ``resources`` and reported in ``problems``
    as ``"NOT FOUND"``, and a folder without the game (deleted, moved, or never the
    game's) as ``problems["root"]``; a ``working-dir`` that doesn't exist yet stays in
    ``resources`` (commands extract into it) and is reported as
    ``"NOT EXTRACTED"``. ``settings`` are the other ``[<section>.game]`` keys
    (U8 ``language``) over what detection found. ``None`` when the config
    sets no base.

    A game whose install module defines ``configured_install(config)`` decides
    itself (UO: ``[uo.game] install`` names a ``[uo.installs.*]`` entry).
    """
    game = get_game(game_id)
    if game is None or game.config_section is None:
        return None
    install = _selected_install(game, _loaded_config(config))
    if install is None or _game_is_there(install, game.config_section):
        return install
    status = "INVALID: none of the game's files" if install.root.is_dir() else NOT_FOUND
    return replace(install, problems={"root": status, **install.problems})


NOT_FOUND = "NOT FOUND"
"""An :attr:`Installation.problems` value: there is no such file or folder."""


def _game_is_there(install: Installation, section: str) -> bool:
    """Whether titan has any of the game's own files, in the configured folder or
    elsewhere (Exult's copy, absolute paths). Saves and extracted data don't count."""
    if install.root == Path():  # no folder configured: every path is the user's own
        return True
    for key, path in install.resources.items():
        kind = path_kind(section, key)
        if kind in ("install-file", "install-dir") or (
            kind is None and path.is_relative_to(install.root)
        ):
            if path.exists():
                return True
    return False


def _selected_install(game: GameMeta, config: dict) -> Optional[Installation]:
    """:func:`configured_install` before checking that the game is there."""
    game_id = game.id
    section_name = game.config_section or game_id
    if game_id in _INSTALL_PROVIDERS:
        provider, extra = _install_provider(game_id)
        hook = getattr(provider, "configured_install", None)
        if hook is not None:
            return hook(config, *extra)
    from titan._config import resolve_config_path

    section = config.get(section_name, {})
    base = section.get("game", {}).get("base")
    if not base:
        return None
    root = Path(str(base)).expanduser()
    found = None
    if root.is_dir() and game_id in _INSTALL_PROVIDERS:
        found = inspect_install(game_id, root)
    resources = dict(found.resources) if found else {}
    problems: dict[str, str] = {}
    for key, value in section.get("paths", {}).items():
        if not isinstance(value, (str, Path)):
            continue
        path = resolve_config_path(value, root)
        if path is not None and path.exists():
            resources[key] = path
        elif path is not None and path_kind(section_name, key) == "working-dir":
            resources[key] = path
            problems[key] = "NOT EXTRACTED"
        else:
            resources.pop(key, None)
            problems[key] = "NOT FOUND"
    settings = dict(found.settings) if found else {}
    settings.update(
        (key, str(value))
        for key, value in section.get("game", {}).items()
        if key != "base" and isinstance(value, (str, int, float, bool))
    )
    configured = frozenset(
        key
        for key, value in section.get("paths", {}).items()
        if isinstance(value, (str, Path))
    )
    return Installation(game_id, root, resources, problems, settings, configured)


# --- flavors ---------------------------------------------------------------


@dataclass(frozen=True)
class Flavor:
    """One way a game can be worked on: an install, the engine whose state and
    saves are used, and the content (a mod, a client). A front end offers these
    instead of raw installs and options; see :func:`list_flavors`.

    To act on a flavor, run commands with :func:`flavor_config` as their
    ``titan.toml`` (so every input titan fills from the configured install comes
    from this flavor) and pass :attr:`args`.
    """

    game_id: str
    key: str
    """Stable within the game, e.g. ``"configured"``, ``"exult"``, ``"dos"``,
    ``"mod:Keyring"``, ``"client:uof"``, ``"steam:3067560"``."""
    title: str
    """A short name without the game's (``"Exult"``, ``"Keyring"``, ``"Steam"``)."""
    kind: str
    """``"install"``, ``"engine"``, ``"mod"``, ``"exult-game"``, ``"client"``, or ``"none"``
    (:func:`bare_flavor`)."""
    install: Optional[Installation] = None
    """The install it reads; its :attr:`~Installation.problems` say what's missing."""
    engine: str = ""
    """Whose live state and saves it uses: ``"dos"``, ``"exult"``,
    ``"pentagram"``, ``"scummvm"``, or ``""`` (the game's own, or none)."""
    parent: str = ""
    """The :attr:`key` of the flavor this one belongs under (a mod under Exult)."""
    args: Mapping[str, str] = field(default_factory=dict)
    """Command parameter name -> value that selects it (``{"mod": "Keyring"}``,
    ``{"client": "uof"}``); a command without that parameter ignores it."""
    config: Mapping[str, object] = field(default_factory=dict)
    """``titan.toml`` sections to lay over the user's config (see
    :func:`flavor_config`); empty means the config already selects it."""
    saves_readable: bool = True
    """Whether titan can read this flavor's saves; ``False`` when they're in a
    format titan doesn't decode yet (:attr:`notes` says which)."""
    notes: tuple[str, ...] = ()
    """Facts to show people, e.g. why its saves can't be read."""
    default: bool = False
    """The flavor plain commands use (the configured install)."""


_FLAVOR_PROVIDERS = {
    entry.id: (entry.flavors, _shared("flavors", entry.flavors))
    for entry in GAMES
    if entry.flavors
}
"""From :data:`GAMES`: game id -> (module, takes game id)."""


def families() -> list[tuple[str, list[GameMeta]]]:
    """``(family, games)`` in :data:`GAMES` order: games a front end shows together."""
    grouped: dict[str, list[GameMeta]] = {}
    for entry in GAMES:
        grouped.setdefault(entry.family or entry.game, []).append(entry)
    return list(grouped.items())


def known_installs(
    game_id: str, config: Optional[dict] = None
) -> list[tuple[Installation, bool]]:
    """The installs a person pointed titan at: the configured one (``True``),
    then valid installs a store records or a ``[search] folders`` entry holds,
    each root once. Never titan's own folder-name guesses."""
    loaded = _loaded_config(config)
    found: list[tuple[Installation, bool]] = []
    seen: set[str] = set()

    def key(path: Path) -> str:
        return os.path.normcase(os.path.abspath(path))

    try:
        configured = configured_install(game_id, loaded)
    except TitanError:
        configured = None
    if configured is not None:
        from titan import _stores

        if configured.source is None:
            source = _source_for(configured.root, _stores.matching(game_id, loaded))
            configured = replace(configured, source=source)
        found.append((configured, True))
        seen.add(key(configured.root))
    if has_install_support(game_id):
        for record in store_installs(game_id, loaded):
            install = record.install
            if (
                record.status == "verified"
                and install
                and key(install.root) not in seen
            ):
                seen.add(key(install.root))
                found.append((install, False))
    return found


_PLATFORM_STORES = frozenset({"steam", "gog", "lutris"})
"""Stores whose name says more than the product's (the product is the game)."""


def _install_title(install: Installation, configured: bool) -> str:
    source = install.source
    if source is not None:
        if source.store in _PLATFORM_STORES:
            return source.label
        if source.store != "folder" and source.title:
            return (
                source.title
            )  # EA, UO registry, Windows installer: the product's name
        return install.root.name
    return "Configured install" if configured else install.root.name


def _install_key(install: Installation, configured: bool) -> str:
    if configured:
        return "configured"
    source = install.source
    if source is not None and source.store != "folder" and source.store_id:
        return f"{source.store}:{source.store_id}"
    return "folder:" + install.root.as_posix()


def default_flavors(game_id: str, config: Optional[dict] = None) -> list[Flavor]:
    """One flavor per :func:`known_installs` entry, the configured one first and
    default. What a game without a flavor provider gets; providers build on it."""
    flavors = []
    for install, configured in known_installs(game_id, config):
        flavors.append(
            Flavor(
                game_id,
                _install_key(install, configured),
                _install_title(install, configured),
                "install",
                install,
                config={} if configured else install_config(install),
                default=configured,
            )
        )
    return flavors


def list_flavors(game_id: str, config: Optional[dict] = None) -> list[Flavor]:
    """Every flavor of *game_id* titan can work on: installs, engines, mods and
    clients, built from what's configured, what stores record and what the
    engines' own settings say (no folder guessing, no network).

    A game with a flavor provider (:attr:`GameMeta.flavors`) lists its own;
    every other game gets :func:`default_flavors`. ``[]`` means titan knows no
    install of the game yet (``titan setup``).
    """
    loaded = _loaded_config(config)
    entry = _FLAVOR_PROVIDERS.get(game_id)
    if entry is None:
        return default_flavors(game_id, loaded)
    module, shared = entry
    provider = import_module(module)
    return provider.list_flavors(loaded, *((game_id,) if shared else ()))


def bare_flavor(game_id: str) -> Flavor:
    """What a game that needs no install (no :attr:`GameMeta.config_section`) is worked on
    as, for :func:`list_maps` and its like: the game and nothing else. There is nothing to
    choose, so :func:`list_flavors` doesn't list it."""
    return Flavor(game_id, "", "", "none", saves_readable=False)


def flavor_config(flavor: Flavor, config: Optional[dict] = None) -> dict:
    """The user's config with *flavor*'s sections laid over it, key by key: a
    key :attr:`Flavor.config` sets (``[u8.paths] savegame``) replaces the
    user's, and everything else (other paths, U7 ``mods``) stays. Write it as
    the ``titan.toml`` a command runs with to make the flavor its default."""
    import copy

    def lay(target: dict, overlay: Mapping) -> None:
        for name, value in overlay.items():
            if isinstance(value, Mapping) and isinstance(target.get(name), dict):
                lay(target[name], value)
            else:
                target[name] = copy.deepcopy(value)

    merged = copy.deepcopy(_loaded_config(config))
    lay(merged, flavor.config)
    return merged


def flavor_saves(flavor: Flavor, config: Optional[dict] = None) -> list[SaveInfo]:
    """The saves *flavor* plays from, for its ``save`` parameters. ``[]`` when
    the game lists no saves or the flavor has none; check
    :attr:`Flavor.saves_readable` before offering them."""
    loaded = _loaded_config(config)
    entry = _FLAVOR_PROVIDERS.get(flavor.game_id)
    if entry is not None:
        module, shared = entry
        provider = import_module(module)
        hook = getattr(provider, "flavor_saves", None)
        if hook is not None:
            return hook(flavor, loaded, *((flavor.game_id,) if shared else ()))
    if not has_saves(flavor.game_id):
        return []
    return list_saves(flavor.game_id, flavor_config(flavor, loaded))


# --- maps ------------------------------------------------------------------


@dataclass(frozen=True)
class MapInfo:
    """One map a flavor has, and how to render it (see :func:`list_maps`)."""

    key: str
    """Stable within the flavor: ``"0"``, ``"0x01"``, ``"region:12"``."""
    title: str
    """What to call it (``"Main world"``, ``"Map 01"``, ``"Britannia"``)."""
    args: Mapping[str, str] = field(default_factory=dict)
    """:func:`map_command` parameter name -> value that renders this map
    (``{"map_num": "1", "map_root": "..."}``, U9 ``{"terrain": "..."}``); give
    them to the command's form, then its other inputs come from the flavor. ``""``
    means leave that parameter out and don't offer it: it would choose another map
    (U5's ``region`` while a whole ``layer`` is drawn)."""
    notes: tuple[str, ...] = ()
    """Facts to show (e.g. where a mod's map comes from, or a U9 region's number)."""


_MAP_PROVIDERS = {entry.id: entry.maps for entry in GAMES if entry.maps}
"""From :data:`GAMES`: game id -> module with ``MAP_COMMAND``, ``MAP_OPTIONS``
and ``list_maps(flavor, config)``."""


def has_maps(game_id: str) -> bool:
    """Whether titan lists maps for *game_id* (:func:`list_maps`)."""
    return game_id in _MAP_PROVIDERS


def map_command(game_id: str) -> Optional[tuple[str, ...]]:
    """The command that renders one of *game_id*'s maps, e.g. ``("u7", "map-render")``."""
    module = _MAP_PROVIDERS.get(game_id)
    return tuple(import_module(module).MAP_COMMAND) if module else None


def map_options(game_id: str) -> tuple[str, ...]:
    """The :func:`map_command` parameters worth offering first on a map page
    (U7 ``full``, ``superchunk``, ``view``, ...); the rest are there too."""
    module = _MAP_PROVIDERS.get(game_id)
    return tuple(getattr(import_module(module), "MAP_OPTIONS", ())) if module else ()


def list_maps(flavor: Flavor, config: Optional[dict] = None) -> list[MapInfo]:
    """The maps *flavor* has, in the game's order: what a map picker offers.

    Read from the flavor's own data (a mod's maps come from its patch folder).
    ``[]`` when the game lists no maps or the flavor has none to show.
    """
    module = _MAP_PROVIDERS.get(flavor.game_id)
    if module is None:
        return []
    return import_module(module).list_maps(flavor, _loaded_config(config))


# --- palettes --------------------------------------------------------------


@dataclass(frozen=True)
class PaletteCycle:
    """A run of palette entries whose colours the game moves through."""

    start: int
    length: int
    name: str = ""
    """What titan or the game's engine calls it (U7 ``"fire"``), or ``""``."""


@dataclass(frozen=True)
class PaletteInfo:
    """One palette a flavor has, with its colours (see :func:`list_palettes`)."""

    key: str
    """Stable within the flavor: ``"slot:3"``, ``"hue:41"``."""
    title: str
    """What to call it (``"Night"``, ``"Hue 41"``)."""
    colors: tuple[tuple[int, int, int], ...] = ()
    """``(r, g, b)``, 8 bits per channel: 256, or a UO hue's 32. Empty with an
    :attr:`error`."""
    args: Mapping[str, str] = field(default_factory=dict)
    """:func:`palette_command` parameter name -> value that exports this palette;
    its other inputs come from the flavor. ``""`` means leave that parameter out and
    don't offer it, as in :attr:`MapInfo.args`."""
    notes: tuple[str, ...] = ()
    """Facts to show: the file it's from, what a mod did to it."""
    roles: Mapping[int, str] = field(default_factory=dict)
    """Entries that aren't plain colours -> what they are (``"transparent in
    sprites"``)."""
    cycles: tuple[PaletteCycle, ...] = ()
    """The entries the game animates."""
    frames: tuple[Mapping[int, tuple[int, int, int]], ...] = ()
    """One round of :attr:`cycles`: for each step, the entries whose colour
    differs from :attr:`colors`. Empty when nothing moves, or titan knows only
    which entries do (U6)."""
    frame_ms: int = 0
    """How long the game shows each step; ``0`` when titan doesn't know."""
    error: str = ""
    """Why titan can't read this palette, else ``""``."""


_PALETTE_PROVIDERS = {entry.id: entry.palettes for entry in GAMES if entry.palettes}
"""From :data:`GAMES`: game id -> module with ``PALETTE_COMMAND``,
``list_palettes(flavor, config)`` and ``all_palettes_args(flavor, config)``."""


def has_palettes(game_id: str) -> bool:
    """Whether titan lists palettes for *game_id* (:func:`list_palettes`)."""
    return game_id in _PALETTE_PROVIDERS


def palette_command(game_id: str) -> Optional[tuple[str, ...]]:
    """The command that exports *game_id*'s palettes, e.g. ``("u7", "palette-export")``."""
    module = _PALETTE_PROVIDERS.get(game_id)
    return tuple(import_module(module).PALETTE_COMMAND) if module else None


def list_palettes(flavor: Flavor, config: Optional[dict] = None) -> list[PaletteInfo]:
    """The palettes *flavor* has, in the game's order, colours included.

    Read from the flavor's own data (a mod's palettes over its base game's). One
    that can't be read is listed with its :attr:`~PaletteInfo.error`. ``[]`` when
    the game lists no palettes or the flavor's file isn't there.
    """
    module = _PALETTE_PROVIDERS.get(flavor.game_id)
    if module is None:
        return []
    return import_module(module).list_palettes(flavor, _loaded_config(config))


def all_palettes_args(
    flavor: Flavor, config: Optional[dict] = None
) -> Optional[dict[str, str]]:
    """:func:`palette_command` parameters that export every palette of
    :func:`list_palettes` in one run (``""``: leave it out), or ``None`` when there's
    no palette file."""
    module = _PALETTE_PROVIDERS.get(flavor.game_id)
    if module is None:
        return None
    return import_module(module).all_palettes_args(flavor, _loaded_config(config))


# --- archives --------------------------------------------------------------


@dataclass(frozen=True)
class ArchiveInfo:
    """One archive a flavor has: a file holding many entries (see :func:`list_archives`).

    :func:`titan.archives.open_archive` reads what's inside, given :attr:`path` and the
    ``archive_format`` of :attr:`args`."""

    key: str
    """Stable within the flavor: the file's path in the install."""
    title: str
    """What to call it: its file name, with the folder it's in where that matters."""
    path: Path
    format: str
    """A key of :data:`titan.archives.ARCHIVE_FORMATS`; ``""`` with an :attr:`error`."""
    slots: int = 0
    """Places for entries, used or not; ``0`` when only reading it all would tell."""
    size: int = 0
    """The file's size in bytes."""
    args: Mapping[str, str] = field(default_factory=dict)
    """:func:`archive_command` parameter name -> value that extracts the whole archive.
    ``""`` means leave that parameter out and don't offer it, as in
    :attr:`MapInfo.args`; put entry numbers (:func:`titan.archives.format_entries`) in
    ``entries`` to extract only those."""
    notes: tuple[str, ...] = ()
    """Facts to show: what it holds, the mod it's from."""
    error: str = ""
    """Why titan can't read this file, else ``""``."""


_ARCHIVE_PROVIDERS = {entry.id: entry.archives for entry in GAMES if entry.archives}
"""From :data:`GAMES`: game id -> module with ``list_archives(flavor, config)``."""


def has_archives(game_id: str) -> bool:
    """Whether titan lists archives for *game_id* (:func:`list_archives`)."""
    return game_id in _ARCHIVE_PROVIDERS


def archive_command(game_id: str) -> Optional[tuple[str, ...]]:
    """The command that extracts one of *game_id*'s archives, e.g.
    ``("u7", "archive-extract")``."""
    game = get_game(game_id)
    return (game.cli_group, "archive-extract") if game and game.archives else None


def list_archives(flavor: Flavor, config: Optional[dict] = None) -> list[ArchiveInfo]:
    """The archives *flavor* has: what an archive picker offers.

    Found in the flavor's own folders (a mod's before its base game's). Files are
    recognised by what's in them, not read through. ``[]`` when the game has no
    archives titan reads, or the flavor's files aren't there.
    """
    module = _ARCHIVE_PROVIDERS.get(flavor.game_id)
    if module is None:
        return []
    return import_module(module).list_archives(flavor, _loaded_config(config))


# --- pictures --------------------------------------------------------------


OWN_PALETTE = "own"
"""A :attr:`PictureSetInfo.palette` that isn't one of the game's list: each picture is
drawn with the palette the game shows it in."""


@dataclass(frozen=True)
class PictureSetInfo:
    """One set of numbered pictures a flavor has: its objects, its portraits, its walls; or
    one of its fonts (see :func:`list_pictures`)."""

    key: str
    """The set's name in every game that has one (``"objects"``, ``"ground"``)."""
    title: str
    """What to call it: ``"Objects"``."""
    path: Path
    """The file it's in (the first, where there are several); a mod's own when it has one."""
    open: Callable[[], "PictureSet"] = field(repr=False, compare=False)
    """Reads the set, for a font a :class:`titan.pictures.Font`. May take seconds for the
    largest; raises ``TitanError`` or ``OSError`` when it can't be read."""
    subject: str = "sprites"
    """The subject the set belongs to (:data:`SUBJECTS`): ``"sprites"``, ``"tiles"``,
    ``"gumps"``, ``"scenes"`` or ``"fonts"``."""
    noun: str = "sprite"
    """What one of its pictures is called: ``"sprite"``, ``"tile"``, ``"pointer"``,
    ``"character"``."""
    palette: str = ""
    """Key of the palette (:func:`list_palettes`) the set is drawn with unless another is
    given; :data:`OWN_PALETTE` when that isn't one palette, or not one of that list; ``""``
    when the pictures have colours of their own (UO, U9, Lazarus)."""
    args: Mapping[str, str] = field(default_factory=dict)
    """:func:`picture_command` parameter name -> value that exports the whole set.
    ``""`` means leave that parameter out and don't offer it, as in
    :attr:`MapInfo.args`; put picture numbers (:func:`titan.archives.format_entries`) in
    ``numbers`` to export only those, and a palette's key in ``palette_name``."""
    notes: tuple[str, ...] = ()
    """Facts to show: the file it's from, the mod that changes it."""


PICTURE_COMMANDS: Mapping[str, str] = {
    "sprites": "sprite-export",
    "tiles": "tileset-export",
    "gumps": "gumpset-export",
    "scenes": "sceneset-export",
    "fonts": "fontset-export",
}
"""Subject -> the command that exports a set of its pictures, in every game that has any."""


def has_pictures(game_id: str, subject: str = "sprites") -> bool:
    """Whether titan lists sets of *subject*'s pictures for *game_id*
    (:func:`list_pictures`)."""
    game = get_game(game_id)
    if game is None:
        return False
    if subject == "fonts":
        return bool(game.fonts)
    return bool(game.pictures and subject in game.picture_subjects)


def picture_command(
    game_id: str, subject: str = "sprites"
) -> Optional[tuple[str, ...]]:
    """The command that exports pictures of one of *game_id*'s sets, e.g.
    ``("u7", "sprite-export")``; ``None`` when it has none of that *subject*."""
    game = get_game(game_id)
    if game is None or not has_pictures(game_id, subject):
        return None
    return (game.cli_group, PICTURE_COMMANDS[subject])


def list_pictures(
    flavor: Flavor, config: Optional[dict] = None, subject: Optional[str] = None
) -> list[PictureSetInfo]:
    """The picture sets *flavor* has and its fonts, or those of one *subject*, the most
    useful first; only whether their files are there is looked at. ``[]`` when the game lists
    none, or its files aren't there."""
    game = get_game(flavor.game_id)
    if game is None:
        return []
    loaded = _loaded_config(config)
    found: list[PictureSetInfo] = []
    if game.pictures and subject != "fonts":
        found += import_module(game.pictures).list_pictures(flavor, loaded)
    if game.fonts and subject in (None, "fonts"):
        found += import_module(game.fonts).list_fonts(flavor, loaded)
    return [info for info in found if subject in (None, info.subject)]


# --- sounds and music ------------------------------------------------------


@dataclass(frozen=True)
class SoundSetInfo:
    """One set of numbered sounds a flavor has: its effects, its speech, its songs (see
    :func:`list_sounds`)."""

    key: str
    """The set's name in every game that has one (``"effects"``, ``"speech"``)."""
    title: str
    """What to call it: ``"Sound effects"``."""
    path: Path
    """The file it's in (the first, where there are several); a mod's own when it has one."""
    open: Callable[[], "SoundSet"] = field(repr=False, compare=False)
    """Reads the set. May take seconds for the largest; raises ``TitanError`` or
    ``OSError`` when it can't be read."""
    subject: str = "sounds"
    """The subject the set belongs to (:data:`SUBJECTS`): ``"sounds"`` or ``"music"``."""
    noun: str = "sound"
    """What one of them is called: ``"sound"``, ``"recording"``, ``"song"``."""
    mt32: bool = False
    """Whether these are songs for the MT-32, whose instruments have other numbers than
    those of today's players: read them with ``gm=True`` to play them. :attr:`args` export
    them that way too (``"gm": "true"``)."""
    args: Mapping[str, str] = field(default_factory=dict)
    """:func:`sound_command` parameter name -> value that exports the whole set.
    ``""`` means leave that parameter out and don't offer it, as in
    :attr:`MapInfo.args`; put sound numbers (:func:`titan.archives.format_entries`) in
    ``numbers`` to export only those."""
    notes: tuple[str, ...] = ()
    """Facts to show: the file it's from, the mod that changes it."""


_SOUND_PROVIDERS = {entry.id: entry.sounds for entry in GAMES if entry.sounds}
"""From :data:`GAMES`: game id -> module with ``list_sounds(flavor, config)``."""


SOUND_COMMANDS: Mapping[str, str] = {
    "sounds": "soundset-export",
    "music": "track-export",
}
"""Subject -> the command that exports a set of its sounds, in every game that has any."""


def has_sounds(game_id: str, subject: str = "sounds") -> bool:
    """Whether titan lists sets of *subject*'s sounds for *game_id* (:func:`list_sounds`)."""
    game = get_game(game_id)
    return bool(game and game.sounds and subject in game.sound_subjects)


def sound_command(game_id: str, subject: str = "sounds") -> Optional[tuple[str, ...]]:
    """The command that exports sounds of one of *game_id*'s sets, e.g.
    ``("u7", "track-export")``; ``None`` when it has none of that *subject*."""
    game = get_game(game_id)
    if game is None or not has_sounds(game_id, subject):
        return None
    return (game.cli_group, SOUND_COMMANDS[subject])


def list_sounds(
    flavor: Flavor, config: Optional[dict] = None, subject: Optional[str] = None
) -> list[SoundSetInfo]:
    """The sound sets *flavor* has, or those of one *subject*, the most useful first; only
    whether their files are there is looked at. ``[]`` when the game lists none, or its
    files aren't there."""
    module = _SOUND_PROVIDERS.get(flavor.game_id)
    if module is None:
        return []
    found = import_module(module).list_sounds(flavor, _loaded_config(config))
    return [info for info in found if subject in (None, info.subject)]


# --- what is on the maps, and who is in the game ----------------------------


@dataclass(frozen=True)
class PlacedSetInfo:
    """What one map holds: its objects, its containers, or its eggs and triggers; or a
    game's people, what they do all day, or its monsters; or what is in one save, or a game's
    story flags; or its kinds of things, or the places on its maps (see
    :func:`list_placed`)."""

    key: str
    """The map's :attr:`MapInfo.key`, where the game lists maps; of people and monsters, who
    aren't listed map by map, ``"people"``, ``"creatures"`` or ``"monsters"``; of a save, its
    :attr:`SaveInfo.slot`; of flags, ``"global"``, ``"talk"`` or ``"quest"``; of kinds of
    things, ``"objects"`` or ``"tiles"``; of places, ``"places"`` or ``"zones"``."""
    title: str
    """What the map or the set is called (``"Main world"``, ``"Dungeon level 0"``,
    ``"People"``); a save's name, or its file's when it has none."""
    path: Path
    """The file they're in (the first, where there are several), or the save."""
    open: Callable[[], "PlacedSet"] = field(repr=False, compare=False)
    """Reads it. May take seconds for the largest; raises ``TitanError`` or ``OSError``
    when it can't be read."""
    subject: str = "objects"
    """The subject the set belongs to (:data:`SUBJECTS`): ``"objects"``, ``"containers"``,
    ``"eggs"``, ``"npcs"``, ``"schedules"``, ``"monsters"``, ``"saves"``, ``"flags"``,
    ``"types"`` or ``"places"``."""
    noun: str = "object"
    """What one of its lines is called: ``"object"``, ``"container"``, ``"egg"``,
    ``"person"``, ``"monster"``, ``"part"`` (of a save), ``"flag"``, ``"type"``,
    ``"place"``."""
    units: str = "tiles"
    """What places are counted in: ``"tiles"``, ``"world units"``."""
    pictures: str = ""
    """The key of the :func:`list_pictures` set that shows these things
    (:attr:`titan.placed.Thing.picture`); ``""`` when there are no pictures of them."""
    portraits: str = ""
    """The key of the set with people's faces (:attr:`titan.placed.Thing.portrait`)."""
    args: Mapping[str, str] = field(default_factory=dict)
    """:func:`placed_command` parameter name -> value that exports the whole set.
    ``""`` means leave that parameter out and don't offer it, as in
    :attr:`MapInfo.args`; put numbers (:func:`titan.archives.format_entries`) in ``numbers``
    to export only those lines."""
    notes: tuple[str, ...] = ()
    """Facts to show: the file it's from, the mod that changes it."""
    writer: Optional["FlagWriter"] = field(default=None, repr=False, compare=False)
    """Of a save's story flags: writes a copy of the save with others set. ``None`` when titan
    can't, and for the flags of a new game."""


PLACED_COMMANDS: Mapping[str, str] = {
    "objects": "objectset-export",
    "containers": "containerset-export",
    "eggs": "eggset-export",
    "npcs": "npcset-export",
    "schedules": "scheduleset-export",
    "monsters": "monsterset-export",
    "saves": "saveset-export",
    "flags": "flagset-export",
    "types": "typeset-export",
    "places": "placeset-export",
}
"""Subject -> the command that exports what is on a map, people, schedules and monsters, what
is in a save and the story flags, or kinds of things and places, in every game that has any."""


def _placed_module(game: Optional[GameMeta], subject: str) -> Optional[str]:
    """The module of *game* that lists what is of *subject*."""
    if game is None:
        return None
    if subject in game.placed_subjects:
        return game.placed
    if subject in game.people_subjects:
        return game.people
    if subject in game.story_subjects:
        return game.story
    return {"types": game.types, "places": game.places}.get(subject)


def has_placed(game_id: str, subject: str = "objects") -> bool:
    """Whether titan lists what is on *game_id*'s maps, its people, schedules or monsters,
    what is in its saves and its flags, or its kinds of things and its places: what is of that
    *subject* (:func:`list_placed`)."""
    return _placed_module(get_game(game_id), subject) is not None


def placed_command(game_id: str, subject: str = "objects") -> Optional[tuple[str, ...]]:
    """The command that exports what is on one of *game_id*'s maps, or its people, e.g.
    ``("u7", "containerset-export")``; ``None`` when it has none of that *subject*."""
    game = get_game(game_id)
    if game is None or not has_placed(game_id, subject):
        return None
    return (game.cli_group, PLACED_COMMANDS[subject])


def list_placed(
    flavor: Flavor,
    config: Optional[dict] = None,
    subject: Optional[str] = None,
    save: Optional[str] = None,
) -> list[PlacedSetInfo]:
    """What is on each of *flavor*'s maps, in the order of the maps, then its people,
    schedules and monsters, its saves and story flags, and its kinds of things and places;
    or only what is of one *subject*. Only whether the files are there is looked at.
    As a new game starts, or as it is in *save* (a :attr:`SaveInfo.slot`, or a save's path);
    of the saves themselves, then only that one. ``[]`` when the game lists none, or its files
    aren't there."""
    game = get_game(flavor.game_id)
    if game is None:
        return []
    wanted = (
        _placed_module(game, s)
        for s in (PLACED_COMMANDS if subject is None else [subject])
    )
    modules = list(dict.fromkeys(module for module in wanted if module))
    if not modules:
        return []
    loaded = _loaded_config(config)
    where = None
    if save:
        if not game.saves:
            raise UnsupportedError(f"titan reads no saves of {flavor.game_id}")
        where = resolve_save(flavor.game_id, save, flavor_config(flavor, loaded))
    lists = {
        game.placed: "list_placed",
        game.people: "list_people",
        game.story: "list_story",
        game.types: "list_types",
        game.places: "list_places",
    }
    found: list[PlacedSetInfo] = []
    for module in modules:
        provider = import_module(module)
        found += getattr(provider, lists[module])(flavor, loaded, where)
    if save:
        found = [
            replace(info, args={**info.args, "save": save})
            if "save" in info.args
            else info
            for info in found
        ]
    return [info for info in found if subject in (None, info.subject)]


# --- what is written and said ----------------------------------------------


@dataclass(frozen=True)
class TextSetInfo:
    """One set of numbered texts a flavor has: its books, its signs, the names of its objects,
    its conversations, its scripts (see :func:`list_texts`)."""

    key: str
    """The set's name in every game that has one (``"books"``, ``"objects"``, ``"people"``)."""
    title: str
    """What to call it: ``"Gravestones"``."""
    path: Path
    """The file it's in (the first, where there are several); a mod's own when it has one."""
    open: Callable[[], "TextSet"] = field(repr=False, compare=False)
    """Reads the set. May take seconds for the largest; raises ``TitanError`` or
    ``OSError`` when it can't be read."""
    subject: str = "books"
    """The subject the set belongs to (:data:`SUBJECTS`): ``"books"``, ``"text"``,
    ``"conversations"`` or ``"scripts"``."""
    noun: str = "text"
    """What one of them is called: ``"book"``, ``"sign"``, ``"name"``, ``"conversation"``."""
    args: Mapping[str, str] = field(default_factory=dict)
    """:func:`text_command` parameter name -> value that exports the whole set.
    ``""`` means leave that parameter out and don't offer it, as in
    :attr:`MapInfo.args`; put text numbers (:func:`titan.archives.format_entries`) in
    ``numbers`` to export only those."""
    notes: tuple[str, ...] = ()
    """Facts to show: the file it's from, the mod that changes it."""


TEXT_COMMANDS: Mapping[str, str] = {
    "books": "bookset-export",
    "text": "textset-export",
    "conversations": "talkset-export",
    "scripts": "scriptset-export",
}
"""Subject -> the command that exports a set of its texts, in every game that has any."""


def has_texts(game_id: str, subject: str = "books") -> bool:
    """Whether titan lists sets of *subject*'s texts for *game_id* (:func:`list_texts`)."""
    game = get_game(game_id)
    return bool(game and game.texts and subject in game.text_subjects)


def text_command(game_id: str, subject: str = "books") -> Optional[tuple[str, ...]]:
    """The command that exports texts of one of *game_id*'s sets, e.g.
    ``("u7", "bookset-export")``; ``None`` when it has none of that *subject*."""
    game = get_game(game_id)
    if game is None or not has_texts(game_id, subject):
        return None
    return (game.cli_group, TEXT_COMMANDS[subject])


def list_texts(
    flavor: Flavor, config: Optional[dict] = None, subject: Optional[str] = None
) -> list[TextSetInfo]:
    """The sets of texts *flavor* has, or those of one *subject*, the most useful first; a
    mod's own come before what is left of the game's (``"unchanged"``). Only whether their files
    are there is looked at, and in the scripts of an Ultima VII mod what kinds of books it has.
    ``[]`` when the game lists none, or its files aren't there."""
    game = get_game(flavor.game_id)
    if game is None or game.texts is None:
        return []
    found = import_module(game.texts).list_texts(flavor, _loaded_config(config))
    return [info for info in found if subject in (None, info.subject)]


# --- 3D models --------------------------------------------------------------


@dataclass(frozen=True)
class ModelSetInfo:
    """One set of numbered 3D models a flavor has: its things, its creatures, its ground
    pieces (see :func:`list_models`)."""

    key: str
    """The set's name for :attr:`args` (``"things"``, ``"creatures"``)."""
    title: str
    """What to call it: ``"People & creatures"``."""
    path: Path
    """The file it's in, or the folder of the archives it's from."""
    open: Callable[[], "ModelSet"] = field(repr=False, compare=False)
    """Reads the set's list. May take seconds for the largest; raises ``TitanError`` or
    ``OSError`` when it can't be read."""
    noun: str = "model"
    """What one of them is called."""
    args: Mapping[str, str] = field(default_factory=dict)
    """:func:`model_command` parameter name -> value that exports the whole set.
    ``""`` means leave that parameter out and don't offer it, as in
    :attr:`MapInfo.args`; put model numbers (:func:`titan.archives.format_entries`) in
    ``numbers`` to export only those."""
    notes: tuple[str, ...] = ()
    """Facts to show: the file it's from."""


MODEL_COMMAND = "modelset-export"
"""The command that exports a set of 3D models, in every game that has any."""


def has_models(game_id: str) -> bool:
    """Whether titan lists 3D models for *game_id* (:func:`list_models`)."""
    game = get_game(game_id)
    return bool(game and game.models)


def model_command(game_id: str) -> Optional[tuple[str, ...]]:
    """The command that exports one of *game_id*'s model sets, e.g.
    ``("u9", "modelset-export")``; ``None`` when the game has no 3D models."""
    game = get_game(game_id)
    return (game.cli_group, MODEL_COMMAND) if game and game.models else None


def list_models(flavor: Flavor, config: Optional[dict] = None) -> list[ModelSetInfo]:
    """The sets of 3D models *flavor* has, the most useful first; only whether their files
    are there is looked at. ``[]`` when the game has none, or its files aren't there."""
    game = get_game(flavor.game_id)
    if game is None or game.models is None:
        return []
    return import_module(game.models).list_models(flavor, _loaded_config(config))


# --- animations -------------------------------------------------------------


@dataclass(frozen=True)
class AnimationSetInfo:
    """One set of figures that move: a flavor's people and creatures, its things that move,
    its cutscenes (see :func:`list_animations`)."""

    key: str
    """The set's name for :attr:`args` (``"creatures"``, ``"cutscenes"``)."""
    title: str
    """What to call it: ``"People & creatures"``."""
    path: Path
    """The file it's in (the first, where there are several)."""
    open: Callable[[], "AnimationSet"] = field(repr=False, compare=False)
    """Reads who is in the set and what they do. May take seconds for the largest; raises
    ``TitanError`` or ``OSError`` when it can't be read."""
    noun: str = "figure"
    """What one of them is called: ``"creature"``, ``"cutscene"``."""
    solid: bool = False
    """Whether they are 3D models, which can be looked at from any side."""
    args: Mapping[str, str] = field(default_factory=dict)
    """:func:`animation_command` parameter name -> value that exports the whole set.
    ``""`` means leave that parameter out and don't offer it, as in
    :attr:`MapInfo.args`; put numbers of figures and moves
    (:func:`titan.archives.format_entries`) in ``numbers`` and ``moves`` to export only
    those."""
    notes: tuple[str, ...] = ()
    """Facts to show: the file it's from, where the speed comes from."""


ANIMATION_COMMAND = "animset-export"
"""The command that exports a set of animations, in every game that has any."""


def has_animations(game_id: str) -> bool:
    """Whether titan lists animations for *game_id* (:func:`list_animations`)."""
    game = get_game(game_id)
    return bool(game and game.animations)


def animation_command(game_id: str) -> Optional[tuple[str, ...]]:
    """The command that exports one of *game_id*'s animation sets, e.g.
    ``("uo", "animset-export")``; ``None`` when titan lists none."""
    game = get_game(game_id)
    return (game.cli_group, ANIMATION_COMMAND) if game and game.animations else None


def list_animations(
    flavor: Flavor, config: Optional[dict] = None
) -> list[AnimationSetInfo]:
    """The sets of animations *flavor* has, the most useful first; only whether their files
    are there is looked at. ``[]`` when titan lists none, or the files aren't there."""
    game = get_game(flavor.game_id)
    if game is None or game.animations is None:
        return []
    return import_module(game.animations).list_animations(
        flavor, _loaded_config(config)
    )


# --- config paths --------------------------------------------------------

PATH_KINDS = frozenset(
    {
        "install-file",  # a file the game install ships
        "install-dir",  # a folder of the game install (STATIC, runtime, a mod's patch)
        "save",  # one save: a save file, or U7's live gamedat folder
        "save-dir",  # the folder that holds the game's saves
        "working-dir",  # extracted intermediate data a command creates (U8 shapes/)
    }
)
"""What a ``[<section>.paths]`` key names; see :func:`path_kind`."""

_PATH_KIND_TABLES = {
    entry.config_section: (entry.install, entry.path_kinds)
    for entry in GAMES
    if entry.config_section and entry.install and entry.path_kinds
}
"""From :data:`GAMES`: config section -> (module, table). Each game keeps its table beside its
install rules; it is imported only when asked for."""


def path_kind(config_section: str, key: str) -> Optional[str]:
    """What the ``[<config_section>.paths]`` key *key* names, from :data:`PATH_KINDS`.

    U7 mod sections (``[u7bg.mods."<name>".paths]``) use their game's section.
    ``None`` means titan doesn't know the key: treat it as an install path.
    Only ``install-file`` and ``install-dir`` must exist for the game to work;
    a missing ``working-dir`` just hasn't been extracted yet.
    """
    entry = _PATH_KIND_TABLES.get(config_section)
    if entry is None:
        return None
    return getattr(import_module(entry[0]), entry[1]).get(key)
