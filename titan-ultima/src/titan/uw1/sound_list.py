"""The sounds and music an Ultima Underworld I install has (``titan._meta.list_sounds``
provider). All its recordings are speech; its effects are played on the music device."""

from __future__ import annotations

__all__ = ["list_sounds"]

from titan._meta import Flavor, SoundSetInfo
from titan._uw_sounds import UwSoundSet, list_uw_sounds, spoken_words

_SETS = (
    UwSoundSet("speech", "Speech", r"(\d+)\.voc", noun="recording", names=spoken_words),
    UwSoundSet("music", "Music", r"uw(\d+)\.xmi", "music"),
    UwSoundSet("music-adlib", "Music for AdLib", r"aw(\d+)\.xmi", "music"),
)


def list_sounds(flavor: Flavor, config: dict) -> list[SoundSetInfo]:
    return list_uw_sounds(flavor, config, _SETS)
