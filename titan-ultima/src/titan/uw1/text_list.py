"""What is written in an Ultima Underworld install (``titan._meta.list_texts`` provider)."""

from __future__ import annotations

__all__ = ["list_texts"]

from titan._meta import Flavor, TextSetInfo
from titan._uw_texts import uw_texts

_QUESTS = {
    0: "Murgo is free",
    1: "talked with Hagbard",
    2: "met Doctor Owl",
    3: "may speak to King Ketchaval",
    4: "the gazer is dead",
    5: "the talismans are to go into the lava",
    6: "a friend of the lizardmen",
    8: "Bronus' book for Morlock",
    9: "to find Gurstang",
    10: "where Zak is, for Delanrey",
    11: "Rodrick is dead",
    32: "how far one is with the Knights of the Crux",
}
"""As the Underworld Adventures project's ``uw-formats.txt`` has them."""


def list_texts(flavor: Flavor, config: dict) -> list[TextSetInfo]:
    return uw_texts(flavor, config, quests=_QUESTS)
