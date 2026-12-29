from __future__ import annotations

from typing import Any

from PySide6.QtCore import (
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QObject,
    Qt,
    Property,
    Signal,
    Slot,
)


class DictListModel(QAbstractListModel):
    """A list of dicts; each key named in *roles* becomes a QML role."""

    countChanged = Signal()

    def __init__(self, roles: list[str], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._roles = {
            Qt.ItemDataRole.UserRole + 1 + i: name for i, name in enumerate(roles)
        }
        self._items: list[dict[str, Any]] = []

    def roleNames(self) -> dict[int, QByteArray]:
        return {k: QByteArray(v.encode()) for k, v in self._roles.items()}

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._items)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or not 0 <= index.row() < len(self._items):
            return None
        return self._items[index.row()].get(self._roles.get(role, ""))

    def set_items(self, items: list[dict[str, Any]]) -> None:
        self.beginResetModel()
        self._items = list(items)
        self.endResetModel()
        self.countChanged.emit()

    def items(self) -> list[dict[str, Any]]:
        return self._items

    @Slot(int, result="QVariantMap")
    def get(self, row: int) -> dict[str, Any]:
        return self._items[row] if 0 <= row < len(self._items) else {}

    @Slot(str, str, result=int)
    def indexOf(self, key: str, value: str) -> int:
        return next(
            (i for i, it in enumerate(self._items) if str(it.get(key)) == value), -1
        )

    @Property(int, notify=countChanged)
    def count(self) -> int:
        return len(self._items)
