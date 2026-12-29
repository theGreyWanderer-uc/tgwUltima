"""What the games' conversations share: turning a script that talks into lines to read.

A conversation is a script in every game, but each has its own machine for it. Their readers
walk a script in the order it is stored and tell a :class:`TalkLines` what is said, asked, set
and checked; an :class:`Expr` is a value in words.
"""

from __future__ import annotations

__all__ = ["OTHERWISE", "Expr", "Row", "TalkLines", "both", "compare", "either"]

import re
from dataclasses import dataclass
from typing import Literal, Optional

from titan._text_list import short_title
from titan.texts import Line, Text

Role = Literal["", "said", "asked", "offers", "when", "does", "code"]
OTHERWISE = "otherwise"
"""What a ``"when"`` line says that holds where the one before it doesn't."""


@dataclass(frozen=True)
class Expr:
    """A value in a script, in words."""

    text: str
    number: Optional[int] = None
    """The value itself, where the script has it."""
    no: str = ""
    """For what is either so or not: how to say that it isn't."""
    joined: bool = False
    """Made of several, so that it needs brackets inside another."""

    @property
    def inner(self) -> str:
        """The text as a part of another expression."""
        return f"({self.text})" if self.joined else self.text

    @property
    def condition(self) -> str:
        """What has to be so for a script to go on."""
        return self.text if self.no else f"{self.inner} is not 0"

    @property
    def denied(self) -> str:
        """The opposite of :attr:`condition`."""
        return self.no or f"{self.inner} is 0"


_OPPOSITE = {
    "is": "is not",
    "is not": "is",
    ">": "<=",
    "<": ">=",
    ">=": "<",
    "<=": ">",
}


def compare(left: Expr, how: str, right: Expr) -> Expr:
    """*left* and *right* compared: *how* is ``is``, ``is not``, ``<``, ``>``, ``<=`` or
    ``>=``. That something which is so or not is 0 says that it isn't."""
    if how in ("is", "is not"):
        if left.no and right.number in (0, 1):
            holds = (right.number == 1) == (how == "is")
            text = (left.text, left.no) if holds else (left.no, left.text)
            return Expr(text[0], no=text[1], joined=left.joined)
        if right.no and left.number in (0, 1):
            return compare(right, how, left)
    return Expr(
        f"{left.inner} {how} {right.inner}",
        no=f"{left.inner} {_OPPOSITE[how]} {right.inner}",
        joined=True,
    )


def both(left: Expr, right: Expr) -> Expr:
    """*left* and *right*."""
    return _joined(left, "and", right)


def either(left: Expr, right: Expr) -> Expr:
    """*left* or *right*."""
    return _joined(left, "or", right)


def _joined(left: Expr, how: Literal["and", "or"], right: Expr) -> Expr:
    other = "or" if how == "and" else "and"

    def side(text: str, word: str) -> str:
        # "a and b or c" can be read in two ways.
        return f"({text})" if f" {other if word == how else how} " in text else text

    return Expr(
        f"{side(left.condition, how)} {how} {side(right.condition, how)}",
        no=f"{side(left.denied, other)} {other} {side(right.denied, other)}",
        joined=True,
    )


@dataclass
class Row:
    """A line that may still move."""

    text: str
    role: Role
    depth: int
    who: str = ""
    at: int = 0
    """Where in the script it comes from."""
    to: Optional[int] = None
    """For what goes on elsewhere: the place in the script."""


class TalkLines:
    """Collects the lines of a conversation, from the first to the last."""

    def __init__(self, *, named: bool = False) -> None:
        self.parts: list[list[Row]] = [[]]
        self.named = named
        """Whether a place in the script is only a name, not one before or after others."""
        self.at = 0
        """Where in the script the next lines come from."""
        self.depth = 0
        """How deep they are."""
        self._ends: list[int] = []
        self._open = False
        """Whether the last thing said goes on with what is said next."""

    @property
    def rows(self) -> list[Row]:
        """The lines of the last part."""
        return self.parts[-1]

    def part(self) -> None:
        """The next lines are a part of their own."""
        self.parts.append([])
        self.depth = 0
        self._ends.clear()
        self._open = False

    def add(self, role: Role, text: str, to: Optional[int] = None) -> None:
        """A line that isn't said."""
        self._open = False
        self.rows.append(Row(text, role, self.depth, at=self.at, to=to))

    def new_line(self) -> None:
        """What is said next has a line of its own."""
        self._open = False

    def go(self, to: int) -> None:
        """The conversation goes on at the place *to* of the script."""
        self.add("does", "", to)

    def say(self, text: str, who: str = "") -> None:
        """What somebody says, a line for each paragraph. What doesn't start on a new line goes
        on the one before."""
        for at, part in enumerate(text.split("\n")):
            part = re.sub(r"[ \t]+", " ", part)
            if at:
                self._open = False
            if not part.strip():
                continue
            last = self.rows[-1] if self._open and self.rows else None
            if (
                last
                and last.role == "said"
                and (last.depth, last.who) == (self.depth, who)
            ):
                gap = "" if last.text.endswith(" ") or part.startswith(" ") else " "
                last.text += gap + part
            else:
                self.rows.append(Row(part, "said", self.depth, who, self.at))
            self._open = True

    # -- For scripts that jump over what isn't so

    def until(self, end: int) -> None:
        """The next lines, up to the place *end*, are one deeper."""
        if self._ends:
            end = min(end, self._ends[-1])
        self._ends.append(end)
        self.depth += 1

    def reach(self, at: int) -> None:
        """The script is at the place *at* now."""
        self.at = at
        while self._ends and self._ends[-1] <= at:
            self._ends.pop()
            self.depth -= 1
            self._open = False

    # -- The result

    def text(self, **details: str | int | float | bool | None) -> Text:
        """All of it. What has nothing under it that would only be so then is left out, and
        so is going on with the next line."""
        parts = _tidied(self.parts)
        for number, part in enumerate(parts):
            kept = []
            for row, following in zip(part, [*part[1:], None]):
                aim = None if row.to is None else self._aim(parts, row.to)
                if row.to is not None and (aim is None or aim[0] is following):
                    continue
                if aim is not None:
                    row.text = row.text or aim[1]
                kept.append(row)
            parts[number] = kept
        parts = _tidied(parts)
        order = {id(row): n for n, row in enumerate(_all(parts))}

        def line(row: Row) -> Line:
            aim = None if row.to is None else self._aim(parts, row.to)
            to = order[id(aim[0])] if aim else None
            return Line(row.text.strip(), row.role, row.depth, row.who, to)

        said = {k: v for k, v in details.items() if v is not None and v != ""}
        return Text(tuple(tuple(map(line, part)) for part in parts), said)

    def _aim(self, parts: list[list[Row]], to: int) -> Optional[tuple[Row, str]]:
        """The line for the place *to*, and how to say that a conversation goes on there: by
        what is said next."""
        best: Optional[tuple[int, int, int]] = None
        for number, part in enumerate(parts):
            for index, row in enumerate(part):
                fits = row.at == to or (row.at > to and not self.named)
                if fits and (best is None or row.at < best[0]):
                    best = (row.at, number, index)
        if best is None:
            return None
        _, number, index = best
        part = parts[number]
        said = next((row.text for row in part[index:] if row.role == "said"), "")
        if not said:
            return part[index], f"goes on with part {number + 1}"
        words = short_title(said.strip('" '), 40)
        return (
            part[index],
            f"goes on at \N{LEFT DOUBLE QUOTATION MARK}{words}\N{RIGHT DOUBLE QUOTATION MARK}",
        )


def _all(parts: list[list[Row]]) -> list[Row]:
    return [row for part in parts for row in part]


def _tidied(parts: list[list[Row]]) -> list[list[Row]]:
    """*parts* without conditions for nothing, those left with something in them."""
    found = (_joined_up(_without_empty(part)) for part in parts)
    return [part for part in found if part]


def _joined_up(rows: list[Row]) -> list[Row]:
    """*rows* with a condition that has nothing but another one in it as one, and with
    ``otherwise, if`` for one in what is so otherwise."""
    kept: list[Row] = []
    at = 0
    while at < len(rows):
        row = rows[at]
        end = at + 1
        while end < len(rows) and rows[end].depth > row.depth:
            end += 1
        inside = _joined_up(rows[at + 1 : end])
        at = end
        kept.append(row)
        nearest = [one for one in inside if one.depth == row.depth + 1]
        first = nearest[0] if nearest else None
        if row.role == "when" and first and _asks_if(first):
            follows = [one for one in nearest[1:] if _goes_on(one)]
            alone = len(follows) == len(nearest) - 1
            other = (
                at < len(rows) and rows[at].depth == row.depth and _goes_on(rows[at])
            )
            joined = ""
            if row.text == OTHERWISE and alone:
                joined = f"{OTHERWISE}, {first.text}"
            elif _asks_if(row) and len(nearest) == 1 and not other:
                joined = f"if {_side(row.text)} and {_side(first.text)}"
            if joined:
                kept.pop()
                first.text = joined
                for one in inside:
                    one.depth -= 1
        kept += inside
    return kept


def _asks_if(row: Row) -> bool:
    return row.role == "when" and row.text.startswith("if ")


def _goes_on(row: Row) -> bool:
    return row.role == "when" and row.text.startswith(OTHERWISE)


def _side(condition: str) -> str:
    """A condition as one side of an "and"."""
    text = condition.removeprefix("if ")
    return f"({text})" if " or " in text else text


def _without_empty(rows: list[Row]) -> list[Row]:
    """*rows* without conditions for nothing."""
    kept: list[Row] = []
    # From the end, so that a condition with only such conditions in it goes as well.
    for row in reversed(rows):
        after = kept[-1] if kept else None
        if row.role == "when" and (after is None or after.depth <= row.depth):
            other = after is not None and after.depth == row.depth
            if row.text.startswith(OTHERWISE) or not (
                other and after.role == "when" and after.text.startswith(OTHERWISE)
            ):
                continue
        kept.append(row)
    kept.reverse()
    return kept
