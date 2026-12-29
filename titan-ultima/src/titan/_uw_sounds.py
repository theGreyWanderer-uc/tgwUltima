"""The sounds and music of both Ultima Underworld games, in the folder ``SOUND``: a
recording or a song in each file.

What the recordings say is in the scenes that play them. ``CUTS/CSnnn.N00`` is the script
of scene *nnn* (octal): 16-bit words, in which command 13 puts a string on the screen in a
colour and plays a recording. The strings are block 0xC00 + *nnn* of ``STRINGS.PAK``.
"""

from __future__ import annotations

__all__ = ["list_uw_sounds", "plain_line"]

import re
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, SoundSetInfo
from titan._sound_list import clip_set, song, sound_set, voc
from titan.audio import SoundSet
from titan.midi import read_ail_timbres
from titan.uw2.strings import GameStrings

SAY = 13
_FIRST_SCENE = 0xC00
_NO_RECORDING = 998

Names = Callable[[Path], Mapping[int, str]]
"""The sounds' names, from the game's folder."""


@dataclass(frozen=True)
class UwSoundSet:
    key: str
    title: str
    pattern: str
    """A regular expression for the files' names; its group is the number, octal in the
    songs' names or decimal."""
    subject: str = "sounds"
    noun: str = ""
    names: Names = lambda _root: {}


def plain_line(text: str) -> str:
    """A scene's line without its marks: the quotes around it, ``^`` around slanted words,
    and ``_`` for a space no line may end at."""
    text = text.strip().removeprefix("``").removesuffix("''")
    text = text.translate({ord("^"): None, ord("_"): " ", ord("`"): "'"})
    return " ".join(text.split())


def spoken_words(root: Path) -> dict[int, str]:
    """What the recordings say, by number."""
    strings = next(iter(files(child(root, "DATA"), "STRINGS.PAK")), None)
    if strings is None:
        return {}
    blocks = GameStrings.from_file(strings).blocks
    found: dict[int, list[str]] = {}
    for path in files(child(root, "CUTS"), "CS*.N00"):
        scene = re.fullmatch(r"cs([0-7]{3})", path.stem, re.IGNORECASE)
        texts = blocks.get(_FIRST_SCENE + int(scene[1], 8), ()) if scene else ()
        data = path.read_bytes()
        words = struct.unpack(f"<{len(data) // 2}h", data[: len(data) // 2 * 2])
        for at in range(len(words) - 3):
            command, colour, text, recording = words[at : at + 4]
            if (
                command == SAY
                and 240 <= colour <= 255
                and 0 <= text < len(texts)
                and 0 <= recording < _NO_RECORDING
            ):
                found.setdefault(recording, []).append(plain_line(texts[text]))
    return {number: " ".join(dict.fromkeys(said)) for number, said in found.items()}


def _open(paths: Mapping[int, Path], names: Names, root: Path) -> SoundSet:
    known = names(root)
    timbres = {}
    songs = any(path.suffix.upper() == ".XMI" for path in paths.values())
    for library in files(child(root, "SOUND"), "UW.MT") if songs else ():
        timbres = read_ail_timbres(library.read_bytes())
    return clip_set(
        {
            number: (
                song(
                    path.read_bytes(), known.get(number, ""), path.name, timbres=timbres
                )
                if songs
                else voc(path.read_bytes(), known.get(number, ""), path.name)
            )
            for number, path in paths.items()
        }
    )


def list_uw_sounds(
    flavor: Flavor, config: dict, sets: tuple[UwSoundSet, ...]
) -> list[SoundSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    root = install.root
    found = []
    for wanted in sets:
        paths: dict[int, Path] = {}
        for path in files(child(root, "SOUND")):
            match = re.fullmatch(wanted.pattern, path.name, re.IGNORECASE)
            if match:
                paths[int(match[1])] = path
        if paths:
            first: Optional[Path] = paths[min(paths)]
            assert first is not None
            found.append(
                sound_set(
                    wanted.key,
                    wanted.title,
                    first,
                    lambda paths=paths, names=wanted.names: _open(paths, names, root),  # type: ignore[misc]
                    f"And {len(paths) - 1} more files" if len(paths) > 1 else "",
                    subject=wanted.subject,
                    noun=wanted.noun,
                    mt32=wanted.subject == "music",
                )
            )
    return found
