"""A page whose items hold many numbered things: archives with their entries, sets of
pictures. One item is open; its entries are listed, one of them is looked at, and the
selected ones are what Export writes.
"""

from __future__ import annotations

from typing import Any, Callable, Protocol

from PySide6.QtCore import Property, QObject, Signal, Slot

from titan_desktop.adapter import screens as sc
from titan_desktop.adapter.flavors import Flavor
from titan_desktop.backend.background import run_in_background
from titan_desktop.backend.entries import Entry, EntryList
from titan_desktop.backend.screens import Screen

# Windows takes command lines up to 32,767 characters. A selection that would need more, in
# hundreds of separate pieces, can't be one run.
MAX_NUMBERS_TEXT = 30_000


class Contents(Protocol):
    @property
    def entries(self) -> tuple[Entry, ...]: ...


class ContentsScreen(Screen):
    # PySide drops a notify signal that is the base class's, so these are its own.
    contentsChanged = Signal()  # the open item, or how far reading it is
    exportChanged = Signal()  # what Export would do
    previewChanged = Signal()

    PARAM = "entries"  # the command's parameter that takes the entries' numbers

    def __init__(
        self,
        page: str,
        noun: str,
        command: tuple[str, ...] | None,
        read: Callable[[Flavor, dict], sc.Listing],
        parent: QObject | None = None,
        *,
        entries: EntryList,
    ) -> None:
        super().__init__(page, noun, command, read, parent)
        self._asked: tuple[Flavor | None, dict] | None = None
        self._opened = False
        entries.setParent(self)
        self._entries = entries
        self._shown: sc.Choice | None = None  # the item whose entries are listed
        self._contents: Contents | None = None  # None: not read yet, or it can't be
        self._reading_contents = False
        self._error = ""
        self._preview: dict = {}
        self._contents_read = self._preview_read = 0  # which read counts: the latest
        self.itemChanged.connect(self._read_contents)
        entries.selectionChanged.connect(self._read_preview)
        entries.selectionChanged.connect(self.exportChanged)

    # -- what a subclass gives (both run off the UI thread) -----------------
    def _load(self, item: Any) -> Contents:
        raise NotImplementedError

    def _look(self, item: Any, contents: Any, entry: Any) -> dict:
        """What the preview shows of *entry*, its ``number`` among it."""
        raise NotImplementedError

    def _look_key(self, item: sc.Choice, entry: Entry) -> tuple:
        """What the preview depends on: it's read again when this changes."""
        return item.key, entry.number

    def _settle(self, contents: Any) -> None:
        """An item's contents were read, and are about to be listed."""

    def _nouns(self) -> tuple[str, str]:
        """What one entry of the open item is called, and several."""
        return "entry", "entries"

    def _first(self) -> int | None:
        """The number of the entry to select when an item opens; ``None``: the first."""
        return None

    def _selection_note(self, chosen: list[Any]) -> str:
        """Said after how many entries are selected."""
        return ""

    # -- the list ----------------------------------------------------------
    def refresh(self, flavor: Flavor | None, config: dict) -> None:
        """Finding the items reads files, so it waits until the page is opened."""
        self._asked = (flavor, config)
        if self._opened:
            super().refresh(flavor, config)

    @Slot()
    def open(self) -> None:
        """The page shows: list the items (again, in case they changed meanwhile)."""
        self._opened = True
        if self._asked:
            self.refresh(*self._asked)

    def close(self) -> None:
        super().close()
        self._contents_read += 1
        self._preview_read += 1

    def _read_contents(self) -> None:
        item = self._item
        if item == self._shown:
            return
        same = bool(
            item and self._shown and item.key == self._shown.key
        )  # its file changed
        self._shown = item
        self._contents_read += 1
        reading = self._contents_read
        self._contents = None
        self._error = getattr(item, "error", "")
        self._reading_contents = item is not None and not self._error
        self._entries.set_entries((), same)
        self.contentsChanged.emit()
        if not self._reading_contents:
            return

        def done(contents: Contents | None, error: str = "") -> None:
            if reading != self._contents_read:
                return
            self._contents, self._error, self._reading_contents = contents, error, False
            if contents:
                self._settle(contents)
            self._entries.set_entries(
                contents.entries if contents else (), same, self._first()
            )
            self.contentsChanged.emit()

        run_in_background(
            lambda: self._load(item),
            done,
            lambda error: done(None, error.split("\n\n")[0]),
        )

    def _read_preview(self) -> None:
        item, contents, entry = self._shown, self._contents, self._entries.current
        self._preview_read += 1
        reading = self._preview_read
        if entry is None or item is None or contents is None:
            self._show_preview({})
            return
        key = self._look_key(item, entry)
        if self._preview.get("key") == key:
            return

        def done(found: dict) -> None:
            if reading == self._preview_read:
                self._show_preview({**found, "key": key})

        run_in_background(
            lambda: self._look(item, contents, entry),
            done,
            lambda error: done(
                {
                    "number": entry.number,
                    "name": entry.name,
                    "error": error.split("\n\n")[0],
                }
            ),
        )

    def _show_preview(self, preview: dict) -> None:
        if preview or self._preview:
            self._preview = preview
            self.previewChanged.emit()

    # -- what a run works on ------------------------------------------------
    def _all_there(self) -> int:
        return len(self._contents.entries) if self._contents else 0

    def _item_args(self) -> dict[str, str]:
        """The open item's values for the command, without the selection."""
        return dict(self._item.args) if self._item else {}

    @property
    def args(self) -> dict[str, str]:
        """The item's values, with the selected entries' numbers; none for all of them."""
        args = self._item_args()
        if args and self._entries.chosenCount < self._all_there():
            args[self.PARAM] = sc.entries_text(e.number for e in self._entries.chosen)
        return args

    @property
    def ready(self) -> bool:
        return self.canExport

    @property
    def run_title(self) -> str:
        chosen = self._entries.chosen
        if len(chosen) == self._all_there():
            return self.all_title
        what = (
            f"{self._nouns()[0]} {chosen[0].number}"
            if len(chosen) == 1
            else self._count(len(chosen))
        )
        return f"{self.title}, {what}"

    @property
    def all_args(self) -> dict[str, str] | None:
        return self._item_args() or None

    @property
    def all_title(self) -> str:
        return self.title

    def _count(self, entries: int) -> str:
        one, several = self._nouns()
        return f"1 {one}" if entries == 1 else f"{entries:,} {several}"

    # -- QML API ---------------------------------------------------------
    @Property(QObject, constant=True)
    def entries(self) -> EntryList:
        return self._entries

    @Property("QVariantMap", notify=previewChanged)
    def preview(self) -> dict:
        """The current entry; {} = none."""
        return {k: v for k, v in self._preview.items() if k != "key"}

    @Property(bool, notify=exportChanged)
    def canExport(self) -> bool:
        return self._entries.chosenCount > 0 and not self.tooMany

    @Property(bool, notify=exportChanged)
    def tooMany(self) -> bool:
        """Whether the selection is in too many pieces for one run of titan."""
        return len(self.args.get(self.PARAM, "")) > MAX_NUMBERS_TEXT

    @Property(str, notify=exportChanged)
    def selectionText(self) -> str:
        chosen = self._entries.chosen
        if not chosen:
            return "Nothing selected"
        what = (
            f"{self._nouns()[0].capitalize()} {chosen[0].number}"
            if len(chosen) == 1
            else self._count(len(chosen))
        )
        note = self._selection_note(chosen)
        return f"{what} selected, {note}" if note else f"{what} selected"
