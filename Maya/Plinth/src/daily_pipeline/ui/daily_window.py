"""
daily_window.py — Plinth main window (PySide2, runs inside Maya).

QubeX look (common_utils PANEL_STYLESHEET + PaintedBanner). The camera row sits
above five tabs in the artist's order of work: Rig (a turntable or pose camera,
and the poses keyed on it), Lens & Focus, Recipe (viewport modes per frame),
Daily, and Template (a released template or camera on the model in the scene).
The scene is read, never cached: the lens fields follow the camera on a light
timer, so scrubbing or keying elsewhere shows here.
"""

from __future__ import annotations

import os
from typing import List, Optional

from PySide2 import QtCore, QtGui, QtWidgets  # type: ignore

from common_utils.themes import PANEL_ERROR, PANEL_INFO, PANEL_STYLESHEET, PANEL_SUCCESS
from common_utils.ui_banner import PaintedBanner

from ..core import frames as _frames
from ..core import guide, naming
from ..core import recipe as _recipe
from ..tools import camera as cam
from ..tools import daily_run, focus_guide, focus_keys, poses, submit, turntable
from ..tools import release as releaser
from ..version import __version__
from .recipe_tab import RecipeTab
from .release_tab import ReleaseTab
from .widgets import FIELD_WIDTH as _FIELD_WIDTH
from .widgets import UndoChunk as _UndoChunk
from .widgets import int_spin as _int_spin
from .widgets import maya_main_window as _maya_main_window
from .widgets import selection as _selection
from .widgets import spin as _spin

WINDOW_OBJECT_NAME = "plinthWindow"
WINDOW_TITLE = f"Plinth - Asset Dailies  v{__version__}"
LOG_PREFIX = "[Plinth]"

_MUTED = "color:#8a8a8a; font-size:10px;"
_READOUT = f"font-size:12px; font-weight:bold; color:{PANEL_INFO};"
# QubeX's sheet has no rules for these; same palette, so they match it
_PLINTH_STYLE = """
QDoubleSpinBox              { background:#3a3a3a; border:1px solid #555; border-radius:4px;
                               padding:3px 8px; color:#e0e0e0; }
QPlainTextEdit              { background:#3a3a3a; border:1px solid #555; border-radius:4px;
                               color:#e0e0e0; }
QComboBox::down-arrow       { image:url(:/arrowDown.png); width:10px; height:10px; }
QCheckBox::indicator           { width:14px; height:14px; }
QCheckBox::indicator:unchecked { background:#3a3a3a; border:1px solid #555; border-radius:3px; }
QCheckBox::indicator:checked   { background:#4a90d9; border:1px solid #4a90d9; border-radius:3px; }
QTabWidget::pane            { border:1px solid #404040; border-radius:5px; top:-1px; }
QTabBar::tab                { background:#353535; color:#b0b0b0; padding:6px 12px;
                               border:1px solid #404040; border-bottom:none;
                               border-top-left-radius:4px; border-top-right-radius:4px;
                               margin-right:2px; }
QTabBar::tab:selected       { background:#2d2d2d; color:#e0e0e0; border-top:2px solid #4a90d9; }
QTabBar::tab:hover          { background:#424242; }
"""
# the banner's own blues, so the info button reads as part of it
_GUIDE_BUTTON_STYLE = """
QToolButton       { color:#e8f4ff; background:rgba(255,255,255,0.08); border:1px solid #8ab4d4;
                    border-radius:10px; font-weight:bold; font-family:Georgia, serif;
                    font-size:12px; font-style:italic; padding:0px; }
QToolButton:hover { background:#4a90d9; border-color:#e8f4ff; }
QToolButton:pressed { background:#2a4a7a; }
"""
_SYNC_MS = 250
_RESOLUTIONS = ["1920x1080", "1280x720"]

_KEY_EVERY_N = "Every N frames"
_KEY_EVERY_FRAME = "Every daily frame"
_KEY_CONTROLLER = "Rig keys (turn + poses)"

_RIG_TURNTABLE = "Turntable"
_RIG_POSES = "Pose camera"


class DailyWindow(QtWidgets.QWidget):
    """Lens, focus plane, turntable, focus keys, releases and the daily in one place."""

    def __init__(self, parent=None):
        super().__init__(parent or _maya_main_window())
        self.setObjectName(WINDOW_OBJECT_NAME)
        self.setWindowTitle(WINDOW_TITLE)
        self.setWindowFlags(QtCore.Qt.Window | QtCore.Qt.WindowMinimizeButtonHint
                            | QtCore.Qt.WindowMaximizeButtonHint | QtCore.Qt.WindowCloseButtonHint)
        self.setStyleSheet(PANEL_STYLESHEET + _PLINTH_STYLE)
        self.setMinimumSize(440, 520)
        self.resize(470, 640)

        self._targets: List[str] = []
        self._controller = ""
        self._job = submit.job()
        self._progress = None

        if turntable.adopt_legacy():  # a scene saved before Plinth was renamed
            focus_guide.remove()
        self._build()
        self._refresh_cameras()
        self._refresh_poses()
        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._sync_lens)
        self._timer.start(_SYNC_MS)

    # ---- layout ---------------------------------------------------------------

    def _build(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 8)
        root.setSpacing(6)
        department = getattr(self._job, "department", "") or ""
        banner = PaintedBanner(
            "Plinth", "ZebuFX | Asset Dailies" + (f" | {department.title()}" if department else ""))
        self._add_guide_button(banner)
        root.addWidget(banner)

        header = QtWidgets.QWidget()
        header_layout = QtWidgets.QVBoxLayout(header)
        header_layout.setContentsMargins(8, 0, 8, 0)
        header_layout.addLayout(self._camera_row())
        root.addWidget(header)

        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(self._page(self._turntable_group(), self._poses_group()), "Rig")
        self.tabs.addTab(self._page(self._lens_group(), self._focus_keys_group()), "Lens && Focus")
        self.recipe_tab = RecipeTab(self)
        self.tabs.addTab(self._page(self.recipe_tab), "Recipe")
        self.tabs.addTab(self._page(self._daily_group()), "Daily")
        self.release_tab = ReleaseTab(self)
        self.tabs.addTab(self._page(self.release_tab), "Template")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        tabs_box = QtWidgets.QHBoxLayout()
        tabs_box.setContentsMargins(8, 0, 8, 0)
        tabs_box.addWidget(self.tabs)
        root.addLayout(tabs_box, 1)

        self.status_label = QtWidgets.QLabel("")
        self.status_label.setAlignment(QtCore.Qt.AlignCenter)
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.HLine)
        sep.setStyleSheet("color:#404040;")
        root.addWidget(sep)
        bottom = QtWidgets.QHBoxLayout()
        bottom.setContentsMargins(8, 0, 8, 0)
        close = QtWidgets.QPushButton("Close")
        close.clicked.connect(self.close)
        bottom.addWidget(close)
        root.addLayout(bottom)
        self._status(submit.context_label(self._job), "info")

    def _add_guide_button(self, banner: QtWidgets.QWidget):
        """A round 'i' in the banner's top-right corner, above the subtitle."""
        button = QtWidgets.QToolButton(banner)
        button.setText("i")
        button.setToolTip("Open the Plinth user guide")
        button.setCursor(QtCore.Qt.PointingHandCursor)
        button.setFixedSize(20, 20)
        button.setStyleSheet(_GUIDE_BUTTON_STYLE)
        button.clicked.connect(self._open_guide)
        layout = QtWidgets.QHBoxLayout(banner)
        layout.setContentsMargins(0, 6, 12, 0)
        layout.addStretch(1)
        layout.addWidget(button, 0, QtCore.Qt.AlignTop)

    def _open_guide(self):
        path = guide.path()
        if not path.is_file():
            return self._warn(f"The Plinth user guide is missing:\n{path}")
        if not QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(path))):
            self._warn(f"Could not open the user guide in a browser:\n{path}")

    @staticmethod
    def _page(*widgets) -> QtWidgets.QScrollArea:
        """A tab page: its groups stacked at the top, scrolling if the window is short."""
        body = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(body)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        for widget in widgets:
            layout.addWidget(widget)
        layout.addStretch(1)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        return scroll

    def _camera_row(self) -> QtWidgets.QVBoxLayout:
        """Camera picker and live lens readout -- above the tabs, every tab uses them."""
        self.camera_combo = QtWidgets.QComboBox()
        self.camera_combo.currentIndexChanged.connect(self._on_camera_changed)
        active = QtWidgets.QPushButton("Active View")
        active.clicked.connect(self._use_active_view)
        refresh = QtWidgets.QPushButton("Refresh")
        refresh.clicked.connect(self._refresh_cameras)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Camera:"))
        row.addWidget(self.camera_combo, 1)
        row.addWidget(active)
        row.addWidget(refresh)
        self.readout = QtWidgets.QLabel("-")
        self.readout.setAlignment(QtCore.Qt.AlignCenter)
        self.readout.setStyleSheet(_READOUT)
        column = QtWidgets.QVBoxLayout()
        column.addLayout(row)
        column.addWidget(self.readout)
        return column

    def _lens_group(self):
        group = QtWidgets.QGroupBox("Lens")
        form = QtWidgets.QFormLayout(group)
        self.focal_spin = _spin(2.5, 3500.0, 50.0, 1, " mm")
        self.fstop_spin = _spin(0.5, 128.0, 8.0, 1, "", 0.5)
        self.focus_spin = _spin(0.01, 1e7, 100.0, 2, "", 1.0)
        self.focal_spin.valueChanged.connect(lambda v: self._set_lens(cam.FOCAL, v))
        self.fstop_spin.valueChanged.connect(lambda v: self._set_lens(cam.FSTOP, v))
        self.focus_spin.valueChanged.connect(lambda v: self._set_lens(cam.FOCUS, v))
        form.addRow("Focal Length", self.focal_spin)
        form.addRow("F-Stop", self.fstop_spin)
        form.addRow("Focus Distance", self.focus_spin)

        focus_selected = QtWidgets.QPushButton("Focus on Selected")
        focus_selected.clicked.connect(self._focus_on_selected)
        key_lens = QtWidgets.QPushButton("Key Lens")
        key_lens.setToolTip("Key focal length, f-stop and focus distance at the current frame.")
        key_lens.clicked.connect(self._key_lens)
        self.lens_controls_button = QtWidgets.QPushButton("Select Lens Controls")
        self.lens_controls_button.setToolTip(
            "Select Plinth_TT_GRP: its Focal Length, F Stop and Focus Distance\n"
            "drive the turntable camera -- key them in the channel box.")
        self.lens_controls_button.clicked.connect(self._select_lens_controls)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(key_lens)
        row.addWidget(self.lens_controls_button)
        form.addRow(row)
        self.guide_check = QtWidgets.QCheckBox("Show focus plane")
        self.guide_check.setToolTip("Pink plane at the focus distance. It follows the camera live "
                                    "and never appears in the daily.")
        self.guide_check.toggled.connect(self._toggle_guide)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(focus_selected, 1)
        row.addWidget(self.guide_check)
        form.addRow(row)
        return group

    def _turntable_group(self):
        group = QtWidgets.QGroupBox("Camera Rig")
        layout = QtWidgets.QVBoxLayout(group)
        self.tt_build_radio = QtWidgets.QRadioButton("Build around selection")
        self.tt_existing_radio = QtWidgets.QRadioButton("Existing controller")
        self.tt_build_radio.setChecked(True)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.tt_build_radio)
        row.addWidget(self.tt_existing_radio)
        layout.addLayout(row)

        self.tt_stack = QtWidgets.QStackedWidget()
        self.tt_stack.addWidget(self._tt_build_page())
        self.tt_stack.addWidget(self._tt_existing_page())
        self.tt_build_radio.toggled.connect(lambda on: self.tt_stack.setCurrentIndex(0 if on else 1))
        layout.addWidget(self.tt_stack)
        return group

    def _tt_build_page(self):
        import maya.cmds as cmds

        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        form.setContentsMargins(0, 0, 0, 0)
        self.rig_type = QtWidgets.QComboBox()
        self.rig_type.addItems([_RIG_TURNTABLE, _RIG_POSES])
        self.rig_type.setMinimumWidth(_FIELD_WIDTH)
        self.rig_type.setToolTip(
            "Turntable: the camera orbits the asset; poses can follow the turn.\n"
            "Pose camera: the same camera and lens rig, standing still -- key\n"
            "angles on it in Poses below.")
        form.addRow("Type", self.rig_type)
        self.tt_framing = QtWidgets.QComboBox()
        self.tt_framing.addItem("Front fit", turntable.FRAMING_FRONT)
        self.tt_framing.addItem("Axis fit", turntable.FRAMING_FIT)
        self.tt_framing.setMinimumWidth(_FIELD_WIDTH)
        self.tt_framing.setToolTip(
            "Both keep the selection in frame all the way round.\n"
            "Front fit: aimed at the selection's centre - frame one is a centred front shot.\n"
            "Axis fit: aimed at the turntable axis (grid origin) at the selection's mid height.")
        self.tt_count = _int_spin(2, 100000, 120)
        self.tt_count.setToolTip("Frames for one full 360 degree turn -- the daily shoots exactly\n"
                                 "these frames, and the timeline is set to them.")
        self.tt_start = _int_spin(-100000, 100000, int(cmds.playbackOptions(q=True, min=True)))
        self.tt_elevation = _spin(-89.0, 89.0, 0.0, 1, " deg")
        self.tt_margin = _spin(0.5, 3.0, 1.1, 2, "", 0.05)
        form.addRow("Framing", self.tt_framing)
        form.addRow("Frames per turn", self.tt_count)
        form.addRow("Start Frame", self.tt_start)
        form.addRow("Elevation", self.tt_elevation)
        form.addRow("Fit Margin", self.tt_margin)
        self.tt_ground = QtWidgets.QCheckBox("Ground disc")
        self.tt_ground.setToolTip("A disc under the asset, at the bottom of its bounding box. "
                                  "Toggle it any time after building.")
        self.tt_ground.toggled.connect(turntable.set_ground_visible)
        form.addRow("", self.tt_ground)

        build = QtWidgets.QPushButton("Build Turntable")
        build.clicked.connect(self._build_turntable)
        self.rig_type.currentTextChanged.connect(
            lambda text: (self.tt_count.setEnabled(text == _RIG_TURNTABLE),
                          build.setText(f"Build {text.title()}")))
        remove = QtWidgets.QPushButton("Remove")
        remove.clicked.connect(self._remove_turntable)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(build, 1)
        row.addWidget(remove)
        form.addRow(row)
        hint = QtWidgets.QLabel("Frames the selection's bounding box. A turntable turns about "
                                "the grid origin: the camera orbits, the asset is never moved "
                                "or keyed.")
        hint.setWordWrap(True)
        hint.setStyleSheet(_MUTED)
        form.addRow(hint)
        return page

    def _tt_existing_page(self):
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        form.setContentsMargins(0, 0, 0, 0)
        self.controller_edit = QtWidgets.QLineEdit()
        self.controller_edit.setReadOnly(True)
        self.controller_edit.setPlaceholderText("Select the turntable controller")
        pick = QtWidgets.QPushButton("Use Selected")
        pick.clicked.connect(self._pick_controller)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.controller_edit, 1)
        row.addWidget(pick)
        form.addRow("Controller", row)
        self.controller_info = QtWidgets.QLabel("")
        self.controller_info.setStyleSheet(_MUTED)
        form.addRow(self.controller_info)
        return page

    def _poses_group(self):
        group = QtWidgets.QGroupBox("Poses")
        form = QtWidgets.QFormLayout(group)
        self.pose_hold = _int_spin(1, 10000, turntable.DEFAULT_POSE_HOLD)
        self.pose_hold.setToolTip("Frames each pose holds in the daily. Stored on the rig.")
        self.pose_hold.valueChanged.connect(self._set_pose_hold)
        form.addRow("Hold (frames)", self.pose_hold)
        next_pose = QtWidgets.QPushButton("Next Pose")
        next_pose.setToolTip("Go to the frame after the turn and the last pose's hold,\n"
                             "and stretch the timeline to show the new pose.")
        next_pose.clicked.connect(self._next_pose)
        key_pose = QtWidgets.QPushButton("Key Pose")
        key_pose.setToolTip("Key the Plinth camera as framed now -- position, angle and lens --\n"
                            "at the current frame. It holds until the next pose.")
        key_pose.clicked.connect(self._key_pose)
        remove_pose = QtWidgets.QPushButton("Remove Pose")
        remove_pose.setToolTip("Delete the pose keyed at the current frame.")
        remove_pose.clicked.connect(self._remove_pose)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(next_pose)
        row.addWidget(key_pose)
        row.addWidget(remove_pose)
        form.addRow(row)
        self.poses_info = QtWidgets.QLabel("")
        self.poses_info.setWordWrap(True)
        self.poses_info.setStyleSheet(_MUTED)
        form.addRow(self.poses_info)
        hint = QtWidgets.QLabel("Next Pose, frame the angle through the Plinth camera with "
                                "Maya's camera tools and the lens, then Key Pose. Shoot "
                                "Plinth camera on the Daily tab to get the turn and every pose.")
        hint.setWordWrap(True)
        hint.setStyleSheet(_MUTED)
        form.addRow(hint)
        return group

    def _focus_keys_group(self):
        group = QtWidgets.QGroupBox("Focus Keys")
        form = QtWidgets.QFormLayout(group)
        self.target_edit = QtWidgets.QLineEdit()
        self.target_edit.setReadOnly(True)
        self.target_edit.setPlaceholderText("Select the head / teeth")
        pick = QtWidgets.QPushButton("Use Selected")
        pick.clicked.connect(self._pick_targets)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.target_edit, 1)
        row.addWidget(pick)
        form.addRow("Target", row)

        self.key_mode = QtWidgets.QComboBox()
        self.key_mode.addItems([_KEY_EVERY_N, _KEY_EVERY_FRAME, _KEY_CONTROLLER])
        self.key_step = _int_spin(1, 1000, 16)
        self.key_mode.currentTextChanged.connect(
            lambda text: self.key_step.setEnabled(text == _KEY_EVERY_N))
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.key_mode, 1)
        row.addWidget(QtWidgets.QLabel("N"))
        row.addWidget(self.key_step)
        form.addRow("Key At", row)

        key = QtWidgets.QPushButton("Key Focus on Target")
        key.clicked.connect(self._key_focus)
        form.addRow(key)
        hint = QtWidgets.QLabel("The target is re-measured at every key, so it stays sharp "
                                "while the creature or the camera moves.")
        hint.setWordWrap(True)
        hint.setStyleSheet(_MUTED)
        form.addRow(hint)
        return group

    def _daily_group(self):
        group = QtWidgets.QGroupBox("Daily")
        form = QtWidgets.QFormLayout(group)
        self.mode_tt = QtWidgets.QRadioButton("Plinth camera")
        self.mode_tt.setToolTip("The rig's whole range: the turn and every pose's hold\n"
                                "(or an existing controller's key range).")
        self.mode_frames = QtWidgets.QRadioButton("Custom frames")
        self.mode_tt.setChecked(True)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.mode_tt)
        row.addWidget(self.mode_frames)
        form.addRow("Shoot", row)

        self.frames_edit = QtWidgets.QLineEdit()
        self.frames_edit.setPlaceholderText("1001-1010, 1050, 1100-1200x10")
        self.frames_edit.setEnabled(False)
        self.mode_frames.toggled.connect(self.frames_edit.setEnabled)
        form.addRow("Frames", self.frames_edit)

        self.resolution_combo = QtWidgets.QComboBox()
        self.resolution_combo.addItems(_RESOLUTIONS)
        self.resolution_combo.setMinimumWidth(_FIELD_WIDTH)
        form.addRow("Resolution", self.resolution_combo)
        self.task_combo = QtWidgets.QComboBox()
        self.task_combo.addItems(submit.daily_tasks())
        self.task_combo.setMinimumWidth(_FIELD_WIDTH)
        form.addRow("Type", self.task_combo)
        self.for_combo = QtWidgets.QComboBox()
        self.for_combo.addItems(submit.daily_for())
        self.for_combo.setMinimumWidth(_FIELD_WIDTH)
        form.addRow("For", self.for_combo)
        self.description_edit = QtWidgets.QPlainTextEdit()
        self.description_edit.setPlaceholderText("What should review look at?")
        self.description_edit.setFixedHeight(60)
        form.addRow("Description", self.description_edit)

        can_submit = submit.available() and self._job is not None
        self.submit_check = QtWidgets.QCheckBox("Submit to dailies")
        self.submit_check.setChecked(can_submit)
        self.submit_check.setEnabled(can_submit)
        if not can_submit:
            self.submit_check.setToolTip("Launch Maya from METAL with a job to submit dailies.")
        self.rv_check = QtWidgets.QCheckBox("Open in RV")
        self.rv_check.setChecked(True)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.submit_check)
        row.addWidget(self.rv_check)
        form.addRow(row)

        daily_folder = releaser.target_root(self._job)
        self.release_camera_check = QtWidgets.QCheckBox("Release Camera")
        self.release_template_check = QtWidgets.QCheckBox("Release Template")
        for box, what in ((self.release_camera_check, "the baked USD camera to daily/camera"),
                          (self.release_template_check,
                           "the turntable scene, without the model, to daily/template/maya")):
            box.setEnabled(daily_folder is not None)
            box.setToolTip(f"On Make Daily, also release {what}\n({daily_folder})"
                           if daily_folder else "Releasing needs an asset job launched from METAL.")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.release_camera_check)
        row.addWidget(self.release_template_check)
        form.addRow(row)

        make = QtWidgets.QPushButton("Make Daily")
        make.setMinimumHeight(36)
        make.clicked.connect(self._make_daily)
        form.addRow(make)
        return group

    # ---- camera and lens -------------------------------------------------------

    def _camera(self) -> str:
        """The picked camera's long path -- short names can clash between hierarchies."""
        return self.camera_combo.currentData() or ""

    def _camera_shape(self) -> Optional[str]:
        try:
            return cam.shape(self._camera())
        except RuntimeError:  # renamed or deleted since the list was read
            return None

    def _refresh_cameras(self, select: str = ""):
        current = select or self._camera()
        self.camera_combo.blockSignals(True)
        self.camera_combo.clear()
        for path in cam.list_cameras():
            self.camera_combo.addItem(cam.short_name(path), path)
            self.camera_combo.setItemData(self.camera_combo.count() - 1, path, QtCore.Qt.ToolTipRole)
        index = self.camera_combo.findData(current)
        if index < 0 and current:  # a short name, e.g. the turntable camera just built
            index = self.camera_combo.findText(cam.short_name(current))
        if index < 0 and turntable.exists():
            index = self.camera_combo.findText(turntable.CAMERA)
        self.camera_combo.setCurrentIndex(max(index, 0))
        self.camera_combo.blockSignals(False)
        self._on_camera_changed()

    def _use_active_view(self):
        camera = cam.active_view_camera()
        if camera:
            self._refresh_cameras(select=camera)

    def _on_camera_changed(self, *_):
        self._sync_lens(force=True)
        shape = self._camera_shape()
        if self.guide_check.isChecked() and shape and focus_guide.guide_camera() != shape:
            focus_guide.build(shape)

    def _set_lens(self, attr: str, value: float):
        shape = self._camera_shape()
        if not shape:
            return
        try:
            cam.set_lens_value(shape, attr, value)
        except (ValueError, RuntimeError) as exc:
            self._status(str(exc), "error")
            self._sync_lens(force=True)

    def _sync_lens(self, force: bool = False):
        """Pull the lens from the scene. Skips a field the artist is typing in."""
        shape = self._camera_shape()
        if not shape or (not self.isVisible() and not force):
            return
        try:
            focal, fstop, focus = cam.lens_values(shape)
        except RuntimeError:  # camera deleted under us
            return
        for box, value in ((self.focal_spin, focal), (self.fstop_spin, fstop),
                           (self.focus_spin, focus)):
            if force or not box.hasFocus():
                box.blockSignals(True)
                box.setValue(value)
                box.blockSignals(False)
        unit = cam.linear_unit()
        keyed = "  (keyed)" if cam.is_keyed(shape, cam.FOCUS) else ""
        self.focus_spin.setSuffix(f" {unit}")
        self.readout.setText(f"{focal:g}mm   f/{fstop:g}   focus {focus:.1f} {unit}{keyed}")
        # checkboxes follow the scene: the artist may toggle things in Maya
        self._show_state(self.guide_check, focus_guide.exists())
        ground = turntable.ground_visible()
        if ground is not None:
            self._show_state(self.tt_ground, ground)

    @staticmethod
    def _show_state(box, on: bool):
        if box.isChecked() != on:
            box.blockSignals(True)
            box.setChecked(on)
            box.blockSignals(False)

    def _toggle_guide(self, on: bool):
        shape = self._camera_shape()
        try:
            if on and shape:
                focus_guide.build(shape)
            elif not on:
                focus_guide.remove()
        except RuntimeError as exc:
            self._error(f"Focus plane failed:\n{exc}")

    def _key_lens(self):
        shape = self._camera_shape()
        if not shape:
            return self._warn("Pick a camera first.")
        try:
            with _UndoChunk():
                cam.key_lens(shape)
        except (ValueError, RuntimeError) as exc:
            return self._warn(str(exc))
        self._sync_lens(force=True)
        self._status("Lens keyed at the current frame.")

    def _select_lens_controls(self):
        import maya.cmds as cmds

        if not turntable.exists():
            return self._warn("Build a turntable or pose camera first: its lens controls "
                              f"live on {turntable.ROOT}.")
        cmds.select(turntable.lens_controls(), replace=True)

    def _focus_on_selected(self):
        shape = self._camera_shape()
        selection = _selection()
        if not shape or not selection:
            return self._warn("Pick a camera and select what to focus on.")
        try:
            distance = focus_keys.focus_on(shape, selection)
        except (ValueError, RuntimeError) as exc:
            return self._warn(str(exc))
        self._sync_lens(force=True)
        self._status(f"Focus set to {distance:.2f}")

    # ---- turntable ---------------------------------------------------------------

    def _build_turntable(self):
        selection = _selection()
        if not selection:
            return self._warn("Select the asset to frame the turntable on.")
        framing = self.tt_framing.currentData()
        count = self.tt_count.value()  # the spin box keeps it a whole number >= 1
        orbit = self.rig_type.currentText() == _RIG_TURNTABLE
        shape = self._camera_shape()
        focal, fstop, _ = cam.lens_values(shape) if shape else (50.0, 8.0, 0.0)
        # a rebuild deletes the old turntable camera, which the guide may be wired to
        guide_on = focus_guide.exists()
        if guide_on:
            focus_guide.remove()
        try:
            with _UndoChunk():
                camera = turntable.build(selection, self.tt_start.value(), count,
                                         self.tt_elevation.value(), self.tt_margin.value(),
                                         focal, fstop, framing, self.tt_ground.isChecked(),
                                         orbit=orbit, pose_hold=self.pose_hold.value())
        except ValueError as exc:
            camera = None
            self._warn(str(exc))
        self._refresh_cameras(select=camera or "")
        if guide_on:
            focus_guide.build(self._camera_shape())
            self._sync_lens(force=True)
        if camera is None:
            return
        cam.look_through(camera)
        self.mode_tt.setChecked(True)
        self._refresh_poses()
        if orbit:
            self._status(f"Turntable built: {count} frames from {self.tt_start.value()}")
        else:
            self._status(f"Pose camera built at {self.tt_start.value()}. Frame the first "
                         "angle, then Key Pose.")


    def _remove_turntable(self):
        if focus_guide.guide_camera() == cam.shape(turntable.CAMERA):
            focus_guide.remove()
        turntable.remove()
        self._refresh_cameras()
        self._refresh_poses()

    def _pick_controller(self):
        selection = _selection()
        if not selection:
            return self._warn("Select the turntable controller.")
        self._controller = selection[0]
        self.controller_edit.setText(cam.short_name(self._controller))
        keys = turntable.controller_keys(self._controller)
        span = turntable.controller_range(self._controller)
        self.controller_info.setText(
            f"{len(keys)} keys, frames {span[0]}-{span[1]}" if span else "No animation keys found.")

    # ---- poses -----------------------------------------------------------------------

    def _refresh_poses(self):
        """Show the rig's poses and the frames a Plinth camera daily shoots."""
        span = poses.rig_span() if turntable.exists() else None
        if span is None:
            self.poses_info.setText("No Plinth camera in the scene.")
            return
        self.pose_hold.blockSignals(True)
        self.pose_hold.setValue(turntable.pose_hold())
        self.pose_hold.blockSignals(False)
        keys = poses.pose_keys()
        own = keys[1:] if poses.spin_span() else keys
        listed = _frames.compact_label(int(k) for k in own) if own else "none yet"
        self.poses_info.setText(f"Poses: {listed}\nDaily shoots {span[0]}-{span[1]}")

    def _set_pose_hold(self, hold: int):
        if turntable.set_pose_hold(hold):
            self._refresh_poses()

    def _pose_action(self, action, done: str):
        try:
            with _UndoChunk():
                frame = action()
        except (ValueError, RuntimeError) as exc:
            return self._warn(str(exc))
        self._sync_lens(force=True)
        self._refresh_poses()
        self._status(done.format(frame=frame))

    def _next_pose(self):
        self._pose_action(poses.go_to_next_pose,
                          "Frame {frame:g}: frame the angle through the Plinth camera, "
                          "then Key Pose.")

    def _key_pose(self):
        self._pose_action(poses.key_pose, "Pose keyed at frame {frame:g}.")

    def _remove_pose(self):
        self._pose_action(poses.remove_pose, "Pose at frame {frame:g} removed.")

    # ---- focus keys ----------------------------------------------------------------

    def _pick_targets(self):
        selection = _selection()
        if not selection:
            return self._warn("Select the head / teeth / object to keep in focus.")
        self._targets = selection
        self.target_edit.setText(", ".join(cam.short_name(n) for n in selection))

    def _key_frames(self) -> List[float]:
        mode = self.key_mode.currentText()
        if mode == _KEY_CONTROLLER:
            controller = self._tt_controller()
            keys = turntable.controller_keys(controller) if controller else poses.rig_keys()
            if not keys:
                raise ValueError("The rig has no keys.")
            return keys
        daily = self._daily_frames()
        if mode == _KEY_EVERY_FRAME:
            return daily
        return _frames.interval_frames(daily[0], daily[-1], self.key_step.value())

    def _key_focus(self):
        shape = self._camera_shape()
        if not shape:
            return self._warn("Pick a camera first.")
        try:
            frames = self._key_frames()
            with _UndoChunk():
                keyed, skipped = focus_keys.key_focus(shape, self._targets, frames)
        except (ValueError, RuntimeError) as exc:
            return self._warn(str(exc))
        message = f"Keyed focus at {len(keyed)} frames."
        if skipped:
            message += f"\nSkipped (target behind camera): {_frames.compact_label(int(f) for f in skipped)}"
        self._sync_lens(force=True)
        QtWidgets.QMessageBox.information(self, "Focus Keys", message)

    # ---- the daily -----------------------------------------------------------------

    def _tt_controller(self) -> str:
        return self._controller if self.tt_existing_radio.isChecked() else ""

    def _daily_frames(self) -> List[int]:
        if self.mode_frames.isChecked():
            return _frames.parse_frame_spec(self.frames_edit.text())
        return daily_run.turntable_frames(self._tt_controller())

    def daily_frames(self) -> List[int]:
        """The frames the Daily tab is set to shoot. Raises ValueError when it cannot say."""
        return self._daily_frames()

    def _on_tab_changed(self, index: int):
        if self.tabs.tabText(index) == "Recipe":
            self.recipe_tab.refresh_preview()

    def _make_daily(self):
        import maya.cmds as cmds

        shape = self._camera_shape()
        if not shape:
            return self._warn("Pick a camera first.")
        try:
            frames = self._daily_frames()
        except ValueError as exc:
            return self._warn(str(exc))
        # what the movie shoots: the daily frames, or the recipe's shots of them
        blast_frames, blast_modes, recipe_note = frames, None, ""
        recipe = self.recipe_tab.recipe()
        if recipe.enabled:
            try:
                blast_frames, blast_modes = daily_run.recipe_shots(recipe, frames)
                on = daily_run.recipe_frames(recipe)
            except ValueError as exc:
                return self._warn(f"Recipe: {exc}")
            recipe_note = _recipe.summary(recipe.ticked, len(frames) if on is None else len(on))

        submitting = self.submit_check.isChecked()
        scene = cmds.file(q=True, sceneName=True)
        if submitting and not self._confirm_context(scene):
            return

        pose_count = 0
        if self.mode_frames.isChecked():
            mode = naming.MODE_FRAMES
        elif self._tt_controller():
            mode = naming.MODE_TURNTABLE
        else:
            pose_count = poses.pose_count()
            mode = naming.rig_mode(poses.spin_span() is not None, pose_count)
        task = self.task_combo.currentText()
        scene_name = os.path.splitext(os.path.basename(scene))[0]
        output = naming.playblast_path(submit.playblast_folder(self._job, task, scene),
                                       scene_name, task, mode)
        width, height = (int(v) for v in self.resolution_combo.currentText().split("x"))
        cam_info = cam.info(shape)

        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            movie = daily_run.make_movie(self._camera(), blast_frames, output, width, height,
                                         blast_modes)
        except (RuntimeError, ValueError, OSError) as exc:
            return self._error(f"Playblast failed:\n{exc}")
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        print(f"{LOG_PREFIX} playblast written: {movie}")
        released = self._release(shape, frames)

        if self.rv_check.isChecked():
            problem = submit.open_in_rv(movie)
            if problem:
                self._status(problem, "error")
        if not submitting:
            lines = [f"Playblast written:\n{movie}"] + released
            QtWidgets.QMessageBox.information(self, "Plinth", "\n\n".join(lines))
            return
        if released:
            self._status(" | ".join(released))

        description = naming.daily_description(self.description_edit.toPlainText(), mode,
                                               frames, cam_info, poses=pose_count)
        if recipe_note:
            description = f"{description} | {recipe_note}"
        try:
            self._progress = submit.start(
                self._job, movie, _frames.range_label(frames), task, description,
                self.for_combo.currentText(), parent=self, on_finished=self._on_daily_finished)
        except (RuntimeError, OSError) as exc:
            self._error(f"Could not start the daily:\n{exc}")

    def _release(self, shape: str, frames: List[int]) -> List[str]:
        """Run the ticked releases. A failure is reported, never stops the daily."""
        steps = []
        fps = daily_run.time_unit_fps()
        if self.release_camera_check.isChecked():
            steps.append(("Camera", lambda: releaser.release_camera(
                self._job, shape, frames, fps, turntable.DAILY_ASPECT)))
        if self.release_template_check.isChecked():
            steps.append(("Template", lambda: releaser.release_template(self._job, frames, fps)))
        results = []
        for label, step in steps:
            try:
                path = step()
            except (ValueError, RuntimeError, OSError, ImportError) as exc:
                self._error(f"Release {label} failed:\n{exc}")
                continue
            print(f"{LOG_PREFIX} {label.lower()} released: {path}")
            results.append(f"{label} released:\n{path}")
        return results

    def _confirm_context(self, scene: str) -> bool:
        warnings = submit.submission_warnings(self._job, scene)
        if not warnings:
            return True
        reply = QtWidgets.QMessageBox.warning(
            self, "Check Daily Context",
            "\n\n".join(warnings) + f"\n\nMake the daily under "
            f"{submit.context_label(self._job)} anyway?",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
        return reply == QtWidgets.QMessageBox.Yes

    def _on_daily_finished(self, level: str, message: str):
        self._progress = None
        if level == "ok":
            QtWidgets.QMessageBox.information(self, "Daily", message)
        elif level == "warning":
            QtWidgets.QMessageBox.warning(self, "Daily", message)
        else:
            QtWidgets.QMessageBox.critical(self, "Daily", message)

    # ---- messages ----------------------------------------------------------------

    def _status(self, message: str, kind: str = "success"):
        """The coloured line above Close, as in QubeX: success, error or info."""
        color = {"success": PANEL_SUCCESS, "error": PANEL_ERROR}.get(kind, PANEL_INFO)
        self.status_label.setStyleSheet(f"color:{color}; font-size:11px; font-weight:bold;")
        self.status_label.setText(message)

    def _warn(self, message: str):
        self._status(message.splitlines()[0], "error")
        QtWidgets.QMessageBox.warning(self, "Plinth", message)

    def _error(self, message: str):
        self._status(message.splitlines()[0], "error")
        QtWidgets.QMessageBox.critical(self, "Plinth", message)

    # ---- what the Template tab uses ----------------------------------------------

    @property
    def job(self):
        return self._job

    warn = _warn
    error = _error

    @staticmethod
    def undo_chunk():
        return _UndoChunk()

    def make_daily(self):
        self._make_daily()

    def use_loaded_release(self, camera: str, item):
        """Point the window at a just-loaded release: its camera, its frames."""
        self._refresh_cameras(select=camera)
        cam.look_through(camera)
        if item.kind == releaser.TEMPLATE:
            self.mode_tt.setChecked(True)
            self.tt_existing_radio.setChecked(False)
            self.tt_build_radio.setChecked(True)
        elif item.frames:
            self.mode_frames.setChecked(True)
            self.frames_edit.setText("%d-%d" % item.frames)
        self._refresh_poses()
        self._status(f"Loaded {item.kind} {item.version}. Check the shot, then Make Daily.")

    def closeEvent(self, event):
        self._timer.stop()
        super().closeEvent(event)


_window: Optional[DailyWindow] = None


def show_daily_window() -> DailyWindow:
    """Show the Plinth window, replacing any open instance."""
    global _window

    parent = _maya_main_window()
    stale = [_window] if _window is not None else []
    if parent is not None:
        stale += parent.findChildren(QtWidgets.QWidget, WINDOW_OBJECT_NAME)
    for window in stale:
        try:
            window.close()
            window.deleteLater()
        except RuntimeError:  # already deleted on the C++ side
            pass

    _window = DailyWindow()
    _window.show()
    return _window
