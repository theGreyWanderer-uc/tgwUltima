"""What is written in an Ultima Underworld II install (``titan._meta.list_texts`` provider)."""

from __future__ import annotations

__all__ = ["list_texts"]

from titan._meta import Flavor, TextSetInfo
from titan._uw_texts import uw_texts

_QUESTS = {
    109: "Lord British spoke of the gem",
    110: "Mors Gotha is in the castle",
    112: "one started a fight in the castle",
    130: "the worlds one can go to",
}
"""As the Underworld Adventures project's ``uw-formats.txt`` has them."""


def list_texts(flavor: Flavor, config: dict) -> list[TextSetInfo]:
    return uw_texts(flavor, config, quests=_QUESTS)
