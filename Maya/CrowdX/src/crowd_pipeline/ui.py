"""
CrowdX UI Module
Provides a PySide2 interface for loading mapping files and transferring skin.
Styled to match the RigX tool family dark theme.
"""

import os
from PySide2 import QtCore, QtGui, QtWidgets
from pathlib import Path
from . import skin_transfer
from . import skeleton_snap
from . import mapping_loader
from . import skeleton_loader
from . import crowd_cleanup
from . import tpose as tpose_module

try:
    from common_utils.themes import THEME_STYLESHEET
except ImportError:
    THEME_STYLESHEET = ""

try:
    from common_utils.ui_banner import Banner as _BannerBase
    _BANNER_AVAILABLE = True
except ImportError:
    _BANNER_AVAILABLE = False


# ── Theme constants (matching RigX palette) ──────────────────────────────────

_GRADIENT = ("#1b4332", "#2d6a4f", "#40916c")
_ACCENT   = "#48bb78"
_ACCENT_D = "#2d6a4f"
_ACCENT_P = "#1b4332"

_BTN_PRIMARY = f"""
    QPushButton {{
        background-color: {_ACCENT_D};
        color: #ffffff;
        border: none;
        padding: 7px 18px;
        border-radius: 4px;
        font-weight: bold;
    }}
    QPushButton:hover   {{ background-color: {_ACCENT};   }}
    QPushButton:pressed {{ background-color: {_ACCENT_P}; }}
    QPushButton:disabled {{ background-color: #3a3a3a; color: #666666; }}
"""

_BTN_SECONDARY = """
    QPushButton {
        background-color: #4a4a4a;
        color: #dddddd;
        border: none;
        padding: 6px 12px;
        border-radius: 4px;
    }
    QPushButton:hover   { background-color: #5c5c5c; }
    QPushButton:pressed { background-color: #383838; }
"""

_BTN_TPOSE = """
    QPushButton {
        background-color: #1a3050;
        color: #6ab0f5;
        border: 1px solid #2a5080;
        padding: 7px 18px;
        border-radius: 4px;
        font-weight: bold;
    }
    QPushButton:hover   { background-color: #2a5080; color: #90d0ff; }
    QPushButton:pressed { background-color: #102030; }
    QPushButton:disabled { background-color: #3a3a3a; color: #666666; border: 1px solid #484848; }
"""

_BTN_CLEANUP = """
    QPushButton {
        background-color: #4a3010;
        color: #e8a84a;
        border: 1px solid #6a4a18;
        padding: 7px 18px;
        border-radius: 4px;
        font-weight: bold;
    }
    QPushButton:hover   { background-color: #6a4a18; color: #ffc060; }
    QPushButton:pressed { background-color: #2e1e08; }
    QPushButton:disabled { background-color: #3a3a3a; color: #666666; border: 1px solid #484848; }
"""

_GROUP_STYLE = f"""
    QGroupBox {{
        color: #cccccc;
        border: 1px solid #484848;
        border-radius: 6px;
        margin-top: 10px;
        padding-top: 6px;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        subcontrol-position: top left;
        padding: 0 6px;
        color: {_ACCENT};
        font-weight: bold;
        font-size: 11px;
        letter-spacing: 1px;
    }}
"""

_LABEL_DIM  = "color: #888888; font-size: 11px;"
_LABEL_FIELD = "color: #cccccc;"
_LABEL_CAP  = f"color: {_ACCENT}; font-size: 10px; font-weight: bold; letter-spacing: 1px;"


# ── Helpers ──────────────────────────────────────────────────────────────────

def _get_crowdx_config_path() -> Path:
    """Resolve CrowdX config directory."""
    candidates = []
    try:
        from common_utils.path_resolver import get_maya_tool_path
        tool_root = get_maya_tool_path("CrowdX")
        if tool_root:
            candidates.append(Path(tool_root) / "config")
    except ImportError:
        pass
    candidates.append(Path(__file__).resolve().parent.parent.parent / "config")
    for p in candidates:
        if p.exists():
            return p
    return candidates[0] if candidates else Path(__file__).resolve().parent.parent.parent / "config"


def _crowdx_icon_search_paths():
    """Return ordered list of full file paths to search for the CrowdX icon."""
    icon_name = "rigX_icon_crowdx.png"
    config_icons = Path(__file__).resolve().parent.parent.parent / "config" / "icons"
    paths = [str(config_icons / icon_name)]
    for ver in ["2026", "2025", "2024", "2023", "2022"]:
        paths.append(str(Path.home() / "Documents" / "maya" / ver / "prefs" / "icons" / icon_name))
    paths.append(f"Q:/METAL/tools/PIPELINETOOLS/MAYA/CrowdX/config/icons/{icon_name}")
    return paths


# ── Fallback banner (when common_utils not available) ────────────────────────

class _FallbackBanner(QtWidgets.QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        g = _GRADIENT
        self.setFixedHeight(60)
        self.setStyleSheet(f"""
            QFrame {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 {g[0]}, stop:0.5 {g[1]}, stop:1 {g[2]});
                border-radius: 8px;
            }}
        """)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        for icon_path in _crowdx_icon_search_paths():
            if os.path.exists(icon_path):
                icon_lbl = QtWidgets.QLabel()
                icon_lbl.setStyleSheet("background: transparent; padding-left: 14px; padding-top: 5px;")
                pix = QtGui.QPixmap(icon_path).scaled(
                    40, 40, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation
                )
                icon_lbl.setPixmap(pix)
                row.addWidget(icon_lbl)
                break
        else:
            row.addSpacing(16)

        title_lbl = QtWidgets.QLabel("CrowdX")
        title_lbl.setStyleSheet(
            "background: transparent; color: white; font-size: 18pt; "
            "font-weight: bold; font-family: 'Segoe UI', Arial, sans-serif; "
            "padding-left: 10px;"
        )
        row.addWidget(title_lbl)
        row.addStretch()


# ── Main window ───────────────────────────────────────────────────────────────

class CrowdXWindow(QtWidgets.QMainWindow):
    """Main CrowdX transfer window — styled to match the RigX tool family."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("CrowdX")
        self.setWindowFlags(QtCore.Qt.Window)
        self.resize(480, 640)

        self.transfer_manager = skin_transfer.SkinTransfer()
        self.mapping_path = None
        self.maya_skeleton_path = None
        self.crowd_namespace = None

        config_path = _get_crowdx_config_path()
        self.config_path = config_path
        self.mapping_loader = mapping_loader.MappingLoader(config_path)
        self.skeleton_loader = skeleton_loader.SkeletonLoader(config_path)

        self.setStyleSheet(THEME_STYLESHEET)

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        self._build_ui(central)

    # ── UI construction ──────────────────────────────────────────────────────

    def _build_ui(self, parent):
        parent.setStyleSheet("QWidget { background-color: #2D2D2D; color: #e2e8f0; }")

        root = QtWidgets.QVBoxLayout(parent)
        root.setSpacing(8)
        root.setContentsMargins(8, 8, 8, 8)

        # Banner
        if _BANNER_AVAILABLE:
            banner = _BannerBase(
                "CrowdX",
                icon_filename="rigX_icon_crowdx.png",
                gradient_colors=_GRADIENT,
                icon_search_paths=_crowdx_icon_search_paths(),
            )
        else:
            banner = _FallbackBanner()
        root.addWidget(banner)

        # Scroll area for all content below the banner
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea { background-color: #2D2D2D; border: none; }")
        root.addWidget(scroll)

        content = QtWidgets.QWidget()
        content.setStyleSheet("background-color: #2D2D2D;")
        scroll.setWidget(content)

        layout = QtWidgets.QVBoxLayout(content)
        layout.setSpacing(10)
        layout.setContentsMargins(8, 8, 8, 8)

        self.mapping_loader.refresh()
        self.skeleton_loader.refresh()

        layout.addWidget(self._build_assets_group())
        layout.addWidget(self._build_snap_group())
        layout.addWidget(self._build_transfer_group())
        layout.addStretch()

    def _build_assets_group(self) -> QtWidgets.QGroupBox:
        group = QtWidgets.QGroupBox("ASSETS")
        group.setStyleSheet(_GROUP_STYLE)
        gl = QtWidgets.QVBoxLayout(group)
        gl.setSpacing(8)
        gl.setContentsMargins(10, 14, 10, 10)

        # Mapping row
        row_m = QtWidgets.QHBoxLayout()
        lbl_m = QtWidgets.QLabel("Mapping")
        lbl_m.setStyleSheet(_LABEL_FIELD)
        lbl_m.setFixedWidth(72)
        self.mapping_combo = QtWidgets.QComboBox()
        self.mapping_combo.currentTextChanged.connect(self.on_mapping_changed)
        self._populate_mapping_combo(self.mapping_combo, self.on_mapping_changed)
        row_m.addWidget(lbl_m)
        row_m.addWidget(self.mapping_combo, 1)
        gl.addLayout(row_m)

        # Skeleton row
        row_s = QtWidgets.QHBoxLayout()
        lbl_s = QtWidgets.QLabel("Skeleton")
        lbl_s.setStyleSheet(_LABEL_FIELD)
        lbl_s.setFixedWidth(72)
        self.skeleton_combo = QtWidgets.QComboBox()
        self.skeleton_combo.currentTextChanged.connect(self.on_skeleton_changed)
        self._populate_skeleton_combo(self.skeleton_combo, self.on_skeleton_changed)
        row_s.addWidget(lbl_s)
        row_s.addWidget(self.skeleton_combo, 1)
        gl.addLayout(row_s)

        # Refresh button
        row_r = QtWidgets.QHBoxLayout()
        row_r.addStretch()
        refresh_btn = QtWidgets.QPushButton("  Refresh Config")
        refresh_btn.setStyleSheet(_BTN_SECONDARY)
        refresh_btn.setIcon(QtWidgets.QApplication.style().standardIcon(
            QtWidgets.QStyle.SP_BrowserReload))
        refresh_btn.setToolTip("Rescan config/mappings and config/skeletons for new files")
        refresh_btn.clicked.connect(self.refresh_config)
        row_r.addWidget(refresh_btn)
        gl.addLayout(row_r)

        return group

    def _build_snap_group(self) -> QtWidgets.QGroupBox:
        group = QtWidgets.QGroupBox("SKELETON SNAP")
        group.setStyleSheet(_GROUP_STYLE)
        gl = QtWidgets.QVBoxLayout(group)
        gl.setSpacing(8)
        gl.setContentsMargins(10, 14, 10, 10)

        desc = QtWidgets.QLabel("Import and snap the crowd skeleton to matching scene joints.")
        desc.setStyleSheet(_LABEL_DIM)
        desc.setWordWrap(True)
        gl.addWidget(desc)

        row = QtWidgets.QHBoxLayout()
        row.addStretch()
        self.snap_btn = QtWidgets.QPushButton("Run Skeleton Snap")
        self.snap_btn.setStyleSheet(_BTN_PRIMARY)
        self.snap_btn.setMinimumWidth(160)
        self.snap_btn.clicked.connect(self.run_skeleton_snap)
        row.addWidget(self.snap_btn)
        gl.addLayout(row)

        return group

    def _build_transfer_group(self) -> QtWidgets.QGroupBox:
        group = QtWidgets.QGroupBox("JOINT SKIN TRANSFER")
        group.setStyleSheet(_GROUP_STYLE)
        gl = QtWidgets.QVBoxLayout(group)
        gl.setSpacing(8)
        gl.setContentsMargins(10, 14, 10, 10)

        # Target meshes
        meshes_cap = QtWidgets.QLabel("TARGET MESHES")
        meshes_cap.setStyleSheet(_LABEL_CAP)
        gl.addWidget(meshes_cap)

        self.mesh_list = QtWidgets.QListWidget()
        self.mesh_list.setFixedHeight(100)
        self.mesh_list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.mesh_list.setStyleSheet("""
            QListWidget {
                background-color: #232323;
                color: #dddddd;
                border: 1px solid #484848;
                border-radius: 4px;
                outline: none;
            }
            QListWidget::item { padding: 3px 6px; }
            QListWidget::item:selected { background-color: #2d6a4f; color: #ffffff; }
            QListWidget::item:hover    { background-color: #333333; }
        """)
        gl.addWidget(self.mesh_list)

        mesh_row = QtWidgets.QHBoxLayout()
        mesh_row.setSpacing(6)

        add_btn = QtWidgets.QPushButton("+ Add Selected")
        add_btn.setStyleSheet(_BTN_SECONDARY)
        add_btn.setToolTip("Add mesh shapes from the current viewport selection")
        add_btn.clicked.connect(self.add_selected_mesh)

        remove_btn = QtWidgets.QPushButton("Remove")
        remove_btn.setStyleSheet(_BTN_SECONDARY)
        remove_btn.clicked.connect(self.remove_selected_meshes)

        clear_btn = QtWidgets.QPushButton("Clear All")
        clear_btn.setStyleSheet(_BTN_SECONDARY)
        clear_btn.clicked.connect(self.clear_meshes_and_log)

        mesh_row.addWidget(add_btn)
        mesh_row.addWidget(remove_btn)
        mesh_row.addWidget(clear_btn)
        mesh_row.addStretch()
        gl.addLayout(mesh_row)

        # Divider
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.HLine)
        sep.setStyleSheet("QFrame { color: #484848; }")
        gl.addWidget(sep)

        # Transfer log
        log_cap = QtWidgets.QLabel("TRANSFER LOG")
        log_cap.setStyleSheet(_LABEL_CAP)
        gl.addWidget(log_cap)

        self.log_display = QtWidgets.QTextEdit()
        self.log_display.setReadOnly(True)
        self.log_display.setFixedHeight(130)
        self.log_display.setStyleSheet("""
            QTextEdit {
                background-color: #1a1a1a;
                color: #cccccc;
                border: 1px solid #484848;
                border-radius: 4px;
                font-family: 'Consolas', 'Courier New', monospace;
                font-size: 11px;
                padding: 4px;
            }
        """)
        gl.addWidget(self.log_display)

        # Transfer buttons
        btn_row = QtWidgets.QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch()

        self.transfer_selected_btn = QtWidgets.QPushButton("Transfer Selected")
        self.transfer_selected_btn.setStyleSheet(_BTN_SECONDARY)
        self.transfer_selected_btn.clicked.connect(self.run_transfer_selected)

        self.transfer_btn = QtWidgets.QPushButton("Transfer All")
        self.transfer_btn.setStyleSheet(_BTN_PRIMARY)
        self.transfer_btn.setMinimumWidth(120)
        self.transfer_btn.clicked.connect(self.run_transfer_all)

        btn_row.addWidget(self.transfer_selected_btn)
        btn_row.addWidget(self.transfer_btn)
        gl.addLayout(btn_row)

        # T-Pose and Cleanup buttons — separate row, visually distinct
        cleanup_row = QtWidgets.QHBoxLayout()
        cleanup_row.addStretch()

        self.tpose_btn = QtWidgets.QPushButton("Set T-Pose")
        self.tpose_btn.setStyleSheet(_BTN_TPOSE)
        self.tpose_btn.setMinimumWidth(120)
        self.tpose_btn.setToolTip(
            "Open the T-Pose dialog to rotate arm joints to specified values."
        )
        self.tpose_btn.clicked.connect(self.run_tpose)
        cleanup_row.addWidget(self.tpose_btn)

        self.cleanup_btn = QtWidgets.QPushButton("Crowd Cleanup")
        self.cleanup_btn.setStyleSheet(_BTN_CLEANUP)
        self.cleanup_btn.setMinimumWidth(140)
        self.cleanup_btn.setToolTip(
            "Organize the Maya outliner into the standard crowd hierarchy:\n"
            "  <asset_name>\n"
            "      rig    (crowd skeleton)\n"
            "      model  (transferred meshes)\n"
            "Then run standard cleanup: unknown nodes, unused nodes,\n"
            "references, and display layers."
        )
        self.cleanup_btn.clicked.connect(self.run_cleanup)
        cleanup_row.addWidget(self.cleanup_btn)
        gl.addLayout(cleanup_row)

        return group

    # ── Combo helpers ─────────────────────────────────────────────────────────

    def _populate_combo(self, combo, items, default_name, on_changed, preserve=None, empty_label="None found"):
        selection = preserve if preserve is not None else combo.currentText()
        combo.blockSignals(True)
        combo.clear()
        if items:
            combo.addItems(items)
            if selection and selection in items:
                combo.setCurrentText(selection)
            elif default_name:
                idx = combo.findText(default_name)
                if idx >= 0:
                    combo.setCurrentIndex(idx)
            on_changed(combo.currentText())
        else:
            combo.addItem(empty_label)
        combo.blockSignals(False)

    def _populate_mapping_combo(self, combo, on_changed, preserve=None):
        self._populate_combo(
            combo,
            self.mapping_loader.get_available_mappings(),
            self.mapping_loader.get_default_mapping_name(),
            on_changed,
            preserve=preserve,
            empty_label="No mappings found",
        )

    def _populate_skeleton_combo(self, combo, on_changed, preserve=None):
        self._populate_combo(
            combo,
            self.skeleton_loader.get_available_skeletons(),
            self.skeleton_loader.get_default_skeleton_name(),
            on_changed,
            preserve=preserve,
            empty_label="No skeletons found",
        )

    def refresh_config(self):
        """Rescan config folders and repopulate mapping and skeleton dropdowns."""
        mapping_selection = self.mapping_combo.currentText()
        skeleton_selection = self.skeleton_combo.currentText()

        self.mapping_loader.refresh()
        self.skeleton_loader.refresh()
        self._populate_mapping_combo(self.mapping_combo, self.on_mapping_changed, preserve=mapping_selection)
        self._populate_skeleton_combo(self.skeleton_combo, self.on_skeleton_changed, preserve=skeleton_selection)

        mapping_count = len(self.mapping_loader.get_available_mappings())
        skeleton_count = len(self.skeleton_loader.get_available_skeletons())
        mappings  = ", ".join(self.mapping_loader.get_available_mappings())  or "none"
        skeletons = ", ".join(self.skeleton_loader.get_available_skeletons()) or "none"
        self.log_display.append("✓ Refreshed config")
        self.log_display.append(f"  Mappings  ({mapping_count}): {mappings}")
        self.log_display.append(f"  Skeletons ({skeleton_count}): {skeletons}")

    # ── Event handlers ────────────────────────────────────────────────────────

    def _get_crowd_namespace(self):
        if self.crowd_namespace:
            return self.crowd_namespace
        if self.maya_skeleton_path:
            return skeleton_snap.namespace_from_skeleton_path(self.maya_skeleton_path)
        return None

    def on_mapping_changed(self, mapping_name: str):
        if mapping_name and mapping_name != "No mappings found":
            file_path = self.mapping_loader.available_mappings.get(mapping_name)
            if file_path:
                self.mapping_path = file_path

    def on_skeleton_changed(self, skeleton_name: str):
        if skeleton_name and skeleton_name != "No skeletons found":
            file_path = self.skeleton_loader.available_skeletons.get(skeleton_name)
            if file_path:
                self.maya_skeleton_path = file_path
                self.crowd_namespace = skeleton_snap.namespace_from_skeleton_path(file_path)

    # ── Mesh list ─────────────────────────────────────────────────────────────

    def _meshes_from_viewport_selection(self):
        import maya.cmds as cmds
        import re
        selection = cmds.ls(selection=True, long=False) or []
        if not selection:
            return []
        meshes = []
        seen = set()
        expanded = cmds.filterExpand(selection, selectionMask=12, expand=True) or []
        candidates = list(dict.fromkeys(selection + expanded))
        for obj in candidates:
            if re.search(r"Orig\d*$", obj):
                continue
            try:
                node_type = cmds.nodeType(obj)
            except Exception:
                continue
            if node_type == "mesh":
                if obj not in seen:
                    seen.add(obj)
                    meshes.append(obj)
                continue
            shapes = cmds.listRelatives(obj, shapes=True, type="mesh", fullPath=False) or []
            for shape in shapes:
                if re.search(r"Orig\d*$", shape):
                    continue
                if shape not in seen:
                    seen.add(shape)
                    meshes.append(shape)
        return meshes

    def add_selected_mesh(self):
        meshes = self._meshes_from_viewport_selection()
        if not meshes:
            self.log_display.append("Error: No mesh selected in viewport")
            self.log_display.append("Tip: Select one or more mesh objects in the viewport or outliner")
            return
        added = 0
        for mesh in meshes:
            if not self.mesh_list.findItems(mesh, QtCore.Qt.MatchExactly):
                self.mesh_list.addItem(mesh)
                self.log_display.append(f"✓ Added: {mesh}")
                added += 1
        if added:
            self.log_display.append(f"✓ Added {added} mesh(es) — total: {self.mesh_list.count()}")
        else:
            self.log_display.append("⊘ No new meshes added (already in list)")

    def remove_selected_meshes(self):
        selected_items = self.mesh_list.selectedItems()
        if not selected_items:
            self.log_display.append("Error: No meshes selected in the list")
            return
        for item in selected_items:
            self.mesh_list.takeItem(self.mesh_list.row(item))
        self.log_display.append(f"✓ Removed {len(selected_items)} mesh(es)")

    def clear_meshes_and_log(self):
        self.mesh_list.clear()
        self.log_display.clear()

    def _get_list_meshes(self, selected_only=False):
        if selected_only:
            items = self.mesh_list.selectedItems()
            return [item.text() for item in items] if items else []
        return [self.mesh_list.item(i).text() for i in range(self.mesh_list.count())]

    # ── Transfer ──────────────────────────────────────────────────────────────

    def run_transfer_selected(self):
        meshes = self._get_list_meshes(selected_only=True)
        if not meshes:
            self.log_display.append("❌ Select one or more meshes in the list to transfer")
            return
        self.run_transfer(meshes)

    def run_transfer_all(self):
        meshes = self._get_list_meshes(selected_only=False)
        if not meshes:
            self.log_display.append("❌ Please add at least one target mesh")
            self.log_display.append("   1. Select mesh(es) in the viewport")
            self.log_display.append("   2. Click '+ Add Selected'")
            return
        self.run_transfer(meshes)

    def run_transfer(self, meshes=None):
        import maya.cmds as cmds

        if not self.mapping_path:
            self.log_display.append("❌ Please select a mapping")
            return
        if meshes is None:
            meshes = self._get_list_meshes(selected_only=False)
        if not meshes:
            self.log_display.append("❌ No meshes to transfer")
            return

        self.log_display.clear()
        crowd_ns = self._get_crowd_namespace()
        if crowd_ns:
            self.log_display.append(f"Namespace: {crowd_ns}")
        self.log_display.append(f"Starting transfer on {len(meshes)} mesh(es)...")

        try:
            mapping = self.mapping_loader.load_for_skin_transfer(self.mapping_path)
            if not mapping:
                self.log_display.append("❌ Mapping file is empty or invalid")
                return

            self.transfer_manager.load_mapping(mapping)
            self.log_display.append(f"✓ Loaded {len(mapping)} joint mappings")
            self.log_display.append("")

            invalid_meshes = [m for m in meshes if not cmds.objExists(m)]
            if invalid_meshes:
                self.log_display.append(f"⚠ {len(invalid_meshes)} mesh(es) not found in scene:")
                for m in invalid_meshes:
                    self.log_display.append(f"  - {m}")
                meshes = [m for m in meshes if m not in invalid_meshes]
                self.log_display.append("")

            if not meshes:
                self.log_display.append("❌ No valid meshes to transfer")
                return

            results = {}
            for mesh in meshes:
                try:
                    successful, failed = self.transfer_manager.transfer_skin_with_normalization(
                        mesh, verbose=True, dest_namespace=crowd_ns,
                    )
                    results[mesh] = (successful, failed)
                except skin_transfer.SkinTransferError as e:
                    self.log_display.append(f"  Skipping '{mesh}': {e}")
                    results[mesh] = (0, len(self.transfer_manager.mapping))

            total_ok  = sum(r[0] for r in results.values())
            total_err = sum(r[1] for r in results.values())
            self.log_display.append("")
            self.log_display.append("=" * 48)
            self.log_display.append("✅ Transfer Complete!")
            self.log_display.append(f"   ✓ Successful : {total_ok}")
            self.log_display.append(f"   ✗ Failed     : {total_err}")
            self.log_display.append("=" * 48)

        except skin_transfer.SkinTransferError as e:
            self.log_display.append(f"❌ {e}")
        except Exception as e:
            self.log_display.append(f"❌ Unexpected error: {e}")
            import traceback
            self.log_display.append(traceback.format_exc())

    # ── T-Pose ────────────────────────────────────────────────────────────────

    def run_tpose(self):
        crowd_ns = self._get_crowd_namespace()
        dlg = TposeDialog(crowd_ns, parent=self)
        dlg.exec_()

    # ── Crowd cleanup ─────────────────────────────────────────────────────────

    def run_cleanup(self):
        """
        Full crowd scene cleanup:
          1. Build outliner  → <asset_name> / rig + model
          2. Parent crowd skeleton under rig, transferred meshes under model
          3. Move stray root nodes under asset group
          4. Delete unknown nodes
          5. Delete unused shading nodes (MLdeleteUnused)
          6. Remove references
          7. Delete display layers (except defaultLayer)
        """
        meshes = self._get_list_meshes(selected_only=False)
        crowd_ns = self._get_crowd_namespace()

        self.log_display.append("")
        self.log_display.append("=" * 48)
        self.log_display.append("  CROWD CLEANUP")
        self.log_display.append("=" * 48)

        try:
            log_lines = crowd_cleanup.run_crowd_cleanup(crowd_ns or "", meshes)
            for line in log_lines:
                self.log_display.append(line)
        except Exception as e:
            import traceback
            self.log_display.append(f"Error: {e}")
            self.log_display.append(traceback.format_exc())
            return

        self.log_display.append("")
        self.log_display.append("Cleanup complete.")

    # ── Skeleton snap ─────────────────────────────────────────────────────────

    def run_skeleton_snap(self):
        if not self.mapping_path:
            QtWidgets.QMessageBox.warning(self, "Missing File", "Please select a mapping file.")
            return
        if not self.maya_skeleton_path:
            QtWidgets.QMessageBox.warning(self, "Missing File", "Please select a Maya skeleton file.")
            return
        try:
            success_log, skipped_log, crowd_ns = skeleton_snap.import_and_snap_skeleton_with_namespace(
                self.mapping_path, self.maya_skeleton_path,
            )
            if crowd_ns:
                self.crowd_namespace = crowd_ns
            QtWidgets.QMessageBox.information(
                self, "Skeleton Snap Complete",
                f"Successfully snapped {len(success_log)} joints.\n"
                f"Skipped {len(skipped_log)} joints.\n"
                f"Namespace: {crowd_ns or 'n/a'}\n\n"
                "Check Script Editor for the full report.",
            )
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", f"Skeleton snap failed:\n{str(e)}")


# ── T-Pose Dialog ────────────────────────────────────────────────────────────

class TposeDialog(QtWidgets.QDialog):
    """
    Dialog for setting joint rotations to achieve a T-pose.
    Displays a table of arm joints with editable RX / RY / RZ fields.
    """

    _HEADER_STYLE = "color:#aaaaaa; font-size:11px; padding:4px 0;"
    _TABLE_STYLE = """
        QTableWidget {
            background-color: #2a2a2a;
            color: #dddddd;
            gridline-color: #3a3a3a;
            border: 1px solid #484848;
            border-radius: 4px;
        }
        QTableWidget::item { padding: 4px 8px; }
        QTableWidget::item:selected { background-color: #2d6a4f; }
        QHeaderView::section {
            background-color: #333333;
            color: #aaaaaa;
            border: none;
            padding: 4px 8px;
            font-size: 11px;
        }
        QLineEdit {
            background-color: #1e1e1e;
            color: #dddddd;
            border: 1px solid #484848;
            border-radius: 2px;
            padding: 2px 4px;
        }
    """

    def __init__(self, crowd_namespace=None, parent=None):
        super().__init__(parent)
        self.crowd_namespace = crowd_namespace
        self.setWindowTitle("Set T-Pose")
        self.setMinimumWidth(500)
        self.setStyleSheet(
            "QDialog { background-color: #1e1e1e; color: #dddddd; }"
            + _BTN_PRIMARY.replace("QPushButton", "QPushButton#apply_btn")
            + _BTN_SECONDARY
        )
        self._build_ui()

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        lbl = QtWidgets.QLabel(
            "Edit rotation values for each joint, then click Apply.\n"
            "Use 'Get from Scene' to read the current values first."
        )
        lbl.setStyleSheet(self._HEADER_STYLE)
        layout.addWidget(lbl)

        self.table = QtWidgets.QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Joint", "RX", "RY", "RZ"])
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        for col in (1, 2, 3):
            self.table.horizontalHeader().setSectionResizeMode(col, QtWidgets.QHeaderView.Fixed)
            self.table.setColumnWidth(col, 80)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setStyleSheet(self._TABLE_STYLE)
        self.table.setMinimumHeight(220)
        layout.addWidget(self.table)

        self._populate_table(tpose_module.DEFAULT_ARM_JOINTS)

        # Row management buttons
        row_btns = QtWidgets.QHBoxLayout()
        add_btn = QtWidgets.QPushButton("+ Add Joint")
        add_btn.setStyleSheet(_BTN_SECONDARY)
        add_btn.clicked.connect(self._add_row)
        remove_btn = QtWidgets.QPushButton("- Remove Selected")
        remove_btn.setStyleSheet(_BTN_SECONDARY)
        remove_btn.clicked.connect(self._remove_selected)
        scene_btn = QtWidgets.QPushButton("Get from Scene")
        scene_btn.setStyleSheet(_BTN_SECONDARY)
        scene_btn.setToolTip("Read current rotation values from scene for all listed joints")
        scene_btn.clicked.connect(self._get_from_scene)
        row_btns.addWidget(add_btn)
        row_btns.addWidget(remove_btn)
        row_btns.addStretch()
        row_btns.addWidget(scene_btn)
        layout.addLayout(row_btns)

        # Status label
        self.status_lbl = QtWidgets.QLabel("")
        self.status_lbl.setStyleSheet("color:#aaaaaa; font-size:11px;")
        layout.addWidget(self.status_lbl)

        # Apply / Close
        action_btns = QtWidgets.QHBoxLayout()
        action_btns.addStretch()
        close_btn = QtWidgets.QPushButton("Close")
        close_btn.setStyleSheet(_BTN_SECONDARY)
        close_btn.clicked.connect(self.reject)
        apply_btn = QtWidgets.QPushButton("Apply T-Pose")
        apply_btn.setObjectName("apply_btn")
        apply_btn.setStyleSheet(_BTN_PRIMARY)
        apply_btn.setMinimumWidth(120)
        apply_btn.clicked.connect(self._apply)
        action_btns.addWidget(close_btn)
        action_btns.addWidget(apply_btn)
        layout.addLayout(action_btns)

    def _populate_table(self, entries):
        self.table.setRowCount(0)
        for entry in entries:
            self._insert_row(
                entry.get("joint", ""),
                entry.get("rx", 0.0),
                entry.get("ry", 0.0),
                entry.get("rz", 0.0),
            )

    def _insert_row(self, joint="", rx=0.0, ry=0.0, rz=0.0):
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QtWidgets.QTableWidgetItem(str(joint)))
        for col, val in ((1, rx), (2, ry), (3, rz)):
            item = QtWidgets.QTableWidgetItem(f"{val:.3f}")
            item.setTextAlignment(QtCore.Qt.AlignCenter)
            self.table.setItem(row, col, item)

    def _add_row(self):
        self._insert_row("", 0.0, 0.0, 0.0)
        self.table.scrollToBottom()
        self.table.editItem(self.table.item(self.table.rowCount() - 1, 0))

    def _remove_selected(self):
        rows = sorted(
            {idx.row() for idx in self.table.selectedIndexes()}, reverse=True
        )
        for row in rows:
            self.table.removeRow(row)

    def _read_table(self):
        entries = []
        for row in range(self.table.rowCount()):
            joint_item = self.table.item(row, 0)
            joint = joint_item.text().strip() if joint_item else ""
            if not joint:
                continue
            def _val(col):
                item = self.table.item(row, col)
                try:
                    return float(item.text()) if item else 0.0
                except ValueError:
                    return 0.0
            entries.append({"joint": joint, "rx": _val(1), "ry": _val(2), "rz": _val(3)})
        return entries

    def _get_from_scene(self):
        entries = self._read_table()
        if not entries:
            self.status_lbl.setText("No joints in table.")
            return
        names = [e["joint"] for e in entries]
        updated = tpose_module.get_current_rotations(names, self.crowd_namespace)
        self._populate_table(updated)
        self.status_lbl.setText(f"Read rotations for {len(updated)} joints from scene.")

    def _apply(self):
        entries = self._read_table()
        if not entries:
            self.status_lbl.setText("Nothing to apply.")
            return
        log = tpose_module.set_tpose(entries, self.crowd_namespace)
        ok = sum(1 for l in log if l.strip().startswith("OK"))
        skipped = sum(1 for l in log if "SKIP" in l)
        for line in log:
            print(line)
        self.status_lbl.setText(
            f"Applied: {ok} joint(s)"
            + (f"  |  Skipped: {skipped}" if skipped else "")
        )


# ── Entry point ───────────────────────────────────────────────────────────────

def show_crowdx_window():
    """Show the CrowdX window parented to Maya's main window."""
    import maya.OpenMayaUI as omui
    from shiboken2 import wrapInstance

    maya_main = wrapInstance(int(omui.MQtUtil.mainWindow()), QtWidgets.QWidget)

    global crowdx_window
    if "crowdx_window" in globals() and crowdx_window is not None:
        try:
            crowdx_window.close()
        except Exception:
            pass

    crowdx_window = CrowdXWindow(parent=maya_main)
    crowdx_window.show()
    return crowdx_window
