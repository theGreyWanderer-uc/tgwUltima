"""Conversations and scripts as one reads them: the reader of each game, given a small script
that does what the games' do."""

from __future__ import annotations

import struct

from tests.script_fixtures import (
    u7_function,
    u8_class,
    u8_engine,
    u8_text,
    uw_conversation,
)
from titan._talk_lines import OTHERWISE, Expr, TalkLines, both, compare, either
from titan._uw_talk import TalkNames
from titan._uw_talk import read_talk as read_uw_talk
from titan.texts import Text
from titan.u5laz.talk import TalkWords as LazarusWords
from titan.u5laz.talk import has_talk
from titan.u5laz.talk import read_talk as read_lazarus_talk
from titan.u7.talk import PORTRAIT_NAMES
from titan.u7.talk import TalkReader as U7TalkReader
from titan.u7.talk import TalkWords as U7Words
from titan.u7.usecode import U7UsecodeFile
from titan.u7.usecode_analysis import U7UsecodeWorld
from titan.u8.talk import TalkReader as U8TalkReader
from titan.u8.usecode_listing import format_class
from titan.u8.usecode_run import UsecodeClasses
from titan.u9.trigger_listing import TriggerWords, trigger_text, what_it_does
from titan.u9.triggers import U9Trigger, U9TriggerRecord
from titan.uw2.conversation import Conversation, format_code


def _shown(text: Text) -> str:
    """The whole text, with the number of the line that one goes on at."""
    plain = text.plain.replace("\N{LEFT DOUBLE QUOTATION MARK}", "<")
    return plain.replace("\N{RIGHT DOUBLE QUOTATION MARK}", ">")


def _goes(text: Text) -> list[tuple[str, str]]:
    """What each line that goes on elsewhere says, and the line it goes on at."""
    lines = text.lines
    return [(line.text, lines[line.to].text) for line in lines if line.to is not None]


# -- what the readers share ------------------------------------------------------------------


def test_what_has_to_be_so_in_words() -> None:
    met = Expr("met", no="not met")
    gold = compare(Expr("gold"), ">", Expr("5", 5))
    assert (gold.condition, gold.denied) == ("gold > 5", "gold <= 5")
    # That something isn't so is not a sum.
    assert compare(met, "is", Expr("0", 0)).text == "not met"
    assert compare(Expr("1", 1), "is", met).text == "met"
    assert compare(met, "is not", Expr("1", 1)).text == "not met"
    assert (
        Expr("gold").condition == "gold is not 0" and Expr("gold").denied == "gold is 0"
    )
    assert both(met, gold).text == "met and gold > 5"
    assert both(met, gold).no == "not met or gold <= 5"
    # "a or b and c" can be read in two ways.
    assert both(either(met, Expr("rich", no="poor")), gold).text == (
        "(met or rich) and gold > 5"
    )
    assert either(Expr("a", no="b"), Expr("c", no="d")).no == "b and d"


def test_lines_without_what_says_nothing() -> None:
    out = TalkLines()
    out.add("when", "if a")
    out.until(10)
    out.add("when", "if b")
    out.until(10)
    out.say("Yes.\n\nIndeed.")
    out.say(" So it is.")
    out.reach(10)
    out.add("when", "if c")  # nothing under it
    out.until(20)
    out.reach(20)
    out.add("when", OTHERWISE)
    out.until(30)
    out.add("when", "if d")
    out.until(25)
    out.say("No.", "Iolo")
    out.reach(25)
    out.add("when", OTHERWISE)
    out.until(30)
    out.say("Never.")
    out.reach(30)
    out.go(35)
    out.at = 35
    out.say("Bye.")
    out.part()
    out.at = 50
    out.go(35)
    text = out.text(person="Ann", shape=None)
    assert text.details == {"person": "Ann"}
    assert _shown(text) == (
        "[if a and b]\n"
        "    Yes.\n"
        "    Indeed. So it is.\n"
        "[if c]\n"  # what comes is only so where this isn't
        "[otherwise, if d]\n"
        "    Iolo: No.\n"
        "[otherwise]\n"
        "    Never.\n"
        "Bye.\n"
        "\n* * *\n\n"
        "[goes on at <Bye.>]"
    ), _shown(text)
    assert _goes(text) == [("goes on at “Bye.”", "Bye.")]


def test_places_that_are_only_names() -> None:
    """The next place after one that isn't there is no better than none."""
    for named, goes in ((False, ["goes on at “B”"]), (True, [])):
        out = TalkLines(named=named)
        out.at = 1
        out.go(5)
        out.say("A")
        out.part()
        out.at = 7
        out.say("B")
        lines = out.text().lines
        assert [line.text for line in lines if line.to is not None] == goes


# -- Underworld ------------------------------------------------------------------------------

SHAK = """
    CALL main
    CALL done
    EXIT_OP
main:
    PUSHBP
    PUSHI 9
    FETCHM
    BEQ new
    PUSHI 2
    SAY_OP
    BRA ask
new:
    PUSHI 1
    SAY_OP
ask:
    PUSHI_EFF 1
    PUSHI 3
    STO
    PUSHI_EFF 2
    PUSHI 4
    STO
    PUSHI_EFF 3
    PUSHI 0
    STO
    PUSHI_EFF 1
    PUSHI 1
    CALLI 0
    POP
    POP
    PUSHI_EFF 4
    PUSH_REG
    STO
    PUSHI_EFF 4
    FETCHM
    PUSHI 1
    TSTEQ
    BEQ bye
    CALL name
bye:
    PUSHI_EFF 4
    FETCHM
    PUSHI 2
    TSTEQ
    BEQ out
    PUSHI 6
    SAY_OP
out:
    POPBP
    RET
name:
    PUSHBP
    PUSHI 5
    SAY_OP
    PUSHI_EFF 1
    PUSHI 5
    STO
    PUSHI_EFF 2
    PUSHI 1
    STO
    PUSHI_EFF 1
    PUSHI_EFF 2
    PUSHI 2
    CALLI 1
    POP
    POP
    POP
    PUSH_REG
    BEQ no
    PUSHI 7
    SAY_OP
    PUSHI 26
    PUSHI 3
    STO
no:
    POPBP
    RET
done:
    PUSHBP
    PUSHI 0
    PUSHI 9
    PUSHI 1
    STO
    RET
"""
SHAK_SAYS = (
    "", "Hail, @GS8.", "Thou again!\\mWell...", "Name", "Bye", "I am Shak.", "Farewell.",
    "I see my sword!",
)  # fmt: skip


def _shak_program() -> bytes:
    return uw_conversation(
        SHAK, {0: "babl_menu", 1: "find_inv"}, {8: "play_name", 26: "npc_attitude"}
    )


def _shak() -> Conversation:
    return Conversation.from_bytes(_shak_program())


def test_an_underworld_conversation() -> None:
    text = read_uw_talk(_shak(), SHAK_SAYS, TalkNames({5: "sword"}))
    assert text.details == {"block": 0x0E01}
    assert _shown(text) == (
        "[if talked before is not 0]\n"
        "    Thou again!\n"
        "    Well...\n"
        "[otherwise]\n"
        "    Hail, [player].\n"
        "> Name\n"
        "    I am Shak.\n"
        "    [if the player has sword]\n"
        "        I see my sword!\n"
        "        [their attitude = friendly]\n"
        "> Bye\n"
        "    Farewell."
    )


def test_an_underworld_program() -> None:
    lines = format_code(_shak(), SHAK_SAYS).splitlines()
    assert lines[0].split() == ["0", "CALL", "5"]
    assert "    38  CALLI      0      babl_menu" in lines
    assert "    18  SAY_OP" in lines
    assert any(line.endswith("npc_attitude") for line in lines)


# -- Lazarus ---------------------------------------------------------------------------------

LAZARUS = r"""
property string temp$ = "";

// Skrit for node init
void process_node_init$()
{
    init_node$("ann");
    // $title = if (sex == 1) then ("Lord") else ("Lady"), KmetAnn
    bool kmetann$ = GameAuditor.GetDB.GetBool("kmetann");
    int time$ = getTimeAsInt$();
    if (sex$ == 1) {
        setGlobalString$("title", "Lord");
        title$ = "Lord";
    } else {
        setGlobalString$("title", "Lady");
    }
    if (kmetann$) {
        set_continue$(20);
        return;
    }
    setGlobalBool$("kmetann", true);
    set_continue$(10);
    return;
}

void process_node_10$()
{
    string title$ = GameAuditor.GetDB.GetString("title");
    update_dialogue_box$("\"Welcome, my " + title$ + ".\"  She smiles.");
    set_continue$(15);
    return;
}

void process_node_15$()
{
    // goto 20
    set_continue$(20);
    return;
}

void process_node_20$()
{
    int time$ = getTimeAsInt$();
    remove_all_keywords_from_list$();
    add_keyword$("Name", 30);
    if (time$ >= 600 && time$ < 1930) {
        add_keyword$("Ale", 40);
    }
    add_keyword$("Password", 50);
    add_keyword$("Bye", 60);
    GameAuditor.GetDB.SetInt("next_node", 0);
    return;
}

void process_node_30$()
{
    update_dialogue_box$("I am Ann.");
    set_continue$(20);
    return;
}

void process_node_40$()
{
    bool ale$ = doesPartyHaveItem$("ale");
    if (!ale$) {
        npcActionGetItemFromNPC$("ale");
        setPartyGold$(partygold$ - 3);
        npcActionDance$("ann_npc");
    }
    setNpcPortrait$("bob");
    update_dialogue_box$("I drink with [her].");
    set_continue$(20);
    return;
}

void process_node_50$()
{
    if (GameAuditor.GetDB.GetBool("convo_reply_entered")) {
        get_reply$("word");
        remove_reply$();
    } else {
        set_reply$(50);
        return;
    }
    if (word$ == "xyzzy") {
        setReputRes$(currentreputres$ + 5);
        update_dialogue_box$("Thou knowest it!");
        npcActionEndConversation$();
        return;
    }
    set_continue$(20);
    return;
}

void process_node_60$()
{
    update_dialogue_box$("Farewell.");
    npcActionEndConversation$();
    return;
}
"""


def test_a_lazarus_conversation() -> None:
    people = {"bob": "Bob the Smith"}
    words = LazarusWords(lambda name: people.get(name, name), lambda item: "Fine Ale")
    text = read_lazarus_talk(LAZARUS, words)
    assert text.details == {"person": "ann"}
    menu = "goes on at <I am Ann.>"
    assert _shown(text) == (
        "[if KmetAnn is on]\n"
        f"    [{menu}]\n"
        "[turns on KmetAnn]\n"
        '"Welcome, my [Lord or Lady]." She smiles.\n'
        f"[{menu}]\n"
        "\n* * *\n\n"
        "> Name\n"
        "    I am Ann.\n"
        f"    [{menu}]\n"
        "[if the time >= 6:00 and the time < 19:30]\n"
        "    > Ale\n"
        "        [if the party doesn't have Fine Ale]\n"
        "            [the party gets Fine Ale]\n"
        "            [the gold falls by 3]\n"
        "            [dance <ann_npc>]\n"
        "        Bob the Smith: I drink with [her].\n"
        f"        [{menu}]\n"
        "> Password\n"
        "    > (what one writes: word)\n"
        "        [if word is <xyzzy>]\n"
        "            [the name with the Resistance grows by 5]\n"
        "            Thou knowest it!\n"
        "            [the conversation ends]\n"
        f"        [{menu}]\n"
        "> Bye\n"
        "    Farewell.\n"
        "    [the conversation ends]"
    ), _shown(text)
    # Where one goes on is the first word of the menu, through a node that only leads there.
    assert {to for _, to in _goes(text)} == {"Name"}
    assert has_talk(LAZARUS) and not has_talk("void ask$() { }")
    assert not read_lazarus_talk("void ask$() { }").pages


# -- Ultima VII ------------------------------------------------------------------------------

ANN = """
    push_eventid
    pushi 1
    cmpeq
    jne near
    pushi 0
    pushi -5
    calli 3 2
    pushs "name"
    pushs "bye"
    arrc 2
    calli 5 1
    pushf 5
    not
    jne met
    addsi "@Hail, stranger.@"
    say
    push_true
    popf 5
    jmp ask
met:
    addsi "@Thou again!@~She smiles."
    say
ask:
    startconv over
    pushs "name"
    cmps 1 more
    addsi "@I am "
    pushs "Ann.@"
    pop 1
    addsv 1
    say
    pushs "ale"
    calli 5 1
more:
    pushs "ale"
    cmps 1 end
    addsi "@Wilt thou have some?@"
    say
    call 0
    jne no
    addsi "@Drink!@"
    say
    jmp end
no:
    addsi "@As thou wilt.@"
    say
end:
    pushs "bye"
    cmps 1 again
    jmp over
again:
    jmp ask
over:
    endconv
    addsi "@Farewell.@"
    say
near:
    push_eventid
    pushi 0
    cmpeq
    jne out
    call 1
out:
    ret
"""
YES = """
    push_true
    retv
"""
SHOUT = """
    addsi "@Ale here!@"
    say
    ret
"""


def _usecode(*functions: bytes) -> U7UsecodeWorld:
    world = U7UsecodeWorld()
    world.add_stream(U7UsecodeFile.from_bytes(b"".join(functions)))
    return world


def test_an_ultima_vii_conversation() -> None:
    world = _usecode(
        u7_function(0x405, ANN, (0x90A, 0x9FF)),
        u7_function(0x90A, YES, takes=0),
        u7_function(0x9FF, SHOUT, takes=0),
    )
    words = U7Words(people={5: "Ann"}, owners={0x405: 5}, flags={5: "met ann"})
    reader = U7TalkReader(world, "bg", words)
    assert reader.talks() == [0x405]
    assert _shown(reader.read(0x405)) == (
        "[when one talks with them]\n"
        "    [answers: bye, name]\n"
        "    [if flag 5 (met ann) is off]\n"
        '        "Hail, stranger."\n'
        "        [turns on flag 5 (met ann)]\n"
        "    [otherwise]\n"
        '        "Thou again!"\n'
        "        She smiles.\n"
        "    > name\n"
        '        "I am Ann."\n'
        "        [answers: ale]\n"
        "    > ale\n"
        '        "Wilt thou have some?"\n'
        "        [if the answer is yes]\n"
        '            "Drink!"\n'
        "        [otherwise]\n"
        '            "As thou wilt."\n'
        "    > bye\n"
        '    "Farewell."\n'
        "[when one is near]\n"
        '    "Ale here!"'  # the function it calls has just that
    )


def test_who_has_a_portrait_but_no_number() -> None:
    def shows(*said: tuple[int, str]) -> str:
        return "".join(
            f"    pushi 0\n    pushi {-face}\n    calli 3 2\n    addsi \"@{words}@\"\n    say\n"
            for face, words in said
        ) + "    ret\n"  # fmt: skip

    world = _usecode(
        u7_function(394, shows((258, "Halt!"))),
        u7_function(395, shows((290, "Boo!"), (291, "Boo hoo!"))),
        u7_function(0x405, shows((5, "Hail."), (258, "Move on!"), (290, "Boo!"), (356, "Hm."))),
        u7_function(0x406, shows((298, "Beep."))),
    )  # fmt: skip
    words = U7Words(
        people={5: "Ann", 6: "Machine"},
        owners={0x405: 5, 0x406: 6},
        shape=lambda shape, frame=0, quality=-1: {394: "guard"}.get(shape, "ghost"),
    )
    reader = U7TalkReader(world, "bg", words)
    said = {
        n: [(li.who, li.text) for li in reader.read(n).lines] for n in reader.talks()
    }
    assert said == {
        # A thing whose script shows one portrait has that one.
        394: [("", '"Halt!"')],
        395: [("portrait 290", '"Boo!"'), ("portrait 291", '"Boo hoo!"')],
        0x405: [
            ("", '"Hail."'), ("guard", '"Move on!"'), ("portrait 290", '"Boo!"'),
            ("the player", '"Hm."'),
        ],
        0x406: [("", '"Beep."')],
    }  # fmt: skip


def _says(words: str) -> str:
    return f'    addsi "@{words}@"\n    say\n'


def _face(number: int, side: int = 0) -> str:
    """Serpent Isle shows a portrait on either side."""
    return f"    pushi 0\n    pushi {-number}\n    calli {5 + side} 2\n"


def _who(reader: U7TalkReader, number: int) -> dict[str, str]:
    """Who says what, without the quotes."""
    lines = reader.read(number).lines
    return {li.text.strip('"'): li.who for li in lines if li.role == "said"}


TURN = "    pushi {}\n    calli 9 1\n"
AWAY = "    calli 8 0\n"


def test_who_speaks_after_what_is_only_so_sometimes() -> None:
    # Olon and Jendon: both sides of the condition turn back to Olon by themselves.
    talk = (
        _face(5) + _says("A tale!") + _face(6, 1) + _says("Not again.")
        + "    pushf 1\n    jne other\n"
        + _says("She is brave.") + TURN.format(0) + _says("Frighten her?") + AWAY
        + "    jmp on\nother:\n"
        + _says("He is brave.") + TURN.format(0) + _says("Frighten him?") + AWAY
        + "on:\n" + _says("So listen.")
        # Whatever the answer is, it's the judge who goes on; nothing skips that.
        + "    pushf 2\n    jne guilty\n"
        + _face(7, 1) + _says("Free.") + "    jmp next\nguilty:\n"
        + _face(7, 1) + _says("Guilty.") + "next:\n" + _says("The next one!")
        # Who only comes in sometimes is gone after that.
        + "    pushf 3\n    jne end\n" + _face(6, 1) + _says("Wait!") + "end:\n"
        + _says("Silence!") + "    ret\n"
    )  # fmt: skip
    words = U7Words(people={5: "Olon", 6: "Jendon", 7: "Judge"}, owners={0x405: 5})
    reader = U7TalkReader(_usecode(u7_function(0x405, talk)), "si", words)
    assert _who(reader, 0x405) == {
        "A tale!": "",
        "Not again.": "Jendon",
        "She is brave.": "Jendon",
        "Frighten her?": "",
        "He is brave.": "Jendon",
        "Frighten him?": "",
        "So listen.": "",
        "Free.": "Judge",
        "Guilty.": "Judge",
        "The next one!": "Judge",
        "Wait!": "Jendon",
        "Silence!": "Judge",
    }


def test_who_speaks_when_only_the_game_finds_out() -> None:
    picks = "    push_false\n    pushi 0\n    pushi 0\n    pushi -2\n    call 0\n    pop 1\n"
    shows = "    pushi 0\n    push {}\n    calli 6 2\n"
    talk = (
        _face(5) + picks + "    push 1\n    pushi -356\n    cmpne\n    jne alone\n"
        + shows.format(1) + _says("He is lying!") + AWAY + TURN.format(0)
        + "alone:\n" + _says("I am not.")
        + "    pushi -300\n    pop 2\n    pushf 1\n    jne same\n"
        + "    pushi -295\n    pop 2\nsame:\n"
        + shows.format(2) + _says("Hasten!")
        + shows.format(0) + _says("Who am I?") + "    ret\n"
    )  # fmt: skip
    world = _usecode(
        u7_function(0x405, talk, (0x992,)), u7_function(0x992, YES, takes=4)
    )
    words = U7Words(
        people={5: "Simon"},
        owners={0x405: 5},
        portraits={295: "Serpent", 300: "Serpent"},
    )
    text = U7TalkReader(world, "si", words).read(0x405)
    assert [(li.who, li.text) for li in text.lines if li.role in ("said", "when")] == [
        # Looking for somebody isn't saying "0".
        ("", "if #1 is not the player"),
        ("[a companion]", '"He is lying!"'),
        ("", '"I am not."'),
        ("", "if flag 1 is on"),
        ("Serpent", '"Hasten!"'),
        ("someone", '"Who am I?"'),
    ]


def test_who_speaks_in_a_part() -> None:
    part = "".join(_says(f"Line {n}") for n in range(8)) + "    ret\n"
    own = _face(5) + _says("Hail.")
    world = _usecode(
        # One person's conversation goes on to a part while somebody else is speaking.
        u7_function(0x405, own + _face(6) + _says("Hm.") + "    call 0\n    ret\n", (0x9FE,)),
        u7_function(0x406, own + _face(6) + "    call 0\n" + _face(5) + "    call 0\n    ret\n", (0x9FE,)),
        # What a statue says in its own function is the statue's.
        u7_function(0x407, own + "    call 0\n    ret\n", (0x100,)),
        u7_function(0x100, _face(290) + _says("I am stone.") + "    ret\n", takes=0),
        u7_function(0x9FE, part, takes=0),
    )  # fmt: skip
    words = U7Words(
        people={5: "Ann", 6: "Flicken", 7: "Golem"},
        owners={0x405: 5, 0x406: 7, 0x407: 5},
        shape=lambda shape, frame=0, quality=-1: "statue",
    )
    reader = U7TalkReader(world, "si", words)
    assert _who(reader, 0x405) == {
        "Hail.": "",
        "Hm.": "Flicken",
        **{f"Line {n}": "Flicken" for n in range(8)},
    }
    assert set(_who(reader, 0x406).values()) == {"Ann", "Flicken or Ann"}
    assert _who(reader, 0x407) == {"Hail.": "", "I am stone.": "statue"}


def test_a_portrait_is_not_the_person_with_its_number() -> None:
    talk = _face(294) + _says("Order!") + "    pushi -294\n    calli 0x26 1\n    ret\n"
    world = _usecode(
        u7_function(300, _face(296) + _says("Neigh.") + "    ret\n"),
        u7_function(0x405, talk + _face(296) + _says("Hah!") + "    ret\n"),
        u7_function(0x406, _face(287) + _says("Fool!") + "    ret\n"),
    )
    words = U7Words(
        people={5: "Ann", 6: "Guard", 294: "Vasculio"},
        owners={0x405: 5, 0x406: 6},
        shape=lambda shape, frame=0, quality=-1: "horse",
        portraits={287: "Batlin", 294: "Order Serpent", 296: "The Guardian"},
    )
    reader = U7TalkReader(world, "si", words)
    lines = [(li.who, li.text) for li in reader.read(0x405).lines]
    assert lines[0] == ("Order Serpent", '"Order!"')
    assert lines[1][1].startswith("Vasculio ")
    # A thing that borrows somebody's portrait speaks for itself, unlike a person who does.
    assert _who(reader, 300) == {"Neigh.": ""}
    assert _who(reader, 0x405)["Hah!"] == "The Guardian"
    assert _who(reader, 0x406) == {"Fool!": "Batlin"}


def test_a_mod_shows_portraits_without_the_minus() -> None:
    talk = _face(-6, 1) + _says("Halt!") + _face(-499) + _says("Who?")
    talk += _face(-5) + _says("Me.") + _face(0) + _says("I am.") + "    ret\n"
    words = U7Words(people={5: "Ann", 6: "Guard"}, owners={0x405: 5})
    reader = U7TalkReader(_usecode(u7_function(0x405, talk)), "si", words)
    assert _who(reader, 0x405) == {
        "Halt!": "Guard",
        "Who?": "portrait 499",
        "Me.": "",
        "I am.": "the player",
    }


def test_portraits_with_names() -> None:
    for game, names in PORTRAIT_NAMES.items():
        assert game in ("bg", "si") and all(names.values())
        # Those before are of the person with their number.
        assert min(names) >= 256 and 356 not in names


# -- Ultima VIII -----------------------------------------------------------------------------


def _unless(code: bytes) -> bytes:
    """*code*, jumped over when what is on the stack isn't so."""
    return b"\x51" + struct.pack("<H", len(code)) + code


def test_an_ultima_viii_conversation() -> None:
    bark = b"\x6b\x40\x06" + u8_engine(0x49, 8) + b"\x65\x04\x6e\xf8"
    asks = u8_text("Who art thou?") + u8_text("Farewell.") + b"\x0e\x02\x02"
    asks += b"\x63\xfe\x01\xfe\x43\xfe\x40\x06" + u8_engine(0x4A, 6)
    asks += b"\x67\x04\x6e\xfa\x6d\x61\x62\xfc\x01\xfc"
    told = b"\x41\xfc" + u8_text("Who art thou?") + b"\x26"
    told += _unless(u8_text("I am Devon.") + bark + b"\x0a\1\x4f\x0b\0\1")
    bye = b"\x41\xfc" + u8_text("Farewell.") + b"\x26"
    bye += _unless(u8_text("Good day.") + bark)
    met = b"\x4e\x0b\0\1"
    use = b"\x5a\x08" + met + _unless(u8_text("Thou again!") + bark)
    use += asks + told + bye + b"\x50\x79"
    classes = UsecodeClasses({1031: "DEVON"}, {1031: u8_class({1: use})})
    reader = U8TalkReader(classes, {11: "asked name"}, lambda number: "Devon")
    assert reader.talks() == [1031]
    text = reader.read(1031)
    assert text.details == {"usecode_class": "DEVON"}
    assert _shown(text) == (
        "[when one talks with them]\n"
        "    [if flag 11 (asked name) is on]\n"
        "        Thou again!\n"
        "    [answers: Who art thou?, Farewell.]\n"
        "    > Who art thou?\n"
        "        I am Devon.\n"
        "        [turns on flag 11 (asked name)]\n"
        "    > Farewell.\n"
        "        Good day."
    )
    lines = format_class(classes, 1031, {11: "asked name"}).splitlines()
    assert lines[0] == "function 008C for use" and lines[-1] == "0149  end"
    assert "0092  jump unless to 00AF" in lines
    assert '00E8  push text "Who art thou?"' in lines
    assert "00D8  engine 4A (ask), 6 bytes" in lines
    assert "0119  set flag 11 (asked name)" in lines


# -- Ultima IX -------------------------------------------------------------------------------


def _trigger(*records: tuple[int, int, int, int]) -> U9Trigger:
    return U9Trigger(7, tuple(U9TriggerRecord(*one) for one in records), 0, True)


def test_a_trigger_in_words() -> None:
    trigger = _trigger(
        (0x0E, 0, 0, 300 | 2 << 9 | 0x1000 | 1 << 13),
        (0x5B, 0, 0, 300 | 1 << 9 | 3 << 13),  # there is no mark 3
        (0x0A, 17, 2, 0),
        (0x31, 0, 9, 4 | 0x100),
        (0x17, 0, 0, 0),
        (0x16, 0, 0, 1),
        (0x1F, 0, 0, 0x4000 | 9),
        (0x15, 0, 0x1FFF, 2 << 8 | 1 << 5 | 4),
        (0x3D, 0, 5, 3),
        (0x3A, 0, 0, 90 | 1 << 13),
        (0x0D, 0, 0, 2 | 1 << 9),
    )
    words = TriggerWords(
        lambda kind: {2: "apple"}.get(kind, ""),
        lambda number: {9: "Britannia"}.get(number, ""),
        lambda person, number: (
            "At Wrong of Raven" if (person, number) == (9, 4) else ""
        ),
    )
    text = trigger_text(trigger, words, run_by="lever", nothing="")
    assert text.details == {"run_by": "lever"}
    assert {line.role for line in text.lines} == {"code"}
    assert [(line.text, line.to) for line in text.lines] == [
        ("branch on shared datum: flag 300 < 2, go to mark 1 if so", 5),
        ("branch on quest datum: flag 300 > 9, end if so", None),
        ("show object: apple (type 2) at link +1", None),
        ("choose NPC activity record: At Wrong of Raven, alternate routine", None),
        ("branch unconditionally: end", None),
        ("mark 1", None),
        ("transition between maps: Britannia (map 9), retain running tasks", None),
        ("branch on target count: go to mark 1 if there are at least 2", 5),
        ("run a special action: type 5, reset camera roll", None),
        ("branch on game time: 01:30, above, go to mark 1 if so", 5),
        ("write shared datum: flag 2 = 1", None),
    ]
    assert what_it_does(trigger) == (
        "show object, choose NPC activity record, transition between maps, "
        "run a special action, and 1 more"
    )
    assert what_it_does(None) == ""
    assert trigger_text(_trigger()).pages == ()
    assert "activity 4 of person 9" in trigger_text(trigger).lines[3].text
