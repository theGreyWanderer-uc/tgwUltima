"""The World objects, Containers, and Eggs & triggers pages: the flavor's maps, what is on the
chosen one (as a new game starts, or in a save), what one line of it stands for, and which lines
to export. The NPCs, Schedules, Monsters, Object types and Places & zones pages are the same,
with the game's sets of those in place of its maps, and so is the Saves page, with its saves. The Flags
page has more (``backend.flags``)."""

from __future__ import annotations

from typing import Any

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

from titan_desktop.adapter import pictures as pc
from titan_desktop.adapter import placed as pl
from titan_desktop.adapter import screens as sc
from titan_desktop.adapter.flavors import Flavor
from titan_desktop.backend.background import run_in_background
from titan_desktop.backend.contents import ContentsScreen
from titan_desktop.backend.entries import EntryList


class RowList(QAbstractListModel):
    """The places of a kind of object, what is in a container, what somebody carries or does, or
    what uses a flag (``adapter.placed.Rows``). A delegate gets a ``row``."""

    _ROW = Qt.ItemDataRole.UserRole + 1

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._rows = pl.Rows()

    def show(self, rows: pl.Rows) -> None:
        self.beginResetModel()
        self._rows = rows
        self.endResetModel()

    def roleNames(self) -> dict[int, QByteArray]:
        return {self._ROW: QByteArray(b"row")}

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if role != self._ROW or not 0 <= index.row() < len(self._rows):
            return None
        return self._rows.row(index.row())


_GROUPS = {
    "npcs": "people",
    "schedules": "people",
    "monsters": "monsters",
    "saves": "saves",
    "flags": "flags",
    "types": "types",
    "places": "places",
}
"""Page -> which pages stay at the same item; the others stay at the same map."""
_ITEMS = {"maps": "map", "saves": "save"}
"""Group -> what one of its items is called; the others have sets."""
_KEEPING = ("people", "flags")
"""Groups whose lines are the same ones in another item, or in another save: the one looked at stays."""
_OF_NO_SAVE = ("saves", "types", "places")
"""Pages that are the same whichever save is looked at."""


class PlacedView(QObject):
    """What the pages have in common, so going from one to another stays at the same place: the
    save, the map, the person or the flag, and the sprites that are the things' pictures."""

    changed = Signal()  # the save, or the pictures came in
    saveGone = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.save = ""  # its slot; "" = as a new game starts
        self.chosen: dict[
            str, str
        ] = {}  # group of pages -> the key of the map or set chosen by hand
        self.looked_at: dict[
            str, int
        ] = {}  # group of pages -> the number of the line looked at last
        self._tokens: dict[
            str, str
        ] = {}  # set of sprites -> where it is on the shelf; "" = not there (yet)
        self._pages: dict[str, str] = {}  # set of sprites -> the page that shows it
        self._pictures_of: tuple | None = None
        self._reading = 0

    def set_save(self, slot: str) -> None:
        self.save = slot
        self.changed.emit()

    def set_saves(self, slots: set[str]) -> None:
        """The flavor's saves now: a chosen one may have been deleted."""
        if self.save and self.save not in slots:
            self.set_save("")
            self.saveGone.emit()

    def images(self, key: str) -> str:
        """The address of the pictures of the set of sprites *key*, or ``""``: there are none (yet)."""
        token = self._tokens.get(key)
        return f"image://pictures/{token}" if token else ""

    def page_of(self, key: str) -> str:
        """The page that shows the set of sprites *key* (``"sprites"``, ``"tiles"``, ``"gumps"``), or ``""``."""
        return self._pages.get(key, "")

    def show_pictures(self, flavor: Flavor, config: dict, *keys: str) -> None:
        """Open the sets of sprites *keys*, but for those open already; ``""`` = there are none."""
        if (flavor, config) != self._pictures_of:
            self._put_away()
            self._pictures_of = flavor, config
        for key in keys:
            if key and key not in self._tokens:
                self._tokens[key] = ""
                self._open(flavor, config, key)

    def _open(self, flavor: Flavor, config: dict, key: str) -> None:
        reading = self._reading

        def done(found: pc.Pictures | None) -> None:
            if found and reading == self._reading:
                self._tokens[key] = pc.shelf.put(found)
                self._pages[key] = found.subject
                self.changed.emit()

        # A page without pictures says all it knows, so not having them is no error.
        run_in_background(lambda: pl.pictures(flavor, config, key), done)

    def _put_away(self) -> None:
        self._reading += 1
        tokens = [token for token in self._tokens.values() if token]
        self._tokens, self._pages = {}, {}
        if tokens:
            pc.shelf.take_off(tokens)
            self.changed.emit()

    def close(self) -> None:
        self._put_away()


class PlacedScreen(ContentsScreen):
    setChanged = (
        Signal()
    )  # the map or set, how far reading it is, the save, or the pictures

    PARAM = "numbers"

    def __init__(
        self,
        page: str,
        command: tuple[str, ...] | None,
        view: PlacedView,
        parent: QObject | None = None,
        *,
        entries: EntryList | None = None,
    ) -> None:
        self._group = _GROUPS.get(page, "maps")
        super().__init__(
            page,
            _ITEMS.get(self._group, "set"),
            command,
            lambda flavor, config: sc.placed(flavor, config, page, self._save_shown),
            parent,
            entries=entries
            or EntryList(
                search=lambda line: line.search,
                note=lambda line: line.note,
                amount=self._amount,
            ),
        )
        self._view = view
        self._listed_save = ""  # the save the list is of
        self._rows = RowList(self)
        self._screen: pc.Pictures | None = None  # what the open save looked like
        self._screen_token = ""  # where that is on the shelf
        self.contentsChanged.connect(self._show_screen)
        self.contentsChanged.connect(self.setChanged)
        self._entries.selectionChanged.connect(self._remember)
        view.changed.connect(self.setChanged)
        view.saveGone.connect(self._read_again)

    def _amount(self, line: pl.Line) -> str:
        """How many there are of something, or in it."""
        counts = (
            self.page in ("objects", "containers") or self.page == "eggs" and line.count
        )
        return f"{line.count:,}" if counts else ""

    @property
    def _save_shown(self) -> str:
        """The save the list is to be of. The one of the saves themselves has them all."""
        return "" if self.page in _OF_NO_SAVE else self._view.save

    def close(self) -> None:
        super().close()
        self._contents = None
        self._show_screen()

    # -- the list ----------------------------------------------------------
    def refresh(self, flavor: Flavor | None, config: dict) -> None:
        self._listed_save = self._save_shown
        super().refresh(flavor, config)

    @Slot()
    def open(self) -> None:
        if self._listed_save != self._save_shown:
            self._forget()
        elif self._view.chosen.get(self._group):
            super().select(self._view.chosen[self._group])
        looked_at = self._first()
        if looked_at is not None:
            self._entries.go_to(looked_at)
        super().open()

    def _first(self) -> int | None:
        return self._view.looked_at.get(self._group)

    def _remember(self) -> None:
        """The person or flag looked at, for the other page about them and for another save."""
        if (
            self._group in _KEEPING
            and self._entries.current
            and not self._entries.filling
        ):
            self._view.looked_at[self._group] = self._entries.current.number

    def _read_again(self) -> None:
        if self._opened and self._asked:
            self.refresh(*self._asked)

    def _wanted(self) -> str:
        """The item chosen by hand; of the saves, else the one the other pages look at."""
        return (
            self._view.chosen.get(self._group)
            or super()._wanted()
            or (self._view.save if self.page == "saves" else "")
        )

    def _load(self, item: sc.PlacedSet) -> pl.PlacedThings:
        return pl.open_set(item)

    def _read_contents(self) -> None:
        super()._read_contents()
        if (
            isinstance(self._item, sc.PlacedSet)
            and self._asked
            and self._asked[0] is not None
        ):
            self._view.show_pictures(
                *self._asked, self._item.pictures, self._item.portraits
            )

    def _show_screen(self) -> None:
        """Put what the open save looked like where the page finds it."""
        found = (
            self._contents.screen
            if isinstance(self._contents, pl.PlacedThings)
            else None
        )
        if found is self._screen:
            return
        if self._screen_token:
            pc.shelf.take_off([self._screen_token])
        self._screen, self._screen_token = found, pc.shelf.put(found) if found else ""

    # -- what one line stands for ------------------------------------------
    def _look(
        self, item: sc.PlacedSet, contents: pl.PlacedThings, entry: pl.Line
    ) -> dict:
        return pl.preview(contents, entry, item.units)

    def _show_preview(self, preview: dict) -> None:
        self._rows.show(preview.get("rows", pl.Rows()))
        super()._show_preview({k: v for k, v in preview.items() if k != "rows"})

    def _facts(self) -> list[str]:
        """What the page says of all that is listed."""
        facts = [self._count(self._all_there())]
        return (
            [*facts, self._objects(self._contents.entries)]
            if self.page == "objects" and self._all_there()
            else facts
        )

    def _nouns(self) -> tuple[str, str]:
        if self.page == "objects":
            return "kind", "kinds"
        noun = self._item.noun if isinstance(self._item, sc.PlacedSet) else "thing"
        return noun, "people" if noun == "person" else f"{noun}s"

    def _selection_note(self, chosen: list[pl.Line]) -> str:
        return self._objects(chosen) if self.page == "objects" else ""

    @staticmethod
    def _objects(lines) -> str:
        count = sum(line.count for line in lines)
        return "1 object" if count == 1 else f"{count:,} objects"

    # -- QML API ---------------------------------------------------------
    @Slot(str)
    def select(self, key: str) -> None:
        super().select(key)
        self._view.chosen[self._group] = self.key

    @Property(str, constant=True)
    def subject(self) -> str:
        """Which of the pages this is: ``"objects"``, ``"containers"``, ``"eggs"``, ``"npcs"``,
        ``"schedules"``, ``"monsters"``, ``"saves"``, ``"flags"``, ``"types"`` or ``"places"``."""
        return self.page

    @Property(bool, constant=True)
    def ofMaps(self) -> bool:
        """Whether the list on the left is one of maps."""
        return self._group == "maps"

    @Property(bool, notify=setChanged)
    def takesSave(self) -> bool:
        """Whether what is listed can be a save's. When a save turns out to have none, it can
        still be left."""
        items = self._listing.items
        return (
            any("save" in item.args for item in items)
            if items
            else self.page not in ("monsters", *_OF_NO_SAVE)
        )

    @Property(QObject, constant=True)
    def rows(self) -> RowList:
        """What the preview's list shows: the places of a kind of object, what is in a container,
        what somebody carries or does, or what uses a flag."""
        return self._rows

    @Property(str, notify=setChanged)
    def save(self) -> str:
        """The slot of the save the pages look at; ``""`` = as a new game starts."""
        return self._view.save

    @Slot(str)
    def setSave(self, slot: str) -> None:
        if slot != self._view.save:
            self.leaving.emit()
            if self.key:
                self._view.chosen[self._group] = self.key
            self._view.set_save(slot)
            self._read_again()

    @Property("QVariantMap", notify=setChanged)
    def placedSet(self) -> dict:
        """What is on the chosen map, or in the chosen set or save: its ``path``, ``facts``,
        whether it's being read (``reading``), why it can't be (``error``), what a line is called
        (``entryNoun``, ``entryNouns``), ``images`` and ``portraits``, the addresses the
        pictures are under (``<images>/<picture>``), or ``""``, the page that shows the
        pictures (``picturesPage``) and their set there (``pictures``), the address of the save's own
        picture (``screen``), and the key of the ``map`` it was saved on; {} = nothing is chosen."""
        item = self._item
        if not isinstance(item, sc.PlacedSet):
            return {}
        noun, nouns = self._nouns()
        return {
            **item.to_qml(),
            "path": item.path,
            "error": self._error,
            "reading": self._reading_contents,
            "facts": self._facts() if self._contents else [],
            "entryNoun": noun,
            "entryNouns": nouns,
            "images": self._view.images(item.pictures),
            "portraits": self._view.images(item.portraits),
            "pictures": item.pictures,
            "picturesPage": self._view.page_of(item.pictures),
            "screen": f"image://pictures/{self._screen_token}/0/0"
            if self._screen_token
            else "",
            "map": self._contents.map if self._contents else "",
        }
