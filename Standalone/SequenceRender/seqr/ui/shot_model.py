"""shot_model.py — the shot grid as a Qt table model over a ``SequenceView``.

The model never edits the manifest itself. A checkbox click is handed to
``on_toggle(shot, enabled)``; the window applies it through
``SequenceSession.set_enabled`` and gives the model the new view.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor

from seqr.core.session import SequenceView

COLUMNS = ("", "Shot", "Frames", "Length", "Master", "Last render", "Notes")
COL_ENABLED, COL_SHOT, COL_FRAMES, COL_LENGTH, COL_MASTER, COL_RENDER, COL_NOTES = range(len(COLUMNS))

STATUS_COLORS = {
    "current": QColor("#6fcf7f"),
    "behind": QColor("#f0a500"),
    "missing": QColor("#ff2b56"),
    "unknown": QColor("#7a7a7a"),
}
MUTED = QColor("#5a5a5a")
WARN = QColor("#f0a500")
DONE = QColor("#6fcf7f")


class ShotTableModel(QAbstractTableModel):
    def __init__(self, on_toggle: Callable[[str, bool], None], parent=None) -> None:
        super().__init__(parent)
        self._view: SequenceView | None = None
        self._names: list[str] = []
        self._on_toggle = on_toggle

    # ---- data in ----------------------------------------------------------------

    def set_view(self, view: SequenceView | None) -> None:
        self.beginResetModel()
        self._view = view
        self._names = view.shot_names() if view else []
        self.endResetModel()

    def update_view(self, view: SequenceView) -> None:
        """Same shots, new values (a toggle): repaint without losing the selection."""
        self._view = view
        if self._names:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self._names) - 1, len(COLUMNS) - 1))

    def shot_at(self, row: int) -> str:
        return self._names[row]

    def row_of(self, shot: str) -> int:
        return self._names.index(shot)

    # ---- Qt model ---------------------------------------------------------------

    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._names)

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):  # noqa: N802
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return COLUMNS[section]
        return None

    def flags(self, index):
        base = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if index.column() == COL_ENABLED and not self._entry(index.row())["problems"]:
            base |= Qt.ItemIsUserCheckable
        return base

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or self._view is None:
            return None
        name = self._names[index.row()]
        entry = self._entry(index.row())
        col = index.column()

        if role == Qt.CheckStateRole and col == COL_ENABLED:
            return Qt.Checked if entry["enabled"] else Qt.Unchecked
        if role == Qt.DisplayRole:
            return self._display(name, entry, col)
        if role == Qt.ForegroundRole:
            return self._color(name, entry, col)
        if role == Qt.ToolTipRole:
            return self._tooltip(entry, col)
        if role == Qt.TextAlignmentRole and col in (COL_FRAMES, COL_LENGTH):
            return int(Qt.AlignRight | Qt.AlignVCenter)
        return None

    def setData(self, index, value, role=Qt.EditRole):  # noqa: N802
        if role != Qt.CheckStateRole or index.column() != COL_ENABLED:
            return False
        checked = Qt.CheckState(value) == Qt.Checked
        self._on_toggle(self._names[index.row()], checked)
        return True

    # ---- helpers ----------------------------------------------------------------

    def _entry(self, row: int) -> dict:
        return self._view.manifest["shots"][self._names[row]]

    def _display(self, name: str, entry: dict, col: int):
        fr = entry["frame_range"]
        if col == COL_SHOT:
            return name
        if col == COL_FRAMES:
            return f"{fr[0]}-{fr[1]}" if fr else "-"
        if col == COL_LENGTH:
            return str(fr[1] - fr[0] + 1) if fr else "-"
        if col == COL_MASTER:
            return entry["master_status"]
        if col == COL_RENDER:
            summary = self._view.renders.get(name)
            return summary.label if summary else "none"
        if col == COL_NOTES:
            return "; ".join(entry["problems"] + entry.get("warnings", []))
        return None

    def _color(self, name: str, entry: dict, col: int):
        if col == COL_MASTER:
            return STATUS_COLORS.get(entry["master_status"])
        if entry["problems"]:
            return MUTED
        if col == COL_NOTES and entry.get("warnings"):
            return WARN
        if col == COL_RENDER:
            summary = self._view.renders.get(name)
            if summary and summary.complete:
                return DONE
        return None

    @staticmethod
    def _tooltip(entry: dict, col: int):
        if col == COL_MASTER:
            return (f"{entry['lighting_master']}\n\nFile-only check. USD Super's Department "
                    "masters panel is the authority and does rebuilds.")
        if col in (COL_NOTES, COL_ENABLED) and (entry["problems"] or entry.get("warnings")):
            return "\n".join(entry["problems"] + entry.get("warnings", []))
        return None
