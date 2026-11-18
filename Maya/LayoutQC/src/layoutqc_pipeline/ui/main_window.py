"""
main_window.py — LayoutQC main window.

Layout:
  ┌─────────────────────────────────────────┐
  │  [Banner]  LayoutQC                     │
  │  Profile: [combo]                       │
  │  Shot Range: Start [####]  End [####]   │
  │  ─────────────────────────────────────  │
  │  [All  ] [None ]  [Run Checks]  [Fix All] │
  │  ─────────────────────────────────────  │
  │  Camera ─────────────────── [6 checks] │
  │    [x] Camera Naming     WARN  [—]     │
  │    ...                                  │
  │  Naming ────────────────────────────── │
  │    ...                                  │
  │  Scene ─────────────────────────────── │
  │    ...                                  │
  │  Hierarchy ─────────────────────────── │
  │    ...                                  │
  │  Assets & References ───────────────── │
  │    ...                                  │
  │  ─────────────────────────────────────  │
  │  Progress bar                           │
  │  Status label                           │
  │  ─────────────────────────────────────  │
  │  [Export Report]  [Copy Text]           │
  └─────────────────────────────────────────┘
"""

from __future__ import annotations
import os
from typing import Dict, List, Optional

import maya.cmds as cmds
from maya import OpenMayaUI as omui
from PySide2 import QtWidgets, QtCore, QtGui
from shiboken2 import wrapInstance

from ..checks.base import CheckResult, Severity
from ..core import registry as reg
from ..core import runner
from ..core import report as rep


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _maya_main_window() -> QtWidgets.QWidget:
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QWidget)


def _find_icon_pixmap(icon_name: str, size: int = 40):
    candidates = []
    env_icons = os.environ.get("LAYX_ICONS_PATH", "").strip()
    if env_icons:
        candidates.append(os.path.join(env_icons, icon_name))
    try:
        from common_utils.path_resolver import get_maya_tool_path
        layx_root = get_maya_tool_path("LayX")
        if layx_root:
            candidates.append(os.path.join(layx_root, "config", "icons", icon_name))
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


_SEVERITY_COLOR = {
    Severity.ERROR:   "#e05252",
    Severity.WARNING: "#e0b050",
    Severity.INFO:    "#6ab0e0",
}

_SEVERITY_LABEL = {
    Severity.ERROR:   "ERR",
    Severity.WARNING: "WRN",
    Severity.INFO:    "INF",
}

_PASS_COLOR = "#48bb78"
_FAIL_COLOR = "#e05252"
_IDLE_COLOR = "#888888"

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
QComboBox                   { background:#3e3e3e; border:1px solid #555; border-radius:4px;
                               padding:3px 8px; }
QComboBox::drop-down        { border:none; }
QComboBox QAbstractItemView { background:#3e3e3e; selection-background-color:#525252; }
QSpinBox                    { background:#3e3e3e; border:1px solid #555; border-radius:4px;
                               padding:3px 6px; color:#e0e0e0; }
QSpinBox::up-button, QSpinBox::down-button { width:16px; background:#4a4a4a; border:none; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover { background:#606060; }
QScrollArea                 { border:none; }
QScrollBar:vertical         { background:#2a2a2a; width:10px; margin:0; }
QScrollBar::handle:vertical { background:#555; min-height:20px; border-radius:4px; }
QScrollBar::handle:vertical:hover { background:#777; }
QProgressBar                { border:1px solid #404040; border-radius:4px;
                               background:#2a2a2a; text-align:center; height:16px; }
QProgressBar::chunk         { background:#4a90d9; border-radius:3px; }
QCheckBox::indicator        { width:15px; height:15px; }
QCheckBox::indicator:unchecked { background:#3a3a3a; border:1px solid #555; border-radius:3px; }
QCheckBox::indicator:checked   { background:#48bb78; border:1px solid #48bb78; border-radius:3px; }
"""


# ---------------------------------------------------------------------------
# Banner widget  — purple / violet theme
# ---------------------------------------------------------------------------

class _Banner(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(54)
        self._icon = _find_icon_pixmap("layX_validator.png")

    def paintEvent(self, _event):
        p = QtGui.QPainter(self)
        grad = QtGui.QLinearGradient(0, 0, self.width(), 0)
        grad.setColorAt(0,   QtGui.QColor("#2a1a4a"))
        grad.setColorAt(0.5, QtGui.QColor("#4a2a7a"))
        grad.setColorAt(1,   QtGui.QColor("#3a1a6a"))
        p.fillRect(self.rect(), grad)
        p.setPen(QtGui.QColor("#f0eaff"))
        font = p.font()
        font.setPointSize(15)
        font.setBold(True)
        p.setFont(font)
        text_left = 14
        if self._icon:
            p.drawPixmap(14, 7, self._icon)
            text_left = 62
        p.drawText(self.rect().adjusted(text_left, 0, 0, 0), QtCore.Qt.AlignVCenter, "  LayoutQC")
        p.setPen(QtGui.QColor("#a080d0"))
        font.setPointSize(9)
        font.setBold(False)
        p.setFont(font)
        p.drawText(
            self.rect().adjusted(text_left, 20, -14, 0),
            QtCore.Qt.AlignVCenter | QtCore.Qt.AlignRight,
            "ZebuFX | Layout",
        )


# ---------------------------------------------------------------------------
# Single check row widget
# ---------------------------------------------------------------------------

class _CheckRow(QtWidgets.QWidget):
    """One row per check: [checkbox] label  [sev badge]  [count badge]  [fix]"""

    def __init__(self, check, parent=None):
        super().__init__(parent)
        self.check  = check
        self.result: Optional[CheckResult] = None

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 6, 2)
        layout.setSpacing(6)

        self.cb = QtWidgets.QCheckBox()
        self.cb.setChecked(True)
        layout.addWidget(self.cb)

        self.lbl = QtWidgets.QLabel(check.label)
        self.lbl.setMinimumWidth(180)
        layout.addWidget(self.lbl)
        layout.addStretch()

        # Severity badge
        self._sev_color = _SEVERITY_COLOR[check.severity]
        sev_txt         = _SEVERITY_LABEL[check.severity]
        self.sev_badge  = QtWidgets.QLabel(sev_txt)
        self.sev_badge.setFixedWidth(34)
        self.sev_badge.setAlignment(QtCore.Qt.AlignCenter)
        self.sev_badge.setStyleSheet(
            "background:#3a3a3a; color:#666; border-radius:3px; "
            "font-size:10px; font-weight:bold;")
        layout.addWidget(self.sev_badge)

        # Issue count badge
        self.count_badge = QtWidgets.QLabel("—")
        self.count_badge.setFixedWidth(40)
        self.count_badge.setAlignment(QtCore.Qt.AlignCenter)
        self.count_badge.setStyleSheet(
            "background:#3a3a3a; color:#888; border-radius:3px; font-size:11px;")
        layout.addWidget(self.count_badge)

        # Fix / Manual button — always visible
        self.fix_btn = QtWidgets.QPushButton("Fix" if check.fixable else "Manual")
        self.fix_btn.setFixedWidth(52)
        self.fix_btn.setEnabled(False)
        self.fix_btn.setToolTip(
            "Auto-fix this issue" if check.fixable
            else "No auto-fix available — resolve manually"
        )
        self.fix_btn.setStyleSheet(
            "QPushButton { background:#2a2a2a; color:#555; border-radius:4px; font-size:10px; }")
        self.fix_btn.clicked.connect(self._on_fix)
        layout.addWidget(self.fix_btn)

        self.setToolTip(check.description)

    def set_result(self, result: CheckResult):
        self.result = result
        count = result.issue_count
        if result.error_msg:
            self.sev_badge.setStyleSheet(
                f"background:{self._sev_color}; color:#fff; border-radius:3px; "
                "font-size:10px; font-weight:bold;")
            self.count_badge.setText("ERR")
            self.count_badge.setStyleSheet(
                "background:#c0392b; color:#fff; border-radius:3px; font-size:11px;")
            self._set_fix_idle()
        elif result.passed:
            self.sev_badge.setStyleSheet(
                "background:#3a3a3a; color:#666; border-radius:3px; "
                "font-size:10px; font-weight:bold;")
            self.count_badge.setText("OK")
            self.count_badge.setStyleSheet(
                f"background:{_PASS_COLOR}; color:#fff; border-radius:3px; "
                "font-size:11px; font-weight:bold;")
            self._set_fix_idle()
        else:
            self.sev_badge.setStyleSheet(
                f"background:{self._sev_color}; color:#fff; border-radius:3px; "
                "font-size:10px; font-weight:bold;")
            label = str(count) if count < 10000 else "9999+"
            self.count_badge.setText(label)
            self.count_badge.setStyleSheet(
                f"background:{_FAIL_COLOR}; color:#fff; border-radius:3px; "
                "font-size:11px; font-weight:bold;")
            if self.check.fixable:
                self.fix_btn.setEnabled(True)
                self.fix_btn.setStyleSheet(
                    "QPushButton { background:#2a5a2a; color:#7fff7f; border-radius:4px; font-size:10px; font-weight:bold; }"
                    "QPushButton:hover { background:#3a7a3a; }")
            else:
                self.fix_btn.setEnabled(True)
                self.fix_btn.setStyleSheet(
                    "QPushButton { background:#5a4010; color:#e0b050; border-radius:4px; font-size:10px; font-weight:bold; }"
                    "QPushButton:hover { background:#7a5818; }")

    def _set_fix_idle(self):
        self.fix_btn.setEnabled(False)
        self.fix_btn.setStyleSheet(
            "QPushButton { background:#2a2a2a; color:#555; border-radius:4px; font-size:10px; }")

    def reset(self):
        self.result = None
        self.sev_badge.setStyleSheet(
            "background:#3a3a3a; color:#666; border-radius:3px; "
            "font-size:10px; font-weight:bold;")
        self.count_badge.setText("—")
        self.count_badge.setStyleSheet(
            "background:#3a3a3a; color:#888; border-radius:3px; font-size:11px;")
        self._set_fix_idle()

    def _on_fix(self):
        if not self.result or not self.check.fixable:
            return
        try:
            fixed = self.check.fix(self.result)
            cmds.inViewMessage(
                amg=f"<hl>Fixed {fixed} issue(s)</hl> — {self.check.label}",
                pos="topCenter", fade=True)
        except Exception as e:
            cmds.warning(f"LayoutQC fix failed: {e}")


# ---------------------------------------------------------------------------
# Category group widget
# ---------------------------------------------------------------------------

class _CategoryGroup(QtWidgets.QGroupBox):
    def __init__(self, category_label: str, checks: list, parent=None):
        super().__init__(category_label, parent)
        self._rows: List[_CheckRow] = []

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(1)

        for check in checks:
            row = _CheckRow(check)
            self._rows.append(row)
            layout.addWidget(row)

    @property
    def rows(self) -> List[_CheckRow]:
        return self._rows

    def set_all_checked(self, state: bool):
        for row in self._rows:
            row.cb.setChecked(state)


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------

class LayoutQCWindow(QtWidgets.QWidget):
    WINDOW_NAME = "LayoutQCMainWindow"

    def __init__(self, parent=_maya_main_window()):
        super().__init__(parent)
        self.setObjectName(self.WINDOW_NAME)
        self.setWindowTitle("LayoutQC — Layout Quality Checker")
        self.setWindowFlags(
            QtCore.Qt.Window |
            QtCore.Qt.WindowMinimizeButtonHint |
            QtCore.Qt.WindowMaximizeButtonHint |
            QtCore.Qt.WindowCloseButtonHint
        )
        self.setMinimumSize(540, 620)
        self.resize(580, 920)
        self.setStyleSheet(_STYLESHEET)

        self._current_profile = "shot"
        self._last_results: Dict[str, CheckResult] = {}
        self._category_groups: List[_CategoryGroup] = []
        self._all_rows: List[_CheckRow] = []

        self._build_ui()
        self._load_profile("shot")

    # ------------------------------------------------------------------ #
    # UI construction
    # ------------------------------------------------------------------ #

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 8)
        root.setSpacing(6)

        # Banner
        root.addWidget(_Banner())

        # --- Profile row ---
        profile_row = QtWidgets.QHBoxLayout()
        profile_row.setContentsMargins(8, 4, 8, 0)
        profile_row.setSpacing(8)
        profile_row.addWidget(QtWidgets.QLabel("Profile:"))
        self.profile_combo = QtWidgets.QComboBox()
        for pid, pdata in reg.PROFILES.items():
            self.profile_combo.addItem(pdata["label"], pid)
        self.profile_combo.currentIndexChanged.connect(
            lambda: self._load_profile(self.profile_combo.currentData()))
        profile_row.addWidget(self.profile_combo)
        profile_row.addStretch()
        root.addLayout(profile_row)

        # --- Shot range row ---
        range_row = QtWidgets.QHBoxLayout()
        range_row.setContentsMargins(8, 0, 8, 0)
        range_row.setSpacing(6)
        range_row.addWidget(QtWidgets.QLabel("Shot Range:"))
        range_row.addWidget(QtWidgets.QLabel("Start"))
        self.start_spin = QtWidgets.QSpinBox()
        self.start_spin.setRange(-99999, 99999)
        self.start_spin.setFixedWidth(72)
        range_row.addWidget(self.start_spin)
        range_row.addWidget(QtWidgets.QLabel("End"))
        self.end_spin = QtWidgets.QSpinBox()
        self.end_spin.setRange(-99999, 99999)
        self.end_spin.setFixedWidth(72)
        range_row.addWidget(self.end_spin)
        range_row.addStretch()
        self._sync_playback_range()
        root.addLayout(range_row)

        # --- All / None / Run / Fix All row ---
        sel_row = QtWidgets.QHBoxLayout()
        sel_row.setContentsMargins(8, 4, 8, 0)
        sel_row.setSpacing(6)

        all_btn = QtWidgets.QPushButton("All")
        all_btn.setFixedWidth(50)
        all_btn.clicked.connect(lambda: self._set_all(True))
        sel_row.addWidget(all_btn)

        none_btn = QtWidgets.QPushButton("None")
        none_btn.setFixedWidth(50)
        none_btn.clicked.connect(lambda: self._set_all(False))
        sel_row.addWidget(none_btn)

        sel_row.addStretch()

        self.run_btn = QtWidgets.QPushButton("Run Checks")
        self.run_btn.setFixedWidth(110)
        self.run_btn.setStyleSheet(
            "QPushButton{background:#4a2a7a;} QPushButton:hover{background:#5e3a94;}")
        self.run_btn.clicked.connect(self._run)
        sel_row.addWidget(self.run_btn)

        self.fix_all_btn = QtWidgets.QPushButton("Fix All")
        self.fix_all_btn.setFixedWidth(80)
        self.fix_all_btn.setEnabled(False)
        self.fix_all_btn.clicked.connect(self._fix_all)
        sel_row.addWidget(self.fix_all_btn)

        root.addLayout(sel_row)

        # Separator
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.HLine)
        sep.setStyleSheet("color:#404040;")
        root.addWidget(sep)

        # Scrollable check list
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        self._checks_widget  = QtWidgets.QWidget()
        self._checks_layout  = QtWidgets.QVBoxLayout(self._checks_widget)
        self._checks_layout.setContentsMargins(6, 4, 6, 4)
        self._checks_layout.setSpacing(6)
        self._checks_layout.addStretch()
        scroll.setWidget(self._checks_widget)
        root.addWidget(scroll, 1)

        # Separator
        sep2 = QtWidgets.QFrame()
        sep2.setFrameShape(QtWidgets.QFrame.HLine)
        sep2.setStyleSheet("color:#404040;")
        root.addWidget(sep2)

        # Progress + status
        bot = QtWidgets.QVBoxLayout()
        bot.setContentsMargins(8, 0, 8, 0)
        bot.setSpacing(4)

        self.progress = QtWidgets.QProgressBar()
        self.progress.setValue(0)
        self.progress.setTextVisible(True)
        self.progress.setFormat("")
        self.progress.setFixedHeight(16)
        bot.addWidget(self.progress)

        self.status_lbl = QtWidgets.QLabel("Ready")
        self.status_lbl.setAlignment(QtCore.Qt.AlignCenter)
        self.status_lbl.setStyleSheet("color:#888; font-size:11px;")
        bot.addWidget(self.status_lbl)

        root.addLayout(bot)

        # Bottom buttons
        bbtns = QtWidgets.QHBoxLayout()
        bbtns.setContentsMargins(8, 0, 8, 0)
        bbtns.setSpacing(6)

        export_btn = QtWidgets.QPushButton("Export JSON Report")
        export_btn.clicked.connect(self._export_report)
        bbtns.addWidget(export_btn)

        copy_btn = QtWidgets.QPushButton("Copy Text Summary")
        copy_btn.clicked.connect(self._copy_text)
        bbtns.addWidget(copy_btn)

        root.addLayout(bbtns)

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #

    def _sync_playback_range(self):
        try:
            start = int(cmds.playbackOptions(q=True, min=True))
            end   = int(cmds.playbackOptions(q=True, max=True))
        except Exception:
            start, end = 1001, 1100
        self.start_spin.setValue(start)
        self.end_spin.setValue(end)

    # ------------------------------------------------------------------ #
    # Profile loading
    # ------------------------------------------------------------------ #

    def _load_profile(self, profile_id: str):
        self._current_profile = profile_id
        by_cat = reg.get_checks_by_category(reg.PROFILES[profile_id]["checks"])

        for grp in self._category_groups:
            grp.setParent(None)
        self._category_groups.clear()
        self._all_rows.clear()

        self._checks_layout.takeAt(self._checks_layout.count() - 1)

        for cat_label, checks in by_cat.items():
            grp = _CategoryGroup(cat_label, checks)
            self._category_groups.append(grp)
            self._all_rows.extend(grp.rows)
            self._checks_layout.addWidget(grp)

        self._checks_layout.addStretch()
        self._reset_results()

    # ------------------------------------------------------------------ #
    # Run
    # ------------------------------------------------------------------ #

    def _run(self):
        enabled_ids = [row.check.id for row in self._all_rows if row.cb.isChecked()]
        if not enabled_ids:
            cmds.warning("LayoutQC: No checks selected.")
            return

        self.run_btn.setEnabled(False)
        self.fix_all_btn.setEnabled(False)
        self._reset_results()

        shot_start = self.start_spin.value()
        shot_end   = self.end_spin.value()

        def _progress(current, total, label):
            self.progress.setMaximum(max(total, 1))
            self.progress.setValue(current)
            self.progress.setFormat(label if current < total else "Complete")
            QtWidgets.QApplication.processEvents()

        try:
            self._last_results = runner.run_checks(
                enabled_ids,
                shot_start  = shot_start,
                shot_end    = shot_end,
                progress_cb = _progress,
            )
        except Exception as e:
            cmds.warning(f"LayoutQC run error: {e}")
            self.status_lbl.setText(f"Error: {e}")
            self.run_btn.setEnabled(True)
            return

        self._apply_results()

    def _apply_results(self):
        errors = warnings = infos = passes = 0
        has_fixable = False

        for row in self._all_rows:
            result = self._last_results.get(row.check.id)
            if result is None:
                continue
            row.set_result(result)
            if result.passed:
                passes += 1
            elif row.check.severity == Severity.ERROR:
                errors += 1
            elif row.check.severity == Severity.WARNING:
                warnings += 1
            else:
                infos += 1
            if not result.passed and row.check.fixable:
                has_fixable = True

        parts = []
        if errors:
            parts.append(f"<font color='{_FAIL_COLOR}'>{errors} Error(s)</font>")
        if warnings:
            parts.append(f"<font color='#e0b050'>{warnings} Warning(s)</font>")
        if infos:
            parts.append(f"<font color='#6ab0e0'>{infos} Info</font>")
        parts.append(f"<font color='{_PASS_COLOR}'>{passes} Passed</font>")
        self.status_lbl.setText("  |  ".join(parts))

        self.fix_all_btn.setEnabled(has_fixable)
        self.run_btn.setEnabled(True)

    def _reset_results(self):
        self._last_results.clear()
        self.progress.setValue(0)
        self.progress.setFormat("")
        self.status_lbl.setText("Ready")
        for row in self._all_rows:
            row.reset()

    # ------------------------------------------------------------------ #
    # Fix all
    # ------------------------------------------------------------------ #

    def _fix_all(self):
        fixed_total = 0
        for row in self._all_rows:
            if not row.check.fixable or not row.result or row.result.passed:
                continue
            try:
                fixed_total += row.check.fix(row.result)
            except Exception as e:
                cmds.warning(f"LayoutQC: fix failed for {row.check.id}: {e}")

        cmds.inViewMessage(
            amg=f"<hl>Fixed {fixed_total} total issues</hl> — re-run to verify",
            pos="topCenter", fade=True)
        self._run()

    # ------------------------------------------------------------------ #
    # Select all / none
    # ------------------------------------------------------------------ #

    def _set_all(self, state: bool):
        for grp in self._category_groups:
            grp.set_all_checked(state)

    # ------------------------------------------------------------------ #
    # Export
    # ------------------------------------------------------------------ #

    def _export_report(self):
        if not self._last_results:
            cmds.warning("LayoutQC: Run checks first.")
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Save LayoutQC Report", "", "JSON (*.json);;All Files (*)")
        if not path:
            return
        report = rep.build_report(
            self._last_results,
            profile    = self._current_profile,
            shot_start = self.start_spin.value(),
            shot_end   = self.end_spin.value(),
        )
        rep.save_report(report, path)
        cmds.inViewMessage(amg=f"<hl>Report saved</hl> → {path}",
                           pos="topCenter", fade=True)

    def _copy_text(self):
        if not self._last_results:
            cmds.warning("LayoutQC: Run checks first.")
            return
        report  = rep.build_report(
            self._last_results,
            profile    = self._current_profile,
            shot_start = self.start_spin.value(),
            shot_end   = self.end_spin.value(),
        )
        summary = rep.report_to_text(report)
        QtWidgets.QApplication.clipboard().setText(summary)
        cmds.inViewMessage(amg="<hl>Text summary copied to clipboard</hl>",
                           pos="topCenter", fade=True)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

_instance: Optional[LayoutQCWindow] = None


def show():
    global _instance
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.objectName() == LayoutQCWindow.WINDOW_NAME:
            w.close()
            w.deleteLater()

    _instance = LayoutQCWindow()
    _instance.show()
    return _instance
