from __future__ import annotations

import csv
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

if TYPE_CHECKING:
    from framerange_manager.core.schema import ShotFrameRange

_COLS = ["Shot", "Start", "End", "Cut In", "Cut Out", "Duration", "FPS", "Updated By", "Updated At"]

_AMBER = QColor("#f0a500")
_RED   = QColor("#ff2b56")
_DIM   = QColor("#555555")


class OverviewTable(QDialog):
    """Read-only sequence overview — all shots in the selected sequence.

    Each row is:
      - Normal    — shot_meta.usda present and valid
      - Amber     — no shot_meta.usda yet (reading from fallback or empty)
      - Red       — validation errors in stored data
    """

    def __init__(
        self,
        sequence_id: str,
        rows: list[tuple["ShotFrameRange | None", list[str]]],  # (fr, errors)
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(f"Overview — {sequence_id}")
        self.setMinimumSize(860, 400)
        self.resize(960, 480)
        self.setModal(False)

        self._rows = rows
        self._sequence_id = sequence_id

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # Header
        header_row = QHBoxLayout()
        title = QLabel(f"Sequence: <b>{sequence_id}</b>")
        title.setStyleSheet("color: #cccccc; font-size: 13px;")
        header_row.addWidget(title)
        header_row.addStretch()

        legend_items = [
            ("Normal",  "#ffffff", "shot_meta.usda present"),
            ("Amber",   "#f0a500", "No shot_meta.usda — using fallback"),
            ("Red",     "#ff2b56", "Validation errors"),
        ]
        for label, colour, tip in legend_items:
            lbl = QLabel(f"■ {label}")
            lbl.setStyleSheet(f"color: {colour}; font-size: 10px;")
            lbl.setToolTip(tip)
            header_row.addWidget(lbl)

        layout.addLayout(header_row)

        # Table
        self._table = QTableWidget(len(rows), len(_COLS))
        self._table.setHorizontalHeaderLabels(_COLS)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectRows)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.verticalHeader().setVisible(False)
        self._table.setShowGrid(True)
        self._populate()
        layout.addWidget(self._table)

        # Footer
        footer = QHBoxLayout()
        total_lbl = QLabel(f"{len(rows)} shots")
        total_lbl.setStyleSheet("color: #555555; font-size: 11px;")
        footer.addWidget(total_lbl)
        footer.addStretch()

        self._export_btn = QPushButton("Export CSV")
        self._export_btn.clicked.connect(self._export_csv)
        footer.addWidget(self._export_btn)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        footer.addWidget(close_btn)

        layout.addLayout(footer)

    def _populate(self):
        for row_idx, (fr, errors) in enumerate(self._rows):
            if fr is None:
                row_colour = _AMBER
                values = [fr.shot if fr else "—", "—", "—", "—", "—", "—", "—", "—", "—"]
            elif errors:
                row_colour = _RED
                values = _fr_to_row(fr)
            else:
                row_colour = None
                values = _fr_to_row(fr)

            for col_idx, val in enumerate(values):
                item = QTableWidgetItem(str(val))
                item.setTextAlignment(Qt.AlignCenter)
                if row_colour:
                    item.setForeground(row_colour)
                elif col_idx in (7, 8):
                    item.setForeground(_DIM)
                self._table.setItem(row_idx, col_idx, item)

        self._table.resizeColumnsToContents()

    def _export_csv(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Export CSV",
            str(Path.home() / f"{self._sequence_id}_frameranges.csv"),
            "CSV files (*.csv)",
        )
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(_COLS)
            for fr, _errors in self._rows:
                writer.writerow(_fr_to_row(fr) if fr else [""] * len(_COLS))


def _fr_to_row(fr: "ShotFrameRange") -> list[str]:
    fps = int(fr.fps) if fr.fps == int(fr.fps) else str(fr.fps)
    date = fr.updated_at[:10] if fr.updated_at else "—"
    dur = f"{fr.cut_duration}f" if fr.cut_duration > 0 else "—"
    return [
        fr.shot,
        str(fr.start_frame),
        str(fr.end_frame),
        str(fr.cut_in),
        str(fr.cut_out),
        dur,
        str(fps),
        fr.updated_by or "—",
        date,
    ]
