from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)


_MIGRATED_INDICATOR = "●"   # has shot_meta.usda
_PENDING_INDICATOR  = "○"   # fallback / not yet written


class SequencePanel(QWidget):
    """Left panel: project/sequence/shot tree.

    Emits shot_selected(project, sequence_id, shot_id) when a shot row is clicked.
    """

    shot_selected = Signal(str, str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.setMinimumWidth(200)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        # Header row
        header = QHBoxLayout()
        self._seq_label = QLabel("Sequences")
        self._seq_label.setStyleSheet("color: #666666; font-size: 11px; padding: 4px 2px 2px 4px;")
        header.addWidget(self._seq_label)
        header.addStretch()
        layout.addLayout(header)

        self._tree = QTreeWidget()
        self._tree.setHeaderHidden(True)
        self._tree.setColumnCount(2)
        self._tree.setColumnWidth(0, 170)
        self._tree.setColumnWidth(1, 16)
        self._tree.header().setStretchLastSection(False)
        self._tree.itemClicked.connect(self._on_item_clicked)
        layout.addWidget(self._tree)

        # Legend
        legend = QHBoxLayout()
        for indicator, label in ((_MIGRATED_INDICATOR, "saved"), (_PENDING_INDICATOR, "pending")):
            lbl = QLabel(f"{indicator} {label}")
            lbl.setStyleSheet("color: #555555; font-size: 10px; padding: 2px 4px;")
            legend.addWidget(lbl)
        legend.addStretch()
        layout.addLayout(legend)

        self._project: str = ""
        self._root: Path | None = None
        # {(sequence_id, shot_id): QTreeWidgetItem}
        self._shot_items: dict[tuple[str, str], QTreeWidgetItem] = {}

    def load(self, project: str, root: Path, sequences: list[str], shots_by_seq: dict[str, list]):
        """Populate the tree.

        shots_by_seq: {sequence_id: [ShotStub, ...]}
        """
        self._project = project
        self._root = root
        self._shot_items.clear()
        self._tree.clear()

        for seq_id in sequences:
            seq_item = QTreeWidgetItem(self._tree, [seq_id])
            seq_item.setData(0, Qt.UserRole, ("sequence", seq_id))
            _style_sequence_item(seq_item)

            for stub in shots_by_seq.get(seq_id, []):
                shot_item = QTreeWidgetItem(seq_item, [stub.shot_id])
                shot_item.setData(0, Qt.UserRole, ("shot", seq_id, stub.shot_id))
                has_meta = self._meta_exists(seq_id, stub.shot_id)
                _style_shot_item(shot_item, has_meta)
                self._shot_items[(seq_id, stub.shot_id)] = shot_item

            seq_item.setExpanded(True)

        self._tree.resizeColumnToContents(1)

    def refresh_shot(self, sequence_id: str, shot_id: str):
        """Refresh the indicator for one shot after a save."""
        key = (sequence_id, shot_id)
        item = self._shot_items.get(key)
        if item and self._root:
            has_meta = self._meta_exists(sequence_id, shot_id)
            _style_shot_item(item, has_meta)

    def _meta_exists(self, sequence_id: str, shot_id: str) -> bool:
        if not self._root:
            return False
        meta = (
            self._root / "projects" / self._project
            / "Production" / "Shots" / sequence_id / shot_id
            / "data" / "shot_meta.usda"
        )
        return meta.exists()

    def _on_item_clicked(self, item: QTreeWidgetItem, _column: int):
        data = item.data(0, Qt.UserRole)
        if data and data[0] == "shot":
            _, seq_id, shot_id = data
            self.shot_selected.emit(self._project, seq_id, shot_id)


# ── Styling helpers ───────────────────────────────────────────

def _style_sequence_item(item: QTreeWidgetItem):
    font = QFont()
    font.setBold(True)
    item.setFont(0, font)
    item.setForeground(0, QColor("#aaaaaa"))


def _style_shot_item(item: QTreeWidgetItem, has_meta: bool):
    if has_meta:
        item.setText(1, _MIGRATED_INDICATOR)
        item.setForeground(1, QColor("#4caf50"))
        item.setToolTip(1, "shot_meta.usda present")
    else:
        item.setText(1, _PENDING_INDICATOR)
        item.setForeground(1, QColor("#555555"))
        item.setToolTip(1, "No shot_meta.usda yet — reading from fallback")
