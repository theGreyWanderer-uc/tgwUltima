"""Ultima VII's conversations as one reads them: who says what to which words.

A conversation is a usecode function like any other: it shows a face, puts words among the
answers, waits for one and says what follows. :class:`TalkReader` walks the functions in the
order they're stored, keeps track of the machine's stack and makes lines of them
(:class:`titan.texts.Line`), with people, things and flags by their names.

A person's function calls others: the ones the game has for all, like asking yes or no, are
said in a few words (:data:`_HELPERS`); those that say something become a part of their own
that the conversation goes on to; the rest only goes by its name. What engine functions do and
take was read in Exult's sources and in the functions themselves; no code is from there.
"""

from __future__ import annotations

__all__ = ["PORTRAIT_NAMES", "TalkReader", "TalkWords"]

import re
from dataclasses import dataclass, field, replace
from typing import Callable, Collection, Mapping, Optional, Sequence, Union

from titan._talk_lines import OTHERWISE, Expr, Row, TalkLines, both, compare, either
from titan.texts import Text
from titan.u7.function_names import function_shape
from titan.u7.save import ALIGNMENT_NAMES, SCHEDULE_TYPE_NAMES
from titan.u7.usecode import U7UsecodeInstruction
from titan.u7.usecode_analysis import U7UsecodeDefinition, U7UsecodeWorld

_SHORT = 6
"""A function with as many lines or fewer stands where it's called, if it asks nothing."""
_PLACES = 1 << 20
"""No function is longer; places in one are counted from a multiple of this."""
_ORIGINAL = 1 << 16
"""Added to a function's number for the game's own under a mod's."""

_AVATAR, _PARTY, _ANY = -356, -357, -359
_CONTAINERS = {_AVATAR: "the player", _PARTY: "the party", -358: "the player"}

_EVENTS = {
    0: "someone is near",
    1: "one uses it",
    2: "a script calls it",
    3: "an egg calls it",
    4: "it hits something",
    5: "one puts it on",
    6: "one takes it off",
    7: "it dies",
    9: "it starts to talk",
    14: "it can't get there",
}
_PERSON_EVENTS = {
    0: "one is near",
    1: "one talks with them",
    7: "they die or lose a fight",
    9: "they talk",
    14: "they can't get there",
}
_FLAGS = {
    0: "invisible",
    1: "asleep",
    2: "charmed",
    3: "cursed",
    4: "dead",
    6: "in the party",
    7: "paralyzed",
    8: "poisoned",
    9: "protected",
    11: "free to take",
    12: "mighty",
    14: "unable to die",
    16: "unable to move",
    25: "confused",
    28: "met",
    30: "out of their mind",
    31: "unable to cast spells",
    32: "changed in shape",
    33: "tattooed",
    34: "able to read",
    35: "Petra",
    37: "held still",
    38: "naked",
}
_STATS = (
    "strength",
    "dexterity",
    "intelligence",
    "health",
    "combat",
    "mana",
    "magic",
    "training",
    "experience",
    "food",
)
_RESULTS = {
    "training": (
        "not enough practice",
        "not enough money",
        "nothing more to learn",
        "fine",
    ),
    "sale": ("nothing", "a sale", "too much to carry", "not enough money"),
    "spell sale": (
        "a no",
        "a sale",
        "no spellbook",
        "not enough money",
        "a spell they have",
    ),
}
"""What the helpers for trainers and shops find, by the number they give back."""
_COMPARES = {
    0x16: ">",
    0x17: "<",
    0x18: ">=",
    0x19: "<=",
    0x1A: "is not",
    0x22: "is",
}
_SUMS = {0x09: "+", 0x0A: "-", 0x0B: "/", 0x0C: "*", 0x0D: "modulo"}
_MARKS = str.maketrans({"@": '"', "~": "\n", "*": None, "^": None})
_PORTRAITS = 256
"""Portraits up to here are of the person with that number, the rest of anybody: person 294 of
Serpent Isle is Vasculio, but portrait 294 the Order Serpent."""
_VARIABLE = re.compile(r"#(\d+)")
_BARK = 0x52
"""In a script for a person or thing, what comes before what they call out."""
_ITSELF = "this one"
_SOMEONE, _COMPANION = "someone", "[a companion]"
"""Who speaks, where the script only finds out in the game."""
_CALLER = "\0"
"""Who speaks: whoever does where the function is called."""
_LEAVES = {0x25, 0x2C, 0x2D, 0x32, 0x3F, 0xBF}
"""Nothing goes on after these."""


@dataclass(frozen=True)
class TalkWords:
    """What the numbers in a function stand for."""

    people: Mapping[int, str] = field(default_factory=dict)
    """The people, by their number."""
    owners: Mapping[int, int] = field(default_factory=dict)
    """Whose function one is: a person's number."""
    shape: Callable[..., str] = lambda shape, frame=0, quality=-1: ""
    flags: Mapping[int, str] = field(default_factory=dict)
    function: Callable[[int], str] = lambda number: f"Function {number:04X}"
    portraits: Mapping[int, str] = field(default_factory=dict)
    """Whose the portraits are that aren't of the person with their number: somebody by their
    name, others by what they are, in small letters."""

    def person(self, number: int) -> str:
        if self.people.get(number):
            return self.people[number]
        if number == -_AVATAR:
            return "the player"
        return f"person {number}"

    def face(self, number: int) -> str:
        """Whose portrait *number* is."""
        if number < _PORTRAITS or number == -_AVATAR:
            return self.person(number)
        return self.portraits.get(number) or f"portrait {number}"


@dataclass(frozen=True)
class _Value(Expr):
    """A value on the stack."""

    said: Optional[str] = None
    """The text itself, of a text."""
    items: Optional[tuple[_Value, ...]] = None
    """What is in it, of an array."""
    picks: Optional[tuple[_Value, ...]] = None
    """What it is one of, of an array's item that isn't always the same one."""
    who: Optional[int] = None
    """Whose number it is, of a person."""
    kind: str = ""
    """What a number it's compared with stands for."""
    keep: bool = False
    """It isn't the same every time one asks."""


class TalkReader:
    """Reads the conversations of *usecode*, those of a mod too. *game* is ``"bg"`` or
    ``"si"``."""

    def __init__(
        self, usecode: U7UsecodeWorld, game: str, words: TalkWords = TalkWords()
    ) -> None:
        self.usecode = usecode
        self.engine: Mapping[int, str] = _ENGINE[game]
        self.looks = self._looks(words)
        names: dict[int, set[str]] = {}
        for number, portrait in self.looks.items():
            if function_shape(number) >= 0:
                name = words.shape(function_shape(number))
                names.setdefault(portrait, set()).add(name)
        named = {n: min(called) for n, called in names.items() if len(called) == 1}
        self.words = replace(words, portraits={**named, **words.portraits})
        self.helpers: Mapping[int, str] = _HELPERS[game]
        self._read: dict[int, _Function] = {}
        self._codes: dict[int, frozenset[int]] = {}

    def _looks(self, words: TalkWords) -> dict[int, int]:
        """The portraits of things that speak, such as any guard, and of people who have none
        with their own number, by their functions: those whose function shows only one that
        isn't somebody else's."""
        found = {}
        others = {n for n, name in words.portraits.items() if name[:1].isupper()}
        for number, definition in self.usecode.definitions.items():
            if function_shape(number) < 0 and number not in words.owners:
                continue
            shown: set[int] = set()
            pushed: list[int] = []
            for one in definition.record.iter_instructions(definition.stream.data):
                if one.opcode == 0x1F:
                    pushed.append(abs(_signed(one.operands[0], 16)))
                    continue
                if self.engine.get(one.intrinsic_id or -1, "")[:4] == "face":
                    # Whose it is goes on the stack last, after which of its pictures.
                    shown.update(pushed[-1:])
                pushed.clear()
            strangers = {n for n in shown if n >= _PORTRAITS and n != -_AVATAR}
            if number in words.owners:
                strangers -= others
            if len(strangers) == 1 and words.owners.get(number) not in shown:
                found[number] = strangers.pop()
        return found

    def talks(self) -> list[int]:
        """The functions that are conversations: they show a face and say something, and no
        other conversation goes on to them unless they have an owner."""
        found = [n for n in sorted(self.usecode.definitions) if self._talks(n)]
        parts = {
            called
            for number in found
            for called in self._calls(number)
            if called != number
        }
        return [n for n in found if n in self.words.owners or n not in parts]

    def _talks(self, number: int) -> bool:
        if number in self.helpers:
            return False
        definition = self.usecode.definitions[number]
        says = shows = False
        for one in definition.record.iter_instructions(definition.stream.data):
            says = says or one.opcode == 0x33
            shows = shows or self.engine.get(one.intrinsic_id or -1, "")[:4] == "face"
        return says and (shows or number in self.words.owners)

    def _calls(self, number: int) -> set[int]:
        definition = self._definition(number)
        if definition is None:
            return set()
        record = definition.record
        return {
            _called(record.externs, one)
            for one in record.iter_instructions(definition.stream.data)
            if one.opcode in (0x24, 0x47, 0xA4, 0xC7)
        }

    def read(self, number: int) -> Text:
        """The conversation that starts in function *number*."""
        name = self._name(number)
        own = {name}
        if number in self.looks:
            own.add(self.words.face(self.looks[number]))
        whose, callers = {number: ""}, {number: [""]}
        """For each part, whose it is, and who speaks where it's called."""

        def spoken(row: Row, part: int, caller: str) -> str:
            who = _spoken_by(row.who, caller, whose[part])
            return "" if who in own else who

        parts = {}
        waiting = [number]
        for part in waiting:
            parts[part] = self._whole(part)
            for row in parts[part]:
                if row.to is None or row.to % _PLACES:
                    continue
                called = row.to // _PLACES
                if called not in whose:
                    whose[called] = self._name(called) or whose[part]
                    callers[called] = []
                    waiting.append(called)
                who = spoken(row, part, callers[part][0])
                if called != number and who not in callers[called]:
                    callers[called].append(who)
        out = TalkLines()
        for part, rows in parts.items():
            who = callers[part]
            caller = " or ".join(one or name for one in who) if len(who) > 1 else who[0]
            out.part()
            for row in rows:
                row.who = spoken(row, part, caller) if row.role == "said" else ""
                out.rows.append(row)
        return out.text(function=f"{number:04X}", person=self.words.owners.get(number))

    def _name(self, number: int) -> str:
        """Whose function *number* is: a person's name, or what something is called."""
        number %= _ORIGINAL
        if number in self.words.owners:
            return self.words.person(self.words.owners[number])
        shape = function_shape(number)
        return self.words.shape(shape) if shape >= 0 else ""

    def _definition(self, number: int) -> Optional[U7UsecodeDefinition]:
        return self.usecode.get_function(
            number % _ORIGINAL, original=number >= _ORIGINAL
        )

    def _opcodes(self, number: int) -> frozenset[int]:
        if number not in self._codes:
            definition = self._definition(number)
            self._codes[number] = frozenset(
                one.opcode
                for one in (
                    definition.record.iter_instructions(definition.stream.data)
                    if definition
                    else ()
                )
            )
        return self._codes[number]

    def gives(self, number: int) -> bool:
        """Whether a function has a value for whoever calls it."""
        return bool(self._opcodes(number) & {0x2D, 0x32})

    def says(self, number: int, seen: frozenset[int] = frozenset()) -> bool:
        """Whether somebody speaks in a function, or in one that it calls."""
        if number in seen or number in self.helpers:
            return False
        if 0x33 in self._opcodes(number):
            return True
        if self._definition(number) is None:
            return False
        seen |= {number}
        return any(self.says(called, seen) for called in self._calls(number))

    def function(self, number: int) -> Optional[_Function]:
        if number not in self._read:
            definition = self._definition(number)
            if definition is None:
                return None
            # What a variable stands for shows only once the whole function is read.
            first = _Function(self, number, definition)
            self._read[number] = _Function(
                self, number, definition, first.sets, first.early
            )
        return self._read[number]

    def _whole(self, number: int, inside: tuple[int, ...] = ()) -> list[Row]:
        """The lines of a function, with those of the short ones it calls."""
        function = self.function(number)
        rows: list[Row] = []
        for row in function.rows if function else ():
            called = -1
            if row.to is not None and row.to % _PLACES == 0:
                called = row.to // _PLACES
            if called >= 0 and called not in (number, *inside):
                other = self.function(called)
                if other is not None and not other.asks and not other.takes:
                    more = self._whole(called, (number, *inside))
                    if len(more) <= _SHORT:
                        whose = self._name(called)
                        rows += [
                            replace(
                                line,
                                depth=line.depth + row.depth,
                                at=row.at,
                                who=_spoken_by(line.who, row.who, whose),
                            )
                            for line in more
                        ]
                        continue
            rows.append(replace(row))
        return rows


def _spoken_by(who: str, caller: str, whose: str) -> str:
    """Who speaks in a function that is called where *caller* does and is *whose*."""
    return caller if who == _CALLER else who or whose


def _called(externs: Sequence[int], one: U7UsecodeInstruction) -> int:
    """The number of the function an instruction calls."""
    number = one.operands[0]
    if one.opcode == 0x24:
        return externs[number] if number < len(externs) else -1
    return number


class _Function:
    """One function, read from its first instruction to its last."""

    def __init__(
        self,
        reader: TalkReader,
        number: int,
        definition: U7UsecodeDefinition,
        found: Mapping[int, Sequence[_Value]] = {},
        early: Collection[int] = (),
    ) -> None:
        self.reader, self.number, self.words = reader, number, reader.words
        self.record, self.data = definition.record, definition.stream.data
        self.owner = self.words.owners.get(number % _ORIGINAL)
        self.look = reader.looks.get(number % _ORIGINAL)
        self.takes = self.record.num_args
        self.asks = self.says = False
        self.out = TalkLines()
        self.stack: list[_Value] = []
        self.held = ""
        """What is put together to be said."""
        self.faces: list[Optional[str]] = [_CALLER, None]
        """Who is shown on either side, as :attr:`titan.texts.Line.who` has it."""
        self.slot = 0
        self.comes: dict[int, list[tuple[_Faces, bool]]] = {}
        """For the places that are jumped to, who is shown then, and whether that's because
        something isn't so."""
        self.left = False
        """Whether the script doesn't go on from the last instruction to the next."""
        self.found = found
        self.loops: list[int] = []
        self.choices: tuple[_Value, ...] = ()
        """The answers one was asked to choose from last, for a choice that is a number."""
        body = [
            one for one in self.record.iter_instructions(self.data) if not one.truncated
        ]
        self.known: dict[int, _Value] = {}
        """What the variables are that never get anything else."""
        self.sets: dict[int, list[_Value]] = {}
        """What each of them gets in the function."""
        self.early: set[int] = set()
        """Which are looked at before they get anything."""
        changed = {one.operands[0] for one in body if one.opcode == 0x46}
        self.once = {
            number
            for number, values in found.items()
            if len({what.text for what in values}) == 1
            and not values[0].keep
            and number not in changed
            and number not in early
        }
        self.kinds = {}
        for number, values in found.items():
            kinds = {what.kind for what in values if what.kind or what.number is None}
            if len(kinds) == 1:
                self.kinds[number] = kinds.pop()
        for index, one in enumerate(body):
            self.reach(one.code_offset)
            self.do(one, body[index + 1] if index + 1 < len(body) else None)
        self.flush()
        self.rows = self.out.rows

    # -- Where a line is

    def place(self, offset: int) -> int:
        return self.number * _PLACES + offset

    def reach(self, offset: int) -> None:
        for place in sorted(place for place in self.comes if place <= offset):
            self.flush()
            ways = self.comes.pop(place)
            if not self.left:
                ways.append((self.shown, False))
            # Where these don't agree, what is only so sometimes doesn't count, unless nobody
            # is shown without it; else who was there in the lines right before.
            skipping = [shown for shown, skips in ways if skips]
            shown = skipping[0] if skipping else ways[-1][0]
            if shown[:2] in _NOBODY:
                some = [other for other, _ in ways if other[:2] not in _NOBODY]
                shown = some[-1] if some else shown
            self.faces, self.slot, self.left = list(shown[:2]), shown[2], False
        self.out.reach(self.place(offset))

    def until(self, offset: int) -> None:
        self.leave(offset, True)
        self.out.until(self.place(offset))

    @property
    def shown(self) -> _Faces:
        return self.faces[0], self.faces[1], self.slot

    def leave(self, to: int, skips: bool = False) -> None:
        """The script can go on at the place *to*."""
        self.comes.setdefault(to, []).append((self.shown, skips))

    @property
    def who(self) -> str:
        """Who speaks, where that isn't whose function it is."""
        return self.faces[self.slot] or ""

    def speaker(self, who: _Value, seen: frozenset[int] = frozenset()) -> str:
        """The same for somebody the script names."""
        number = who.who
        if number is None and who.number is not None:
            # Mods write the number without its minus, too: the engine takes both.
            number = abs(who.number) or -_AVATAR
        if number is not None:
            mine = number in (self.owner, self.look)
            return "" if mine else self.words.face(number)
        if who.text == _ITSELF:
            return ""
        if who.kind == "companion":
            return _COMPANION
        variable = _VARIABLE.fullmatch(who.text)
        values = who.picks or ()
        if variable and int(variable[1]) not in seen:
            seen |= {int(variable[1])}
            values = self.found.get(int(variable[1]), ())
        names = {self.speaker(one, seen) for one in values if one.number != 0}
        return names.pop() if len(names) == 1 else _SOMEONE

    def flush(self) -> None:
        """What has been put together is on the page."""
        if self.held:
            self.out.say(_plain(self.held), self.who)
            self.held = ""

    # -- Values

    def text(self, offset: int) -> str:
        start = self.record.data_offset + offset
        end = self.data.find(
            b"\0", start, self.record.data_offset + self.record.data_size
        )
        return self.data[start:end].decode("cp437") if end >= 0 else ""

    def pop(self) -> _Value:
        return self.stack.pop() if self.stack else _Value("?")

    def variable(self, number: int) -> _Value:
        if number in self.known:
            return self.known[number]
        if number not in self.sets:
            self.early.add(number)
        if number < self.takes and number not in self.sets:
            return _Value(f"value {number + 1}")
        return _Value(f"#{number}", kind=self.kinds.get(number, ""))

    def person(self, what: _Value) -> str:
        """Somebody or something, as the engine takes them: a person's number is negative."""
        if what.who is not None:
            return self.words.person(what.who)
        number = what.number
        if number is None:
            return what.text
        if number in _CONTAINERS:
            return _CONTAINERS[number]
        return self.words.person(-number) if number < 0 else f"thing {number}"

    def shape(self, what: _Value, frame: Optional[_Value] = None) -> str:
        number = what.number
        if number is None:
            return f"thing {what.inner}"
        if number == _ANY:
            return "anything"
        shown = frame.number if frame is not None and frame.number else 0
        return self.words.shape(number, max(shown, 0)) or f"shape {number}"

    def things(self, count: _Value, shape: _Value, frame: _Value) -> str:
        many = "all" if count.number == _ANY else count.inner
        return f"{many} {self.shape(shape, frame)}"

    def quoted(self, what: _Value) -> str:
        if what.said is not None:
            words = _plain(what.said).strip()
            return words if words.startswith('"') else f'"{words}"'
        return what.text

    # -- Instructions

    def do(
        self, one: U7UsecodeInstruction, following: Optional[U7UsecodeInstruction]
    ) -> None:
        code, stack, out = one.opcode, self.stack, self.out
        short = code & 0x7F if code >= 0x82 and code != 0xBF else code
        value = one.operands[0] if one.operands else 0
        end = one.code_offset + len(one.raw)
        if short == 0x1D:
            said = self.text(value)
            stack.append(_Value(f'"{said}"', said=said))
        elif short == 0x1F:
            number = _signed(value, 32 if code & 0x80 else 16)
            stack.append(_Value(str(number), number))
        elif code == 0x44:
            stack.append(_Value(str(value), value))
        elif code in (0x13, 0x14):
            stack.append(_Value("yes" if code == 0x13 else "no", int(code == 0x13)))
        elif code == 0x21:
            stack.append(self.variable(value))
        elif code == 0x3E:
            stack.append(_Value(_ITSELF, who=self.owner))
        elif code == 0x48:
            stack.append(_Value("the event", kind="event"))
        elif code == 0x42:
            name = self.flag(value)
            stack.append(_Value(f"{name} is on", no=f"{name} is off"))
        elif code == 0x43:
            self.set_flag(value, self.pop())
        elif code == 0x12:
            self.assign(value, self.pop())
        elif code in _COMPARES:
            right, left = self.pop(), self.pop()
            stack.append(self.compared(left, _COMPARES[code], right))
        elif code in _SUMS:
            right, left = self.pop(), self.pop()
            stack.append(self.sum(left, code, right))
        elif code in (0x0E, 0x0F):
            right, left = self.pop(), self.pop()
            stack.append(
                _value(both(left, right) if code == 0x0E else either(left, right))
            )
        elif code == 0x10:
            what = self.pop()
            stack.append(_Value(what.denied, no=what.condition, joined=what.joined))
        elif code == 0x30:
            items, what = self.pop(), self.pop()
            text = f"{self.quoted(what)} is one of {items.inner}"
            stack.append(_Value(text, no=text.replace(" is one", " is not one", 1)))
        elif code == 0x1E:
            self.array(value)
        elif code == 0x4A:
            self.append()
        elif code == 0x26:
            stack.append(self.item(self.variable(value), self.pop()))
        elif code == 0x46:
            index, what = self.pop(), self.pop()
            name = f"{self.variable(value).inner}[{index.text}]"
            self.does(f"{name} = {self.quoted(what)}")
        elif short == 0x1C:
            self.held += self.text(value)
        elif code == 0x2F:
            self.held += self.spoken(self.variable(value))
        elif code == 0x33:
            self.says = True
            self.held += "\n"
            self.flush()
        elif short == 0x07:
            count, offset = one.operands
            words = [self.pop() for _ in range(count)][::-1]
            self.answer(", ".join(self.offered(word) for word in words))
            self.until(end + _signed(offset, 32 if code & 0x80 else 16))
        elif short == 0x31:
            self.answer("anything else")
            self.until(end + _signed(one.operands[1], 32 if code & 0x80 else 16))
        elif short == 0x05:
            what = self.pop()
            self.flush()
            out.add("when", _when(what))
            self.until(end + _signed(value, 32 if code & 0x80 else 16))
        elif short == 0x06:
            self.jump(end + _signed(value, 32 if code & 0x80 else 16), following)
        elif short == 0x04:
            self.asks = True
            self.loops.append(one.code_offset)
        elif short == 0x02:
            _, _, each, items = one.operands[:4]
            self.flush()
            out.add("when", f"for each #{each} of {self.variable(items).text}")
            self.until(end + _signed(one.operands[4], 32 if code & 0x80 else 16))
        elif code == 0x3F:
            self.does("the conversation ends")
        elif code in (0x24, 0x47, 0x52, 0xA4, 0xC7):
            number = _called(self.record.externs, one)
            self.call(number + _ORIGINAL if code == 0x52 else number, following)
        elif code in (0x38, 0x39):
            self.call_engine(one)
        elif code == 0x2D:
            what = self.pop()
            if not self.asks:
                self.does(f"gives back {self.quoted(what)}")
        elif code in (0x25, 0x2C) and following is not None and out.depth:
            self.does("nothing more")
        if code in _LEAVES:
            self.flush()
            self.left = True

    def item(self, what: _Value, index: _Value) -> _Value:
        """One of what is in an array; the first is number 1."""
        items, number = what.items, index.number
        if items is None:
            return _Value(f"{what.inner}[{index.text}]")
        if number is not None:
            return items[number - 1] if 0 < number <= len(items) else _Value("nothing")
        some = ", ".join(map(self.quoted, items[:3])) + ("…" if len(items) > 3 else "")
        return _Value(f"number {index.text} of ({some})", picks=items)

    def answer(self, words: str) -> None:
        self.flush()
        self.out.add("asked", words)

    def does(self, text: str) -> None:
        self.flush()
        if text:
            self.out.add("does", text)

    def jump(self, to: int, following: Optional[U7UsecodeInstruction]) -> None:
        """What isn't so ends with a jump over what is so otherwise. One back to the question
        isn't worth saying: that's where every answer leads."""
        out = self.out
        here = out.at - self.place(0)
        self.flush()
        if to > here:
            self.leave(to)
        self.left = True
        if following is None or to in self.loops:
            return
        if to <= here:
            if not any(start <= to for start in self.loops):
                self.does("and again" if out.depth == 0 else "")
            return
        depth = out.depth
        start = following.code_offset
        asked = next(
            (row.role for row in reversed(out.rows) if row.depth == depth - 1), ""
        )
        self.reach(start)
        if out.depth < depth and asked == "when" and to > start:
            out.add("when", OTHERWISE)
            out.until(self.place(to))
        elif to > start:
            level, out.depth = out.depth, depth
            out.go(self.place(to))
            out.depth = level

    def assign(self, number: int, what: _Value) -> None:
        self.sets.setdefault(number, []).append(what)
        if number in self.once:
            self.known[number] = what
        elif what.text != "?":
            self.does(f"#{number} = {self.quoted(what)}")

    def compared(self, left: _Value, how: str, right: _Value) -> _Value:
        if right.kind not in ("", "companion") and not left.kind:
            left, right = right, left
            how = {">": "<", "<": ">", ">=": "<=", "<=": ">="}.get(how, how)
        number = right.number
        if left.kind == "event" and number is not None and how in ("is", "is not"):
            person = self.owner is not None
            words = (_PERSON_EVENTS if person else {}).get(number) or _EVENTS.get(
                number
            )
            if words and how == "is":
                return _Value(f"when {words}", no=f"not when {words}")
        if number is not None:
            words = self.meaning(left.kind, number)
            given = left.kind == "companion" or left.text.startswith("value ")
            if given and _ANY < number < 0:
                words = self.person(right)
            if words:
                right = _Value(words)
        elif right.said is not None:
            right = _Value(self.quoted(right))
        return _value(compare(left, how, right))

    def meaning(self, kind: str, number: int) -> str:
        """A number in words."""
        if kind == "schedule":
            return _schedule(number)
        if kind == "hours":
            return f"{number * 3}:00 to {number * 3 + 3}:00"
        if kind == "alignment":
            return ALIGNMENT_NAMES.get(number, "")
        if kind == "choice":
            known = 0 < number <= len(self.choices)
            return self.quoted(self.choices[number - 1]) if known else ""
        results = _RESULTS.get(kind, ())
        return results[number] if 0 <= number < len(results) else ""

    def sum(self, left: _Value, code: int, right: _Value) -> _Value:
        if left.said is not None and right.said is not None and code == 0x09:
            said = left.said + right.said
            return _Value(f'"{said}"', said=said)
        if code == 0x09 and (left.said is not None or right.said is not None):
            said = self.spoken(left) + self.spoken(right)
            return _Value(f'"{said}"', said=said)
        if code == 0x0A and left.number == 0 and right.number is not None:
            return _Value(str(-right.number), -right.number)
        text = f"{left.inner} {_SUMS[code]} {right.inner}"
        return _Value(text, joined=True, keep=left.keep or right.keep)

    def array(self, count: int) -> None:
        items = tuple(self.pop() for _ in range(count))
        self.stack.append(self.listed(items))

    def listed(self, items: tuple[_Value, ...]) -> _Value:
        return _Value(
            ", ".join(map(self.quoted, items)) or "nothing", items=items, joined=True
        )

    def append(self) -> None:
        """One more in an array."""
        right, left = self.pop(), self.pop()
        if left.items is not None or right.items is not None:
            ends = (left.items or (left,)) + (right.items or (right,))
            self.stack.append(self.listed(ends))
        else:
            self.stack.append(_Value(f"{left.text}, {right.text}", joined=True))

    def flag(self, number: int) -> str:
        known = self.words.flags.get(number)
        return f"flag {number} ({known})" if known else f"flag {number}"

    def set_flag(self, number: int, what: _Value) -> None:
        how = {0: "off", 1: "on"}.get(what.number if what.number is not None else -1)
        name = self.flag(number)
        self.does(f"turns {how} {name}" if how else f"{name} = {what.text}")

    def spoken(self, what: _Value) -> str:
        """*what* in the middle of what is said."""
        if what.said is not None:
            return what.said
        if what.number is not None:
            return str(what.number)
        return what.text if what.text.startswith("[") else f"[{what.text}]"

    def offered(self, what: _Value) -> str:
        return _plain(what.said).strip() if what.said is not None else what.text

    # -- Calls

    def call(self, number: int, following: Optional[U7UsecodeInstruction]) -> None:
        reader = self.reader
        known = reader.helpers.get(number)
        definition = reader._definition(number)
        given = [
            self.pop() for _ in range(definition.record.num_args if definition else 0)
        ][::-1]
        if known is not None:
            self.done(_WORDS[known](self, *_filled(given, _WORDS[known])))
            return
        name = self.words.function(number % _ORIGINAL)
        if 0 < len(given) < 4:
            name += f" ({', '.join(map(self.argument, given))})"
        says, gives = reader.says(number), reader.gives(number)
        if says:
            self.flush()
            self.out.go(number * _PLACES)
            self.out.rows[-1].who = self.who
        elif not gives:
            self.does(f"runs {name}")
        if gives:
            self.stack.append(_Value("what that gives" if says else name))

    def argument(self, what: _Value) -> str:
        """What a function is given; most numbers under 0 are people."""
        number = what.number
        if number is not None and _ANY < number < 0:
            return self.person(what)
        return self.quoted(what)

    def call_engine(self, one: U7UsecodeInstruction) -> None:
        count = one.intrinsic_arg_count or 0
        given = [self.pop() for _ in range(count)]
        does = _WORDS.get(self.reader.engine.get(one.intrinsic_id or 0, "unknown"))
        if does is None:
            if one.opcode == 0x38:
                self.stack.append(_Value(f"engine function {one.intrinsic_id:02X}"))
            else:
                self.does(f"engine function {one.intrinsic_id:02X}")
            return
        done = does(self, *_filled(given, does))
        if one.opcode == 0x38:
            self.done(
                done if isinstance(done, (_Value, tuple)) else (done, _Value("?"))
            )
        elif isinstance(done, tuple):
            self.does(done[0])
        elif isinstance(done, str):
            self.does(done)

    def done(self, what: _Done) -> None:
        """*what* a call did, and what it gives back."""
        does, gives = what if isinstance(what, tuple) else ("", what)
        if isinstance(gives, str):
            self.does(gives)
            return
        self.does(does)
        self.stack.append(gives)

    # -- What the engine does that a conversation shows

    def face(self, who: _Value, slot: int = 0) -> str:
        self.flush()
        self.slot = slot
        self.faces[slot] = self.speaker(who)
        return ""

    def gone(self, slot: int) -> str:
        self.flush()
        self.faces[slot] = None
        if self.slot == slot and self.faces[1 - slot] is not None:
            self.slot = 1 - slot
        return ""

    def turn(self, slot: _Value) -> str:
        self.flush()
        self.slot = 1 if slot.number == 1 else 0
        return ""

    def offers(self, what: _Value) -> str:
        self.flush()
        self.asks = True
        words = what.items if what.items is not None else (what,)
        self.out.add("offers", ", ".join(filter(None, map(self.offered, words))))
        return ""

    def barks(self, who: _Value, what: _Value) -> str:
        return f"{self.person(who)} calls out {self.quoted(what)}"

    def script(self, who: _Value, script: _Value) -> str:
        """A script moves somebody; of that, only what they call out is worth telling."""
        items = script.items or ()
        said = [
            item
            for before, item in zip(items, items[1:])
            if item.said is not None and before.number == _BARK
        ] or [item for item in items if item.said is not None]
        return "; ".join(self.barks(who, item) for item in said)


_Done = Union[str, _Value, tuple[str, _Value]]
_Faces = tuple[Optional[str], Optional[str], int]
"""Who is shown on either side, and which of them speaks."""
_NOBODY = ((None, None), (_CALLER, None))


def _filled(given: Sequence[_Value], does: Callable[..., _Done]) -> list[_Value]:
    """As many values as *does* takes."""
    takes = does.__code__.co_argcount - 1
    return [*given, *[_Value("?")] * takes][:takes]


def _value(what: Expr) -> _Value:
    return _Value(what.text, what.number, what.no, what.joined)


def _signed(value: int, bits: int) -> int:
    return value - (1 << bits) if value >> (bits - 1) & 1 else value


def _when(what: _Value) -> str:
    said = what.condition
    return said if said.startswith("when ") else f"if {said}"


def _schedule(number: int) -> str:
    return SCHEDULE_TYPE_NAMES.get(number, f"activity {number}").replace("_", " ")


def _plain(text: str) -> str:
    """*text* without the marks for the game: ``~`` starts a paragraph, ``*`` waits for a
    click, and ``^`` makes the next letter a capital one."""
    return text.translate(_MARKS)


def _is(text: str, no: str) -> _Value:
    return _Value(text, no=no)


def _state(who: str, state: str) -> _Value:
    return _is(f"{who} is {state}", f"{who} is not {state}")


def _marked(what: _Value) -> str:
    return _FLAGS.get(
        what.number if what.number is not None else -1, f"marked {what.text}"
    )


def _stat(what: _Value) -> str:
    number = what.number
    if number is not None and 0 <= number < len(_STATS):
        return _STATS[number]
    return f"property {what.text}"


def _change(what: _Value) -> str:
    """What is added to a number."""
    if what.number is not None and what.number < 0:
        return f"- {-what.number}"
    return f"+ {what.inner}"


def _count(f: _Function, who: _Value, shape: _Value, q: _Value, frame: _Value) -> _Done:
    return _Value(f"how many {f.shape(shape, frame)} {f.person(who)} has")


def _gets(f: _Function, who: str, n: _Value, shape: _Value, frame: _Value) -> _Done:
    things = f.things(n, shape, frame)
    return f"{who} gets {things}", _is(f"{who} can carry it", f"{who} can't carry it")


def _loses(f: _Function, who: str, n: _Value, shape: _Value, frame: _Value) -> _Done:
    things = f.things(n, shape, frame)
    return f"{who} loses {things}", _is(f"{who} had it", f"{who} didn't have it")


def _name(f: _Function, who: _Value) -> _Done:
    number = who.who if who.who is not None else who.number
    if number is not None and number in (_AVATAR, -_AVATAR):
        return _Value("[player]")
    named = f.person(who) if number is not None and number < 0 else ""
    return _Value(f"[{named or 'name'}]", said=named or None)


def _somebody(f: _Function, who: _Value) -> _Done:
    """The person themselves; the engine tells a number from the one it stands for."""
    number = who.number
    if number is not None and number < 0 and number not in _CONTAINERS:
        return _Value(f.person(who), number, who=-number)
    return _Value(f.person(who), number, who=who.who)


def _near(f: _Function, what: str, shape: _Value) -> _Done:
    number = shape.number
    if number is not None and number < 0:
        return _Value(f"{what} person")
    return _Value(f"{what} {f.shape(shape)}")


def _price(f: _Function, words: str, *given: _Value) -> _Done:
    """What a helper puts together for a shop: of *words*, each number is one of *given*.
    Where these are for whatever one has chosen, that's a sentence for each."""
    longest = max(len(one.picks or ()) for one in given)
    said = []
    for number in range(longest or 1):
        values = [
            one.picks[number] if one.picks and number < len(one.picks) else one
            for one in given
        ]
        if longest and values[1].number == 0:
            continue  # that's for "nothing"
        if values[2].number == 1:
            words = words.replace("costs", "cost")
        text = "".join(
            f.spoken(values[int(one)]) if one.isdigit() else one for one in words
        )
        said.append(text[:1].upper() + text[1:])
    return _Value('"' + " ".join(said) + '"', said="~".join(said))


def _sale(f: _Function, *given: _Value) -> _Done:
    return "the shop sells it", _Value("how it goes", kind="sale", keep=True)


def _which(f: _Function, what: _Value) -> _Done:
    f.choices = what.items or ()
    return f.offers(what), _Value("the number of the answer", kind="choice", keep=True)


def _says(f: _Function, what: _Value, who: _Value) -> _Done:
    """Somebody says something in between."""
    f.flush()
    f.says = True
    said = [what] if what.items is None else what.items
    f.out.say("\n".join(_plain(f.spoken(one)) for one in said), f.speaker(who))
    return ""


def _companion(f: _Function, player: _Value, party: _Value) -> _Done:
    """One of the party says something, or is only looked for."""
    who = _Value("who says it", kind="companion", keep=True)
    said = party if party.said else player
    return "" if said.number == 0 else _says(f, said, who), who


def _trains(which: str) -> Callable[..., _Done]:
    def words(f: _Function, times: _Value, who: _Value) -> _Done:
        more = f", {times.text} times" if times.number != 1 else ""
        return f"{f.person(who)} trains {which}{more}"

    return words


_WORDS: Mapping[str, Callable[..., _Done]] = {
    "": lambda f: "",
    # What the conversation itself is made of.
    "face": lambda f, who: f.face(who),
    "face 0": lambda f, who: f.face(who),
    "face 1": lambda f, who: f.face(who, 1),
    "face gone": lambda f, who: f.gone(f.slot),
    "face 0 gone": lambda f: f.gone(0),
    "face 1 gone": lambda f: f.gone(1),
    "turn": lambda f, slot: f.turn(slot),
    "offer": lambda f, what: f.offers(what),
    "choice": lambda f: _Value("the answer"),
    "number": lambda f, low, high: _Value(
        f"a number from {low.text} to {high.text}", keep=True
    ),
    "bark": lambda f, who, what: f.barks(who, what),
    "script": lambda f, who, script: (f.script(who, script), _Value("a script")),
    "ask yes": lambda f: _is("the answer is yes", "the answer is no"),
    "ask one of": lambda f, what: (f.offers(what), _Value("the answer", keep=True)),
    "ask which": _which,
    "ask who": lambda f: (
        f.offers(_Value("everyone in the party, nobody")),
        _Value("the one chosen", keep=True),
    ),
    "says": _says,
    "says far off": lambda f, what, who: f.barks(who, what),
    "someone says": lambda f, how, player, party, who: _companion(f, player, party),
    "later bark": lambda f, wait, what, who: f.barks(who, what),
    "fitting bark": lambda f, who: f"{f.person(who)} calls out something fitting",
    "insult": lambda f, before: _Value("[an insult]", keep=True),
    # Trainers and shops.
    "may train": lambda f, a, who: _Value(
        f"what the trainer finds of {f.person(who)}", kind="training"
    ),
    "trains strength": _trains("strength"),
    "trains dexterity": _trains("dexterity"),
    "trains intelligence": _trains("intelligence"),
    "trains combat": _trains("combat"),
    "trains magic": _trains("magic"),
    "price": lambda f, a, b, c, d, e: _price(f, "43 costs 1 gold0.", a, b, c, d, e),
    "sells": lambda f, a, b, c, d, e: _price(
        f, "To sell 43 for 1 gold0.", a, b, c, d, e
    ),
    "sale": _sale,
    "spell sale": lambda f: _Value("how it goes", kind="spell sale", keep=True),
    "haggles": lambda f: _Value("what they agree on", keep=True),
    # Who is there.
    "person": _somebody,
    "name": _name,
    "player": lambda f: _Value("[player]"),
    "title": lambda f: _Value("[milord or milady]"),
    "is woman": lambda f: _is("the player is a woman", "the player is a man"),
    "is near": lambda f, who: _state(f.person(who), "near"),
    "is dead": lambda f, who: _state(f.person(who), "dead"),
    "is person": lambda f, who: _is(
        f"{f.person(who)} is a person", f"{f.person(who)} is no person"
    ),
    "party": lambda f: _Value("the party"),
    "party has": lambda f, frame: _Value(
        f"the {f.shape(_Value('955', 955), frame)} of the party"
    ),
    "joins": lambda f, who: f"{f.person(who)} joins the party",
    "leaves": lambda f, who: f"{f.person(who)} leaves the party",
    "medallion": lambda f: _is(
        "the player wears the Fellowship's medallion",
        "the player doesn't wear the Fellowship's medallion",
    ),
    "activity": lambda f, who: _Value(f"what {f.person(who)} does", kind="schedule"),
    "set activity": lambda f, who, what: (
        f"{f.person(who)} starts to {_schedule(what.number) if what.number is not None else what.text}"
    ),  # fmt: skip
    "set schedule": lambda f, who: f"{f.person(who)} has another day from now on",
    "old schedule": lambda f, who: f"{f.person(who)} has their old day again",
    "alignment": lambda f, who: _Value(
        f"the side of {f.person(who)}", kind="alignment"
    ),
    "set alignment": lambda f, who, what: (
        f"{f.person(who)} is {f.meaning('alignment', what.number or 0) or what.text} now"
    ),  # fmt: skip
    "fights": lambda f, who, other: f"{f.person(who)} fights {f.person(other)}",
    "fights player": lambda f: "attacks the player",
    "attacks player": lambda f, who: f"{f.person(who)} attacks the player",
    "dies": lambda f, who: f"{f.person(who)} dies",
    "gone": lambda f, who: f"{f.person(who)} is gone",
    "marked": lambda f, who, flag: _state(f.person(who), _marked(flag)),
    "mark": lambda f, who, flag: f"{f.person(who)} is {_marked(flag)} now",
    "unmark": lambda f, who, flag: f"{f.person(who)} isn't {_marked(flag)} any more",
    "stat": lambda f, who, which: _Value(f"the {_stat(which)} of {f.person(who)}"),
    "add stat": lambda f, who, which, n: (
        f"the {_stat(which)} of {f.person(who)} {_change(n)}",
        _Value("done"),
    ),
    "stat of": lambda f, which, who: _Value(f"the {_stat(which)} of {f.person(who)}"),
    "add stat of": lambda f, n, which, who: (
        f"the {_stat(which)} of {f.person(who)} {_change(n)}"
    ),
    "heals": lambda f, n, who: f"{f.person(who)} is healed by {n.text}",
    "hurt": lambda f, who, n, how: f"{f.person(who)} is hurt by {n.text}",
    "way to fight": lambda f, who: _Value(f"how {f.person(who)} fights"),
    "foe": lambda f, who: _Value(f"whom {f.person(who)} fights"),
    "holds": lambda f, who, where: _Value(
        f"what {f.person(who)} holds in place {where.text}"
    ),
    "alive": lambda f, who: f"{f.person(who)} comes back to life",
    "body": lambda f, who: _Value(f"the body of {f.person(who)}"),
    "comes": lambda f, who: (f"{f.person(who)} comes to the player", _Value("done")),
    "new day": lambda f, what, y, x, who: (
        f"{f.person(who)} will {_schedule(what.number) if what.number is not None else what.text} from now on"
    ),  # fmt: skip
    "stage": lambda f, who: _Value(f"the stage of {f.person(who)}"),
    "set stage": lambda f, who, n: f"the stage of {f.person(who)} = {n.text}",
    "looks like": lambda f, who, shape: f"{f.person(who)} looks like {f.shape(shape)}",
    "experience": lambda f, n: f"everyone in the party gets {n.text} experience",
    # What there is.
    "count": _count,
    "at least": lambda f, frame, q, shape, n, who: _is(
        f"{f.person(who)} has {f.things(n, shape, frame)}",
        f"{f.person(who)} doesn't have {f.things(n, shape, frame)}",
    ),
    "party gets": lambda f, n, shape, q, frame: _gets(f, "the party", n, shape, frame),
    "party loses": lambda f, n, shape, q, frame: _loses(
        f, "the party", n, shape, frame
    ),
    "gets": lambda f, who, n, shape, q, frame: _gets(f, f.person(who), n, shape, frame),
    "loses": lambda f, who, n, shape, q, frame: _loses(
        f, f.person(who), n, shape, frame
    ),
    "carried": lambda f, who, shape, q, frame: _Value(
        f"the {f.shape(shape, frame)} of {f.person(who)}"
    ),
    "has": lambda f, who, shape, q, frame: _Value(
        f"the {f.shape(shape, frame)} of {f.person(who)}"
    ),
    "nearby": lambda f, item, shape: _near(f, "a nearby", shape),
    "nearest": lambda f, item, shape: _near(f, "the nearest", shape),
    "new": lambda f, shape: _Value(f"a new {f.shape(shape)}"),
    "give new": lambda f, who: (f"{f.person(who)} gets it", _Value("done")),
    "frame": lambda f, what: _Value(f"the frame of {f.person(what)}"),
    "set frame": lambda f, what, n: f"the frame of {f.person(what)} = {n.text}",
    "quality": lambda f, what: _Value(f"the quality of {f.person(what)}"),
    "set quality": lambda f, what, n: (
        f"the quality of {f.person(what)} = {n.text}",
        _Value("done"),
    ),
    "shape": lambda f, what: _Value(f"the shape of {f.person(what)}"),
    "place": lambda f, what: _Value(f"the place of {f.person(what)}"),
    "move": lambda f, what, to: f"{f.person(what)} goes to {to.text}",
    "distance": lambda f, a, b: _Value(
        f"how far it is from {f.person(a)} to {f.person(b)}"
    ),
    "close": lambda f, a, b: _is(
        f"{f.person(a)} is close to {f.person(b)}",
        f"{f.person(a)} is not close to {f.person(b)}",
    ),
    "without": lambda f, what, one: _Value(f"{what.text}, but not {one.text}"),
    "without place": lambda f, place, what: _Value(
        f"{what.text}, but not number {place.text}"
    ),
    "index": lambda f, what, one: _Value(f"where {one.text} is among {what.text}"),
    "all nearby": lambda f, item, shape: _Value(f"all {f.shape(shape)} nearby"),
    "region": lambda f: _Value("the region the player is in"),
    "marker": lambda f: _Value("something hidden the player carries"),
    "free": lambda f: _is("there is room", "there is no room"),
    "spell": lambda f, spell: (
        f"spell {spell.text} is put in the spellbook",
        _is("there was room for it", "it was there before"),
    ),
    "track": lambda f: _Value("the speech"),
    "clicked": lambda f: _Value("what the player points at"),
    "size": lambda f, what: _Value(f"how many there are of {what.inner}"),
    # The world.
    "random": lambda f, low, high: _Value(
        f"a random number from {low.text} to {high.text}", keep=True
    ),
    "random to": lambda f, high: _Value(
        f"a random number from 1 to {high.text}", keep=True
    ),
    "part of day": lambda f: _Value("the time", kind="hours"),
    "hour": lambda f: _Value("the hour"),
    "minute": lambda f: _Value("the minute"),
    "timer": lambda f, n: _Value(f"the hours since time {n.text} was noted"),
    "set timer": lambda f, n: f"notes the time as time {n.text}",
    "later": lambda f, n: f"time goes on by {n.text}",
    "end": lambda f: "the game ends",
    "plain": lambda f: "",
}
"""What the engine and the helpers do, in words: what an instruction gets, the first value
first, and what happens or what it gives back."""

_ENGINE: Mapping[str, Mapping[int, str]] = {
    "bg": {
        0x00: "random to",
        0x01: "script",
        0x02: "script",
        0x03: "face",
        0x04: "face gone",
        0x05: "offer",
        0x06: "plain",
        0x07: "plain",
        0x08: "plain",
        0x09: "plain",
        0x0A: "choice",
        0x0B: "choice",
        0x0C: "number",
        0x0E: "nearest",
        0x0F: "plain",
        0x10: "random",
        0x11: "shape",
        0x12: "frame",
        0x13: "set frame",
        0x14: "quality",
        0x15: "set quality",
        0x18: "place",
        0x19: "distance",
        0x1B: "person",
        0x1C: "activity",
        0x1D: "set activity",
        0x1E: "joins",
        0x1F: "leaves",
        0x20: "stat",
        0x21: "add stat",
        0x23: "party",
        0x24: "new",
        0x25: "plain",
        0x26: "plain",
        0x27: "name",
        0x28: "count",
        0x29: "carried",
        0x2A: "carried",
        0x2B: "party loses",
        0x2C: "party gets",
        0x2E: "plain",
        0x2F: "is near",
        0x30: "all nearby",
        0x31: "is person",
        0x33: "clicked",
        0x35: "nearby",
        0x36: "give new",
        0x37: "is dead",
        0x38: "hour",
        0x39: "minute",
        0x3A: "person",
        0x3B: "part of day",
        0x3C: "alignment",
        0x3D: "set alignment",
        0x3E: "move",
        0x3F: "gone",
        0x40: "bark",
        0x41: "fights",
        0x45: "plain",
        0x49: "dies",
        0x51: "alive",
        0x52: "spell",
        0x53: "plain",
        0x59: "plain",
        0x5A: "is woman",
        0x5C: "plain",
        0x5D: "plain",
        0x5E: "size",
        0x65: "timer",
        0x66: "set timer",
        0x67: "medallion",
        0x69: "track",
        0x6F: "gone",
        0x71: "hurt",
        0x75: "end",
        0x78: "later",
        0x7C: "fights player",
        0x7E: "plain",
        0x85: "free",
        0x86: "plain",
        0x88: "marked",
        0x89: "mark",
        0x8A: "unmark",
        0x8C: "plain",
        0x8D: "party",
        0x91: "plain",
        0xA3: "body",
    },
    "si": {
        0x00: "random to",
        0x01: "script",
        0x02: "script",
        0x03: "face",
        0x04: "face gone",
        0x05: "face 0",
        0x06: "face 1",
        0x07: "face 0 gone",
        0x08: "face 1 gone",
        0x09: "turn",
        0x0C: "offer",
        0x0D: "plain",
        0x0E: "plain",
        0x0F: "plain",
        0x10: "plain",
        0x11: "choice",
        0x12: "choice",
        0x13: "number",
        0x15: "nearest",
        0x16: "plain",
        0x17: "random",
        0x18: "shape",
        0x1A: "frame",
        0x1B: "set frame",
        0x1C: "quality",
        0x1D: "set quality",
        0x20: "place",
        0x21: "distance",
        0x23: "person",
        0x24: "activity",
        0x25: "set activity",
        0x26: "joins",
        0x27: "leaves",
        0x28: "stat",
        0x29: "add stat",
        0x2B: "party",
        0x2C: "new",
        0x2D: "new",
        0x2E: "plain",
        0x2F: "plain",
        0x30: "name",
        0x31: "count",
        0x32: "carried",
        0x33: "carried",
        0x34: "party loses",
        0x35: "party gets",
        0x36: "gets",
        0x37: "loses",
        0x39: "plain",
        0x3A: "is near",
        0x3B: "is near",
        0x3C: "all nearby",
        0x3D: "is person",
        0x3F: "clicked",
        0x40: "plain",
        0x41: "nearby",
        0x42: "give new",
        0x43: "give new",
        0x44: "is dead",
        0x45: "hour",
        0x46: "minute",
        0x47: "person",
        0x48: "part of day",
        0x49: "alignment",
        0x4A: "set alignment",
        0x4B: "move",
        0x4C: "gone",
        0x4D: "bark",
        0x4E: "plain",
        0x4F: "fights",
        0x53: "plain",
        0x57: "dies",
        0x5B: "fights",
        0x59: "plain",
        0x5A: "way to fight",
        0x5C: "foe",
        0x5E: "fights",
        0x63: "alive",
        0x65: "body",
        0x66: "spell",
        0x68: "plain",
        0x6F: "is woman",
        0x71: "plain",
        0x72: "plain",
        0x73: "size",
        0x7A: "timer",
        0x7B: "set timer",
        0x7E: "track",
        0x84: "gone",
        0x85: "plain",
        0x86: "plain",
        0x87: "hurt",
        0x8E: "later",
        0x91: "plain",
        0x98: "plain",
        0x9E: "plain",
        0x9F: "plain",
        0xA1: "plain",
        0xA3: "marked",
        0xA4: "mark",
        0xA5: "unmark",
        0xA7: "plain",
        0xA8: "plain",
        0xAA: "party",
        0xAE: "plain",
        0xB3: "looks like",
        0xB4: "old schedule",
        0xB6: "set schedule",
        0xB7: "plain",
        0xBC: "stage",
        0xBD: "set stage",
        0xBE: "holds",
        0xBF: "comes",
        0xC0: "plain",
        0xC1: "plain",
    },
}
"""The engine's functions, by number; the two games number them apart. ``"plain"`` is for what
only moves, sounds or tidies up."""

PORTRAIT_NAMES: Mapping[str, Mapping[int, str]] = {
    "bg": {
        256: "Xorinia",
        273: "Hook",
        274: "Forskis",
        275: "Abraham",
        276: "Elizabeth",
        277: "The Guardian",
        280: "Shandu",
        281: "Shanda",
        282: "Shando",
        286: "Erethian",
        288: "Adjhar",
        289: "Bollux",
        290: "Arcadion",
        291: "Arcadion",
        292: "Arcadion",
        293: "Dracothraxus",
    },
    "si": {
        256: "Arcadion",
        257: "Arcadion",
        258: "Shriash",
        262: "Insanity Bane",
        263: "Wantonness Bane",
        264: "Vasculio",
        266: "Yelinda",
        267: "Great Hierophant",
        268: "Anarchy Bane",
        270: "Pomdirgun",
        271: "pikeman",
        273: "Palos",
        274: "ranger",
        275: "pikeman",
        278: "pikeman",
        280: "Hazard",
        281: "Ernesto",
        282: "Wantonness Bane",
        284: "Chaos Hierophant",
        286: "Beatrix",
        287: "Batlin",
        288: "Insanity Bane",
        289: "Fitch",
        290: "Anarchy Bane",
        291: "Wantonness Bane",
        292: "Insanity Bane",
        293: "Dupre",
        294: "Order Serpent",
        295: "Great Earth Serpent",
        296: "The Guardian",
        298: "automaton",
        300: "Great Earth Serpent",
        301: "Boydon",
        302: "Rotoluncia",
        305: "The Fiend",
        306: "Isstanar",
        307: "Elissa",
        308: "Surok",
        309: "Tsandar",
        310: "Draxinar",
        311: "Yurel",
        312: "Rieya",
        313: "Solaria",
        314: "Drusilla",
    },
}
"""Whose the portraits are that aren't of the person with their number, for each game's
:attr:`TalkWords.portraits`: from what they say themselves, and from where they're shown."""

_HELPERS: Mapping[str, Mapping[int, str]] = {
    "bg": {
        0x8E8: "party has",
        0x8F1: "insult",
        0x8F7: "is near",
        0x8F8: "sale",
        0x8FC: "close",
        0x907: "give new",
        0x908: "player",
        0x909: "title",
        0x90A: "ask yes",
        0x90B: "ask one of",
        0x90C: "ask which",
        0x90D: "ask who",
        0x90E: "ask who",
        0x90F: "name",
        0x910: "stat of",
        0x911: "experience",
        0x912: "add stat of",
        0x914: "trains strength",
        0x915: "trains dexterity",
        0x916: "trains intelligence",
        0x917: "trains combat",
        0x918: "trains magic",
        0x91B: "price",
        0x91C: "sells",
        0x922: "may train",
        0x923: "spell sale",
        0x92A: "heals",
        0x92B: "size",
        0x92E: "fitting bark",
        0x92F: "fitting bark",
        0x931: "at least",
        0x93C: "without",
    },
    "si": {
        0x7D1: "plain",
        0x7D2: "plain",
        0x8B6: "party",
        0x942: "is near",
        0x94E: "says",
        0x94F: "says far off",
        0x943: "sale",
        0x953: "player",
        0x954: "title",
        0x955: "ask yes",
        0x956: "ask one of",
        0x957: "ask which",
        0x958: "ask who",
        0x959: "ask who",
        0x95A: "ask who",
        0x95B: "name",
        0x95C: "stat of",
        0x95D: "experience",
        0x95E: "add stat of",
        0x95F: "index",
        0x960: "trains strength",
        0x961: "trains dexterity",
        0x962: "trains intelligence",
        0x963: "trains combat",
        0x964: "trains magic",
        0x96E: "may train",
        0x96F: "spell sale",
        0x976: "heals",
        0x977: "size",
        0x97D: "at least",
        0x97F: "later bark",
        0x988: "without",
        0x98E: "party",
        0x992: "someone says",
        0x994: "region",
        0x999: "haggles",
        0x99A: "without place",
        0x9A0: "marker",
        0x9AA: "plain",
        0x9AC: "new day",
        0x9AD: "attacks player",
    },
}
"""Functions of the games that most conversations use, by number: what one does, read in its
own instructions."""
