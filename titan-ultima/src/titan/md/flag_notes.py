"""What Martian Dreams' story flags mean where the game's program sets or checks them, not only
the conversations: for whoever looks at the flags of a save, or switches one.

The conversations show for themselves what they do with a flag. What the program does is from
the code of ``GAME.EXE`` (as rebuilt by the public project ``u6md-decompiled``), and what is said
then from ``TALK.LZC``. See ``reference/md/md_format_status.md``.
"""

from __future__ import annotations

__all__ = ["ABOUT_FLAGS", "KNOWN_FLAGS"]

_DREAMERS = {
    80: "Lowell",
    81: "Melies",
    82: "Wells",
    83: "Earp",
    84: "Tiffany",
    85: "Lenin",
    86: "Carver",
    87: "Clemens",
}

_LENS_PANEL = (
    "The panel that aligns the ruby lenses goes by this flag, not by what is there. It "
)

_NOTES: dict[tuple[int, int], tuple[str, str]] = {
    (1, 6): (
        "the debug keys work",
        "Nothing in the game turns this on. While it's on, the game's own debug keys work: "
        "hold Alt and type a number on the numeric keypad, such as 251 to heal everyone.",
    ),
    (2, 2): (
        "",
        "On for a moment after a shock from the cable at the tower, when Spector speaks of "
        "rubber gloves.",
    ),
    (2, 4): (
        "",
        "On only while someone other than the Avatar refuses to mend the cable at the tower. "
        "While it's on, Spector talks of nothing else.",
    ),
    (2, 6): (
        "",
        "On from the look at the broken strap until the talk with Spector about the theft "
        "ends.",
    ),
    (5, 2): (
        "",
        "On only while Sherman speaks at the Dream Machine and leaves a party of five, to "
        "make room for Chsheket.",
    ),
    (5, 3): (
        "has signed the affidavit",
        "On once Sherman has signed. The affidavit shows the name only while this is on.",
    ),
    (5, 4): ("", "On only while Sherman speaks right after the lenses are aligned."),
    (6, 1): (
        "looks human",
        "On once Chsheket is coated with rubber. The portrait follows this flag, the figure "
        "on the map not right away. Raxachk leaves Rasputin's body at that moment and kills "
        "four; switching this doesn't do that.",
    ),
    (6, 2): (
        "",
        "On from using the sprayer with rubber that isn't dyed yet until Chsheket has said "
        "what is missing.",
    ),
    (6, 5): ("", "On only while Chsheket speaks right after the coat of rubber."),
    (16, 2): (
        "",
        "On from trying to open the capsule's hatch too early until Tesla is done with the "
        "questions.",
    ),
    (16, 4): (
        "the capsule may be opened",
        "On once Tesla's questions are answered. Only then can the hatch be pried open, and "
        "if the Avatar falls before that, the game ends.",
    ),
    (16, 5): (
        "the capsule is open",
        "On once the hatch is pried open: from then on all but Chsheket need oxium to "
        "breathe. Switching it doesn't move the hatch.",
    ),
    (18, 3): (
        "",
        "On only while Blood speaks of the thin air, right after the hatch is opened.",
    ),
    (18, 4): (
        "oxium was found",
        "On once someone has taken oxium from a bin.",
    ),
    (18, 5): (
        "",
        "On when the party wakes up after a defeat, until Blood has spoken.",
    ),
    (18, 6): (
        "has warned of the thin air",
        "On once the capsule's hatch is open and Blood has spoken of the air.",
    ),
    (25, 3): (
        "has signed the affidavit",
        "On once Duprey has signed. The affidavit shows the name only while this is on.",
    ),
    (26, 3): (
        "has signed the affidavit",
        "On once Yellin has signed. The affidavit shows the name only while this is on.",
    ),
    (32, 4): (
        "all eight dreamers are free",
        "On once the last of the eight dreamers is freed. The game looks for that only when "
        "it frees one, so switching their flags doesn't turn this on.",
    ),
    (33, 2): (
        "has awakened in the grown body",
        "On once Prektesh has awakened in the grown body, and died. The portrait follows "
        "this flag, and the Dream Machine moves nobody else into such a body.",
    ),
    (46, 7): (
        "the lens is in its holder",
        "On once the Tiffany lens is in its holder. "
        + _LENS_PANEL
        + "also needs the tracking motor's flag and the vine's.",
    ),
    (48, 7): (
        "a vine at the lenses is killed",
        "On once a vine is killed with the spray gun; any one counts. "
        + _LENS_PANEL
        + "also needs the lens's flag and the tracking motor's.",
    ),
    (57, 3): (
        "",
        "On if Edison has just repaired more than one control panel. It only changes what is "
        "said.",
    ),
    (57, 7): (
        "the tracking motor is in its holder",
        "On once the tracking motor is in its holder. "
        + _LENS_PANEL
        + "also needs the lens's flag and the vine's.",
    ),
    (58, 2): (
        "the iron ore has come",
        "The game turns this on when one asks Carnegie about iron, ore or mines while a rail "
        "car full of iron ore stands close by in the mine at Olympus.",
    ),
    (59, 1): (
        "Legrande or Nathaniel is dead",
        "On once Legrande or Nathaniel is killed. The game can't be saved after that, so no "
        "save has it on by itself.",
    ),
    (62, 5): (
        "has told of the dye",
        "On once Bernhardt has told how to dye the rubber. From then on a look at the sprayer "
        "tells if that is still to be done.",
    ),
    (64, 3): (
        "",
        "On only while Rasputin speaks after an attack, before hurling the Avatar away.",
    ),
    (65, 2): (
        "the cannon has broken the door",
        "On once the cannon has blown the door open. Switching it doesn't open the door.",
    ),
    (70, 0): (
        "",
        "On once Rasputin has told the name. The Dream Machines that lead to Raxachk work "
        "only after that.",
    ),
    (70, 3): (
        "Raxachk is dead",
        "On once Raxachk is shot. The Dream Machines stop working, the ground shakes, and "
        "after a defeat the party wakes up in the mine at Olympus. Switching it doesn't bring "
        "the phlogistonite.",
    ),
    (80, 6): (
        "",
        "On only while Lowell answers the message sent with the mirror, which ends the dream.",
    ),
    (81, 6): (
        "",
        "On only while Melies speaks once the rusted hatch is oiled, which ends the dream.",
    ),
    (82, 1): (
        "the monsters are gone",
        "On once the last of the monsters in Wells' dream is dead. The next talk with Wells "
        "ends the dream then.",
    ),
    (84, 1): (
        "",
        "On only while Tiffany speaks, once the minotaur is out of the shop.",
    ),
    (84, 3): (
        "",
        "On once the Avatar has left the dream without freeing Tiffany.",
    ),
    (84, 4): (
        "",
        "On once the Avatar has left the dream twice without freeing Tiffany.",
    ),
    (84, 6): (
        "all the glass is broken",
        "On once all the glass in the shop is broken: Tiffany can't be freed then. Entering "
        "the dream again turns it off.",
    ),
    (85, 2): (
        "the gem is still there",
        "On if the gem is still in the village, or with the Avatar. The game looks anew each "
        "time one tells Lenin that the money is shared out.",
    ),
    (85, 3): (
        "the money is shared out",
        "On if the rubles lie in 25 piles of ten, or are all gone. The game counts anew each "
        "time one tells Lenin that it's done.",
    ),
    (85, 4): (
        "the money is gone",
        "On if there are no rubles left at all. The game counts anew each time one tells "
        "Lenin that the money is shared out.",
    ),
    (86, 3): ("", "On only while Carver speaks right after coming out of the pod."),
    (87, 6): (
        "",
        "On only while Clemens speaks once the manuscript is in the mailbox, which ends the "
        "dream.",
    ),
    (91, 4): (
        "is dead",
        "On while Clanton is dead. With the next bid Clanton springs back to life, and it "
        "goes off.",
    ),
    (96, 2): (
        "",
        "It never comes on in the game, it seems by mistake: work on a broken Dream Machine "
        "should turn it on, but waits for another flag that nothing sets.",
    ),
    (96, 3): (
        "",
        "On once someone has used a Dream Machine that leads to the dreams of Wells, Tiffany, "
        "Lenin and Carver.",
    ),
    (96, 4): (
        "four dreamers are free",
        "On once Wells, Tiffany, Lenin and Carver are all free. The game looks for that only "
        "when it frees someone, so switching their flags doesn't turn this on.",
    ),
    (97, 3): (
        "a Martian body is grown",
        "On once a pod is opened and a Martian body falls out.",
    ),
    (97, 4): (
        "agrees to try the grown body",
        "On once Prektesh has agreed to try the grown body. The Dream Machine moves someone "
        "into it only while this is on.",
    ),
    (102, 1): ("", "On only while Raxachk speaks after a fight is won."),
    (102, 3): (
        "the first fight is won",
        "On once the first of Raxachk's fights is won, the one against the jumping beans.",
    ),
    (102, 4): (
        "the second fight is won",
        "On once the second of Raxachk's fights is won, the one against the ammonoids.",
    ),
    (102, 5): (
        "the third fight is won",
        "On once the third of Raxachk's fights is won, the one against the giant maw.",
    ),
    (102, 7): ("", "On only while Raxachk mocks the Avatar after a defeat."),
    (103, 2): (
        "is unmasked",
        "On once Shartek is unmasked. Until then the game shows Spector's portrait.",
    ),
    (104, 2): (
        "has killed Dibbs",
        "On once Tarpch has killed Dibbs. It goes off when one comes to Tarpch anew.",
    ),
    (104, 3): (
        "has killed Nellie Bly",
        "On once Tarpch has killed Nellie Bly. It goes off when one comes to Tarpch anew.",
    ),
    (104, 4): (
        "has killed Sherman",
        "On once Tarpch has killed Sherman. It goes off when one comes to Tarpch anew.",
    ),
    (104, 5): ("", "On only while Tarpch speaks after being struck."),
    (104, 6): (
        "is healed",
        "On once the Avatar has used the healing elixir on Tarpch.",
    ),
    (106, 2): (
        "the gate was used",
        "On once the Avatar has gone through the gate that Astaroth opens.",
    ),
    (107, 2): (
        "the gate was used",
        "On once the Avatar has gone through the gate that Faulinei opens.",
    ),
    (107, 3): (
        "a Spector was struck",
        "On once the Avatar has struck one of the two Spectors, until the next talk with "
        "Faulinei ends.",
    ),
    (108, 2): (
        "the gate was used",
        "On once the Avatar has gone through the gate that Nosfentor opens.",
    ),
    (113, 3): (
        "only a small pile of coal burns",
        'While this and "the power is on" are both on, the coal soon runs out: the conveyor '
        "belt stops, and both are off again.",
    ),
    (114, 2): (
        "the conveyor belt is mended",
        "On once the belt is mended: then the Stoker keeps the power on for good. Switching "
        "this on doesn't put the belt on its rollers.",
    ),
    (115, 2): (
        "the power is on",
        "On while the power plant runs. When a save is loaded, lamps, doors, furnaces and "
        "steam underground follow this flag; the cables at the tower don't.",
    ),
    (115, 3): (
        "",
        "Nothing in the game turns this on. Hearst and Nathaniel go by it when asked about "
        "the power, so they never notice that it's on.",
    ),
    (115, 4): (
        "the street lights are on",
        "On once the cable at the tower is mended, so the power gets to the street lights, "
        'transport tubes, drawbridges and doors. It comes after "the power is on".',
    ),
    (116, 2): (
        "the radium is in",
        "On once the radium is in the Dream Machine. The machine itself looks for the "
        "radium, not at this flag.",
    ),
    (116, 3): (
        "the panel is in",
        "On once the Dream Machine's panel is in its cabinet. The machine itself looks for "
        "the panel, not at this flag.",
    ),
    (116, 4): (
        "the headgear is on",
        "On once the headgear is on the Dream Machine. The machine itself looks for the "
        "headgear, not at this flag.",
    ),
    (117, 3): (
        "has radium",
        "On once the Cutter was given radium. Switching it doesn't change how the Cutter "
        "looks on the map.",
    ),
    (118, 5): (
        "the cistern is full",
        "On once the ruby lenses are aligned. The canals have water only while this and "
        "\"the canals' valves are open\" are both on. Switching it doesn't melt the ice in "
        "front of the ice cave.",
    ),
    (118, 6): (
        "the canals' valves are open",
        'The canals have water only while this and "the cistern is full" are both on. The '
        "phlogistonite is stolen when the valves open; switching this doesn't leave the "
        "broken strap that Roosevelt needs.",
    ),
    (118, 7): (
        "the canals have water",
        "Some people go by this one to tell if the canals have water; the water itself "
        "doesn't. In the game it comes on with \"the canals' valves are open\"; in a save, "
        "switch both.",
    ),
    **{
        (person, 7): (
            "is free of the dream",
            f"On once {name} is free of the dream. Switching it moves nobody and leaves the "
            "way into the dream open.",
        )
        for person, name in _DREAMERS.items()
    },
}

KNOWN_FLAGS = {flag: name for flag, (name, _) in _NOTES.items() if name}
"""What to call a flag after whose it is, by the person and the number; those left out go by
their number."""

ABOUT_FLAGS = {flag: about for flag, (_, about) in _NOTES.items()}
"""When the program turns a flag on, what it does then, and what switching it doesn't do."""
