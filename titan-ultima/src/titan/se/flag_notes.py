"""What Savage Empire's story flags mean where the game's program sets or checks them, not only
the conversations: for whoever looks at the flags of a save, or switches one.

The conversations show for themselves what they do with a flag. What the program does is from
the code of ``GAME.EXE`` (as rebuilt by the public project ``u6se-decompiled``), and what is said
then from ``TALK.LZC``. See ``reference/se/se_format_status.md``.
"""

from __future__ import annotations

__all__ = ["ABOUT_FLAGS", "KNOWN_FLAGS"]

from titan.u6.actor import NUM_ACTORS

_WAITS = 15
_ALLY = 7
_CHIEFS = {
    17: "Yolaru",
    19: "Barrab",
    27: "Haakur",
    29: "Barako",
    32: "Pindiro",
    34: "Jukari",
}
"""Whose tribes join when the talk with them says so. The program has a part in the others'."""
_DRUM = (
    "One of eleven flags that must all be on before the great drum calls the tribes. "
)
_MOVED = "Switching it moves nobody and changes nothing on the map."

_NOTES: dict[tuple[int, int], tuple[str, str]] = {
    (1, 0): (
        "Aiela is freed",
        "On once the door of Aiela's cage was opened and Darden came. While it's off, opening "
        f"the door starts that scene. {_MOVED}",
    ),
    (1, 1): (
        "the giant gem is in its stand",
        "On once the giant gem was put in the stand and the stone stairs to the underground "
        "city opened. While it's off, a gem put there starts that scene. Switching it doesn't "
        "open or close the stairs.",
    ),
    (1, 2): (
        "the generators are destroyed",
        "On once the control panel was broken. While it's on, the city shakes and its lamps "
        "give no light, and the trap door above it closes for good when the party leaves. "
        f"{_MOVED}",
    ),
    (1, 3): (
        "the tribes are called",
        "On once the great drum was played with all eleven tribes on the party's side. While "
        "it's on, eggs bring only one Myrmidex each.",
    ),
    (1, 6): (
        "the debug keys work",
        "Nothing in the game turns this on. While it's on, the game's own debug keys work: "
        "hold Alt and type a number on the numeric keypad, such as 222 to walk through "
        "walls.",
    ),
    (1, 7): ("", "On only while Darden's warriors appear at Aiela's cage."),
    (2, 5): (
        "is the Avatar's love",
        "The game's ending tells of Aiela if this is on, and otherwise of Tristia if hers is.",
    ),
    (3, 1): (
        "",
        "While it's on, the flash of the camera doesn't make Fabozz speak.",
    ),
    (4, 4): (
        "is free",
        "On once the door that kept Jimmy locked up was opened and Jimmy joined the party.",
    ),
    (11, 6): (
        "is whole again",
        "On once Yunapotli's head was put back on the statue.",
    ),
    (16, 7): (
        "the Kurak are allies",
        f"{_DRUM}On once Aiela is freed.",
    ),
    **{
        (chief, _ALLY): (f"the {tribe} are allies", _DRUM.strip())
        for chief, tribe in _CHIEFS.items()
    },
    (20, 7): (
        "the Disquiqui are allies",
        f"{_DRUM}On once the bell hangs on the neck of the tyrannosaurus near them.",
    ),
    (25, 3): (
        "",
        "On from the flash of the camera until Fabozz has spoken.",
    ),
    (25, 5): ("", "On once the flash of the camera made Fabozz speak."),
    (33, 0): (
        "met",
        "While it's off, the game begins with what Intanya says to the Avatar, and the "
        "calendar starts.",
    ),
    (40, 7): (
        "is king of the Nahuatla again",
        f"{_DRUM}On once the generators are destroyed. While it's on, no more Myrmidex "
        "come during conversations.",
    ),
    (48, 7): (
        "the Sakkhra are allies",
        f"{_DRUM}On once a boulder has crushed the tyrannosaurus they call Thunderer.",
    ),
    (49, 5): (
        "her husband is dead",
        "On once the generators are destroyed, which ends Huitlapacti too.",
    ),
    (51, 5): (
        "is the Avatar's love",
        "The game's ending tells of Tristia if this is on and Aiela's isn't.",
    ),
    (53, 5): ("Darden is dead", "On once Darden is killed."),
    (53, 7): (
        "Fabozz has spoken",
        f"{_DRUM}On once the flash of the camera made Fabozz speak. While it's off, the "
        "Uraguards that come attack everyone.",
    ),
}

KNOWN_FLAGS = {
    **{(person, _WAITS): "stays and waits" for person in range(NUM_ACTORS)},
    **{flag: name for flag, (name, _) in _NOTES.items() if name},
}
"""What to call a flag after whose it is, by the person and the number; those left out go by
their number. Who waits doesn't follow their schedule, until they join the party."""

ABOUT_FLAGS = {flag: about for flag, (_, about) in _NOTES.items()}
"""When the program turns a flag on, what it does then, and what switching it doesn't do."""
