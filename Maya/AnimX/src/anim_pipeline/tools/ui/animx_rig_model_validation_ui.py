"""
animx_rig_model_validation_ui.py — AnimX Rig vs Published Model Validation UI.

Usage:
  - Select the top node of the rig in the outliner.
  - Run via shelf button or: from anim_pipeline.main import rig_model_validator_tool; rig_model_validator_tool()
  - A window opens with a table comparing rig geometry against the latest published model.
"""

from __future__ import annotations
from typing import Optional

import maya.cmds as cmds
import maya.OpenMayaUI as omui
from shiboken2 import wrapInstance
from PySide2 import QtWidgets, QtCore, QtGui

from anim_pipeline.utils.animx_rig_model_validation import compare_rig_to_published_geometry


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def maya_main_window() -> QtWidgets.QWidget:
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QWidget)


_STYLESHEET = """
QWidget                     { background-color:#2d2d2d; color:#e0e0e0; font-size:12px; }
QGroupBox                   { border:1px solid #404040; border-radius:5px;
                               margin-top:8px; padding-top:6px; }
QGroupBox::title            { subcontrol-origin:margin; padding:0 6px; color:#b0b0b0; }
QPushButton                 { background:#3e3e3e; border:none; padding:5px 10px;
                               border-radius:4px; color:#e0e0e0; }
QPushButton:hover           { background:#525252; }
QPushButton:pressed         { background:#272727; }
QPushButton:disabled        { background:#2a2a2a; color:#606060; }
QLabel                      { color:#e0e0e0; }
QTableWidget                { background:#2a2a2a; border:1px solid #404040;
                               border-radius:4px; gridline-color:#404040; }
QTableWidget::item          { padding:2px 4px; }
QTableWidget::item:selected { background:#3a5a7a; color:#fff; }
QHeaderView::section        { background:#3e3e3e; color:#b0b0b0; border:none;
                               padding:4px; border-right:1px solid #404040; }
QScrollArea                 { border:none; }
QScrollBar:vertical         { background:#2a2a2a; width:10px; margin:0; }
QScrollBar::handle:vertical { background:#555; min-height:20px; border-radius:4px; }
QScrollBar::handle:vertical:hover { background:#777; }
"""


# ---------------------------------------------------------------------------
# Banner widget
# ---------------------------------------------------------------------------

class _Banner(QtWidgets.QWidget):
    def __init__(self, title: str = "AnimX", subtitle: str = "ZebuFX | Animation", parent=None):
        super().__init__(parent)
        self._title    = title
        self._subtitle = subtitle
        self.setFixedHeight(54)

    def paintEvent(self, _event):
        p = QtGui.QPainter(self)
        grad = QtGui.QLinearGradient(0, 0, self.width(), 0)
        grad.setColorAt(0,   QtGui.QColor("#3a1a1a"))
        grad.setColorAt(0.5, QtGui.QColor("#5a2828"))
        grad.setColorAt(1,   QtGui.QColor("#3a1818"))
        p.fillRect(self.rect(), grad)
        p.setPen(QtGui.QColor("#ffe8e8"))
        font = p.font()
        font.setPointSize(15)
        font.setBold(True)
        p.setFont(font)
        p.drawText(self.rect().adjusted(14, 0, 0, 0), QtCore.Qt.AlignVCenter, f"  {self._title}")
        p.setPen(QtGui.QColor("#bf8080"))
        font.setPointSize(9)
        font.setBold(False)
        p.setFont(font)
        p.drawText(self.rect().adjusted(14, 20, -14, 0),
                   QtCore.Qt.AlignVCenter | QtCore.Qt.AlignRight,
                   self._subtitle)


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------

class AnimXRigModelValidationWindow(QtWidgets.QWidget):
    """AnimX Rig vs Published Model Geometry Validation UI."""

    WINDOW_NAME = "AnimXRigModelValidationWindow"

    def __init__(self, result: dict, parent=None):
        super().__init__(parent or maya_main_window())
        self.setObjectName(self.WINDOW_NAME)
        self.setWindowTitle("AnimX | Rig vs Model Validator")
        self.setWindowFlags(
            QtCore.Qt.Window |
            QtCore.Qt.WindowMinimizeButtonHint |
            QtCore.Qt.WindowMaximizeButtonHint |
            QtCore.Qt.WindowCloseButtonHint
        )
        self.resize(560, 500)
        self.setStyleSheet(_STYLESHEET)
        self._result = result
        self._build_ui()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 8)
        root.setSpacing(6)

        root.addWidget(_Banner("AnimX | Rig vs Model"))

        # Scrollable content
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        content = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(content)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        # ── Info ──────────────────────────────────────────────────────
        info_grp    = QtWidgets.QGroupBox("Asset Info")
        info_layout = QtWidgets.QFormLayout(info_grp)
        info_layout.setSpacing(4)

        asset_name = self._result.get("asset_name") or "—"
        pub_path   = self._result.get("published_metadata_path") or "—"

        info_layout.addRow("Asset:", QtWidgets.QLabel(asset_name))
        path_label = QtWidgets.QLabel(pub_path)
        path_label.setWordWrap(True)
        path_label.setStyleSheet("color:#888; font-size:11px;")
        info_layout.addRow("Published:", path_label)
        layout.addWidget(info_grp)

        # ── Status ────────────────────────────────────────────────────
        status_lbl = QtWidgets.QLabel()
        status_lbl.setStyleSheet("font-weight:bold; font-size:12px;")
        if self._result.get("error"):
            status_lbl.setText("Error: " + (self._result["error"] or "Unknown"))
            status_lbl.setStyleSheet("font-weight:bold; color:#e05252; font-size:12px;")
        elif self._result.get("match"):
            status_lbl.setText("Result: Geometry MATCHES published model.")
            status_lbl.setStyleSheet("font-weight:bold; color:#48bb78; font-size:12px;")
        else:
            status_lbl.setText("Result: Geometry DIFFERS from published model.")
            status_lbl.setStyleSheet("font-weight:bold; color:#e09030; font-size:12px;")
        layout.addWidget(status_lbl)

        # ── Summary counts ────────────────────────────────────────────
        if not self._result.get("error"):
            in_both   = len(self._result.get("in_both") or [])
            only_pub  = len(self._result.get("only_in_published") or [])
            only_rig  = len(self._result.get("only_in_rig") or [])
            summary_lbl = QtWidgets.QLabel(
                f"In both: {in_both}   |   Only in published: {only_pub}   |   Only in rig: {only_rig}"
            )
            summary_lbl.setStyleSheet("color:#888;")
            layout.addWidget(summary_lbl)

        # ── Geometry table ────────────────────────────────────────────
        table_grp    = QtWidgets.QGroupBox("Geometry Discrepancies")
        table_layout = QtWidgets.QVBoxLayout(table_grp)

        table = QtWidgets.QTableWidget()
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        table.setColumnCount(3)
        table.setHorizontalHeaderLabels(["Geometry", "In Model", "In Rig"])
        table.horizontalHeader().setStretchLastSection(False)
        table.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        table.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeToContents)
        table.verticalHeader().setDefaultSectionSize(22)

        if not (self._result.get("error") and not self._result.get("published_metadata_path")):
            only_pub_list = self._result.get("only_in_published") or []
            only_rig_list = self._result.get("only_in_rig") or []

            rows = []
            for name in sorted(only_pub_list):
                rows.append((name, "Yes", "No", "pub"))
            for name in sorted(only_rig_list):
                rows.append((name, "No", "Yes", "rig"))

            table.setRowCount(len(rows))
            color_pub = QtGui.QColor("#5a2020")   # dark red — only in published
            color_rig = QtGui.QColor("#4a3010")   # dark amber — only in rig
            text_col  = QtGui.QColor("#e0e0e0")
            for r, (name, in_pub, in_rig, kind) in enumerate(rows):
                bg = color_pub if kind == "pub" else color_rig
                for c, text in enumerate((name, in_pub, in_rig)):
                    item = QtWidgets.QTableWidgetItem(text)
                    item.setForeground(QtGui.QBrush(text_col))
                    item.setBackground(QtGui.QBrush(bg))
                    table.setItem(r, c, item)
            table.setSortingEnabled(True)

        if not self._result.get("error") and table.rowCount() == 0:
            no_issues = QtWidgets.QLabel("No issues — all geometry matches.")
            no_issues.setStyleSheet("color:#48bb78; font-style:italic; padding:8px;")
            table_layout.addWidget(no_issues)

        table_layout.addWidget(table)
        layout.addWidget(table_grp)

        layout.addStretch()

        # Bottom separator + close
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.HLine)
        sep.setStyleSheet("color:#404040;")
        root.addWidget(sep)

        bbtns = QtWidgets.QHBoxLayout()
        bbtns.setContentsMargins(8, 0, 8, 0)
        close_btn = QtWidgets.QPushButton("Close")
        bbtns.addWidget(close_btn)
        close_btn.clicked.connect(self.close)
        root.addLayout(bbtns)

    # ------------------------------------------------------------------
    # Class-level show helper
    # ------------------------------------------------------------------

    @classmethod
    def show_result(cls, result: dict):
        """Close any existing window and show a fresh result."""
        for w in QtWidgets.QApplication.topLevelWidgets():
            if w.objectName() == cls.WINDOW_NAME:
                w.close()
        win = cls(result)
        win.show()
        win.raise_()
        win.activateWindow()
        return win


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def run_rig_model_validation():
    """Run the rig vs published model comparison and display results."""
    result = compare_rig_to_published_geometry()

    if result.get("error") and not result.get("published_metadata_path"):
        # Hard error — no metadata path at all; show Maya dialog instead
        cmds.confirmDialog(
            title="Rig vs Model Validation",
            message=result["error"],
            button=["OK"],
            defaultButton="OK",
        )
        return

    AnimXRigModelValidationWindow.show_result(result)
