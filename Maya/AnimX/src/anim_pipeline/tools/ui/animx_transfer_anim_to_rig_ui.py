"""
animx_transfer_anim_to_rig_ui.py — AnimX Animation Transfer Tool UI.

Revamped to match AnimQC look and feel.
"""

from __future__ import annotations
import os
from typing import Optional

import maya.cmds as cmds
import maya.OpenMayaUI as omui
from shiboken2 import wrapInstance
from PySide2 import QtWidgets, QtCore, QtGui

from anim_pipeline.tools.animx_transfer_anim_to_rig import transfer_animation_to_rig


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
QSpinBox                    { background:#3e3e3e; border:1px solid #555; border-radius:4px;
                               padding:3px 6px; color:#e0e0e0; }
QSpinBox::up-button, QSpinBox::down-button { width:16px; background:#4a4a4a; border:none; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover { background:#606060; }
QComboBox                   { background:#3e3e3e; border:1px solid #555; border-radius:4px;
                               padding:3px 8px; }
QComboBox::drop-down        { border:none; }
QComboBox QAbstractItemView { background:#3e3e3e; selection-background-color:#525252; }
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
        self._icon = _find_icon_pixmap("animX_animTransfer.png")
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

class AnimXTransferUI(QtWidgets.QWidget):
    """AnimX Animation Transfer Tool UI."""

    WINDOW_NAME = "AnimXTransferAnimWindow"

    def __init__(self, parent=None):
        super().__init__(parent or maya_main_window())
        self.setObjectName(self.WINDOW_NAME)
        self.setWindowTitle("AnimX | Transfer Anim Tool")
        self.setWindowFlags(
            QtCore.Qt.Window |
            QtCore.Qt.WindowMinimizeButtonHint |
            QtCore.Qt.WindowMaximizeButtonHint |
            QtCore.Qt.WindowCloseButtonHint
        )
        self.resize(460, 560)
        self.setStyleSheet(_STYLESHEET)
        self._build_ui()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 8)
        root.setSpacing(6)

        root.addWidget(_Banner("AnimX | Transfer Anim"))

        # Scrollable content
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        content = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(content)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        # ── Source Node ───────────────────────────────────────────────
        source_grp = QtWidgets.QGroupBox("Source Node")
        source_layout = QtWidgets.QVBoxLayout(source_grp)
        source_layout.setSpacing(6)
        source_layout.addWidget(QtWidgets.QLabel("Select the animated source transform:"))
        src_row = QtWidgets.QHBoxLayout()
        self.source_field = QtWidgets.QLineEdit()
        self.source_field.setPlaceholderText("Select source node...")
        src_row.addWidget(self.source_field)
        self.btn_get_source = QtWidgets.QPushButton("Get Selected")
        self.btn_get_source.setFixedWidth(100)
        self.btn_get_source.clicked.connect(self.get_selected_source)
        src_row.addWidget(self.btn_get_source)
        source_layout.addLayout(src_row)
        layout.addWidget(source_grp)

        # ── Target Control ────────────────────────────────────────────
        target_grp = QtWidgets.QGroupBox("Target Control")
        target_layout = QtWidgets.QVBoxLayout(target_grp)
        target_layout.setSpacing(6)
        target_layout.addWidget(QtWidgets.QLabel("Select the rig control to animate:"))
        tgt_row = QtWidgets.QHBoxLayout()
        self.target_field = QtWidgets.QLineEdit()
        self.target_field.setPlaceholderText("Select target control...")
        tgt_row.addWidget(self.target_field)
        self.btn_get_target = QtWidgets.QPushButton("Get Selected")
        self.btn_get_target.setFixedWidth(100)
        self.btn_get_target.clicked.connect(self.get_selected_target)
        tgt_row.addWidget(self.btn_get_target)
        target_layout.addLayout(tgt_row)
        layout.addWidget(target_grp)

        # ── Transfer Settings ─────────────────────────────────────────
        settings_grp = QtWidgets.QGroupBox("Transfer Settings")
        settings_layout = QtWidgets.QVBoxLayout(settings_grp)
        settings_layout.setSpacing(6)

        frame_row = QtWidgets.QHBoxLayout()
        frame_row.addWidget(QtWidgets.QLabel("Frame Range:"))
        self.start_frame = QtWidgets.QSpinBox()
        self.start_frame.setRange(1, 10000)
        self.start_frame.setValue(101)
        self.start_frame.setFixedWidth(72)
        frame_row.addWidget(self.start_frame)
        frame_row.addWidget(QtWidgets.QLabel("to"))
        self.end_frame = QtWidgets.QSpinBox()
        self.end_frame.setRange(1, 10000)
        self.end_frame.setValue(140)
        self.end_frame.setFixedWidth(72)
        frame_row.addWidget(self.end_frame)
        self.btn_current_range = QtWidgets.QPushButton("Current Range")
        self.btn_current_range.setFixedWidth(100)
        self.btn_current_range.clicked.connect(self.set_current_range)
        frame_row.addWidget(self.btn_current_range)
        frame_row.addStretch()
        settings_layout.addLayout(frame_row)

        sample_row = QtWidgets.QHBoxLayout()
        sample_row.addWidget(QtWidgets.QLabel("Sample Rate:"))
        self.sample_rate = QtWidgets.QSpinBox()
        self.sample_rate.setRange(1, 10)
        self.sample_rate.setValue(1)
        self.sample_rate.setFixedWidth(72)
        sample_row.addWidget(self.sample_rate)
        sample_row.addStretch()
        settings_layout.addLayout(sample_row)

        constraint_row = QtWidgets.QHBoxLayout()
        constraint_row.addWidget(QtWidgets.QLabel("Constraint Type:"))
        self.constraint_type = QtWidgets.QComboBox()
        self.constraint_type.addItems(["Parent", "Point", "Orient", "Point+Orient"])
        constraint_row.addWidget(self.constraint_type)
        constraint_row.addStretch()
        settings_layout.addLayout(constraint_row)

        self.keep_temp = QtWidgets.QCheckBox("Keep temporary constraint nodes (for debugging)")
        settings_layout.addWidget(self.keep_temp)

        layout.addWidget(settings_grp)

        # ── Action buttons ────────────────────────────────────────────
        action_row = QtWidgets.QHBoxLayout()
        self.btn_transfer = QtWidgets.QPushButton("Transfer Animation")
        self.btn_transfer.setStyleSheet(
            "QPushButton{background:#2a6a3a;color:#e8fff0;font-weight:bold;padding:8px;}"
            "QPushButton:hover{background:#3a7a4a;}")
        self.btn_transfer.clicked.connect(self.execute_transfer)
        action_row.addWidget(self.btn_transfer)
        btn_clear = QtWidgets.QPushButton("Clear Fields")
        btn_clear.clicked.connect(self.clear_fields)
        action_row.addWidget(btn_clear)
        layout.addLayout(action_row)

        # ── Status ────────────────────────────────────────────────────
        status_grp = QtWidgets.QGroupBox("Status")
        status_layout = QtWidgets.QVBoxLayout(status_grp)
        self.status_text = QtWidgets.QTextEdit()
        self.status_text.setReadOnly(True)
        self.status_text.setFixedHeight(90)
        self.status_text.setFont(QtGui.QFont("Consolas", 9))
        self.status_text.setText("Ready to transfer animation...")
        status_layout.addWidget(self.status_text)
        layout.addWidget(status_grp)

        layout.addStretch()

        # Bottom separator + close
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.HLine)
        sep.setStyleSheet("color:#404040;")
        root.addWidget(sep)

        bbtns = QtWidgets.QHBoxLayout()
        bbtns.setContentsMargins(8, 0, 8, 0)
        btn_close = QtWidgets.QPushButton("Close")
        btn_close.clicked.connect(self.close)
        bbtns.addWidget(btn_close)
        root.addLayout(bbtns)

    # ------------------------------------------------------------------
    # Handlers  (logic unchanged)
    # ------------------------------------------------------------------

    def get_selected_source(self):
        selection = cmds.ls(selection=True)
        if selection:
            self.source_field.setText(selection[0])
            self.update_status(f"Selected source: {selection[0]}")
        else:
            self.update_status("No node selected. Please select a node first.")

    def get_selected_target(self):
        selection = cmds.ls(selection=True)
        if selection:
            self.target_field.setText(selection[0])
            self.update_status(f"Selected target: {selection[0]}")
        else:
            self.update_status("No node selected. Please select a node first.")

    def set_current_range(self):
        start = int(cmds.playbackOptions(query=True, minTime=True))
        end   = int(cmds.playbackOptions(query=True, maxTime=True))
        self.start_frame.setValue(start)
        self.end_frame.setValue(end)
        self.update_status(f"Frame range set to: {start} - {end}")

    def clear_fields(self):
        self.source_field.clear()
        self.target_field.clear()
        self.start_frame.setValue(101)
        self.end_frame.setValue(140)
        self.sample_rate.setValue(1)
        self.constraint_type.setCurrentIndex(0)
        self.keep_temp.setChecked(False)
        self.update_status("Fields cleared. Ready for new transfer.")

    def update_status(self, message):
        self.status_text.setText(message)

    def execute_transfer(self):
        source           = self.source_field.text()
        target           = self.target_field.text()
        start_frame      = self.start_frame.value()
        end_frame        = self.end_frame.value()
        sample_rate      = self.sample_rate.value()
        keep_temp        = self.keep_temp.isChecked()
        constraint_types = ["parent", "point", "orient", "pointorient"]
        constraint_type  = constraint_types[self.constraint_type.currentIndex()]

        if not source:
            self.update_status("ERROR: Please specify a source node.")
            return
        if not target:
            self.update_status("ERROR: Please specify a target control.")
            return
        if start_frame >= end_frame:
            self.update_status("ERROR: Start frame must be less than end frame.")
            return

        self.update_status(f"Starting transfer from '{source}' to '{target}'...")

        result = transfer_animation_to_rig(
            source=source,
            target=target,
            frame_range=(start_frame, end_frame),
            sample_rate=sample_rate,
            constraint_type=constraint_type,
            keep_temp=keep_temp,
        )

        if result["ok"]:
            self.update_status(
                f"SUCCESS: Animation transferred!\n"
                f"From: {source} \u2192 To: {target}\n"
                f"Frame range: {start_frame}-{end_frame}\n"
                f"Sample rate: {sample_rate}\n"
                f"Constraint type: {constraint_type}"
            )
        else:
            self.update_status("ERROR: Transfer failed.\n" +
                               "".join(f"{e}\n" for e in result["errors"]))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

_instance: Optional[AnimXTransferUI] = None


def launch_transfer_ui():
    """Launch the animation transfer UI (singleton)."""
    global _instance
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.objectName() == AnimXTransferUI.WINDOW_NAME:
            w.show()
            w.raise_()
            w.activateWindow()
            return w
    _instance = AnimXTransferUI()
    _instance.show()
    return _instance
