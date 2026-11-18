"""main_window.py — the SEQR shot grid.

All pipeline reads run on ``TaskRunner`` workers (project DB and Q: share can
stall); the window only draws ``SequenceView`` objects that
``SequenceSession`` returns.

Preview and Submit stay disabled until phase 1 ships the hython export: a
submit today would fail on every export task.
"""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QItemSelection, QItemSelectionModel, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QSplitter,
    QTableView, QVBoxLayout, QWidget,
)

from seqr import launch
from seqr.core import jobgraph, paths
from seqr.core.session import SequenceSession, SequenceView
from seqr.version import __version__

from .plan_dialog import PlanDialog
from .shot_model import COL_NOTES, ShotTableModel
from .workers import TaskRunner

_STYLE_PATH = Path(__file__).resolve().parent / "style.qss"
PHASE1_TIP = "Needs the hython export (phase 1). Use Plan to see the jobs it will submit."


def load_stylesheet() -> str:
    try:
        return _STYLE_PATH.read_text(encoding="utf-8")
    except OSError:
        return ""


def _label(text: str, name: str = "field_label") -> QLabel:
    label = QLabel(text)
    label.setObjectName(name)
    return label


def _set_state(label: QLabel, text: str, state: str) -> None:
    label.setText(text)
    label.setProperty("state", state)
    label.style().unpolish(label)
    label.style().polish(label)


class SequenceRenderWindow(QMainWindow):
    def __init__(self, session: SequenceSession | None, show: str | None = None,
                 sequence: str | None = None, parent=None) -> None:
        super().__init__(parent)
        self.session = session
        self.view: SequenceView | None = None
        self.dirty = False
        self._pending = (show, sequence)
        self.tasks = TaskRunner(self)

        self.setWindowTitle(f"SEQR - Sequence Render  v{__version__}")
        self.resize(1320, 780)
        self.setStyleSheet(load_stylesheet())
        self._build()
        self.tasks.busy_changed.connect(self._on_busy)

        if session is None:
            self._show_banner("metal_api not found - set METAL_API_PATH or DEV_METAL_API_PATH and restart.")
            self._update_actions()
        else:
            self._load_projects()

    # ---- layout -------------------------------------------------------------------

    def _build(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame(objectName="header")
        row = QHBoxLayout(header)
        row.setContentsMargins(12, 8, 12, 8)
        row.addWidget(_label("SEQR", "title_label"))
        row.addSpacing(16)
        self.show_combo, self.seq_combo = QComboBox(), QComboBox()
        self.show_combo.setMinimumWidth(140)
        self.seq_combo.setMinimumWidth(140)
        self.passes_edit = QLineEdit("beauty")
        self.passes_edit.setToolTip("Render passes, comma separated. Each needs /Render/<pass> in the hip.")
        self.passes_edit.setMaximumWidth(220)
        self.refresh_btn = QPushButton("Refresh")
        for text, widget in (("Show", self.show_combo), ("Sequence", self.seq_combo), ("Passes", self.passes_edit)):
            row.addWidget(_label(text))
            row.addWidget(widget)
            row.addSpacing(8)
        row.addWidget(self.refresh_btn)
        row.addStretch(1)
        root.addWidget(header)

        body = QVBoxLayout()
        body.setContentsMargins(12, 8, 12, 8)
        self.banner = QLabel(objectName="banner")
        self.banner.setWordWrap(True)
        self.banner.hide()
        body.addWidget(self.banner)
        self.manifest_label = _label("", "path_label")
        self.hip_label = _label("", "path_label")
        for widget in (self.manifest_label, self.hip_label):
            widget.setTextInteractionFlags(Qt.TextSelectableByMouse)
            body.addWidget(widget)

        self.model = ShotTableModel(self._toggle_shot, self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideRight)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(COL_NOTES, QHeaderView.Stretch)
        self.table.selectionModel().selectionChanged.connect(self._on_selection)

        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setPlaceholderText("Select a shot")
        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self.table)
        splitter.addWidget(self.details)
        splitter.setSizes([900, 380])
        body.addWidget(splitter, 1)

        actions = QHBoxLayout()
        self.select_btn = QPushButton("Select renderable")
        self.write_btn = QPushButton("Write manifest", objectName="primary")
        self.houdini_btn = QPushButton("Open in Houdini")
        self.plan_btn = QPushButton("Plan farm jobs")
        self.preview_btn = QPushButton("Preview")
        self.submit_btn = QPushButton("Submit")
        for btn in (self.preview_btn, self.submit_btn):
            btn.setToolTip(PHASE1_TIP)
        actions.addWidget(self.select_btn)
        actions.addStretch(1)
        for btn in (self.write_btn, self.houdini_btn, self.plan_btn, self.preview_btn, self.submit_btn):
            actions.addWidget(btn)
        body.addLayout(actions)
        root.addLayout(body, 1)
        self.setCentralWidget(central)

        self.show_combo.currentTextChanged.connect(self._on_show_changed)
        self.seq_combo.currentTextChanged.connect(lambda _t: self._load_sequence())
        self.refresh_btn.clicked.connect(self._load_sequence)
        self.passes_edit.editingFinished.connect(self._load_sequence)
        self.select_btn.clicked.connect(self._select_renderable)
        self.write_btn.clicked.connect(self._write_manifest)
        self.houdini_btn.clicked.connect(self._open_houdini)
        self.plan_btn.clicked.connect(self._plan)

    # ---- loading ------------------------------------------------------------------

    def _load_projects(self) -> None:
        self.statusBar().showMessage("Loading projects...")
        self.tasks.start(lambda: (self.session.source.projects(), self.session.source.synced_at()),
                         self._on_projects, self._on_error)

    def _on_projects(self, result) -> None:
        projects, synced = result
        self.statusBar().showMessage(f"Project DB synced {synced or 'never'}")
        show, _ = self._pending
        self._fill(self.show_combo, projects, show)

    def _on_show_changed(self, show: str) -> None:
        if not show or not self._confirm_discard():
            return
        self.seq_combo.blockSignals(True)
        self.seq_combo.clear()
        self.seq_combo.blockSignals(False)
        self.tasks.start(lambda: self.session.source.sequences(show), self._on_sequences, self._on_error)

    def _on_sequences(self, sequences: list[str]) -> None:
        _, sequence = self._pending
        self._pending = (None, None)
        self._fill(self.seq_combo, sequences, sequence)

    @staticmethod
    def _fill(combo: QComboBox, items: list[str], wanted: str | None) -> None:
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(items)
        combo.setCurrentIndex(items.index(wanted) if wanted in items else (0 if items else -1))
        combo.blockSignals(False)
        combo.currentTextChanged.emit(combo.currentText())

    def passes(self) -> list[str]:
        return [p.strip() for p in self.passes_edit.text().split(",") if p.strip()]

    def _load_sequence(self) -> None:
        show, sequence = self.show_combo.currentText(), self.seq_combo.currentText()
        if not (show and sequence and self.session) or not self._confirm_discard():
            return
        passes = self.passes()
        self.statusBar().showMessage(f"Reading {show}/{sequence}...")
        self.tasks.start(lambda: self.session.load(show, sequence, passes), self._on_view, self._on_error)

    def _on_view(self, view: SequenceView) -> None:
        self.view, self.dirty = view, False
        self.banner.hide()
        self.model.set_view(view)
        self._refresh_labels()
        shots = view.manifest["shots"]
        ready = sum(1 for s in shots.values() if not s["problems"])
        self.statusBar().showMessage(f"{view.show}/{view.sequence}: {len(shots)} shots, {ready} renderable")
        self._update_actions()

    def _on_error(self, message: str) -> None:
        self._show_banner(message)
        self.statusBar().showMessage("Failed")

    # ---- edits ----------------------------------------------------------------------

    def _toggle_shot(self, shot: str, enabled: bool) -> None:
        try:
            self.view = self.session.set_enabled(self.view, shot, enabled)
        except ValueError as exc:
            self._show_banner(str(exc))
            return
        self.dirty = True
        self.model.update_view(self.view)
        self._refresh_labels()
        self._on_selection()

    def _write_manifest(self) -> None:
        view = self.view
        self.tasks.start(lambda: self.session.write(view), self._on_written, self._on_error)

    def _on_written(self, view: SequenceView) -> None:
        self.view, self.dirty = view, False
        self._refresh_labels()
        self.statusBar().showMessage(f"Wrote {view.manifest_path}")
        self._update_actions()

    def _confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        answer = QMessageBox.question(
            self, "SEQR", "Shot toggles have not been written to the manifest. Discard them?",
            QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Cancel)
        if answer == QMessageBox.Discard:
            self.dirty = False
            return True
        return False

    # ---- actions --------------------------------------------------------------------

    def selected_shots(self) -> list[str]:
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        return [self.model.shot_at(r) for r in rows]

    def _select_renderable(self) -> None:
        selection = QItemSelection()
        shots = self.view.manifest["shots"] if self.view else {}
        for name, entry in shots.items():
            if entry["enabled"]:
                row = self.model.row_of(name)
                selection.select(self.model.index(row, 0), self.model.index(row, self.model.columnCount() - 1))
        self.table.selectionModel().select(selection, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)

    def _plan(self) -> None:
        if not self.view:
            return
        shots = [s for s in self.selected_shots() if self.view.manifest["shots"][s]["enabled"]]
        if not shots:
            self._show_banner("Select at least one enabled shot to plan.")
            return
        if self.dirty:
            self._show_banner("Write the manifest first - the farm reads it from disk.")
            return
        view = self.view
        self.tasks.start(lambda: self.session.plan(view, shots), self._on_plan, self._on_error)

    def _on_plan(self, planned) -> None:
        self.banner.hide()
        PlanDialog(planned, self).exec()

    def _open_houdini(self) -> None:
        shots = self.selected_shots()
        if not self.view or len(shots) != 1:
            self._show_banner("Select exactly one shot to open in Houdini.")
            return
        if self.view.hip is None:
            self._show_banner(f"No sequence hip yet in {paths.seq_hip_dir(self.view.show, self.view.sequence, self.session.root)}")
            return
        try:
            install = jobgraph.houdini_install(self.session.source.get_env("HOUDINI_PATH") or "")
            package = launch.metal_package_path()
            env = launch.houdini_env(
                self.view.show, self.view.sequence, shots[0], self.view.manifest_path,
                Path(self.session.root) if self.session.root else paths.production_root(),
                dict(os.environ), launch.metal_tools_path(package), paths.metal_api_root(),
                launch.pipeline_vars(self.session.source.get_env))
            launch.launch_houdini(self.view.hip, env, install)
        except (ValueError, OSError) as exc:
            self._show_banner(str(exc))
            return
        self.statusBar().showMessage(f"Opening {self.view.hip.name} on {shots[0]}")

    # ---- state ----------------------------------------------------------------------

    def _refresh_labels(self) -> None:
        view = self.view
        if view is None:
            return
        if self.dirty:
            _set_state(self.manifest_label, f"Manifest: {view.manifest_path}  (unsaved toggles)", "dirty")
        elif view.manifest_on_disk:
            _set_state(self.manifest_label, f"Manifest: {view.manifest_path}", "ready")
        else:
            _set_state(self.manifest_label, f"Manifest: {view.manifest_path}  (not written yet)", "missing")
        if view.hip:
            _set_state(self.hip_label, f"Sequence hip: {view.hip}", "ready")
        else:
            hip_dir = paths.seq_hip_dir(view.show, view.sequence, self.session.root)
            _set_state(self.hip_label, f"Sequence hip: none in {hip_dir}", "missing")

    def _on_selection(self, *_args) -> None:
        shots = self.selected_shots() if self.view else []
        if len(shots) != 1:
            self.details.setPlainText(f"{len(shots)} shots selected" if shots else "")
        else:
            self.details.setPlainText(self._shot_details(shots[0]))
        self._update_actions()

    def _shot_details(self, shot: str) -> str:
        entry = self.view.manifest["shots"][shot]
        summary = self.view.renders.get(shot)
        lines = [shot, "", f"enabled:        {entry['enabled']}",
                 f"frames:         {entry['frame_range']}", f"resolution:     {entry['resolution']}",
                 f"master status:  {entry['master_status']}", f"lighting master:\n  {entry['lighting_master']}",
                 f"shot path:\n  {entry['shot_path']}", ""]
        if summary and summary.version:
            lines.append(f"last render:    {summary.label}")
            lines += [f"  {p}: {n} frames" for p, n in summary.frames_by_pass.items()]
        else:
            lines.append("last render:    none")
        for title, key in (("problems", "problems"), ("warnings", "warnings")):
            if entry.get(key):
                lines += ["", f"{title}:"] + [f"  - {m}" for m in entry[key]]
        return "\n".join(lines)

    def _update_actions(self) -> None:
        has_view = self.view is not None and not self.tasks.busy
        selected = self.selected_shots() if self.view else []
        self.write_btn.setEnabled(has_view)
        self.select_btn.setEnabled(has_view)
        self.plan_btn.setEnabled(has_view and bool(selected))
        self.houdini_btn.setEnabled(has_view and len(selected) == 1)
        self.preview_btn.setEnabled(False)
        self.submit_btn.setEnabled(False)
        self.refresh_btn.setEnabled(self.session is not None and not self.tasks.busy)

    def _on_busy(self, busy: bool) -> None:
        self.setCursor(Qt.BusyCursor if busy else Qt.ArrowCursor)
        self._update_actions()

    def _show_banner(self, message: str) -> None:
        self.banner.setText(message)
        self.banner.show()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._confirm_discard():
            event.accept()
        else:
            event.ignore()
