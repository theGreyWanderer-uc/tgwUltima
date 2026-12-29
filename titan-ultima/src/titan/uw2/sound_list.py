"""The sounds and music an Underworld II install has (``titan._meta.list_sounds``
provider)."""

from __future__ import annotations

__all__ = ["list_sounds"]

from pathlib import Path

from titan._archive_list import child, files
from titan._meta import Flavor, SoundSetInfo
from titan._uw_sounds import UwSoundSet, list_uw_sounds, spoken_words
from titan.midi import read_ail_timbres

_EFFECT_SIZE = 8
_EFFECT_BANK = 1


def effect_names(root: Path) -> dict[int, str]:
    """The effects by the sound an MT-32 makes them with. ``SOUNDS.DAT`` is a count, then
    eight bytes for each effect, the first the number of that sound in ``UW.MT``."""
    folder = child(root, "SOUND")
    for table in files(folder, "SOUNDS.DAT"):
        for library in files(folder, "UW.MT"):
            data = table.read_bytes()
            names = read_ail_timbres(library.read_bytes())
            return {
                number: names.get((_EFFECT_BANK, data[1 + number * _EFFECT_SIZE]), "")
                for number in range((len(data) - 1) // _EFFECT_SIZE)
            }
    return {}


_SETS = (
    UwSoundSet(
        "speech", "Speech", r"bsp(\d+)\.voc", noun="recording", names=spoken_words
    ),
    UwSoundSet("introduction", "Speech, more", r"uw(\d+)\.voc", noun="recording"),
    UwSoundSet("effects", "Sound effects", r"sp(\d+)\.voc", names=effect_names),
    UwSoundSet("music", "Music", r"uwr(\d+)\.xmi", "music"),
    UwSoundSet("music-adlib", "Music for AdLib", r"uwa(\d+)\.xmi", "music"),
)


def list_sounds(flavor: Flavor, config: dict) -> list[SoundSetInfo]:
    return list_uw_sounds(flavor, config, _SETS)
