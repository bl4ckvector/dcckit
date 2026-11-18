"""
relocate_widget.py
------------------
``RelocateWidget`` — the *Relocatable Package* tab.

Pick a project, tick any number of its assets, choose an output root and build a
package that keeps the METAL folder structure with relative USD paths (see
``src/relocate.py``). *Dry Run* lists what would be copied and its size without
copying. Same threading as the delivery tab: DB reads on ``DataService``,
packaging on ``RelocateWorker``.
"""

from __future__ import annotations

import os
import sys

from .qt import QtCore, QtGui, QtWidgets
from .data_service import DataService
from .widget import COPY_MODES, DEFAULT_PROJECTS_ROOT
from .worker import RelocateWorker
from ..progress import describe

_BAR_STEPS = 1000  # 0.1% resolution: on 350 GB one percent is 3.5 GB

# Phases with no meaningful measure show a busy bar with this text.
_BUSY_TEXT = {
    "plan": "Planning - reading USD dependencies ...",
    "transfer": "Copying - estimating time ...",
    "relocate": "Rewriting USD paths ...",
    "verify": "Verifying every USD path ...",
    "zip": "Zipping ...",
}


class RelocateWidget(QtWidgets.QWidget):
    """Form + live log for building a relocatable multi-asset package."""

    def __init__(self, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self._thread: QtCore.QThread | None = None
        self._worker: RelocateWorker | None = None
        self._last_out_dir: str | None = None
        self._settings = QtCore.QSettings("ZebuFX", "AssetPackager")
        self._pending_project = self._settings.value("relocate/project", "", str)
        self._pending_assets = set(self._settings.value("relocate/assets", [], list) or [])

        self._build_ui()
        self._wire()
        self._restore_settings()
        self._start_data_service()

    # ── construction ──────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)
        root.addWidget(self._build_source_group(), stretch=1)
        root.addWidget(self._build_output_group())
        root.addLayout(self._build_action_row())
        self.progress_bar = QtWidgets.QProgressBar()
        self.progress_bar.setRange(0, _BAR_STEPS)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFormat("Idle")
        root.addWidget(self.progress_bar)
        self.log_view = QtWidgets.QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(20000)
        root.addWidget(self.log_view, stretch=1)
        self.status_label = QtWidgets.QLabel("Ready.")
        self.status_label.setObjectName("statusLabel")
        root.addWidget(self.status_label)

    def _build_source_group(self) -> QtWidgets.QGroupBox:
        box = QtWidgets.QGroupBox("Assets — latest publish + release, with every USD dependency")
        form = QtWidgets.QFormLayout(box)
        form.setLabelAlignment(QtCore.Qt.AlignRight)

        self.project_combo = QtWidgets.QComboBox()
        self.project_combo.addItem("Loading projects ...", None)
        self.project_combo.setEnabled(False)
        form.addRow("Project", self.project_combo)

        self.filter_edit = QtWidgets.QLineEdit()
        self.filter_edit.setPlaceholderText("Filter assets ...")
        form.addRow("", self.filter_edit)

        self.asset_list = QtWidgets.QListWidget()
        self.asset_list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.asset_list.setMinimumHeight(140)
        form.addRow("Assets", self.asset_list)

        self.unsynced_check = QtWidgets.QCheckBox("Show unsynced (disk-only) assets")
        form.addRow("", self.unsynced_check)
        return box

    def _build_output_group(self) -> QtWidgets.QGroupBox:
        box = QtWidgets.QGroupBox("Output")
        form = QtWidgets.QFormLayout(box)
        form.setLabelAlignment(QtCore.Qt.AlignRight)

        self.out_edit = QtWidgets.QLineEdit()
        self.out_edit.setPlaceholderText("Keep it short: the package keeps METAL's deep folder structure")
        browse = QtWidgets.QPushButton("...")
        browse.setFixedWidth(32)
        browse.clicked.connect(self._browse_out)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.out_edit, stretch=1)
        row.addWidget(browse)
        form.addRow("Output root", row)

        self.name_edit = QtWidgets.QLineEdit()
        self.name_edit.setPlaceholderText("default: {project}_{asset}_{date}")
        form.addRow("Package name", self.name_edit)

        self.copy_combo = QtWidgets.QComboBox()
        self.copy_combo.addItems(COPY_MODES)
        self.copy_combo.setToolTip(
            "Non-USD files only — USD layers are always copied.\n"
            "auto: hardlink on the same volume, else copy\n"
            "hardlink: require hardlinks\ncopy: always byte-copy"
        )
        form.addRow("Transfer mode", self.copy_combo)

        self.zip_check = QtWidgets.QCheckBox("Also produce a single .zip")
        form.addRow("", self.zip_check)
        return box

    def _build_action_row(self) -> QtWidgets.QHBoxLayout:
        row = QtWidgets.QHBoxLayout()
        self.run_button = QtWidgets.QPushButton("Build Package")
        self.run_button.setObjectName("runButton")
        self.dry_button = QtWidgets.QPushButton("Dry Run")
        self.dry_button.setToolTip("List what would be packaged and its size; copy nothing")
        self.open_button = QtWidgets.QPushButton("Open Output Folder")
        self.open_button.setEnabled(False)
        for b in (self.run_button, self.dry_button, self.open_button):
            row.addWidget(b)
        row.addStretch(1)
        return row

    def _wire(self) -> None:
        self.project_combo.currentIndexChanged.connect(self._request_assets)
        self.unsynced_check.toggled.connect(self._on_unsynced_toggled)
        self.filter_edit.textChanged.connect(self._apply_filter)
        self.asset_list.itemSelectionChanged.connect(self._on_selection_changed)
        self.run_button.clicked.connect(lambda: self._on_run(dry_run=False))
        self.dry_button.clicked.connect(lambda: self._on_run(dry_run=True))
        self.open_button.clicked.connect(self._open_output)

    # ── pipeline data ─────────────────────────────────────────────────────────

    def _start_data_service(self) -> None:
        self._data_thread = QtCore.QThread(self)
        self._data_service = DataService()
        self._data_service.moveToThread(self._data_thread)
        self._data_service.projects_ready.connect(self._on_projects_ready)
        self._data_service.assets_ready.connect(self._on_assets_ready)
        self._data_service.error.connect(lambda m: self._set_status(m, error=True))
        self._data_thread.start()
        self._data_service.request_projects.emit()

    @QtCore.Slot(list)
    def _on_projects_ready(self, projects: list) -> None:
        self.project_combo.blockSignals(True)
        self.project_combo.clear()
        for p in projects:
            self.project_combo.addItem(p["name"], p["id"])
        self.project_combo.setEnabled(bool(projects))
        self.project_combo.blockSignals(False)
        if not projects:
            self.project_combo.addItem("(pipeline DB unavailable)", None)
            self._set_status(f"Pipeline DB unavailable at {self._data_service.db_path}.", error=True)
            return
        idx = self.project_combo.findText(self._pending_project)
        self.project_combo.setCurrentIndex(max(idx, 0))
        self._request_assets()

    def _request_assets(self) -> None:
        project_id = self.project_combo.currentData()
        if project_id is None:
            return
        self.asset_list.clear()
        self._set_status(f"Loading assets for {self.project_combo.currentText()} ...")
        self._data_service.request_assets.emit(int(project_id), self.unsynced_check.isChecked())

    def _on_unsynced_toggled(self, _checked: bool) -> None:
        self._pending_assets = set(self._selected_assets())
        self._request_assets()

    @QtCore.Slot(int, list)
    def _on_assets_ready(self, project_id: int, assets: list) -> None:
        if project_id != (self.project_combo.currentData() or -1):
            return  # superseded by a newer project selection
        self.asset_list.blockSignals(True)
        self.asset_list.clear()
        for a in assets:
            item = QtWidgets.QListWidgetItem(a["name"])
            tip = " / ".join(x for x in (a.get("asset_type"), a.get("status")) if x)
            item.setToolTip(tip or "Unsynced - no matching ShotGrid entity")
            if not tip:
                font = item.font()
                font.setItalic(True)
                item.setFont(font)
            self.asset_list.addItem(item)
            item.setSelected(a["name"] in self._pending_assets)
        self.asset_list.blockSignals(False)
        self._pending_assets = set()
        self._apply_filter(self.filter_edit.text())
        self._on_selection_changed()

    def _apply_filter(self, text: str) -> None:
        needle = text.strip().lower()
        for i in range(self.asset_list.count()):
            item = self.asset_list.item(i)
            item.setHidden(bool(needle) and needle not in item.text().lower())

    def _selected_assets(self) -> list[str]:
        return sorted(i.text() for i in self.asset_list.selectedItems())

    def _on_selection_changed(self) -> None:
        n = len(self._selected_assets())
        self._set_status(f"{n} of {self.asset_list.count()} asset(s) selected "
                         f"in {self.project_combo.currentText()}.")

    # ── run ───────────────────────────────────────────────────────────────────

    def _browse_out(self) -> None:
        start = self.out_edit.text() or os.path.expanduser("~")
        path = QtWidgets.QFileDialog.getExistingDirectory(self, "Select output root", start)
        if path:
            self.out_edit.setText(path)

    def _collect_params(self, dry_run: bool) -> dict:
        return {
            "projects_root": DEFAULT_PROJECTS_ROOT,
            "project": self.project_combo.currentText().strip(),
            "assets": self._selected_assets(),
            "out_root": self.out_edit.text().strip(),
            "name": self.name_edit.text().strip() or None,
            "copy_mode": self.copy_combo.currentText(),
            "make_zip": self.zip_check.isChecked(),
            "dry_run": dry_run,
        }

    def _validate(self, p: dict) -> str | None:
        if self.project_combo.currentData() is None:
            return "Select a Project (pipeline DB unavailable)."
        if not p["assets"]:
            return "Select at least one asset."
        if not p["out_root"]:
            return "Output root is required."
        return None

    def _on_run(self, dry_run: bool) -> None:
        if self._thread is not None:
            return
        params = self._collect_params(dry_run)
        err = self._validate(params)
        if err:
            self._set_status(err, error=True)
            return
        self._save_settings()
        self.log_view.clear()
        self._reset_progress("Starting ...")
        self._set_running(True)
        self._set_status("Planning ..." if dry_run else "Building package ...")

        self._thread = QtCore.QThread(self)
        self._worker = RelocateWorker(params)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.log.connect(self.log_view.appendPlainText)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._thread.quit)
        self._worker.failed.connect(self._thread.quit)
        self._thread.finished.connect(self._cleanup_thread)
        self._thread.start()

    @QtCore.Slot(str, object)
    def _on_progress(self, phase: str, snap) -> None:
        bar = self.progress_bar
        if snap is not None:  # a transfer snapshot: bytes, rate and ETA
            bar.setRange(0, _BAR_STEPS)
            bar.setValue(int(snap.fraction * _BAR_STEPS))
            bar.setFormat(describe(snap))
        elif phase == "done":
            bar.setRange(0, _BAR_STEPS)
            bar.setValue(_BAR_STEPS)
            bar.setFormat("Done")
        else:
            bar.setRange(0, 0)  # busy: no measure for this phase
            bar.setFormat(_BUSY_TEXT.get(phase, phase))

    def _reset_progress(self, text: str) -> None:
        self.progress_bar.setRange(0, _BAR_STEPS)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat(text)

    @QtCore.Slot(dict)
    def _on_finished(self, summary: dict) -> None:
        size = f"{summary['file_count']} file(s), {summary['total_bytes'] / 1e9:.1f} GB"
        if summary["dry_run"]:
            self._set_status(f"Dry run - {size} would be packaged.")
        else:
            self._last_out_dir = summary["package_root"]
            self.open_button.setEnabled(True)
            issues = len(summary["problems"]) + len(summary["missing_on_source"])
            if issues:
                self._set_status(f"Done with {issues} warning(s) - {size}. See the log.", error=True)
            else:
                self._set_status(f"Done - {size}, every USD path verified. "
                                 "Run localize_textures.bat once on the new server.")
        self._set_running(False)

    @QtCore.Slot(str)
    def _on_failed(self, message: str) -> None:
        self._reset_progress("Failed")
        self._set_status(f"Failed: {message}", error=True)
        self._set_running(False)

    def _cleanup_thread(self) -> None:
        for obj in (self._worker, self._thread):
            if obj is not None:
                obj.deleteLater()
        self._worker = None
        self._thread = None

    def _set_running(self, running: bool) -> None:
        self.run_button.setEnabled(not running)
        self.dry_button.setEnabled(not running)
        if running:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.BusyCursor)
        else:
            QtWidgets.QApplication.restoreOverrideCursor()

    def _set_status(self, text: str, error: bool = False) -> None:
        self.status_label.setText(text)
        self.status_label.setStyleSheet("color: #e06c5a;" if error else "color: #9aa7b0;")

    def _open_output(self) -> None:
        if self._last_out_dir and os.path.isdir(self._last_out_dir) and sys.platform.startswith("win"):
            os.startfile(self._last_out_dir)  # noqa: S606 - opening a local dir

    # ── settings ──────────────────────────────────────────────────────────────

    def _restore_settings(self) -> None:
        s = self._settings
        self.out_edit.setText(s.value("relocate/out", "", str))
        mode = s.value("relocate/copy_mode", "auto", str)
        if mode in COPY_MODES:
            self.copy_combo.setCurrentText(mode)
        self.unsynced_check.setChecked(s.value("relocate/include_unsynced", False, bool))

    def _save_settings(self) -> None:
        s = self._settings
        s.setValue("relocate/project", self.project_combo.currentText())
        s.setValue("relocate/assets", self._selected_assets())
        s.setValue("relocate/out", self.out_edit.text())
        s.setValue("relocate/copy_mode", self.copy_combo.currentText())
        s.setValue("relocate/include_unsynced", self.unsynced_check.isChecked())

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        if self._thread is not None:
            # quit() cannot stop a running copy; destroying its QThread would crash.
            self._set_status("A package is still being built - wait for it to finish.", error=True)
            event.ignore()
            return
        self._save_settings()
        for thread in (getattr(self, "_data_thread", None), self._thread):
            if thread is not None and thread.isRunning():
                thread.quit()
                thread.wait(3000)
        super().closeEvent(event)
