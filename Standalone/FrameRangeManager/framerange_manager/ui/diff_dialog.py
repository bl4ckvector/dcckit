from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout,
)


class DiffDialog(QDialog):
    def __init__(self, diff_text: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Confirm Changes")
        self.setMinimumSize(500, 320)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(16, 16, 16, 16)

        heading = QLabel("Review changes before saving:")
        heading.setStyleSheet("color: #a0a0a0; font-size: 11px;")
        layout.addWidget(heading)

        self._text = QPlainTextEdit(diff_text)
        self._text.setObjectName("diff_text")
        self._text.setReadOnly(True)
        layout.addWidget(self._text)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self._cancel = QPushButton("Cancel")
        self._cancel.clicked.connect(self.reject)

        self._confirm = QPushButton("Confirm && Save")
        self._confirm.setObjectName("btn_confirm")
        self._confirm.setDefault(True)
        self._confirm.clicked.connect(self.accept)

        btn_row.addStretch()
        btn_row.addWidget(self._cancel)
        btn_row.addWidget(self._confirm)
        layout.addLayout(btn_row)

    @staticmethod
    def confirm(diff_text: str, parent=None) -> bool:
        """Show the dialog and return True if the user confirmed."""
        dlg = DiffDialog(diff_text, parent)
        return dlg.exec() == QDialog.Accepted
