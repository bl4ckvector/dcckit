"""
animx_transfer_attributes_ui.py — AnimX Transfer Attributes Tool UI.

Revamped to match AnimQC look and feel.
"""

from __future__ import annotations
import os
from typing import Optional

import maya.cmds as cmds
import maya.OpenMayaUI as omui
from shiboken2 import wrapInstance
from PySide2 import QtWidgets, QtCore, QtGui

from anim_pipeline.utils.animx_cleanup_utils import (
    transfer_custom_attributes,
    copy_transform_attributes,
    list_custom_attributes,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def maya_main_window() -> QtWidgets.QWidget:
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QWidget)


def _find_icon_pixmap(icon_name: str, size: int = 40):
    candidates = []
    env_icons = os.environ.get("ANIMX_ICONS_PATH", "").strip()
    if env_icons:
        candidates.append(os.path.join(env_icons, icon_name))
    try:
        from common_utils.path_resolver import get_maya_tool_path
        animx_root = get_maya_tool_path("AnimX")
        if animx_root:
            candidates.append(os.path.join(animx_root, "config", "icons", icon_name))
    except Exception:
        pass
    for ver in ("2026", "2025", "2024", "2023", "2022"):
        candidates.append(
            os.path.join(os.path.expanduser("~"), "Documents", "maya", ver, "prefs", "icons", icon_name)
        )
    for path in candidates:
        if path and os.path.exists(path):
            return QtGui.QPixmap(path).scaled(
                size, size, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation
            )
    return None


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
QLineEdit                   { background:#3e3e3e; border:1px solid #555; border-radius:4px;
                               padding:3px 6px; color:#e0e0e0; }
QLineEdit:focus             { border:1px solid #4a90d9; }
QListWidget                 { background:#2a2a2a; border:1px solid #404040; border-radius:4px; }
QListWidget::item:selected  { background:#3a5a7a; color:#fff; }
QCheckBox::indicator        { width:15px; height:15px; }
QCheckBox::indicator:unchecked { background:#3a3a3a; border:1px solid #555; border-radius:3px; }
QCheckBox::indicator:checked   { background:#48bb78; border:1px solid #48bb78; border-radius:3px; }
QTextEdit                   { background:#2a2a2a; border:1px solid #404040; border-radius:4px;
                               color:#e0e0e0; }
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
        self._icon = _find_icon_pixmap("animX_attributeTransfer.png")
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
        text_left = 14
        if self._icon:
            p.drawPixmap(14, 7, self._icon)
            text_left = 62
        p.drawText(self.rect().adjusted(text_left, 0, 0, 0), QtCore.Qt.AlignVCenter, f"  {self._title}")
        p.setPen(QtGui.QColor("#bf8080"))
        font.setPointSize(9)
        font.setBold(False)
        p.setFont(font)
        p.drawText(self.rect().adjusted(text_left, 20, -14, 0),
                   QtCore.Qt.AlignVCenter | QtCore.Qt.AlignRight,
                   self._subtitle)


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------

class TransferAttributesUI(QtWidgets.QWidget):
    """AnimX Transfer Attributes Tool UI."""

    WINDOW_NAME = "AnimXTransferAttrsWindow"

    def __init__(self, parent=None):
        super().__init__(parent or maya_main_window())
        self.setObjectName(self.WINDOW_NAME)
        self.setWindowTitle("AnimX | Transfer Attributes Tool")
        self.setWindowFlags(
            QtCore.Qt.Window |
            QtCore.Qt.WindowMinimizeButtonHint |
            QtCore.Qt.WindowMaximizeButtonHint |
            QtCore.Qt.WindowCloseButtonHint
        )
        self.resize(500, 640)
        self.setStyleSheet(_STYLESHEET)
        self._build_ui()
        self._connect_signals()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 8)
        root.setSpacing(6)

        root.addWidget(_Banner("AnimX | Transfer Attributes"))

        # Scrollable content
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        content = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(content)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        # ── Source & Target ───────────────────────────────────────────
        sel_grp  = QtWidgets.QGroupBox("Source & Target Selection")
        sel_grid = QtWidgets.QGridLayout(sel_grp)
        sel_grid.setSpacing(6)

        sel_grid.addWidget(QtWidgets.QLabel("Source Transform:"), 0, 0)
        self.source_line_edit = QtWidgets.QLineEdit()
        self.source_line_edit.setPlaceholderText("Select source transform...")
        sel_grid.addWidget(self.source_line_edit, 0, 1)
        self.source_select_btn = QtWidgets.QPushButton("Select")
        self.source_select_btn.setFixedWidth(70)
        sel_grid.addWidget(self.source_select_btn, 0, 2)

        sel_grid.addWidget(QtWidgets.QLabel("Target Transform:"), 1, 0)
        self.target_line_edit = QtWidgets.QLineEdit()
        self.target_line_edit.setPlaceholderText("Select target transform...")
        sel_grid.addWidget(self.target_line_edit, 1, 1)
        self.target_select_btn = QtWidgets.QPushButton("Select")
        self.target_select_btn.setFixedWidth(70)
        sel_grid.addWidget(self.target_select_btn, 1, 2)

        layout.addWidget(sel_grp)

        # ── Transfer Options ──────────────────────────────────────────
        opts_grp    = QtWidgets.QGroupBox("Transfer Options")
        opts_layout = QtWidgets.QVBoxLayout(opts_grp)
        opts_layout.setSpacing(6)

        self.copy_connections_cb = QtWidgets.QCheckBox("Copy Connections")
        self.copy_connections_cb.setChecked(True)
        opts_layout.addWidget(self.copy_connections_cb)

        self.copy_animations_cb = QtWidgets.QCheckBox("Copy Animations")
        self.copy_animations_cb.setChecked(True)
        opts_layout.addWidget(self.copy_animations_cb)

        self.copy_transform_attrs_cb = QtWidgets.QCheckBox(
            "Copy Transform Attributes (tx, ty, tz, rx, ry, rz, sx, sy, sz)")
        self.copy_transform_attrs_cb.setChecked(False)
        opts_layout.addWidget(self.copy_transform_attrs_cb)
        layout.addWidget(opts_grp)

        # ── Custom Attributes ─────────────────────────────────────────
        attrs_grp    = QtWidgets.QGroupBox("Custom Attributes")
        attrs_layout = QtWidgets.QVBoxLayout(attrs_grp)
        attrs_layout.setSpacing(6)

        style = QtWidgets.QApplication.instance().style()
        attr_btn_row = QtWidgets.QHBoxLayout()
        self.refresh_attrs_btn = QtWidgets.QPushButton("Refresh Attributes")
        self.refresh_attrs_btn.setIcon(style.standardIcon(QtWidgets.QStyle.SP_BrowserReload))
        attr_btn_row.addWidget(self.refresh_attrs_btn)
        self.select_all_btn = QtWidgets.QPushButton("Select All")
        attr_btn_row.addWidget(self.select_all_btn)
        self.deselect_all_btn = QtWidgets.QPushButton("Deselect All")
        attr_btn_row.addWidget(self.deselect_all_btn)
        attr_btn_row.addStretch()
        attrs_layout.addLayout(attr_btn_row)

        self.attributes_list = QtWidgets.QListWidget()
        self.attributes_list.setSelectionMode(QtWidgets.QAbstractItemView.MultiSelection)
        self.attributes_list.setFixedHeight(140)
        attrs_layout.addWidget(self.attributes_list)
        layout.addWidget(attrs_grp)

        # ── Transfer action ───────────────────────────────────────────
        action_row = QtWidgets.QHBoxLayout()
        self.transfer_btn = QtWidgets.QPushButton("Transfer Attributes")
        self.transfer_btn.setIcon(style.standardIcon(QtWidgets.QStyle.SP_ArrowRight))
        self.transfer_btn.setStyleSheet(
            "QPushButton{background:#2a6a3a;color:#e8fff0;font-weight:bold;padding:8px;}"
            "QPushButton:hover{background:#3a7a4a;}")
        action_row.addWidget(self.transfer_btn)
        layout.addLayout(action_row)

        # ── Transfer Log ──────────────────────────────────────────────
        log_grp    = QtWidgets.QGroupBox("Transfer Log")
        log_layout = QtWidgets.QVBoxLayout(log_grp)
        self.log_text = QtWidgets.QTextEdit()
        self.log_text.setFixedHeight(110)
        self.log_text.setReadOnly(True)
        self.log_text.setFont(QtGui.QFont("Consolas", 9))
        log_layout.addWidget(self.log_text)
        layout.addWidget(log_grp)

        layout.addStretch()

        # Bottom separator + close
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.HLine)
        sep.setStyleSheet("color:#404040;")
        root.addWidget(sep)

        bbtns = QtWidgets.QHBoxLayout()
        bbtns.setContentsMargins(8, 0, 8, 0)
        self.close_btn = QtWidgets.QPushButton("Close")
        bbtns.addWidget(self.close_btn)
        root.addLayout(bbtns)

    def _connect_signals(self):
        self.source_select_btn.clicked.connect(self._select_source)
        self.target_select_btn.clicked.connect(self._select_target)
        self.refresh_attrs_btn.clicked.connect(self._refresh_attributes)
        self.select_all_btn.clicked.connect(self._select_all_attributes)
        self.deselect_all_btn.clicked.connect(self._deselect_all_attributes)
        self.transfer_btn.clicked.connect(self._transfer_attributes)
        self.close_btn.clicked.connect(self.close)

    # ------------------------------------------------------------------
    # Handlers  (logic unchanged)
    # ------------------------------------------------------------------

    def _select_source(self):
        selection = cmds.ls(selection=True)
        if not selection:
            self._log("Error: No object selected. Please select a source transform.")
            return
        self.source_line_edit.setText(selection[0])
        self._log(f"Source selected: {selection[0]}")
        self._refresh_attributes()

    def _select_target(self):
        selection = cmds.ls(selection=True)
        if not selection:
            self._log("Error: No object selected. Please select a target transform.")
            return
        self.target_line_edit.setText(selection[0])
        self._log(f"Target selected: {selection[0]}")

    def _refresh_attributes(self):
        source = self.source_line_edit.text().strip()
        if not source:
            self._log("Error: Please select a source transform first.")
            return
        try:
            self.attributes_list.clear()
            custom_attrs = list_custom_attributes(source, verbose=False)
            if not custom_attrs:
                self._log("No custom attributes found on source transform.")
                return
            for attr in custom_attrs:
                item = QtWidgets.QListWidgetItem(attr)
                item.setCheckState(QtCore.Qt.Checked)
                self.attributes_list.addItem(item)
            self._log(f"Found {len(custom_attrs)} custom attributes on {source}")
        except Exception as e:
            self._log(f"Error refreshing attributes: {e}")

    def _select_all_attributes(self):
        for i in range(self.attributes_list.count()):
            self.attributes_list.item(i).setCheckState(QtCore.Qt.Checked)

    def _deselect_all_attributes(self):
        for i in range(self.attributes_list.count()):
            self.attributes_list.item(i).setCheckState(QtCore.Qt.Unchecked)

    def _transfer_attributes(self):
        source = self.source_line_edit.text().strip()
        target = self.target_line_edit.text().strip()
        if not source or not target:
            self._log("Error: Please select both source and target transforms.")
            return
        try:
            selected_attrs = [
                self.attributes_list.item(i).text()
                for i in range(self.attributes_list.count())
                if self.attributes_list.item(i).checkState() == QtCore.Qt.Checked
            ]
            if selected_attrs:
                self._log(f"Transferring {len(selected_attrs)} custom attributes...")
                transferred = transfer_custom_attributes(
                    source, target,
                    attributes=selected_attrs,
                    copy_connections=self.copy_connections_cb.isChecked(),
                    copy_animations=self.copy_animations_cb.isChecked(),
                    verbose=True,
                )
                self._log(f"Transferred {len(transferred)} attributes: {', '.join(transferred)}")
            else:
                self._log("No custom attributes selected for transfer.")

            if self.copy_transform_attrs_cb.isChecked():
                self._log("Transferring transform attributes...")
                transform_attrs = copy_transform_attributes(source, target, verbose=False)
                self._log(f"Copied {len(transform_attrs)} transform attributes: {', '.join(transform_attrs)}")

            self._log("Transfer completed successfully!")
        except Exception as e:
            self._log(f"Error during transfer: {e}")

    def _log(self, message):
        self.log_text.append(f"[{QtCore.QTime.currentTime().toString()}] {message}")
        self.log_text.verticalScrollBar().setValue(
            self.log_text.verticalScrollBar().maximum())


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

_instance: Optional[TransferAttributesUI] = None


def launch_transfer_attributes_ui():
    """Show the transfer attributes UI (singleton)."""
    global _instance
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.objectName() == TransferAttributesUI.WINDOW_NAME:
            w.show()
            w.raise_()
            w.activateWindow()
            return w
    _instance = TransferAttributesUI()
    _instance.show()
    return _instance
