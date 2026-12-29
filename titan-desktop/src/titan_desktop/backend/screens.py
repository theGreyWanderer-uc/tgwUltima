"""Pages with a screen of their own: a list from titan, the item chosen in it, and the
titan command that works on that item.

A :class:`Screen` holds the list; ``Workspace`` runs the command. A subject whose items
have more to show extends it (:class:`PaletteScreen`, ``backend.contents.ContentsScreen``).
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot

from titan_desktop.adapter import screens as sc
from titan_desktop.adapter.flavors import Flavor
from titan_desktop.backend.background import run_in_background


class Screen(QObject):
    changed = Signal()  # the list, whether it's being read, or the chosen item
    itemChanged = Signal()  # the chosen item, so what the form holds fixed
    leaving = Signal()  # another item is about to be chosen by hand
    message = Signal(str)

    def __init__(
        self,
        page: str,
        noun: str,
        command: tuple[str, ...] | None,
        read: Callable[[Flavor, dict], sc.Listing],
        parent: QObject | None = None,
        *,
        options: tuple[str, ...] = (),
    ) -> None:
        super().__init__(parent)
        self.page = page  # titan's subject, the page's id
        self.command = command  # None: titan has no list for this game
        self.options = options  # the command's parameters offered first
        self._noun = noun
        self._read = read
        self._listing = sc.Listing()
        self._item: sc.Choice | None = None
        self._loading = command is not None
        self._reading = 0  # which read counts: the latest

    # -- python API ------------------------------------------------------
    @property
    def item(self) -> sc.Choice | None:
        return self._item

    @property
    def args(self) -> dict[str, str]:
        """The chosen item's values for the command."""
        return dict(self._item.args) if self._item else {}

    @property
    def ready(self) -> bool:
        """Whether there's something for a run to work on."""
        return self._item is not None

    @property
    def run_title(self) -> str:
        """What a run with :attr:`args` works on, to name its result."""
        return self.title

    @property
    def all_args(self) -> dict[str, str] | None:
        """The values for a run over everything, or ``None``: titan's command can't."""
        return self._listing.all_args

    @property
    def all_title(self) -> str:
        return f"All {len(self._listing.items)} {self._noun}s"

    def refresh(self, flavor: Flavor | None, config: dict) -> None:
        """Read the list again, off the UI thread. The chosen item stays chosen while titan
        still lists it."""
        self._reading += 1
        if flavor is None or self.command is None:
            return
        reading = self._reading

        def done(found: sc.Listing) -> None:
            if reading != self._reading:
                return
            loading, self._loading = self._loading, False
            if found == self._listing and not loading:
                return  # read again, and nothing changed: leave the page alone
            old, wanted = self._item, self._wanted()
            self._listing = found
            self._item = next(
                (i for i in found.items if i.key == wanted),
                found.items[0] if found.items else None,
            )
            self.changed.emit()
            self.itemChanged.emit()
            if old is not None and all(i.key != old.key for i in found.items):
                self.message.emit(f"titan no longer lists the {self._noun} {old.title}")

        run_in_background(
            lambda: self._read(flavor, config), done, lambda _e: done(sc.Listing())
        )

    def _wanted(self) -> str:
        """The key of the item to choose in a list just read: still the same one."""
        return self._item.key if self._item else ""

    def _forget(self) -> None:
        """What is listed no longer counts, and another list is about to be read."""
        self._listing, self._item, self._loading = sc.Listing(), None, True
        self.changed.emit()
        self.itemChanged.emit()

    def close(self) -> None:
        self._reading += 1  # nobody is left to show an answer still on its way

    # -- QML API ---------------------------------------------------------
    @Property("QVariantList", notify=changed)
    def items(self) -> list:
        """What titan lists (``key``, ``title``, ``notes``)."""
        return [item.to_qml() for item in self._listing.items]

    @Property(bool, notify=changed)
    def loading(self) -> bool:
        return self._loading

    @Property(str, notify=changed)
    def key(self) -> str:
        return self._item.key if self._item else ""

    @Property(str, notify=changed)
    def title(self) -> str:
        return self._item.title if self._item else ""

    @Property(bool, notify=changed)
    def hasAll(self) -> bool:
        """Whether titan's command can work on the whole list in one run."""
        return self._listing.all_args is not None

    @Property(str, constant=True)
    def noun(self) -> str:
        """What one item is called: ``"map"``."""
        return self._noun

    @Slot(str)
    def select(self, key: str) -> None:
        found = next((i for i in self._listing.items if i.key == key), None)
        if found is not None and found is not self._item:
            self.leaving.emit()
            self._item = found
            self.changed.emit()
            self.itemChanged.emit()


class PaletteScreen(Screen):
    paletteChanged = Signal()  # PySide drops a notify signal that is the base class's

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.itemChanged.connect(self.paletteChanged)

    @Property("QVariantMap", notify=paletteChanged)
    def palette(self) -> dict:
        """The chosen palette with its colours (``PaletteChoice.detail``); {} = none."""
        return self._item.detail() if isinstance(self._item, sc.PaletteChoice) else {}

    @Slot(str, result="QVariantList")
    def strip(self, key: str) -> list:
        """A short palette's colours, to draw it in the list (a UO hue); ``[]`` for a full
        one, whose colours say nothing at that size."""
        item = next((i for i in self._listing.items if i.key == key), None)
        colors = item.colors if isinstance(item, sc.PaletteChoice) else ()
        return list(colors) if len(colors) <= 32 else []
