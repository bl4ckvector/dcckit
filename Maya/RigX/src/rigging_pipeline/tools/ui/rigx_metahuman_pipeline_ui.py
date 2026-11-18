"""
MetaHuman Rig Pipeline – UI window.

Import meta rig, run build (manual), then meta-Maya config, metaCleanUp, character finalize.
User saves the scene manually.
"""

import json
import os
import re

import maya.cmds as cmds

try:
    import maya.OpenMayaUI as omui
    from shiboken2 import wrapInstance
    MAYA_AVAILABLE = True
except ImportError:
    MAYA_AVAILABLE = False

from PySide2 import QtWidgets, QtCore, QtGui

from rigging_pipeline.io.rigx_theme import THEME_STYLESHEET


def maya_main_window():
    if not MAYA_AVAILABLE:
        return None
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QWidget)


# RigX config folder (same as meta_maya_geo_mapping.json)
def _get_rigx_config_dir():
    this_dir = os.path.dirname(os.path.abspath(__file__))
    rigx_root = os.path.abspath(os.path.join(this_dir, "..", "..", "..", ".."))
    return os.path.join(rigx_root, "config")


def get_advanced_skeleton_config_path():
    """Path to advanced_skeleton_config.json in RigX config folder."""
    return os.path.join(_get_rigx_config_dir(), "advanced_skeleton_config.json")


def load_advanced_skeleton_config():
    """Load config from RigX config/advanced_skeleton_config.json. Returns (dict with install_path, import_fit_mel), error or None)."""
    config_path = get_advanced_skeleton_config_path()
    if not config_path or not os.path.isfile(config_path):
        return {}, None
    try:
        with open(config_path, "r") as f:
            data = json.load(f)
        path = (data.get("install_path") or "").strip()
        result = {"install_path": os.path.normpath(path) if path and os.path.isdir(path) else None}
        result["import_fit_mel"] = (data.get("import_fit_mel") or "").strip()
        return result, None
    except Exception as e:
        return {}, str(e)


def save_advanced_skeleton_config(install_path, import_fit_mel=None):
    """Save to RigX config/advanced_skeleton_config.json. import_fit_mel optional. Returns True on success."""
    config_path = get_advanced_skeleton_config_path()
    if not config_path:
        return False
    try:
        config_dir = os.path.dirname(config_path)
        if config_dir and not os.path.isdir(config_dir):
            os.makedirs(config_dir, exist_ok=True)
        data = {"install_path": install_path or ""}
        if import_fit_mel is not None:
            data["import_fit_mel"] = import_fit_mel
        else:
            try:
                with open(config_path, "r") as f:
                    existing = json.load(f)
                data["import_fit_mel"] = existing.get("import_fit_mel", "")
            except Exception:
                data["import_fit_mel"] = ""
        with open(config_path, "w") as f:
            json.dump(data, f, indent=4)
        return True
    except Exception:
        return False


# Advanced Skeleton path: config file first, then env, then Maya user script dir
def get_advanced_skeleton_base_path():
    config, _ = load_advanced_skeleton_config()
    path = config.get("install_path")
    if path:
        return path
    path = os.environ.get("ADVANCED_SKELETON_PATH", "").strip()
    if path and os.path.isdir(path):
        return os.path.normpath(path)
    try:
        user_script = cmds.internalVar(userScriptDir=True)
        if user_script:
            base = os.path.normpath(os.path.join(user_script, "AdvancedSkeleton"))
            if os.path.isdir(base):
                return base
    except Exception:
        pass
    return None


def get_as_version(base_path):
    """Return the current/latest Advanced Skeleton version string from base path (e.g. '6.650')."""
    if not base_path or not os.path.isdir(base_path):
        return None
    versions = []
    for name in os.listdir(base_path):
        path = os.path.join(base_path, name)
        if os.path.isdir(path) and re.match(r"^\d+\.\d+", name):
            versions.append(name)
    if versions:
        versions.sort(key=lambda s: [int(x) for x in re.findall(r"\d+", s)])
        return versions[-1]
    for f in ("version.txt", "AdvancedSkeletonVersion.txt", "version"):
        p = os.path.join(base_path, f)
        if os.path.isfile(p):
            try:
                v = open(p, "r").read().strip()
                if v:
                    return v
            except Exception:
                pass
    return None


def get_fitskeleton_list(base_path, version=None):
    """
    Return list of (display_name, full_path) for FitSkeleton files.
    Looks in base_path/AdvancedSkeletonFiles/fitSkeletons and base_path/<version>/AdvancedSkeletonFiles/fitSkeletons.
    """
    if not base_path or not os.path.isdir(base_path):
        return []
    candidates = [
        os.path.join(base_path, "AdvancedSkeletonFiles", "fitSkeletons"),
    ]
    if version:
        candidates.insert(0, os.path.join(base_path, version, "AdvancedSkeletonFiles", "fitSkeletons"))
    result = []
    seen = set()
    for fit_dir in candidates:
        if not os.path.isdir(fit_dir):
            continue
        for name in sorted(os.listdir(fit_dir)):
            if name.lower().endswith((".ma", ".mb")):
                path = os.path.join(fit_dir, name)
                if os.path.isfile(path) and name not in seen:
                    seen.add(name)
                    result.append((name, path))
    return result


class MetaHumanPipelineWindow(QtWidgets.QDialog):
    """MetaHuman Rig Pipeline: Run / Continue, log. User saves the scene manually."""

    def __init__(self, parent=None):
        super().__init__(parent or maya_main_window())
        self.setWindowTitle("MetaHuman Rig Pipeline")
        self.setWindowFlags(QtCore.Qt.Window)
        self.setModal(False)
        self.resize(620, 400)
        self.setStyleSheet(THEME_STYLESHEET)
        self._paused = False
        self._options = {}
        self._build_ui()

    def showEvent(self, event):
        super().showEvent(event)

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(15, 15, 15, 15)
        self.setStyleSheet(
            self.styleSheet() + """
            QWidget { background-color: #2D2D2D; color: #e2e8f0; }
            QGroupBox { font-weight: bold; border: 1px solid #555555; border-radius: 4px; margin-top: 10px; padding-top: 10px; }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 6px; color: #cbd5e0; }
            QLineEdit, QComboBox { background-color: #252525; border: 1px solid #555555; color: #e2e8f0; padding: 6px; min-height: 22px; }
            QPushButton { background-color: #3D3D3D; border: none; border-radius: 4px; color: #4A90E2; padding: 8px 16px; }
            QPushButton:hover { background-color: #4A4A4A; }
            QPushButton:disabled { color: #666; }
            QTextEdit { background-color: #252525; border: 1px solid #555555; color: #a0aec0; font-family: Consolas; font-size: 11px; }
            QLabel { color: #e2e8f0; }
            """
        )





        # Build Rig
        build_group = QtWidgets.QGroupBox("Build Rig")
        build_layout = QtWidgets.QVBoxLayout(build_group)
        self._release_btn = QtWidgets.QPushButton("Release")
        self._release_btn.clicked.connect(self._on_release)
        build_layout.addWidget(self._release_btn)
        layout.addWidget(build_group)

        # Log
        log_group = QtWidgets.QGroupBox("Log")
        self._log_edit = QtWidgets.QTextEdit()
        self._log_edit.setReadOnly(True)
        self._log_edit.setMinimumHeight(140)
        log_layout = QtWidgets.QVBoxLayout(log_group)
        log_layout.addWidget(self._log_edit)
        layout.addWidget(log_group)

        # Buttons
        btn_layout = QtWidgets.QHBoxLayout()
        self._run_btn = QtWidgets.QPushButton("Run pipeline")
        self._run_btn.clicked.connect(self._on_run)
        self._continue_btn = QtWidgets.QPushButton("Continue")
        self._continue_btn.clicked.connect(self._on_continue)
        btn_layout.addWidget(self._run_btn)
        btn_layout.addWidget(self._continue_btn)
        btn_layout.addStretch(1)
        layout.addLayout(btn_layout)

    def _log(self, msg):
        self._log_edit.append(msg)
        print(msg)













    def _on_release(self):
        try:
            from MayaMetalTools import main
            main.MetalReleaseWindow("rig")
            main.show_release_window("rig")
        except Exception as e:
            self._log("Release error: " + str(e))
            QtWidgets.QMessageBox.warning(self, "MetaHuman Pipeline", str(e))
            import traceback
            traceback.print_exc()



    def _get_options(self):
        return {
            "input_path": "",
            "output_path": "",
            "as_build_script_path": "",
            "metadata_json_path": None,
        }

    def _on_run(self):
        opts = self._get_options()
        self._log_edit.clear()
        self._log("Running pipeline (open -> build -> meta-Maya config -> metaCleanUp -> character finalize)...")
        self._run_btn.setEnabled(False)
        try:
            from rigging_pipeline.tools.ui_core import rigx_finalize
            result = rigx_finalize.run_metahuman_pipeline(opts)
            for m in result.get("messages", []):
                self._log(m)
            if result.get("paused"):
                self._log(">>> Paused. Run Advanced Skeleton Build in Maya, then click Continue.")
                self._run_btn.setEnabled(True)
                self._options = opts
                return
            if result.get("success"):
                self._log("Pipeline completed successfully. Save the scene yourself (File > Save As).")
                QtWidgets.QMessageBox.information(self, "MetaHuman Pipeline", "Pipeline completed. Save the scene yourself (File > Save As).")
            else:
                self._log("Pipeline failed: " + (result.get("error") or "Unknown error"))
                QtWidgets.QMessageBox.warning(self, "MetaHuman Pipeline", result.get("error", "Unknown error"))
        except Exception as e:
            self._log("Error: " + str(e))
            import traceback
            traceback.print_exc()
            QtWidgets.QMessageBox.warning(self, "MetaHuman Pipeline", str(e))
        finally:
            self._run_btn.setEnabled(True)

    def _on_continue(self):
        opts = self._options or self._get_options()
        self._log("Continuing from meta-Maya config...")
        self._run_btn.setEnabled(False)
        try:
            from rigging_pipeline.tools.ui_core import rigx_finalize
            result = rigx_finalize.run_metahuman_pipeline(opts, resume_from="after_build")
            for m in result.get("messages", []):
                self._log(m)
            if result.get("success"):
                self._log("Pipeline completed successfully. Save the scene yourself (File > Save As).")
                QtWidgets.QMessageBox.information(self, "MetaHuman Pipeline", "Pipeline completed. Save the scene yourself (File > Save As).")
            else:
                self._log("Pipeline failed: " + (result.get("error") or "Unknown error"))
                QtWidgets.QMessageBox.warning(self, "MetaHuman Pipeline", result.get("error", "Unknown error"))
        except Exception as e:
            self._log("Error: " + str(e))
            import traceback
            traceback.print_exc()
            QtWidgets.QMessageBox.warning(self, "MetaHuman Pipeline", str(e))
        finally:
            self._run_btn.setEnabled(True)


def launch_metahuman_pipeline():
    """Open the MetaHuman Rig Pipeline window."""
    try:
        from rigging_pipeline.tools.ui.rigx_metahuman_pipeline_ui import MetaHumanPipelineWindow
        win = MetaHumanPipelineWindow()
        win.show()
        win.raise_()
        win.activateWindow()
    except Exception as e:
        cmds.warning("Error launching MetaHuman Pipeline: " + str(e))
        import traceback
        traceback.print_exc()
