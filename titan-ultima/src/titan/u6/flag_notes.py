"""What Ultima VI's story flags do in the game's program, not only in the conversations: for
whoever looks at the flags of a save, or switches one.

The program checks only two of the 2048 flags people have, both Lord British's, besides who has
met whom. That is from the code of ``GAME.EXE`` (as rebuilt by the public project
``u6-decompiled``), and what is said then from ``CONVERSE.A`` and ``.B``. See
``reference/u6/u6_format_status.md``.
"""

from __future__ import annotations

__all__ = ["ABOUT_FLAGS", "KNOWN_FLAGS", "KNOWS_ABOUT", "QUEST_ABOUT"]

_NOTES: dict[tuple[int, int], tuple[str, str]] = {
    (5, 5): (
        "the Orb of the Moons is explained",
        "On once Lord British has explained the Orb of the Moons. While it's off, the orb can't "
        "be used.",
    ),
    (5, 7): (
        "the castle key is given",
        "On once Lord British has made sure it's the Avatar and given the key to the castle. "
        "While it's off, guards who come to arrest the party let it go.",
    ),
    (202, 0): (
        "",
        "Does nothing: all guards share this conversation, and the game keeps for each of them "
        "whether they were met.",
    ),
}

KNOWN_FLAGS = {flag: name for flag, (name, _) in _NOTES.items() if name}
"""Flags known by more than whose they are, by the person and the number."""

ABOUT_FLAGS = {flag: about for flag, (_, about) in _NOTES.items()}
"""When a flag comes on and what the program does then."""

QUEST_ABOUT = (
    "On once the Shrine of Singularity has sent the Avatar to the Codex. While it's off, the "
    "way to the Codex is closed."
)
KNOWS_ABOUT = (
    "On once the Avatar has studied the Gargish vocabulary, a scroll; no conversation turns it "
    "on. While it's off, most gargoyles can't be understood, and signs in Gargish show no "
    "translation."
)
