"""
widget.py
---------
``AssetPackagerWidget`` — the embeddable UI for the Asset Delivery Packager.

A single self-contained ``QWidget`` so it can be shown on its own (the standalone
launcher wraps it in a window) or dropped into a tab/dock inside METAL.

Project and asset are chosen from drop-downs populated from the canonical METAL
pipeline cache (``Q:/METAL/data/project_data.db``) — selecting a project loads
its assets. The DB reads and the packaging run both happen on worker threads, so
neither an SMB open nor a multi-GB copy ever blocks the UI. User inputs are
remembered between sessions via ``QSettings``.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .qt import QtCore, QtGui, QtWidgets
from .data_service import DataService
from .worker import PackagerWorker

DEFAULT_PROJECTS_ROOT = r"Q:\METAL\projects"
COPY_MODES = ("auto", "hardlink", "copy")

# config/icons/asset_packager.png  (src/ui/widget.py -> tool root is parents[2])
ICON_PATH = Path(__file__).resolve().parents[2] / "config" / "icons" / "asset_packager.png"


def app_icon() -> QtGui.QIcon:
    """The tool's window/taskbar icon (empty QIcon if the file is missing)."""
    return QtGui.QIcon(str(ICON_PATH)) if ICON_PATH.exists() else QtGui.QIcon()


class AssetPackagerWidget(QtWidgets.QWidget):
    """Form + live log for building a vendor delivery package."""

    def __init__(self, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self._thread: QtCore.QThread | None = None
        self._worker: PackagerWorker | None = None
        self._last_out_dir: str | None = None
        self._settings = QtCore.QSettings("ZebuFX", "AssetPackager")

        # Pending selections to restore once the async lists arrive.
        self._pending_project: str = self._settings.value("project", "", str)
        self._pending_asset: str = self._settings.value("asset", "", str)

        self.setWindowIcon(app_icon())
        self._build_ui()
        self._wire()
        self._restore_settings()
        self._start_data_service()

    # ── construction ──────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        root.addWidget(self._build_source_group())
        root.addWidget(self._build_output_group())
        root.addLayout(self._build_action_row())
        root.addWidget(self._build_log(), stretch=1)

        self.status_label = QtWidgets.QLabel("Ready.")
        self.status_label.setObjectName("statusLabel")
        root.addWidget(self.status_label)

    def _build_source_group(self) -> QtWidgets.QGroupBox:
        box = QtWidgets.QGroupBox("Source")
        form = QtWidgets.QFormLayout(box)
        form.setLabelAlignment(QtCore.Qt.AlignRight)

        self.project_combo = QtWidgets.QComboBox()
        self.project_combo.setMinimumWidth(260)
        self.project_combo.addItem("Loading projects ...", None)
        self.project_combo.setEnabled(False)
        form.addRow("Project", self.project_combo)

        # Strict (non-editable) list: only ever holds the selected project's
        # assets. Keyboard type-to-select still works for long lists.
        self.asset_combo = QtWidgets.QComboBox()
        self.asset_combo.setMinimumWidth(260)
        self.asset_combo.setEnabled(False)
        form.addRow("Asset", self.asset_combo)

        self.unsynced_check = QtWidgets.QCheckBox("Show unsynced (disk-only) assets")
        self.unsynced_check.setToolTip(
            "Includes assets that only exist as a folder on disk, with no "
            "matching ShotGrid entity — shown in italics, no status/type."
        )
        form.addRow("", self.unsynced_check)

        self.variant_edit = QtWidgets.QLineEdit("AvA")
        form.addRow("Variant", self.variant_edit)
        return box

    def _build_output_group(self) -> QtWidgets.QGroupBox:
        box = QtWidgets.QGroupBox("Output")
        form = QtWidgets.QFormLayout(box)
        form.setLabelAlignment(QtCore.Qt.AlignRight)

        self.out_edit = QtWidgets.QLineEdit()
        self.out_edit.setPlaceholderText(r"Delivery root — an {asset}_{variant}\ folder is created here")
        form.addRow("Output root", self._with_browse(self.out_edit, self._browse_out))

        self.radio_relative = QtWidgets.QRadioButton("Relative (portable)")
        self.radio_absolute = QtWidgets.QRadioButton("Absolute (baked)")
        self.radio_relative.setChecked(True)
        path_row = QtWidgets.QHBoxLayout()
        path_row.addWidget(self.radio_relative)
        path_row.addWidget(self.radio_absolute)
        path_row.addStretch(1)
        form.addRow("Texture paths", path_row)

        self.copy_combo = QtWidgets.QComboBox()
        self.copy_combo.addItems(COPY_MODES)
        self.copy_combo.setCurrentText("hardlink")
        self.copy_combo.setToolTip(
            "auto: hardlink on same volume (instant), else copy\n"
            "hardlink: require hardlinks (same drive only)\n"
            "copy: always byte-copy"
        )
        form.addRow("Transfer mode", self.copy_combo)

        self.zip_check = QtWidgets.QCheckBox("Also produce a single .zip for portal upload")
        form.addRow("", self.zip_check)
        return box

    def _build_action_row(self) -> QtWidgets.QHBoxLayout:
        row = QtWidgets.QHBoxLayout()
        self.run_button = QtWidgets.QPushButton("Build Package")
        self.run_button.setObjectName("runButton")
        self.open_button = QtWidgets.QPushButton("Open Output Folder")
        self.open_button.setEnabled(False)
        row.addWidget(self.run_button)
        row.addWidget(self.open_button)
        row.addStretch(1)
        return row

    def _build_log(self) -> QtWidgets.QPlainTextEdit:
        self.log_view = QtWidgets.QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(5000)
        return self.log_view

    @staticmethod
    def _with_browse(edit: QtWidgets.QLineEdit, slot) -> QtWidgets.QWidget:
        container = QtWidgets.QWidget()
        lay = QtWidgets.QHBoxLayout(container)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(edit, stretch=1)
        btn = QtWidgets.QPushButton("...")
        btn.setFixedWidth(32)
        btn.clicked.connect(slot)
        lay.addWidget(btn)
        return container

    def _wire(self) -> None:
        self.project_combo.currentIndexChanged.connect(self._on_project_changed)
        self.unsynced_check.toggled.connect(self._on_include_unsynced_toggled)
        self.run_button.clicked.connect(self._on_run)
        self.open_button.clicked.connect(self._open_output)

    # ── pipeline-data service ─────────────────────────────────────────────────

    def _start_data_service(self) -> None:
        self._data_thread = QtCore.QThread(self)
        self._data_service = DataService()
        self._data_service.moveToThread(self._data_thread)
        self._data_service.projects_ready.connect(self._on_projects_ready)
        self._data_service.assets_ready.connect(self._on_assets_ready)
        self._data_service.error.connect(self._on_data_error)
        self._data_thread.start()
        self._data_service.request_projects.emit()

    @QtCore.Slot(list)
    def _on_projects_ready(self, projects: list) -> None:
        self.project_combo.blockSignals(True)
        self.project_combo.clear()
        if not projects:
            self.project_combo.addItem("(pipeline DB unavailable)", None)
            self.project_combo.setEnabled(False)
            self.project_combo.blockSignals(False)
            self._set_status(
                f"Pipeline DB unavailable at {self._data_service.db_path}.",
                error=True,
            )
            return
        for p in projects:
            self.project_combo.addItem(p["name"], p["id"])
        self.project_combo.setEnabled(True)
        self.project_combo.blockSignals(False)

        idx = self.project_combo.findText(self._pending_project) if self._pending_project else -1
        self.project_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self._on_project_changed()  # ensure assets load even if index was already 0

    @QtCore.Slot()
    def _on_project_changed(self) -> None:
        project_id = self.project_combo.currentData()
        if project_id is None:
            return
        self.asset_combo.clear()
        self.asset_combo.setEnabled(False)
        self._set_status(f"Loading assets for {self.project_combo.currentText()} ...")
        self._data_service.request_assets.emit(int(project_id), self.unsynced_check.isChecked())

    @QtCore.Slot(bool)
    def _on_include_unsynced_toggled(self, _checked: bool) -> None:
        # Preserve the current selection (one-shot restore in _on_assets_ready)
        # across the re-request, so toggling doesn't silently reset it.
        self._pending_asset = self.asset_combo.currentText().strip()
        self._on_project_changed()

    @QtCore.Slot(int, list)
    def _on_assets_ready(self, project_id: int, assets: list) -> None:
        if project_id != (self.project_combo.currentData() or -1):
            return  # a newer selection superseded this response
        self.asset_combo.blockSignals(True)
        self.asset_combo.clear()
        for a in assets:
            self.asset_combo.addItem(a["name"])
            row = self.asset_combo.count() - 1
            tip = " / ".join(x for x in (a.get("asset_type"), a.get("status")) if x)
            if tip:
                self.asset_combo.setItemData(row, tip, QtCore.Qt.ToolTipRole)
            else:
                # Disk-only asset: no matching ShotGrid entity, so no type/status.
                self.asset_combo.setItemData(
                    row, "Unsynced — no matching ShotGrid entity", QtCore.Qt.ToolTipRole
                )
                italic = QtGui.QFont(self.asset_combo.font())
                italic.setItalic(True)
                self.asset_combo.setItemData(row, italic, QtCore.Qt.FontRole)
        self.asset_combo.setEnabled(bool(assets))
        self.asset_combo.blockSignals(False)

        if self._pending_asset:
            i = self.asset_combo.findText(self._pending_asset)
            if i >= 0:
                self.asset_combo.setCurrentIndex(i)
            self._pending_asset = ""  # one-shot restore
        elif assets:
            self.asset_combo.setCurrentIndex(0)
        self._set_status(f"{len(assets)} asset(s) in {self.project_combo.currentText()}.")

    @QtCore.Slot(str)
    def _on_data_error(self, message: str) -> None:
        self._set_status(message, error=True)

    # ── browse dialogs ────────────────────────────────────────────────────────

    def _browse_out(self) -> None:
        start = self.out_edit.text() or os.path.expanduser("~")
        path = QtWidgets.QFileDialog.getExistingDirectory(self, "Select output root", start)
        if path:
            self.out_edit.setText(path)

    # ── parameter collection / validation ─────────────────────────────────────

    def _collect_params(self) -> dict:
        return {
            "project": self.project_combo.currentText().strip(),
            "projects_root": DEFAULT_PROJECTS_ROOT,
            "master": "",
            "asset": self.asset_combo.currentText().strip(),
            "variant": self.variant_edit.text().strip() or "AvA",
            "out": self.out_edit.text().strip(),
            "relative": self.radio_relative.isChecked(),
            "copy_mode": self.copy_combo.currentText(),
            "make_zip": self.zip_check.isChecked(),
        }

    def _validate(self, p: dict) -> str | None:
        if self.project_combo.currentData() is None:
            return "Select a Project (pipeline DB unavailable)."
        if not p["asset"]:
            return "Select an asset."
        if not p["out"]:
            return "Output root is required."
        return None

    # ── run lifecycle ─────────────────────────────────────────────────────────

    def _on_run(self) -> None:
        if self._thread is not None:
            return  # already running
        params = self._collect_params()
        err = self._validate(params)
        if err:
            self._set_status(err, error=True)
            return

        self._save_settings()
        self.log_view.clear()
        self._set_running(True)
        self.open_button.setEnabled(False)
        self._set_status("Building package ...")

        self._thread = QtCore.QThread(self)
        self._worker = PackagerWorker(params)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.log.connect(self._append_log)
        self._worker.finished.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._thread.quit)
        self._worker.failed.connect(self._thread.quit)
        self._thread.finished.connect(self._cleanup_thread)
        self._thread.start()

    @QtCore.Slot(str)
    def _append_log(self, line: str) -> None:
        self.log_view.appendPlainText(line)

    @QtCore.Slot(dict)
    def _on_finished(self, summary: dict) -> None:
        self._last_out_dir = os.path.dirname(summary.get("delivery_usd", "")) or None
        self.open_button.setEnabled(bool(self._last_out_dir))
        missing = summary.get("missing_at_build") or []
        unresolved = summary.get("unresolved_after_build") or []
        if missing or unresolved:
            self._set_status(
                f"Done with warnings — {len(missing)} missing, "
                f"{len(unresolved)} unresolved. See log / DELIVERY_README.txt.",
                error=True,
            )
        else:
            self._set_status(
                f"Done — {summary.get('tiles_copied', 0)} tiles via "
                f"{summary.get('transfer_method', '?')}. All textures verified."
            )
        self._set_running(False)

    @QtCore.Slot(str)
    def _on_failed(self, message: str) -> None:
        self._set_status(f"Failed: {message}", error=True)
        self._set_running(False)

    def _cleanup_thread(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
        if self._thread is not None:
            self._thread.deleteLater()
        self._worker = None
        self._thread = None

    def _set_running(self, running: bool) -> None:
        self.run_button.setEnabled(not running)
        self.run_button.setText("Building ..." if running else "Build Package")
        if running:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.BusyCursor)
        else:
            QtWidgets.QApplication.restoreOverrideCursor()

    def _set_status(self, text: str, error: bool = False) -> None:
        self.status_label.setText(text)
        self.status_label.setStyleSheet("color: #e06c5a;" if error else "color: #9aa7b0;")

    # ── output folder ─────────────────────────────────────────────────────────

    def _open_output(self) -> None:
        if not self._last_out_dir or not os.path.isdir(self._last_out_dir):
            return
        if sys.platform.startswith("win"):
            os.startfile(self._last_out_dir)  # noqa: S606 - opening a local dir
        elif sys.platform == "darwin":
            subprocess.Popen(["open", self._last_out_dir])
        else:
            subprocess.Popen(["xdg-open", self._last_out_dir])

    # ── settings persistence ──────────────────────────────────────────────────

    def _restore_settings(self) -> None:
        s = self._settings
        self.variant_edit.setText(s.value("variant", "AvA", str))
        self.out_edit.setText(s.value("out", "", str))
        mode = s.value("copy_mode", "hardlink", str)
        if mode in COPY_MODES:
            self.copy_combo.setCurrentText(mode)
        self.unsynced_check.setChecked(s.value("include_unsynced", False, bool))

    def _save_settings(self) -> None:
        s = self._settings
        s.setValue("project", self.project_combo.currentText())
        s.setValue("asset", self.asset_combo.currentText())
        s.setValue("variant", self.variant_edit.text())
        s.setValue("out", self.out_edit.text())
        s.setValue("copy_mode", self.copy_combo.currentText())
        s.setValue("include_unsynced", self.unsynced_check.isChecked())

    # ── teardown ──────────────────────────────────────────────────────────────

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        self._save_settings()
        for thread in (getattr(self, "_data_thread", None), self._thread):
            if thread is not None and thread.isRunning():
                thread.quit()
                thread.wait(3000)
        super().closeEvent(event)
