"""plan_dialog.py — show the Deadline jobs a submit would create. Submits nothing."""
from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPlainTextEdit, QVBoxLayout

from seqr.core.session import PlannedShot, plan_text


class PlanDialog(QDialog):
    def __init__(self, planned: list[PlannedShot], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("SEQR - farm plan (dry run)")
        self.resize(900, 640)
        jobs = sum(len(p.jobs) for p in planned)
        layout = QVBoxLayout(self)
        header = QLabel(f"{len(planned)} shot(s), {jobs} Deadline job(s). Nothing has been submitted.")
        header.setObjectName("field_label")
        layout.addWidget(header)
        self.text = QPlainTextEdit(plan_text(planned))
        self.text.setReadOnly(True)
        layout.addWidget(self.text)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
