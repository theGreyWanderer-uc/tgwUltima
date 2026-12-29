"""Ultima V: Lazarus' conversations as one reads them.

A person's script has a function for each piece of the conversation, a *node*: it says something,
sets what the game remembers, offers words that lead to other nodes or goes on with another one
by itself. :func:`read_talk` puts the nodes in the order one comes to them. A node that only one
word leads to stands under that word; those several lead to are parts of their own.
"""

from __future__ import annotations

__all__ = ["TalkWords", "has_talk", "read_talk"]

import re
from collections import Counter
from dataclasses import dataclass
from typing import Callable, Iterator, Mapping, Optional, Sequence

from titan._talk_lines import OTHERWISE, Expr, Row, TalkLines, both, compare, either
from titan.texts import Text

_START = 0
"""The number for the node a conversation starts with, which has a name instead."""
_DEEPEST = 6
"""No node stands under a word that is deeper than this."""

_NODE = re.compile(r"^void\s+process_node_(\w+)\$\s*\(\s*\)", re.MULTILINE)
_WRITTEN = re.compile(r"\$?\b([A-Za-z]\w*)\b")
_LOCAL = re.compile(r"^(?:bool|string|int|float)\s+(\w+)\$\s*=\s*(.*?);$")
_ASSIGN = re.compile(r"^\w+\$\s*=\s*[^=]")
_WRITES = re.compile(r'^if .*GetBool\("convo_reply_entered"\)')
"""What waits until the player has written something."""
_CALL = re.compile(r"^([\w.]+)\$?\s*\((.*)\)\s*;$")
_TOKEN = re.compile(
    r'\s*(?:"((?:[^"\\]|\\.)*)"|(\d+)|([A-Za-z_][\w.]*)(\$?)|(&&|\|\||[=!<>]=|[-+*/<>!(),]))'
)
_ESCAPED = re.compile(r"\\(.)")
_CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])")

_PLAYERS = {
    "p1": "[player]",
    "prnd": "[a companion]",
    "sex": "[his or her sex]",
}
"""Values every conversation has."""


@dataclass(frozen=True)
class TalkWords:
    """What the names in a script stand for."""

    person: Callable[[str], str] = lambda name: name.removesuffix("_npc").title()
    """Somebody, by their name in the scripts: ``zachariah`` or ``zachariah_npc``."""
    thing: Callable[[str], str] = lambda template: template


@dataclass(frozen=True)
class _Value(Expr):
    said: Optional[str] = None
    """The text itself, of a text."""
    clock: bool = False
    """It's a time of the day: ``1930``."""


@dataclass
class _Node:
    lines: list[str]
    """Its statements, without the comments."""
    written: Mapping[str, str]
    """The names in it as the comments have them: ``KmetZachariah``."""


def has_talk(script: str) -> bool:
    """Whether a script has a conversation titan can read."""
    return _NODE.search(script) is not None


def read_talk(script: str, words: TalkWords = TalkWords()) -> Text:
    """The conversation in *script*."""
    return _Talk(script, words).text()


def _nodes(script: str) -> dict[int, _Node]:
    """The nodes, by number."""
    found = {}
    starts = list(_NODE.finditer(script))
    for at, start in enumerate(starts):
        end = starts[at + 1].start() if at + 1 < len(starts) else len(script)
        lines, written = [], {}
        for line in script[start.end() : end].splitlines():
            line = line.strip()
            if line.startswith("//"):
                written.update((name.lower(), name) for name in _WRITTEN.findall(line))
            elif line:
                lines.append(line)
        name = start[1]
        number = int(name) if name.isdigit() else _START
        found[number] = _Node(lines, written)
    return found


class _Talk:
    def __init__(self, script: str, words: TalkWords) -> None:
        self.words = words
        self.nodes = _nodes(script)
        self.texts = self._texts()
        self.owner = ""
        self.read = {number: self._read(number) for number in self.nodes}
        for rows in self.read.values():
            for row in rows:
                if row.to is not None:
                    row.to = self._end(row.to)
        self.leads = Counter(
            row.to for rows in self.read.values() for row in rows if row.to is not None
        )

    def _texts(self) -> Mapping[str, str]:
        """What a text can be that a conversation sets, like "sir" or "madam"."""
        found: dict[str, list[str]] = {}
        for line in (line for node in self.nodes.values() for line in node.lines):
            call = _CALL.match(line)
            if call and call[1] == "setGlobalString":
                name, *value = _arguments(call[2])
                tokens = _tokens(value[0]) if value else []
                said = [_plain(one[1]) for one in tokens if one[1] is not None]
                texts = found.setdefault(_unquoted(name), [])
                if len(said) == 1 and said[0] and said[0] not in texts:
                    texts.append(said[0])
        return {
            name: f"[{' or '.join(texts)}]"
            for name, texts in found.items()
            if 0 < len(texts) < 4
        }

    # -- The order of the nodes

    def text(self) -> Text:
        out = TalkLines(named=True)
        done: set[int] = set()
        # Those that only go on with another one say nothing.
        said = (number for number in sorted(self.nodes) if self._end(number) == number)
        waiting = [self._end(_START), *said]
        while waiting:
            number = waiting.pop(0)
            if number not in done and number in self.read:
                out.part()
                next_: list[int] = []
                for row in self._whole(number, 0, done, next_):
                    row.at = number
                    out.rows.append(row)
                waiting = next_ + waiting
        return out.text(person=self.owner)

    def _end(self, number: int) -> int:
        """The node one comes to at *number*: some only go on with another one."""
        seen = {number}
        while rows := self.read.get(number):
            to = rows[0].to
            if len(rows) > 1 or to is None or to in seen:
                break
            seen.add(to)
            number = to
        return number

    def _whole(
        self, number: int, depth: int, done: set[int], waiting: list[int]
    ) -> Iterator[Row]:
        """The lines of a node, with those of the nodes only it leads to."""
        done.add(number)
        for row in self.read[number]:
            row.depth += depth
            to = row.to
            if to is None:
                yield row
            elif to not in self.read or not self.read[to]:
                continue
            elif to not in done and self.leads[to] == 1 and row.depth <= _DEEPEST:
                yield from self._whole(to, row.depth, done, waiting)
            else:
                waiting.append(to)
                yield row

    # -- A node

    def _read(self, number: int) -> list[Row]:
        """The lines of a node."""
        node = self.nodes[number]
        out = TalkLines()
        self.written = node.written
        self.known: dict[str, _Value] = {}
        speaker = self._speaker(node)
        gone: list[bool] = [False]
        """Whether the conversation has gone on elsewhere, for each depth."""
        waits = 0
        """How many blocks of what waits for the player to write are still to come."""
        for line in node.lines:
            if _WRITES.match(line):
                waits = 2
            if waits:
                if line.startswith("get_reply"):
                    name = self.number(_unquoted(line.partition("(")[2].rstrip(");")))
                    out.add("asked", f"(what one writes: {name.text})")
                waits -= line.startswith("}")
                if not waits:
                    out.depth += 1
                    gone.append(gone[-1])
                continue
            local = _LOCAL.match(line)
            if local:
                self.known[local[1]] = self._local(local[1], local[2])
                continue
            closes = line.startswith("}")
            if closes and out.depth:
                out.depth -= 1
                gone.pop()
            asks = line.endswith("{")
            if asks and len(line) > 1:
                what = line.strip("{} \t")
                if what.startswith("else"):
                    inner = what[4:].strip()
                    out.add("when", self._otherwise(inner))
                else:
                    out.add("when", f"if {self._condition(what[2:])}")
                out.depth += 1
                gone.append(gone[-1])
                continue
            if closes or asks or gone[-1] or line == "return;" or _ASSIGN.match(line):
                continue
            call = _CALL.match(line)
            if call:
                gone[-1] = self._call(out, call[1], call[2], speaker)
        return out.rows

    def _speaker(self, node: _Node) -> str:
        """Who says what a node says, if that isn't whose conversation it is."""
        who = ""
        for line in node.lines:
            call = _CALL.match(line)
            if call and call[1] == "init_node" and not self.owner:
                self.owner = _unquoted(call[2])
            elif call and call[1] == "setNpcPortrait":
                name = _unquoted(call[2])
                if not call[2].strip().startswith('"'):
                    who = _PLAYERS.get(name.rstrip("$"), "[somebody]").strip("[]")
                elif name.casefold() not in (self.owner, "none"):
                    who = self.words.person(name)
        return who

    def _otherwise(self, inner: str) -> str:
        if inner.startswith("if"):
            return f"{OTHERWISE}, if {self._condition(inner[2:])}"
        return OTHERWISE

    def _condition(self, code: str) -> str:
        return self.value(code).condition

    def _call(self, out: TalkLines, name: str, code: str, speaker: str) -> bool:
        """What a statement does; whether the conversation goes on elsewhere after it."""
        given = _arguments(code)
        if name == "update_dialogue_box":
            out.new_line()
            out.say(_said(self.value(given[0])), speaker)
        elif name == "add_keyword":
            out.add("asked", _said(self.value(given[0])))
            self._go(out, given[1], 1)
        elif name == "set_continue":
            self._go(out, given[0])
            return True
        elif name == "GameAuditor.GetDB.SetInt" and _unquoted(given[0]) == "next_node":
            if given[1].strip() != "0":
                self._go(out, given[1])
                return True
        else:
            does = _WORDS.get(name)
            if does is None:
                words = _CAMEL.sub(" ", name.removeprefix("npcAction")).lower()
                values = ", ".join(self.value(one).text for one in given if one)
                out.add("does", f"{words} {values}".strip())
            else:
                takes = does.__code__.co_argcount - 1
                text = does(self, *[*given, *[""] * takes][:takes])
                if text:
                    out.add("does", text)
            return name == "npcActionEndConversation"
        return False

    def _go(self, out: TalkLines, to: str, deeper: int = 0) -> None:
        if to.strip().isdigit():
            out.depth += deeper
            out.go(int(to))
            out.depth -= deeper

    # -- Values

    def _local(self, name: str, code: str) -> _Value:
        """What a node calls *name*: something the game remembers, or that it finds out."""
        call = re.match(r"([\w.]+)\$?\s*\((.*)\)$", code)
        if call is None:
            return self.value(code)
        given = [_unquoted(one) for one in _arguments(call[2])]
        does = _FINDS.get(call[1])
        if does is not None:
            return does(self, *given)
        return _Value(f"{_CAMEL.sub(' ', call[1]).lower()} {', '.join(given)}".strip())

    def flag(self, name: str) -> _Value:
        shown = self.written.get(name.lower(), name)
        return _Value(f"{shown} is on", no=f"{shown} is off")

    def number(self, name: str) -> _Value:
        return _Value(self.written.get(name.lower(), name))

    def string(self, name: str) -> _Value:
        shown = self.written.get(name.lower(), name)
        return _Value(shown, said=self.texts.get(name.lower(), f"[{shown}]"))

    def value(self, code: str) -> _Value:
        return _Parser(self, _tokens(code)).all()

    def variable(self, name: str) -> _Value:
        if name in self.known:
            return self.known[name]
        if name in _PLAYERS:
            return _Value(_PLAYERS[name])
        return self.string(name)


class _Parser:
    """Reads an expression."""

    def __init__(self, talk: _Talk, tokens: Sequence[re.Match[str]]) -> None:
        self.talk, self.tokens, self.at = talk, tokens, 0

    def all(self) -> _Value:
        return self.either() if self.tokens else _Value("")

    def sign(self, *signs: str) -> str:
        """The next token, if it's one of *signs*."""
        if self.at < len(self.tokens) and self.tokens[self.at][5] in signs:
            self.at += 1
            return self.tokens[self.at - 1][5]
        return ""

    def either(self) -> _Value:
        left = self.both()
        while self.sign("||"):
            left = _value(either(left, self.both()))
        return left

    def both(self) -> _Value:
        left = self.compared()
        while self.sign("&&"):
            left = _value(both(left, self.compared()))
        return left

    def compared(self) -> _Value:
        left = self.sum()
        how = self.sign("==", "!=", "<", ">", "<=", ">=")
        if not how:
            return left
        right = self.sum()
        if left.text == _PLAYERS["sex"] and right.number is not None:
            man = (right.number == 1) == (how == "==")
            texts = ("the player is a man", "the player is a woman")[
                :: 1 if man else -1
            ]
            return _Value(texts[0], no=texts[1])
        if left.clock and right.number is not None:
            right = _Value(f"{right.number // 100}:{right.number % 100:02}")
        how = {"==": "is", "!=": "is not"}.get(how, how)
        return _value(compare(left, how, right))

    def sum(self) -> _Value:
        left = self.one()
        while how := self.sign("+", "-", "*", "/"):
            right = self.one()
            if how == "+" and (left.said is not None or right.said is not None):
                left = _Value("", said=_said(left) + _said(right))
            else:
                left = _Value(f"{left.inner} {how} {right.inner}", joined=True)
        return left

    def one(self) -> _Value:
        if self.sign("("):
            what = self.either()
            self.sign(")")
            return what
        if self.sign("!"):
            what = self.one()
            return _Value(what.denied, no=what.condition, joined=what.joined)
        if self.sign("-"):
            what = self.one()
            if what.number is None:
                return _Value(f"-{what.inner}")
            return _Value(str(-what.number), -what.number)
        if self.at >= len(self.tokens) or self.tokens[self.at][5]:
            self.at += 1
            return _Value("?")
        token = self.tokens[self.at]
        self.at += 1
        if token[1] is not None:
            said = _plain(token[1])
            return _Value(f"“{said}”", said=said)
        if token[2]:
            return _Value(str(int(token[2])), int(token[2]))
        name = token[3]
        if name in ("true", "false"):
            return _Value("on" if name == "true" else "off", int(name == "true"))
        if self.sign("("):
            start = self.at
            deep = 1
            while self.at < len(self.tokens) and deep:
                deep += {"(": 1, ")": -1}.get(self.tokens[self.at][5] or "", 0)
                self.at += 1
            inside = "".join(one[0] for one in self.tokens[start : self.at - 1])
            return self.talk._local(name, f"{name}({inside})")
        return self.talk.variable(name)


def _tokens(code: str) -> list[re.Match[str]]:
    return list(_TOKEN.finditer(code))


def _arguments(code: str) -> list[str]:
    """What stands between the commas of a call."""
    found, deep, start = [], 0, 0
    for token in _tokens(code):
        deep += {"(": 1, ")": -1}.get(token[5] or "", 0)
        if token[5] == "," and not deep:
            found.append(code[start : token.start(5)].strip())
            start = token.end()
    return [*found, code[start:].strip()]


def _unquoted(code: str) -> str:
    return _plain(code.strip().strip('"'))


def _plain(quoted: str) -> str:
    """A text as a script has it between quotes, without its escapes."""
    return _ESCAPED.sub(
        lambda found: {"n": "\n", "t": " "}.get(found[1], found[1]), quoted
    )


def _value(what: Expr) -> _Value:
    return _Value(what.text, what.number, what.no, what.joined)


def _said(what: _Value) -> str:
    """*what* in the middle of what is said."""
    if what.said is not None:
        return what.said
    return what.text if what.text.startswith("[") else f"[{what.text}]"


def _is(text: str) -> _Value:
    return _Value(text, no=text.replace(" is ", " is not ", 1))


_FINDS: Mapping[str, Callable[..., _Value]] = {
    "GameAuditor.GetDB.GetBool": lambda t, name: t.flag(name),
    "GameAuditor.GetDB.GetInt": lambda t, name: t.number(name),
    "GameAuditor.GetDB.GetString": lambda t, name: t.string(name),
    "isActorAlive": lambda t, who: _is(f"{t.words.person(who)} is alive"),
    "isActorInParty": lambda t, who: _is(f"{t.words.person(who)} is in the party"),
    "isActorPresent": lambda t, who: _is(f"{t.words.person(who)} is there"),
    "isShadowlordinTown": lambda t, who, town: _is(
        f"{who.title()} is in {town.title()}"
    ),
    "isShadowlordDead": lambda t, who: _is(f"{who.title()} is dead"),
    "isItemEquipped": lambda t, what: _is(f"{t.words.thing(what)} is worn"),
    "doesPartyHaveItem": lambda t, what: _Value(
        f"the party has {t.words.thing(what)}",
        no=f"the party doesn't have {t.words.thing(what)}",
    ),
    "getInventoryCount": lambda t, what: _Value(
        f"how many {t.words.thing(what)} there are"
    ),
    "getTimeAsInt": lambda t, *_: _Value("the time", clock=True),
    "getWeather": lambda t, *_: _Value("the weather"),
    "getHealth": lambda t, *_: _Value("the health"),
    "GetCurrentKarma": lambda t, *_: _Value("the karma"),
    "getPartyGold": lambda t, *_: _Value("the gold"),
    "getPartyFood": lambda t, *_: _Value("the food"),
    "getPartySize": lambda t, *_: _Value("how many the party has"),
    "getLivingPartySize": lambda t, *_: _Value("how many in the party are alive"),
    "getCurrentReputOpr": lambda t, *_: _Value("the name with the Oppression"),
    "getCurrentReputRes": lambda t, *_: _Value("the name with the Resistance"),
}
"""What the scripts find out, in words."""


def _sets(what: str) -> Callable[[_Talk, str], str]:
    """A number that changes: most of the time by some amount."""

    def words(talk: _Talk, code: str) -> str:
        change = re.fullmatch(r"\w+\$\s*([-+])\s*(\d+)", code.strip())
        if change:
            return f"{what} {'grows' if change[1] == '+' else 'falls'} by {change[2]}"
        to = talk.value(code).text
        return "" if to == what else f"{what} = {to}"

    return words


def _person(text: str) -> Callable[[_Talk, str], str]:
    return lambda talk, who: text.format(talk.words.person(_unquoted(who)))


def _thing(text: str) -> Callable[[_Talk, str], str]:
    return lambda talk, what: text.format(talk.words.thing(_unquoted(what)))


def _set_flag(talk: _Talk, name: str, to: str) -> str:
    how = "on" if to.strip() == "true" else "off"
    return f"turns {how} {talk.number(_unquoted(name)).text}"


def _set_value(talk: _Talk, name: str, to: str) -> str:
    shown = talk.number(_unquoted(name)).text
    if talk.texts.get(_unquoted(name).lower()):
        return ""
    return _sets(shown)(talk, to)


def _nothing(talk: _Talk) -> str:
    return ""


_WORDS: Mapping[str, Callable[..., str]] = {
    **dict.fromkeys(
        (
            "init_node",
            "remove_keyword",
            "remove_all_keywords_from_list",
            "setNpcPortrait",
            "GameAuditor.GetDB.SetBool",
            "GameAuditor.GetDB.SetInt",
            "GameAuditor.db.SetInt",
            "Report.ScreenF",
            "StringTool.AssignF",
            "playSoundFX",
        ),
        _nothing,
    ),
    "setGlobalBool": _set_flag,
    "setGlobalString": _set_value,
    "setGlobalInt": _set_value,
    "SetCurrentKarma": _sets("the karma"),
    "setPartyGold": _sets("the gold"),
    "setPartyFood": _sets("the food"),
    "setHealth": _sets("the health"),
    "setReputOpr": _sets("the name with the Oppression"),
    "setReputRes": _sets("the name with the Resistance"),
    "setInventoryCount": lambda t, what, to: _sets(
        f"the number of {t.words.thing(_unquoted(what))}"
    )(t, to),
    "npcActionEndConversation": lambda t: "the conversation ends",
    "npcActionIncrementXP": lambda t, n: f"the party gets {n} experience",
    "npcActionIncrementAttr": lambda t, which: (
        f"{_unquoted(which)} grows".replace("int ", "intelligence ")
        .replace("dex ", "dexterity ")
        .replace("str ", "strength ")
    ),
    "npcActionGetItemFromNPC": _thing("the party gets {}"),
    "npcActionGiveItemToNPC": _thing("the party gives away {}"),
    "npcActionGiveToAllInParty": _thing("everyone in the party gets {}"),
    "npcActionDeletePartyItem": _thing("the party loses {}"),
    "npcActionRemoveFromWorld": _person("{} is gone"),
    "npcActionAddPartyMember": _person("{} joins the party"),
    "npcActionRemovePartyMember": _person("{} leaves the party"),
    "npcActionDesert": _person("{} deserts the party"),
    "npcActionDropInventory": _person("{} drops everything"),
    "npcActionAttack": _person("{} attacks"),
    "npcActionSetHostile": lambda t: "attacks the party",
    "npcActionSummonGuards": lambda t: "the guards come",
    "npcActionFlee": lambda t: "runs away",
    "npcActionKillNPC": lambda t: "dies",
    "npcActionHealNPC": lambda t: "is healed",
    "npcActionPoisonNPC": lambda t: "is poisoned",
    "npcActionSetShopKeeperMode": lambda t: "the shop opens",
    "npcActionSetShopkeeperMode": lambda t: "the shop opens",
    "npcActionSetTrainerMode": lambda t: "the training starts",
    "npcActionSetHealerMode": lambda t: "the healing starts",
    "npcActionTeleport": lambda t, where: (
        "the party goes to jail" if "jail" in where else "goes somewhere else"
    ),
    "npcActionChangeHealth": lambda t, n: f"the health changes by {t.value(n).text}",
    "npcActionSetNewSchedule": lambda t: "has another day from now on",
    "runEndgameSequenceWithStaticGizmo": lambda t: "the game ends",
}
"""What a script does, in words, by the function it calls."""
