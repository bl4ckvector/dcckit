"""
maya_camera_retimer.py
======================
Re-times a matchmove Maya camera to align with a Kronos-retimed plate.

The matchmove camera lives in "source / unramped time".
The timing_curve.json (from nuke_timing_extractor.py) maps:

    output_frame (ramped)  →  source_frame (unramped, float)

This tool:
    1. Reads the timing curve JSON
    2. For every OUTPUT frame, evaluates all camera channels at the
       corresponding SOURCE frame using sub-frame interpolation
    3. Bakes those values as integer-frame keys onto a new camera
    4. Optionally exports the result as FBX

Usage (Maya Script Editor):
    import importlib, sys
    sys.path.insert(0, "/path/to/tool")
    import maya_camera_retimer as mcr
    importlib.reload(mcr)

    mcr.retime_camera(
        camera_transform="matchmove_cam",
        timing_json="/path/to/timing_curve.json",
        output_camera_name="retimed_cam",
        export_fbx=True,
        export_path="/path/to/retimed_cam.fbx",
    )

Or launch the UI:
    mcr.launch_ui()
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

import maya.cmds as cmds
import maya.OpenMaya as om


# ---------------------------------------------------------------------------
# Timing curve helpers
# ---------------------------------------------------------------------------

class TimingCurve:
    """
    Wraps the timing_curve dict and provides sub-frame interpolation.
    """

    def __init__(self, curve_data: dict[int, float]):
        # Store as sorted list of (output_frame, source_frame) tuples
        self._keys = sorted((int(k), float(v)) for k, v in curve_data.items())
        self._out_frames = [k[0] for k in self._keys]
        self._src_frames = [k[1] for k in self._keys]

    @classmethod
    def from_json(cls, json_path: str) -> "TimingCurve":
        with open(json_path, "r") as f:
            data = json.load(f)
        curve_data = data.get("timing_curve") or data  # handle bare dict too
        print(f"[CameraRetimer] Loaded timing curve: {len(curve_data)} frames from '{json_path}'")
        return cls(curve_data)

    @property
    def output_frame_range(self) -> tuple[int, int]:
        return self._out_frames[0], self._out_frames[-1]

    def source_frame_at(self, output_frame: int) -> float:
        """
        Return the source (unramped) frame for a given output (ramped) frame.
        Uses linear interpolation between sampled keys for sub-frame accuracy.
        """
        out_frames = self._out_frames
        src_frames = self._src_frames

        # Clamp to range
        if output_frame <= out_frames[0]:
            return src_frames[0]
        if output_frame >= out_frames[-1]:
            return src_frames[-1]

        # Find surrounding keys (binary search style)
        for i in range(len(out_frames) - 1):
            if out_frames[i] <= output_frame <= out_frames[i + 1]:
                t = (output_frame - out_frames[i]) / (out_frames[i + 1] - out_frames[i])
                return src_frames[i] + t * (src_frames[i + 1] - src_frames[i])

        return src_frames[-1]  # fallback


# ---------------------------------------------------------------------------
# Maya camera channel evaluation (sub-frame)
# ---------------------------------------------------------------------------

# All channels to retransfer from the source camera
TRANSFORM_CHANNELS = [
    "translateX", "translateY", "translateZ",
    "rotateX",    "rotateY",    "rotateZ",
]

CAMERA_CHANNELS = [
    "focalLength",
    "horizontalFilmAperture",
    "verticalFilmAperture",
    "lensSqueezeRatio",
    "filmFitOffset",
    "horizontalFilmOffset",
    "verticalFilmOffset",
    "nearClipPlane",
    "farClipPlane",
]


def _get_camera_shape(transform: str) -> str:
    """Return the camera shape node for a given transform."""
    shapes = cmds.listRelatives(transform, shapes=True, type="camera") or []
    if not shapes:
        raise ValueError(f"No camera shape found under transform '{transform}'.")
    return shapes[0]


def _evaluate_channel_at(node: str, channel: str, source_frame: float) -> float:
    """
    Evaluate a Maya animatable channel at a sub-frame time.
    Uses Maya's getAttr with time argument for correct curve evaluation.
    """
    try:
        val = cmds.getAttr(f"{node}.{channel}", time=source_frame)
        # getAttr returns a list for compound attrs; scalar otherwise
        if isinstance(val, (list, tuple)):
            return float(val[0])
        return float(val)
    except Exception:
        # Channel may not be keyed — return current static value
        try:
            return float(cmds.getAttr(f"{node}.{channel}"))
        except Exception:
            return 0.0


# ---------------------------------------------------------------------------
# Core retiming function
# ---------------------------------------------------------------------------

def retime_camera(
    camera_transform: str,
    timing_json: str,
    output_camera_name: str = "retimed_cam",
    export_fbx: bool = False,
    export_path: Optional[str] = None,
    delete_static_keys: bool = True,
) -> str:
    """
    Re-time a matchmove Maya camera using a Kronos timing curve.

    Args:
        camera_transform:   Name of the source matchmove camera transform node.
        timing_json:        Path to the timing_curve.json from nuke_timing_extractor.
        output_camera_name: Name for the newly created retimed camera.
        export_fbx:         If True, export the retimed camera as FBX.
        export_path:        FBX export destination path.
        delete_static_keys: Remove keys from channels that don't actually animate
                            (keeps the scene clean).

    Returns:
        Name of the created output camera transform.
    """
    # ---- Validate source camera ----
    if not cmds.objExists(camera_transform):
        raise ValueError(f"Source camera transform not found: '{camera_transform}'")
    src_shape = _get_camera_shape(camera_transform)

    # ---- Load timing curve ----
    timing = TimingCurve.from_json(timing_json)
    out_start, out_end = timing.output_frame_range
    print(f"[CameraRetimer] Output range: {out_start} - {out_end}")

    # ---- Create output camera ----
    if cmds.objExists(output_camera_name):
        cmds.delete(output_camera_name)
        print(f"[CameraRetimer] Deleted existing '{output_camera_name}'")

    out_transform, out_shape = cmds.camera()
    out_transform = cmds.rename(out_transform, output_camera_name)
    out_shape = _get_camera_shape(out_transform)
    print(f"[CameraRetimer] Created output camera: '{out_transform}' / '{out_shape}'")

    # ---- Copy static camera intrinsics (film back etc.) from frame 1 ----
    # These will be overridden per-frame below if they are animated
    src_frame_mid = timing.source_frame_at(out_start)
    for ch in CAMERA_CHANNELS:
        val = _evaluate_channel_at(src_shape, ch, src_frame_mid)
        try:
            cmds.setAttr(f"{out_shape}.{ch}", val)
        except Exception:
            pass  # locked or non-keyable

    # ---- Bake per output-frame ----
    print(f"[CameraRetimer] Baking {out_end - out_start + 1} frames...")

    # Cache: channel → list of (output_frame, value)
    channel_values: dict[str, list[tuple[int, float]]] = {
        ch: [] for ch in TRANSFORM_CHANNELS + CAMERA_CHANNELS
    }

    for out_frame in range(out_start, out_end + 1):
        src_frame = timing.source_frame_at(out_frame)

        # Transform channels → on transform node
        for ch in TRANSFORM_CHANNELS:
            val = _evaluate_channel_at(camera_transform, ch, src_frame)
            channel_values[ch].append((out_frame, val))

        # Camera intrinsic channels → on shape node
        for ch in CAMERA_CHANNELS:
            val = _evaluate_channel_at(src_shape, ch, src_frame)
            channel_values[ch].append((out_frame, val))

    # ---- Set keyframes ----
    cmds.select(clear=True)

    for ch in TRANSFORM_CHANNELS:
        node = out_transform
        _set_keyframes(node, ch, channel_values[ch], delete_static_keys)

    for ch in CAMERA_CHANNELS:
        node = out_shape
        _set_keyframes(node, ch, channel_values[ch], delete_static_keys)

    print(f"[CameraRetimer] Bake complete.")

    # ---- Optional FBX export ----
    if export_fbx:
        _export_fbx(out_transform, export_path)

    return out_transform


def _set_keyframes(
    node: str,
    channel: str,
    frame_values: list[tuple[int, float]],
    delete_static: bool,
) -> None:
    """Set keyframes on a node.channel from a list of (frame, value) pairs."""
    if not frame_values:
        return

    values = [v for _, v in frame_values]
    is_static = (max(values) - min(values)) < 1e-6

    if is_static and delete_static:
        # Just set static value, no keys needed
        try:
            cmds.setAttr(f"{node}.{channel}", values[0])
        except Exception:
            pass
        return

    for frame, val in frame_values:
        try:
            cmds.setKeyframe(node, attribute=channel, time=frame, value=val)
        except Exception as e:
            print(f"[CameraRetimer] Warning: Could not key {node}.{channel} at {frame}: {e}")

    # Set tangents to linear to avoid Bezier overshoot on retimed data
    try:
        cmds.keyTangent(
            node, attribute=channel,
            inTangentType="linear", outTangentType="linear",
        )
    except Exception:
        pass


def _export_fbx(camera_transform: str, export_path: Optional[str]) -> None:
    """Export the retimed camera as FBX."""
    if export_path is None:
        scene_path = cmds.file(query=True, sceneName=True) or "untitled"
        export_path = str(Path(scene_path).parent / f"{camera_transform}.fbx")

    export_path = str(Path(export_path).resolve())
    os.makedirs(os.path.dirname(export_path) or ".", exist_ok=True)

    try:
        cmds.loadPlugin("fbxmaya", quiet=True)
    except Exception:
        pass

    cmds.select(camera_transform, hierarchy=True)
    cmds.file(
        export_path,
        force=True,
        exportSelected=True,
        type="FBX export",
        options="v=0",
    )
    cmds.select(clear=True)
    print(f"[CameraRetimer] FBX exported: {export_path}")


# ---------------------------------------------------------------------------
# PySide2 UI
# ---------------------------------------------------------------------------

def launch_ui():
    """Launch the Camera Retimer UI in Maya."""
    try:
        from PySide2 import QtWidgets, QtCore, QtGui
    except ImportError:
        from PySide6 import QtWidgets, QtCore, QtGui

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    class CameraRetimerUI(QtWidgets.QDialog):
        WINDOW_TITLE = "METAL | Camera Retimer  (Kronos)"

        def __init__(self, parent=None):
            # Parent to Maya main window
            try:
                from maya import OpenMayaUI as omui
                from shiboken2 import wrapInstance
                maya_main = wrapInstance(int(omui.MQtUtil.mainWindow()), QtWidgets.QWidget)
            except Exception:
                maya_main = None
            super().__init__(maya_main)

            self.setWindowTitle(self.WINDOW_TITLE)
            self.setMinimumWidth(480)
            self.setWindowFlags(self.windowFlags() | QtCore.Qt.Tool)
            self._build_ui()

        def _build_ui(self):
            layout = QtWidgets.QVBoxLayout(self)
            layout.setSpacing(8)
            layout.setContentsMargins(12, 12, 12, 12)

            # ---- Source camera ----
            cam_group = QtWidgets.QGroupBox("Source Matchmove Camera")
            cam_layout = QtWidgets.QHBoxLayout(cam_group)
            self.cam_field = QtWidgets.QLineEdit()
            self.cam_field.setPlaceholderText("matchmove_cam_transform")
            pick_btn = QtWidgets.QPushButton("← Pick Selected")
            pick_btn.clicked.connect(self._pick_camera)
            cam_layout.addWidget(self.cam_field)
            cam_layout.addWidget(pick_btn)
            layout.addWidget(cam_group)

            # ---- Timing JSON ----
            json_group = QtWidgets.QGroupBox("Kronos Timing JSON")
            json_layout = QtWidgets.QHBoxLayout(json_group)
            self.json_field = QtWidgets.QLineEdit()
            self.json_field.setPlaceholderText("/path/to/timing_curve.json")
            browse_btn = QtWidgets.QPushButton("Browse...")
            browse_btn.clicked.connect(self._browse_json)
            json_layout.addWidget(self.json_field)
            json_layout.addWidget(browse_btn)
            layout.addWidget(json_group)

            # ---- Output settings ----
            out_group = QtWidgets.QGroupBox("Output")
            out_form = QtWidgets.QFormLayout(out_group)

            self.out_name_field = QtWidgets.QLineEdit("retimed_cam")
            out_form.addRow("Output Camera Name:", self.out_name_field)

            self.fbx_check = QtWidgets.QCheckBox("Export FBX")
            out_form.addRow("", self.fbx_check)

            fbx_path_layout = QtWidgets.QHBoxLayout()
            self.fbx_path_field = QtWidgets.QLineEdit()
            self.fbx_path_field.setPlaceholderText("(auto if blank)")
            fbx_browse_btn = QtWidgets.QPushButton("Browse...")
            fbx_browse_btn.clicked.connect(self._browse_fbx)
            fbx_path_layout.addWidget(self.fbx_path_field)
            fbx_path_layout.addWidget(fbx_browse_btn)
            out_form.addRow("FBX Path:", fbx_path_layout)

            self.static_keys_check = QtWidgets.QCheckBox("Remove static keys (recommended)")
            self.static_keys_check.setChecked(True)
            out_form.addRow("", self.static_keys_check)

            layout.addWidget(out_group)

            # ---- Log ----
            self.log = QtWidgets.QPlainTextEdit()
            self.log.setReadOnly(True)
            self.log.setFixedHeight(100)
            self.log.setStyleSheet("font-family: monospace; font-size: 11px;")
            layout.addWidget(self.log)

            # ---- Buttons ----
            btn_layout = QtWidgets.QHBoxLayout()
            self.run_btn = QtWidgets.QPushButton("▶  Retime Camera")
            self.run_btn.setFixedHeight(36)
            self.run_btn.setStyleSheet(
                "QPushButton { background: #2a7fcf; color: white; font-weight: bold; border-radius: 4px; }"
                "QPushButton:hover { background: #3a8fe0; }"
            )
            self.run_btn.clicked.connect(self._run)
            close_btn = QtWidgets.QPushButton("Close")
            close_btn.clicked.connect(self.close)
            btn_layout.addWidget(self.run_btn)
            btn_layout.addWidget(close_btn)
            layout.addLayout(btn_layout)

        def _log(self, msg: str):
            self.log.appendPlainText(msg)
            QtWidgets.QApplication.processEvents()

        def _pick_camera(self):
            sel = cmds.ls(selection=True, transforms=True)
            if sel:
                self.cam_field.setText(sel[0])
            else:
                self._log("Nothing selected — select the camera transform first.")

        def _browse_json(self):
            path, _ = QtWidgets.QFileDialog.getOpenFileName(
                self, "Select Timing JSON", "", "JSON Files (*.json)"
            )
            if path:
                self.json_field.setText(path)

        def _browse_fbx(self):
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "FBX Export Path", "", "FBX Files (*.fbx)"
            )
            if path:
                self.fbx_path_field.setText(path)

        def _run(self):
            self.log.clear()
            cam = self.cam_field.text().strip()
            json_path = self.json_field.text().strip()
            out_name = self.out_name_field.text().strip() or "retimed_cam"
            do_fbx = self.fbx_check.isChecked()
            fbx_path = self.fbx_path_field.text().strip() or None
            del_static = self.static_keys_check.isChecked()

            # Validate
            if not cam:
                self._log("ERROR: No source camera specified.")
                return
            if not json_path:
                self._log("ERROR: No timing JSON specified.")
                return
            if not os.path.exists(json_path):
                self._log(f"ERROR: JSON file not found: {json_path}")
                return

            self.run_btn.setEnabled(False)
            try:
                import sys
                import io

                # Redirect prints to the log widget
                class _LogRedirect:
                    def __init__(self, log_fn):
                        self._log = log_fn
                    def write(self, msg):
                        if msg.strip():
                            self._log(msg.strip())
                    def flush(self):
                        pass

                old_stdout = sys.stdout
                sys.stdout = _LogRedirect(self._log)

                result = retime_camera(
                    camera_transform=cam,
                    timing_json=json_path,
                    output_camera_name=out_name,
                    export_fbx=do_fbx,
                    export_path=fbx_path,
                    delete_static_keys=del_static,
                )

                sys.stdout = old_stdout
                self._log(f"\n✔  Done — retimed camera: '{result}'")

            except Exception as e:
                sys.stdout = old_stdout
                import traceback
                self._log(f"ERROR: {e}")
                self._log(traceback.format_exc())
            finally:
                self.run_btn.setEnabled(True)

    ui = CameraRetimerUI()
    ui.show()
    return ui


# ---------------------------------------------------------------------------
# Quick-run convenience (copy-paste into Maya Script Editor)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # --- Headless example ---
    # retime_camera(
    #     camera_transform="matchmove_cam",
    #     timing_json="Q:/METAL/shots/SH010/plate/timing_curve.json",
    #     output_camera_name="SH010_retimed_cam",
    #     export_fbx=True,
    # )

    # --- UI ---
    launch_ui()