import os
import sys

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
from PySide2 import QtWidgets, QtCore, QtGui
from functools import partial

# Pipeline imports
from rigging_pipeline.io.rigx_theme import THEME_STYLESHEET
from rigging_pipeline.io.rigx_ui_banner import Banner
from rigging_pipeline.utils.rig_utils.utils_rig import (
    rigx_export_constraint_data,
    rigx_import_constraint_data
)

# Mapping of actions to QStyle icons - Simplified
ICON_MAP = {
    'offset': QtWidgets.QStyle.SP_ArrowUp,
    'sets': QtWidgets.QStyle.SP_FileDialogListView,
    'create': QtWidgets.QStyle.SP_FileDialogNewFolder,
    'add': QtWidgets.QStyle.SP_ArrowRight,
    'remove': QtWidgets.QStyle.SP_MessageBoxCritical,
    'close': QtWidgets.QStyle.SP_DialogCloseButton,
    'controller': QtWidgets.QStyle.SP_ComputerIcon,
    'joint': QtWidgets.QStyle.SP_MessageBoxInformation,
    'attribute': QtWidgets.QStyle.SP_FileDialogDetailedView,
    'lock': QtWidgets.QStyle.SP_DialogApplyButton,
    'unlock': QtWidgets.QStyle.SP_DialogResetButton,
    'hide': QtWidgets.QStyle.SP_DialogApplyButton,
    'unhide': QtWidgets.QStyle.SP_DialogResetButton
}



def _maya_index_to_hex(color_index: int) -> str:
    """Return hex color approximating Maya viewport wire color for an index.

    Falls back to a conservative built-in map when Maya APIs are unavailable.
    """
    # Minimal, known-stable Maya index map (approximate viewport wire colors)
    fallback = {
        4:  "#ef5350",  # light red
        5:  "#5c6bc0",  # light blue
        6:  "#1e88e5",  # blue
        7:  "#66bb6a",  # light green
        8:  "#8e24aa",  # purple
        9:  "#d81b60",  # magenta
        10: "#ffb300",  # amber/gold
        11: "#6d4c41",  # brown
        12: "#fb8c00",  # orange
        13: "#e53935",  # red
        14: "#43a047",  # green
        15: "#00acc1",  # cyan
        16: "#ec407a",  # pink
        17: "#fdd835",  # yellow
    }
    if not MAYA_AVAILABLE:
        return fallback.get(color_index, "#aaaaaa")
    try:
        # Query Maya's colorIndex RGB (returns [r, g, b] floats 0..1)
        rgb = cmds.colorIndex(color_index, q=True)
        if isinstance(rgb, (list, tuple)) and len(rgb) == 3:
            r = max(0, min(255, int(round(rgb[0] * 255))))
            g = max(0, min(255, int(round(rgb[1] * 255))))
            b = max(0, min(255, int(round(rgb[2] * 255))))
            return f"#{r:02x}{g:02x}{b:02x}"
        return fallback.get(color_index, "#aaaaaa")
    except Exception:
        return fallback.get(color_index, "#aaaaaa")


def maya_main_window():
    if not MAYA_AVAILABLE:
        return None
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QWidget)


class RigXUtilityToolsUI(QtWidgets.QMainWindow):
    """RigX Utility Tools - Optimized for Performance"""
    
    def __init__(self, parent=None):
        super().__init__(parent or maya_main_window())
        self.setStyleSheet(THEME_STYLESHEET)
        self.setWindowTitle("RigX Utility Tools")
        self.setWindowFlags(QtCore.Qt.Window)
        self.resize(450, 700)  # Slightly smaller for better performance
        self.tool_instance = None
        
        # Create central widget for QMainWindow
        central_widget = QtWidgets.QWidget()
        self.setCentralWidget(central_widget)
        
        self._build_ui(central_widget)

    def _build_ui(self, parent_widget):
        layout = QtWidgets.QVBoxLayout(parent_widget)
        layout.setSpacing(8)  # Reduced spacing
        layout.setContentsMargins(8, 8, 8, 8)  # Reduced margins
        
        # Set darker background for the main widget
        parent_widget.setStyleSheet("""
            QWidget {
                background-color: #2D2D2D;
                color: #e2e8f0;
            }
        """)

        style = QtWidgets.QApplication.instance().style()

        # Add the centralized banner using Banner class
        banner = Banner("RigX Utility Tools", "rigX_icon_utils.png")
        layout.addWidget(banner)

        # Define script directory for icon paths
        script_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))))

        # Create tab widget with top-side tabs
        tab_widget = QtWidgets.QTabWidget()
        tab_widget.setTabPosition(QtWidgets.QTabWidget.North)
        tab_widget.setStyleSheet("""
            QTabWidget::pane {
                border: 1px solid #666666;
                background-color: #2D2D2D;
            }
            QTabBar::tab {
                border: 1px solid #666666;
                background-color: #2D2D2D;
                color: #ffffff; /* default text white */
                padding: 8px 16px;              /* better padding for horizontal tabs */
                margin-right: 2px;
                margin-bottom: 2px;
                min-width: 40px;               /* appropriate width for horizontal tabs */
                min-height: 15px;              /* appropriate height for horizontal tabs */
                font-size: 11px;               /* readable font size */
                font-weight: bold;
                border-radius: 6px;
            }
            QTabBar::tab:selected {
                background: #48bb78;
                color: #ffffff; /* selected text white */
                border-color: #666666;
            }
            QTabBar::tab:hover {
                background: #48bb78;
                border-color: #666666;
                color: #ffffff; /* make hover text white */
            }
            QTabBar::tab:selected:hover {
                /* Ensure selected tabs also show white text on hover */
                color: #ffffff;
            }
            QTabBar::tab:!selected:hover {
                /* Explicitly force white on hover for unselected tabs */
                color: #ffffff;
            }
            QTabBar::tab:hover:!selected {
                /* Some Qt versions parse this order; keep both for safety */
                color: #ffffff;
            }
        """)
        
        # ==================== JOINT TAB ====================
        joint_tab = QtWidgets.QWidget()
        joint_layout = QtWidgets.QVBoxLayout(joint_tab)
        joint_layout.setSpacing(8)
        joint_layout.setContentsMargins(8, 8, 8, 8)
        
        # Joint Radius Control Section
        group_radius = QtWidgets.QGroupBox("Joint Radius Control")
        group_radius.setStyleSheet("""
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
            QSlider::groove:horizontal {
                border: 1px solid #666666;
                height: 8px;
                background: #4A4A4A;
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #48BB78, stop:0.5 #3AA356, stop:1 #2F855A);
                border: 1px solid #666666;
                width: 18px;
                margin: -5px 0;
                border-radius: 9px;
            }
            QSlider::handle:horizontal:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #6ECC7F, stop:0.5 #5CBB6D, stop:1 #48BB78);
                border-color: #888888;
            }
            QLabel {
                color: #e2e8f0;
                font-weight: bold;
            }
            QDoubleSpinBox {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 4px;
                font-weight: bold;
            }
            QDoubleSpinBox:focus {
                border-color: #ffffff;
            }
        """)
        
        radius_layout = QtWidgets.QHBoxLayout()
        radius_layout.setSpacing(10)
        
        # Radius label
        radius_label = QtWidgets.QLabel("Radius:")
        radius_label.setMinimumWidth(50)
        
        # Radius slider
        self.radius_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.radius_slider.setMinimum(0)
        self.radius_slider.setMaximum(100)  # 0-100 for 0.0-10.0 range
        self.radius_slider.setValue(10)  # Default to 1.0
        self.radius_slider.setTickPosition(QtWidgets.QSlider.TicksBelow)
        self.radius_slider.setTickInterval(10)
        
        # Radius spinbox (double for float values)
        self.radius_spinbox = QtWidgets.QDoubleSpinBox()
        self.radius_spinbox.setMinimum(0.0)
        self.radius_spinbox.setMaximum(10.0)
        self.radius_spinbox.setValue(1.0)
        self.radius_spinbox.setSingleStep(0.1)
        self.radius_spinbox.setDecimals(1)
        self.radius_spinbox.setSuffix("")
        
        # Connect signals for real-time updates
        self.radius_slider.valueChanged.connect(self._on_slider_changed)
        self.radius_spinbox.valueChanged.connect(self._on_spinbox_changed)
        
        # Add widgets to layout
        radius_layout.addWidget(radius_label)
        radius_layout.addWidget(self.radius_slider)
        radius_layout.addWidget(self.radius_spinbox)
        
        group_radius.setLayout(radius_layout)
        joint_layout.addWidget(group_radius)

        # Joint Draw Style Section
        group_unhide = QtWidgets.QGroupBox("Joint Draw Style")
        group_unhide.setStyleSheet("""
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
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #48BB78, stop:0.5 #3AA356, stop:1 #2F855A);
                border-color: #ffffff;
                color: #ffffff;
            }
            QPushButton:pressed {
                background-color: #2F855A;
                border-color: #ffffff;
            }
        """)
        
        unhide_layout = QtWidgets.QHBoxLayout()
        unhide_layout.setSpacing(10)
        
        # Set Joint Draw Style button
        self.unhide_joints_btn = QtWidgets.QPushButton("Unhide Joints")
        self.unhide_joints_btn.setToolTip("Set all joints draw style to bone")
        self.unhide_joints_btn.clicked.connect(self.run_unhide_joints_tool)
        
        unhide_layout.addWidget(self.unhide_joints_btn)
        unhide_layout.addStretch()  # Push button to the left
        
        group_unhide.setLayout(unhide_layout)
        joint_layout.addWidget(group_unhide)

        # Quick Tools Section (standalone under Joints)
        group_quick = QtWidgets.QGroupBox("Quick Tools")
        group_quick.setStyleSheet("""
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
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #ffffff, stop:0.5 #f0f0f0, stop:1 #e0e0e0);
                border-color: #ffffff;
                color: #2D2D2D;
            }
            QPushButton:pressed {
                background-color: #e0e0e0;
                border-color: #ffffff;
            }
        """)
        quick_layout = QtWidgets.QVBoxLayout()
        
        quick_tools = [
            ("Joint @ Center", None),
            ("Curve to Joint", "rigX_quick_curveToJoint_64.png"),
            ("Joint to Curve", "rigX_quick_jointToCurve_64.png"),
            ("Inbetween Joints", "rigX_quick_inbetweenJoints_64.png"),
            ("Rotation to Orient", "rigX_quick_rotationToOrient_64.png"),
            ("Orient to Rotation", "rigX_quick_orientToRotation_64.png")
        ]
        
        for i, (tool_name, icon_file) in enumerate(quick_tools):
            # Create custom icon for Joint @ Center
            if tool_name == "Joint @ Center":
                icons_dir = os.path.join(script_dir, "config", "icons")
                gen_icon = os.path.join(icons_dir, "rigX_quick_jointAtCenter_64.png")
                if os.path.exists(gen_icon):
                    btn = QtWidgets.QPushButton(QtGui.QIcon(gen_icon), tool_name)
                    btn.setIconSize(QtCore.QSize(24, 24))
                else:
                    btn = self._create_joint_center_button(tool_name)
            else:
                if icon_file:
                    icons_dir = os.path.join(script_dir, "config", "icons")
                    icon_path = os.path.join(icons_dir, icon_file)
                    if os.path.exists(icon_path):
                        btn = QtWidgets.QPushButton(QtGui.QIcon(icon_path), tool_name)
                        btn.setIconSize(QtCore.QSize(24, 24))
                    else:
                        btn = QtWidgets.QPushButton(tool_name)
                else:
                    btn = QtWidgets.QPushButton(tool_name)
            
            self._add_tooltip(btn, tool_name)
            btn.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            btn.setMinimumHeight(28)
            btn.clicked.connect(partial(self.run_quick_tool, tool_name))
            quick_layout.addWidget(btn)

        group_quick.setLayout(quick_layout)
        joint_layout.addWidget(group_quick)
        
        # (moved) Quick Tools will be placed inside Joint Tools group below
        
        # Joint Tools Section (Merged with Orient Tools)
        group_joints = QtWidgets.QGroupBox("Joint Tools")
        group_joints.setStyleSheet("""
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
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #ffffff, stop:0.5 #f0f0f0, stop:1 #e0e0e0);
                border-color: #ffffff;
                color: #2D2D2D;
            }
            QPushButton:pressed {
                background-color: #e0e0e0;
                border-color: #ffffff;
            }
        """)
        
        # Main layout for the merged section
        joints_main_layout = QtWidgets.QVBoxLayout()
        joints_main_layout.setSpacing(8)
        
        # Orientation buttons layout
        joints_layout = QtWidgets.QGridLayout()
        orientation_types = ["YUP", "YDN", "ZUP", "ZDN", "NONE"]
        for i, orient_type in enumerate(orientation_types):
            btn = QtWidgets.QPushButton(f"Orient {orient_type}")
            btn.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            btn.clicked.connect(partial(self.run_orient_joint_tool, orient_type))
            joints_layout.addWidget(btn, 0, i)
        
        joints_main_layout.addLayout(joints_layout)
        
        # CometJointOrient Tool Button
        comet_orient_btn = QtWidgets.QPushButton("CometJointOrient Tool")
        comet_orient_btn.setMinimumHeight(32)
        # Add tooltip description
        self._add_tooltip(comet_orient_btn, "CometJointOrient Tool")
        comet_orient_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, 
                    stop:0 #383838, stop:1 #48BB78);
                border: 1px solid #666666;
                border-radius: 4px;
                color: #2D2D2D;
                font-weight: bold;
                padding: 5px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, 
                    stop:0 #6ECC7F, stop:1 #5CBB6D);
                border-color: rgba(255, 255, 255, 0.5);
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, 
                    stop:0 #48BB78, stop:1 #3AA356);
                color: #2D2D2D;
            }
        """)
        comet_orient_btn.clicked.connect(partial(self.run_joint_tool, "comet_orient"))
        joints_main_layout.addWidget(comet_orient_btn)
        
        # (Quick Tools shown above as standalone group)

        group_joints.setLayout(joints_main_layout)
        joint_layout.addWidget(group_joints)
        
        joint_layout.addStretch()
        tab_widget.addTab(joint_tab, "Joints")
        
        # ==================== CONTROL TAB ====================
        control_tab = QtWidgets.QWidget()
        control_layout = QtWidgets.QVBoxLayout(control_tab)
        control_layout.setSpacing(8)
        control_layout.setContentsMargins(8, 8, 8, 8)
        
        # Quick Tools Section
        group_quick_controls = QtWidgets.QGroupBox("Quick Tools")
        group_quick_controls.setStyleSheet("""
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
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #ffffff, stop:0.5 #f0f0f0, stop:1 #e0e0e0);
                border-color: #ffffff;
                color: #2D2D2D;
            }
            QPushButton:pressed {
                background-color: #e0e0e0;
                border-color: #ffffff;
            }
        """)
        quick_controls_layout = QtWidgets.QGridLayout()
        
        quick_control_tools = [
            ("Offset Groups", "offset"),
            ("Add Control Mapping", "attribute")
        ]
        
        for i, (tool_name, icon_key) in enumerate(quick_control_tools):
            btn = QtWidgets.QPushButton(style.standardIcon(ICON_MAP[icon_key]), tool_name)
            # Add tooltip descriptions
            self._add_tooltip(btn, tool_name)
            btn.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            btn.clicked.connect(partial(self.run_quick_tool, tool_name))
            quick_controls_layout.addWidget(btn, 0, i)
        
        group_quick_controls.setLayout(quick_controls_layout)
        control_layout.addWidget(group_quick_controls)
        
        # Controller Tools Section
        group_controllers = QtWidgets.QGroupBox("Controllers")
        group_controllers.setStyleSheet("""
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
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #ffffff, stop:0.5 #f0f0f0, stop:1 #e0e0e0);
                border-color: #ffffff;
                color: #2D2D2D;
            }
            QPushButton:pressed {
                background-color: #e0e0e0;
                border-color: #ffffff;
            }
        """)
        controllers_layout = QtWidgets.QGridLayout()
        
        # Icons directory and mapping for available controller icons
        icons_dir = os.path.join(script_dir, "config", "icons")
        ctrl_icon_map = {
            "Circle": "rigX_ctrl_circle_64.png",
            "Square": "rigX_ctrl_square_64.png",
            "Triangle": "rigX_ctrl_triangle_64.png",
            "Cube": "rigX_ctrl_cube_64.png",
            "Sphere": "rigX_ctrl_sphere_64.png",
            "Pyramid": "rigX_ctrl_pyramid_64.png",
        }
        
        controller_types = ["Circle", "Square", "Triangle", "Cube", "Sphere", "Pyramid"]
        
        for i, ctrl_type in enumerate(controller_types):
            icon_file = ctrl_icon_map.get(ctrl_type)
            if icon_file:
                path = os.path.join(icons_dir, icon_file)
                if os.path.exists(path):
                    btn = QtWidgets.QPushButton(QtGui.QIcon(path), ctrl_type)
                    btn.setIconSize(QtCore.QSize(24, 24))
                else:
                    btn = QtWidgets.QPushButton(ctrl_type)
            else:
                btn = QtWidgets.QPushButton(ctrl_type)
            btn.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            btn.clicked.connect(partial(self.run_create_controller_tool, ctrl_type))
            controllers_layout.addWidget(btn, i // 3, i % 3)
        
        # Add "More..." button for additional controllers
        more_btn = QtWidgets.QPushButton("More...")
        more_btn.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        more_btn.clicked.connect(self.show_controller_dialog)
        controllers_layout.addWidget(more_btn, 2, 0, 1, 3)
        
        group_controllers.setLayout(controllers_layout)
        control_layout.addWidget(group_controllers)
        
        # Color Tools Section
        group_colors = QtWidgets.QGroupBox("Colors")
        group_colors.setStyleSheet("""
            QGroupBox {
                border: 1px solid #666666;
                border-radius: 6px;
                margin-top: 6px;
                padding-top: 6px;
                padding-bottom: 6px;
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
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #ffffff;
                border-color: #ffffff;
                color: #2D2D2D;
            }
            QPushButton:pressed {
                background-color: #e0e0e0;
                border-color: #ffffff;
            }
        """)
        # Single-row grid with no gaps
        colors_layout = QtWidgets.QGridLayout()
        colors_layout.setSpacing(0)
        colors_layout.setContentsMargins(0, 0, 0, 0)
        colors_layout.setVerticalSpacing(0)
        colors_layout.setHorizontalSpacing(0)
        
        # Maya compatible colors only (indices), hex resolved via _maya_index_to_hex
        color_indices = [13, 6, 14, 17, 9, 12, 4, 5, 7, 8, 10, 11]
        
        for i, color_index in enumerate(color_indices):
            hex_color = _maya_index_to_hex(color_index)
            btn = QtWidgets.QPushButton("")  # No text label
            btn.setFixedSize(40, 20)  # Rectangle buttons
            btn.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
            btn.clicked.connect(partial(self.run_override_color_tool, color_index))
            
            # Clean color styling without gaps
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {hex_color};
                    border: none;
                    border-radius: 0px;
                    margin: 0px;
                    padding: 0px;
                }}
                QPushButton:hover {{
                    border: 1px solid #ffffff;
                }}
                QPushButton:pressed {{
                    border: 1px solid #cccccc;
                    background-color: {hex_color};
                }}
            """)
            colors_layout.addWidget(btn, 0, i)

        group_colors.setLayout(colors_layout)
        control_layout.addWidget(group_colors)
        
        control_layout.addStretch()
        tab_widget.addTab(control_tab, "Controls")
        
        # ==================== ATTRIBUTE TAB ====================
        attribute_tab = QtWidgets.QWidget()
        attribute_layout = QtWidgets.QVBoxLayout(attribute_tab)
        attribute_layout.setSpacing(8)
        attribute_layout.setContentsMargins(8, 8, 8, 8)

        # Attribute Manager Section (only)
        group_attr_manager = QtWidgets.QGroupBox("Attribute Manager")
        group_attr_manager.setStyleSheet("""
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
            QListWidget {
                background-color: #3A3A3A;
                border: 1px solid #555555;
                border-radius: 4px;
                color: #e2e8f0;
            }
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 6px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #ffffff;
                border-color: #ffffff;
                color: #2D2D2D;
            }
            QPushButton:pressed {
                background-color: #e0e0e0;
                border-color: #ffffff;
            }
        """)
        attr_manager_layout = QtWidgets.QVBoxLayout()

        body_row = QtWidgets.QHBoxLayout()

        btn_col = QtWidgets.QVBoxLayout()
        add_btn = QtWidgets.QPushButton("Add Attribute")
        add_btn.clicked.connect(self.add_attribute_dialog)
        remove_btn = QtWidgets.QPushButton("Remove Attribute")
        remove_btn.clicked.connect(self.remove_selected_attributes)
        lock_btn = QtWidgets.QPushButton("Lock")
        lock_btn.clicked.connect(lambda: self.apply_attr_action_to_selection("lock"))
        unlock_btn = QtWidgets.QPushButton("Unlock")
        unlock_btn.clicked.connect(lambda: self.apply_attr_action_to_selection("unlock"))
        hide_btn = QtWidgets.QPushButton("Hide")
        hide_btn.clicked.connect(lambda: self.apply_attr_action_to_selection("hide"))
        unhide_btn = QtWidgets.QPushButton("Unhide")
        unhide_btn.clicked.connect(self.show_unhide_dialog)
        transfer_btn = QtWidgets.QPushButton("Transfer →")
        transfer_btn.clicked.connect(self.transfer_selected_attribute)

        for w in [add_btn, remove_btn, lock_btn, unlock_btn, hide_btn, unhide_btn, transfer_btn]:
            btn_col.addWidget(w)
        btn_col.addStretch()
        body_row.addLayout(btn_col, 1)

        attr_manager_layout.addLayout(body_row)
        group_attr_manager.setLayout(attr_manager_layout)
        attribute_layout.addWidget(group_attr_manager)

        attribute_layout.addStretch()
        tab_widget.addTab(attribute_tab, "Attributes")
        
        # ==================== RENAME TAB ====================
        rename_tab = QtWidgets.QWidget()
        rename_layout = QtWidgets.QVBoxLayout(rename_tab)
        rename_layout.setSpacing(8)
        rename_layout.setContentsMargins(8, 8, 8, 8)
        
        # Selection Mode Section
        selection_group = QtWidgets.QGroupBox("Selection Mode")
        selection_group.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                font-size: 12px;
                color: #cccccc;
                border: 1px solid rgba(255, 255, 255, 0.3);
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
                background-color: #2D2D2D;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 7px;
                padding: 0 5px 0 5px;
            }
        """)
        
        selection_layout = QtWidgets.QHBoxLayout(selection_group)
        selection_layout.setSpacing(15)
        
        self.radio_selected = QtWidgets.QRadioButton("Selected")
        self.radio_hierarchy = QtWidgets.QRadioButton("Hierarchy")
        self.radio_all = QtWidgets.QRadioButton("All")
        
        # Set default to Selected
        self.radio_selected.setChecked(True)
        
        # Style the radio buttons
        radio_style = """
            QRadioButton {
                color: #e2e8f0;
                font-weight: bold;
                spacing: 8px;
            }
            QRadioButton::indicator {
                width: 16px;
                height: 16px;
            }
            QRadioButton::indicator:unchecked {
                border: 2px solid #666666;
                border-radius: 8px;
                background-color: #2D2D2D;
            }
            QRadioButton::indicator:checked {
                border: 2px solid #cccccc;
                border-radius: 8px;
                background-color: #48BB78;
            }
        """
        
        self.radio_selected.setStyleSheet(radio_style)
        self.radio_hierarchy.setStyleSheet(radio_style)
        self.radio_all.setStyleSheet(radio_style)
        
        selection_layout.addWidget(self.radio_selected)
        selection_layout.addWidget(self.radio_hierarchy)
        selection_layout.addWidget(self.radio_all)
        selection_layout.addStretch()
        
        rename_layout.addWidget(selection_group)
        
        # Search & Replace Section
        group_search_replace = QtWidgets.QGroupBox("Search & Replace")
        group_search_replace.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                font-size: 12px;
                color: #cccccc;
                border: 1px solid rgba(255, 255, 255, 0.3);
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
                background-color: #2D2D2D;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 7px;
                padding: 0 5px 0 5px;
            }
        """)
        
        search_replace_layout = QtWidgets.QVBoxLayout()
        search_replace_layout.setSpacing(5)
        
        # Search field
        search_row = QtWidgets.QHBoxLayout()
        search_row.addWidget(QtWidgets.QLabel("Search:"))
        self.search_field = QtWidgets.QLineEdit()
        self.search_field.setStyleSheet("""
            QLineEdit {
                background-color: #3A3A3A;
                border: 1px solid #555555;
                border-radius: 4px;
                padding: 6px;
                color: #e2e8f0;
                font-size: 11px;
            }
            QLineEdit:focus {
                border-color: #cccccc;
                background-color: #404040;
            }
        """)
        search_row.addWidget(self.search_field)
        search_replace_layout.addLayout(search_row)
        
        # Replace field
        replace_row = QtWidgets.QHBoxLayout()
        replace_row.addWidget(QtWidgets.QLabel("Replace:"))
        self.replace_field = QtWidgets.QLineEdit()
        self.replace_field.setStyleSheet("""
            QLineEdit {
                background-color: #3A3A3A;
                border: 1px solid #555555;
                border-radius: 4px;
                padding: 6px;
                color: #e2e8f0;
                font-size: 11px;
            }
            QLineEdit:focus {
                border-color: #cccccc;
                background-color: #404040;
            }
        """)
        replace_row.addWidget(self.replace_field)
        search_replace_layout.addLayout(replace_row)
        
        # Search & Replace button
        search_btn = QtWidgets.QPushButton("Search And Replace")
        search_btn.setMinimumHeight(32)
        # Add tooltip description
        self._add_tooltip(search_btn, "Search And Replace")
        search_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, 
                    stop:0 #383838, stop:1 #48BB78);
                border: 1px solid #666666;
                border-radius: 4px;
                color: #2D2D2D;
                font-weight: bold;
                padding: 5px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, 
                    stop:0 #6ECC7F, stop:1 #5CBB6D);
                border-color: rgba(255, 255, 255, 0.5);
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, 
                    stop:0 #48BB78, stop:1 #3AA356);
                color: #2D2D2D;
            }
        """)
        search_btn.clicked.connect(partial(self.run_rename_tool, "search_replace_ui"))
        search_replace_layout.addWidget(search_btn)
        
        group_search_replace.setLayout(search_replace_layout)
        rename_layout.addWidget(group_search_replace)
        
        # Prefix/Suffix Section
        group_prefix_suffix = QtWidgets.QGroupBox("Add Prefix / Suffix")
        group_prefix_suffix.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                font-size: 12px;
                color: #cccccc;
                border: 1px solid rgba(255, 255, 255, 0.3);
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
                background-color: #2D2D2D;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 7px;
                padding: 0 5px 0 5px;
            }
        """)
        
        prefix_suffix_layout = QtWidgets.QVBoxLayout()
        prefix_suffix_layout.setSpacing(5)
        
        # Prefix field
        prefix_row = QtWidgets.QHBoxLayout()
        prefix_row.addWidget(QtWidgets.QLabel("Prefix:"))
        self.prefix_field = QtWidgets.QLineEdit()
        self.prefix_field.setStyleSheet("""
            QLineEdit {
                background-color: #3A3A3A;
                border: 1px solid #555555;
                border-radius: 4px;
                padding: 6px;
                color: #e2e8f0;
                font-size: 11px;
            }
            QLineEdit:focus {
                border-color: #cccccc;
                background-color: #404040;
            }
        """)
        prefix_row.addWidget(self.prefix_field)
        prefix_btn = QtWidgets.QPushButton("Add")
        prefix_btn.setMinimumWidth(60)
        # Add tooltip description
        self._add_tooltip(prefix_btn, "Add Prefix")
        prefix_btn.setStyleSheet(self._get_button_style())
        prefix_btn.clicked.connect(partial(self.run_rename_tool, "prefix_ui"))
        prefix_row.addWidget(prefix_btn)
        prefix_suffix_layout.addLayout(prefix_row)
        
        # Suffix field
        suffix_row = QtWidgets.QHBoxLayout()
        suffix_row.addWidget(QtWidgets.QLabel("Suffix:"))
        self.suffix_field = QtWidgets.QLineEdit()
        self.suffix_field.setStyleSheet("""
            QLineEdit {
                background-color: #3A3A3A;
                border: 1px solid #555555;
                border-radius: 4px;
                padding: 6px;
                color: #e2e8f0;
                font-size: 11px;
            }
            QLineEdit:focus {
                border-color: #cccccc;
                background-color: #404040;
            }
        """)
        suffix_row.addWidget(self.suffix_field)
        suffix_btn = QtWidgets.QPushButton("Add")
        suffix_btn.setMinimumWidth(60)
        # Add tooltip description
        self._add_tooltip(suffix_btn, "Add Suffix")
        suffix_btn.setStyleSheet(self._get_button_style())
        suffix_btn.clicked.connect(partial(self.run_rename_tool, "suffix_ui"))
        suffix_row.addWidget(suffix_btn)
        prefix_suffix_layout.addLayout(suffix_row)
        
        group_prefix_suffix.setLayout(prefix_suffix_layout)
        rename_layout.addWidget(group_prefix_suffix)
        
        # Rename & Number Section
        group_rename_number = QtWidgets.QGroupBox("Rename & Number")
        group_rename_number.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                font-size: 12px;
                color: #cccccc;
                border: 1px solid rgba(255, 255, 255, 0.3);
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
                background-color: #2D2D2D;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 7px;
                padding: 0 5px 0 5px;
            }
        """)
        
        rename_number_layout = QtWidgets.QVBoxLayout()
        rename_number_layout.setSpacing(5)
        
        # Rename field
        rename_row = QtWidgets.QHBoxLayout()
        rename_row.addWidget(QtWidgets.QLabel("Rename:"))
        self.rename_field = QtWidgets.QLineEdit()
        self.rename_field.setStyleSheet("""
            QLineEdit {
                background-color: #3A3A3A;
                border: 1px solid #555555;
                border-radius: 4px;
                padding: 6px;
                color: #e2e8f0;
                font-size: 11px;
            }
            QLineEdit:focus {
                border-color: #cccccc;
                background-color: #404040;
            }
        """)
        rename_row.addWidget(self.rename_field)
        rename_number_layout.addLayout(rename_row)
        
        # Number controls
        number_row = QtWidgets.QHBoxLayout()
        number_row.addWidget(QtWidgets.QLabel("Start #:"))
        self.start_spin = QtWidgets.QSpinBox()
        self.start_spin.setRange(0, 9999)
        self.start_spin.setValue(1)
        self.start_spin.setMinimumWidth(60)
        number_row.addWidget(self.start_spin)
        
        number_row.addWidget(QtWidgets.QLabel("Padding:"))
        self.padding_spin = QtWidgets.QSpinBox()
        self.padding_spin.setRange(0, 10)
        self.padding_spin.setValue(2)
        self.padding_spin.setMinimumWidth(60)
        number_row.addWidget(self.padding_spin)
        rename_number_layout.addLayout(number_row)
        
        rename_btn = QtWidgets.QPushButton("Rename")
        rename_btn.setMinimumHeight(32)
        # Add tooltip description
        self._add_tooltip(rename_btn, "Rename")
        rename_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, 
                    stop:0 #383838, stop:1 #48BB78);
                border: 1px solid #666666;
                border-radius: 4px;
                color: #2D2D2D;
                font-weight: bold;
                padding: 5px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, 
                    stop:0 #6ECC7F, stop:1 #5CBB6D);
                border-color: rgba(255, 255, 255, 0.5);
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, 
                    stop:0 #48BB78, stop:1 #3AA356);
                color: #2D2D2D;
            }
        """)
        rename_btn.clicked.connect(partial(self.run_rename_tool, "sequential_ui"))
        rename_number_layout.addWidget(rename_btn)
        
        group_rename_number.setLayout(rename_number_layout)
        rename_layout.addWidget(group_rename_number)
        
        # Utility Tools Section
        group_utilities = QtWidgets.QGroupBox("Utility Tools")
        group_utilities.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                font-size: 12px;
                color: #cccccc;
                border: 1px solid rgba(255, 255, 255, 0.3);
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
                background-color: #2D2D2D;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 7px;
                padding: 0 5px 0 5px;
            }
        """)
        
        utilities_layout = QtWidgets.QGridLayout()
        utilities_layout.setSpacing(5)
        
        utility_tools = [
            ("Upper Case", "upper"),
            ("Lower Case", "lower"),
            ("Title Case", "title"),
            ("Camel Case", "camel"),
            ("Fix Duplicates", "fix_duplicates"),
            ("Fix Shape Names", "fix_shapes")
        ]
        
        for i, (text, action) in enumerate(utility_tools):
            btn = QtWidgets.QPushButton(text)
            btn.setMinimumHeight(28)
            btn.setStyleSheet(self._get_button_style())
            btn.clicked.connect(partial(self.run_rename_tool, action))
            utilities_layout.addWidget(btn, i // 2, i % 2)
        
        group_utilities.setLayout(utilities_layout)
        rename_layout.addWidget(group_utilities)
        
        # Clear All Fields - Full width button
        clear_btn = QtWidgets.QPushButton("Clear All Fields")
        clear_btn.setMinimumHeight(35)
        clear_btn.setStyleSheet("""
            QPushButton {
                background-color: #4A4A4A;
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, 
                stop:0 #383838, stop:1 #48BB78);
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                font-weight: bold;
                padding: 8px;
                margin-top: 5px;
            }
            QPushButton:hover {
                background-color: #ffffff;
                border-color: #ffffff;
                color: #2D2D2D;
            }
            QPushButton:pressed {
                background-color: #e0e0e0;
                border-color: #ffffff;
            }
        """)
        clear_btn.clicked.connect(partial(self.run_rename_tool, "clear_fields"))
        rename_layout.addWidget(clear_btn)
        
        rename_layout.addStretch()
        tab_widget.addTab(rename_tab, "Rename")
        
        # ==================== OTHERS TAB ====================
        others_tab = QtWidgets.QWidget()
        others_layout = QtWidgets.QVBoxLayout(others_tab)
        others_layout.setSpacing(8)
        others_layout.setContentsMargins(8, 8, 8, 8)
        
        # Others Management Section
        group_others = QtWidgets.QGroupBox("Sets")
        group_others.setStyleSheet("""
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
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #ffffff;
                border-color: #ffffff;
                color: #2D2D2D;
            }
            QPushButton:pressed {
                background-color: #e0e0e0;
                border-color: #ffffff;
            }
        """)
        others_layout_grid = QtWidgets.QGridLayout()
        others_layout_grid.setSpacing(8)
        others_layout_grid.setContentsMargins(8, 8, 8, 8)
        
        # Create Set button
        btn_create_set = QtWidgets.QPushButton("Create Set")
        btn_create_set.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        btn_create_set.setMinimumHeight(30)
        btn_create_set.clicked.connect(self.run_sets_create)
        others_layout_grid.addWidget(btn_create_set, 0, 0)

        # Add Set button
        btn_add_set = QtWidgets.QPushButton("Add Set")
        btn_add_set.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        btn_add_set.setMinimumHeight(30)
        btn_add_set.clicked.connect(self.run_sets_add)
        others_layout_grid.addWidget(btn_add_set, 0, 1)

        # Remove Set button
        btn_remove_set = QtWidgets.QPushButton("Remove Set")
        btn_remove_set.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        btn_remove_set.setMinimumHeight(30)
        btn_remove_set.clicked.connect(self.run_sets_remove)
        others_layout_grid.addWidget(btn_remove_set, 0, 2)
        
        group_others.setLayout(others_layout_grid)
        others_layout.addWidget(group_others)
        
        # Tools Management Section
        group_tools = QtWidgets.QGroupBox("Tools")
        group_tools.setStyleSheet("""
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
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #ffffff;
                border-color: #ffffff;
                color: #2D2D2D;
            }
            QPushButton:pressed {
                background-color: #e0e0e0;
                border-color: #ffffff;
            }
        """)
        tools_layout = QtWidgets.QGridLayout()
        
        # Create joint checkbox for rivet - placed at the top
        self.checkbox_rivet_joint = QtWidgets.QCheckBox("Create Joint")
        self.checkbox_rivet_joint.setStyleSheet("""
            QCheckBox {
                color: #e2e8f0;
                font-weight: bold;
                spacing: 8px;
            }
            QCheckBox::indicator {
                width: 16px;
                height: 16px;
            }
            QCheckBox::indicator:unchecked {
                border: 2px solid #666666;
                border-radius: 3px;
                background-color: #2D2D2D;
            }
            QCheckBox::indicator:checked {
                border: 2px solid #cccccc;
                border-radius: 3px;
                background-color: #48BB78;
            }
        """)
        tools_layout.addWidget(self.checkbox_rivet_joint, 0, 0, 1, 2)  # Row 0, spans columns 0-1
        
        # Rivet button
        btn_rivet = QtWidgets.QPushButton("Rivet")
        btn_rivet.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        btn_rivet.clicked.connect(self.run_rivet_tool)
        tools_layout.addWidget(btn_rivet, 1, 0)

        # Follicle button
        btn_follicle = QtWidgets.QPushButton("Follicle")
        btn_follicle.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        btn_follicle.clicked.connect(self.run_follicle_tool)
        tools_layout.addWidget(btn_follicle, 1, 1)
        
        # Constraint Tool button
        btn_constraint = QtWidgets.QPushButton("Constraint Tool")
        btn_constraint.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        btn_constraint.clicked.connect(self.run_constraint_tool)
        tools_layout.addWidget(btn_constraint, 2, 0, 1, 2)  # Row 2, spans columns 0-1
        
        # Pivot Space Tool button
        btn_pivot_space = QtWidgets.QPushButton("Pivot Space Tool")
        btn_pivot_space.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        btn_pivot_space.clicked.connect(self.run_pivot_space_tool)
        tools_layout.addWidget(btn_pivot_space, 3, 0, 1, 2)  # Row 3, spans columns 0-1
        
        # USD Attributes button
        btn_usd_attributes = QtWidgets.QPushButton("USD Attributes")
        btn_usd_attributes.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        btn_usd_attributes.clicked.connect(self.run_usd_attributes_tool)
        tools_layout.addWidget(btn_usd_attributes, 4, 0, 1, 2)  # Row 4, spans columns 0-1
        
        # Breathe Shapes Connect button
        btn_breathe_shapes = QtWidgets.QPushButton("Breathe Shapes")
        btn_breathe_shapes.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        btn_breathe_shapes.clicked.connect(self.run_breathe_shapes_connect_tool)
        tools_layout.addWidget(btn_breathe_shapes, 5, 0, 1, 2)  # Row 5, spans columns 0-1
        
        # BSpirit Corrective Shape button
        btn_bs_corrective = QtWidgets.QPushButton("BSpirit Corrective")
        btn_bs_corrective.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        btn_bs_corrective.setToolTip("Create corrective blend shapes using BSpirit algorithm")
        btn_bs_corrective.clicked.connect(self.run_bs_corrective_tool)
        tools_layout.addWidget(btn_bs_corrective, 6, 0, 1, 2)  # Row 6, spans columns 0-1

        # Live Annotator button
        btn_live_annotator = QtWidgets.QPushButton("Live Annotator")
        btn_live_annotator.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        btn_live_annotator.setToolTip("Create scalable in-viewport annotations live-linked to Channel Box attributes")
        btn_live_annotator.clicked.connect(self.run_live_annotator_tool)
        tools_layout.addWidget(btn_live_annotator, 7, 0, 1, 2)  # Row 7, spans columns 0-1

        group_tools.setLayout(tools_layout)
        others_layout.addWidget(group_tools)
        
        # ==================== FBX EXPORT SECTION ====================
        group_fbx_export = QtWidgets.QGroupBox("FBX Export")
        group_fbx_export.setStyleSheet("""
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
            QLineEdit {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 4px;
                font-weight: bold;
            }
            QLineEdit:focus {
                border-color: #ffffff;
            }
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #ffffff;
                border-color: #ffffff;
                color: #2D2D2D;
            }
            QPushButton:pressed {
                background-color: #e0e0e0;
                border-color: #ffffff;
            }
            QLabel {
                color: #e2e8f0;
                font-weight: bold;
            }
        """)
        fbx_layout = QtWidgets.QVBoxLayout()
        fbx_layout.setSpacing(8)
        
        # Export path layout
        path_layout = QtWidgets.QHBoxLayout()
        path_layout.setSpacing(8)
        
        path_label = QtWidgets.QLabel("Export Path:")
        path_label.setMinimumWidth(80)
        self.fbx_export_path_input = QtWidgets.QLineEdit()
        self.fbx_export_path_input.setPlaceholderText("Select export path...")
        
        self.fbx_export_browse_btn = QtWidgets.QPushButton("Browse")
        self.fbx_export_browse_btn.setMaximumWidth(80)
        self.fbx_export_browse_btn.clicked.connect(self.fbx_export_browse_path)
        
        path_layout.addWidget(path_label)
        path_layout.addWidget(self.fbx_export_path_input)
        path_layout.addWidget(self.fbx_export_browse_btn)
        
        fbx_layout.addLayout(path_layout)
        
        # Scale value layout
        scale_layout = QtWidgets.QHBoxLayout()
        scale_layout.setSpacing(8)
        
        scale_label = QtWidgets.QLabel("Scale Value:")
        scale_label.setMinimumWidth(80)
        self.fbx_export_scale = QtWidgets.QDoubleSpinBox()
        self.fbx_export_scale.setMinimum(0.1)
        self.fbx_export_scale.setMaximum(1000.0)
        self.fbx_export_scale.setValue(10.0)
        self.fbx_export_scale.setSingleStep(1.0)
        self.fbx_export_scale.setDecimals(1)
        
        scale_layout.addWidget(scale_label)
        scale_layout.addWidget(self.fbx_export_scale)
        scale_layout.addStretch()
        
        fbx_layout.addLayout(scale_layout)
        
        # Export button
        self.fbx_export_btn = QtWidgets.QPushButton("Export Selected Geometries to FBX")
        self.fbx_export_btn.setMinimumHeight(35)
        self.fbx_export_btn.setStyleSheet("""
            QPushButton {
                background-color: #48bb78;
                border: 2px solid #666666;
                border-radius: 4px;
                color: #ffffff;
                padding: 8px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #5cc98a;
                border-color: #ffffff;
            }
            QPushButton:pressed {
                background-color: #3a9a63;
                border-color: #ffffff;
            }
        """)
        self.fbx_export_btn.clicked.connect(self.run_fbx_export)
        fbx_layout.addWidget(self.fbx_export_btn)
        
        group_fbx_export.setLayout(fbx_layout)
        others_layout.addWidget(group_fbx_export)
        
        others_layout.addStretch()
        tab_widget.addTab(others_tab, "Others")
        
        # Add tab widget to main layout
        layout.addWidget(tab_widget)
        
        # Separator and close
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.HLine)
        sep.setFrameShadow(QtWidgets.QFrame.Sunken)
        layout.addWidget(sep)

        # Action Buttons
        button_layout = QtWidgets.QHBoxLayout()
        
        # Close Button
        self.btn_close = QtWidgets.QPushButton("Close")
        self.btn_close.setIcon(style.standardIcon(ICON_MAP['close']))
        self.btn_close.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self.btn_close.setStyleSheet("""
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #ffffff;
                border-color: #ffffff;
                color: #2D2D2D;
            }
            QPushButton:pressed {
                background-color: #e0e0e0;
                border-color: #ffffff;
            }
        """)
        self.btn_close.clicked.connect(self.close)
        
        button_layout.addWidget(self.btn_close)
        layout.addLayout(button_layout)

    # ==================== OPTIMIZED TOOL METHODS ====================
    
    def _create_joint_center_button(self, tool_name):
        """Create Joint @ Center button with custom icon"""
        # Load custom jointAtCenter icon - try multiple paths
        icon_filename = "rigX_jointAtCenter.png"
        icon_path = None
        
        # Try multiple icon paths (similar to rigx_ui_banner.py pattern)
        possible_paths = []
        
        # Try to find rigX root from current file location
        try:
            repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir, os.pardir, os.pardir))
            possible_paths.append(os.path.join(repo_root, "config", "icons", icon_filename))
        except:
            pass
        
        # Maya preferences icons folders (common versions)
        for maya_version in ["2024", "2023", "2022", "2020"]:
            possible_paths.append(
                os.path.join(os.path.expanduser("~"), "Documents", "maya", maya_version, "prefs", "icons", icon_filename)
            )
        
        # Try to find icon in any of the possible paths
        for path in possible_paths:
            if path and os.path.exists(path):
                icon_path = path
                break
        
        if icon_path and os.path.exists(icon_path):
            joint_icon = QtGui.QIcon(icon_path)
            btn = QtWidgets.QPushButton(joint_icon, tool_name)
            # Set proper alignment for icon and text
            btn.setStyleSheet("""
                QPushButton {
                    text-align: center;
                    padding-left: 4px;
                    padding-right: 8px;
                    padding-top: 4px;
                    padding-bottom: 4px;
                }
                QPushButton QIcon {
                    margin-right: 4px;
                }
            """)
        else:
            # Fallback to standard button if icon not found
            btn = QtWidgets.QPushButton(tool_name)
            print(f"Warning: Joint @ Center icon not found at {icon_path}")
        
        return btn

    def _add_tooltip(self, button, tool_name):
        """Add tooltip descriptions for buttons"""
        tooltips = {
            "Joint @ Center": "Create a joint at the center of selected objects, vert, edges or faces",
            "Curve to Joint": "Create joints along a selected curve based on curve length",
            "Joint to Curve": "Create a curve through the selected joint chain",
            "Inbetween Joints": "Create joints between two selected joints",
            "Rotation to Orient": "Convert rotation values to joint orient values",
            "Orient to Rotation": "Convert joint orient values to rotation values",
            "Offset Groups": "Create offset groups for selected objects",
            "Re-Skin": "Re-skin selected objects",
            "CometJointOrient Tool": "Open the full CometJointOrient tool for advanced joint orientation",
            "Search And Replace": "Search for text in object names and replace with new text",
            "Add Prefix": "Add a prefix to the beginning of selected object names",
            "Add Suffix": "Add a suffix to the end of selected object names",
            "Rename": "Rename selected objects with sequential numbering"
        }
        
        if tool_name in tooltips:
            button.setToolTip(tooltips[tool_name])

    def _on_slider_changed(self, value):
        """Handle slider value change - convert to float and update spinbox"""
        float_value = value / 10.0  # Convert 0-100 to 0.0-10.0
        self.radius_spinbox.blockSignals(True)
        self.radius_spinbox.setValue(float_value)
        self.radius_spinbox.blockSignals(False)
        self.apply_joint_radius()

    def _on_spinbox_changed(self, value):
        """Handle spinbox value change - convert to int and update slider"""
        int_value = int(value * 10)  # Convert 0.0-10.0 to 0-100
        self.radius_slider.blockSignals(True)
        self.radius_slider.setValue(int_value)
        self.radius_slider.blockSignals(False)
        self.apply_joint_radius()

    def apply_joint_radius(self):
        """Apply radius to selected joints or all joints if none selected"""
        try:
            import maya.cmds as cmds
            
            radius_value = self.radius_spinbox.value()
            
            # Get selected objects
            selection = cmds.ls(selection=True)
            
            # Filter for joints only
            joints = []
            if selection:
                # Check if any selected objects are joints
                for obj in selection:
                    if cmds.nodeType(obj) == "joint":
                        joints.append(obj)
                    else:
                        # Check if it's a transform with joint shape
                        shapes = cmds.listRelatives(obj, shapes=True, type="joint")
                        if shapes:
                            joints.append(obj)
            
            # If no joints selected, get all joints in scene
            if not joints:
                joints = cmds.ls(type="joint")
                if not joints:
                    return  # No joints found, silently return
            
            # Apply radius to joints
            for joint in joints:
                try:
                    cmds.setAttr(f"{joint}.radius", radius_value)
                except Exception as e:
                    print(f"Warning: Could not set radius for {joint}: {e}")
                    continue
            
        except Exception as e:
            cmds.warning(f"Error applying joint radius: {str(e)}")

    def run_quick_tool(self, tool_name):
        """Run quick tools based on name"""
        if not self.tool_instance:
            from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
            self.tool_instance = RigXUtilityTools()
        
        if tool_name == "Offset Groups":
            self.tool_instance.run_offset_group_tool()
        elif tool_name == "Joint @ Center":
            self.tool_instance.run_joint_at_center_tool()
        elif tool_name == "Curve to Joint":
            self.tool_instance.run_curve_to_joint_tool()
        elif tool_name == "Joint to Curve":
            self.show_joint_to_curve_dialog()
        elif tool_name == "Inbetween Joints":
            self.tool_instance.run_inbetween_joints_tool()
        elif tool_name == "Rotation to Orient":
            self.tool_instance.run_rotation_to_orient_tool()
        elif tool_name == "Orient to Rotation":
            self.tool_instance.run_orient_to_rotation_tool()
        elif tool_name == "Re-Skin":
            self.tool_instance.run_reskin_tool()
        elif tool_name == "Add Control Mapping":
            self.tool_instance.run_add_control_mapping_tool()

    def show_controller_dialog(self):
         """Show dialog for additional controller types"""
         if not self.tool_instance:
             from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
             self.tool_instance = RigXUtilityTools()
         
         # Create dialog matching main UI style
         dialog = QtWidgets.QDialog(self)
         dialog.setWindowTitle("Additional Controllers")
         dialog.setFixedSize(400, 300)
         dialog.setModal(True)
         
         # Set transparent grey background only
         dialog.setStyleSheet("""
             QDialog {
                 background-color: rgba(128, 128, 128, 0.8);
             }
         """)
         
         layout = QtWidgets.QVBoxLayout(dialog)
         layout.setSpacing(8)
         layout.setContentsMargins(8, 8, 8, 8)
         
         # Banner matching main UI
         banner_frame = QtWidgets.QFrame()
         banner_frame.setFixedHeight(40)
         banner_frame.setStyleSheet("""
             QFrame {
                 background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                     stop:0 #1b4332, stop:0.5 #2d6a4f, stop:1 #40916c);
                 border-radius: 6px;
             }
             QLabel {
                 color: white;
                 font-size: 14pt;
                 font-weight: bold;
             }
         """)
         banner_layout = QtWidgets.QHBoxLayout(banner_frame)
         banner_layout.setContentsMargins(10, 0, 10, 0)
         
         banner_label = QtWidgets.QLabel("Additional Controllers")
         banner_label.setAlignment(QtCore.Qt.AlignCenter)
         banner_layout.addWidget(banner_label)
         layout.addWidget(banner_frame)
         
         # Create scroll area like main UI
         scroll_area = QtWidgets.QScrollArea()
         scroll_area.setWidgetResizable(True)
         scroll_area.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
         scroll_area.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
         
         scroll_widget = QtWidgets.QWidget()
         scroll_layout = QtWidgets.QVBoxLayout(scroll_widget)
         scroll_layout.setSpacing(8)
         
         # Controller group box
         group_controllers = QtWidgets.QGroupBox("Controller Types")
         controllers_layout = QtWidgets.QGridLayout()
         controllers_layout.setSpacing(6)
         
         # Additional controller types
         additional_types = ["FatCross", "Cone", "Rombus", "SingleNormal", "FourNormal", "Dumbell", "ArrowOnBall", "Pin"]
 
         # Icons directory and mapping for more dialog controllers
         _script_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))))
         _icons_dir = os.path.join(_script_dir, "config", "icons")
         more_icon_map = {
             "FatCross": "rigX_ctrl_fatcross_64.png",
             "Cone": "rigX_ctrl_cone_64.png",
             "Rombus": "rigX_ctrl_rombus_64.png",
             "SingleNormal": "rigX_ctrl_singlenormal_64.png",
             "FourNormal": "rigX_ctrl_fournormal_64.png",
             "Dumbell": "rigX_ctrl_dumbell_64.png",
             "ArrowOnBall": "rigX_ctrl_arrowonball_64.png",
             "Pin": "rigX_ctrl_pin_64.png",
         }
         
         for i, ctrl_type in enumerate(additional_types):
             icon_file = more_icon_map.get(ctrl_type)
             btn_icon = None
             if icon_file:
                 icon_path = os.path.join(_icons_dir, icon_file)
                 if os.path.exists(icon_path):
                     btn_icon = QtGui.QIcon(icon_path)
             if btn_icon is not None:
                 btn = QtWidgets.QPushButton(btn_icon, ctrl_type)
                 btn.setIconSize(QtCore.QSize(24, 24))
             else:
                 btn = QtWidgets.QPushButton(ctrl_type)
             btn.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
             btn.setMinimumHeight(30)
             # Use Maya default font and white color with hover effects
             btn.setStyleSheet("""
                 QPushButton {
                     background-color: rgba(74, 85, 104, 0.8);
                     border: 1px solid #666666;
                     border-radius: 4px;
                     padding: 6px;
                     color: white;
                     font-weight: bold;
                 }
                 QPushButton:hover {
                     background-color: rgba(255, 255, 255, 0.9);
                     border-color: #ffffff;
                     color: #2D2D2D;
                 }
                 QPushButton:pressed {
                     background-color: rgba(224, 224, 224, 0.9);
                     border-color: #ffffff;
                 }
             """)
             from functools import partial
             btn.clicked.connect(partial(self.run_create_controller_tool, ctrl_type))
             controllers_layout.addWidget(btn, i // 3, i % 3)
         
         group_controllers.setLayout(controllers_layout)
         scroll_layout.addWidget(group_controllers)
         
         # Add stretch
         scroll_layout.addStretch()
         
         # Set the scroll widget
         scroll_area.setWidget(scroll_widget)
         layout.addWidget(scroll_area)
         
         # Separator and close buttons like main UI
         sep = QtWidgets.QFrame()
         sep.setFrameShape(QtWidgets.QFrame.HLine)
         sep.setFrameShadow(QtWidgets.QFrame.Sunken)
         layout.addWidget(sep)
         
         # Action Buttons
         button_layout = QtWidgets.QHBoxLayout()
         
         # Close Button
         close_btn = QtWidgets.QPushButton("Close")
         close_btn.setIcon(QtWidgets.QApplication.instance().style().standardIcon(QtWidgets.QStyle.SP_DialogCloseButton))
         close_btn.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
         close_btn.setStyleSheet("""
             QPushButton {
                 background-color: #4A4A4A;
                 border: 1px solid #666666;
                 border-radius: 4px;
                 color: #e2e8f0;
                 padding: 8px;
                 font-weight: bold;
             }
             QPushButton:hover {
                 background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                     stop:0 #ffffff, stop:0.5 #f0f0f0, stop:1 #e0e0e0);
                 border-color: #ffffff;
                 color: #2D2D2D;
             }
             QPushButton:pressed {
                 background-color: #e0e0e0;
                 border-color: #ffffff;
             }
         """)
         close_btn.clicked.connect(dialog.close)
         
         button_layout.addWidget(close_btn)
         layout.addLayout(button_layout)
         
         dialog.exec_()

    def show_joint_to_curve_dialog(self):
        """Dialog to configure Joint to Curve options and execute the tool."""
        if not self.tool_instance:
            from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
            self.tool_instance = RigXUtilityTools()
        
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle("Joint to Curve")
        dialog.setModal(False)
        dialog.setWindowModality(QtCore.Qt.NonModal)
        dialog.setFixedSize(380, 220)
        
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        
        # Joints picker
        joints_row = QtWidgets.QHBoxLayout()
        joints_row.addWidget(QtWidgets.QLabel("Joints (comma-separated):"))
        joints_edit = QtWidgets.QLineEdit()
        joints_edit.setPlaceholderText("Leave empty to use current selection")
        pick_btn = QtWidgets.QPushButton("Pick")
        def _on_pick():
            if not MAYA_AVAILABLE:
                QtWidgets.QMessageBox.warning(dialog, "Pick Joints", "Maya is not available.")
                return
            try:
                sel = cmds.ls(sl=True, type='joint') or []
                joints_edit.setText(",".join(sel))
            except Exception as exc:
                QtWidgets.QMessageBox.critical(dialog, "Pick Joints", f"Failed to read selection: {exc}")
        pick_btn.clicked.connect(_on_pick)
        joints_row.addWidget(joints_edit, 1)
        joints_row.addWidget(pick_btn)
        layout.addLayout(joints_row)
        
        # Degree selection
        deg_row = QtWidgets.QHBoxLayout()
        deg_row.addWidget(QtWidgets.QLabel("Degree:"))
        degree_cb = QtWidgets.QComboBox()
        degree_cb.addItems(["Auto", "1 (Linear)", "2 (Quadratic)", "3 (Cubic)"])
        deg_row.addWidget(degree_cb, 1)
        layout.addLayout(deg_row)
        
        # Curve type (CV / EP)
        type_row = QtWidgets.QHBoxLayout()
        type_row.addWidget(QtWidgets.QLabel("Curve Type:"))
        type_cb = QtWidgets.QComboBox()
        type_cb.addItems(["CV", "EP"])  # default CV
        type_row.addWidget(type_cb, 1)
        layout.addLayout(type_row)
        
        # Buttons
        btns = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        layout.addWidget(btns)
        
        def _on_accept():
            # Parse joints
            text = joints_edit.text().strip()
            if text:
                joints = [j.strip() for j in text.split(',') if j.strip()]
            else:
                joints = None  # backend will use selection
            # Degree
            idx = degree_cb.currentIndex()
            if idx == 0:
                degree = None
            elif idx == 1:
                degree = 1
            elif idx == 2:
                degree = 2
            else:
                degree = 3
            # Curve type
            curve_type = type_cb.currentText()
            try:
                self.tool_instance.run_joint_to_curve_tool(joints=joints, degree=degree, curve_type=curve_type)
            except Exception as exc:
                QtWidgets.QMessageBox.critical(dialog, "Joint to Curve", f"Error: {exc}")
                return
            dialog.accept()
        
        btns.accepted.connect(_on_accept)
        btns.rejected.connect(dialog.reject)
        
        # Keep dialog alive (modeless)
        self._j2c_dialog = dialog
        def _clear_ref(*_args):
            try:
                self._j2c_dialog = None
            except Exception:
                pass
        dialog.finished.connect(_clear_ref)
        dialog.show()

    def run_create_controller_tool(self, controller_type):
        """Run controller creation tool"""
        if not self.tool_instance:
            from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
            self.tool_instance = RigXUtilityTools()
        self.tool_instance.run_create_controller_tool(controller_type)

    def run_override_color_tool(self, color_index):
        """Run color override tool"""
        if not self.tool_instance:
            from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
            self.tool_instance = RigXUtilityTools()
        self.tool_instance.run_override_color_tool(color_index)

    def run_orient_joint_tool(self, orientation_type):
        """Run joint orientation tool"""
        if not self.tool_instance:
            from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
            self.tool_instance = RigXUtilityTools()
        self.tool_instance.run_orient_joint_tool(orientation_type)

    def run_add_attribute_tool(self, attr_type):
        """Run add attribute tool"""
        if not self.tool_instance:
            from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
            self.tool_instance = RigXUtilityTools()
        self.tool_instance.run_add_attribute_tool(attr_type)

    # ===== Attribute Manager handlers =====
    def refresh_attribute_list(self):
        # List UI removed; nothing to refresh
        pass

    def _selected_attr_names(self):
        try:
            import maya.cmds as cmds
            # Query selected main attributes from Maya's Channel Box
            attrs = cmds.channelBox('mainChannelBox', query=True, selectedMainAttributes=True) or []
            # Ensure list of unique strings
            return list(dict.fromkeys([a for a in attrs if isinstance(a, str) and a]))
        except Exception:
            return []

    def add_attribute_dialog(self):
        try:
            from PySide2 import QtWidgets
            dialog = QtWidgets.QDialog(self)
            dialog.setWindowTitle("Add Attribute")
            dialog.setModal(True)
            layout = QtWidgets.QFormLayout(dialog)
            name_edit = QtWidgets.QLineEdit()
            type_combo = QtWidgets.QComboBox()
            type_combo.addItems(["double", "long", "bool", "enum"])
            enum_edit = QtWidgets.QLineEdit()
            enum_edit.setPlaceholderText("enum1:enum2:enum3")
            min_spin = QtWidgets.QDoubleSpinBox()
            min_spin.setRange(-1e9, 1e9)
            min_spin.setDecimals(4)
            min_spin.setValue(0.0)
            max_spin = QtWidgets.QDoubleSpinBox()
            max_spin.setRange(-1e9, 1e9)
            max_spin.setDecimals(4)
            max_spin.setValue(1.0)
            def _toggle_minmax(idx):
                t = type_combo.currentText()
                enabled = t in ["double", "long"]
                min_spin.setEnabled(enabled)
                max_spin.setEnabled(enabled)
                enum_edit.setEnabled(t == "enum")
            type_combo.currentIndexChanged.connect(_toggle_minmax)
            _toggle_minmax(0)
            layout.addRow("Name", name_edit)
            layout.addRow("Type", type_combo)
            layout.addRow("Enum", enum_edit)
            layout.addRow("Min", min_spin)
            layout.addRow("Max", max_spin)
            btns = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
            layout.addRow(btns)
            btns.accepted.connect(dialog.accept)
            btns.rejected.connect(dialog.reject)
            if dialog.exec_() == QtWidgets.QDialog.Accepted:
                name = name_edit.text().strip()
                attr_type = type_combo.currentText()
                enum_def = enum_edit.text().strip()
                min_val = min_spin.value()
                max_val = max_spin.value()
                if not name:
                    QtWidgets.QMessageBox.warning(self, "Add Attribute", "Please enter an attribute name")
                    return
                if not self.tool_instance:
                    from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
                    self.tool_instance = RigXUtilityTools()
                self.tool_instance.attribute_manager("add", [name], {"type": attr_type, "enum": enum_def, "min": min_val, "max": max_val})
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Add Attribute", f"Error: {e}")

    def remove_selected_attributes(self):
        try:
            names = self._selected_attr_names()
            if not names:
                QtWidgets.QMessageBox.information(self, "Remove Attribute", "Select attribute(s) in the Channel Box")
                return
            if not self.tool_instance:
                from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
                self.tool_instance = RigXUtilityTools()
            self.tool_instance.attribute_manager("remove", names)
            self.refresh_attribute_list()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Remove Attribute", f"Error: {e}")

    def apply_attr_action_to_selection(self, action):
        try:
            names = self._selected_attr_names()
            if not names and action in ["lock", "unlock", "hide", "unhide"]:
                QtWidgets.QMessageBox.information(self, action.title(), "Select attribute(s) in the Channel Box")
                return
            if not self.tool_instance:
                from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
                self.tool_instance = RigXUtilityTools()
            self.tool_instance.attribute_manager(action, names)
            self.refresh_attribute_list()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, action.title(), f"Error: {e}")

    def show_unhide_dialog(self):
        try:
            import maya.cmds as cmds
            from PySide2 import QtWidgets
            sel = cmds.ls(selection=True) or []
            if not sel:
                QtWidgets.QMessageBox.information(self, "Unhide Attributes", "Select one or more objects in the Outliner")
                return
            if not self.tool_instance:
                from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
                self.tool_instance = RigXUtilityTools()
            # Gather hidden attributes across all selected; use intersection to show only common ones
            hidden_sets = []
            for obj in sel:
                hidden_sets.append(set(self.tool_instance.list_hidden_attributes(obj)))
            hidden_common = sorted(list(set.intersection(*hidden_sets))) if hidden_sets else []
            if not hidden_common:
                QtWidgets.QMessageBox.information(self, "Unhide Attributes", "No hidden user-defined attributes found on all selected objects")
                return
            # Multi-select dialog
            dialog = QtWidgets.QDialog(self)
            dialog.setWindowTitle("Unhide Attributes")
            layout = QtWidgets.QVBoxLayout(dialog)
            list_widget = QtWidgets.QListWidget()
            list_widget.setSelectionMode(QtWidgets.QAbstractItemView.MultiSelection)
            for a in hidden_common:
                list_widget.addItem(a)
            layout.addWidget(list_widget)
            btns = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
            layout.addWidget(btns)
            btns.accepted.connect(dialog.accept)
            btns.rejected.connect(dialog.reject)
            if dialog.exec_() == QtWidgets.QDialog.Accepted:
                names = [i.text() for i in list_widget.selectedItems()]
                if not names:
                    return
                # Apply unhide across all selected objects
                self.tool_instance.attribute_manager("unhide", names)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Unhide Attributes", f"Error: {e}")

    def transfer_selected_attribute(self):
        try:
            import maya.cmds as cmds
            names = self._selected_attr_names()
            if len(names) != 1:
                QtWidgets.QMessageBox.information(self, "Transfer Attribute", "Select exactly one attribute in the Channel Box")
                return
            sel = cmds.ls(selection=True) or []
            if len(sel) != 2:
                QtWidgets.QMessageBox.information(self, "Transfer Attribute", "Select exactly two objects (TARGET first, then SOURCE)")
                return
            if not self.tool_instance:
                from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
                self.tool_instance = RigXUtilityTools()
            # User flow: target first, then source
            target_obj = sel[0]
            source_obj = sel[1]
            self.tool_instance.attribute_manager("transfer", names, {"source": source_obj, "target": target_obj})
            self.refresh_attribute_list()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Transfer Attribute", f"Error: {e}")


    def run_lock_hide_attributes_tool(self, action_type):
        """Run lock/hide attributes tool"""
        if not self.tool_instance:
            from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
            self.tool_instance = RigXUtilityTools()
        self.tool_instance.run_lock_hide_attributes_tool(action_type)

    def run_copy_weights_tool(self, copy_type):
        """Run copy weights tool"""
        if not self.tool_instance:
            from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
            self.tool_instance = RigXUtilityTools()
        self.tool_instance.run_copy_weights_tool(copy_type)

    def run_create_sets_tool(self, set_type):
        """Run create sets tool"""
        if not self.tool_instance:
            from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
            self.tool_instance = RigXUtilityTools()
        self.tool_instance.run_create_sets_tool(set_type)

    def run_add_to_sets_tool(self, set_type):
        """Run add to sets tool"""
        if not self.tool_instance:
            from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
            self.tool_instance = RigXUtilityTools()
        self.tool_instance.run_add_to_sets_tool(set_type)

    # ===== Sets minimal MEL-backed actions =====
    def run_sets_create(self):
        try:
            if not MAYA_AVAILABLE:
                QtWidgets.QMessageBox.warning(self, "Create Set", "Maya is not available.")
                return
            import maya.mel as mel
            # Create with default name "set1" (user can rename later)
            mel.eval('sets -name "set1";')
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Create Set", f"Error: {e}")

    def run_sets_add(self):
        try:
            if not MAYA_AVAILABLE:
                QtWidgets.QMessageBox.warning(self, "Add Set", "Maya is not available.")
                return
            import maya.cmds as cmds
            from rigging_pipeline.utils.rig_utils.utils_sets import add_objects_to_set
            
            sel = cmds.ls(selection=True) or []
            if len(sel) < 2:
                QtWidgets.QMessageBox.information(self, "Add Set", "Select objects and finally the target set (last).")
                return
            target_set = sel[-1]
            if cmds.nodeType(target_set) != "objectSet":
                QtWidgets.QMessageBox.warning(self, "Add Set", "The last selected item must be a set.")
                return
            members = [s for s in sel[:-1] if s and s != target_set and cmds.objExists(s) and cmds.nodeType(s) != "objectSet"]
            if not members:
                QtWidgets.QMessageBox.information(self, "Add Set", "No members to add. Select objects then the set.")
                return
            
            if add_objects_to_set(target_set, members):
                QtWidgets.QMessageBox.information(self, "Add Set", f"Added {len(members)} object(s) to set '{target_set}'")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Add Set", f"Error: {e}")

    def run_character_set_create(self):
        """Create character sets structure"""
        try:
            if not MAYA_AVAILABLE:
                QtWidgets.QMessageBox.warning(self, "Character Set", "Maya is not available.")
                return
            if not self.tool_instance:
                from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
                self.tool_instance = RigXUtilityTools()
            self.tool_instance.run_create_character_sets()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Character Set", f"Error: {e}")
    
    def run_sets_remove(self):
        try:
            if not MAYA_AVAILABLE:
                QtWidgets.QMessageBox.warning(self, "Remove Set", "Maya is not available.")
                return
            import maya.cmds as cmds
            from rigging_pipeline.utils.rig_utils.utils_sets import remove_objects_from_sets
            
            sel = cmds.ls(selection=True) or []
            if len(sel) < 2:
                QtWidgets.QMessageBox.information(self, "Remove Set", "Select members and finally the target set (last).")
                return
            target_set = sel[-1]
            if cmds.nodeType(target_set) != "objectSet":
                QtWidgets.QMessageBox.warning(self, "Remove Set", "The last selected item must be a set.")
                return
            members = [s for s in sel[:-1] if s and s != target_set and cmds.objExists(s) and cmds.nodeType(s) != "objectSet"]
            if not members:
                QtWidgets.QMessageBox.information(self, "Remove Set", "No members to remove. Select objects then the set.")
                return
            
            # Remove objects from the specific set
            for member in members:
                try:
                    if cmds.sets(member, isMember=target_set):
                        cmds.sets(member, remove=target_set)
                except Exception:
                    pass
            
            QtWidgets.QMessageBox.information(self, "Remove Set", f"Removed {len(members)} object(s) from set '{target_set}'")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Remove Set", f"Error: {e}")

    def run_rivet_tool(self):
        """Run rivet tool"""
        try:
            if not MAYA_AVAILABLE:
                QtWidgets.QMessageBox.warning(self, "Rivet Tool", "Maya is not available.")
                return
            
            if not self.tool_instance:
                from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
                self.tool_instance = RigXUtilityTools()
            
            # Get checkbox state
            create_joint = self.checkbox_rivet_joint.isChecked()
            self.tool_instance.run_rivet_tool(create_joint=create_joint)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Rivet Tool", f"Error: {e}")

    def run_follicle_tool(self):
        """Run follicle tool"""
        try:
            if not MAYA_AVAILABLE:
                QtWidgets.QMessageBox.warning(self, "Follicle Tool", "Maya is not available.")
                return
            
            if not self.tool_instance:
                from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
                self.tool_instance = RigXUtilityTools()
            
            self.tool_instance.run_follicle_tool()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Follicle Tool", f"Error: {e}")
    
    def run_constraint_tool(self):
        """Run constraint tool"""
        try:
            if not MAYA_AVAILABLE:
                QtWidgets.QMessageBox.warning(self, "Constraint Tool", "Maya is not available.")
                return
            show_constraint_tool_window()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Constraint Tool", f"Error: {e}")
    
    def run_pivot_space_tool(self):
        """Run pivot space tool"""
        try:
            if not MAYA_AVAILABLE:
                QtWidgets.QMessageBox.warning(self, "Pivot Space Tool", "Maya is not available.")
                return
            show_pivot_space_tool()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Pivot Space Tool", f"Error: {e}")
    
    def run_usd_attributes_tool(self):
        """Run USD Attributes tool"""
        try:
            if not MAYA_AVAILABLE:
                QtWidgets.QMessageBox.warning(self, "USD Attributes", "Maya is not available.")
                return
            
            if not self.tool_instance:
                from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
                self.tool_instance = RigXUtilityTools()
            
            self.tool_instance.run_usd_attributes_tool()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "USD Attributes", f"Error: {e}")
    
    def run_breathe_shapes_connect_tool(self):
        """Run Breathe Shapes Connect tool"""
        try:
            if not MAYA_AVAILABLE:
                QtWidgets.QMessageBox.warning(self, "Breathe Shapes Connect", "Maya is not available.")
                return
            
            if not self.tool_instance:
                from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
                self.tool_instance = RigXUtilityTools()
            
            self.tool_instance.run_breathe_shapes_connect_tool()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Breathe Shapes Connect", f"Error: {e}")
    
    def run_bs_corrective_tool(self):
        """Run BSpirit Corrective Shape tool"""
        try:
            if not MAYA_AVAILABLE:
                QtWidgets.QMessageBox.warning(self, "BSpirit Corrective", "Maya is not available.")
                return
            
            if not self.tool_instance:
                from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
                self.tool_instance = RigXUtilityTools()
            
            self.tool_instance.run_bs_corrective_tool()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "BSpirit Corrective", f"Error: {e}")

    def run_live_annotator_tool(self):
        """Run Live Annotator tool"""
        try:
            if not MAYA_AVAILABLE:
                QtWidgets.QMessageBox.warning(self, "Live Annotator", "Maya is not available.")
                return

            from rigging_pipeline.tools.ui_core.rigx_liveAnnotator import show_live_annotator_tool
            show_live_annotator_tool()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Live Annotator", f"Error: {e}")

    def fbx_export_browse_path(self):
        """Browse for FBX export path"""
        try:
            # Get the file dialog
            file_path = QtWidgets.QFileDialog.getSaveFileName(
                self,
                "Select FBX Export Location",
                "",
                "FBX Files (*.fbx);;All Files (*.*)"
            )
            
            if file_path[0]:  # file_path is a tuple (filename, filter)
                self.fbx_export_path_input.setText(file_path[0])
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Browse Error", f"Error opening file dialog: {str(e)}")
    
    def run_fbx_export(self):
        """Run FBX export tool"""
        try:
            if not MAYA_AVAILABLE:
                QtWidgets.QMessageBox.warning(self, "FBX Export", "Maya is not available.")
                return
            
            if not self.tool_instance:
                from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
                self.tool_instance = RigXUtilityTools()
            
            # Get export parameters from UI
            export_path = self.fbx_export_path_input.text().strip()
            scale_value = self.fbx_export_scale.value()
            
            # Call the FBX export tool
            self.tool_instance.run_fbx_export(export_path, scale_value)
            
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "FBX Export Error", f"Error: {str(e)}")

    def run_rename_tool(self, action):
        """Run rename tool based on action"""
        if not self.tool_instance:
            from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
            self.tool_instance = RigXUtilityTools()
        
        # Pass UI field values for the UI-based actions
        ui_data = {}
        if hasattr(self, 'search_field'):
            ui_data['search_text'] = self.search_field.text()
        if hasattr(self, 'replace_field'):
            ui_data['replace_text'] = self.replace_field.text()
        if hasattr(self, 'prefix_field'):
            ui_data['prefix_text'] = self.prefix_field.text()
        if hasattr(self, 'suffix_field'):
            ui_data['suffix_text'] = self.suffix_field.text()
        if hasattr(self, 'rename_field'):
            ui_data['rename_text'] = self.rename_field.text()
        if hasattr(self, 'start_spin'):
            ui_data['start_num'] = self.start_spin.value()
        if hasattr(self, 'padding_spin'):
            ui_data['padding'] = self.padding_spin.value()
        
        # Add selection mode
        if hasattr(self, 'radio_selected') and hasattr(self, 'radio_hierarchy') and hasattr(self, 'radio_all'):
            if self.radio_selected.isChecked():
                ui_data['selection_mode'] = 'selected'
            elif self.radio_hierarchy.isChecked():
                ui_data['selection_mode'] = 'hierarchy'
            elif self.radio_all.isChecked():
                ui_data['selection_mode'] = 'all'
            else:
                ui_data['selection_mode'] = 'selected'  # Default fallback
        
        # Handle special UI actions
        if action == "clear_fields":
            self._clear_rename_fields()
        else:
            self.tool_instance.run_rename_tool(action, ui_data)

    def run_joint_tool(self, action):
        """Run joint tool based on action"""
        if not self.tool_instance:
            from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
            self.tool_instance = RigXUtilityTools()
        self.tool_instance.run_joint_tool(action)

    def run_unhide_joints_tool(self):
        """Run unhide joints tool"""
        if not self.tool_instance:
            from rigging_pipeline.tools.ui_core.rigx_utilityTools import RigXUtilityTools
            self.tool_instance = RigXUtilityTools()
        self.tool_instance.run_joint_tool("unhide_joints")

    def _clear_rename_fields(self):
        """Clear all rename input fields"""
        try:
            if hasattr(self, 'search_field'):
                self.search_field.clear()
            if hasattr(self, 'replace_field'):
                self.replace_field.clear()
            if hasattr(self, 'prefix_field'):
                self.prefix_field.clear()
            if hasattr(self, 'suffix_field'):
                self.suffix_field.clear()
            if hasattr(self, 'rename_field'):
                self.rename_field.clear()
            if hasattr(self, 'start_spin'):
                self.start_spin.setValue(1)
            if hasattr(self, 'padding_spin'):
                self.padding_spin.setValue(2)
            print("Cleared all rename fields")
        except Exception as e:
            print(f"Error clearing fields: {str(e)}")

    def _get_button_style(self):
        """Get consistent button styling for rename tools"""
        return """
            QPushButton {
                background-color: #2D2D2D;
                border: 1px solid rgba(255, 255, 255, 0.3);
                border-radius: 4px;
                color: #e2e8f0;
                font-weight: bold;
                padding: 5px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(255,255,255,0.1), stop:1 rgba(255,255,255,0.05));
                border-color: rgba(255, 255, 255, 0.5);
            }
            QPushButton:pressed {
                background-color: #e0e0e0;
                color: #2D2D2D;
            }
        """

    def closeEvent(self, event):
        """Handle window close event - clean up resources"""
        # Clean up any resources if needed
        try:
            # Remove from UIManager if it exists
            from rigging_pipeline.tools.ui_core.rigx_utilityTools import UIManager
            if "RigXUtilityTools" in UIManager._open_windows:
                del UIManager._open_windows["RigXUtilityTools"]
        except Exception as e:
            # If there's any error, just continue
            pass
        
        # Accept the close event
        event.accept()


# ==================== CONSTRAINT TOOL WINDOW ====================

class ConstraintToolWindow(QtWidgets.QDialog):
    """UI window for exporting and importing constraint data."""
    
    WINDOW_TITLE = "RigX Constraint Tool"
    
    def __init__(self, parent=None):
        super().__init__(parent or maya_main_window())
        
        self.setStyleSheet(THEME_STYLESHEET)
        self.setWindowTitle(self.WINDOW_TITLE)
        self.setMinimumWidth(500)
        self.setMinimumHeight(400)
        
        self._build_ui()
        self._populate_group_list()
    
    def _build_ui(self):
        """Build the UI layout."""
        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(15, 15, 15, 15)
        
        # Group selection section
        group_layout = QtWidgets.QVBoxLayout()
        group_label = QtWidgets.QLabel("Group Name:")
        group_layout.addWidget(group_label)
        
        group_hbox = QtWidgets.QHBoxLayout()
        self.group_combo = QtWidgets.QComboBox()
        self.group_combo.setEditable(True)
        self.group_combo.setMinimumHeight(30)
        group_hbox.addWidget(self.group_combo)
        
        refresh_btn = QtWidgets.QPushButton("Refresh")
        refresh_btn.setMaximumWidth(80)
        refresh_btn.clicked.connect(self._populate_group_list)
        group_hbox.addWidget(refresh_btn)
        
        group_layout.addLayout(group_hbox)
        layout.addLayout(group_layout)
        
        # Separator
        separator1 = QtWidgets.QFrame()
        separator1.setFrameShape(QtWidgets.QFrame.HLine)
        separator1.setFrameShadow(QtWidgets.QFrame.Sunken)
        layout.addWidget(separator1)
        
        # Export section
        export_label = QtWidgets.QLabel("Export Constraints")
        export_label.setStyleSheet("font-weight: bold; font-size: 12px;")
        layout.addWidget(export_label)
        
        export_path_layout = QtWidgets.QHBoxLayout()
        export_path_label = QtWidgets.QLabel("Export Path:")
        export_path_layout.addWidget(export_path_label)
        
        self.export_path_edit = QtWidgets.QLineEdit()
        self.export_path_edit.setPlaceholderText("Leave empty to use default (scene directory)")
        export_path_layout.addWidget(self.export_path_edit)
        
        browse_export_btn = QtWidgets.QPushButton("Browse...")
        browse_export_btn.setMaximumWidth(80)
        browse_export_btn.clicked.connect(self._browse_export_path)
        export_path_layout.addWidget(browse_export_btn)
        
        layout.addLayout(export_path_layout)
        
        export_btn = QtWidgets.QPushButton("Export Constraints")
        export_btn.setMinimumHeight(35)
        export_btn.setStyleSheet("font-weight: bold;")
        export_btn.clicked.connect(self._on_export)
        layout.addWidget(export_btn)
        
        # Separator
        separator2 = QtWidgets.QFrame()
        separator2.setFrameShape(QtWidgets.QFrame.HLine)
        separator2.setFrameShadow(QtWidgets.QFrame.Sunken)
        layout.addWidget(separator2)
        
        # Import section
        import_label = QtWidgets.QLabel("Import Constraints")
        import_label.setStyleSheet("font-weight: bold; font-size: 12px;")
        layout.addWidget(import_label)
        
        import_path_layout = QtWidgets.QHBoxLayout()
        import_path_label = QtWidgets.QLabel("JSON File:")
        import_path_layout.addWidget(import_path_label)
        
        self.import_path_edit = QtWidgets.QLineEdit()
        self.import_path_edit.setPlaceholderText("Select JSON file to import")
        import_path_layout.addWidget(self.import_path_edit)
        
        browse_import_btn = QtWidgets.QPushButton("Browse...")
        browse_import_btn.setMaximumWidth(80)
        browse_import_btn.clicked.connect(self._browse_import_path)
        import_path_layout.addWidget(browse_import_btn)
        
        layout.addLayout(import_path_layout)
        
        import_btn = QtWidgets.QPushButton("Import Constraints")
        import_btn.setMinimumHeight(35)
        import_btn.setStyleSheet("font-weight: bold;")
        import_btn.clicked.connect(self._on_import)
        layout.addWidget(import_btn)
        
        # Status/Log area
        separator3 = QtWidgets.QFrame()
        separator3.setFrameShape(QtWidgets.QFrame.HLine)
        separator3.setFrameShadow(QtWidgets.QFrame.Sunken)
        layout.addWidget(separator3)
        
        status_label = QtWidgets.QLabel("Status:")
        layout.addWidget(status_label)
        
        self.status_text = QtWidgets.QTextEdit()
        self.status_text.setReadOnly(True)
        self.status_text.setMaximumHeight(100)
        self.status_text.setPlaceholderText("Status messages will appear here...")
        layout.addWidget(self.status_text)
        
        # Close button
        close_btn = QtWidgets.QPushButton("Close")
        close_btn.setMinimumHeight(30)
        close_btn.clicked.connect(self.close)
        layout.addWidget(close_btn)
    
    def _populate_group_list(self):
        """Populate the group combo box with all groups in the scene."""
        if not MAYA_AVAILABLE:
            return
            
        self.group_combo.clear()
        
        # Get all transform nodes (groups)
        all_transforms = cmds.ls(type='transform', long=True) or []
        
        # Filter to get groups (nodes with children that are not shapes)
        groups = []
        for node in all_transforms:
            children = cmds.listRelatives(node, children=True, type='transform', fullPath=True) or []
            if children:  # Has transform children, likely a group
                short_name = node.split('|')[-1]
                groups.append((short_name, node))
        
        # Sort by short name
        groups.sort(key=lambda x: x[0])
        
        # Add to combo box
        for short_name, full_path in groups:
            self.group_combo.addItem(short_name, full_path)
        
        # Also add currently selected objects if they're groups
        selection = cmds.ls(selection=True, type='transform') or []
        if selection:
            selected = selection[0]
            children = cmds.listRelatives(selected, children=True, type='transform', fullPath=True) or []
            if children:
                short_name = selected.split('|')[-1]
                # Check if already in list
                found = False
                for i in range(self.group_combo.count()):
                    if self.group_combo.itemText(i) == short_name:
                        found = True
                        self.group_combo.setCurrentIndex(i)
                        break
                if not found:
                    self.group_combo.insertItem(0, short_name, selected)
                    self.group_combo.setCurrentIndex(0)
        
        self._log_status(f"Found {len(groups)} group(s) in scene")
    
    def _browse_export_path(self):
        """Open file dialog to select export path."""
        if not MAYA_AVAILABLE:
            return
            
        scene_path = cmds.file(query=True, sceneName=True)
        default_dir = os.path.dirname(scene_path) if scene_path else ""
        
        file_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Export Constraint Data",
            os.path.join(default_dir, "constraints.json"),
            "JSON Files (*.json);;All Files (*.*)"
        )
        
        if file_path:
            self.export_path_edit.setText(file_path)
    
    def _browse_import_path(self):
        """Open file dialog to select import JSON file."""
        if not MAYA_AVAILABLE:
            return
            
        scene_path = cmds.file(query=True, sceneName=True)
        default_dir = os.path.dirname(scene_path) if scene_path else ""
        
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            "Import Constraint Data",
            default_dir,
            "JSON Files (*.json);;All Files (*.*)"
        )
        
        if file_path:
            self.import_path_edit.setText(file_path)
    
    def _get_selected_group(self):
        """Get the selected group name from combo box."""
        if not MAYA_AVAILABLE:
            return None
            
        current_text = self.group_combo.currentText().strip()
        if not current_text:
            return None
        
        # Try to find the group in the scene
        if cmds.objExists(current_text):
            return current_text
        
        # Try with full path from combo data
        current_data = self.group_combo.currentData()
        if current_data and cmds.objExists(current_data):
            return current_data
        
        return None
    
    def _log_status(self, message):
        """Add a status message to the log area."""
        self.status_text.append(f"[{QtCore.QTime.currentTime().toString()}] {message}")
        # Auto-scroll to bottom
        scrollbar = self.status_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
        QtWidgets.QApplication.processEvents()
    
    def _on_export(self):
        """Handle export button click."""
        if not MAYA_AVAILABLE:
            QtWidgets.QMessageBox.warning(self, "Export Constraints", "Maya is not available.")
            return
            
        group_name = self._get_selected_group()
        if not group_name:
            QtWidgets.QMessageBox.warning(
                self,
                "No Group Selected",
                "Please select or enter a valid group name."
            )
            return
        
        export_path = self.export_path_edit.text().strip() or None
        
        self._log_status(f"Exporting constraints from group: {group_name}")
        
        try:
            result_path = rigx_export_constraint_data(group_name, export_path)
            
            if result_path:
                self._log_status(f"✓ Export successful: {result_path}")
                QtWidgets.QMessageBox.information(
                    self,
                    "Export Successful",
                    f"Constraints exported successfully to:\n{result_path}"
                )
            else:
                self._log_status("✗ Export failed - check Script Editor for details")
                QtWidgets.QMessageBox.warning(
                    self,
                    "Export Failed",
                    "Failed to export constraints. Check Script Editor for details."
                )
        except Exception as e:
            error_msg = str(e)
            self._log_status(f"✗ Export error: {error_msg}")
            QtWidgets.QMessageBox.critical(
                self,
                "Export Error",
                f"An error occurred during export:\n{error_msg}"
            )
            import traceback
            traceback.print_exc()
    
    def _on_import(self):
        """Handle import button click."""
        if not MAYA_AVAILABLE:
            QtWidgets.QMessageBox.warning(self, "Import Constraints", "Maya is not available.")
            return
            
        group_name = self._get_selected_group()
        if not group_name:
            QtWidgets.QMessageBox.warning(
                self,
                "No Group Selected",
                "Please select or enter a valid group name."
            )
            return
        
        import_path = self.import_path_edit.text().strip()
        if not import_path:
            QtWidgets.QMessageBox.warning(
                self,
                "No File Selected",
                "Please select a JSON file to import."
            )
            return
        
        if not os.path.exists(import_path):
            QtWidgets.QMessageBox.warning(
                self,
                "File Not Found",
                f"The specified file does not exist:\n{import_path}"
            )
            return
        
        self._log_status(f"Importing constraints to group: {group_name}")
        self._log_status(f"From file: {import_path}")
        
        try:
            result = rigx_import_constraint_data(group_name, import_path)
            
            if result:
                count = len(result) if isinstance(result, list) else 0
                self._log_status(f"✓ Import successful: {count} constraint(s) created")
                QtWidgets.QMessageBox.information(
                    self,
                    "Import Successful",
                    f"Successfully imported {count} constraint(s) to group:\n{group_name}"
                )
            else:
                self._log_status("✗ Import failed - check Script Editor for details")
                QtWidgets.QMessageBox.warning(
                    self,
                    "Import Failed",
                    "Failed to import constraints. Check Script Editor for details."
                )
        except Exception as e:
            error_msg = str(e)
            self._log_status(f"✗ Import error: {error_msg}")
            QtWidgets.QMessageBox.critical(
                self,
                "Import Error",
                f"An error occurred during import:\n{error_msg}"
            )
            import traceback
            traceback.print_exc()


def show_constraint_tool_window():
    """
    Create (or raise) the ConstraintToolWindow in Maya.
    This function can be bound to a shelf button or menu item.
    """
    if not MAYA_AVAILABLE:
        QtWidgets.QMessageBox.warning(None, "Constraint Tool", "Maya is not available.")
        return None
    
    # Check if window already exists
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(widget, ConstraintToolWindow):
            widget.show()
            widget.raise_()
            widget.activateWindow()
            return widget
    
    # Create new window
    win = ConstraintToolWindow()
    win.setParent(maya_main_window(), QtCore.Qt.Window)
    win.setWindowFlags(QtCore.Qt.Window)
    win.show()
    win.raise_()
    win.activateWindow()
    
    QtWidgets.QApplication.processEvents()
    return win


# ==================== PIVOT SPACE TOOL WINDOW ====================

class PivotSpaceToolUI(QtWidgets.QDialog):
    """Pivot Space Tool"""
    def __init__(self, parent=None):
        super().__init__(parent or maya_main_window())
        self.setStyleSheet(THEME_STYLESHEET)
        self.setWindowTitle("Pivot Space Tool")
        self.setFixedSize(440, 470)
        self.transform_fields = []
        self._build_ui()

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(10, 10, 10, 10)

        # Banner
        banner_frame = QtWidgets.QFrame()
        banner_frame.setFixedHeight(60)
        banner_frame.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #1b4332, stop:0.5 #2d6a4f, stop:1 #40916c);
                border-radius: 8px;
            }
            QLabel {
                color: white;
                font-size: 18pt;
                font-weight: bold;
            }
            QLabel#icon {
                padding-left: 35px;
                background: transparent;
                padding-top: 10px;
            }
            QLabel#title {
                padding-right: 35px;
            }
        """)
        banner_layout = QtWidgets.QHBoxLayout(banner_frame)
        banner_layout.setContentsMargins(0, 0, 0, 0)
        banner_layout.setSpacing(10)

        # Resolve icon from config/icons/, then Maya prefs as fallback
        icon_filename = "pivotTool.png"
        icon_path = None
        possible_paths = []
        try:
            repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir, os.pardir, os.pardir))
            possible_paths.append(os.path.join(repo_root, "config", "icons", icon_filename))
        except Exception:
            pass
        for maya_version in ["2026", "2025", "2024", "2023", "2022"]:
            possible_paths.append(
                os.path.join(os.path.expanduser("~"), "Documents", "maya", maya_version, "prefs", "icons", icon_filename)
            )
        for path in possible_paths:
            if path and os.path.exists(path):
                icon_path = path
                break

        if icon_path:
            icon_label = QtWidgets.QLabel()
            icon_label.setObjectName("icon")
            icon_pixmap = QtGui.QPixmap(icon_path)
            icon_pixmap = icon_pixmap.scaled(40, 40, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
            icon_label.setPixmap(icon_pixmap)
            banner_layout.addWidget(icon_label)

        banner_label = QtWidgets.QLabel("Pivot Space Tool")
        banner_label.setAlignment(QtCore.Qt.AlignCenter)
        banner_label.setStyleSheet("""
            QLabel {
                color: white;
                font-size: 18pt;
                font-weight: bold;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
        """)
        banner_layout.addWidget(banner_label)
        banner_layout.addStretch()
        layout.addWidget(banner_frame)

        # Main content
        content_group = QtWidgets.QGroupBox("Pivot Space Settings")
        content_layout = QtWidgets.QVBoxLayout()

        # Control selection
        control_layout = QtWidgets.QHBoxLayout()
        control_label = QtWidgets.QLabel("Control:")
        self.control_field = QtWidgets.QLineEdit()
        ctrl_select_btn = QtWidgets.QPushButton("<<<")
        ctrl_select_btn.clicked.connect(self._on_select_control)
        control_layout.addWidget(control_label)
        control_layout.addWidget(self.control_field)
        control_layout.addWidget(ctrl_select_btn)
        content_layout.addLayout(control_layout)

        # Attribute name
        attr_layout = QtWidgets.QHBoxLayout()
        attr_label = QtWidgets.QLabel("Attribute Name:")
        self.attr_field = QtWidgets.QLineEdit("pivotSpace")
        attr_layout.addWidget(attr_label)
        attr_layout.addWidget(self.attr_field)
        content_layout.addLayout(attr_layout)

        # Enum names — drives the transform field count below
        enum_layout = QtWidgets.QHBoxLayout()
        enum_label = QtWidgets.QLabel("Enum Names:")
        self.enum_field = QtWidgets.QLineEdit("transform1:transform2")
        add_btn = QtWidgets.QPushButton("+")
        add_btn.setFixedWidth(28)
        add_btn.setToolTip("Add a transform slot")
        add_btn.clicked.connect(self._on_add_transform)
        remove_btn = QtWidgets.QPushButton("-")
        remove_btn.setFixedWidth(28)
        remove_btn.setToolTip("Remove the last transform slot")
        remove_btn.clicked.connect(self._on_remove_transform)
        enum_layout.addWidget(enum_label)
        enum_layout.addWidget(self.enum_field)
        enum_layout.addWidget(add_btn)
        enum_layout.addWidget(remove_btn)
        content_layout.addLayout(enum_layout)

        # Scroll area — holds the dynamic transform rows; dialog height stays fixed
        self.transform_container = QtWidgets.QWidget()
        self.transform_container_layout = QtWidgets.QVBoxLayout(self.transform_container)
        self.transform_container_layout.setContentsMargins(2, 2, 2, 2)
        self.transform_container_layout.setSpacing(4)

        self.transform_scroll = QtWidgets.QScrollArea()
        self.transform_scroll.setWidget(self.transform_container)
        self.transform_scroll.setWidgetResizable(True)
        self.transform_scroll.setFixedHeight(160)
        self.transform_scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.transform_scroll.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        content_layout.addWidget(self.transform_scroll)

        self.enum_field.textChanged.connect(self._rebuild_transform_fields)
        self._rebuild_transform_fields()

        content_group.setLayout(content_layout)
        layout.addWidget(content_group)

        # Create button
        self.create_btn = QtWidgets.QPushButton("Create Pivot Space")
        self.create_btn.setStyleSheet("""
            QPushButton {
                background-color: #2d6a4f;
                color: white;
                font-weight: bold;
                padding: 8px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #40916c;
            }
        """)
        self.create_btn.clicked.connect(self._on_create)
        layout.addWidget(self.create_btn)

        # Close button
        self.close_btn = QtWidgets.QPushButton("Close")
        self.close_btn.clicked.connect(self.close)
        layout.addWidget(self.close_btn)

    def _rebuild_transform_fields(self):
        """Rebuild transform pick rows to match the current enum value count."""
        while self.transform_container_layout.count():
            item = self.transform_container_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        # Preserve existing text so edits survive a rebuild
        old_values = [f.text() for f in self.transform_fields]
        self.transform_fields = []

        enum_values = [v.strip() for v in self.enum_field.text().split(":") if v.strip()]
        if not enum_values:
            enum_values = ["transform1"]

        for i, name in enumerate(enum_values):
            row = QtWidgets.QWidget()
            row_layout = QtWidgets.QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            label = QtWidgets.QLabel(f"{name}:")
            label.setFixedWidth(80)
            field = QtWidgets.QLineEdit()
            field.setText(old_values[i] if i < len(old_values) else "")
            t_btn = QtWidgets.QPushButton("<<<")
            t_btn.setFixedWidth(40)
            t_btn.clicked.connect(lambda *args, idx=i: self._on_select_transform(idx))
            row_layout.addWidget(label)
            row_layout.addWidget(field)
            row_layout.addWidget(t_btn)
            self.transform_container_layout.addWidget(row)
            self.transform_fields.append(field)

        self.transform_container_layout.addStretch(1)

    def _on_add_transform(self):
        values = [v.strip() for v in self.enum_field.text().split(":") if v.strip()]
        values.append(f"transform{len(values) + 1}")
        self.enum_field.setText(":".join(values))

    def _on_remove_transform(self):
        values = [v.strip() for v in self.enum_field.text().split(":") if v.strip()]
        if len(values) > 1:
            self.enum_field.setText(":".join(values[:-1]))

    def _on_select_control(self):
        if not MAYA_AVAILABLE:
            return
        sel = cmds.ls(selection=True)
        if sel:
            self.control_field.setText(sel[0])

    def _on_select_transform(self, index):
        if not MAYA_AVAILABLE:
            return
        sel = cmds.ls(selection=True)
        if sel and index < len(self.transform_fields):
            self.transform_fields[index].setText(sel[0])

    def _on_create(self):
        if not MAYA_AVAILABLE:
            QtWidgets.QMessageBox.warning(self, "Pivot Space Tool", "Maya is not available.")
            return

        control = self.control_field.text().strip()
        attr_name = self.attr_field.text().strip()
        enum_values = [v.strip() for v in self.enum_field.text().split(":") if v.strip()]

        if not control:
            QtWidgets.QMessageBox.warning(self, "Pivot Space Tool", "Please select a control.")
            return
        if not attr_name:
            QtWidgets.QMessageBox.warning(self, "Pivot Space Tool", "Please enter an attribute name.")
            return
        if not enum_values:
            QtWidgets.QMessageBox.warning(self, "Pivot Space Tool", "Please enter at least one enum value.")
            return

        passing_controls = [f.text().strip() for f in self.transform_fields]
        missing = [enum_values[i] for i, v in enumerate(passing_controls) if not v]
        if missing:
            QtWidgets.QMessageBox.warning(
                self, "Pivot Space Tool",
                f"Missing transform for: {', '.join(missing)}"
            )
            return

        from rigging_pipeline.utils.rig_utils.utils_rig import rigx_create_pivot_space
        result = rigx_create_pivot_space(control, attr_name, enum_values, passing_controls)

        if result:
            try:
                from common_utils.notifications import show_notification
                show_notification(f"Pivot space created on '{control}'.", success=True)
            except Exception:
                cmds.inViewMessage(statusMessage="Pivot space created successfully.", fade=True)
        else:
            QtWidgets.QMessageBox.warning(
                self, "Pivot Space Tool",
                f"Failed to create pivot space on '{control}'.\nCheck the Script Editor for details."
            )


def show_pivot_space_tool():
    """Create (or raise) the PivotSpaceToolUI in Maya."""
    if not MAYA_AVAILABLE:
        QtWidgets.QMessageBox.warning(None, "Pivot Space Tool", "Maya is not available.")
        return None
        
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, PivotSpaceToolUI):
            w.show()
            w.raise_()
            w.activateWindow()
            return w
    win = PivotSpaceToolUI()
    win.setParent(maya_main_window(), QtCore.Qt.Window)
    win.setWindowFlags(QtCore.Qt.Window)
    win.show()
    return win
