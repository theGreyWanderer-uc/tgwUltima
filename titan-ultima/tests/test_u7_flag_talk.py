"""What people in Ultima VII say with a story flag off and on (titan.u7.flag_talk), and how a
game's list of flags has it (titan.u7.story_list)."""

from __future__ import annotations

import json
import re
import struct
from dataclasses import replace
from pathlib import Path

import pytest

from tests.script_fixtures import u7_function
from tests.test_palette_list import workspace as workspace
from tests.test_placed import _run, _u7_start
from tests.test_story import _game
from tests.test_u7_npc_browser import npc_bytes
from titan import _meta
from titan.placed import Reaction, Said
from titan.texts import Line, Text
from titan.u7.flag_talk import flag_reactions, job_of
from titan.u7.flag_uses import FlagName
from titan.u7.save import U7Save
from titan.u7.story_list import _flag_title


def _talk(*parts: str) -> Text:
    """A conversation as titan writes it, from the text of its parts."""
    pages = []
    for part in parts:
        lines = []
        for row in part.strip("\n").split("\n"):
            said = row.lstrip()
            depth = (len(row) - len(said)) // 4
            to = re.search(r" ->(\d+)", said)
            said = said.replace(to[0], "") if to else said
            if said.startswith("> "):
                lines.append(Line(said[2:], "asked", depth))
            elif said.startswith("[answers: "):
                lines.append(Line(said[10:-1], "offers", depth))
            elif said.startswith(("[if", "[otherwise", "[when", "[for each")):
                lines.append(Line(said[1:-1], "when", depth))
            elif said.startswith("["):
                lines.append(Line(said[1:-1], "does", depth, to=to and int(to[1])))
            else:
                who, mark, rest = said.partition(": ")
                named = mark and who.isalpha()
                lines.append(
                    Line(rest if named else said, "said", depth, who if named else "")
                )
        pages.append(tuple(lines))
    return Text(tuple(pages))


def _found(*parts: str) -> list[tuple[int, Reaction]]:
    return flag_reactions("Ann", 9, _talk(*parts), lambda n: f"F{n}", (3, 0))


def _short(*parts: str) -> list[tuple]:
    """Each reaction: the flag, what is asked and has to be so, and both sides."""

    def side(said: Said) -> str:
        topics = f"[{', '.join(said.topics)}]" if said.topics else ""
        does = f"({said.does})" if said.does else ""
        return " ".join(filter(None, [said.says, does, topics]))

    return [
        (flag, one.asked, one.when, side(one.off), side(one.on))
        for flag, one in _found(*parts)
    ]


# -- one conversation ------------------------------------------------------------------------


def test_a_greeting() -> None:
    talk = """
[when one talks with them]
    [answers: name, job, bye]
    [if flag 5 (met ann) is off]
        You see a baker.
        "Welcome!"
        [turns on flag 5 (met ann)]
    [otherwise]
        "Thou again."
"""
    assert _found(talk) == [
        (
            5,
            Reaction(
                "Ann", 9, Said('You see a baker. "Welcome!"'), Said('"Thou again."'),
                portrait=(3, 0),
            ),
        )
    ]  # fmt: skip


def test_topics_and_what_is_asked() -> None:
    assert _short("""
[if flag 5 is on]
    [answers: murder, #3, footprints]
> murder
    [if flag 6 (saw it) is off]
        "Horrible!"
    [otherwise]
        "I told thee."
        [answers: Inamo]
""") == [
        (5, "", "", "", "[murder, footprints]"),
        (6, "murder", "", '"Horrible!"', '"I told thee." [Inamo]'),
    ]


def test_who_ends_the_conversation() -> None:
    """What isn't said otherwise is how the conversation goes on."""
    assert _short("""
[if flag 5 is off]
    "Look first!"
    [the conversation ends]
[otherwise]
    > name
        "Ann."
[if flag 6 is on]
    [the conversation ends]
""") == [
        (5, "", "", '"Look first!" (the conversation ends)', "(answers your questions)"),
        (6, "", "", "(the conversation goes on)", "(the conversation ends)"),
    ]  # fmt: skip


def test_other_flags_that_matter() -> None:
    """The shortest list of what else has to be so for the flag alone to make a difference."""
    both = """
[if flag 5 is on and flag 6 is off]
    "A"
[otherwise]
    "B"
"""
    assert _short(both) == [
        (5, "", "F6 is off", '"B"', '"A"'),
        (6, "", "F5 is on", '"A"', '"B"'),
    ]
    either = """
[if flag 5 is on or flag 6 is on]
    "A"
"""
    assert _short(either) == [(5, "", "F6 is off", "", '"A"'), (6, "", "F5 is off", "", '"A"')]  # fmt: skip
    # What is under a condition needs it too, and one that rules out the flag's other side
    # leaves nothing to compare.
    within = """
[if flag 7 is on]
    [if flag 5 is off]
        "A"
[otherwise]
    [if flag 7 is off]
        "never compared"
"""
    assert _short(within) == [
        (7, "", "F5 is off", '"never compared"', '"A"'),
        (5, "", "F7 is on", '"A"', ""),
    ]  # fmt: skip


def test_one_after_another() -> None:
    """Each way through "if, otherwise if, otherwise" that the flag decides."""
    assert _short("""
[if flag 5 is on]
    "A"
[otherwise, if flag 6 is on]
    "B"
[otherwise]
    "C"
""") == [
        (5, "", "F6 is on", '"B"', '"A"'),
        (5, "", "F6 is off", '"C"', '"A"'),
        (6, "", "F5 is off", '"C"', '"B"'),
    ]


def test_a_flag_that_makes_no_difference() -> None:
    assert (
        _short("""
[if flag 5 is on]
    [turns on flag 6]
[if flag 5 is on or flag 5 is off]
    "Always."
[if flag 7 is off]
    "Same."
[otherwise]
    "Same."
""")
        == []
    )


def test_other_things_that_matter() -> None:
    """They're said in words, also when they mustn't be so; what only the script knows isn't."""
    talk = """
[if {} and flag 5 is on]
    "A"
"""
    for asks, said in (
        ("the party has 1 key", "the party has 1 key"),
        ("(Iolo is near or flag 6 is on)", "F6 is on"),
        ("#3 is 0", "something else is so"),
        ("this one is a door and flag 6 is off", "F6 is off and something else is so"),
        ("the region the player is in is 22", "something else is so"),
        ("how many The Lamp the party has is not 0", "the party has at least 1 Lamp"),
        ("how many The Lamp the party has is 2", "the party has 2 Lamp"),
        ("a nearby gem is 0", "no gem is near"),
        ("how many there are of the party > 1", "the party has more than 1"),
        (
            "the hours since time 3 was noted < 4",
            "fewer than 4 hours have passed since",
        ),
        ("the hour >= 6", "it is 6:00 or later"),
        ("what Ann_Lee does is sew", "Ann Lee's activity is sew"),
    ):
        assert [one[2] for one in _short(talk.format(asks)) if one[0] == 5] == [said]
    denied = """
[if {}]
    "A"
[otherwise, if flag 5 is on]
    "B"
"""
    for asks, said in (
        ("the party has 1 key", "the party has no key"),
        ("the party doesn't have 1 key", "the party has 1 key"),
        ("the party doesn't have 3 keys", "the party has 3 keys"),
        ("there is no room", "there is room"),
        ("Ann_Lee wears a ring", "Ann Lee doesn't wear a ring"),
        ("what Ann does is not wait", "Ann's activity is wait"),
        ("what Ann does is wait", "Ann's activity isn't wait"),
        ("the time < 3:00", "it is 3:00 or later"),
        ("the time > 3:00 to 6:00", "it is before 6:00"),
        ("it rains", "it isn't so that it rains"),
    ):
        assert [one[2] for one in _short(denied.format(asks))] == [said]


def test_topics_with_a_condition_of_their_own() -> None:
    assert _short("""
[if flag 5 is on]
    [answers: gem]
    [if flag 6 is off]
        [answers: mirror, gem]
    [if the answer is yes]
        [answers: leave]
[otherwise]
    [answers: name]
""") == [
        (5, "", "", "[name]", "[gem]"),
        (5, "", "F6 is off", "", "[mirror]"),
        (6, "", "F5 is on", "[mirror]", ""),
    ]


def test_deeper_conditions_count_on_both_sides() -> None:
    """What the other side offers as well, only further in, is no difference; and each thing that
    is offered only there is told, whatever it takes."""
    assert _short("""
[if flag 1 is on]
    [if flag 2 is off]
        [answers: mirror]
    [otherwise, if flag 3 is off]
        [answers: gem]
    [otherwise]
        [answers: blade]
[otherwise, if flag 2 is on and flag 3 is on]
    [answers: blade]
""")[:2] == [
        (1, "", "F2 is off", "", "[mirror]"),
        (1, "", "F2 is on and F3 is off", "", "[gem]"),
    ]


def test_one_of_a_few_things_that_have_to_be_so() -> None:
    assert _short("""
[if flag 2 is on or flag 3 is on]
    [if flag 1 is on]
        "Aye."
[if flag 4 is on and flag 5 is on]
    "Nay."
[otherwise]
    [if flag 6 is on]
        "Perhaps."
""") == [
        (2, "", "F3 is off and F1 is on", "", '"Aye."'),
        (3, "", "F2 is off and F1 is on", "", '"Aye."'),
        (1, "", "either F2 is on or F3 is on", "", '"Aye."'),
        (4, "", "F5 is on and F6 is on", '"Perhaps."', '"Nay."'),
        (5, "", "F4 is on and F6 is on", '"Perhaps."', '"Nay."'),
        (6, "", "either F4 is off or F5 is off", "", '"Perhaps."'),
    ]


def test_the_same_words_under_another_condition() -> None:
    """They make no difference where that one is so too."""
    assert _short("""
[if flag 1 is on]
    "They left."
[if flag 2 is on]
    "They left."
[answers: name]
[if flag 3 is on]
    [answers: name, job]
""") == [
        (1, "", "F2 is off", "", '"They left."'),
        (2, "", "F1 is off", "", '"They left."'),
        (3, "", "", "", "[job]"),
    ]


def test_what_only_the_script_could_say() -> None:
    assert _short("""
[if flag 1 is on]
    "[value 1]! Shall I have thy [number a random number from 1 to how many there are of ("blood", "head") of ("blood", "head")]?"
[if flag 2 is on]
    "0"
""") == [(1, "", "", "", '"\N{HORIZONTAL ELLIPSIS}! Shall I have thy blood?"')]


def test_what_is_said_first() -> None:
    """Also when that is under a condition, somebody else says it, or it's elsewhere."""
    assert _short("""
[if flag 5 is on]
    [if the player is a woman]
        "Milady #4!"
    [otherwise]
        "Milord!"
    [the party gets 1 key]
[if flag 6 is on]
    Iolo: "Go on."
    > yes
        "Fine."
[if flag 7 is on]
    [goes on at the end ->6]
""") == [
        (5, "", "the player is a woman", "", '"Milady …!" (the party gets 1 key)'),
        (6, "", "", "", 'Iolo: "Go on." (answers your questions)'),
        (7, "", "F6 is off", "", 'Iolo: "Go on."'),
    ]


def test_what_only_the_script_knows_is_left_out() -> None:
    """Who a face without a name is, and what is done to things nobody sees."""
    assert _short("""
[if flag 5 is on]
    portrait 286: "Go away." portrait 286: He sighs.
    [this one starts to patrol]
    [the player isn't unable to move any more]
    [Ann_Lee starts to combat]
    [the frame of a door = 3]
""") == [(5, "", "", "", '"Go away." He sighs. (Ann Lee starts to fight)')]


def test_long_speeches_are_cut() -> None:
    (found,) = _found('\n[if flag 5 is on]\n    "' + "word " * 200 + '"')
    assert found[1].on.says.endswith("word…") and len(found[1].on.says) <= 401


def test_each_part_and_nobody_twice() -> None:
    """The parts of a conversation count too; the same in two places is there once."""
    part = '\n[if flag 5 is on]\n    "A"'
    assert len(_found(part, part)) == 1


def test_a_condition_with_too_much_in_it() -> None:
    asks = " or ".join(f"flag {n} is on" for n in range(20))
    assert _short(f'\n[if {asks}]\n    "A"') == []


def test_what_somebody_does_for_a_living() -> None:
    talk = '\n[when one talks with them]\n    > name\n        "Ann."\n    > job\n        "I bake."'
    assert job_of(_talk("\n[the player waits]", talk)) == '"I bake."'
    assert job_of(_talk('\n> name\n    "Ann."')) == ""
    assert (
        job_of(_talk('\n> job\n    "I bake.\n    [the player waits]\n    Bread."'))
        == '"I bake."'
    )


# -- the game's flags ------------------------------------------------------------------------

IOLO = """
    pushf 5
    not
    jne again
    addsi "Well met."
    say
    push_true
    popf 5
    jmp asked
again:
    addsi "Thou again."
    say
asked:
    pushs "job"
    cmps 1 done
    addsi "I sing."
    say
done:
    ret
"""
"""Says something else when flag 5 is on, and turns it on. Asked for his job, he sings."""


@pytest.fixture
def story(workspace: Path, monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    """The Black Gate with Iolo, and a save to change."""
    config_path, config, flavor, save = _game("u7bg", workspace, monkeypatch)
    static = workspace / "game" / "STATIC"
    (static / "USECODE").write_bytes(u7_function(0x400, IOLO))
    people = struct.pack("<HH", 1, 0) + npc_bytes("Iolo")
    (static / "INITGAME.DAT").write_bytes(
        _u7_start(**{"npc.dat": people, "flaginit": bytes(10)})
    )
    return config_path, config, flavor, save


def test_whose_a_flag_is_and_what_it_changes(story) -> None:  # type: ignore[no-untyped-def]
    _, config, flavor, save = story
    (info,) = _meta.list_placed(flavor, config, "flags", str(save))
    placed = info.open()
    (thing,) = placed.read(5)
    assert (thing.details["town"], thing.details["person"]) == ("Everywhere", "Iolo")
    assert list(thing.details)[-1] == "about" and thing.portrait is None
    assert placed.towns[0] == "Trinsic" and info.portraits == "portraits"
    assert placed.talk is not None
    talk = placed.talk()
    (reaction,) = talk.reactions[5]
    assert (reaction.who, reaction.talk) == ("Iolo", 0x400)
    assert (reaction.off.says, reaction.on.says) == ("Well met.", "Thou again.")
    assert talk.jobs == {"Iolo": "I sing."}


def test_a_game_with_a_story_of_its_own(story) -> None:  # type: ignore[no-untyped-def]
    """What titan knows of The Black Gate's flags says nothing about another game's."""
    _, config, flavor, save = story
    own = replace(flavor, kind="exult-game")
    placed = _meta.list_placed(own, config, "flags", str(save))[0].open()
    assert placed.towns == () and "town" not in placed.read(5)[0].details
    assert placed.read(5)[0].details["person"] == "Iolo"


def test_writing_from_a_list_of_flags(story, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    _, config, flavor, save = story
    assert _meta.list_placed(flavor, config, "flags")[0].writer is None  # a new game's
    mine = tmp_path / "exult03bg.sav"
    before = save.read_bytes()
    mine.write_bytes(before)
    writer = _meta.list_placed(flavor, config, "flags", str(mine))[0].writer
    assert writer is not None and writer.save == mine and writer.caution == ""
    assert writer.title() == U7Save.from_bytes(before).title.strip()
    assert writer.next_path() == tmp_path / "exult00bg.sav"
    made = writer.write({5: False, 6: True}, "Two flags")
    assert made == tmp_path / "exult00bg.sav" and mine.read_bytes() == before
    again = _meta.list_placed(flavor, config, "flags", str(made))[0]
    values = {entry.index: entry.value for entry in again.open().entries}
    assert values == {5: 0, 6: 1, 9: 1}
    assert again.writer is not None and again.writer.title() == "Two flags"
    assert again.writer.next_path().name == "exult01bg.sav"
    with pytest.raises(ValueError, match="at most 79 letters"):
        writer.write({5: True}, "x" * 80)
    original = tmp_path / "GAME00.U7"
    original.write_bytes(before)
    writer = _meta.list_placed(flavor, config, "flags", str(original))[0].writer
    assert writer is not None and "not in the original game yet" in writer.caution
    assert writer.next_path().name == "GAME01.U7"


def test_the_list_command_says_it(story) -> None:  # type: ignore[no-untyped-def]
    config_path, _, _, save = story
    args = ("u7", "flagset-list", "global", "--flags", "5", "--save", str(save))
    out = _run(config_path, *args).output
    assert out.endswith("    Iolo:\n        off  Well met.\n        on   Thou again.\n")
    out = _run(config_path, *args, "--format", "json").output
    (reaction,) = json.loads(out)["reactions"]["5"]
    assert reaction["on"] == {"says": "Thou again.", "does": "", "topics": []}


def test_names_get_their_apostrophes_back() -> None:
    def said(symbol: str) -> str:
        people = ("Sasha", "Boris", "Spark")
        return _flag_title(FlagName(symbol), people, ("Cove", "Serpent's Hold"))

    assert said("SASHAS_CUBE") == "Sasha's Cube"
    assert said("BORIS_LIED") == "Boris Lied"
    assert said("REPORTED_CHRISTOPHERS_KEY") == "Reported Christopher's Key"
    assert said("GONE_TO_SERPENTS_HOLD") == "Gone to Serpent's Hold"
    assert said("SPARKLING") == "Sparkling" and said("") == ""
