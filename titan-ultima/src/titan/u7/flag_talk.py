"""What people in Ultima VII say while a story flag is off, and once it is on.

A conversation as :mod:`titan.u7.talk` writes it has a line for each condition ("if flag 75
(met petre) is off") with what is said then under it. :func:`flag_reactions` finds those that
ask for a flag and compares what follows with the flag off and on. Where other things matter
too, it looks for the shortest list of them with which the flag alone makes the difference,
and says that list (:attr:`titan.placed.Reaction.when`): what it tells is always so in the
game's script, though there can be other ways to get there. What is said or offered elsewhere
in the same place too is only told where that doesn't happen, or not at all.
"""

from __future__ import annotations

__all__ = ["flag_reactions", "job_of"]

import re
from dataclasses import dataclass, field
from itertools import combinations, dropwhile, product, takewhile
from typing import Callable, Iterable, Iterator, Mapping, Optional, Union

from titan._talk_lines import OTHERWISE
from titan._text_list import short_title
from titan.placed import Reaction, Said
from titan.texts import Line, Text

_FLAG = re.compile(r"flag (\d+)(?: \([^()]*\))? is (on|off)")
_ELSE_IF = f"{OTHERWISE}, if "
_MOST_ATOMS = 8
"""With more things to ask for than this at once, only what is certain is looked at."""
_MOST_WORDS = 400
_UNKNOWN = re.compile(
    r"\[?#\d+(?:\[[^\[\]]*\])*\]?"
    r"|\[(?:value \d+|(?:Function|number) [^\[\]]*|the player is a \w+)\]"
)
"""How a conversation writes a value it only keeps for itself."""
_ANY_OF = re.compile(
    r"\[number a random number from 1 to how many there are of \(\"([^\"]*)\"[^\[\]]*\]"
)
"""One of a few words or lines, whichever comes up; the first of them stands for them all."""
_VAGUE = re.compile(
    r"#\d+|\b(?:value|portrait|marked) \d+|\bthis one\b|\[\d+\]|\bAuto_Messenger\b"
    r"|\bhow far\b|\bthing [\d?]|\bMusic\d|^(?:yes is|when|lose|a random) "
    r"|^the (?:anything|event|frame|gem|place|quality|region|shape|stage) "
)
"""What conditions have that only make sense in the script."""
_NOTHING = re.compile(
    r"#\d+|goes on |turns (?:on|off) flag |nothing more$|notes the time |runs Function "
    r"|engine function|the (?:health|property) |the player is(?:n't)? unable to move"
    r"|.* (?:goes to \d|calls out (?!\")|(?:has another|has their old) day |marked \d)"
)
"""How lines start that say nothing to somebody who only wants to know what happens."""
_FACE = re.compile(r"\bportrait \d+: ")
"""Who says something, when titan has no name for them."""

_MOST_CONDITIONS = 4
_MOST_EITHER = 3
"""How many things "either ... or ..." can name."""
_LONGEST_CONDITION = 80
_DENIALS = (
    (" is no ", " is "),
    (" is not ", " is "),
    (" isn't ", " is "),
    (" doesn't wear ", " wears "),
    (" doesn't have ", " has "),
    (" is ", " is not "),
    (" >= ", " < "),
    (" <= ", " > "),
    (" > ", " <= "),
    (" < ", " >= "),
    (" has ", " doesn't have "),
    (" wears ", " doesn't wear "),
)
"""How conditions that aren't about flags say the opposite; the first that fits."""
_PLAINLY = tuple(
    (re.compile(pattern), so, not_so)
    for pattern, so, not_so in (
        (
            r"what (.+) does is not (.+)",
            r"\1's activity isn't \2",
            r"\1's activity is \2",
        ),
        (
            r"what (.+) does is (.+)",
            r"\1's activity is \2",
            r"\1's activity isn't \2",
        ),
        (
            r"how many (.+) the party has is 0",
            r"the party has no \1",
            r"the party has at least 1 \1",
        ),
        (
            r"how many (.+) the party has is (\d+)",
            r"the party has \2 \1",
            r"the party doesn't have \2 \1",
        ),
        (r"the party has 1 (.+)", r"the party has 1 \1", r"the party has no \1"),
        (
            r"the party doesn't have 1 (.+)",
            r"the party has no \1",
            r"the party has 1 \1",
        ),
        (r"the party had it", "the party has it", "the party doesn't have it"),
        (r"(?:a nearby|the nearest) (.+) is 0", r"no \1 is near", r"\1 is near"),
        (r"there is room", "there is room", "there is no room"),
        (
            r"how many there are of the party < (\d+)",
            r"the party has fewer than \1",
            r"the party has \1 or more",
        ),
        (
            r"how many there are of the party >= (\d+)",
            r"the party has \1 or more",
            r"the party has fewer than \1",
        ),
        (
            r"how many there are of the party > (\d+)",
            r"the party has more than \1",
            r"the party has \1 or fewer",
        ),
        (
            r"how many there are of the party <= (\d+)",
            r"the party has \1 or fewer",
            r"the party has more than \1",
        ),
        (
            r"the hours since time \d+ was noted < (\d+)",
            r"fewer than \1 hours have passed since",
            r"\1 hours or more have passed since",
        ),
        (
            r"the hours since time \d+ was noted >= (\d+)",
            r"\1 hours or more have passed since",
            r"fewer than \1 hours have passed since",
        ),
        (
            r"the hours since time \d+ was noted > (\d+)",
            r"more than \1 hours have passed since",
            r"\1 hours or fewer have passed since",
        ),
        (
            r"the hours since time \d+ was noted <= (\d+)",
            r"\1 hours or fewer have passed since",
            r"more than \1 hours have passed since",
        ),
        (r"the hour < (\d+)", r"it is before \1:00", r"it is \1:00 or later"),
        (r"the hour >= (\d+)", r"it is \1:00 or later", r"it is before \1:00"),
        (r"the time < (\S+)(?: to \S+)?", r"it is before \1", r"it is \1 or later"),
        (r"the time >= (\S+)(?: to \S+)?", r"it is \1 or later", r"it is before \1"),
        (r"the time > \S+ to (\S+)", r"it is \1 or later", r"it is before \1"),
        (r"the time <= \S+ to (\S+)", r"it is before \1", r"it is \1 or later"),
    )
)
"""Conditions that read like the script, and how to say that they are so, or aren't."""
_DEEDS = (
    (re.compile(r"\(how many .+?\) "), "some "),
    (re.compile(r" starts to shy$"), " starts to keep away"),
    (re.compile(r" starts to combat$"), " starts to fight"),
    (re.compile(r" will combat from now on$"), " will fight from now on"),
)
"""The same for what happens."""

Atom = Union[int, str]
"""What a condition asks for: the number of a flag, or anything else in words."""


@dataclass(frozen=True)
class _Is:
    """That one thing is so, or isn't."""

    atom: Atom
    value: bool = True


@dataclass(frozen=True)
class _All:
    """That each of *parts* is so; or if *any*, one of them."""

    parts: tuple["_Test", ...]
    any: bool = False


_Test = Union[_Is, _All]
_ALWAYS = _All(())
_Needs = dict[Union[int, str, _All], bool]
"""What has to be so, or not: single things, and conditions like "one of these" as a whole."""
_MORE = "#0"
"""In what has to be so: something that can't be told in a few words."""


@dataclass
class _Node:
    """A line with those under it."""

    line: Line
    under: list["_Node"] = field(default_factory=list)


def _split(text: str, word: str) -> list[str]:
    """*text* at each *word* that isn't in brackets."""
    parts, depth, start = [], 0, 0
    for at, char in enumerate(text):
        depth += (char in "([") - (char in ")]")
        if depth == 0 and text.startswith(word, at):
            parts.append(text[start:at])
            start = at + len(word)
    return [*parts, text[start:]]


def _in_brackets(text: str) -> bool:
    depth = 0
    for at, char in enumerate(text):
        depth += (char == "(") - (char == ")")
        if depth == 0:
            return at == len(text) - 1 and len(text) > 1
    return False


def _parse(text: str) -> _Test:
    """A condition as :mod:`titan._talk_lines` writes it."""
    text = text.strip()
    while _in_brackets(text):
        text = text[1:-1].strip()
    for word, either in ((" or ", True), (" and ", False)):
        parts = _split(text, word)
        if len(parts) > 1:
            return _All(tuple(map(_parse, parts)), either)
    flag = _FLAG.fullmatch(text)
    return _Is(int(flag[1]), flag[2] == "on") if flag else _Is(text)


def _atoms(test: _Test) -> set[Atom]:
    if isinstance(test, _Is):
        return {test.atom}
    return {atom for part in test.parts for atom in _atoms(part)}


def _holds(test: _Test, world: Mapping[Atom, bool]) -> bool:
    if isinstance(test, _Is):
        return world[test.atom] == test.value
    return (any if test.any else all)(_holds(part, world) for part in test.parts)


def _sure(test: _Test, world: Mapping) -> Optional[bool]:
    """Whether *test* is so, if all that is known is *world*; ``None`` if that isn't enough."""
    if test in world:
        return world[test]
    if isinstance(test, _Is):
        return world[test.atom] == test.value if test.atom in world else None
    parts = [_sure(part, world) for part in test.parts]
    if test.any in parts:
        return test.any
    return None if None in parts else not test.any


def _certain(test: _Test, so: bool = True) -> _Needs:
    """What has to be so, or not, for *test* to be *so*."""
    if isinstance(test, _Is):
        return {test.atom: test.value == so}
    if test.any == so and len(test.parts) > 1:
        return {test: so}
    found: _Needs = {}
    for part in test.parts:
        found.update(_certain(part, so))
    return found


def _tree(lines: Iterable[Line]) -> list[_Node]:
    top: list[_Node] = []
    path: list[_Node] = []
    for line in lines:
        node = _Node(line)
        del path[line.depth :]
        (path[-1].under if path else top).append(node)
        path.append(node)
    return top


_Branch = tuple[_Test, list[_Node]]


def _chains(nodes: list[_Node]) -> Iterator[Union[_Node, list[_Branch]]]:
    """*nodes*, with each "if" and what follows it "otherwise" as one."""
    chain: list[_Branch] = []
    for node in nodes:
        text = node.line.text
        if node.line.role == "when" and text.startswith(OTHERWISE) and chain:
            asks = text.startswith(_ELSE_IF)
            test = _parse(text.removeprefix(_ELSE_IF)) if asks else _ALWAYS
            chain.append((test, node.under))
            continue
        if chain:
            yield chain
            chain = []
        if node.line.role == "when" and text.startswith("if "):
            chain = [(_parse(text.removeprefix("if ")), node.under)]
        else:
            yield node
    if chain:
        yield chain


def _taken(chain: list[_Branch], world: Mapping[Atom, bool]) -> Optional[int]:
    """Which part of *chain* the conversation comes to; ``None`` for none of them."""
    return next((n for n, (test, _) in enumerate(chain) if _holds(test, world)), None)


def _settled(nodes: list[_Node], world: Mapping) -> list[_Node]:
    """*nodes*, with what is under the conditions that *world* decides in their place."""
    out: list[_Node] = []
    at = 0
    while at < len(nodes):
        group = [nodes[at]]
        at += 1
        if group[0].line.role != "when" or not group[0].line.text.startswith("if "):
            out += group
            continue
        while (
            at < len(nodes)
            and nodes[at].line.role == "when"
            and nodes[at].line.text.startswith(OTHERWISE)
        ):
            group.append(nodes[at])
            at += 1
        for chain in _chains(group):
            for test, under in chain if isinstance(chain, list) else ():
                so = _sure(test, world)
                if so is None:
                    out += group
                if so:
                    out += _settled(under, world)
                if so is not False:
                    break
    return out


_World = Mapping[Atom, bool]


@dataclass(frozen=True)
class _Difference:
    """That a conversation comes to one part of a chain with a flag off (``None`` = to none),
    and to another with it on."""

    off: Optional[int]
    on: Optional[int]
    atoms: tuple[Atom, ...]
    """What else it can depend on."""
    worlds: tuple[_World, ...]
    """Where it's so."""
    others: tuple[_World, ...]
    """Where it isn't."""

    def needs(self, more: Mapping) -> Optional[_Needs]:
        """The fewest things that have to be so for it besides *more*; ``None`` if it never is
        with those."""
        left, others = (
            [w for w in some if all(w.get(a, v) == v for a, v in more.items())]
            for some in (self.worlds, self.others)
        )
        atoms = [atom for atom in self.atoms if atom not in more]
        if not left:
            return None
        for size in range(len(atoms) + 1):
            for chosen in combinations(atoms, size):
                never = {tuple(world[atom] for atom in chosen) for world in others}
                for world in left:
                    key = tuple(world[atom] for atom in chosen)
                    if key not in never:
                        return dict(zip(chosen, key))
        return None


def _differences(
    chain: list[_Branch], flag: int, known: Mapping
) -> Iterator[_Difference]:
    """Where a conversation comes to another part of *chain* with *flag* on than with it off.
    *known* is so already."""
    asked = {atom for test, _ in chain for atom in _atoms(test)}
    either = [test for test in known if isinstance(test, _All)]
    # For "one of these" to be so whether the flag is on or off, others of them have to be.
    if any(flag in _atoms(test) for test in either):
        asked |= {
            atom for test in either if flag in _atoms(test) for atom in _atoms(test)
        }
    atoms = sorted(
        asked - {flag, *known}, key=lambda atom: (isinstance(atom, str), atom)
    )
    if len(atoms) > _MOST_ATOMS:
        return
    found: dict[tuple[Optional[int], Optional[int]], list[_World]] = {}
    every: list[tuple[Optional[tuple[Optional[int], Optional[int]]], _World]] = []
    single = {atom: so for atom, so in known.items() if not isinstance(atom, _All)}
    for values in product((True, False), repeat=len(atoms)):
        free = dict(zip(atoms, values))
        sides = [{**single, **free, flag: so} for so in (False, True)]
        if any(
            _sure(test, side) == (not known[test]) for test in either for side in sides
        ):
            every.append((None, free))
            continue
        parts = (_taken(chain, sides[0]), _taken(chain, sides[1]))
        every.append((parts, free))
        if parts[0] != parts[1]:
            found.setdefault(parts, []).append(free)
    for parts, worlds in found.items():
        others = tuple(world for other, world in every if other != parts)
        yield _Difference(*parts, tuple(atoms), tuple(worlds), others)


def _against(one: Mapping, other: Mapping) -> bool:
    """Whether both can't be so at once."""
    return any(
        (_sure(what, other) if isinstance(what, _All) else other.get(what, so))
        == (not so)
        for what, so in one.items()
    )


def _is_answer(needs: Mapping) -> bool:
    """Whether some of it is up to what the player says next."""
    return any(
        isinstance(atom, str) and "the answer" in atom
        for what in needs
        for atom in (_atoms(what) if isinstance(what, _All) else (what,))
    )


def _ever_offered(nodes: Optional[list[_Node]], when: Mapping) -> Iterator[str]:
    """All one may be able to ask about from *nodes* on, if what *when* says is so."""
    yield from _offered(nodes or [])
    for needs, under in _inside(nodes or []):
        if not _against(needs, when):
            yield from _offered(under)


def _named(text: str) -> str:
    """*text* with names as one writes them: ``"De Snel"``, ``"no Black Sword"``."""
    text = re.sub(r"(?<=\w)_(?=\w)", " ", text)
    return re.sub(r"\b(no|\d+) The ", r"\1 ", text)


def _in_words(text: str, so: bool) -> str:
    """How to say to a player that *text*, a condition, is *so* or isn't."""
    if text.endswith(" is not 0"):
        text, so = text.removesuffix(" is not 0") + " is 0", not so
    for pattern, yes, no in _PLAINLY:
        match = pattern.fullmatch(text)
        if match:
            return _named(match.expand(yes if so else no))
    return _named(text if so else _denied(text))


def _denied(text: str) -> str:
    """How to say that *text*, a condition in words, isn't so."""
    for word, other in _DENIALS:
        before, found, after = text.rpartition(word)
        if found:
            return f"{before}{other}{after}"
    return f"it isn't so that {text}"


def _ends(nodes: list[_Node]) -> bool:
    return any(node.line.text == "the conversation ends" for node in nodes)


def _shortened(text: str) -> str:
    text = _ANY_OF.sub(r"\1", _FACE.sub("", text))
    text = _UNKNOWN.sub("\N{HORIZONTAL ELLIPSIS}", text)
    if len(text) <= _MOST_WORDS:
        return text
    return text[:_MOST_WORDS].rsplit(" ", 1)[0] + "\N{HORIZONTAL ELLIPSIS}"


def _inside(nodes: list[_Node]) -> Iterator[tuple[_Needs, list[_Node]]]:
    """What is under the conditions in *nodes*, with what those ask for."""
    for item in _chains(nodes):
        if isinstance(item, _Node):
            continue
        before: _Needs = {}
        for test, under in item:
            here = {**before, **_certain(test)}
            yield here, under
            for deeper, more in _inside(under):
                yield {**here, **deeper}, more
            before.update(_certain(test, False) if test != _ALWAYS else {})


def _runs(nodes: list[_Node]) -> Iterator[str]:
    """All that is said in *nodes* themselves, each up to where something else comes."""
    said: list[str] = []
    for node in [*nodes, None]:
        if node and node.line.role == "said" and node.line.text.strip(' "0123456789'):
            line = node.line
            said.append(f"{line.who}: {line.text}" if line.who else line.text)
        elif said:
            yield _shortened(" ".join(said))
            said = []


def _speech(
    nodes: list[_Node], lines: tuple[Line, ...], known: Mapping
) -> tuple[str, _Needs]:
    """The first that is said in *nodes*, up to where something else comes, and what else has
    to be so for it besides what is *known*."""
    for said in _runs(nodes):
        return said, {}
    for needs, under in _inside(nodes):
        if any(node.line.role == "said" for node in under):
            if not _against(needs, known):
                return next(_runs(under), ""), needs
    for node in nodes:
        if node.line.role == "does" and node.line.to is not None:
            there = list(
                dropwhile(lambda one: one.role != "said", lines[node.line.to :])
            )
            follows = takewhile(
                lambda one: (one.role, one.depth) == ("said", there[0].depth), there
            )
            return _speech([_Node(other) for other in follows], lines, known)
    return "", {}


def _offered(nodes: list[_Node]) -> tuple[str, ...]:
    """What one can ask about from *nodes* on."""
    topics = (
        topic
        for node in nodes
        if node.line.role == "offers"
        for topic in _split(node.line.text, ", ")
    )
    return tuple(dict.fromkeys(t for t in topics if t and not _UNKNOWN.search(t)))


def _deed(text: str) -> str:
    """How to say to a player what happens."""
    for pattern, plain in _DEEDS:
        text = pattern.sub(plain, text)
    return _named(text)


def _side(
    nodes: Optional[list[_Node]],
    other: Optional[list[_Node]],
    lines: tuple[Line, ...],
    known: Mapping,
) -> tuple[Said, _Needs]:
    """What is said and done in *nodes*, one side of a flag, and what else has to be so for
    it besides what is *known*; *other* is the other side."""
    if nodes is None:
        return Said(does="the conversation goes on" if _ends(other or []) else ""), {}
    does = [
        _deed(node.line.text)
        for node in nodes
        if node.line.role == "does"
        and not _NOTHING.match(node.line.text)
        and not _VAGUE.search(node.line.text)
    ]
    if any(node.line.role == "asked" for node in nodes):
        does.append("answers your questions")
    shown = "; ".join(does[:3])
    says, needs = _speech(nodes, lines, known)
    did = _UNKNOWN.sub("\N{HORIZONTAL ELLIPSIS}", shown)
    return Said(says, did, _offered(nodes)), needs


_Place = tuple[str, ...]
"""Where in a conversation: what the player asked for, and what else made it happen."""


@dataclass
class _Reader:
    """Looks at one page of a conversation."""

    who: str
    talk: int
    lines: tuple[Line, ...]
    portrait: Optional[tuple[int, int]]
    flag_name: Callable[[int], str]
    found: list[tuple[int, Reaction]] = field(default_factory=list)
    spots: dict[_Place, list[tuple[Said, _Needs]]] = field(default_factory=dict)
    """What is said and offered in each place, and what has to be so for it."""

    def look_around(
        self, nodes: list[_Node], known: Mapping, place: _Place = ()
    ) -> None:
        """Note all that is said and offered in *nodes*, for :meth:`_only_there`."""
        here = self.spots.setdefault(place, [])
        here += [(Said(says=said), dict(known)) for said in _runs(nodes)]
        offered = _offered(nodes)
        if offered:
            here.append((Said(topics=offered), dict(known)))
        for item in _chains(nodes):
            if isinstance(item, _Node):
                self.look_around(item.under, known, _place(item, place))
                continue
            for needs, under in _steps(item, known):
                self.look_around(under, needs, place)

    def read(
        self,
        nodes: list[_Node],
        known: Mapping,
        asked: tuple[str, ...] = (),
        place: _Place = (),
    ) -> None:
        """Look at *nodes*, which the conversation comes to when what is *known* is so and
        the player has *asked* that."""
        for item in _chains(nodes):
            if isinstance(item, _Node):
                more = (item.line.text,) if item.line.role == "asked" else ()
                self.read(item.under, known, (*asked, *more), _place(item, place))
                continue
            flags = {a for test, _ in item for a in _atoms(test) if isinstance(a, int)}
            for flag in sorted(flags - set(known)):
                for difference in _differences(item, flag, known):
                    self._add(flag, item, difference, known, asked, place)
            for needs, under in _steps(item, known):
                self.read(under, needs, asked, place)

    def _add(
        self,
        flag: int,
        chain: list[_Branch],
        difference: _Difference,
        known: Mapping,
        asked: tuple[str, ...],
        place: _Place,
    ) -> None:
        parts = [
            None if n is None else chain[n][1] for n in (difference.off, difference.on)
        ]
        told: list[tuple[_Needs, tuple[Said, Said]]] = []
        for first in (0, 1):  # which side matters more, where they need the opposite
            when, sides, clash = self._sides(flag, parts, difference, known, first)
            if sides[0] != sides[1]:
                told.append((when, sides))
                self._note(flag, sides, when, asked, place)
            if not clash:
                break
        # What is offered on only one side, and there only if something else is so as well.
        for side, nodes in enumerate(parts):
            for more, under in _inside(nodes or []):
                if flag in more or _against(more, known) or _is_answer(more):
                    continue
                needs = difference.needs(more)
                if needs is None:
                    continue
                here = {**known, **needs, **more}
                other = {**here, flag: not side}
                there = {*_offered(nodes or []), *_ever_offered(parts[1 - side], other)}
                for when, sides in told:
                    if when.items() <= here.items():
                        there.update(sides[side].topics)
                topics = tuple(t for t in _offered(under) if t not in there)
                if topics:
                    found = (Said(), Said(topics=topics))
                    self._note(flag, found if side else found[::-1], here, asked, place)

    def _sides(
        self,
        flag: int,
        parts: list[Optional[list[_Node]]],
        difference: _Difference,
        known: Mapping,
        first: int,
    ) -> tuple[_Needs, tuple[Said, Said], bool]:
        """What has to be so, what is said and done then with *flag* off and on, and whether
        the two sides would need the opposite of something, so that only that of the *first*
        is told."""
        more: _Needs = {}
        clash = False
        while True:
            when = {**known, **(difference.needs(more) or {}), **more}
            worlds = [{**when, flag: bool(side)} for side in (0, 1)]
            nodes = [
                None if part is None else _settled(part, world)
                for part, world in zip(parts, worlds)
            ]
            sides = [
                _side(nodes[n], nodes[1 - n], self.lines, worlds[n]) for n in (0, 1)
            ]
            needs = [
                {a: so for a, so in need.items() if a != flag and a not in when}
                for _, need in sides
            ]
            clash |= _against(needs[1 - first], needs[first])
            wanted = {**needs[1 - first], **needs[first]}
            if not wanted or difference.needs({**more, **wanted}) is None:
                return when, (sides[0][0], sides[1][0]), clash
            more.update(needs[first] or needs[1 - first])

    def _only_there(
        self, what: Said, when: _Needs, world: Mapping, place: _Place
    ) -> Said:
        """*what* one side of a flag has, without what the other side, *world*, has as well in
        this *place*. What it may have, *when* is made to rule out."""

        def also(of: Callable[[Said], bool]) -> bool:
            unless: _Needs = {}
            for said, needs in self.spots.get(place, ()):
                if not of(said) or _against(needs, {**world, **unless}):
                    continue
                left = {a: so for a, so in needs.items() if not _is_so(a, so, world)}
                if not left:
                    return True
                if len(left) == 1:
                    unless.update((a, not so) for a, so in left.items())
                else:
                    unless[_MORE] = True
            when.update(unless)
            return False

        says = what.says
        if says and also(lambda said: said.says == says):
            says = ""
        topics = tuple(
            t for t in what.topics if not also(lambda said: t in said.topics)
        )
        return Said(says, what.does, topics)

    def _note(
        self,
        flag: int,
        sides: tuple[Said, Said],
        known: Mapping,
        asked: tuple[str, ...],
        place: _Place,
    ) -> None:
        off, on = sides
        when = dict(known)
        if off.says != on.says:
            off, on = (
                self._only_there(a, when, {**when, flag: so}, place)
                for a, so in ((off, True), (on, False))
            )
        elif off.topics != on.topics:
            both = set(off.topics) & set(on.topics)
            off, on = (
                Said(
                    a.says,
                    a.does,
                    tuple(
                        t
                        for t in a.topics
                        if t in both
                        or self._only_there(
                            Said(topics=(t,)), when, {**when, flag: so}, place
                        ).topics
                    ),
                )
                for a, so in ((off, True), (on, False))
            )
        if off == on:
            return
        reaction = Reaction(
            self.who,
            self.talk,
            off,
            on,
            ", then ".join(asked),
            self._when(flag, when),
            self.portrait,
        )
        if (flag, reaction) not in self.found:
            self.found.append((flag, reaction))

    def _when(self, flag: int, known: Mapping) -> str:
        said, more = [], False
        single = {a: so for a, so in known.items() if not isinstance(a, _All)}
        single.pop(flag, None)
        for atom, value in sorted(
            single.items(), key=lambda what: isinstance(what[0], str)
        ):
            words = self._condition(atom, value)
            more = more or not words
            said += [words] if words else []
        for test, value in known.items():
            if not isinstance(test, _All) or _sure(test, single) == value:
                continue
            parts = [part for part in test.parts if _sure(part, single) is None]
            either = [
                self._condition(part.atom, part.value == value)
                for part in parts
                if isinstance(part, _Is) and part.atom != flag
            ]
            if not all(either) or not len(either) == len(parts) <= _MOST_EITHER:
                more = True
            elif not set(either) & set(said):
                words = " or ".join(dict.fromkeys(either))
                said.append(f"either {words}" if len(set(either)) > 1 else words)
        more = more or len(said) > _MOST_CONDITIONS
        return " and ".join(said[:_MOST_CONDITIONS] + ["something else is so"] * more)

    def _condition(self, atom: Atom, so: bool) -> str:
        """How to say that *atom* is *so*, or isn't; ``""`` when only the script knows."""
        if isinstance(atom, int):
            return f"{self.flag_name(atom)} is {'on' if so else 'off'}"
        if _VAGUE.search(atom) or len(atom) > _LONGEST_CONDITION:
            return ""
        return _in_words(atom, so)


def _is_so(what: Union[Atom, _All], so: bool, world: Mapping) -> bool:
    """Whether *world* says that *what* is *so*."""
    return (_sure(what, world) if isinstance(what, _All) else world.get(what)) == so


def _place(node: _Node, place: _Place) -> _Place:
    """The place of what is under *node*, which is in *place*."""
    return (*place, node.line.text) if node.line.role in ("asked", "when") else place


def _steps(
    chain: list[_Branch], known: Mapping
) -> Iterator[tuple[_Needs, list[_Node]]]:
    """Each part of *chain* with all that has to be so to come to it."""
    before: _Needs = dict(known)
    for test, under in chain:
        yield {**before, **_certain(test)}, under
        before.update(_certain(test, False) if test != _ALWAYS else {})


def flag_reactions(
    who: str,
    talk: int,
    text: Text,
    flag_name: Callable[[int], str],
    portrait: Optional[tuple[int, int]] = None,
) -> list[tuple[int, Reaction]]:
    """What hangs on a flag in *text*, the conversation *talk* with *who*, with the number of
    that flag, in the order it comes. *flag_name* says what to call a flag."""
    found: list[tuple[int, Reaction]] = []
    for page in text.pages:
        nodes = _tree(page)
        reader = _Reader(who, talk, text.lines, portrait, flag_name, found)
        reader.look_around(nodes, {})
        reader.read(nodes, {})
    return found


def job_of(text: Text) -> str:
    """What somebody first says of their job, by which to know them; ``""`` if they aren't
    asked."""

    def look(nodes: list[_Node]) -> str:
        for node in nodes:
            if node.line.role == "asked" and node.line.text.casefold() == "job":
                return _speech(node.under, text.lines, {})[0]
            found = look(node.under)
            if found:
                return found
        return ""

    for page in text.pages:
        found = look(_tree(page))
        if found:
            title = short_title(found, 90)
            return f'{title}"' if title.count('"') % 2 else title  # it goes on later
    return ""
