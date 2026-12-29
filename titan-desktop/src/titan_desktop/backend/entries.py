"""A long list of numbered things to look at one of and export some of: an archive's entries,
a set's pictures."""

from __future__ import annotations

import re
from typing import Any, Callable, Container, Protocol

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QObject,
    Qt,
    Signal,
    Slot,
)


class Entry(Protocol):
    @property
    def number(self) -> int: ...

    @property
    def name(self) -> str: ...


class EntryList(QAbstractListModel):
    """Numbered things: those the filter lets through, and which are selected. Selecting
    works as in Explorer: a click, Ctrl to add one, Shift for a range. A delegate gets a row's
    ``entry``: its ``number``, ``name``, whether it's ``chosen``, and what the page adds
    (*more*: key -> function of the entry). One role with all of it, because QML asks for
    each role of each row by itself, and scrolling stalls on hundreds of questions. (A ListView
    wants to know the heading a row is under by itself: *section* of the entry.) The filter looks
    through what *search* gives of an entry; of those, only the ones *narrow* is true of are shown."""

    rowsChanged = Signal()
    selectionChanged = Signal()  # the selected entries, or the current one

    _ENTRY = Qt.ItemDataRole.UserRole + 1
    _SECTION = _ENTRY + 1

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        search: Callable[[Any], str] = lambda entry: entry.name,
        narrow: Callable[[Any], bool] | None = None,
        section: Callable[[Any], str] = lambda _entry: "",
        **more: Callable[[Any], Any],
    ) -> None:
        super().__init__(parent)
        self._search = search
        self._narrow = narrow
        self._section = section
        self._more = more
        self._all: tuple[Entry, ...] = ()
        self._rows: tuple[Entry, ...] = ()  # what the filter shows
        self._row_of: dict[int, int] = {}
        self._chosen: set[int] = set()
        self._current: Entry | None = None  # the one the preview shows
        self._anchor = -1  # where a Shift selection starts
        self._filter = ""
        self._found: Container[
            int
        ] = ()  # the numbers of entries the filter shows whatever they're called
        self.filling = (
            False  # other entries are coming in: what's selected now is nobody's choice
        )

    # -- model -----------------------------------------------------------
    def roleNames(self) -> dict[int, QByteArray]:
        return {
            self._ENTRY: QByteArray(b"entry"),
            self._SECTION: QByteArray(b"section"),
        }

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        row = index.row()
        if role not in (self._ENTRY, self._SECTION) or not 0 <= row < len(self._rows):
            return None
        entry = self._rows[row]
        if role == self._SECTION:
            return self._section(entry)
        return {
            "number": entry.number,
            "name": entry.name,
            "chosen": entry.number in self._chosen,
            **{key: value(entry) for key, value in self._more.items()},
        }

    # -- python API ------------------------------------------------------
    @property
    def chosen(self) -> list[Entry]:
        return [e for e in self._rows if e.number in self._chosen]

    @property
    def current(self) -> Entry | None:
        return self._current

    def set_entries(
        self,
        entries: tuple[Entry, ...],
        keep_filter: bool = False,
        first: int | None = None,
    ) -> None:
        """Another item's entries, or the same one's read again (*keep_filter*): the one with the
        number *first* is selected, or the first one shown."""
        self.filling = True
        self._all = entries
        if not keep_filter:
            self._filter, self._found = "", ()
        rows = self._filtered()
        self._show(rows)
        row = self._row_of.get(first, 0) if first is not None else 0
        self._choose({rows[row].number} if rows else set(), rows[row] if rows else None)
        self.filling = False

    def go_to(self, number: int) -> None:
        """Select the entry with this *number*, if it's shown."""
        if number in self._row_of and (
            self._current is None or self._current.number != number
        ):
            self.pick(self._row_of[number])

    def _filtered(self) -> tuple[Entry, ...]:
        tests = [_matches(word) for word in self._filter.casefold().split()]
        entries = tuple(filter(self._narrow, self._all)) if self._narrow else self._all
        if not tests:
            return entries
        texts = ((entry, self._search(entry).casefold()) for entry in entries)
        return tuple(
            entry
            for entry, text in texts
            if entry.number in self._found
            or all(test(entry.number, text) for test in tests)
        )

    def _show(self, rows: tuple[Entry, ...]) -> None:
        self.beginResetModel()
        self._rows = rows
        self._row_of = {e.number: row for row, e in enumerate(rows)}
        self.endResetModel()
        self.rowsChanged.emit()

    def _choose(
        self, chosen: set[int], current: Entry | None, anchor: int | None = None
    ) -> None:
        changed = [
            self._row_of[number]
            for number in chosen ^ self._chosen
            if number in self._row_of
        ]
        self._chosen, self._current = chosen, current
        self._anchor = (
            anchor if anchor is not None else current.number if current else -1
        )
        for first, last in _runs(
            changed
        ):  # not all rows: QML asks again about each one in sight
            self.dataChanged.emit(self.index(first), self.index(last), [self._ENTRY])
        self.selectionChanged.emit()

    # -- QML API ---------------------------------------------------------
    @Property(int, notify=rowsChanged)
    def count(self) -> int:
        return len(self._rows)

    @Property(int, notify=rowsChanged)
    def total(self) -> int:
        return len(self._all)

    @Property(bool, notify=rowsChanged)
    def named(self) -> bool:
        """Whether entries have names, to show and to filter by."""
        return any(e.name for e in self._all)

    @Property(str, notify=rowsChanged)
    def filter(self) -> str:
        """The filter in use, for a page that is opened again."""
        return self._filter

    @Property(int, notify=selectionChanged)
    def currentRow(self) -> int:
        return self._row_of.get(self._current.number, -1) if self._current else -1

    @Property(int, notify=selectionChanged)
    def chosenCount(self) -> int:
        return len(self._chosen)

    @Slot(str)
    def setFilter(self, text: str) -> None:
        """Show the entries that match every word: a number, a range (``100-200``) or part of
        the name. A hidden entry is no longer selected, so what's exported is in sight."""
        same = text.casefold().split() == self._filter.casefold().split()
        self._filter = text
        if not same:
            self.filter_again()

    def show_only(self, text: str, found: Container[int]) -> None:
        """Filter by *text*, and also show the entries whose numbers are *found*."""
        self._filter, self._found = text, found
        self.filter_again()

    def touch(self, numbers: Container[int]) -> None:
        """What the page says of the entries with these *numbers* is different now, and maybe whether
        *narrow* is true of them."""
        if self._filtered() != self._rows:
            self.filter_again()
            return
        for first, last in _runs(
            [row for number, row in self._row_of.items() if number in numbers]
        ):
            self.dataChanged.emit(self.index(first), self.index(last), [self._ENTRY])

    def filter_again(self) -> None:
        """Show what the filter and *narrow* let through now. A hidden entry is no longer selected."""
        rows = self._filtered()
        self._show(rows)
        chosen = self._chosen & self._row_of.keys()
        current = (
            self._current
            if self._current and self._current.number in self._row_of
            else None
        )
        if not chosen and rows:
            current, chosen = rows[0], {rows[0].number}
        elif current is None and rows:
            current = next(e for e in rows if e.number in chosen)
        self._choose(chosen, current)

    @Slot(int, bool, bool)
    def pick(self, row: int, toggle: bool = False, extend: bool = False) -> None:
        """A click on *row*, with Ctrl (*toggle*) or Shift (*extend*)."""
        if not 0 <= row < len(self._rows):
            return
        entry = self._rows[row]
        if extend and self._anchor in self._row_of:
            first, last = sorted((self._row_of[self._anchor], row))
            chosen = {e.number for e in self._rows[first : last + 1]}
            self._choose(
                chosen | self._chosen if toggle else chosen, entry, self._anchor
            )
        else:
            self._choose(
                self._chosen ^ {entry.number} if toggle else {entry.number}, entry
            )

    @Slot(int, bool)
    def move(self, step: int, extend: bool = False) -> None:
        """The arrow keys: *step* rows on from the current one."""
        self.pick(
            max(0, min(len(self._rows) - 1, max(0, self.currentRow) + step)),
            False,
            extend,
        )

    @Slot()
    def selectAll(self) -> None:
        if self._rows:
            self._choose(
                set(self._row_of), self._current or self._rows[0], self._anchor
            )


def _runs(rows: list[int]) -> list[tuple[int, int]]:
    """The rows as few spans, first and last of each. Many pieces count as one long span."""
    spans: list[tuple[int, int]] = []
    for row in sorted(rows):
        if spans and row == spans[-1][1] + 1:
            spans[-1] = spans[-1][0], row
        else:
            spans.append((row, row))
    return spans if len(spans) <= 20 else [(spans[0][0], spans[-1][1])]


def _matches(word: str) -> Callable[[int, str], bool]:
    """The test one word of a filter stands for, of an entry's number and its text."""
    span = re.fullmatch(r"(\d+)-(\d+)", word)
    if span:
        first, last = int(span[1]), int(span[2])
        return lambda number, text: first <= number <= last or word in text
    if word.isdecimal():  # whole numbers only: 9 isn't 19
        inside = re.compile(rf"(?<!\d)0*{int(word)}(?!\d)")
        return lambda number, text: number == int(word) or bool(inside.search(text))
    return lambda _number, text: word in text
