"""The archives an Ultima VII flavor has (``titan._meta.list_archives`` provider).

The Flex files of a mod, then the game's own, then Exult's for an Exult flavor. The
fixed objects (``U7IFIX``, one file per superchunk) come last: there are over a hundred.
"""

from __future__ import annotations

__all__ = ["list_archives"]

import re
from pathlib import Path
from typing import Optional

from titan._archive_list import files, install_of, listed
from titan._meta import ArchiveInfo, Flavor, flavor_config, list_mods

_ABOUT = {
    "SHAPES.VGA": "Sprites and ground tiles",
    "FACES.VGA": "Portraits",
    "GUMPS.VGA": "Windows and panels",
    "SPRITES.VGA": "Effects",
    "PAPERDOL.VGA": "Paper dolls",
    "MINIMAPS.VGA": "Minimaps",
    "FONTS.VGA": "Fonts",
    "POINTERS.SHP": "Mouse pointers",
    "PALETTES.FLX": "Palettes",
    "INTROPAL.DAT": "Palettes of the introduction",
    "XFORM.TBL": "Translucency tables",
    "TEXT.FLX": "Names and messages",
    "MAINSHP.FLX": "Menu pictures",
    "ENDSHAPE.FLX": "Introduction pictures",
    "INITGAME.DAT": "Files of a new game",
    "MT32MUS.DAT": "Music (MT-32)",
    "ADLIBMUS.DAT": "Music (AdLib)",
    "INTRORDM.DAT": "Introduction music (MT-32)",
    "INTROADM.DAT": "Introduction music (AdLib)",
    "MT32SFX.DAT": "Sound effects (MT-32)",
    "ADLIBSFX.DAT": "Sound effects (AdLib)",
    "U7INTRO.TIM": "Music instruments",
    "U7VOICE.FLX": "Music instruments",
    "MAINMENU.TIM": "Music instruments",
    "U7STRAX.DRV": "Music drivers",
    "MAINMENU.DRV": "Music drivers",
    "SNDDRVRS.DAT": "Sound drivers",
    "U7SPEECH.SPC": "Speech",
    "SISPEECH.SPC": "Speech",
}
_FIXED = re.compile(r"u7ifix([0-9a-f]{2})", re.IGNORECASE)


def _about(path: Path) -> str:
    fixed = _FIXED.fullmatch(path.name)
    if fixed:
        return f"Fixed objects, superchunk {fixed[1].upper()}"
    return _ABOUT.get(path.name.upper(), "")


def _folder(
    folder: Optional[Path], root: Path, note: str = ""
) -> tuple[list[ArchiveInfo], list[ArchiveInfo]]:
    """The Flex files in *folder* and its ``mapNN`` folders: the fixed objects apart."""
    if folder is None or not folder.is_dir():
        return [], []
    maps = sorted(
        path
        for path in folder.iterdir()
        if re.fullmatch(r"map[0-9a-f]{2}", path.name, re.IGNORECASE) and path.is_dir()
    )
    paths = [path for place in (folder, *maps) for path in files(place)]
    found = [
        info
        for info in listed(
            paths,
            root,
            _about,
            title=lambda path: path.relative_to(folder).as_posix(),
            notes=(note,) if note else (),
        )
        if info.format == "flex"
    ]
    fixed = [info for info in found if _FIXED.fullmatch(info.path.name)]
    return [info for info in found if info not in fixed], fixed


def list_archives(flavor: Flavor, config: dict) -> list[ArchiveInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    static = install.resources.get("static")
    layers = [(static, "")]
    exult = flavor.engine == "exult" or flavor.kind in ("mod", "exult-game")
    if exult:
        layers.insert(0, (install.root / "patch", "In the game's patch folder"))
    if flavor.kind in ("mod", "exult-game"):
        key = flavor.args.get("mod", "")
        mod = next((m for m in list_mods(flavor.game_id, config) if m.key == key), None)
        if mod is not None:
            # An Exult game has its own STATIC instead of the game's.
            layers[-1] = (mod.paths.get("static", static), "")
            layers.insert(0, (mod.paths.get("patch"), f"From {flavor.title}"))
    found: list[ArchiveInfo] = []
    fixed: list[ArchiveInfo] = []
    for folder, note in layers:
        some, chunks = _folder(folder, install.root, note)
        found += some
        fixed += chunks
    if exult:
        section = flavor_config(flavor, config).get("exult", {}).get("paths", {})
        name = "bg_flx" if flavor.game_id == "u7bg" else "si_flx"
        own = Path(str(section[name])) if section.get(name) else None
        if own is not None and own.is_file():
            found += listed([own], install.root, notes=("Exult's own data",))
    found.sort(
        key=lambda info: info.slots == 0
    )  # an empty patch file isn't what to open first
    return [*found, *fixed]
