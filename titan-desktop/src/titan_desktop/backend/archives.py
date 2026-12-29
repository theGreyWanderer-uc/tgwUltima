"""The Archives page: the flavor's container files, what's in the chosen one, and which of
its entries to export."""

from __future__ import annotations

from PySide6.QtCore import Property, Signal

from titan_desktop.adapter import screens as sc
from titan_desktop.backend.contents import ContentsScreen
from titan_desktop.backend.entries import EntryList


class ArchiveScreen(ContentsScreen):
    archiveChanged = Signal()  # PySide drops a notify signal that is the base class's

    def __init__(self, *args) -> None:
        super().__init__(
            *args, entries=EntryList(amount=lambda entry: sc.size_text(entry.size))
        )
        self.contentsChanged.connect(self.archiveChanged)

    def _load(self, item: sc.ArchiveChoice) -> sc.ArchiveContents:
        return sc.archive_contents(item)

    def _look(
        self, item: sc.ArchiveChoice, contents: sc.ArchiveContents, entry: sc.Entry
    ) -> dict:
        return sc.entry_preview(item, entry)

    def _selection_note(self, chosen: list[sc.Entry]) -> str:
        return sc.size_text(sum(entry.size for entry in chosen))

    @Property("QVariantMap", notify=archiveChanged)
    def archive(self) -> dict:
        """The chosen archive: ``facts`` about it, its ``path``, whether it's being read
        (``reading``) and why it can't be (``error``); {} = none."""
        item, contents = self._item, self._contents
        if not isinstance(item, sc.ArchiveChoice):
            return {}
        facts = [item.kind, sc.size_text(item.size)]
        if isinstance(contents, sc.ArchiveContents) and contents.slots:
            used = len(contents.entries)
            facts.insert(
                1,
                f"{used:,} of {contents.slots:,} entries used"
                if used < contents.slots
                else self._count(used),
            )
        return {
            **item.to_qml(),
            "path": item.path,
            "error": self._error,
            "reading": self._reading_contents,
            "facts": [fact for fact in facts if fact],
        }
