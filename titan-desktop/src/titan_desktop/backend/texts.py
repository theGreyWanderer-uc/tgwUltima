"""The Conversations, Books & signs, Names & game text and Scripts pages: the flavor's sets of
texts, the texts in the chosen one, what is written in one of them, and which to export."""

from __future__ import annotations

import re
import threading
from typing import Any

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QObject,
    Qt,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import QGuiApplication

from titan_desktop.adapter import screens as sc
from titan_desktop.adapter import texts as tx
from titan_desktop.backend.background import run_in_background
from titan_desktop.backend.contents import ContentsScreen
from titan_desktop.backend.entries import EntryList

PATIENCE_MS = 250
"""How long the list waits for what is found in the texts before it shows the names that match."""

DRAWING_MS = 30
"""How long titan reads nothing more once the window has something new to draw. For that QML asks
for hundreds of small things, and would wait for titan each time: up to a second in all."""


class LineList(QAbstractListModel):
    """The lines of the current text (``adapter.texts.Lines``). A delegate gets a ``line``."""

    _LINE = Qt.ItemDataRole.UserRole + 1

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lines = tx.Lines()

    def show(self, lines: tx.Lines) -> None:
        self.beginResetModel()
        self._lines = lines
        self.endResetModel()

    def roleNames(self) -> dict[int, QByteArray]:
        return {self._LINE: QByteArray(b"line")}

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._lines)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if role != self._LINE or not 0 <= index.row() < len(self._lines):
            return None
        return self._lines.row(index.row())


class TextList(EntryList):
    """The texts of a set. What is typed in the filter goes to the screen, which also looks for
    it in the texts themselves."""

    typed = Signal(str)

    @Slot(str)
    def setFilter(self, text: str) -> None:
        self.typed.emit(text)


class TextScreen(ContentsScreen):
    setChanged = Signal()  # the set, or how far reading it is
    searchChanged = Signal()

    PARAM = "numbers"

    def __init__(
        self, page: str, command: tuple[str, ...] | None, parent: QObject | None = None
    ) -> None:
        entries = TextList(
            search=lambda entry: f"{entry.name} {entry.note}",
            note=self._note,
            amount=self._times,
        )
        super().__init__(
            page,
            "set",
            command,
            lambda flavor, config: sc.texts(flavor, config, page),
            parent,
            entries=entries,
        )
        self._lines = LineList(self)
        self._typed = ""  # what the filter says
        self._words = ""  # what the texts in the list were found by, to mark it
        self._hits: dict[int, tx.Hit] = {}
        self._looking = False  # titan looks through the texts; one search at a time
        self._late = QTimer(self, singleShot=True, interval=PATIENCE_MS)
        self._late.timeout.connect(self._show_names)
        self._drawn = threading.Event()  # titan may read the next text
        self._drawn.set()
        self._drawing = QTimer(self, singleShot=True, interval=DRAWING_MS)
        self._drawing.timeout.connect(self._drawn.set)
        entries.typed.connect(self._filter)
        self.contentsChanged.connect(self._set_changed)

    def _load(self, item: sc.TextSet) -> tx.Texts:
        return tx.open_set(item)

    def _nouns(self) -> tuple[str, str]:
        noun = self._item.noun if isinstance(self._item, sc.TextSet) else "text"
        return noun, f"{noun}s"

    # -- the filter ----------------------------------------------------------
    def _note(self, entry: tx.Heading) -> str:
        hit = self._hits.get(entry.number)
        return hit.excerpt if hit else entry.note

    def _times(self, entry: tx.Heading) -> str:
        hit = self._hits.get(entry.number)
        return f"{hit.count:,}×" if hit and hit.count > 1 else ""

    @property
    def _to_find(self) -> str:
        """The words to look for in the texts. The list has short ones whole, and a number or a
        range (``100-200``) means the texts' own numbers."""
        if (
            self._contents is None
            or self._contents.short
            or re.fullmatch(r"[\d\s-]*", self._typed)
        ):
            return ""
        return " ".join(self._typed.split())

    def _filter(self, text: str) -> None:
        same = text.casefold().split() == self._typed.casefold().split()
        self._typed = text
        if same:
            return
        self._search()

    def _search(self) -> None:
        if not self._to_find:
            self._show_found("", {})
        elif not self._looking:
            self._look_through()
        if self._looking:
            self._late.start()

    def _look_through(self) -> None:
        contents, words = self._contents, self._to_find
        self._looking = True
        self.searchChanged.emit()

        def done(found: dict[int, tx.Hit]) -> None:
            self._looking = False
            if contents is self._contents and words == self._to_find:
                self._show_found(words, found)
            elif self._to_find:  # other words by now, or another set
                self._look_through()
                return
            self.searchChanged.emit()

        def between() -> None:
            if not self._drawn.wait(1):  # the page is gone, and its timer
                self._drawn.set()

        run_in_background(
            lambda: contents.find(words, between), done, lambda _error: done({})
        )

    def _draw_first(self) -> None:
        """There is something new to draw."""
        if self._looking:
            self._drawn.clear()
            self._drawing.start()

    def _show_names(self) -> None:
        """titan is still looking: those with the words in their names are there meanwhile."""
        if self._looking:
            self._show_found("", {})

    def _show_found(self, words: str, hits: dict[int, tx.Hit]) -> None:
        self._late.stop()
        self._words, self._hits = words, hits
        self._draw_first()
        self._entries.show_only(self._typed, hits)

    def _set_changed(self) -> None:
        if self._contents is None:
            self._hits = {}  # of the texts that are gone
        else:
            self._typed = (
                self._entries.filter
            )  # empty for another set, kept for one read again
            if self._to_find:
                self._search()
        self.setChanged.emit()

    def close(self) -> None:
        super().close()
        self._late.stop()
        self._typed = ""
        self._contents = None

    # -- the current text ----------------------------------------------------
    def _look_key(self, item: sc.Choice, entry: tx.Heading) -> tuple:
        return item.key, entry.number, self._words if entry.number in self._hits else ""

    def _look(self, item: sc.TextSet, contents: tx.Texts, entry: tx.Heading) -> dict:
        return tx.preview(contents, entry, self._words)

    def _show_preview(self, preview: dict) -> None:
        self._draw_first()
        self._lines.show(preview.get("lines", tx.Lines()))
        super()._show_preview({k: v for k, v in preview.items() if k != "lines"})

    # -- QML API ---------------------------------------------------------
    @Property(str, constant=True)
    def subject(self) -> str:
        """Which of the pages this is: ``"conversations"``, ``"books"``, ``"text"`` or ``"scripts"``."""
        return self.page

    @Property(QObject, constant=True)
    def lines(self) -> LineList:
        """What is written in the current text, or said in the current conversation."""
        return self._lines

    @Property(bool, notify=searchChanged)
    def searching(self) -> bool:
        """Whether titan is looking through the texts for what the filter says."""
        return self._looking

    @Property("QVariantMap", notify=setChanged)
    def textSet(self) -> dict:
        """The chosen set: its ``path``, ``facts``, whether it's being read (``reading``), why it
        can't be (``error``), what its texts are called (``entryNoun``, ``entryNouns``), and
        whether each is only a name or a message, which the list has whole (``short``); {} =
        none."""
        item = self._item
        if not isinstance(item, sc.TextSet):
            return {}
        noun, nouns = self._nouns()
        return {
            **item.to_qml(),
            "path": item.path,
            "error": self._error,
            "reading": self._reading_contents,
            "facts": [self._count(self._all_there())] if self._contents else [],
            "entryNoun": noun,
            "entryNouns": nouns,
            "short": bool(self._contents and self._contents.short),
        }

    @Slot()
    def copyText(self) -> None:
        """Copy the current text, whole, as titan would export it."""
        entry, contents = self._entries.current, self._contents
        if entry is None or contents is None:
            return

        def done(text: str) -> None:
            QGuiApplication.clipboard().setText(text)
            self.message.emit(f"Copied {self._nouns()[0]} {entry.number}")

        run_in_background(
            lambda: contents.read(entry.number).plain,
            done,
            lambda error: self.message.emit(error.split("\n\n")[0]),
        )
