"""Ultima VI's conversations as one reads them: who says what to which words.

:mod:`titan.u6.converse` takes a script apart; :func:`read_talk` makes it lines
(:class:`titan.texts.Line`): what is said, the words that get there, and what a conversation
checks and does, with people, things and flags by their names. Martian Dreams and Savage Empire
have the same scripts.

Values come before what is done with them: ``235 7 FLAG`` is flag 7 of person 235, whoever the
conversation is with. How many each takes, and in which order, was read in Nuvie's
``ConverseInterpret.cpp``; no code is from there.

Example::

    from titan.u6.talk import TalkWords, read_talk

    text = read_talk(disassemble(library.get_item(5)), 5, TalkWords({5: "Lord British"}))
    print(text.plain)
"""

from __future__ import annotations

__all__ = ["NUMBERS", "SPEAKER", "Script", "TalkWords", "read_talk"]

import re
from dataclasses import dataclass, field
from typing import Callable, Collection, Mapping, Optional, Sequence, Union

from titan._talk_lines import OTHERWISE, Expr, TalkLines, both, compare, either
from titan.texts import Text
from titan.u6.converse import U6ConverseInstruction, U6ConverseTextRun
from titan.u6.schedule import ACTIVITY_NAMES

Script = Sequence[Union[U6ConverseInstruction, U6ConverseTextRun]]

SPEAKER = 235
"""In a conversation, whoever it is with."""
_NOBODY = 0x8001
"""What ``OBJINPARTY`` gives where nobody has the thing."""

_WHOEVER = "whoever in the party has "

_COMPARES = {
    "GT": ">",
    "GE": ">=",
    "LT": "<",
    "LE": "<=",
    "NE": "is not",
    "EQ": "is",
}
_SUMS = {"ADD": "+", "SUB": "-", "MUL": "*", "DIV": "/"}
_STATS = {
    "EXP": "experience",
    "LVL": "level",
    "STR": "strength",
    "INT": "intelligence",
    "DEX": "dexterity",
}
_DOING = "what this person is doing"
NUMBERS: Mapping[int, str] = {
    0x0A: "the player's dexterity",
    0x0D: "the day",
    0x0E: "the player's experience",
    0x10: "the player's sex",
    0x11: "the hour",
    0x12: "the player's intelligence",
    0x14: "karma",
    0x15: "knows Gargish",
    0x16: "the month",
    0x17: "how many others of the party are near",
    0x18: "how many others are in the party",
    0x19: "the player's health",
    0x1A: "on a sacred quest",
    0x1C: "the player's strength",
    0x20: _DOING,
    0x22: "the year",
    0x23: "the answer",
}
"""The numbers Ultima VI has ready for its conversations. Those below are a conversation's
own."""
_STRINGS = {
    0x10: "how the player is addressed",
    0x17: "this person's name",
    0x19: "the player's name",
    0x1D: "the time of day",
    0x22: "[name]",
    0x23: "the answer",
}
"""The texts it has ready, which all the games number alike."""


@dataclass(frozen=True)
class TalkWords:
    """What the numbers in a conversation stand for."""

    people: Mapping[int, str] = field(default_factory=dict)
    thing: Callable[[int], str] = lambda number: ""
    """What an object is called, by its number."""
    flags: Mapping[tuple[int, int], str] = field(default_factory=dict)
    """Flags known by more than whose they are, by the person and the number."""
    marks: Mapping[str, str] = field(default_factory=dict)
    """Characters that stand for others in this game's text."""
    numbers: Mapping[int, str] = field(default_factory=lambda: NUMBERS)
    """What the game's own variables are."""
    activities: Mapping[int, str] = field(default_factory=lambda: ACTIVITY_NAMES)
    address: str = "milord or milady"
    """How the player is addressed."""
    actions: Mapping[int, str] = field(default_factory=dict)
    """What the program does for a conversation that asks for one of its actions."""
    shared: Collection[int] = ()
    """The conversations that several people have, each with a name of their own."""

    def person(self, number: int) -> str:
        if number in self.people:
            return self.people[number]
        return "the player" if number == 1 else f"person {number}"


def read_talk(script: Script, speaker: int, words: TalkWords = TalkWords()) -> Text:
    """The conversation with person *speaker*."""
    return _Reader(script, speaker, words).read()


class _Reader:
    def __init__(self, script: Script, speaker: int, words: TalkWords) -> None:
        self.speaker = speaker
        self.words = words
        self.tables: dict[int, list[str]] = {}
        """The lists of texts and numbers at the script's end, by where they are."""
        self.script = self.without_tables(script)
        self.out = TalkLines()
        self.inside: list[str] = []
        """The conditions and answers the walk is in: ``"if"`` or ``"answer"``."""
        self.who = ""
        """Who speaks, where that isn't who the conversation is with."""
        self.before: list[str] = []
        """Who spoke at the start of each of them."""
        self.gone = False
        """The conversation went on elsewhere, or ended: who speaks from here on is unknown."""
        self.target = ""
        """The variable that gets the next value."""

    def read(self) -> Text:
        jumps = {
            item.jump_target
            for item in self.script
            if isinstance(item, U6ConverseInstruction)
        }
        for item in self.script:
            self.out.at = item.offset
            if isinstance(item, U6ConverseInstruction):
                self.do(item)
                continue
            # Something may go on in the middle of what is said.
            start = item.offset
            inside = range(start + 1, start + len(item.text))
            for at in [*sorted(j for j in jumps if j in inside), inside.stop]:
                self.out.say(
                    self.plain(item.text[start - item.offset : at - item.offset]),
                    self.who,
                )
                if at in inside:
                    self.out.new_line()
                    self.out.at = start = at
        return self.out.text(person=self.speaker)

    def without_tables(self, script: Script) -> Script:
        """What a script does, up to the tables it takes some values from."""
        for item in script:
            if isinstance(item, U6ConverseInstruction):
                self.values(item)
                if item.name == "DPRINT" and not item.operands[0].is_op:
                    self.tables[item.operands[0].value] = []
        if not self.tables:
            return script
        # The script goes on after them where something jumps to.
        first, last = min(self.tables), max(self.tables)
        jumps = [i.jump_target for i in script if isinstance(i, U6ConverseInstruction)]
        end = min((j for j in jumps if j and j > last), default=None)
        for start, texts in self.tables.items():
            for item in script:
                if item.offset < start or (end is not None and item.offset >= end):
                    continue
                if not isinstance(item, U6ConverseTextRun):
                    break
                texts.append(item.text)
        return [
            item
            for item in script
            if item.offset < first or (end is not None and item.offset >= end)
        ]

    # -- Where a line is

    def enter(self, kind: str) -> None:
        self.inside.append(kind)
        self.before.append(self.who)
        self.gone = False
        self.out.depth = len(self.inside)

    def leave(self, kind: str) -> bool:
        """Out of the last *kind*, and of what is in it."""
        if kind not in self.inside:
            return False
        while True:
            before = self.before.pop()
            if self.gone:
                self.who = before
            if self.inside.pop() == kind:
                break
        self.gone = False
        self.out.depth = len(self.inside)
        return True

    # -- Statements

    def do(self, item: U6ConverseInstruction) -> None:
        name, out = item.name, self.out
        if self.gone and not self.inside:
            self.who, self.gone = "", False
        if name == "KEYWORDS":
            if self.inside and self.inside[-1] == "answer":
                self.leave("answer")
            self.who = ""
            asked = (item.text or "").strip()
            out.add("asked", "anything else" if asked == "*" else _listed(asked))
            self.enter("answer")
        elif name == "ENDANSWER":
            self.leave("answer")
        elif name == "IF":
            values = self.values(item)
            out.add("when", f"if {values[0].condition}" if values else "if")
            self.enter("if")
        elif name == "ELSE":
            if self.leave("if"):
                out.add("when", OTHERWISE)
                self.enter("if")
        elif name == "ENDIF":
            self.leave("if")
        elif name == "JUMP":
            self.jump(item.jump_target or 0)
            self.gone = True
        elif name == "SLOOK":
            out.say("You see " + self.plain(item.text or "").strip())
        elif name in ("DECL", "INPUT", "INPUTNUM", "INPUTSTR"):
            self.target = self.variable(item)
            if name != "DECL":
                what = "a number" if name == "INPUTNUM" else "an answer"
                out.add("does", f"asks for {what}: {self.target}")
        elif name == "ASSIGN":
            values = self.values(item)
            if values:
                out.add("does", f"{self.target} = {values[0].text}")
        elif name == "PORTRAIT":
            shown = self.values(item)
            number = shown[0].number if shown else None
            whose = self.speaker if number in (None, SPEAKER) else number
            self.who = "" if whose == self.speaker else self.words.person(whose or 0)
        elif name == "DPRINT":
            self.say_listed(item)
        else:
            does = self.effect(name, self.values(item))
            if does:
                out.add("does", does)
            self.gone = name == "BYE"

    def effect(self, name: str, values: list[Expr]) -> str:
        """What an instruction does to the game."""

        def who(at: int) -> str:
            return self.person(values[at])

        count = len(values)
        if name == "BYE":
            return "the conversation ends"
        if name in ("SETF", "CLEARF") and count == 2:
            how = "on" if name == "SETF" else "off"
            return f"turns {how} {self.flag(values[0], values[1])}"
        if name == "NEW" and count == 4:
            return f"{who(0)} gets {self.thing(values[1], values[2], values[3])}"
        if name == "DELETE" and count == 4:
            return f"{who(0)} loses {self.thing(values[1], values[2], values[3])}"
        if name == "GIVE" and count == 4:
            thing = self.thing(values[0], values[1], Expr("1", 1))
            return f"{who(2)} gives {who(3)} {thing}"
        if name in ("ADDKARMA", "SUBKARMA") and count:
            return f"karma {'+' if name == 'ADDKARMA' else '-'} {values[0].inner}"
        if name in ("HEAL", "CURE", "RESURRECT", "HORSE") and count:
            does = {
                "HEAL": "is healed",
                "CURE": "is cured of poison",
                "RESURRECT": "is brought back to life",
                "HORSE": "gets on a horse",
            }[name]
            if name == "RESURRECT" and values[0].number == 0:
                return f"whoever is dead in the party {does}"
            return f"{who(0)} {does}"
        if name == "WORKTYPE" and count == 2:
            return f"{who(0)} starts to {self.activity(values[1])}"
        if name == "INVENTORY" and count:
            return f"shows what {who(0)} has"
        if name == "SETNAME" and count:
            return f"[name] = {who(0)}'s name"
        if name == "SET_YSTRING" and count:
            return f'[name] = "you" or {who(0)}\'s name'
        if name == "SLEEP":
            return "everyone sleeps until sunrise"
        if name == "MISC_ACTION" and count:
            known = self.words.actions.get(values[0].number or 0)
            return known or f"the game's own action {values[0].text}"
        return ""

    def jump(self, target: int) -> None:
        """The conversation goes on elsewhere. That it goes back to a question isn't worth
        saying: it does so after every answer."""
        for item in self.script:
            if item.offset < target and (
                not isinstance(item, U6ConverseTextRun)
                or not item.text[target - item.offset :].strip()
            ):
                continue
            if isinstance(item, U6ConverseTextRun):
                if item.text.strip():
                    break
            elif item.name == "BYE":
                self.out.add("does", self.effect("BYE", []))
                return
            elif item.name in ("ASK", "ASKC", "KEYWORDS"):
                return
            elif item.name != "WAIT":
                break
        self.out.go(target)

    def say_listed(self, item: U6ConverseInstruction) -> None:
        """One of the texts of a table at the script's end; which, the game works out."""
        plain = [o.value for o in item.operands if not o.is_op]
        index = self.values(item)[-1] if item.operands else None
        texts = self.tables.get(plain[0], []) if plain else []
        said = [self.plain(text).strip() for text in texts]
        if index is not None and index.number is not None and index.number < len(said):
            self.out.say(said[index.number], self.who)
            return
        self.out.add("when", "one of these")
        self.enter("list")
        for text in filter(None, said):
            self.out.say(text + "\n", self.who)
        self.leave("list")

    # -- Values

    def values(self, item: U6ConverseInstruction) -> list[Expr]:
        """What an instruction works with. ``EVAL`` stands after each value."""
        found: list[Expr] = []
        stack: list[Expr] = []
        for operand in item.operands:
            name = repr(operand)
            if not operand.is_op:
                stack.append(Expr(name, operand.value))
            elif name == "EVAL":
                found += stack[-1:]
                stack.clear()
            else:
                self.apply(name, stack)
        return found + stack[-1:]

    def apply(self, name: str, stack: list[Expr]) -> None:
        def pop() -> Expr:
            return stack.pop() if stack else Expr("?")

        if name in ("VAR", "SVAR"):
            index = pop()
            known = self.words.numbers if name == "VAR" else _STRINGS
            stack.append(Expr(known.get(index.number or 0, f"#{index.text}")))
            return
        if name in ("CANCARRY", "HORSED", "INPARTY", "JOIN", "LEAVE", "NPCNEARBY"):
            who = self.person(pop())
            stack.append(
                {
                    "CANCARRY": Expr(f"what {who} can still carry"),
                    "HORSED": _state(who, "on a horse"),
                    "INPARTY": _state(who, "in the party"),
                    "NPCNEARBY": _state(who, "near"),
                    "JOIN": Expr(f"{who} joins the party (0: yes)"),
                    "LEAVE": Expr(f"{who} leaves the party (0: yes)"),
                }[name]
            )
            return
        if name in ("WOUNDED", "POISONED"):
            stack.append(_state(self.person(pop()), name.lower()))
            return
        right = pop()
        left = pop()
        if name in _COMPARES:
            if left.text == _DOING:
                right = Expr(f'"{self.activity(right)}"')
            if right.number == _NOBODY:
                right = Expr("nobody")
                if left.text.startswith(_WHOEVER) and name in ("EQ", "NE"):
                    thing = left.text[len(_WHOEVER) :]
                    has = (f"the party has {thing}", f"the party has no {thing}")
                    stack.append(
                        Expr(has[1], no=has[0])
                        if name == "EQ"
                        else Expr(has[0], no=has[1])
                    )
                    return
            stack.append(compare(left, _COMPARES[name], right))
        elif name in _SUMS:
            text = f"{left.inner} {_SUMS[name]} {right.inner}"
            stack.append(Expr(text, joined=True))
        elif name in ("LAND", "LOR"):
            stack.append(both(left, right) if name == "LAND" else either(left, right))
        elif name in _STATS:
            whose = f"{self.person(left)}'s {_STATS[name]}"
            if right.number == 0:
                stack.append(Expr(whose))
            else:
                stack.append(Expr(f"{whose} + {right.inner}", joined=True))
        elif name == "FLAG":
            flag = self.flag(left, right)
            stack.append(Expr(f"{flag} is on", no=f"{flag} is off"))
        elif name == "HASOBJ":
            who = self.person(pop())
            thing = self.thing(left, right)
            stack.append(Expr(f"{who} has {thing}", no=f"{who} has no {thing}"))
        elif name == "OBJINPARTY":
            thing = self.thing(left, right)
            stack.append(Expr(_WHOEVER + thing))
        elif name == "OBJCOUNT":
            stack.append(Expr(f"how many {self.thing(right)} {self.person(left)} has"))
        elif name == "WEIGHT":
            stack.append(Expr(f"the weight of {right.inner} {self.thing(left)}"))
        elif name == "RAND":
            stack.append(Expr(f"a random number from {left.text} to {right.text}"))
        elif name == "NPC":
            stack.append(Expr(f"party member {left.inner}"))
        elif name in ("DATA", "INDEXOF") and left.number is not None:
            self.tables.setdefault(left.number, [])
            where = f"list {sorted(self.tables).index(left.number) + 1}"
            if name == "INDEXOF":
                stack.append(Expr(f"where {right.text} is in {where}"))
            elif all(len(text) > 2 for text in self.tables[left.number] or [""]):
                texts = ", ".join(self.tables[left.number])
                stack.append(Expr(f"one of: {texts} (by {right.text})"))
            else:
                stack.append(Expr(f"{where}[{right.text}]"))
        else:
            stack.append(Expr(f"{name}({left.text}, {right.text})"))

    def variable(self, item: U6ConverseInstruction) -> str:
        """The variable an instruction puts something in."""
        stack: list[Expr] = []
        for operand in item.operands:
            if not operand.is_op:
                stack.append(Expr(repr(operand), operand.value))
            else:
                self.apply(repr(operand), stack)
        return stack[-1].text if stack else "?"

    def person(self, who: Expr) -> str:
        if who.number is None:
            return who.text
        return self.words.person(self.speaker if who.number == SPEAKER else who.number)

    def activity(self, kind: Expr) -> str:
        return self.words.activities.get(kind.number or 0, f"do activity {kind.text}")

    def flag(self, who: Expr, number: Expr) -> str:
        whose = self.speaker if who.number == SPEAKER else who.number
        known = (
            self.words.flags.get((whose, number.number))
            if whose is not None and number.number is not None
            else None
        )
        if known is None and number.number == 0:
            known = "met"
        return f"{self.person(who)}: {known or f'flag {number.text}'}"

    def thing(
        self, kind: Expr, quality: Expr = Expr("0", 0), count: Optional[Expr] = None
    ) -> str:
        name = kind.text
        if kind.number is not None:
            name = self.words.thing(kind.number) or f"thing {kind.number}"
        else:
            name = f"thing {kind.inner}"
        if count is not None:
            name = f"{count.inner} {name}"
        return name if quality.number == 0 else f"{name} (quality {quality.text})"

    # -- Text

    def plain(self, text: str) -> str:
        """*text* without the marks for the game: ``*`` waits for a key, ``@`` colours a word
        one can ask about, ``/`` and ``\\`` start the ends for one and for several."""
        for mark, means in self.words.marks.items():
            text = text.replace(mark, means)
        text = re.sub(r"\$([GNPTYZ])", lambda m: self.value(m[1]), text)
        text = re.sub(r"[$#](\d)", r"[#\1]", text)
        text = re.sub(r"(?<=[a-z\]])/[a-z]*(?=\\)", "", text)
        return re.sub(r"\\(?=[a-z])", "", text).translate(_UNSEEN)

    def value(self, letter: str) -> str:
        if letter == "N":
            shared = self.speaker in self.words.shared
            return "[their name]" if shared else self.words.person(self.speaker)
        return {
            "G": f"[{self.words.address}]",
            "P": "[player]",
            "T": "[time of day]",
            "Y": "[name]",
            "Z": "[answer]",
        }[letter]


_UNSEEN = str.maketrans("", "", "*@{&")


def _state(who: str, state: str) -> Expr:
    return Expr(f"{who} is {state}", no=f"{who} is not {state}")


def _listed(words: str) -> str:
    """Words one can say, of which the first letters are enough."""
    return ", ".join(word.strip() for word in words.split(",") if word.strip())
