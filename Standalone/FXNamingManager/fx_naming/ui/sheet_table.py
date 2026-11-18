"""
sheet_table.py — the editable sheet of authored conventions.

Holds the working copy of the sheet. Nothing here writes to the database; the
main window reads ``conventions()`` when the supe saves. That split is what
makes "Revert" possible and keeps a half-edited sheet off the network share.

Token cells are read-only: a convention's five tokens are its identity, so
changing one is adding a different convention (remove the row and author the
new one). Notes and Active are editable in place.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
)

from ..core import FIELD_LABELS, FIELDS, Issue, NamingConvention, has_errors, sort_key

_COLUMNS = [FIELD_LABELS[f] for f in FIELDS] + ["Full Name", "Notes", "Active"]
_COL_FULL_NAME = len(FIELDS)
_COL_NOTES = _COL_FULL_NAME + 1
_COL_ACTIVE = _COL_NOTES + 1

_RED = QColor("#ff2b56")
_AMBER = QColor("#f0a500")
_GREEN = QColor("#6fcf7f")
_DIM = QColor("#666666")


class SheetTable(QTableWidget):
    """Working copy of the show's naming sheet."""

    sheet_changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(0, len(_COLUMNS), parent)
        self._conventions: list[NamingConvention] = []
        self._issues: dict[int, list[Issue]] = {}
        self._loading = False

        self.setHorizontalHeaderLabels(_COLUMNS)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setAlternatingRowColors(False)
        self.verticalHeader().setVisible(False)
        self.setSortingEnabled(False)  # order is derived from sort_key()

        header = self.horizontalHeader()
        for column in range(len(FIELDS)):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(_COL_FULL_NAME, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(_COL_NOTES, QHeaderView.Stretch)
        header.setSectionResizeMode(_COL_ACTIVE, QHeaderView.ResizeToContents)

        self.itemChanged.connect(self._on_item_changed)

    # ---- data in / out -----------------------------------------------------

    def set_conventions(self, conventions: list[NamingConvention]) -> None:
        self._conventions = sorted(conventions, key=sort_key)
        self._issues = {}
        self._repopulate()

    def conventions(self) -> list[NamingConvention]:
        """The working sheet, in display order."""
        return list(self._conventions)

    def add_conventions(self, conventions: list[NamingConvention]) -> tuple[int, list[str]]:
        """Append conventions, skipping ones already on the sheet.

        Returns ``(added_count, skipped_names)``. Skips are reported rather than
        silently dropped: a supe adding a cross-product needs to know which
        combinations were already authored.
        """
        existing = {c.full_name for c in self._conventions}
        added: list[NamingConvention] = []
        skipped: list[str] = []
        for conv in conventions:
            if conv.full_name in existing:
                skipped.append(conv.full_name)
                continue
            existing.add(conv.full_name)
            added.append(conv)

        if added:
            self._conventions = sorted(self._conventions + added, key=sort_key)
            self._repopulate()
            self.sheet_changed.emit()
            self._select_names({c.full_name for c in added})
        return len(added), skipped

    def remove_selected(self) -> list[str]:
        """Drop the selected rows from the working sheet. Returns their names.

        Dropping a row here only removes it from the sheet in memory. On save,
        a row that was previously in the database is retired (``active = 0``),
        never deleted — see ``NamingDatabase.save_sheet``.
        """
        rows = sorted({index.row() for index in self.selectedIndexes()}, reverse=True)
        removed = [self._conventions[r].full_name for r in rows if 0 <= r < len(self._conventions)]
        for row in rows:
            if 0 <= row < len(self._conventions):
                del self._conventions[row]
        if removed:
            self._repopulate()
            self.sheet_changed.emit()
        return removed

    def selected_conventions(self) -> list[NamingConvention]:
        rows = sorted({index.row() for index in self.selectedIndexes()})
        return [self._conventions[r] for r in rows if 0 <= r < len(self._conventions)]

    # ---- validation display ------------------------------------------------

    def set_issues(self, issues: dict[int, list[Issue]]) -> None:
        """Highlight rows by validation outcome (row index -> issues)."""
        self._issues = issues
        self._apply_row_colors()

    # ---- rendering ---------------------------------------------------------

    def _repopulate(self) -> None:
        self._loading = True
        try:
            self.setRowCount(len(self._conventions))
            for row, conv in enumerate(self._conventions):
                for column, field in enumerate(FIELDS):
                    item = QTableWidgetItem(getattr(conv, field))
                    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    self.setItem(row, column, item)

                name_item = QTableWidgetItem(conv.full_name)
                name_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                if conv.created_by:
                    name_item.setToolTip(
                        f"Added by {conv.created_by}"
                        + (f" on {conv.created_at[:10]}" if conv.created_at else "")
                    )
                self.setItem(row, _COL_FULL_NAME, name_item)

                notes_item = QTableWidgetItem(conv.notes)
                notes_item.setFlags(
                    Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsEditable
                )
                self.setItem(row, _COL_NOTES, notes_item)

                active_item = QTableWidgetItem()
                active_item.setFlags(
                    Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable
                )
                active_item.setCheckState(Qt.Checked if conv.active else Qt.Unchecked)
                active_item.setToolTip(
                    "Unchecked = retired. Retired names stay in the database so "
                    "existing caches remain resolvable."
                )
                self.setItem(row, _COL_ACTIVE, active_item)
        finally:
            self._loading = False
        self._apply_row_colors()

    def _apply_row_colors(self) -> None:
        for row, conv in enumerate(self._conventions):
            issues = self._issues.get(row, [])
            if has_errors(issues):
                color = _RED
            elif issues:
                color = _AMBER
            elif not conv.active:
                color = _DIM
            else:
                color = None

            tooltip = "\n".join(str(i) for i in issues)
            for column in range(self.columnCount()):
                item = self.item(row, column)
                if item is None:
                    continue
                item.setForeground(color if color is not None else self.palette().text())
                if tooltip and column != _COL_ACTIVE:
                    item.setToolTip(tooltip)

            name_item = self.item(row, _COL_FULL_NAME)
            if name_item is not None and color is None:
                name_item.setForeground(_GREEN)

    def _select_names(self, names: set[str]) -> None:
        self.clearSelection()
        for row, conv in enumerate(self._conventions):
            if conv.full_name in names:
                self.selectRow(row)
        rows = [r for r, c in enumerate(self._conventions) if c.full_name in names]
        if rows:
            self.scrollToItem(self.item(rows[0], 0))

    # ---- edits -------------------------------------------------------------

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._loading:
            return
        row = item.row()
        if not 0 <= row < len(self._conventions):
            return
        conv = self._conventions[row]

        if item.column() == _COL_NOTES:
            new_notes = item.text().strip()
            if new_notes != conv.notes:
                self._conventions[row] = conv.with_meta(notes=new_notes)
                self.sheet_changed.emit()
        elif item.column() == _COL_ACTIVE:
            new_active = item.checkState() == Qt.Checked
            if new_active != conv.active:
                self._conventions[row] = conv.with_meta(active=new_active)
                self._apply_row_colors()
                self.sheet_changed.emit()
