"""
animx_curve_hub.py — AnimX Library Tool.

Revamped to match AnimQC look and feel.
Browse and load animation curve data from all published animation manifests.
"""

from __future__ import annotations
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

import maya.cmds as cmds
import maya.OpenMayaUI as omui
from shiboken2 import wrapInstance
from PySide2 import QtWidgets, QtCore, QtGui

from anim_pipeline.utils import animx_manifest as anim_manifest
from anim_pipeline.tools import animx_curve_handler as anim_curve_handler


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _maya_main_window() -> QtWidgets.QWidget:
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QWidget)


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
QLineEdit                   { background:#3e3e3e; border:1px solid #555; border-radius:4px;
                               padding:3px 6px; color:#e0e0e0; }
QListWidget                 { background:#2a2a2a; border:1px solid #404040; border-radius:4px; }
QListWidget::item           { padding:5px 8px; border-bottom:1px solid #333; }
QListWidget::item:hover     { background:#383838; }
QListWidget::item:selected  { background:#2a4a6a; color:#fff; }
QScrollArea                 { border:none; }
QScrollBar:vertical         { background:#2a2a2a; width:10px; margin:0; }
QScrollBar::handle:vertical { background:#555; min-height:20px; border-radius:4px; }
QScrollBar::handle:vertical:hover { background:#777; }
"""


# ---------------------------------------------------------------------------
# Banner widget
# ---------------------------------------------------------------------------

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
    def __init__(self, title: str = "AnimX Library", subtitle: str = "ZebuFX | Animation", parent=None):
        super().__init__(parent)
        self._title = title
        self._subtitle = subtitle
        self._icon = _find_icon_pixmap("animX_library.png")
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


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------

class AnimationCurveLoaderHubWindow(QtWidgets.QWidget):
    """UI to browse and load animation curve data from all published shots."""

    WINDOW_NAME = "AnimXLibraryWindow"

    def __init__(self, parent=None):
        super().__init__(parent or _maya_main_window())
        self.setObjectName(self.WINDOW_NAME)
        self.setWindowTitle("AnimX Library")
        self.setWindowFlags(
            QtCore.Qt.Window |
            QtCore.Qt.WindowMinimizeButtonHint |
            QtCore.Qt.WindowMaximizeButtonHint |
            QtCore.Qt.WindowCloseButtonHint
        )
        self.resize(900, 580)
        self.setStyleSheet(_STYLESHEET)

        self.animation_data        = []
        self.current_selected_data = None

        self._build_ui()
        self.refresh_animation_data()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 8)
        root.setSpacing(6)

        root.addWidget(_Banner())

        # ── Browser (4-column) ────────────────────────────────────────
        browser_grp    = QtWidgets.QGroupBox("Animation Library")
        browser_layout = QtWidgets.QHBoxLayout(browser_grp)
        browser_layout.setSpacing(8)

        for label_text, attr_name, signal in [
            ("Scene",   "scene_list",   "on_scene_selected"),
            ("Shot",    "shot_list",    "on_shot_selected"),
            ("Asset",   "asset_list",   "on_asset_selected"),
            ("Version", "version_list", "on_version_selected"),
        ]:
            col = QtWidgets.QVBoxLayout()
            col.setSpacing(4)
            lbl = QtWidgets.QLabel(label_text)
            lbl.setStyleSheet("color:#a0a0a0; font-size:11px; font-weight:bold;")
            col.addWidget(lbl)
            lw = QtWidgets.QListWidget()
            lw.setMinimumHeight(280)
            lw.itemSelectionChanged.connect(getattr(self, signal))
            setattr(self, attr_name, lw)
            col.addWidget(lw)
            browser_layout.addLayout(col)

        root.addWidget(browser_grp, 1)

        # ── Metadata ──────────────────────────────────────────────────
        meta_grp    = QtWidgets.QGroupBox("Metadata")
        meta_layout = QtWidgets.QVBoxLayout(meta_grp)
        self.animation_info_label = QtWidgets.QLabel("Select a version to view information")
        self.animation_info_label.setWordWrap(True)
        self.animation_info_label.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft)
        self.animation_info_label.setStyleSheet(
            "background:#2a2a2a; border:1px solid #404040; border-radius:4px;"
            "padding:10px; min-height:50px; color:#c8c8c8;")
        meta_layout.addWidget(self.animation_info_label)
        root.addWidget(meta_grp)

        # Bottom separator + action buttons
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.HLine)
        sep.setStyleSheet("color:#404040;")
        root.addWidget(sep)

        bbtns = QtWidgets.QHBoxLayout()
        bbtns.setContentsMargins(8, 0, 8, 0)
        bbtns.setSpacing(6)

        refresh_btn = QtWidgets.QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh_animation_data)
        bbtns.addWidget(refresh_btn)

        bbtns.addStretch()

        load_btn = QtWidgets.QPushButton("Load Animation")
        load_btn.setStyleSheet(
            "QPushButton{background:#2a6a3a;color:#e8fff0;font-weight:bold;padding:8px 20px;}"
            "QPushButton:hover{background:#3a7a4a;}")
        load_btn.clicked.connect(self.load_selected_animation)
        bbtns.addWidget(load_btn)

        close_btn = QtWidgets.QPushButton("Close")
        close_btn.clicked.connect(self.close)
        bbtns.addWidget(close_btn)

        root.addLayout(bbtns)

    # ------------------------------------------------------------------
    # Data logic  (unchanged)
    # ------------------------------------------------------------------

    def refresh_animation_data(self):
        """Scan all shots and collect animation manifest data."""
        QtWidgets.QApplication.processEvents()
        self.animation_data = []
        try:
            production_path = Path(os.environ.get("PRODUCTION_PATH", ""))
            print(f"[DEBUG] PRODUCTION_PATH: {production_path}")
            if not production_path or not production_path.exists():
                print(f"[DEBUG] ERROR: PRODUCTION_PATH not set or invalid: {production_path}")
                return
            shots_path = production_path / "Shots"
            print(f"[DEBUG] Shots path: {shots_path}")
            if not shots_path.exists():
                print(f"[DEBUG] ERROR: Shots directory does not exist: {shots_path}")
                return
            scene_dirs = [d for d in shots_path.iterdir() if d.is_dir()]
            print(f"[DEBUG] Found {len(scene_dirs)} scene directory(ies)")
            total_shots_scanned = 0
            for scene_dir in scene_dirs:
                scene_name = scene_dir.name
                print(f"[DEBUG] Checking scene: {scene_name} at {scene_dir}")
                shot_dirs = [d for d in scene_dir.iterdir() if d.is_dir()]
                print(f"[DEBUG]   Found {len(shot_dirs)} shot directory(ies) in scene {scene_name}")
                total_shots_scanned += len(shot_dirs)
                for shot_dir in shot_dirs:
                    shot_name = shot_dir.name
                    print(f"[DEBUG]   Checking shot: {shot_name} at {shot_dir}")
                    anim_publish_path = shot_dir / "publish" / "animation"
                    print(f"[DEBUG]     Animation publish path: {anim_publish_path}")
                    if not anim_publish_path.exists():
                        print(f"[DEBUG]     SKIP: Animation publish path does not exist")
                        continue
                    print(f"[DEBUG]     \u2713 Animation publish path exists")
                    manifest_path = anim_publish_path / "animation_manifest.json"
                    print(f"[DEBUG]     Checking manifest: {manifest_path}")
                    manifest_processed = False
                    if manifest_path.exists():
                        print(f"[DEBUG]     \u2713 Manifest found, loading...")
                        try:
                            with open(manifest_path, 'r') as f:
                                manifest_data = json.load(f)
                            assets = manifest_data.get("assets", {})
                            print(f"[DEBUG]       Found {len(assets)} asset(s) in manifest")
                            for asset_name, asset_data in assets.items():
                                print(f"[DEBUG]         Processing asset: {asset_name}")
                                latest_version = asset_data.get("latestVersion", {})
                                print(f"[DEBUG]           Found {len(latest_version)} version(s)")
                                for version_name, version_data in latest_version.items():
                                    print(f"[DEBUG]             Processing version: {version_name}")
                                    files      = version_data.get("files", {})
                                    anim_curves = files.get("animCurves", [])
                                    print(f"[DEBUG]               Found {len(anim_curves)} animation curve file(s)")
                                    if anim_curves:
                                        for anim_curve_file in anim_curves:
                                            file_path = Path(anim_curve_file.get("path", ""))
                                            print(f"[DEBUG]                 Checking file: {file_path}")
                                            if file_path.exists():
                                                print(f"[DEBUG]                   \u2713 File exists")
                                                metadata      = version_data.get("metadata", {})
                                                control_count = metadata.get("controlCount", 0)
                                                published_at  = version_data.get("publishedAt", "Unknown")
                                                self.animation_data.append({
                                                    "scene":         scene_name,
                                                    "shot":          shot_name,
                                                    "asset":         asset_name,
                                                    "version":       version_name,
                                                    "file_path":     str(file_path),
                                                    "control_count": control_count,
                                                    "published_at":  published_at,
                                                })
                                            else:
                                                print(f"[DEBUG]                   \u2717 File does not exist")
                            manifest_processed = True
                            print(f"[DEBUG]     \u2713 Manifest processed successfully")
                        except Exception as e:
                            print(f"[WARNING] Failed to load manifest for {shot_name}: {e}")
                            import traceback
                            traceback.print_exc()
                            manifest_processed = False
                    if not manifest_processed:
                        print(f"[DEBUG]     \u2717 Manifest not found or failed, scanning for direct files...")
                        print(f"[DEBUG]     Scanning for direct animation curve files in: {anim_publish_path}")
                        asset_dirs = [d for d in anim_publish_path.iterdir() if d.is_dir()]
                        print(f"[DEBUG]     Found {len(asset_dirs)} asset directory(ies)")
                        for asset_dir in asset_dirs:
                            if not asset_dir.is_dir():
                                continue
                            asset_name = asset_dir.name
                            print(f"[DEBUG]       Checking asset directory: {asset_name} at {asset_dir}")
                            version_dirs = [d for d in asset_dir.iterdir()
                                            if d.is_dir() and d.name.startswith("v")]
                            print(f"[DEBUG]         Found {len(version_dirs)} version directory(ies)")
                            for version_dir in version_dirs:
                                if not version_dir.is_dir() or not version_dir.name.startswith("v"):
                                    continue
                                version_name = version_dir.name
                                print(f"[DEBUG]           Checking version directory: {version_name} at {version_dir}")
                                json_files = list(set(
                                    list(version_dir.glob("*_animcurves.json")) +
                                    list(version_dir.glob("*_animCurves.json"))
                                ))
                                print(f"[DEBUG]             Found {len(json_files)} animation curve JSON file(s)")
                                for json_file in json_files:
                                    print(f"[DEBUG]               Processing file: {json_file}")
                                    try:
                                        with open(json_file, 'r') as f:
                                            curve_data = json.load(f)
                                        controls      = curve_data.get("controls", {})
                                        control_count = len(controls) if controls else 0
                                        published_at  = datetime.fromtimestamp(
                                            json_file.stat().st_mtime).strftime("%d-%m-%Y %H:%M:%S")
                                        print(f"[DEBUG]                 \u2713 Loaded: {control_count} control(s), published: {published_at}")
                                        self.animation_data.append({
                                            "scene":         scene_name,
                                            "shot":          shot_name,
                                            "asset":         asset_name,
                                            "version":       version_name,
                                            "file_path":     str(json_file),
                                            "control_count": control_count,
                                            "published_at":  published_at,
                                        })
                                    except Exception as e:
                                        print(f"[WARNING] Failed to load {json_file}: {e}")
                                        import traceback
                                        traceback.print_exc()
                                        continue
                    else:
                        print(f"[DEBUG]     \u2713 Manifest processed successfully, skipping direct file scan")
            self.populate_selections()
            print(f"[DEBUG] ========================================")
            print(f"[DEBUG] Scan complete:")
            print(f"[DEBUG]   Total scenes scanned: {len(scene_dirs)}")
            print(f"[DEBUG]   Total shots scanned: {total_shots_scanned}")
            print(f"[DEBUG]   Total animation curve files found: {len(self.animation_data)}")
            print(f"[DEBUG] ========================================")
        except Exception as e:
            print(f"[ERROR] Failed to refresh animation data: {e}")
            import traceback
            traceback.print_exc()

    def populate_selections(self):
        """Populate the scene list with available scenes."""
        self.scene_list.clear()
        self.shot_list.clear()
        self.asset_list.clear()
        self.version_list.clear()
        self.animation_info_label.setText("Select a version to view information")
        self.current_selected_data = None
        scenes = sorted(set(d.get("scene", "Unknown") for d in self.animation_data))
        for scene_name in scenes:
            self.scene_list.addItem(QtWidgets.QListWidgetItem(scene_name))

    def on_scene_selected(self):
        """Handle scene selection — populate shots."""
        self.shot_list.clear()
        self.asset_list.clear()
        self.version_list.clear()
        self.animation_info_label.setText("Select a version to view information")
        self.current_selected_data = None
        selected = self.scene_list.selectedItems()
        if not selected:
            return
        scene_name = selected[0].text()
        shots = sorted(set(d["shot"] for d in self.animation_data if d.get("scene") == scene_name))
        for shot_name in shots:
            self.shot_list.addItem(QtWidgets.QListWidgetItem(shot_name))

    def on_shot_selected(self):
        """Handle shot selection — populate assets."""
        self.asset_list.clear()
        self.version_list.clear()
        self.animation_info_label.setText("Select a version to view information")
        self.current_selected_data = None
        sel_scene = self.scene_list.selectedItems()
        sel_shot  = self.shot_list.selectedItems()
        if not sel_scene or not sel_shot:
            return
        scene_name = sel_scene[0].text()
        shot_name  = sel_shot[0].text()
        assets = sorted(set(d["asset"] for d in self.animation_data
                            if d.get("scene") == scene_name and d["shot"] == shot_name))
        for asset_name in assets:
            self.asset_list.addItem(QtWidgets.QListWidgetItem(asset_name))

    def on_asset_selected(self):
        """Handle asset selection — populate versions."""
        self.version_list.clear()
        self.animation_info_label.setText("Select a version to view information")
        sel_scene = self.scene_list.selectedItems()
        sel_shot  = self.shot_list.selectedItems()
        sel_asset = self.asset_list.selectedItems()
        if not sel_scene or not sel_shot or not sel_asset:
            return
        scene_name = sel_scene[0].text()
        shot_name  = sel_shot[0].text()
        asset_name = sel_asset[0].text()
        versions = sorted(
            set(d["version"] for d in self.animation_data
                if (d.get("scene") == scene_name and
                    d["shot"] == shot_name and
                    d["asset"] == asset_name)),
            reverse=True,
        )
        for version_name in versions:
            self.version_list.addItem(QtWidgets.QListWidgetItem(version_name))

    def on_version_selected(self):
        """Handle version selection — display animation info."""
        sel_scene   = self.scene_list.selectedItems()
        sel_shot    = self.shot_list.selectedItems()
        sel_asset   = self.asset_list.selectedItems()
        sel_version = self.version_list.selectedItems()
        if not all([sel_scene, sel_shot, sel_asset, sel_version]):
            return
        scene_name   = sel_scene[0].text()
        shot_name    = sel_shot[0].text()
        asset_name   = sel_asset[0].text()
        version_name = sel_version[0].text()
        version_data = [d for d in self.animation_data
                        if (d.get("scene") == scene_name and
                            d["shot"] == shot_name and
                            d["asset"] == asset_name and
                            d["version"] == version_name)]
        if not version_data:
            self.animation_info_label.setText("No information available")
            return
        data      = version_data[0]
        publisher = "Unknown"
        try:
            fp = Path(data["file_path"])
            if fp.exists():
                with open(fp, 'r') as f:
                    curve_data = json.load(f)
                    publisher  = curve_data.get("metadata", {}).get("user", "Unknown")
        except Exception as e:
            print(f"[WARNING] Could not read user info from {data['file_path']}: {e}")
        info_text  = f"<b>Published By:</b> {publisher}<br>"
        info_text += f"<b>Published Date:</b> {data['published_at']}<br>"
        info_text += f"<b>Publish Path:</b><br>{data['file_path']}"
        self.animation_info_label.setText(info_text)
        self.current_selected_data = data

    def load_selected_animation(self):
        if not self.current_selected_data:
            QtWidgets.QMessageBox.warning(self, "No Selection", "Please select a version to load.")
            return
        self.load_animation_from_data(self.current_selected_data)

    def load_animation_from_data(self, data):
        file_path = data.get("file_path")
        if not file_path or not Path(file_path).exists():
            QtWidgets.QMessageBox.warning(
                self, "File Not Found",
                f"The animation curve file does not exist:\n{file_path}")
            return
        selection = cmds.ls(sl=True)
        if not selection:
            QtWidgets.QMessageBox.warning(
                self, "No Selection",
                "Please select an object in Maya to apply animation curves to.")
            return
        QtWidgets.QApplication.processEvents()
        try:
            result = anim_curve_handler.apply_animation_package_to_selected_rig(file_path)
            if result:
                QtWidgets.QMessageBox.information(
                    self, "Success",
                    f"Animation curves loaded successfully from:\n"
                    f"{data.get('scene', '?')} / {data.get('shot', '?')} / "
                    f"{data.get('asset', '?')} / {data['version']}")
            else:
                QtWidgets.QMessageBox.warning(
                    self, "Error",
                    "Failed to load animation curves. Check the script editor for details.")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", f"An error occurred:\n{e}")
            import traceback
            traceback.print_exc()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

_instance: Optional[AnimationCurveLoaderHubWindow] = None


def show_animation_curve_loader_hub_window():
    """Show the AnimX Library window (singleton)."""
    global _instance
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.objectName() == AnimationCurveLoaderHubWindow.WINDOW_NAME:
            w.show()
            w.raise_()
            w.activateWindow()
            return w
    _instance = AnimationCurveLoaderHubWindow()
    _instance.show()
    return _instance
