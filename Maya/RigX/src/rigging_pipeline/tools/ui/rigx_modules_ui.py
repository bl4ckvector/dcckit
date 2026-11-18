from __future__ import annotations

# Maya imports
try:
    import maya.cmds as cmds
    import maya.OpenMayaUI as omui
    from shiboken2 import wrapInstance
    MAYA_AVAILABLE = True
except ImportError:
    MAYA_AVAILABLE = False
    print("Warning: Maya modules not available. This tool must be run within Maya.")

# Qt imports
from PySide2 import QtWidgets, QtCore

# Pipeline imports
from rigging_pipeline.io.rigx_theme import THEME_STYLESHEET
from rigging_pipeline.io.rigx_ui_banner import Banner
def maya_main_window() -> QtWidgets.QWidget | None:
    """Return Maya's main window as a QtWidgets.QWidget for proper parenting.

    When Maya is not available (e.g., during tests), returns None so the UI
    still can be instantiated without a parent.
    """
    if not MAYA_AVAILABLE:
        return None
    try:
        ptr = omui.MQtUtil.mainWindow()
        if ptr is None:
            return None
        return wrapInstance(int(ptr), QtWidgets.QWidget)
    except Exception:
        return None


class RigXModulesUI(QtWidgets.QDialog):
    """RigX Modules UI - container for module-based rigging tools.

    This dialog provides a consistent rigX-themed interface for managing
    and building rig modules.
    """

    WINDOW_TITLE = "RigX Modules"

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super(RigXModulesUI, self).__init__(parent or maya_main_window())
        self.setObjectName("RigXModulesUI")
        self.setStyleSheet(THEME_STYLESHEET)
        self.setWindowTitle(self.WINDOW_TITLE)
        self.resize(500, 600)
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.Tool)
        
        # Set main dialog background to match the dark theme
        self.setStyleSheet(f"""
            QDialog {{
                background-color: #2a2a2a;
            }}
            {THEME_STYLESHEET}
        """)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(10, 10, 10, 10)

        # Add the centralized banner
        banner = Banner("RigX Modules", "rigX_icon_modules.png")
        layout.addWidget(banner)

        # Always-visible tools group (no dropdown)
        tools_group = QtWidgets.QGroupBox("Tools")
        tools_group.setStyleSheet("""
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
        m2_layout = QtWidgets.QGridLayout()
        m2_layout.setContentsMargins(10, 10, 10, 10)
        m2_layout.setHorizontalSpacing(8)
        m2_layout.setVerticalSpacing(6)
        self._magic_button_group = QtWidgets.QButtonGroup(self)
        self._magic_button_group.setExclusive(True)

        m2_wire_btn = QtWidgets.QPushButton("Wire to Skin")
        m2_wire_btn.setStyleSheet(self._magic_button_style())
        m2_wire_btn.setCheckable(True)
        self._magic_button_group.addButton(m2_wire_btn)
        m2_wire_btn.clicked.connect(lambda: self._run_magic_deformer("wire"))
        m2_layout.addWidget(m2_wire_btn, 0, 0)

        m2_lattice_btn = QtWidgets.QPushButton("Lattice to Skin")
        m2_lattice_btn.setStyleSheet(self._magic_button_style())
        m2_lattice_btn.setCheckable(True)
        self._magic_button_group.addButton(m2_lattice_btn)
        m2_lattice_btn.clicked.connect(lambda: self._run_magic_deformer("lattice"))
        m2_layout.addWidget(m2_lattice_btn, 0, 1)

        m2_wrap_btn = QtWidgets.QPushButton("Wrap to Skin")
        m2_wrap_btn.setStyleSheet(self._magic_button_style())
        m2_wrap_btn.setCheckable(True)
        self._magic_button_group.addButton(m2_wrap_btn)
        m2_wrap_btn.clicked.connect(lambda: self._run_magic_deformer("wrap"))
        m2_layout.addWidget(m2_wrap_btn, 1, 0)

        m2_blendshape_btn = QtWidgets.QPushButton("BlendShape to Skin")
        m2_blendshape_btn.setStyleSheet(self._magic_button_style())
        m2_blendshape_btn.setCheckable(True)
        self._magic_button_group.addButton(m2_blendshape_btn)
        m2_blendshape_btn.clicked.connect(lambda: self._run_magic_deformer("blendshape"))
        m2_layout.addWidget(m2_blendshape_btn, 1, 1)

        m2_cluster_btn = QtWidgets.QPushButton("Cluster to Skin")
        m2_cluster_btn.setStyleSheet(self._magic_button_style())
        m2_cluster_btn.setCheckable(True)
        self._magic_button_group.addButton(m2_cluster_btn)
        m2_cluster_btn.clicked.connect(lambda: self._run_magic_deformer("cluster"))
        m2_layout.addWidget(m2_cluster_btn, 2, 0)

        m2_soft_btn = QtWidgets.QPushButton("Soft Selection to Skin")
        m2_soft_btn.setStyleSheet(self._magic_button_style())
        m2_soft_btn.setCheckable(True)
        self._magic_button_group.addButton(m2_soft_btn)
        m2_soft_btn.clicked.connect(lambda: self._run_magic_deformer("soft"))
        m2_layout.addWidget(m2_soft_btn, 2, 1)

        m2_curve_btn = QtWidgets.QPushButton("Curve to Skin")
        m2_curve_btn.setStyleSheet(self._magic_button_style())
        m2_curve_btn.setCheckable(True)
        self._magic_button_group.addButton(m2_curve_btn)
        m2_curve_btn.clicked.connect(lambda: self._run_magic_deformer("curve"))
        m2_layout.addWidget(m2_curve_btn, 3, 0, 1, 2)

        tools_group.setLayout(m2_layout)
        layout.addWidget(tools_group)

        # Rig Modules group (module-based rig builders)
        modules_group = QtWidgets.QGroupBox("Rig Modules")
        modules_group.setStyleSheet("""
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
        modules_layout = QtWidgets.QGridLayout()
        modules_layout.setContentsMargins(10, 10, 10, 10)
        modules_layout.setHorizontalSpacing(8)
        modules_layout.setVerticalSpacing(6)

        spline_tool_btn = QtWidgets.QPushButton("Spline Tool")
        spline_tool_btn.setStyleSheet(self._magic_button_style())
        spline_tool_btn.clicked.connect(self._launch_spline_tool)
        modules_layout.addWidget(spline_tool_btn, 0, 0)

        modules_group.setLayout(modules_layout)
        layout.addWidget(modules_group)

        # Add stretch to push everything to top
        layout.addStretch()
        
        # Footer with Close button at bottom right
        footer_layout = QtWidgets.QHBoxLayout()
        footer_layout.addStretch()
        close_btn = QtWidgets.QPushButton("Close")
        close_btn.clicked.connect(self.close)
        footer_layout.addWidget(close_btn)
        layout.addLayout(footer_layout)

    def _magic_button_style(self) -> str:
        return """
            QPushButton {
                background-color: #4a4a4a;
                color: #e2e8f0;
                border: 1px solid #8a8a8a;
                border-radius: 4px;
                padding: 6px 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                border: 1px solid #8a8a8a;
                background-color: #ffffff;
                color: #2a2a2a;
            }
            QPushButton:checked {
                border: 2px solid #48BB78;
                background-color: #344a3b;
                color: #ffffff;
            }
            QPushButton:pressed {
                background-color: #2f2f2f;
                border: 1px solid #bdbdbd;
            }
        """

    # --------------------------- Rig Module Handlers -------------------------- #
    def _launch_spline_tool(self) -> None:
        if not MAYA_AVAILABLE:
            QtWidgets.QMessageBox.warning(self, "Warning", "Maya is not available.")
            return
        try:
            from rigging_pipeline.tools.ui.rigx_splineTool_ui import launch_splineTool
            launch_splineTool()
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Spline Tool", str(exc))

    # --------------------------- Magic Deformer Handlers -------------------------- #
    def _run_magic_deformer(self, mode: str) -> None:
        if not MAYA_AVAILABLE:
            QtWidgets.QMessageBox.warning(self, "Warning", "Maya is not available.")
            return
        try:
            from rigging_pipeline.utils import rigx_magicDeformer as magic_deformer

            tool_map = {
                "wire": magic_deformer.run_wire,
                "lattice": magic_deformer.run_lattice,
                "wrap": magic_deformer.run_wrap,
                "blendshape": magic_deformer.run_blendshape,
                "cluster": magic_deformer.run_cluster,
                "soft": magic_deformer.run_soft_selection,
                "curve": magic_deformer.run_curve,
            }
            func = tool_map.get(mode)
            if not func:
                QtWidgets.QMessageBox.warning(self, "Magic Deformer", f"Unknown mode: {mode}")
                return
            func()
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Magic Deformer", str(exc))


