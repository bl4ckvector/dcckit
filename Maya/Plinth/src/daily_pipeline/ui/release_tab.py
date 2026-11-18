"""
release_tab.py — the Template tab: give the model already in the scene a
daily from a released turntable template or baked camera.

Load one, check the shot through the camera, then Make Daily. The daily uses
the Daily tab's type, resolution, description and submit settings.
"""

from __future__ import annotations

from typing import List

from PySide2 import QtWidgets  # type: ignore

from ..tools import focus_guide, turntable
from ..tools import camera as cam
from ..tools import release as releaser

_MUTED = "color:#8a8a8a; font-size:10px;"


class ReleaseTab(QtWidgets.QWidget):
    """Pick a released template or camera, load it, make the daily."""

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self._window = window
        self._releases = {releaser.TEMPLATE: [], releaser.CAMERA: []}
        self._combos = {}

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        self.folder_label = QtWidgets.QLabel("")
        self.folder_label.setWordWrap(True)
        self.folder_label.setStyleSheet(_MUTED)
        layout.addWidget(self.folder_label)

        layout.addWidget(self._group(
            releaser.TEMPLATE, "Turntable Template", "Load Template",
            "The released rig -- camera, turn, poses, lens keys, ground -- around the model "
            "in this scene. Replaces any turntable already here."))
        layout.addWidget(self._group(
            releaser.CAMERA, "Baked Camera", "Load Camera",
            "The released USD camera, baked per frame. Shoots its own frame range."))

        daily = QtWidgets.QGroupBox("Daily")
        daily_layout = QtWidgets.QVBoxLayout(daily)
        note = QtWidgets.QLabel("Uses the Daily tab's type, resolution, description and "
                                "submit settings.")
        note.setWordWrap(True)
        note.setStyleSheet(_MUTED)
        daily_layout.addWidget(note)
        make = QtWidgets.QPushButton("Make Daily")
        make.setMinimumHeight(32)
        make.clicked.connect(window.make_daily)
        daily_layout.addWidget(make)
        layout.addWidget(daily)

        refresh = QtWidgets.QPushButton("Refresh Releases")
        refresh.clicked.connect(self.refresh)
        layout.addWidget(refresh)
        layout.addStretch(1)
        self.refresh()

    def _group(self, kind: str, title: str, action: str, hint: str) -> QtWidgets.QGroupBox:
        group = QtWidgets.QGroupBox(title)
        layout = QtWidgets.QVBoxLayout(group)
        combo = QtWidgets.QComboBox()
        self._combos[kind] = combo
        load = QtWidgets.QPushButton(action)
        load.clicked.connect(lambda: self._load(kind))
        row = QtWidgets.QHBoxLayout()
        row.addWidget(combo, 1)
        row.addWidget(load)
        layout.addLayout(row)
        label = QtWidgets.QLabel(hint)
        label.setWordWrap(True)
        label.setStyleSheet(_MUTED)
        layout.addWidget(label)
        return group

    def refresh(self):
        job = self._window.job
        folder = releaser.target_root(job)
        self.folder_label.setText(f"Releases in {folder}" if folder
                                  else "Loading releases needs an asset job launched from METAL.")
        for kind, combo in self._combos.items():
            found: List[releaser.Released] = releaser.list_released(job, kind)
            self._releases[kind] = found
            combo.clear()
            combo.addItems([item.label() for item in found] or ["(none released)"])
            combo.setEnabled(bool(found))

    def _picked(self, kind: str):
        found = self._releases[kind]
        index = self._combos[kind].currentIndex()
        return found[index] if 0 <= index < len(found) else None

    def _load(self, kind: str):
        item = self._picked(kind)
        if item is None:
            return self._window.warn("Nothing released yet for this asset.")
        if kind == releaser.TEMPLATE and turntable.exists() and not self._confirm_replace():
            return
        if focus_guide.guide_camera() == cam.shape(turntable.CAMERA):
            focus_guide.remove()  # its camera is about to be replaced
        try:
            with self._window.undo_chunk():
                camera = (releaser.load_template(item) if kind == releaser.TEMPLATE
                          else releaser.load_camera(item))
        except (ValueError, RuntimeError, OSError, ImportError) as exc:
            return self._window.error(f"Could not load {item.version}:\n{exc}")
        self._window.use_loaded_release(camera, item)

    def _confirm_replace(self) -> bool:
        reply = QtWidgets.QMessageBox.question(
            self, "Load Template",
            f"Replace the turntable in this scene ({turntable.ROOT}) with the released one?",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
        return reply == QtWidgets.QMessageBox.Yes
