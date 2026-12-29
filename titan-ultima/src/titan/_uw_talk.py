"""The Underworlds' conversations as one reads them, for their ``text_list`` modules.

:mod:`titan.uw2.conversation` takes a program apart; :func:`read_talk` follows its stack and
makes lines of it (:class:`titan.texts.Line`): what is said, what one can answer, and what a
conversation checks and does.

The compiler made a function of every step of a conversation. What an answer leads to stands
under it if it's short; the rest is a part of its own that the answer goes on to. Every program
has the game's own functions for bartering in it too, of which only those that are used show.
"""

from __future__ import annotations

__all__ = ["TalkNames", "read_talk"]

import re
from dataclasses import dataclass, field, replace
from typing import Callable, Mapping, Optional, Sequence, Union

from titan._talk_lines import OTHERWISE, Expr, Row, TalkLines, both, compare, either
from titan.texts import Text
from titan.uw2.conversation import Conversation, Instruction, instructions

_SHORT = 8
"""A function with as many lines or fewer stands where it's called, if it asks nothing."""

_COMPARES = {
    "TSTGT": ">",
    "TSTGE": ">=",
    "TSTLT": "<",
    "TSTLE": "<=",
    "TSTEQ": "is",
    "TSTNE": "is not",
}
_SUMS = {"OPADD": "+", "OPSUB": "-", "OPMUL": "*", "OPDIV": "/", "OPMOD": "modulo"}
_VARIABLES = {
    "play_name": "[player]",
    "play_level": "the player's level",
    "play_hp": "the player's health",
    "play_mana": "the player's mana",
    "play_hunger": "the player's hunger",
    "play_drawn": "the player's weapon is drawn",
    "play_poison": "the player's poison",
    "play_sex": "the player's sex",
    "npc_name": "[name]",
    "npc_goal": "their goal",
    "npc_gtarg": "their goal's target",
    "npc_attitude": "their attitude",
    "npc_talkedto": "talked before",
    "npc_whoami": "their number",
    "npc_level": "their level",
    "npc_hp": "their health",
    "npc_xhome": "their home's x",
    "npc_yhome": "their home's y",
    "dungeon_level": "the level",
    "game_time": "the time",
    "game_days": "the day",
    "game_mins": "the minute",
}
"""What a conversation sees of the game, in words; the rest by the game's own names."""
_ATTITUDES = ("hostile", "upset", "mellow", "friendly")
_GOALS = {5: "attack", 6: "flee", 9: "attack"}
_SKILLS = {
    0: "attack",
    1: "defense",
    2: "unarmed",
    3: "sword",
    4: "axe",
    5: "mace",
    6: "missile",
    7: "mana",
    8: "lore",
    9: "casting",
    10: "traps",
    11: "search",
    12: "track",
    13: "sneak",
    14: "repair",
    15: "charm",
    16: "picklock",
    17: "acrobat",
    18: "appraise",
    19: "swimming",
}
_ASKS, _RAISES = 9999, 10001
"""Given to ``x_skills`` and its like in place of a value."""


@dataclass(frozen=True)
class TalkNames:
    """What the numbers in a conversation stand for."""

    things: Mapping[int, str] = field(default_factory=dict)
    """What an object is called, by its number."""
    quests: Mapping[int, str] = field(default_factory=dict)
    """What a quest flag is for, as far as anyone knows."""


@dataclass(frozen=True)
class _Value(Expr):
    """A value on the stack, and what a menu's answer needs."""

    place: Optional[_Place] = None
    """Where in memory it is from."""
    menu: Optional[_Menu] = None
    """It's what was chosen here."""
    answer: str = ""
    """It is so where this was chosen."""
    if_so: str = ""
    """What has to be so for the answer to be there at all."""


_Place = tuple[str, Union[int, str]]
"""``("own", n)`` a function's own variable, ``("shared", n)`` one of the conversation's
memory, which has some of the game's in it, ``("given", n)`` what a function was given."""


@dataclass(frozen=True)
class _Menu:
    answers: Mapping[int, str]
    """What one can say, by the number that stands for it."""
    if_so: Mapping[int, str]


def read_talk(
    conversation: Conversation, strings: Sequence[str], names: TalkNames = TalkNames()
) -> Text:
    """What *conversation* does, with its texts, the *strings* of its block."""
    program = _Program(conversation, strings, names)
    start = next((i.value for i in program.code if i.name == "CALL"), None)
    out = TalkLines()
    waiting, seen = [start or 0], {start or 0}
    while waiting:
        out.part()
        for row in program.whole(waiting.pop(0)):
            out.rows.append(row)
            if row.to is not None and row.to in program.starts and row.to not in seen:
                seen.add(row.to)
                waiting.append(row.to)
    return out.text(block=conversation.block)


class _Program:
    """The functions of a conversation."""

    def __init__(
        self, conversation: Conversation, strings: Sequence[str], names: TalkNames
    ) -> None:
        self.conversation = conversation
        self.strings = strings
        self.names = names
        self.code = instructions(conversation)
        starts = {i.value for i in self.code if i.name == "CALL"}
        at = {i.at: n for n, i in enumerate(self.code)}
        self.starts = {s: at[s] for s in starts if s is not None and s in at}
        self.done = self._done()
        self.texts: set[_Place] = {
            ("shared", int(number))
            for text in strings
            for number in re.findall(r"@GS(\d+)", text)
        }
        self.given: dict[tuple[int, int], Optional[int]] = {}
        """What functions are always given, by where they start and which of the values it is:
        the one for bartering gets what its conversation's person says. Not a number where that
        differs."""
        self._read: dict[int, _Function] = {}
        for _ in range(2):
            self._read = {s: f for s, f in self._read.items() if not f.takes}
            for start in self.starts:
                self.function(start)
        self._read = {s: f for s, f in self._read.items() if not f.takes}

    def _done(self) -> Optional[int]:
        """Where in memory a program notes that the conversation took place: the function that
        it calls last does so, whatever happened."""
        calls = [i.value for i in self.code if i.name == "CALL"]
        first = self.starts.get(calls[1] or 0) if len(calls) > 1 else None
        if first is None:
            return None
        pushed = [i.value for i in self.code[first : first + 8] if i.name == "PUSHI"]
        return pushed[1] if len(pushed) == 3 and pushed[2] == 1 else None

    def function(self, start: int) -> _Function:
        if start not in self._read:
            first = self.starts.get(start, 0)
            body = []
            for one in self.code[first:]:
                if one.name == "RET":
                    break
                body.append(one)
            self._read[start] = _Function(self, body, start)
        return self._read[start]

    def whole(self, start: int, inside: tuple[int, ...] = ()) -> list[Row]:
        """The lines of a function, with those of the short ones it calls."""
        rows: list[Row] = []
        for row in self.function(start).rows:
            if row.to in self.starts and row.to not in (start, *inside):
                called = self.function(row.to)
                if not called.asks and called.takes == 0:
                    more = self.whole(row.to, (start, *inside))
                    if len(more) <= _SHORT:
                        rows += [
                            replace(line, depth=line.depth + row.depth, at=row.at)
                            for line in more
                        ]
                        continue
            rows.append(row)
        return rows

    def said(self, number: Optional[int]) -> str:
        if number is None or not 0 <= number < len(self.strings):
            return ""
        return self.strings[number]


class _Function:
    """One function, read from its first instruction to its last."""

    def __init__(
        self, program: _Program, body: Sequence[Instruction], start: int
    ) -> None:
        self.program = program
        self.start = start
        self.names = program.names
        self.used = program.conversation
        self.out = TalkLines()
        self.asks = False
        self.takes = 0
        """How many values it is given."""
        self.stack: list[_Value] = []
        self.known: dict[_Place, _Value] = {}
        """What memory has where nothing jumps in between."""
        self.last: dict[_Place, _Value] = {}
        """What it was last given, for the answers of a menu."""
        self.result = _Value("?")
        self.texts = program.texts | {
            ("own", int(number))
            for one in body
            if one.name == "PUSHI"
            for number in re.findall(r"@SS(\d+)", program.said(one.value))
        }
        """Where in memory a text is that is said as a part of another."""
        places = {i.value for i in body if i.name in ("BEQ", "BNE", "BRA", "JMP")}
        for number, one in enumerate(body):
            self.out.reach(one.at)
            if one.at in places:
                self.known.clear()
            following = body[number + 1] if number + 1 < len(body) else None
            self.do(one, following)
        self.rows = self.out.rows

    def pop(self) -> _Value:
        return self.stack.pop() if self.stack else _Value("?")

    # -- Instructions

    def do(self, one: Instruction, following: Optional[Instruction]) -> None:
        name, value, stack = one.name, one.value or 0, self.stack
        if name == "PUSHI":
            stack.append(_Value(str(value), value))
        elif name == "PUSHI_EFF":
            near = value - 0x10000 if value & 0x8000 else value
            if near < 0:
                self.takes = max(self.takes, -near - 1)
            place = ("given", -near - 1) if near < 0 else ("own", near)
            stack.append(_Value(self.name(place), place=place))
        elif name == "FETCHM":
            stack.append(self.fetch(_place(self.pop())))
        elif name == "STO":
            what = self.pop()
            self.store(_place(self.pop()), what)
        elif name == "OFFSET":
            stack.append(self.element(self.pop(), self.pop()))
        elif name == "SWAP":
            stack[-2:] = stack[:-3:-1]
        elif name == "POP" or name == "SAVE_REG":
            self.pop()
        elif name == "PUSH_REG":
            stack.append(self.result)
        elif name in _COMPARES:
            right, left = self.pop(), self.pop()
            stack.append(self.compared(left, _COMPARES[name], right))
        elif name in _SUMS:
            right, left = self.pop(), self.pop()
            text = f"{left.inner} {_SUMS[name]} {right.inner}"
            stack.append(_Value(text, joined=True))
        elif name in ("OPAND", "OPOR"):
            right, left = self.pop(), self.pop()
            joined = both(left, right) if name == "OPAND" else either(left, right)
            stack.append(_value(joined))
        elif name == "OPNOT":
            what = self.pop()
            stack.append(_Value(what.denied, no=what.condition, joined=what.joined))
        elif name == "OPNEG":
            what = self.pop()
            number = None if what.number is None else -what.number
            stack.append(_Value(f"-{what.inner}", number))
        elif name in ("SAY_OP", "RESPOND_OP"):
            self.out.say(self.text(self.pop()) + "\n")
        elif name == "EXIT_OP":
            self.out.add("does", "the conversation ends")
        elif name == "CALL":
            self.call(value)
        elif name == "CALLI":
            self.call_game(value)
        elif name in ("BEQ", "BNE"):
            self.branch(one, value)
        elif name == "BRA":
            self.jump(value, following)

    def branch(self, one: Instruction, to: int) -> None:
        what = self.pop()
        self.known.clear()
        out = self.out
        if what.answer:
            if what.if_so:
                out.add("when", f"if {what.if_so}")
                out.until(to)
            out.add("asked", what.answer)
        else:
            so = what.condition if one.name == "BEQ" else what.denied
            out.add("when", f"if {so}")
        out.until(to)

    def jump(self, to: int, following: Optional[Instruction]) -> None:
        """What isn't so ends with a jump over what is so otherwise; a loop with one back."""
        self.known.clear()
        out = self.out
        if following is None:
            return
        if to <= out.at:
            out.add("does", "and again")
            return
        depth = out.depth
        out.reach(following.at)
        if out.depth < depth and to > following.at:
            out.add("when", OTHERWISE)
            out.until(to)

    # -- Memory

    def name(self, place: Optional[_Place]) -> str:
        if place is None:
            return "?"
        kind, number = place
        if kind == "shared":
            known = self.used.variables.get(number) if isinstance(number, int) else None
            if known:
                return _VARIABLES.get(known, known.replace("_", " "))
            if number == self.program.done:
                return "talked before"
            return f"memory {number}"
        if kind == "given" and str(number).isdigit():
            return f"value {number}"
        return f"#{number}" if kind == "own" else str(number)

    def fetch(self, place: Optional[_Place]) -> _Value:
        if place in self.known:
            return self.known[place]
        if place is not None and place[0] == "given" and isinstance(place[1], int):
            # What a function is given is where the value is; the next fetch gets that.
            return _Value(self.name(place), place=("given", f"{place[1]}"))
        if place is not None and place[0] == "given" and str(place[1]).isdigit():
            number = self.program.given.get((self.start, int(place[1])))
            if number is not None:
                return _Value(str(number), number)
        menu = self.last[place].menu if place in self.last else None
        return _Value(self.name(place), place=place, menu=menu)

    def element(self, base: _Value, index: _Value) -> _Value:
        place = _place(base)
        if place and isinstance(place[1], int) and place[0] != "given":
            if index.number is not None:
                place = (place[0], place[1] + index.number - 1)
                return _Value(self.name(place), place=place)
        name = f"{base.text}[{index.text}]"
        kind = place[0] if place else "own"
        return _Value(name, place=(kind, name.removeprefix("#")))

    def replies(self, *texts: _Value) -> None:
        """What they may say to an offer or a demand; how good it is decides."""
        said = [self.text(what) for what in texts if self.program.said(what.number)]
        if said:
            self.out.add("when", "one of these, by how good it is")
            self.out.depth += 1
            for text in said:
                self.out.say(text + "\n")
            self.out.depth -= 1

    def store(self, place: Optional[_Place], what: _Value) -> None:
        if place is None:
            return
        self.known[place] = self.last[place] = what
        # Texts and numbers for a call are put in memory first; that says nothing by itself.
        if place in self.texts and self.program.said(what.number):
            self.out.add("does", f"{self.name(place)} = {self.quoted(what)}")
        elif what.number is None and what.menu is None:
            self.out.add("does", f"{self.name(place)} = {what.text}")
        elif place[0] == "shared" and what.menu is None:
            self.out.add("does", f"{self.name(place)} = {self.meaning(place, what)}")

    def meaning(self, place: Optional[_Place], what: _Value) -> str:
        """A number in memory, in words where they're known."""
        name = self.used.variables.get(place[1]) if place and place[0] == "shared" and isinstance(place[1], int) else None  # fmt: skip
        number = what.number
        if number is None:
            return what.text
        if name == "npc_attitude" and number < len(_ATTITUDES):
            return _ATTITUDES[number]
        if name == "npc_goal" and number in _GOALS:
            return f"to {_GOALS[number]}"
        if name == "npc_gtarg" and number == 1:
            return "the player"
        return what.text

    def compared(self, left: _Value, how: str, right: _Value) -> _Value:
        if left.menu and right.number is not None and how == "is":
            answer = left.menu.answers.get(right.number, "")
            if answer:
                if_so = left.menu.if_so.get(right.number, "")
                return _Value(
                    f"{left.text} is {right.text}", answer=answer, if_so=if_so
                )
        words = self.meaning(left.place, right)
        if words != right.text:
            right = _Value(words)
        return _value(compare(left, how, right))

    # -- Calls

    def given(self) -> list[_Value]:
        """What a call is given, the first first: where it is, so what is there."""
        found = []
        for what in reversed(self.stack):
            place = _place(what)
            found.append(self.fetch(place) if place else what)
        return found

    def call(self, start: int) -> None:
        if start not in self.program.starts:
            return
        for which, what in enumerate(self.given(), 1):
            key = (start, which)
            same = self.program.given.get(key, what.number) == what.number
            self.program.given[key] = what.number if same else None
        self.known = {p: v for p, v in self.known.items() if p[0] == "own"}
        self.out.add("does", "", start)
        self.result = _Value("what that says")

    def call_game(self, number: int) -> None:
        name = self.used.functions.get(number, f"function {number}")
        self.pop()  # How many values there are.
        given = self.given()
        self.stack.append(_Value("?"))
        if name in ("babl_menu", "babl_fmenu"):
            self.asks = True
            self.result = _Value("the answer", menu=self.menu(name))
            return
        said = _CALLS.get(name)
        if said is None:
            self.result = _Value(name.replace("_", " "))
            self.out.add("does", name.replace("_", " "))
            return
        takes, does = said
        given += [_Value("?")] * (takes - len(given))
        done = does(self, *given[:takes])
        if isinstance(done, _Value):
            self.result = done
        elif done:
            self.out.add("does", done)

    def menu(self, name: str) -> _Menu:
        """What one can choose from: the texts from a place in memory on, up to a 0."""
        lists = [_place(what) for what in reversed(self.stack[:-1])]
        texts, flags = (*lists, None, None)[:2]
        answers: dict[int, str] = {}
        if_so: dict[int, str] = {}
        for index in range(32):
            what = self.last.get(_next(texts, index))
            if what is None or not what.number:
                break
            text = " ".join(self.text(what).split())
            # One menu gives the place of the answer in the list, the other its text's number.
            key = index + 1 if name == "babl_menu" else what.number
            answers[key] = text or "..."
            if name == "babl_fmenu":
                flag = self.last.get(_next(flags, index))
                if flag is not None and flag.number is None:
                    if_so[key] = flag.condition
        return _Menu(answers, if_so)

    # -- Words

    def printed(self, what: _Value) -> str:
        """What nobody says: what one sees."""
        for line in self.text(what).split("\n"):
            if line.strip():
                self.out.add("", line.strip())
        return ""

    def text(self, what: _Value) -> str:
        if what.number is None:
            return f"[{what.text}]"
        return self.plain(self.program.said(what.number))

    def quoted(self, what: _Value) -> str:
        text = self.text(what)
        return f'"{text}"' if what.number is not None else what.text

    def plain(self, text: str) -> str:
        """*text* without the marks for the game: ``@GS8`` is a text or number from its memory,
        and ``\\m`` waits for a key."""

        def value(found: re.Match[str]) -> str:
            kind, number = found[1], int(found[2])
            place = ("shared" if kind == "G" else "own", number)
            name = self.name(place)
            return name if name.startswith("[") else f"[{name}]"

        text = re.sub(r"@([GSP])[SI](-?\d+)(?:C\d+)?", value, text)
        return re.sub(r"\s*\\[mnp]\s*", "\n", text)

    def thing(self, what: _Value) -> str:
        """An object by its number; from 1000 on, any of sixteen."""
        number = what.number
        if number is None:
            return f"thing {what.inner}"
        if number >= 1000:
            first = (number - 1000) * 16
            some = [self.names.things.get(n, "") for n in range(first, first + 16)]
            some = list(dict.fromkeys(filter(None, some)))
            return f"any of: {', '.join(some)}" if some else f"any of kind {number}"
        return self.names.things.get(number) or f"thing {number}"

    def quest(self, what: _Value) -> str:
        known = (
            self.names.quests.get(what.number or 0) if what.number is not None else ""
        )
        return f"quest flag {what.inner}" + (f" ({known})" if known else "")

    def skill(self, value: _Value, which: _Value) -> Union[_Value, str]:
        name = f"the skill {_SKILLS.get(which.number or 0, which.text)}"
        if which.number is None:
            name = f"skill {which.inner}"
        if value.number == _RAISES:
            return f"{name} goes up"
        if value.number == _ASKS:
            return _Value(name)
        return f"{name} = {value.text}"


def _value(what: Expr) -> _Value:
    return _Value(what.text, what.number, what.no, what.joined)


def _place(what: _Value) -> Optional[_Place]:
    """The place in memory a value on the stack means."""
    if what.place is not None:
        return what.place
    return ("shared", what.number) if what.number is not None else None


def _next(place: Optional[_Place], index: int) -> _Place:
    if place is None or not isinstance(place[1], int):
        return ("own", "?")
    return (place[0], place[1] + index)


def _is(what: str, so: str) -> _Value:
    return _Value(f"{what} {so}", no=f"{what} not {so}")


_Done = Union[str, _Value]
_CALLS: Mapping[str, tuple[int, Callable[..., _Done]]] = {
    "babl_ask": (0, lambda f: _Value("what one types")),
    "compare": (
        2,
        lambda f, a, b: _Value(
            f"{f.quoted(a)} is {f.quoted(b)}", no=f"{f.quoted(a)} is not {f.quoted(b)}"
        ),
    ),
    "contains": (
        2,
        lambda f, a, b: _Value(
            f"{f.quoted(a)} has {f.quoted(b)} in it",
            no=f"{f.quoted(a)} doesn't have {f.quoted(b)} in it",
        ),
    ),
    "length": (1, lambda f, a: _Value(f"the length of {f.quoted(a)}")),
    "random": (1, lambda f, a: _Value(f"a random number from 1 to {a.text}")),
    "sex": (
        2,
        lambda f, a, b: _Value(
            f"{f.quoted(b)}, or {f.quoted(a)} to a woman", joined=True
        ),
    ),
    "get_quest": (1, lambda f, a: _Value(f.quest(a))),
    "set_quest": (2, lambda f, a, b: f"{f.quest(b)} = {a.text}"),
    "show_inv": (2, lambda f, a, b: _Value("how many things the player offers")),
    "give_to_npc": (2, lambda f, a, b: "the player gives what is offered"),
    "give_ptr_npc": (2, lambda f, a, b: f"the player gives {b.text}"),
    "take_from_npc": (1, lambda f, a: f"the player gets {f.thing(a)}"),
    "take_id_from_npc": (1, lambda f, a: f"the player gets {a.text}"),
    "take_from_npc_inv": (1, lambda f, a: _Value("the first thing they have")),
    "do_inv_create": (1, lambda f, a: _Value(f"a new {f.thing(a)}")),
    "do_inv_delete": (1, lambda f, a: f"they lose {f.thing(a)}"),
    "check_inv_quality": (1, lambda f, a: _Value(f"the quality of {a.text}")),
    "set_inv_quality": (2, lambda f, a, b: f"the quality of {b.text} = {a.text}"),
    "count_inv": (1, lambda f, a: _Value(f"how many {a.text} is")),
    "setup_to_barter": (0, lambda f: "they show what they barter with"),
    "end_barter": (0, lambda f: "the barter ends"),
    "do_judgement": (0, lambda f: "the player judges the trade"),
    "do_decline": (0, lambda f: "the player declines the trade"),
    "do_offer": (5, lambda f, *a: f.replies(*a) or _is("the offer is", "taken")),
    "do_demand": (2, lambda f, *a: f.replies(*a) or _is("the demand is", "met")),
    "identify_inv": (4, lambda f, a, b, c, d: _Value(f"what {d.text} is worth")),
    "find_inv": (
        2,
        lambda f, a, b: _Value(
            f"{'the player has' if a.number == 1 else 'they have'} {f.thing(b)}",
            no=f"{'the player has' if a.number == 1 else 'they have'} no {f.thing(b)}",
        ),
    ),
    "find_barter": (
        1,
        lambda f, a: _Value(
            f"the player offers {f.thing(a)}", no=f"the player offers no {f.thing(a)}"
        ),
    ),
    "find_barter_total": (
        4,
        lambda f, a, b, c, d: _Value(
            f"the player offers {f.thing(d)}", no=f"the player offers no {f.thing(d)}"
        ),
    ),  # fmt: skip
    "gronk_door": (
        3,
        lambda f, a, b, c: (
            f"the door at {a.text}, {b.text} {'opens' if c.number == 0 else 'closes'}"
        ),
    ),
    "place_object": (
        3,
        lambda f, a, b, c: f"{c.text} is put at {a.text}, {b.text}",
    ),
    "remove_talker": (0, lambda f: "they are gone"),
    "set_attitude": (
        2,
        lambda f, a, b: f"the attitude of {b.text} = {_attitude(a)}",
    ),
    "set_race_attitude": (
        1,
        lambda f, a: f"the attitude of all of their kind = {_attitude(a)}",
    ),
    "x_skills": (2, lambda f, a, b: f.skill(a, b)),
    "x_traps": (
        2,
        lambda f, a, b: (
            _Value(f"variable {b.text}")
            if a.number == _ASKS
            else f"variable {b.text} = {a.text}"
        ),
    ),  # fmt: skip
    "x_clock": (
        2,
        lambda f, a, b: (
            _Value(f"clock {b.text}")
            if (a.number or 0) >= _ASKS
            else f"clock {b.text} = {a.text}"
        ),
    ),  # fmt: skip
    "x_exp": (1, lambda f, a: f"the player gets {a.text} experience"),
    "teleport_player": (
        3,
        lambda f, a, b, c: f"the player goes to {c.text}, {b.text} on level {a.text}",
    ),
    "teleport_talker": (2, lambda f, a, b: f"they go to {b.text}, {a.text}"),
    "switch_pic": (1, lambda f, a: f"the picture changes to person {a.text}"),
    "give_all_stuff": (0, lambda f: "the player gets all they have"),
    "do_input_wait": (0, lambda f: ""),
    "pause": (0, lambda f: ""),
    "print": (1, lambda f, a: f.printed(a)),
}
"""What the game's functions do: how many of the values they're given matter, and what to say
of them, or what they give back."""


def _attitude(what: _Value) -> str:
    number = what.number
    known = number is not None and number < len(_ATTITUDES)
    return _ATTITUDES[number] if known and number is not None else what.text
