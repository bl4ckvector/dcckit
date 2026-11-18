"""
RigX Finalize Tool – UI only.

Qt windows for the main Finalize tool (RigXFinalizeUI) and Asset Rename dialog.
Business logic lives in ui_core.rigx_finalize; callbacks use late imports to avoid circular imports.
"""

import os
import sys
import importlib
import pkgutil

import maya.cmds as cmds

try:
    import maya.OpenMayaUI as omui
    from shiboken2 import wrapInstance
    MAYA_AVAILABLE = True
except ImportError:
    MAYA_AVAILABLE = False

from PySide2 import QtWidgets, QtCore, QtGui

from rigging_pipeline.io.rigx_theme import THEME_STYLESHEET
from rigging_pipeline.io.rigx_ui_banner import Banner
from rigging_pipeline.utils.utils_job import get_job_info


def discover_finalizers():
    """
    Return a tuple of two dicts:

      (  { module_name: finalize_func, ... },
         { display_name: finalize_func, ... }  )

    - module_name    e.g. "charA_finalize"
    - display_name   e.g. "charA" (module_name without "_finalize")
    """
    show_name = os.environ.get("RIGX_SHOW") or get_job_info()
    if not show_name:
        raise RuntimeError("No show detected; cannot discover finalizers.")

    import rigging_pipeline
    rig_pkg_dir = os.path.dirname(rigging_pipeline.__file__)

    repo_root = os.path.abspath(os.path.join(rig_pkg_dir, "..", ".."))

    finalize_dir = os.path.join(repo_root, "shows", show_name, "finalize")
    if not os.path.isdir(finalize_dir):
        raise RuntimeError(f"No finalize folder found at:\n  {finalize_dir}")

    parent_of_shows = os.path.join(repo_root, "shows")
    if parent_of_shows not in sys.path:
        sys.path.insert(0, parent_of_shows)

    by_module = {}
    by_display = {}
    pkg_name = f"{show_name}.finalize"
    for finder, module_name, ispkg in pkgutil.iter_modules([finalize_dir]):
        full_mod = f"{pkg_name}.{module_name}"
        try:
            mod = importlib.import_module(full_mod)
        except ImportError as e:
            print(f"⚠️ Could not import {full_mod}: {e}")
            continue

        if hasattr(mod, "finalize"):
            func = mod.finalize
            by_module[module_name] = func

            if module_name.lower().endswith("_finalize"):
                display = module_name[: -len("_finalize")]
            else:
                display = module_name
            by_display[display] = func

    return by_module, by_display


def discover_shows():
    """
    Discover all available show folders in src/shows/.
    
    Returns:
        list: List of show names (folder names)
    """
    try:
        import rigging_pipeline
        rig_pkg_dir = os.path.dirname(rigging_pipeline.__file__)
        # rigging_pipeline is at: src/rigging_pipeline
        # Go up 1 level to src, then look for shows
        src_dir = os.path.dirname(rig_pkg_dir)
        shows_dir = os.path.join(src_dir, "shows")
        
        if not os.path.isdir(shows_dir):
            print(f"⚠️ Shows directory not found at: {shows_dir}")
            return []
        
        shows = []
        for item in os.listdir(shows_dir):
            item_path = os.path.join(shows_dir, item)
            if os.path.isdir(item_path) and not item.startswith('.'):
                shows.append(item)
        
        return sorted(shows)
    except Exception as e:
        print(f"❌ Error discovering shows: {e}")
        import traceback
        traceback.print_exc()
        return []


def discover_show_scripts(show_name):
    """
    Discover all Python scripts in a specific show folder.
    
    Args:
        show_name: Show folder name (e.g., 'A6', 'Kantara')
    
    Returns:
        list: List of Python script names (without .py extension)
    """
    try:
        import rigging_pipeline
        rig_pkg_dir = os.path.dirname(rigging_pipeline.__file__)
        # rigging_pipeline is at: src/rigging_pipeline
        # Go up 1 level to src, then look for shows
        src_dir = os.path.dirname(rig_pkg_dir)
        show_dir = os.path.join(src_dir, "shows", show_name)
        
        if not os.path.isdir(show_dir):
            print(f"DEBUG: Show directory not found at: {show_dir}")
            return []
        
        scripts = []
        for item in os.listdir(show_dir):
            if item.endswith('.py') and not item.startswith('_'):
                script_name = item[:-3]  # Remove .py extension
                scripts.append(script_name)
        
        return sorted(scripts)
    except Exception as e:
        print(f"⚠️ Error discovering scripts for '{show_name}': {e}")
        return []


def maya_main_window():
    """Get Maya's main window as a QWidget."""
    if not MAYA_AVAILABLE:
        return None
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QWidget)


class RigXFinalizeUI(QtWidgets.QMainWindow):
    """RigX Finalize Tool UI – layout and widgets only; logic in ui_core.rigx_finalize."""

    def __init__(self, parent=None):
        super().__init__(parent or maya_main_window())
        self.setStyleSheet(THEME_STYLESHEET)
        self.setWindowTitle("RigX Finalize")
        self.setWindowFlags(QtCore.Qt.Window)
        self.resize(450, 400)
        self.setMinimumHeight(600)

        central_widget = QtWidgets.QWidget()
        self.setCentralWidget(central_widget)
        self._build_ui(central_widget)

    def _build_ui(self, parent_widget):
        """Build the UI layout."""
        layout = QtWidgets.QVBoxLayout(parent_widget)
        layout.setSpacing(8)
        layout.setContentsMargins(8, 8, 8, 8)

        parent_widget.setStyleSheet("""
            QWidget {
                background-color: #2D2D2D;
                color: #e2e8f0;
            }
        """)

        banner = Banner("RigX Finalize", "rigX_icon_finalize.png")
        layout.addWidget(banner)

        # =================== TOOLS TAB ===================
        tools_tab_widget = QtWidgets.QTabWidget()
        tools_tab_widget.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #666666; border-radius: 6px; }
            QTabBar::tab {
                background-color: #2D2D2D;
                color: #cccccc;
                padding: 8px 14px;
                border: 1px solid #555555;
                border-bottom: none;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
            }
            QTabBar::tab:selected {
                background-color: #4A4A4A;
                color: #e2e8f0;
            }
        """)

        tools_tab = QtWidgets.QWidget()
        tools_tab_layout = QtWidgets.QVBoxLayout(tools_tab)
        tools_tab_layout.setSpacing(12)
        tools_tab_layout.setContentsMargins(12, 12, 12, 12)
        tools_tab_layout.setAlignment(QtCore.Qt.AlignTop)

        script_runner_tab = QtWidgets.QWidget()
        script_runner_tab_layout = QtWidgets.QVBoxLayout(script_runner_tab)
        script_runner_tab_layout.setSpacing(12)
        script_runner_tab_layout.setContentsMargins(12, 12, 12, 12)
        script_runner_tab_layout.setAlignment(QtCore.Qt.AlignTop)

        # Add tabs in order: 1) Script Runner, 2) Tools
        tools_tab_widget.addTab(script_runner_tab, "Script Runner")
        tools_tab_widget.addTab(tools_tab, "Tools")

        # Keep the tab height compact for the Script Runner tab, but allow it
        # to grow when Tools is selected (QTabWidget otherwise uses the largest
        # tab content height for all tabs).
        tools_tab_widget.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

        def _update_tab_widget_height():
            current = tools_tab_widget.currentWidget()
            if not current:
                return
            tabbar_h = tools_tab_widget.tabBar().sizeHint().height()
            # Script Runner should stay compact; Tools can be taller.
            idx = tools_tab_widget.currentIndex()
            cap = 600 if idx == 0 else 600
            padding = 8
            h = current.sizeHint().height() + tabbar_h + padding
            tools_tab_widget.setFixedHeight(min(h, cap))

        QtCore.QTimer.singleShot(0, _update_tab_widget_height)
        tools_tab_widget.currentChanged.connect(lambda _: _update_tab_widget_height())

        # Populate tab content
        self._build_script_runner_section(script_runner_tab_layout)

        # =================== ASSET SETUP ===================
        asset_setup_group = QtWidgets.QGroupBox("Asset Setup")
        asset_setup_group.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        asset_setup_group.setStyleSheet("""
            QGroupBox {
                border: 1px solid #666666;
                border-radius: 6px;
                margin-top: 6px;
                padding-top: 6px;
                background-color: #2D2D2D;
                color: #e2e8f0;
                font-weight: bold;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
                color: #cccccc;
            }
        """)
        
        asset_setup_layout = QtWidgets.QVBoxLayout(asset_setup_group)
        asset_setup_layout.setSpacing(10)
        asset_setup_layout.setContentsMargins(12, 12, 12, 12)
        
        # Buttons in horizontal row
        buttons_layout = QtWidgets.QHBoxLayout()
        buttons_layout.setSpacing(8)
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        
        asset_setup_buttons = [
            ("Character Set Creation", "Create character sets structure (main set, AnimSet, DeformSet, GeometrySet)", self._on_create_character_sets),
            ("Control Mapping", "Add controlMapping metadata to global controls based on selection order", self._on_control_mapping),
            ("Asset Rename", "Rename all nodes, groups, and sets in the scene (search and replace)", self._on_asset_rename),
        ]
        
        for btn_label, tooltip, callback in asset_setup_buttons:
            btn = QtWidgets.QPushButton(btn_label)
            btn.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            btn.setMinimumHeight(32)
            btn.setToolTip(tooltip)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #4A4A4A;
                    border: 1px solid #666666;
                    border-radius: 3px;
                    color: #ffffff;
                    padding: 6px 12px;
                    font-weight: bold;
                    font-size: 10px;
                    text-align: center;
                }
                QPushButton:hover {
                    background-color: #454545;
                    border-color: #777777;
                }
                QPushButton:pressed {
                    background-color: #555555;
                }
            """)
            btn.clicked.connect(callback)
            buttons_layout.addWidget(btn)
        
        asset_setup_layout.addLayout(buttons_layout)
        self._asset_setup_frame = asset_setup_group
        tools_tab_layout.addWidget(self._asset_setup_frame)

        # =================== CHARACTER FINALIZE ===================


        # =================== CONTROL SHAPES ===================
        control_shapes_group = QtWidgets.QGroupBox("Control Shapes")
        control_shapes_group.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        control_shapes_group.setStyleSheet("""
            QGroupBox {
                border: 1px solid #666666;
                border-radius: 6px;
                margin-top: 6px;
                padding-top: 6px;
                background-color: #2D2D2D;
                color: #e2e8f0;
                font-weight: bold;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
                color: #cccccc;
                font-weight: bold;
            }
        """)
        control_shapes_layout = QtWidgets.QVBoxLayout(control_shapes_group)
        control_shapes_layout.setSpacing(8)
        control_shapes_layout.setContentsMargins(12, 12, 12, 12)
        buttons_h_layout = QtWidgets.QHBoxLayout()
        buttons_h_layout.setSpacing(8)
        for btn_label, tooltip, callback in [("Import Shapes", "Pick a Maya file with control curves and copy shapes onto matching controls", self._on_control_shapes), ("Extract Shapes", "Extract all control shapes and save to a Maya file", self._on_control_shapes_extract)]:
            btn = QtWidgets.QPushButton(btn_label)
            btn.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            btn.setMinimumHeight(32)
            btn.setToolTip(tooltip)
            btn.setStyleSheet("QPushButton { background-color: #4A4A4A; border: 1px solid #666666; border-radius: 3px; color: #ffffff; padding: 6px 12px; font-weight: bold; font-size: 10px; } QPushButton:hover { background-color: #454545; border-color: #777777; } QPushButton:pressed { background-color: #555555; }")
            btn.clicked.connect(callback)
            buttons_h_layout.addWidget(btn)
        control_shapes_layout.addLayout(buttons_h_layout)
        self._shape_tools_frame = control_shapes_group
        tools_tab_layout.addWidget(self._shape_tools_frame)

        # =================== MODEL & AUDIT ===================
        model_audit_group = QtWidgets.QGroupBox("Model & Audit")
        model_audit_group.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        model_audit_group.setStyleSheet("""
            QGroupBox {
                border: 1px solid #666666;
                border-radius: 6px;
                margin-top: 6px;
                padding-top: 6px;
                background-color: #2D2D2D;
                color: #e2e8f0;
                font-weight: bold;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
                color: #cccccc;
                font-weight: bold;
            }
        """)
        model_audit_layout = QtWidgets.QVBoxLayout(model_audit_group)
        model_audit_layout.setSpacing(8)
        model_audit_layout.setContentsMargins(12, 12, 12, 12)
        buttons_h_layout = QtWidgets.QHBoxLayout()
        buttons_h_layout.setSpacing(8)
        for btn_label, tooltip, callback in [("Rig&Model Audit", "Compare geometry set with published model version", self._on_rig_model_audit), ("meta-Maya config", "Rename LOD geos and parent under metadata hierarchy", self._on_meta_maya_config), ("metaCleanUp", "Rename and organize MetaHuman system groups", self._on_meta_cleanup)]:
            btn = QtWidgets.QPushButton(btn_label)
            btn.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            btn.setMinimumHeight(32)
            btn.setToolTip(tooltip)
            btn.setStyleSheet("QPushButton { background-color: #4A4A4A; border: 1px solid #666666; border-radius: 3px; color: #ffffff; padding: 6px 12px; font-weight: bold; font-size: 10px; } QPushButton:hover { background-color: #454545; border-color: #777777; } QPushButton:pressed { background-color: #555555; }")
            btn.clicked.connect(callback)
            buttons_h_layout.addWidget(btn)
        model_audit_layout.addLayout(buttons_h_layout)
        self._model_audit_frame = model_audit_group
        tools_tab_layout.addWidget(self._model_audit_frame)

        # =================== ADVANCED TOOLS ===================
        advanced_group = QtWidgets.QGroupBox("Advanced Tools")
        advanced_group.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        advanced_group.setStyleSheet("""
            QGroupBox {
                border: 1px solid #666666;
                border-radius: 6px;
                margin-top: 6px;
                padding-top: 6px;
                background-color: #2D2D2D;
                color: #e2e8f0;
                font-weight: bold;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
                color: #cccccc;
                font-weight: bold;
            }
        """)
        advanced_layout = QtWidgets.QVBoxLayout(advanced_group)
        advanced_layout.setSpacing(8)
        advanced_layout.setContentsMargins(12, 12, 12, 12)
        buttons_h_layout = QtWidgets.QHBoxLayout()
        buttons_h_layout.setSpacing(8)
        for btn_label, tooltip, callback in [("MetaHuman Pipeline", "Open MetaHuman Rig Pipeline workflow", self._on_metahuman_pipeline)]:
            btn = QtWidgets.QPushButton(btn_label)
            btn.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            btn.setMinimumHeight(32)
            btn.setToolTip(tooltip)
            btn.setStyleSheet("QPushButton { background-color: #4A4A4A; border: 1px solid #666666; border-radius: 3px; color: #ffffff; padding: 6px 12px; font-weight: bold; font-size: 10px; } QPushButton:hover { background-color: #454545; border-color: #777777; } QPushButton:pressed { background-color: #555555; }")
            btn.clicked.connect(callback)
            buttons_h_layout.addWidget(btn)
        advanced_layout.addLayout(buttons_h_layout)
        self._advanced_frame = advanced_group
        tools_tab_layout.addWidget(self._advanced_frame)

        layout.addWidget(tools_tab_widget)

        # Show Finalizer section (combined from rigx_finalize_ui)
        self._build_show_finalizer_section(tools_tab_layout)

        layout.addStretch()

        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.HLine)
        sep.setFrameShadow(QtWidgets.QFrame.Sunken)
        layout.addWidget(sep)

        button_layout = QtWidgets.QHBoxLayout()
        btn_close = QtWidgets.QPushButton("Close")
        style = QtWidgets.QApplication.instance().style()
        btn_close.setIcon(style.standardIcon(QtWidgets.QStyle.SP_DialogCloseButton))
        btn_close.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #ffffff; border-color: #ffffff; color: #2D2D2D; }
            QPushButton:pressed { background-color: #e0e0e0; border-color: #ffffff; }
        """)
        btn_close.clicked.connect(self.close)
        button_layout.addWidget(btn_close)
        layout.addLayout(button_layout)

    def _on_create_character_sets(self):
        """Create character sets using the same logic as Character Finalize."""
        try:
            cmds.undoInfo(openChunk=True, chunkName="Character Set Creation")
            
            # Get character name for set names
            from rigging_pipeline.utils.utils_job import get_character_name
            character_name = get_character_name()
            main_set_name = f"{character_name}Sets" if character_name else "charHumanSets"
            anim_set_name = f"{character_name}AnimSet" if character_name else "AnimSet"
            deform_set_name = f"{character_name}DeformSet" if character_name else "DeformSet"
            geometry_set_name = f"{character_name}GeometrySet" if character_name else "GeometrySet"
            valid_sets = {main_set_name, anim_set_name, deform_set_name, geometry_set_name}
            
            # Create sets using the same function as Character Finalize
            print("Creating character sets...")
            from rigging_pipeline.tools.ui_backend.rigx_validator.CharacterSet import create_character_sets
            set_result = create_character_sets(include_face_control=False)
            created = set_result.get('created_sets', [])
            renamed = set_result.get('renamed_sets', [])
            if created:
                print(f"✅ Created sets: {', '.join(created)}")
            if renamed:
                for msg in renamed:
                    print(f"✅ {msg}")
            
            # Clean up geometry sets outside our created sets (same logic as Character Finalize)
            print("Cleaning up geometry sets outside our created sets...")
            all_sets_after = set(cmds.ls(sets=True) or [])
            deleted_count = 0
            
            # Find all geometry sets (any set with "GeometrySet" in name)
            all_geometry_sets = []
            for set_name in all_sets_after:
                if "GeometrySet" in set_name:
                    all_geometry_sets.append(set_name)
            
            # For each geometry set, check its parent and decide if it should be deleted
            for geo_set in all_geometry_sets:
                # Find parent sets of this geometry set
                parent_sets = []
                for set_name in all_sets_after:
                    if set_name != geo_set:
                        try:
                            members = cmds.sets(set_name, query=True) or []
                            if geo_set in members:
                                parent_sets.append(set_name)
                        except Exception:
                            pass
                
                # Check if this geometry set is under our main_set_name (correct location)
                is_under_main_set = main_set_name in parent_sets
                
                # Delete if:
                # 1. It's not under main_set_name (wrong parent), OR
                # 2. It's not in valid_sets at all
                should_delete = False
                if geo_set == geometry_set_name:
                    # If it matches our geometry_set_name but is NOT under main_set_name, delete it
                    if not is_under_main_set:
                        should_delete = True
                        print(f"⚠️ Found duplicate '{geo_set}' under wrong parent, will delete")
                elif geo_set not in valid_sets:
                    # If it's a different geometry set and not in valid_sets, delete it
                    should_delete = True
                
                if should_delete:
                    try:
                        # Delete the geometry set first
                        cmds.delete(geo_set)
                        deleted_count += 1
                        print(f"✅ Deleted geometry set: {geo_set}")
                        
                        # Delete parent sets if they're not in our valid character sets
                        for parent_set in parent_sets:
                            if parent_set not in valid_sets:
                                try:
                                    # Check if parent set is now empty
                                    remaining_members = cmds.sets(parent_set, query=True) or []
                                    if not remaining_members:
                                        cmds.delete(parent_set)
                                        deleted_count += 1
                                        print(f"✅ Deleted empty parent set: {parent_set}")
                                except Exception as e:
                                    print(f"⚠️ Could not delete parent set '{parent_set}': {e}")
                    except Exception as e:
                        print(f"⚠️ Could not delete geometry set '{geo_set}': {e}")
            
            if deleted_count > 0:
                print(f"✅ Deleted {deleted_count} geometry set(s) and parent set(s) outside our created sets")
            
            print("✅ Character sets created successfully!")
        except Exception as e:
            cmds.warning(f"Error creating character sets: {str(e)}")
            import traceback
            traceback.print_exc()
        finally:
            cmds.undoInfo(closeChunk=True)

    def _on_control_mapping(self):
        try:
            from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
            tool = RigXUtilityTools()
            tool.run_add_control_mapping_tool()
            print("✅ Control mapping added successfully!")
        except Exception as e:
            cmds.warning(f"Error adding control mapping: {str(e)}")
            import traceback
            traceback.print_exc()

    def _on_asset_rename(self):
        try:
            dialog = AssetRenameDialog(self)
            dialog.exec_()
        except Exception as e:
            cmds.warning(f"Error opening asset rename dialog: {str(e)}")
            import traceback
            traceback.print_exc()

    def _on_control_shapes(self):
        """Open file dialog to pick Maya file with *_EXTRACTED controls, then swap curve shapes."""
        try:
            from rigging_pipeline.tools.ui_core import rigx_finalize
            file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
                self,
                "Select Maya file with control shapes (_EXTRACTED)",
                "",
                "Maya files (*.ma *.mb);;All files (*.*)",
            )
            if not file_path:
                return
            result = rigx_finalize.apply_control_shapes_from_file(file_path)
            swapped = result.get("swapped", 0)
            skipped = result.get("skipped", 0)
            errors = result.get("errors", [])
            msg = f"Swapped {swapped} control shape(s), skipped {skipped}."
            if errors:
                msg += f"\n\nErrors:\n" + "\n".join(errors[:5])
                if len(errors) > 5:
                    msg += f"\n... and {len(errors) - 5} more"
            QtWidgets.QMessageBox.information(self, "Control Shapes", msg)
        except Exception as e:
            cmds.warning(f"Error in Control Shapes: {str(e)}")
            import traceback
            traceback.print_exc()

    def _on_control_shapes_extract(self):
        """Extract all control shapes under AnimSet; save to user path with _EXTRACTED suffix."""
        try:
            from rigging_pipeline.tools.ui_core import rigx_finalize
            file_path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self,
                "Save control shapes (file will be saved with _EXTRACTED suffix)",
                "",
                "Maya ASCII (*.ma);;Maya Binary (*.mb);;All files (*.*)",
            )
            if not file_path:
                return
            result = rigx_finalize.extract_control_shapes_to_file(file_path)
            if result.get("success"):
                QtWidgets.QMessageBox.information(
                    self,
                    "Control Shapes Extract",
                    f"Exported control shapes to:\n{result['path']}",
                )
            else:
                QtWidgets.QMessageBox.warning(
                    self,
                    "Control Shapes Extract",
                    result.get("error", "Export failed."),
                )
        except Exception as e:
            cmds.warning(f"Error in Control Shapes Extract: {str(e)}")
            import traceback
            traceback.print_exc()

    def _on_rig_model_audit(self):
        """Use latest published model metadata.json for audit, or open file dialog as fallback."""
        try:
            from rigging_pipeline.tools.ui_core import rigx_finalize

            file_path = None
            model_version_used = None

            # Resolve asset name and try latest published model metadata
            asset_name = rigx_finalize._get_asset_name()
            if asset_name:
                version_str, metadata_path = rigx_finalize.get_latest_published_model_metadata_json_path(asset_name)
                if metadata_path:
                    file_path = str(metadata_path)
                    model_version_used = version_str

            # Fallback: file dialog if no latest publish found
            if not file_path:
                file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
                    self,
                    "Select JSON file with geometry set data",
                    "",
                    "JSON files (*.json);;All files (*.*)",
                )
            if not file_path:
                return

            result = rigx_finalize.rig_model_audit(file_path)
            if model_version_used is not None:
                result["model_version_used"] = model_version_used
            result["asset_name"] = asset_name
            result["published_path"] = os.path.dirname(file_path)

            if not result.get("success"):
                QtWidgets.QMessageBox.warning(
                    self,
                    "Rig&Model Audit",
                    f"Audit failed:\n{result.get('error', 'Unknown error')}",
                )
                return

            # Show validator-style dialog (parent=None so closing Finalize does not close it)
            dialog = RigModelAuditDialog(parent=None, result=result)
            dialog.show()
            
        except Exception as e:
            cmds.warning(f"Error in Rig&Model Audit: {str(e)}")
            import traceback
            traceback.print_exc()

    def _on_meta_maya_config(self):
        """Rename LOD geos per config and parent under metadata.json hierarchy; use latest metadata or file dialog."""
        try:
            from rigging_pipeline.tools.ui_core import rigx_finalize
            result = rigx_finalize.apply_meta_maya_config(metadata_json_path=None)
            if not result.get("success") and result.get("error"):
                err = result["error"]
                if "No published model metadata" in err or "no metadata path" in err:
                    file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
                        self,
                        "Select metadata.json",
                        "",
                        "JSON files (*.json);;All files (*.*)",
                    )
                    if file_path:
                        result = rigx_finalize.apply_meta_maya_config(metadata_json_path=file_path)
            if not result.get("success"):
                QtWidgets.QMessageBox.warning(
                    self,
                    "meta-Maya config",
                    result.get("error", "Unknown error"),
                )
                return
            dialog = MetaMayaConfigResultDialog(parent=self, result=result)
            dialog.show()
        except Exception as e:
            cmds.warning(f"Error in meta-Maya config: {str(e)}")
            import traceback
            traceback.print_exc()

    def _on_meta_cleanup(self):
        """Rename joints_grp → MetaHumanSystem (under Group), headRig_grp → FacialSystem (under MotionSystem)."""
        try:
            from rigging_pipeline.tools.ui_core import rigx_finalize
            result = rigx_finalize.meta_cleanup()
            if not result.get("success"):
                QtWidgets.QMessageBox.warning(
                    self,
                    "metaCleanUp",
                    result.get("error", "Unknown error"),
                )
                return
            done = result.get("done", [])
            msg = "metaCleanUp completed.\n\n" + "\n".join(done) if done else "metaCleanUp completed."
            QtWidgets.QMessageBox.information(self, "metaCleanUp", msg)
        except Exception as e:
            cmds.warning(f"Error in metaCleanUp: {str(e)}")
            import traceback
            traceback.print_exc()

    def _on_metahuman_pipeline(self):
        """Open the MetaHuman Rig Pipeline window."""
        try:
            from rigging_pipeline.tools.ui.rigx_metahuman_pipeline_ui import launch_metahuman_pipeline
            launch_metahuman_pipeline()
        except Exception as e:
            cmds.warning(f"Error opening MetaHuman Pipeline: {str(e)}")
            import traceback
            traceback.print_exc()

    def _on_asset_finalize(self):
        try:
            from rigging_pipeline.tools.ui_core import rigx_finalize
            rigx_finalize._setup_asset_finalize_attributes()
            print("✅ Asset finalize attributes created successfully!")
        except Exception as e:
            cmds.warning(f"Error setting up asset finalize: {str(e)}")
            import traceback
            traceback.print_exc()

    def _on_character_finalize(self):
        """Run character finalization (backend: run_character_finalize)."""
        try:
            # Get manual asset name from text field if provided
            manual_asset_name = self.manual_asset_name_input.text().strip() if hasattr(self, 'manual_asset_name_input') else ""
            
            from rigging_pipeline.tools.ui_core import rigx_finalize
            result = rigx_finalize.run_character_finalize(manual_asset_name=manual_asset_name if manual_asset_name else None)
            if result.get("success"):
                QtWidgets.QMessageBox.information(
                    self,
                    "Character Finalize",
                    "Character finalize completed.\n\n" + "\n".join(result.get("messages", [])[-15:]),
                )
            else:
                QtWidgets.QMessageBox.warning(
                    self,
                    "Character Finalize",
                    result.get("error", "Unknown error") + "\n\n" + "\n".join(result.get("messages", [])[-10:]),
                )
        except Exception as e:
            cmds.warning("Error during character finalize: {}".format(e))
            import traceback
            traceback.print_exc()
            QtWidgets.QMessageBox.warning(self, "Character Finalize", str(e))

    def _build_script_runner_section(self, parent_layout):
        """Build the Script Runner section with Show dropdown, Script list, and Run button."""
        script_group = QtWidgets.QGroupBox("Script Runner")
        # Allow group to expand with content
        script_group.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        script_group.setMaximumHeight(300)
        script_group.setStyleSheet("""
            QGroupBox {
                border: 1px solid #666666;
                border-radius: 6px;
                margin-top: 6px;
                padding-top: 6px;
                background-color: #2D2D2D;
                color: #e2e8f0;
                font-weight: bold;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
                color: #cccccc;
                font-weight: bold;
            }
        """)

        script_layout = QtWidgets.QVBoxLayout()
        script_layout.setSpacing(10)
        script_layout.setContentsMargins(12, 12, 12, 12)

        # Show selector
        lbl_show = QtWidgets.QLabel("Show:")
        script_layout.addWidget(lbl_show)

        self.script_runner_show_combo = QtWidgets.QComboBox()
        script_layout.addWidget(self.script_runner_show_combo)

        # Script list - with refresh button
        asset_label_layout = QtWidgets.QHBoxLayout()
        asset_label_layout.setContentsMargins(0, 0, 0, 0)
        asset_label_layout.setSpacing(8)
        
        lbl_script = QtWidgets.QLabel("Asset:")
        asset_label_layout.addWidget(lbl_script)
        asset_label_layout.addStretch()
        
        btn_refresh_scripts = QtWidgets.QPushButton("Refresh")
        btn_refresh_scripts.setMaximumWidth(80)
        btn_refresh_scripts.setMinimumHeight(24)
        btn_refresh_scripts.setStyleSheet("""
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #555555;
                border-radius: 3px;
                color: #a0a0a0;
                padding: 4px 8px;
                font-weight: bold;
                font-size: 10px;
            }
            QPushButton:hover { background-color: #454545; color: #ffffff; }
            QPushButton:pressed { background-color: #505050; }
        """)
        btn_refresh_scripts.clicked.connect(self._on_refresh_scripts)
        asset_label_layout.addWidget(btn_refresh_scripts)
        
        script_layout.addLayout(asset_label_layout)

        self.script_runner_list = QtWidgets.QListWidget()
        self.script_runner_list.setMinimumHeight(40)
        self.script_runner_list.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        script_layout.addWidget(self.script_runner_list)

        # NOW connect the signal AFTER script_runner_list exists
        self.script_runner_show_combo.currentTextChanged.connect(self._on_script_runner_show_changed)

        # Run button
        btn_layout = QtWidgets.QHBoxLayout()
        btn_layout.addStretch()

        btn_run_script = QtWidgets.QPushButton("Run Script")
        btn_run_script.setMinimumWidth(110)
        btn_run_script.setMinimumHeight(34)
        btn_run_script.setStyleSheet("""
            QPushButton {
                background-color: #48bb78;
                border: 2px solid #38a169;
                border-radius: 4px;
                color: #ffffff;
                padding: 8px 24px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #38a169; border-color: #2f855a; }
            QPushButton:pressed { background-color: #2f855a; border-color: #276a4d; }
            QPushButton:disabled { background-color: #555555; color: #999999; border-color: #555555; }
        """)
        btn_run_script.clicked.connect(self._on_run_script)
        btn_layout.addWidget(btn_run_script)

        script_layout.addLayout(btn_layout)
        script_group.setLayout(script_layout)
        parent_layout.addWidget(script_group)

        # =================== CHARACTER FINALIZE (in Script Runner tab) ===================
        character_finalize_group = QtWidgets.QGroupBox("Character Finalize")
        character_finalize_group.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        character_finalize_group.setStyleSheet("""
            QGroupBox {
                border: 1px solid #666666;
                border-radius: 6px;
                margin-top: 6px;
                padding-top: 6px;
                background-color: #2D2D2D;
                color: #e2e8f0;
                font-weight: bold;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
                color: #cccccc;
                font-weight: bold;
            }
        """)
        
        character_finalize_layout = QtWidgets.QVBoxLayout(character_finalize_group)
        character_finalize_layout.setSpacing(10)
        character_finalize_layout.setContentsMargins(12, 12, 12, 12)
        
        # Add manual asset name input
        manual_asset_label = QtWidgets.QLabel("Manual Asset Name (optional):")
        manual_asset_label.setStyleSheet("color: #e2e8f0; font-weight: bold;")
        
        self.manual_asset_name_input = QtWidgets.QLineEdit()
        self.manual_asset_name_input.setPlaceholderText("Leave empty to use asset checker output")
        self.manual_asset_name_input.setStyleSheet("""
            QLineEdit {
                background-color: #3d3d3d;
                border: 1px solid #555555;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 6px 8px;
                font-size: 11px;
            }
            QLineEdit:focus {
                border: 1px solid #4a9eff;
                background-color: #2d2d2d;
            }
        """)
        
        character_finalize_layout.addWidget(manual_asset_label)
        character_finalize_layout.addWidget(self.manual_asset_name_input)
        
        btn_character_finalize = QtWidgets.QPushButton("Character Finalize")
        btn_character_finalize.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        btn_character_finalize.setMinimumHeight(36)
        
        # Finalize steps text for tooltip
        finalize_steps_text = (
            "1. Rename top group (charHuman)\n"
            "2. Create sets (charHumanAnimSet, charHumanDeformSet, charHumanGeometrySet)\n"
            "3. Delete legacy sets (AllSet, ControlSet, charHumanSet)\n"
            "4. Rename controls (root_CTRL, main_CTRL, global_CTRL)\n"
            "5. Add control mapping metadata\n"
            "6. Setup model display & display mode\n"
            "7. Create rig group structure\n"
            "8. Biped IK Follow – add parentTo enum (Chest/Root/World) to IKArm_R/L\n"
            "9. Clean up empty groups"
        )
        btn_character_finalize.setToolTip(finalize_steps_text)
        
        btn_character_finalize.setStyleSheet("""
            QPushButton {
                background-color: #48bb78;
                border: 2px solid #38a169;
                border-radius: 4px;
                color: #ffffff;
                padding: 8px 24px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #38a169;
                border-color: #2f855a;
            }
            QPushButton:pressed {
                background-color: #2f855a;
                border-color: #276a4d;
            }
            QPushButton:disabled {
                background-color: #555555;
                color: #999999;
                border-color: #555555;
            }
        """)
        btn_character_finalize.clicked.connect(self._on_character_finalize)
        character_finalize_layout.addWidget(btn_character_finalize)
        
        parent_layout.addWidget(character_finalize_group)

        # Now populate the shows dropdown and scripts list
        try:
            shows = discover_shows()
            if shows:
                self.script_runner_show_combo.addItems(shows)
                print(f"✅ Script Runner: Found {len(shows)} shows")
                # Populate script list for the first show
                self._on_script_runner_show_changed(shows[0])
            else:
                self.script_runner_show_combo.addItem("(No shows found)")
                print("⚠️ Script Runner: No shows found in src/shows/")
        except Exception as e:
            self.script_runner_show_combo.addItem(f"(Error: {str(e)[:40]}...)")
            print(f"❌ Script Runner Error: {e}")
            import traceback
            traceback.print_exc()

    def _on_script_runner_show_changed(self, show_name):
        """Called when the Show dropdown selection changes."""
        self.script_runner_list.clear()
        
        if not show_name:
            return
        
        try:
            scripts = discover_show_scripts(show_name)
            for script in scripts:
                item = QtWidgets.QListWidgetItem(script)
                self.script_runner_list.addItem(item)
        except Exception as e:
            print(f"⚠️ Error discovering scripts for show '{show_name}': {e}")

    def _on_refresh_scripts(self):
        """Refresh the scripts list for the currently selected show."""
        show_name = self.script_runner_show_combo.currentText()
        
        if not show_name:
            QtWidgets.QMessageBox.warning(self, "No show selected", "Please select a show first.")
            return
        
        print(f"🔄 Refreshing scripts for show: {show_name}")
        self.script_runner_list.clear()
        
        try:
            scripts = discover_show_scripts(show_name)
            if scripts:
                for script in scripts:
                    item = QtWidgets.QListWidgetItem(script)
                    self.script_runner_list.addItem(item)
                print(f"✅ Refreshed: Found {len(scripts)} scripts")
            else:
                print(f"⚠️ No scripts found for show '{show_name}'")
        except Exception as e:
            print(f"❌ Error refreshing scripts: {e}")
            import traceback
            traceback.print_exc()

    def _on_run_script(self):
        """Called when the 'Run Script' button is pressed."""
        show_name = self.script_runner_show_combo.currentText()
        selected = self.script_runner_list.selectedItems()
        
        if not show_name:
            QtWidgets.QMessageBox.warning(self, "No show selected", "Please select a show first.")
            return
        
        if not selected:
            QtWidgets.QMessageBox.warning(self, "No script selected", "Please select a asset to run.")
            return

        script_name = selected[0].text()

        try:
            print(f"\n{'='*60}")
            print(f"Running: {show_name} / {script_name}")
            print(f"{'='*60}\n")
            
            from rigging_pipeline.bootstrap import launch_show_script
            launch_show_script(show_name, script_name)
            
            print(f"\n{'='*60}")
            print(f"✅ Script execution complete!")
            print(f"{'='*60}\n")
            
        except Exception as e:
            print(f"\n{'='*60}")
            print(f"❌ Error running script: {e}")
            print(f"{'='*60}\n")
            import traceback
            traceback.print_exc()

    def _build_show_finalizer_section(self, parent_layout):
        """Build the Show Finalizer section with asset list and finalize button."""
        try:
            self.by_module, self.by_display = discover_finalizers()
        except Exception as e:
            # If no show/finalize folder, skip this section
            return

        show_group = QtWidgets.QGroupBox("Show Finalizer")
        show_group.setStyleSheet("""
            QGroupBox {
                border: 1px solid #666666;
                border-radius: 6px;
                margin-top: 6px;
                padding-top: 6px;
                background-color: #2D2D2D;
                color: #e2e8f0;
                font-weight: bold;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
                color: #cccccc;
            }
        """)

        show_layout = QtWidgets.QVBoxLayout()
        show_layout.setSpacing(10)
        show_layout.setContentsMargins(12, 12, 12, 12)

        lbl = QtWidgets.QLabel("Select an asset to finalize:")
        show_layout.addWidget(lbl)

        self.show_finalizer_list = QtWidgets.QListWidget()
        self.show_finalizer_list.setMaximumHeight(120)
        show_layout.addWidget(self.show_finalizer_list)

        lbl2 = QtWidgets.QLabel("Asset name (optional):")
        show_layout.addWidget(lbl2)

        self.show_finalizer_asset_line = QtWidgets.QLineEdit()
        show_layout.addWidget(self.show_finalizer_asset_line)

        btn_layout = QtWidgets.QHBoxLayout()
        btn_layout.addStretch()

        btn_finalize = QtWidgets.QPushButton("Finalize")
        btn_finalize.setStyleSheet("""
            QPushButton {
                background-color: #48bb78;
                border: 2px solid #38a169;
                border-radius: 4px;
                color: #ffffff;
                padding: 8px 16px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #38a169; border-color: #2f855a; }
            QPushButton:pressed { background-color: #2f855a; }
        """)
        btn_finalize.clicked.connect(self._on_show_finalize)
        btn_layout.addWidget(btn_finalize)

        show_layout.addLayout(btn_layout)
        show_group.setLayout(show_layout)
        parent_layout.addWidget(show_group)

        # Populate the list
        for display_name in sorted(self.by_display.keys()):
            item = QtWidgets.QListWidgetItem(display_name)
            self.show_finalizer_list.addItem(item)

    def _on_show_finalize(self):
        """Called when Show Finalizer 'Finalize' button is pressed."""
        selected = self.show_finalizer_list.selectedItems()
        if not selected:
            QtWidgets.QMessageBox.warning(self, "No selection", "Please select an asset to finalize.")
            return

        display_key = selected[0].text()
        func = self.by_display.get(display_key)
        if not func:
            QtWidgets.QMessageBox.critical(self, "Error", f"Cannot find finalizer for '{display_key}'.")
            return

        asset_name = self.show_finalizer_asset_line.text().strip() or None

        try:
            func(asset_name)
            QtWidgets.QMessageBox.information(self, "Success", f"Ran finalizer for: {display_key}")
        except Exception as e:
            import traceback
            traceback.print_exc()
            QtWidgets.QMessageBox.critical(self, "Finalize Failed", str(e))


class MetaMayaConfigResultDialog(QtWidgets.QDialog):
    """Dialog showing meta-Maya config results: config path, metadata path, and rename table."""

    def __init__(self, parent=None, result=None):
        super().__init__(parent or maya_main_window())
        self.setWindowTitle("meta-Maya config – Results")
        self.setWindowFlags(QtCore.Qt.Window)
        self.setModal(False)
        self.resize(680, 520)
        self.setStyleSheet(THEME_STYLESHEET)
        self._build_ui(result or {})

    def _build_ui(self, result):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(15, 15, 15, 15)
        dialog_styles = """
            QWidget { background-color: #2D2D2D; color: #e2e8f0; }
            QGroupBox {
                font-weight: bold;
                border: 1px solid #555555;
                border-radius: 4px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 6px; color: #cbd5e0; }
            QLabel { color: #e2e8f0; }
            QLineEdit, QPlainTextEdit {
                background-color: #252525;
                border: 1px solid #555555;
                border-radius: 4px;
                color: #a0aec0;
                padding: 6px 8px;
                font-size: 11px;
            }
            QTableWidget {
                background-color: #252525;
                border: 1px solid #555555;
                border-radius: 4px;
                gridline-color: #404040;
                color: #e2e8f0;
            }
            QTableWidget::item { padding: 6px; }
            QHeaderView::section { background-color: #3A3A3A; padding: 8px; color: #cbd5e0; font-weight: bold; }
            QPushButton {
                background-color: #4A4A4A;
                border: none;
                border-radius: 4px;
                color: #4A90E2;
                padding: 8px 20px;
            }
            QPushButton:hover { background-color: #4A4A4A; }
        """
        self.setStyleSheet(self.styleSheet() + dialog_styles)

        # --- Paths (top) ---
        paths_group = QtWidgets.QGroupBox("Paths")
        paths_layout = QtWidgets.QFormLayout(paths_group)
        paths_layout.setSpacing(8)
        config_path = result.get("config_path") or "—"
        metadata_path = result.get("metadata_path") or "—"
        version_str = result.get("metadata_version") or "—"
        config_edit = QtWidgets.QLineEdit()
        config_edit.setReadOnly(True)
        config_edit.setText(config_path)
        config_edit.setPlaceholderText("Config path")
        metadata_edit = QtWidgets.QLineEdit()
        metadata_edit.setReadOnly(True)
        metadata_edit.setText(metadata_path)
        metadata_edit.setPlaceholderText("Metadata path")
        paths_layout.addRow("Config:", config_edit)
        paths_layout.addRow("Metadata:", metadata_edit)
        paths_layout.addRow("Version:", QtWidgets.QLabel(version_str))
        layout.addWidget(paths_group)

        # --- Rename table ---
        rename_group = QtWidgets.QGroupBox("Renamed geometry")
        rename_layout = QtWidgets.QVBoxLayout(rename_group)
        renamed = result.get("renamed", [])
        table = QtWidgets.QTableWidget()
        table.setColumnCount(2)
        table.setHorizontalHeaderLabels(["From", "To"])
        table.horizontalHeader().setStretchLastSection(True)
        table.setRowCount(max(1, len(renamed)))
        for row, (src, tgt) in enumerate(renamed):
            table.setItem(row, 0, QtWidgets.QTableWidgetItem(src))
            table.setItem(row, 1, QtWidgets.QTableWidgetItem(tgt))
        if not renamed:
            table.setItem(0, 0, QtWidgets.QTableWidgetItem("—"))
            table.setItem(0, 1, QtWidgets.QTableWidgetItem("—"))
        rename_layout.addWidget(table)
        layout.addWidget(rename_group)

        # --- Summary ---
        not_found = result.get("not_found", [])
        parented = result.get("parented", [])
        summary_parts = [
            "Renamed: {}  |  Parented: {}".format(len(renamed), len(parented)),
        ]
        if not_found:
            summary_parts.append("Not found in scene: {}".format(", ".join(not_found[:8])))
            if len(not_found) > 8:
                summary_parts[-1] += " (+{} more)".format(len(not_found) - 8)
        summary_label = QtWidgets.QLabel("  ".join(summary_parts))
        summary_label.setStyleSheet("color: #94a3b8; font-size: 11px;")
        layout.addWidget(summary_label)

        layout.addStretch(1)
        btn = QtWidgets.QPushButton("OK")
        btn.clicked.connect(self.accept)
        layout.addWidget(btn, alignment=QtCore.Qt.AlignRight)


class RigModelAuditDialog(QtWidgets.QDialog):
    """Dialog showing Rig&Model Audit results in Rig-Model Validator style."""

    def __init__(self, parent=None, result=None):
        super().__init__(parent or maya_main_window())
        self.setWindowTitle("Rig&Model Audit")
        self.setWindowFlags(QtCore.Qt.Window)
        self.setModal(False)  # Allow interacting with Maya while dialog is open
        self.resize(560, 480)
        self.setStyleSheet(THEME_STYLESHEET)
        self._build_ui(result or {})

    def _build_ui(self, result):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(15, 15, 15, 15)

        dialog_styles = """
            QWidget { background-color: #2D2D2D; color: #e2e8f0; }
            QGroupBox {
                font-weight: bold;
                border: 1px solid #555555;
                border-radius: 4px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 6px; color: #cbd5e0; }
            QLabel { color: #e2e8f0; }
            QTableWidget {
                background-color: #252525;
                border: 1px solid #555555;
                border-radius: 4px;
                gridline-color: #404040;
                color: #e2e8f0;
            }
            QTableWidget::item { padding: 4px; }
            QHeaderView::section { background-color: #3A3A3A; padding: 6px; color: #cbd5e0; }
        """
        self.setStyleSheet(self.styleSheet() + dialog_styles)

        asset_name = result.get("asset_name") or ""
        if not asset_name and result.get("maya_set_name"):
            base = result["maya_set_name"].replace("GeometrySet", "").strip()
            if base:
                asset_name = base
        published_path = result.get("published_path") or result.get("json_path") or ""
        if published_path and os.path.isfile(published_path):
            published_path = os.path.dirname(published_path)

        # --- Precompute values ---
        vertex_ok = result.get("vertex_count_match", False)
        hierarchy_ok = result.get("hierarchy_match", False)
        all_match = vertex_ok and hierarchy_ok
        json_vc = result.get("json_vertex_count", 0)
        maya_vc = result.get("maya_vertex_count", 0)
        maya_geos = result.get("maya_geos") or []
        json_geos = result.get("json_geos") or []
        missing = result.get("missing_in_maya") or []
        extra = result.get("extra_in_maya") or []
        in_both = len(maya_geos) - len(extra)
        only_published = len(missing)
        only_rig = len(extra)
        total_geos_model = len(json_geos)
        total_geos_rig = len(maya_geos)

        # --- Info section ---
        info_group = QtWidgets.QGroupBox("Info")
        info_layout = QtWidgets.QVBoxLayout(info_group)
        info_layout.addWidget(QtWidgets.QLabel("Asset: {}".format(asset_name or "—")))
        published_label = QtWidgets.QLabel("Published: {}".format(published_path or "—"))
        published_label.setWordWrap(True)
        published_label.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        info_layout.addWidget(published_label)
        info_layout.addWidget(QtWidgets.QLabel("Total geometries:  Model: {}  |  Rig: {}".format(total_geos_model, total_geos_rig)))
        layout.addWidget(info_group)

        # --- Name match: Model vs Rig ---
        name_status = "MATCH" if hierarchy_ok else "MISMATCH"
        name_color = "#48bb78" if hierarchy_ok else "#ecc94b"
        name_label = QtWidgets.QLabel("Names (model vs rig):  {}".format(name_status))
        name_label.setStyleSheet("color: {};".format(name_color))
        layout.addWidget(name_label)

        # --- Geometry table (Geometry, Model, Rig) ---
        table = QtWidgets.QTableWidget()
        table.setColumnCount(3)
        table.setHorizontalHeaderLabels(["Geometry", "Model", "Rig"])
        table.horizontalHeader().setStretchLastSection(True)
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)

        vc_diffs = result.get("vertex_count_differences") or []
        rows = []
        for d in vc_diffs:
            name = (d.get("name") or "?")[:50]
            rows.append((name, str(d.get("json_count", 0)), str(d.get("maya_count", 0))))
        for geo in missing:
            rows.append((geo[:50], "✓", "—"))
        for geo in extra:
            rows.append((geo[:50], "—", "✓"))

        table.setRowCount(len(rows))
        for r, (geo, in_model, in_mm) in enumerate(rows):
            table.setItem(r, 0, QtWidgets.QTableWidgetItem(geo))
            table.setItem(r, 1, QtWidgets.QTableWidgetItem(in_model))
            table.setItem(r, 2, QtWidgets.QTableWidgetItem(in_mm))
        if rows:
            table.setMinimumHeight(min(200, 28 + 24 * len(rows)))
        else:
            table.setMinimumHeight(80)
        layout.addWidget(table)

        # --- Total at bottom (vertex count Model | Rig) ---
        total_label = QtWidgets.QLabel(
            "Total:  Model: {:,}  |  Rig: {:,}".format(json_vc, maya_vc)
        )
        total_label.setStyleSheet("font-weight: bold; color: #cbd5e0;")
        layout.addWidget(total_label)

        # --- Result summary at bottom ---
        result_label = QtWidgets.QLabel(
            "Result: Geometry MATCHES published model."
            if all_match
            else "Result: Geometry DIFFERS from published model."
        )
        result_label.setStyleSheet(
            "font-weight: bold; font-size: 12pt; color: #48bb78;"
            if all_match
            else "font-weight: bold; font-size: 12pt; color: #ecc94b;"
        )
        layout.addWidget(result_label)

        # --- Close button ---
        btn_close = QtWidgets.QPushButton("Close")
        btn_close.setMinimumWidth(100)
        btn_close.setMinimumHeight(32)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #555555; }
            QPushButton:pressed { background-color: #404040; }
        """)
        btn_close.clicked.connect(self.accept)
        button_layout = QtWidgets.QHBoxLayout()
        button_layout.addStretch()
        button_layout.addWidget(btn_close)
        layout.addLayout(button_layout)


class AssetRenameDialog(QtWidgets.QDialog):
    """Dialog for asset rename (search and replace). Calls ui_core.rigx_finalize._rename_all_in_scene."""

    def __init__(self, parent=None):
        super().__init__(parent or maya_main_window())
        self.setWindowTitle("Asset Rename")
        self.setWindowFlags(QtCore.Qt.Window)
        self.setModal(True)
        self.resize(450, 200)
        self.setStyleSheet(THEME_STYLESHEET)
        self._build_ui()

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(15, 15, 15, 15)

        self.setStyleSheet("""
            QWidget { background-color: #2D2D2D; color: #e2e8f0; }
            QLabel { color: #e2e8f0; font-weight: bold; }
            QLineEdit {
                background-color: #3A3A3A;
                border: 1px solid #555555;
                border-radius: 4px;
                padding: 8px;
                color: #e2e8f0;
                font-size: 12px;
                font-weight: bold;
            }
            QLineEdit:focus { border-color: #48bb78; background-color: #404040; }
        """)

        title_label = QtWidgets.QLabel("Rename Asset in Scene")
        title_label.setStyleSheet("font-size: 14pt; font-weight: bold; color: #48bb78; padding-bottom: 10px;")
        layout.addWidget(title_label)

        search_layout = QtWidgets.QHBoxLayout()
        search_label = QtWidgets.QLabel("Search:")
        search_label.setMinimumWidth(80)
        self.search_field = QtWidgets.QLineEdit()
        self.search_field.setPlaceholderText("Enter text to search for")
        search_layout.addWidget(search_label)
        search_layout.addWidget(self.search_field)
        layout.addLayout(search_layout)

        replace_layout = QtWidgets.QHBoxLayout()
        replace_label = QtWidgets.QLabel("Replace:")
        replace_label.setMinimumWidth(80)
        self.replace_field = QtWidgets.QLineEdit()
        self.replace_field.setPlaceholderText("Enter replacement text")
        replace_layout.addWidget(replace_label)
        replace_layout.addWidget(self.replace_field)
        layout.addLayout(replace_layout)

        info_label = QtWidgets.QLabel("This will rename all nodes, groups, sets, and attributes in the scene.")
        info_label.setStyleSheet("color: #aaaaaa; font-size: 10pt; padding-top: 5px;")
        info_label.setWordWrap(True)
        layout.addWidget(info_label)

        button_layout = QtWidgets.QHBoxLayout()
        button_layout.addStretch()

        btn_rename = QtWidgets.QPushButton("Rename")
        btn_rename.setMinimumWidth(100)
        btn_rename.setMinimumHeight(35)
        btn_rename.setStyleSheet("""
            QPushButton {
                background-color: #48bb78;
                border: 2px solid #38a169;
                border-radius: 4px;
                color: #ffffff;
                padding: 8px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #38a169; border-color: #2f855a; }
            QPushButton:pressed { background-color: #2f855a; }
        """)
        btn_rename.clicked.connect(self._on_rename)
        button_layout.addWidget(btn_rename)

        btn_cancel = QtWidgets.QPushButton("Cancel")
        btn_cancel.setMinimumWidth(100)
        btn_cancel.setMinimumHeight(35)
        btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #ffffff; border-color: #ffffff; color: #2D2D2D; }
            QPushButton:pressed { background-color: #e0e0e0; border-color: #ffffff; }
        """)
        btn_cancel.clicked.connect(self.reject)
        button_layout.addWidget(btn_cancel)

        layout.addLayout(button_layout)

    def _on_rename(self):
        search_text = self.search_field.text().strip()
        replace_text = self.replace_field.text().strip()

        if not search_text:
            QtWidgets.QMessageBox.warning(self, "Invalid Input", "Please enter text to search for.")
            return

        if search_text == replace_text:
            QtWidgets.QMessageBox.warning(self, "Invalid Input", "Search and replace text cannot be the same.")
            return

        reply = QtWidgets.QMessageBox.question(
            self,
            "Confirm Rename",
            f"This will rename all occurrences of '{search_text}' to '{replace_text}' in:\n"
            "- All nodes\n- All groups\n- All sets\n- All attributes\n\n"
            "This operation cannot be undone easily. Continue?",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No
        )

        if reply == QtWidgets.QMessageBox.Yes:
            try:
                from rigging_pipeline.tools.ui_core import rigx_finalize
                rigx_finalize._rename_all_in_scene(search_text, replace_text)
                QtWidgets.QMessageBox.information(
                    self, "Success",
                    f"Renamed all occurrences of '{search_text}' to '{replace_text}' in the scene."
                )
                self.accept()
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "Error", f"Error during rename: {str(e)}")
                import traceback
                traceback.print_exc()
