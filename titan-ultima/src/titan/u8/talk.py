"""Ultima VIII's conversations as one reads them: who says what to which questions.

A person's class of the usecode has a function for when the player uses them; that asks the
player to choose what to say from a list that grows with what has been told, and answers with
texts over the person's head. :class:`TalkReader` walks such functions in the order they're
stored, keeps track of the machine's stack and makes lines of them (:class:`titan.texts.Line`).

Each function is a part of the conversation: the one for talking first, then what the person
says when something else happens, and the functions those go on to. What the engine's functions
do was read in ScummVM's and Pentagram's sources and in the game's own; no code is from there.
"""

from __future__ import annotations

__all__ = ["TalkReader"]

import struct
from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import Callable, Collection, Mapping, NamedTuple, Optional, Sequence, Union

from titan._placed_list import titled
from titan._talk_lines import OTHERWISE, Expr, Row, TalkLines, both, compare, either
from titan.texts import Text
from titan.u8.flag_uses import EVENTS, PUSH_TEXT
from titan.u8.usecode_run import (
    BARK,
    CALL,
    CALL_GAME,
    EVENT_TABLE,
    FIRST_PERSON,
    FUNCTION_ENDS,
    READERS,
    SPAWN,
    USE,
    Instruction,
    UsecodeClasses,
    instructions,
)

ASK = 0x4A
"""The engine's function that has the player choose from a list."""
_SPEAKS = (BARK, ASK, 0x6D, *READERS)
_PLACES = 1 << 24
"""A function is known by its class times this and its place in the class."""
_AVATAR = 1
_THIS = 6
"""Where a function finds a pointer to whom or what it is for."""
_JUMP = 0x52
_OR = " [or] "
"""Between texts that are said in turn."""
_COMPARES = {
    0x24: "is",
    0x28: "<",
    0x2A: "<=",
    0x2C: ">",
    0x2E: ">=",
    0x36: "is not",
}
_SUMS = {0x14: "+", 0x1C: "-", 0x1E: "*", 0x20: "/", 0x22: "modulo"}
_BITS = {0x39: "&", 0x3A: "|", 0x3C: "<<", 0x3D: ">>"}
_SHORT = 4
"""A function with as many lines or fewer stands where it's called, if it asks nothing."""
_EVENT_WORDS: Mapping[int, str] = {
    0: "when one looks at them",
    1: "when one talks with them",
    3: "when they turn to something else",
    5: "when they are used up",
    6: "when they are hit",
    8: "when their day goes on",
    12: "when something is used on them",
    15: "when one comes near",
    16: "when one goes away",
    18: "when they have moved",
    19: "when one steals something",
}


class Place(NamedTuple):
    """Where a function starts."""

    number: int
    """Its class."""
    at: int

    @property
    def place(self) -> int:
        return self.number * _PLACES + self.at


@dataclass(frozen=True)
class _Value(Expr):
    """A value on the stack."""

    said: Optional[str] = None
    """The text itself, of a text."""
    items: Optional[tuple[_Value, ...]] = None
    """What is in it, of a list."""
    size: int = 2
    """How many bytes it has there."""
    local: Optional[int] = None
    """The function's own value it points to."""
    asked: bool = False
    """It's what the player chose to say."""
    answers: tuple[str, ...] = ()
    """What the player has to choose for it to be so."""
    keep: bool = False
    """It isn't the same every time one asks."""
    loop: bool = False
    """It's so for one thing after the other."""


@dataclass
class _Function:
    """One function, read from its first instruction to its last."""

    place: Place
    rows: list[Row] = field(default_factory=list)
    asks: bool = False
    gives: Optional[_Value] = None
    """The text it has for who calls it."""


class TalkReader:
    """Reads the conversations of *classes*. *flags*: what the global flags are for."""

    def __init__(
        self,
        classes: UsecodeClasses,
        flags: Mapping[int, str] = {},
        person: Callable[[int], str] = lambda number: "",
        thing: Callable[[int], str] = lambda shape: "",
    ) -> None:
        """*person* and *thing* say what those of a class and of a shape are called."""
        self.classes, self.flags = classes, flags
        self._person, self.thing = person, thing
        self._functions: dict[Place, _Function] = {}
        self._says: dict[Place, tuple[bool, list[Place]]] = {}
        self._bodies: dict[int, dict[int, list[Instruction]]] = {}

    def talks(self) -> list[int]:
        """The classes of those one can talk with, and of people who only say something."""
        found = []
        for number, code in self.classes.code.items():
            asked = {
                int.from_bytes(one.operands[1:3], "little")
                for one in instructions(code)
                if one.opcode == CALL_GAME
            }
            if ASK in asked and self.classes.event(number, USE) is not None:
                found.append(number)
            elif number > FIRST_PERSON and BARK in asked:
                found.append(number)
        return found

    def person(self, number: int) -> str:
        """Somebody, by their number in the game."""
        if number == _AVATAR:
            return "the player"
        return self._person(number + FIRST_PERSON) or f"person {number}"

    def bodies(self, number: int) -> Mapping[int, list[Instruction]]:
        """The functions of a class, by where they start."""
        if number not in self._bodies:
            found: dict[int, list[Instruction]] = {}
            body: list[Instruction] = []
            for one in instructions(self.classes.code.get(number, b"")):
                if not body:
                    found[one.at] = body
                body.append(one)
                if one.opcode in FUNCTION_ENDS:
                    body = []
            self._bodies[number] = found
        return self._bodies[number]

    def function(self, place: Place) -> Optional[_Function]:
        if place not in self._functions:
            body = self.bodies(place.number).get(place.at)
            if body is None:
                return None
            self._functions[place] = _Function(place)  # for one that calls itself
            # What a value of the function's own is shows only once it's read to its end.
            first = _Reading(self, place, body, {})
            second = _Reading(self, place, body, first.sets, first.early)
            self._functions[place] = second.found
        return self._functions[place]

    def says(self, place: Place, seen: frozenset[Place] = frozenset()) -> bool:
        """Whether somebody speaks in a function, or in one that it calls."""
        if place in seen:
            return False
        if place in self._helpers:
            return self._helpers[place] == "says it"
        if place not in self._says:
            speaks, calls = False, []
            for one in self.bodies(place.number).get(place.at, ()):
                if one.opcode == CALL_GAME:
                    speaks |= int.from_bytes(one.operands[1:3], "little") in _SPEAKS
                elif one.opcode in (CALL, SPAWN, 0x58):
                    calls.append(_called(one))
            self._says[place] = speaks, calls
        speaks, calls = self._says[place]
        seen |= {place}
        return speaks or any(self.says(one, seen) for one in calls)

    def read(self, number: int) -> Text:
        """What the people or things of class *number* say."""
        starts = {self.classes.event(number, event): event for event in range(32)}
        starts.pop(None, None)
        there = [Place(number, at) for at in self.bodies(number)]
        there.sort(key=lambda one: (starts.get(one.at) != USE, one.at not in starts))
        waiting = [one for one in there if self.says(one)]
        out, seen = TalkLines(), set(waiting)
        while waiting:
            place = waiting.pop(0)
            out.part()
            deeper = 0
            event = starts.get(place.at) if place.number == number else None
            if event is not None:
                out.at = place.place
                named = EVENTS[event] if event < len(EVENTS) else ""
                out.add("when", _EVENT_WORDS.get(event, f"for “{named or event}”"))
                deeper = 1
            for row in self._whole(place):
                out.rows.append(
                    Row(row.text, row.role, row.depth + deeper, row.who, row.at, row.to)
                )
                if row.to is not None and row.to % _PLACES in self.bodies(
                    row.to // _PLACES
                ):
                    goes = Place(row.to // _PLACES, row.to % _PLACES)
                    if goes not in seen and goes != place:
                        seen.add(goes)
                        waiting.append(goes)
        return out.text(usecode_class=self.classes.names.get(number) or number)

    def _whole(self, place: Place, inside: tuple[Place, ...] = ()) -> list[Row]:
        """The lines of a function, with those of the short ones it calls."""
        function = self.function(place)
        rows: list[Row] = []
        for row in function.rows if function else ():
            if row.to is not None:
                called = Place(row.to // _PLACES, row.to % _PLACES)
                other = (
                    self.function(called)
                    if called.at in self.bodies(called.number)
                    and called not in (place, *inside)
                    else None
                )
                if other is not None and not other.asks:
                    more = self._whole(called, (place, *inside))
                    if len(more) <= _SHORT:
                        rows += [
                            Row(
                                one.text,
                                one.role,
                                one.depth + row.depth,
                                one.who,
                                row.at,
                                one.to,
                            )
                            for one in more
                        ]
                        continue
            rows.append(row)
        return rows

    @cached_property
    def _helpers(self) -> Mapping[Place, str]:
        """The functions most conversations use."""
        numbers = {name: number for number, name in self.classes.names.items()}
        found = {}
        for name, functions in _HELPERS.items():
            if name in numbers:
                places = list(self.bodies(numbers[name]))
                for at, does in functions.items():
                    if at < len(places):
                        found[Place(numbers[name], places[at])] = does
        return found


class _Reading:
    """Reads one function."""

    def __init__(
        self,
        reader: TalkReader,
        place: Place,
        body: Sequence[Instruction],
        found: Mapping[int, Sequence[_Value]],
        early: Collection[int] = (),
    ) -> None:
        self.reader, self.found = reader, _Function(place)
        number = place.number
        named = reader._person(number) if number > FIRST_PERSON else ""
        self.me = named or "this one"
        self.out = TalkLines()
        self.stack: list[_Value] = []
        self.result = _Value("?")
        self.sets: dict[int, list[_Value]] = {}
        """What each value of the function's own gets, by where it is."""
        self.early: set[int] = set()
        """Which are looked at before they get one."""
        self.known: dict[int, _Value] = {}
        """What those are that never get anything else, and the texts right now."""
        self.once = {
            local
            for local, values in found.items()
            if len({what.text for what in values}) == 1
            and not values[0].keep
            and local not in early
        }
        self.known.update(
            (local, values[0]) for local, values in found.items() if values[0].asked
        )
        self.numbers = {local: at for at, local in enumerate(found, 1)}
        self.before: list[tuple[int, dict[int, _Value]]] = []
        """The texts there were before what isn't always so, and where that ends."""
        self.loops: list[tuple[int, int]] = [
            (_target(one), one.at)
            for one in body
            if one.opcode == _JUMP and _target(one) <= one.at
        ]
        self.body = body
        for index, one in enumerate(body):
            self.reach(one.at)
            self.do(one, body[index + 1] if index + 1 < len(body) else None)
        self.found.rows = self.out.rows

    # -- Where a line is

    def place(self, at: int) -> int:
        return Place(self.found.place.number, at).place

    def reach(self, at: int) -> None:
        while self.before and self.before[-1][0] <= at:
            _, texts = self.before.pop()
            self.known = _either(texts, self.known)
        self.out.reach(self.place(at))

    def until(self, at: int, texts: Optional[dict[int, _Value]] = None) -> None:
        self.before.append((at, texts if texts is not None else dict(self.known)))
        self.out.until(self.place(at))

    # -- Values

    def push(self, what: _Value, size: int = 2) -> None:
        self.stack.append(_sized(what, size))

    def pop(self) -> _Value:
        return self.stack.pop() if self.stack else _Value("?")

    def drop(self, size: int) -> None:
        """Take *size* bytes from the stack."""
        while size > 0 and self.stack:
            size -= self.stack.pop().size

    def variable(self, local: int) -> _Value:
        if local in self.known:
            return self.known[local]
        if local > 0:
            return _Value(f"value {(local - 6) // 2}", local=local)
        if local not in self.sets:
            self.early.add(local)
        return _Value(f"#{self.numbers.get(local, 0)}", local=local)

    def aim(self, pointer: _Value) -> _Value:
        """What a pointer points to."""
        if pointer.local is None or pointer.said is not None:
            return pointer
        return self.variable(pointer.local) if pointer.local != _THIS else pointer

    def thing(self, shape: _Value) -> str:
        """What a thing is called, by the number of its shape."""
        name = "" if shape.number is None else self.reader.thing(shape.number)
        return name or f"thing {shape.text}"

    def who(self, pointer: _Value) -> str:
        """Somebody, by the pointer to their number."""
        what = self.aim(pointer)
        if what.local == _THIS:
            return self.me
        if what.number is not None and 0 < what.number < 256:
            return self.reader.person(what.number)
        return what.text

    # -- Instructions

    def do(self, one: Instruction, following: Optional[Instruction]) -> None:
        code, data = one.opcode, one.operands
        local = _signed(data[0], 8) if data else 0
        if code == PUSH_TEXT:
            said = data.decode("cp437")
            self.push(_Value(f"“{said.strip()}”", said=said))
        elif code == 0x0A:
            self.push(_Value(str(local), local))
        elif code in (0x0B, 0x0C):
            number = _signed(int.from_bytes(data, "little"), 8 * len(data))
            self.push(_Value(str(number), number), len(data))
        elif code in (0x00, 0x01, 0x02):
            self.assign(local, self.pop())
        elif code == 0x03:
            what = self.stack[-1] if self.stack else _Value("?")
            self.drop(data[1])
            self.assign(local, what)
        elif code == 0x09:  # one of a list
            self.pop()
            self.pop()
        elif code in (0x3E, 0x3F, 0x40, 0x41, 0x43):
            size = 4 if code == 0x40 else 2
            this = code == 0x40 and local == _THIS
            what = _Value(self.me, local=_THIS) if this else self.variable(local)
            self.push(replace(what, local=local), size)
        elif code == 0x42:
            self.push(self.variable(local))
        elif code == 0x44:
            index, what = self.pop(), self.pop()
            self.push(_Value(f"{what.inner}[{index.text}]"), data[0])
        elif code == 0x45:
            self.push(self.variable(local), data[1])
        elif code == 0x4B:
            self.push(_Value(self.variable(local).text, local=local), 4)
        elif code == 0x4C:
            what = self.aim(self.pop())
            self.push(what, data[0])
        elif code == 0x4D:
            pointer, what = self.pop(), self.pop()
            if pointer.local is not None and pointer.local != _THIS:
                self.assign(pointer.local, what)
        elif code == 0x69:
            what = self.variable(local)
            self.push(what, 4)
        elif code == 0x6B:
            self.push(self.pop(), 4)
        elif code in (0x60, 0x61):
            self.push(self.pop(), 4 if code == 0x60 else 2)
        elif code == 0x6F:
            self.push(self.under(-local), 4)
        elif code == 0x6E:
            self.drop(-local)
        elif code == 0x0E:
            items = tuple(self.pop() for _ in range(data[1]))[::-1]
            text = ", ".join(item.text for item in items)
            self.push(_Value(text or "nothing", items=items, joined=True))
        elif code in (0x17, 0x19, 0x1A, 0x1B):
            right, left = self.pop(), self.pop()
            self.push(_listed(left, right) if code in (0x17, 0x19) else left)
        elif code == 0x38:
            what, item = self.pop(), self.pop()
            words = f"{item.text} is among {what.text}"
            self.push(_Value(words, no=words.replace(" is ", " is not ", 1)))
        elif code == 0x4E:
            flag, width = struct.unpack("<HB", data)
            self.push(self.flag(flag, width))
        elif code == 0x4F:
            flag, width = struct.unpack("<HB", data)
            self.set_flag(flag, width, self.pop())
        elif code == 0x26:
            right, left = self.pop(), self.pop()
            self.push(self.same(left, right))
        elif code in (0x30, 0x31):
            what = self.pop()
            self.push(_Value(what.denied, no=what.condition, joined=what.joined))
        elif code & 0xFE in _COMPARES:
            right, left = self.pop(), self.pop()
            self.push(_value(compare(left, _COMPARES[code & 0xFE], right)))
        elif code & 0xFE in (0x32, 0x34):
            right, left = self.pop(), self.pop()
            if left.answers and right.answers and code & 0xFE == 0x34:
                self.push(_chosen(left.answers + right.answers))
            else:
                joined = both if code & 0xFE == 0x32 else either
                self.push(_value(joined(left, right)))
        elif code & 0xFE in _SUMS or code in _BITS:
            right, left = self.pop(), self.pop()
            how = _BITS.get(code) or _SUMS[code & 0xFE]
            size = 4 if code & 1 and code not in _BITS else 2
            self.push(self.sum(left, how, right), size)
        elif code == 0x3B:
            self.push(_Value(f"~{self.pop().inner}"))
        elif code == 0x16:
            right, left = self.pop(), self.pop()
            said = self.spoken(left) + self.spoken(right)
            self.push(_Value(f"“{said.strip()}”", said=said))
        elif code in (0x5D, 0x5E, 0x5F, 0x6D):
            self.push(self.result, 4 if code in (0x5F, 0x6D) else 2)
        elif code == 0x59:
            self.push(_Value("this"))
        elif code == 0x54:
            self.pop()
            self.pop()
            self.push(_PROCESS)
        elif code in (0x08, 0x12, 0x13):
            what = self.pop()
            if what.said is not None:
                self.found.gives = _one_of(self.found.gives, what)
        elif code == 0x51:
            self.when(self.pop(), _target(one))
            self.stack.clear()
        elif code == _JUMP:
            self.jump(_target(one), following)
            self.stack.clear()
        elif code == CALL_GAME:
            self.call_engine(int.from_bytes(data[1:3], "little"))
        elif code == CALL:
            self.call(_called(one))
        elif code in (SPAWN, 0x58):
            whose = self.pop()
            self.call(_called(one), whose)
        elif code == 0x70:  # goes through the things in some place
            self.pop()
            self.pop()
            shape = next((one for one in self.stack if one.number is not None), None)
            name = self.thing(shape) if shape is not None else "thing"
            self.stack.clear()
            self.known[local] = _Value(f"the {name}", local=local)
            self.push(_Value(f"for each {name} there", loop=True))
        elif code in (0x75, 0x76):  # goes through a list
            index, what = self.pop(), self.pop()
            self.push(what)
            self.push(index)
            self.known[local] = _Value(f"one of {what.inner}", local=local)
            self.out.add("when", f"for each of {what.text}")
            end = one.after + _signed(int.from_bytes(data[2:4], "little"), 16)
            self.until(end)
        elif code == 0x73:
            self.push(_Value("there is another one", no="there is no other one"))
        elif code == 0x50 and following is not None and self.out.depth:
            if following.opcode not in FUNCTION_ENDS:
                self.does("nothing more")

    def under(self, offset: int) -> _Value:
        """What is on the stack, *offset* bytes from its top."""
        for what in reversed(self.stack):
            if offset < what.size:
                return what
            offset -= what.size
        return _Value("?")

    def does(self, text: str) -> None:
        if text:
            self.out.add("does", text)

    def assign(self, local: int, what: _Value) -> None:
        self.sets.setdefault(local, []).append(what)
        if what.asked:
            self.known[local] = what
        elif what.items is not None and any(one.said is not None for one in what.items):
            said = [one.said.strip() for one in what.items if one.said is not None]
            self.out.add("offers", ", ".join(filter(None, said)))
            self.known.pop(local, None)
        elif what.said is not None or local in self.once:
            self.known[local] = what
        elif what.text != "?" and what.local != local:
            self.known.pop(local, None)
            self.does(f"#{self.numbers.get(local, len(self.sets))} = {what.text}")

    def flag(self, number: int, width: int) -> _Value:
        known = self.reader.flags.get(number)
        name = f"flag {number} ({known})" if known else f"flag {number}"
        if width == 1:
            return _Value(f"{name} is on", no=f"{name} is off")
        return _Value(name)

    def set_flag(self, number: int, width: int, what: _Value) -> None:
        name = self.flag(number, 2).text
        if width == 1 and what.number in (0, 1):
            self.does(f"turns {'on' if what.number else 'off'} {name}")
        else:
            self.does(f"{name} = {what.text}")

    def same(self, left: _Value, right: _Value) -> _Value:
        """Two texts compared: mostly what the player chose, with one of the choices."""
        if right.asked:
            left, right = right, left
        if left.said is not None and left.local is None:
            left, right = right, left
        if right.said is not None and left.local is not None:
            return _chosen((right.said.strip() or "(nothing)",))
        return _value(compare(left, "is", right))

    def sum(self, left: _Value, how: str, right: _Value) -> _Value:
        if None not in (left.number, right.number) and how in "+-*":
            a, b = left.number or 0, right.number or 0
            number = {"+": a + b, "-": a - b, "*": a * b}[how]
            return _Value(str(number), number)
        keep = left.keep or right.keep
        text = f"{left.inner} {how} {right.inner}"
        return _Value(text, joined=True, keep=keep)

    def spoken(self, what: _Value) -> str:
        """*what* in the middle of what is said."""
        if what.said is not None:
            return what.said
        return what.text if what.text.startswith("[") else f"[{what.text}]"

    # -- What isn't always so

    def when(self, what: _Value, to: int) -> None:
        here = self.out.at - self.place(0)
        loop = any(start <= here < at < to for start, at in self.loops)
        if loop and (self.asks_in(here, to) or what.answers or what.asked):
            return  # asking again until one has said goodbye
        if what.answers:
            self.out.add("asked", ", ".join(what.answers))
        elif what.loop:
            self.out.add("when", what.text)
        else:
            self.out.add("when", f"{'as long as' if loop else 'if'} {what.condition}")
        self.until(to)

    def asks_in(self, start: int, end: int) -> bool:
        return any(
            one.opcode == CALL_GAME and one.operands[1:3] == bytes((ASK, 0))
            for one in self.body
            if start <= one.at < end
        )

    def jump(self, to: int, following: Optional[Instruction]) -> None:
        """What isn't so ends with a jump over what is so otherwise."""
        out = self.out
        here = out.at - self.place(0)
        if following is None or to <= here:
            return
        depth, start = out.depth, following.at
        role = next(
            (row.role for row in reversed(out.rows) if row.depth == depth - 1), ""
        )
        first = self.before[-1] if self.before and self.before[-1][0] <= start else None
        texts = dict(self.known)
        self.reach(start)
        if to <= start:
            return
        if out.depth < depth and first is not None:
            if role == "when":
                out.add("when", OTHERWISE)
                self.until(to, texts)
                self.known = dict(first[1])
            # What is chosen otherwise says so itself.
        else:
            leaves = any(start_ <= here < at < to for start_, at in self.loops)
            if leaves:
                self.does("the conversation ends")

    # -- Calls

    def call(self, place: Place, whose: Optional[_Value] = None) -> None:
        reader = self.reader
        known = reader._helpers.get(place)
        self.result = _Value("what that gives")
        if known is not None:
            if whose is not None and known == "says it" and self.stack:
                near = self.stack[:-4:-1]
                text = next((what for what in near if what.said is not None), near[-1])
                self.says(text, self.who(whose))
            else:
                self.done(_WORDS[known])
        elif self.found.place != place and reader.says(place):
            given = self.stack[:-5:-1]
            said = [what for what in given if what.said is not None]
            for what in said:  # that is what it says, in some way
                self.says(what, self.speaker(whose, given))
            if not said or any(
                one.opcode == PUSH_TEXT
                for one in reader.bodies(place.number).get(place.at, ())
            ):
                self.out.go(place.place)
            self.gets(place)
        elif self.found.place != place:
            name = reader.classes.names.get(place.number, str(place.number))
            self.result = _Value(f"function {titled(name)} {place.at:04X}")
            self.gets(place)

    def speaker(self, whose: Optional[_Value], given: Sequence[_Value]) -> str:
        """Who says what a function is given to say: whose it is, or somebody given too."""
        if whose is not None and whose.number != 0:
            return self.who(whose)
        for what in given:
            if what.local is not None and what.said is None:
                return self.who(what)
        return self.me

    def gets(self, place: Place) -> None:
        """A function may have a text for who calls it."""
        function = self.reader.function(place)
        if function is not None and function.gives is not None:
            self.result = function.gives

    def call_engine(self, number: int) -> None:
        self.result = _Value(f"engine function {number:02X}")
        does = _WORDS.get(_ENGINE.get(number, ""))
        if does is not None:
            self.done(does)

    def done(self, does: Callable[..., _Done]) -> None:
        """*does* happens with what is on the stack, the last of it first."""
        takes = does.__code__.co_argcount - 1
        given = self.stack[::-1][:takes]
        what = does(self, *given, *[_Value("?")] * (takes - len(given)))
        if isinstance(what, tuple):
            text, self.result = what
            self.does(text)
        elif isinstance(what, _Value):
            self.result = what
        else:
            self.does(what)

    # -- What the engine does that a conversation shows

    def says(self, pointer: _Value, who: str) -> str:
        what = self.aim(pointer)
        self.out.new_line()
        self.out.say(_plain(self.spoken(what)), "" if who == self.me else who)
        return ""

    def asks(self, what: _Value) -> _Done:
        self.found.asks = True
        if what.items is not None and what.local is None:
            said = [one.said.strip() for one in what.items if one.said is not None]
            self.out.add("offers", ", ".join(filter(None, said)))
        return _Value("the answer", asked=True)


_Done = Union[str, _Value, tuple[str, _Value]]


def _target(one: Instruction) -> int:
    """Where a jump goes."""
    return one.after + _signed(int.from_bytes(one.operands, "little"), 16)


def _called(one: Instruction) -> Place:
    """The function an instruction calls."""
    number, at = struct.unpack_from("<HH", one.operands, 0 if one.opcode == CALL else 2)
    return Place(number, at + EVENT_TABLE)


def _signed(value: int, bits: int) -> int:
    return value - (1 << bits) if value >> (bits - 1) & 1 else value


def _chosen(answers: tuple[str, ...]) -> _Value:
    """That the player has chosen one of *answers*."""
    said = " or ".join(f"“{one}”" for one in answers)
    return _Value(
        f"one says {said}", no=f"one doesn't say {said}", joined=True, answers=answers
    )


def _sized(what: _Value, size: int) -> _Value:
    return what if what.size == size else replace(what, size=size)


def _value(what: Expr) -> _Value:
    return _Value(what.text, what.number, what.no, what.joined)


def _listed(left: _Value, right: _Value) -> _Value:
    """Two lists as one. Of what a function keeps in a list, only what is new is told."""
    items = [
        item for one in (left, right) if one.local is None for item in one.items or ()
    ]
    if items:
        text = ", ".join(item.text for item in items)
        return _Value(text, items=tuple(items), joined=True)
    return left if left.local is not None else right


def _either(
    before: Mapping[int, _Value], after: Mapping[int, _Value]
) -> dict[int, _Value]:
    """What the texts are after something that isn't always so."""
    found = {}
    for local in {**before, **after}:
        if local not in before or local not in after:
            one = before.get(local) or after[local]
            if one.said is not None:
                found[local] = one
            continue
        one, other = before[local], after[local]
        if one.text == other.text:
            found[local] = other
        elif one.said is not None and other.said is not None:
            found[local] = _one_of(one, other)
    return found


def _one_of(one: Optional[_Value], other: _Value) -> _Value:
    """A text that is either of two."""
    if one is None or one.said is None or one.text == other.text:
        return other
    texts = one.said.split(_OR)
    if other.said is not None:
        texts += [text for text in other.said.split(_OR) if text not in texts]
    said = _OR.join(text.strip() for text in texts)
    return _Value(f"“{said}”", said=said)


def _plain(text: str) -> str:
    return text.replace("~", "\n").strip()


def _state(who: str, state: str) -> _Value:
    return _Value(f"{who} is {state}", no=f"{who} is not {state}")


def _of(which: str) -> Callable[..., _Done]:
    return lambda f, who: _Value(f"the {which} of {f.who(who)}")


def _sets(which: str) -> Callable[..., _Done]:
    return lambda f, who, n: f"the {which} of {f.who(who)} = {n.text}"


def _grows(which: str) -> Callable[..., _Done]:
    return lambda f, n: f"the {which} of the player grows by {n.text}"


def _create(f: _Reading, pointer: _Value, shape: _Value) -> _Done:
    if pointer.local is not None and pointer.local != _THIS:
        f.known[pointer.local] = _Value(f"a new {f.thing(shape)}", local=pointer.local)
    return _Value("a new thing")


def _gets(f: _Reading, who: _Value, what: _Value) -> _Done:
    if who.number == _AVATAR:
        return f"the player gets {what.text}", _Value("done")
    return _Value("done")


def _new(f: _Reading, who: _Value, _: _Value, shape: _Value) -> _Done:
    name = f"a new {f.thing(shape)}"
    if who.number == _AVATAR:
        return f"the player gets {name}", _Value(name)
    return _Value(name)


def _has(f: _Reading, who: _Value, shape: _Value) -> _Done:
    whose = "the player" if who.number == _AVATAR else who.text
    what = "things" if shape.number == -1 else f.thing(shape)
    return _Value(f"the {what} that {whose} has", no=f"{whose} has no {what}")


_WORDS: Mapping[str, Callable[..., _Done]] = {
    "plain": lambda f: "",
    # What the conversation itself is made of.
    "says": lambda f, who, what: f.says(what, f.who(who)),
    "says it": lambda f, what: f.says(what, f.me),
    "asks": lambda f, who, what: f.asks(what),
    "ask yes": lambda f: (
        f.asks(_YES_NO) and _Value("the answer is yes", no="the answer is no")
    ),
    "guardian": lambda f, who, what: f"the Guardian says number {what.text}",
    "reads": lambda f, item, what: f.says(what, "[something to read]"),
    "player": lambda f: _Value("[player]"),
    "number text": lambda f, n: _Value(n.text, said=f"[{n.text}]"),
    "amount": lambda f: _Value("how many one chooses", keep=True),
    # Who is there.
    "is person": lambda f, who: _state(f.who(who), "a person"),
    "is dead": lambda f, who: _state(f.who(who), "dead"),
    "is fighting": lambda f, who: _state(f.who(who), "in a fight"),
    "enemies": lambda f, who: _Value(
        "there are enemies near", no="there are no enemies near"
    ),
    "fights": lambda f, who: f"{f.who(who)} fights",
    "stops": lambda f, who: f"{f.who(who)} stops fighting",
    "goes for": lambda f, who, whom: f"{f.who(who)} goes for {f.who(whom)}",
    "foe": lambda f, who: _Value(f"whom {f.who(who)} goes for"),
    "dies": lambda f, who: f"{f.who(who)} dies",
    "alive": lambda f, who: f"{f.who(who)} comes back to life",
    "is hit": lambda f, who: f"{f.who(who)} is hit",
    "safe": lambda f, who: f"nothing can hurt {f.who(who)} any more",
    "not safe": lambda f, who: f"{f.who(who)} can be hurt again",
    "strength": _of("strength"),
    "dexterity": _of("dexterity"),
    "intelligence": _of("intelligence"),
    "health": _of("health"),
    "mana": _of("mana"),
    "map": _of("map"),
    "looks": _of("frame"),
    "shape": _of("shape"),
    "quality": _of("quality"),
    "quantity": _of("quantity"),
    "set strength": _sets("strength"),
    "set dexterity": _sets("dexterity"),
    "set intelligence": _sets("intelligence"),
    "set health": _sets("health"),
    "set mana": _sets("mana"),
    "more strength": _grows("strength"),
    "more dexterity": _grows("dexterity"),
    "more intelligence": _grows("intelligence"),
    "wears": lambda f, who, where: _Value(
        f"what {f.who(who)} wears in place {where.text}"
    ),
    "goes": lambda f, who: f"{f.who(who)} goes somewhere else",
    "goes to egg": lambda f, map_, egg: (
        f"the player goes to egg {egg.text} of map {map_.text}"
    ),
    "appears": lambda f, pointer: "someone appears",
    # What there is.
    "creates": _create,
    "gets": _gets,
    "gets new": _new,
    "has": _has,
    "into": lambda f, what, whom: (
        f"the player gets {f.who(what)}" if f.aim(whom).number == _AVATAR else ""
    ),
    "gone": lambda f, what: f"{f.who(what)} is gone",
    "uses": lambda f, what: f"uses {f.who(what)}",
    "points at": lambda f: _Value("what the player points at"),
    "x": _of("x"),
    "y": _of("y"),
    "z": _of("z"),
    "distance": lambda f, a, b: _Value(f"how far it is from {f.who(a)} to {f.who(b)}"),
    "tiles": lambda f, a, b: _Value(
        f"how many tiles it is from {f.who(a)} to {f.who(b)}"
    ),
    "way": lambda f: _Value("the way there"),
    "room": lambda f: _Value("there is room", no="there is no room"),
    "kind": _of("kind"),
    "status": _of("state"),
    "moves": lambda f, who: _Value(f"what {f.who(who)} did last"),
    "enemy": lambda f, who, whom: _Value(
        f"{f.who(who)} is an enemy of {f.who(whom)}",
        no=f"{f.who(who)} is no enemy of {f.who(whom)}",
    ),
    "goes there": lambda f, who: _Value(
        f"{f.who(who)} gets there", no=f"{f.who(who)} doesn't get there"
    ),
    "sounds": lambda f: _Value("the sound goes on", no="the sound has ended"),
    "same list": lambda f, what: what,
    "size": lambda f, what: _Value(f"how many there are of {what.inner}"),
    # The world.
    "random": lambda f, n: _Value(f"a random number below {n.text}", keep=True),
    "random range": lambda f, a, b: _Value(
        f"a random number from {a.text} to {b.text}", keep=True
    ),
    "part of day": lambda f: _Value("the part of the day"),
    "hour": lambda f: _Value("the hour"),
    "minutes": lambda f: _Value("the time in minutes", keep=True),
    "seconds": lambda f: _Value("the time in seconds", keep=True),
    "set hour": lambda f, n: f"the hour is {n.text} now",
    "quake": lambda f, n: "the ground shakes",
    "end": lambda f: "the game ends",
    "size of": lambda f, n: _Value(f"|{n.text}|"),
    "a value": lambda f: _Value("?"),
}
"""What the engine and the helpers do, in words: what an instruction gets, the last value on
the stack first, and what happens or what it gives back."""

_PLAIN = (
    *(0x01, 0x02, 0x0E, 0x10, 0x15, 0x19, 0x1A, 0x1B, 0x1D, 0x21, 0x22, 0x2B, 0x35, 0x36),
    *(0x38, 0x39, 0x3E, 0x44, 0x45, 0x46, 0x47, 0x4C, 0x4D, 0x52, 0x54, 0x5C),
    *(0x67, 0x74, 0x75, 0x77, 0x79, 0x87, 0x89, 0x93, 0x94, 0x96, 0x97, 0x9F),
    *(0xAE, 0xAF, 0xB1, 0xB3, 0xB4, 0xB5, 0xB8, 0xBB, 0xBD, 0xBE, 0xBF, 0xC7, 0xC8, 0xCB),
    *(0xCD, 0xD0, 0xD5, 0xD6, *range(0xDE, 0xE4), *range(0xE9, 0xF2), 0xF3, 0xF4, 0xF5),
    *(0xF8, 0xFB),
)  # fmt: skip
"""The engine's functions that only move, sound or tidy up."""
_ENGINE: Mapping[int, str] = {
    **dict.fromkeys(_PLAIN, "plain"),
    0x00: "points at",
    0x03: "x",
    0x04: "y",
    0x05: "z",
    0x0D: "shape",
    0x0F: "looks",
    0x11: "quality",
    0x13: "quantity",
    0x12: "kind",
    0x1E: "kind",
    0x1F: "kind",
    0x20: "status",
    **dict.fromkeys((0x31, 0x33, 0x34, 0x40, 0x41, 0xD4), "room"),
    0x32: "creates",
    0x37: "into",
    0x3A: "gone",
    0x42: "is person",
    0x49: "says",
    0x4A: "asks",
    0x4B: "amount",
    0x53: "is hit",
    **dict.fromkeys((0x58, 0x59, 0x5A, 0x5B, 0x9C), "way"),
    0x5D: "uses",
    0x6D: "guardian",
    **dict.fromkeys(READERS, "reads"),
    0x81: "enemies",
    0x82: "is fighting",
    0x83: "fights",
    0x84: "stops",
    0x85: "goes for",
    0x86: "foe",
    0x8B: "enemy",
    0x8C: "is dead",
    0x8D: "dies",
    0x8E: "alive",
    0x90: "safe",
    0x91: "not safe",
    0x9D: "map",
    0x9E: "goes",
    0xA0: "moves",
    0xA1: "goes there",
    0xA2: "goes there",
    0xA3: "strength",
    0xA4: "intelligence",
    0xA5: "dexterity",
    0xA6: "health",
    0xA7: "mana",
    0xA8: "set strength",
    0xA9: "set intelligence",
    0xAA: "set dexterity",
    0xAB: "set health",
    0xAC: "set mana",
    0xAD: "appears",
    0xB2: "wears",
    0xB6: "random",
    0xB7: "random range",
    0xB9: "number text",
    0xBC: "player",
    0xC6: "quake",
    0xCC: "goes to egg",
    0xD8: "hour",
    0xD9: "minutes",
    0xDA: "seconds",
    0xDB: "set hour",
    0xE4: "end",
    0xE6: "more strength",
    0xE7: "more intelligence",
    0xE8: "more dexterity",
    0xF2: "sounds",
}
"""The engine's functions, by number."""

_HELPERS: Mapping[str, Mapping[int, str]] = {
    "FREE": {
        13: "random",
        14: "random range",
        15: "ask yes",
        16: "ask yes",
        19: "plain",
        20: "size of",
        21: "plain",
        22: "plain",
        23: "a value",
        24: "distance",
        25: "tiles",
        27: "gets",
        28: "has",
        30: "gets new",
        36: "part of day",
        40: "size",
        41: "plain",
        43: "plain",
        47: "same list",
        49: "same list",
        51: "plain",
    },
    "METHOD": {
        3: "plain",
        5: "plain",
        8: "says it",
        10: "says it",
        11: "plain",
        12: "a value",
        13: "plain",
        16: "plain",
        17: "plain",
        18: "plain",
        22: "plain",
        25: "plain",
    },
}
"""Functions of the game that most conversations use, by the name of their class and which of
its functions they are: what one does, read in its own instructions."""
_PROCESS = _Value("a process")
"""What waits for another process; that it ends is all there is to know."""
_YES_NO = _Value("yes, no", items=tuple(_Value(one, said=one) for one in ("yes", "no")))
