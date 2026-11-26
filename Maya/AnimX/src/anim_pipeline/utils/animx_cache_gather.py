# animx_cache_gather.py
# ---------------------------------
# Qt window for the animation Cache QC tool. Resolution and the QC report live in
# animx_cache_qc.py, Maya staging in animx_cache_stage.py - this file is
# presentation only.
#
# Entry point: show_cache_gather_window(), used by the AnimX shelf button
# (config/shelves/shelf_AnimX.mel -> anim_pipeline.main.cache_gather_tool) and by
# METAL's Gather > Cache Preview menu item, which delegates here.
# ---------------------------------

import os
from pathlib import Path

from anim_pipeline.qt_compat import QtWidgets, QtCore, QtGui

from anim_pipeline.utils.animx_cache_qc import (
    QC_FAIL,
    QC_INFO,
    QC_PASS,
    QC_WARN,
    get_current_job_shot,
    list_sequences_and_shots,
    run_cache_qc,
)
from anim_pipeline.utils.animx_cache_stage import stage_cfx_master


# ---------------------------------------------------------------------------
# Shared UI constants  (AnimQC look and feel)
# ---------------------------------------------------------------------------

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
QListWidget                 { background:#2a2a2a; border:1px solid #404040; border-radius:4px; }
QListWidget::item           { padding:5px 8px; border-bottom:1px solid #333; }
QListWidget::item:hover     { background:#383838; }
QListWidget::item:selected  { background:#2a4a6a; color:#fff; }
QTreeWidget                 { background:#2a2a2a; border:1px solid #404040; border-radius:4px; }
QTreeWidget::item           { padding:3px 4px; }
QTreeWidget::item:selected  { background:#2a4a6a; color:#fff; }
QHeaderView::section        { background:#3a3a3a; color:#b0b0b0; border:none;
                               border-right:1px solid #2d2d2d; padding:4px 6px; }
QCheckBox                   { color:#c0c0c0; }
QScrollArea                 { border:none; }
QScrollBar:vertical         { background:#2a2a2a; width:10px; margin:0; }
QScrollBar::handle:vertical { background:#555; min-height:20px; border-radius:4px; }
QScrollBar::handle:vertical:hover { background:#777; }
"""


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
        candidates.append(os.path.join(os.path.expanduser("~"), "Documents", "maya", ver, "prefs", "icons", icon_name))

    for path in candidates:
        if path and os.path.exists(path):
            return QtGui.QPixmap(path).scaled(size, size, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
    return None


class _Banner(QtWidgets.QWidget):
    def __init__(self, title: str = "AnimX", subtitle: str = "ZebuFX | Animation", parent=None):
        super().__init__(parent)
        self._title = title
        self._subtitle = subtitle
        self._icon = _find_icon_pixmap("animX_cacheGather.png")
        self.setFixedHeight(54)

    def paintEvent(self, _event):
        p = QtGui.QPainter(self)
        grad = QtGui.QLinearGradient(0, 0, self.width(), 0)
        grad.setColorAt(0, QtGui.QColor("#3a1a1a"))
        grad.setColorAt(0.5, QtGui.QColor("#5a2828"))
        grad.setColorAt(1, QtGui.QColor("#3a1818"))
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


_QC_COLOR = {
    QC_PASS: "#7ec699",
    QC_INFO: "#8b949e",
    QC_WARN: "#ffb74d",
    QC_FAIL: "#e57373",
}


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

_cache_gather_instance = None


def show_cache_gather_window():
    """Show the Cache QC UI window (singleton)."""
    global _cache_gather_instance
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.objectName() == CacheGatherWindow.WINDOW_NAME:
            w.show()
            w.raise_()
            w.activateWindow()
            return w
    from anim_pipeline.utils.animx_pipeline_utils import get_maya_window
    _cache_gather_instance = CacheGatherWindow(parent=get_maya_window())
    _cache_gather_instance.show()
    return _cache_gather_instance


class CacheGatherWindow(QtWidgets.QWidget):
    """QC the published animation caches against the downstream CFX master."""

    WINDOW_NAME = "AnimXCacheGatherWindow"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(self.WINDOW_NAME)
        self.setWindowTitle("AnimX | Cache QC")
        self.setWindowFlags(
            QtCore.Qt.Window |
            QtCore.Qt.WindowMinimizeButtonHint |
            QtCore.Qt.WindowMaximizeButtonHint |
            QtCore.Qt.WindowCloseButtonHint
        )
        self.resize(860, 620)
        self.setStyleSheet(_STYLESHEET)
        self._shots_data = []
        self._report = None
        self._init_ui()
        self._load_sequences_shots()

    # -- construction ------------------------------------------------

    def _init_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 8)
        root.setSpacing(6)

        root.addWidget(_Banner("AnimX | Cache QC"))

        body = QtWidgets.QHBoxLayout()
        body.setContentsMargins(8, 0, 8, 0)
        body.setSpacing(8)

        # -- left: shot selection
        sel_grp = QtWidgets.QGroupBox("Shot Selection")
        sel_grp.setMaximumWidth(240)
        sel_layout = QtWidgets.QVBoxLayout(sel_grp)
        sel_layout.setSpacing(6)

        self._seq_combo = QtWidgets.QComboBox()
        self._seq_combo.currentIndexChanged.connect(self._on_sequence_changed)
        sel_layout.addWidget(self._seq_combo)

        self._shot_list = QtWidgets.QListWidget()
        self._shot_list.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self._shot_list.itemSelectionChanged.connect(self._on_shot_changed)
        sel_layout.addWidget(self._shot_list, 1)
        body.addWidget(sel_grp)

        # -- right: QC report
        qc_grp = QtWidgets.QGroupBox("Downstream Check (CFX Master)")
        qc_layout = QtWidgets.QVBoxLayout(qc_grp)
        qc_layout.setSpacing(6)

        self._verdict = QtWidgets.QLabel("Select a shot.")
        self._verdict.setStyleSheet("font-weight:bold; font-size:13px; color:#8b949e;")
        self._verdict.setWordWrap(True)
        qc_layout.addWidget(self._verdict)

        self._info = QtWidgets.QLabel("")
        self._info.setStyleSheet("color:#8b949e; font-size:10px;")
        self._info.setWordWrap(True)
        self._info.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        qc_layout.addWidget(self._info)

        self._tree = QtWidgets.QTreeWidget()
        self._tree.setHeaderLabels(["Asset / Check", "Status", "Detail"])
        self._tree.setColumnWidth(0, 200)
        self._tree.setColumnWidth(1, 60)
        self._tree.setAlternatingRowColors(False)
        qc_layout.addWidget(self._tree, 1)
        body.addWidget(qc_grp, 1)

        root.addLayout(body, 1)

        self._status = QtWidgets.QLabel("")
        self._status.setAlignment(QtCore.Qt.AlignCenter)
        self._status.setStyleSheet("color:#888; font-size:11px;")
        self._status.setWordWrap(True)
        root.addWidget(self._status)

        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.HLine)
        sep.setStyleSheet("color:#404040;")
        root.addWidget(sep)

        bbtns = QtWidgets.QHBoxLayout()
        bbtns.setContentsMargins(8, 0, 8, 0)
        bbtns.setSpacing(6)

        self._hide_env = QtWidgets.QCheckBox("Hide environment")
        self._hide_env.setChecked(True)
        self._hide_env.setToolTip("Hide /Shot/Environment set dressing in the preview.")
        bbtns.addWidget(self._hide_env)

        readonly = QtWidgets.QLabel("read-only")
        readonly.setStyleSheet("color:#7ec699; font-size:10px; padding:0 4px;")
        readonly.setToolTip(
            "The staged master is opened read-only: the edit target is the session\n"
            "layer and every published layer is locked, so hiding or moving a prim\n"
            "cannot be written back to the shot's publish."
        )
        bbtns.addWidget(readonly)

        self._refresh_btn = QtWidgets.QPushButton("Re-run QC")
        self._refresh_btn.clicked.connect(self._run_qc)
        bbtns.addWidget(self._refresh_btn)

        self._gather_btn = QtWidgets.QPushButton("Preview Master")
        self._gather_btn.setStyleSheet(
            "QPushButton{background:#2a6a3a;color:#e8fff0;font-weight:bold;padding:8px 16px;}"
            "QPushButton:hover{background:#3a7a4a;}"
            "QPushButton:disabled{background:#2a2a2a;color:#606060;}")
        self._gather_btn.clicked.connect(self._on_gather)
        bbtns.addWidget(self._gather_btn)

        bbtns.addStretch()

        close_btn = QtWidgets.QPushButton("Close")
        close_btn.clicked.connect(self.close)
        bbtns.addWidget(close_btn)

        root.addLayout(bbtns)

    # -- shot picker -------------------------------------------------

    def _load_sequences_shots(self):
        self._shots_data = list_sequences_and_shots()
        if not self._shots_data:
            self._status.setText("No sequences/shots found. Check PRODUCTION_PATH/Shots.")
            self._gather_btn.setEnabled(False)
            self._refresh_btn.setEnabled(False)
            return

        job_seq, job_shot = get_current_job_shot()
        sequences = sorted({s["sequence"] for s in self._shots_data})
        self._seq_combo.blockSignals(True)
        self._seq_combo.clear()
        for seq in sequences:
            self._seq_combo.addItem(seq, seq)
        if job_seq in sequences:
            self._seq_combo.setCurrentIndex(sequences.index(job_seq))
        self._seq_combo.blockSignals(False)

        self._populate_shots(select_shot=job_shot)

    def _populate_shots(self, select_shot=None):
        seq = self._seq_combo.currentData()
        self._shot_list.blockSignals(True)
        self._shot_list.clear()
        shots = [s["shot"] for s in self._shots_data if s["sequence"] == seq]
        self._shot_list.addItems(shots)
        self._shot_list.blockSignals(False)
        if not shots:
            self._clear_report("No shots in this sequence.")
            return
        row = shots.index(select_shot) if select_shot in shots else 0
        self._shot_list.setCurrentRow(row)   # fires _on_shot_changed -> _run_qc

    def _on_sequence_changed(self):
        self._populate_shots()

    def _on_shot_changed(self):
        self._run_qc()

    def _current_shot_path(self):
        item = self._shot_list.currentItem()
        seq = self._seq_combo.currentData()
        if not item or not seq:
            return None
        for s in self._shots_data:
            if s["sequence"] == seq and s["shot"] == item.text():
                return Path(s["path"])
        return None

    # -- QC ----------------------------------------------------------

    def _clear_report(self, message):
        self._report = None
        self._tree.clear()
        self._info.setText("")
        self._verdict.setText(message)
        self._verdict.setStyleSheet("font-weight:bold; font-size:13px; color:#8b949e;")

    def _run_qc(self):
        shot_path = self._current_shot_path()
        if not shot_path:
            self._clear_report("Select a shot.")
            return

        self._status.setText("Running QC on " + shot_path.name + " ...")
        QtWidgets.QApplication.processEvents()
        try:
            report = run_cache_qc(shot_path)
        except Exception as e:
            import traceback
            traceback.print_exc()
            self._clear_report("QC failed: " + str(e))
            self._status.setText("QC failed - see the script editor.")
            return

        self._report = report
        self._render_report(report)
        self._status.setText("")

    def _render_report(self, report):
        self._tree.clear()

        fails = sum(1 for a in report["assets"] if a["status"] == QC_FAIL)
        warns = sum(1 for a in report["assets"] if a["status"] == QC_WARN)
        total = len(report["assets"])

        if report["status"] == QC_FAIL:
            headline = f"FAIL - {fails} of {total} asset(s) will not reach downstream correctly"
        elif report["status"] == QC_WARN:
            headline = f"WARN - {warns} of {total} asset(s) need a look"
        else:
            headline = f"PASS - {total} asset(s) compose correctly in the CFX master"
        self._verdict.setText(headline)
        self._verdict.setStyleSheet(
            "font-weight:bold; font-size:13px; color:%s;" % _QC_COLOR.get(report["status"], "#8b949e")
        )

        info_bits = []
        if report["master"]:
            info_bits.append("Master: " + report["master"])
        if report["built_at"]:
            info_bits.append("Built: %s by %s" % (report["built_at"], report["built_by"] or "unknown"))
        if report["frame_range"]:
            info_bits.append("Shot range: %.0f - %.0f" % report["frame_range"])
        flags = report["flags"]
        info_bits.append(
            "Embedded: transforms=%s, camera=%s"
            % ("yes" if flags.get("transforms") else "no", "yes" if flags.get("camera") else "no")
        )
        self._info.setText("\n".join(info_bits))

        for message in report["errors"]:
            status = QC_FAIL if not report["assets"] else QC_WARN
            item = QtWidgets.QTreeWidgetItem(self._tree, ["(shot)", status, message])
            self._colorize(item, status)

        for asset in report["assets"]:
            parent = QtWidgets.QTreeWidgetItem(
                self._tree,
                [asset["asset"], asset["status"], self._asset_summary(asset)],
            )
            self._colorize(parent, asset["status"])
            parent.setExpanded(asset["status"] in (QC_FAIL, QC_WARN))
            for chk in asset["checks"]:
                child = QtWidgets.QTreeWidgetItem(parent, [chk["name"], chk["status"], chk["detail"]])
                self._colorize(child, chk["status"])

    @staticmethod
    def _asset_summary(asset):
        version = asset.get("geo_version") or "no cache"
        latest = asset.get("latest_version")
        if latest and latest != asset.get("geo_version"):
            return f"master: {version}  (latest publish: {latest})"
        return f"master: {version}"

    @staticmethod
    def _colorize(item, status):
        color = QtGui.QColor(_QC_COLOR.get(status, "#e0e0e0"))
        item.setForeground(1, color)
        if status == QC_FAIL:
            item.setForeground(0, color)

    # -- staging -----------------------------------------------------

    def _on_gather(self):
        shot_path = self._current_shot_path()
        if not shot_path:
            QtWidgets.QMessageBox.warning(self, "No shot", "Please select a sequence and a shot.")
            return

        self._status.setText("Staging CFX master ...")
        QtWidgets.QApplication.processEvents()
        try:
            result = stage_cfx_master(shot_path, hide_environment=self._hide_env.isChecked())
        except Exception as e:
            import traceback
            traceback.print_exc()
            self._status.setText("Error: " + str(e))
            QtWidgets.QMessageBox.critical(self, "Cache QC Error", str(e))
            return

        lines = ["Staged: " + os.path.basename(result["master"])]
        lines.append("Read-only (%d published layer(s) locked)" % len(result.get("locked_layers") or []))
        if result["frame_range"]:
            lines.append("Frame range: %.0f - %.0f" % result["frame_range"])
        if result["flags"].get("transforms"):
            lines.append("Transforms: embedded (as downstream sees them)")
        else:
            lines.append("Transforms: re-applied per prim for preview")
        if result["camera"]:
            lines.append("Camera: " + result["camera"])
        self._status.setText("  |  ".join(lines))


# Legacy alias - the window was previously named for gathering, not QC.
CacheQCWindow = CacheGatherWindow
