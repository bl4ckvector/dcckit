"""
recipe_tab.py — the Recipe tab: shoot daily frames in several viewport modes.

The artist ticks and orders the modes (wireframe, wireframe on shaded, smooth
shaded, textured, lit) and picks the frames the recipe applies to. On Make
Daily each of those frames is shot once per mode, in order, Frames per mode
movie frames each. The recipe is kept between sessions in a Maya optionVar.
"""

from __future__ import annotations

from typing import Optional

from PySide2 import QtCore, QtWidgets  # type: ignore

from ..core import recipe as _recipe
from .widgets import int_spin as _int_spin

OPTION_VAR = "plinthRecipe"
_MUTED = "color:#8a8a8a; font-size:10px;"
_MODE_ROLE = QtCore.Qt.UserRole


def load_saved() -> _recipe.Recipe:
    import maya.cmds as cmds

    if not cmds.optionVar(exists=OPTION_VAR):
        return _recipe.Recipe()
    return _recipe.Recipe.from_json(cmds.optionVar(q=OPTION_VAR))


def save(recipe: _recipe.Recipe) -> None:
    import maya.cmds as cmds

    cmds.optionVar(stringValue=(OPTION_VAR, recipe.to_json()))


class RecipeTab(QtWidgets.QWidget):
    """Viewport modes, their order, and the frames they apply to."""

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self._window = window
        saved = load_saved()

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        self.enable_check = QtWidgets.QCheckBox("Shoot the daily with this recipe")
        self.enable_check.setChecked(saved.enabled)
        layout.addWidget(self.enable_check)
        layout.addWidget(self._modes_group(saved))
        layout.addWidget(self._frames_group(saved))

        self.preview = QtWidgets.QLabel("")
        self.preview.setWordWrap(True)
        self.preview.setStyleSheet(_MUTED)
        layout.addWidget(self.preview)
        layout.addStretch(1)

        self.enable_check.toggled.connect(self._changed)
        self.mode_list.itemChanged.connect(self._changed)
        self.mode_list.model().rowsMoved.connect(self._changed)
        self.hold_spin.valueChanged.connect(self._changed)
        for radio in self._apply.values():
            radio.toggled.connect(self._changed)
        self.frames_edit.editingFinished.connect(self._changed)
        # the preview reads the Daily tab, built after this one: the window refreshes it

    # ---- layout -----------------------------------------------------------------

    def _modes_group(self, saved: _recipe.Recipe) -> QtWidgets.QGroupBox:
        group = QtWidgets.QGroupBox("Viewport Modes (in order)")
        layout = QtWidgets.QVBoxLayout(group)
        self.mode_list = QtWidgets.QListWidget()
        self.mode_list.setDragDropMode(QtWidgets.QAbstractItemView.InternalMove)
        self.mode_list.setToolTip("Tick the modes to shoot; drag, or use Up / Down, to order them.")
        # a mode added to Plinth after the recipe was saved goes at the end, unticked
        order = list(saved.modes) + [m for m in _recipe.MODES if m not in saved.modes]
        for mode in order:
            item = QtWidgets.QListWidgetItem(_recipe.label(mode))
            item.setData(_MODE_ROLE, mode)
            item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
            ticked = mode in saved.modes and mode not in saved.off
            item.setCheckState(QtCore.Qt.Checked if ticked else QtCore.Qt.Unchecked)
            self.mode_list.addItem(item)
        self.mode_list.setFixedHeight(self.mode_list.sizeHintForRow(0) * len(order) + 8)
        up = QtWidgets.QPushButton("Up")
        up.clicked.connect(lambda: self._move(-1))
        down = QtWidgets.QPushButton("Down")
        down.clicked.connect(lambda: self._move(1))
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.mode_list, 1)
        buttons = QtWidgets.QVBoxLayout()
        buttons.addWidget(up)
        buttons.addWidget(down)
        buttons.addStretch(1)
        row.addLayout(buttons)
        layout.addLayout(row)

        form = QtWidgets.QFormLayout()
        self.hold_spin = _int_spin(1, 1000, saved.hold)
        self.hold_spin.setToolTip("Movie frames each mode holds for, on every recipe frame.")
        form.addRow("Frames per mode", self.hold_spin)
        layout.addLayout(form)
        hint = QtWidgets.QLabel("Lit uses the scene's lights, with shadows. Frames outside "
                                "the recipe are shot Textured, the usual daily look.")
        hint.setWordWrap(True)
        hint.setStyleSheet(_MUTED)
        layout.addWidget(hint)
        return group

    def _frames_group(self, saved: _recipe.Recipe) -> QtWidgets.QGroupBox:
        group = QtWidgets.QGroupBox("Apply To")
        form = QtWidgets.QFormLayout(group)
        self._apply = {
            _recipe.APPLY_ALL: QtWidgets.QRadioButton("Every daily frame"),
            _recipe.APPLY_POSES: QtWidgets.QRadioButton("Pose frames"),
            _recipe.APPLY_FRAMES: QtWidgets.QRadioButton("These frames"),
        }
        self._apply[_recipe.APPLY_POSES].setToolTip(
            "The frame each pose is keyed on (Rig tab). Its hold frames stay Textured.")
        self._apply[saved.apply_to].setChecked(True)
        row = QtWidgets.QHBoxLayout()
        for radio in self._apply.values():
            row.addWidget(radio)
        form.addRow(row)
        self.frames_edit = QtWidgets.QLineEdit(saved.frames)
        self.frames_edit.setPlaceholderText("1001, 1025, 1049")
        self.frames_edit.setEnabled(saved.apply_to == _recipe.APPLY_FRAMES)
        self._apply[_recipe.APPLY_FRAMES].toggled.connect(self.frames_edit.setEnabled)
        form.addRow("Frames", self.frames_edit)
        return group

    # ---- state ------------------------------------------------------------------

    def _move(self, step: int):
        row = self.mode_list.currentRow()
        target = row + step
        if row < 0 or not 0 <= target < self.mode_list.count():
            return
        item = self.mode_list.takeItem(row)
        self.mode_list.insertItem(target, item)
        self.mode_list.setCurrentRow(target)
        self._changed()

    def recipe(self) -> _recipe.Recipe:
        items = [self.mode_list.item(i) for i in range(self.mode_list.count())]
        apply_to = next(key for key, radio in self._apply.items() if radio.isChecked())
        return _recipe.Recipe(
            enabled=self.enable_check.isChecked(),
            modes=tuple(item.data(_MODE_ROLE) for item in items),
            hold=self.hold_spin.value(), apply_to=apply_to,
            frames=self.frames_edit.text().strip(),
            off=tuple(item.data(_MODE_ROLE) for item in items
                      if item.checkState() != QtCore.Qt.Checked))

    def _changed(self, *_):
        recipe = self.recipe()
        save(recipe)
        if self.isVisible():
            self.refresh_preview(recipe)

    def refresh_preview(self, recipe: Optional[_recipe.Recipe] = None):
        """What Make Daily will shoot, or why it cannot."""
        from ..tools import daily_run

        recipe = recipe or self.recipe()
        if not recipe.enabled:
            self.preview.setText("Recipe off: every daily frame is shot once, Textured.")
            return
        try:
            frames = self._window.daily_frames()
            on = daily_run.recipe_frames(recipe)
            shots = _recipe.shot_list(frames, recipe.ticked, on, recipe.hold)
        except (ValueError, RuntimeError) as exc:
            self.preview.setText(f"Recipe: {exc}")
            return
        count = len(frames) if on is None else len(on)
        self.preview.setText(f"{_recipe.summary(recipe.ticked, count)}.\n"
                             f"{len(frames)} daily frames become {len(shots)} movie frames.")
