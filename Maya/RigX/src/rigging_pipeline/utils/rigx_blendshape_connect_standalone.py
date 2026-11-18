"""
rigX Blendshape Connect Tool - Standalone Version
==================================================

This is a standalone tool that can be copied and pasted directly into Maya's Script Editor.
It creates attributes on a control and connects them to a blendshape node.

Usage:
    1. Copy this entire script
    2. Paste into Maya's Script Editor
    3. Run the script
    4. Select your control and click <<< next to Control field
    5. Select your blendshape node and click <<< next to Blendshape field
    6. Click "Create Attributes & Connect"
"""

import maya.cmds as cmds

# Maya imports
try:
    import maya.OpenMayaUI as omui
    from shiboken2 import wrapInstance
    MAYA_AVAILABLE = True
except ImportError:
    MAYA_AVAILABLE = False
    print("Warning: Maya modules not available.")

# Qt imports
try:
    from PySide2 import QtWidgets, QtCore, QtGui
    QT_AVAILABLE = True
except ImportError:
    try:
        from PySide import QtWidgets, QtCore, QtGui
        QT_AVAILABLE = True
    except ImportError:
        QT_AVAILABLE = False
        print("Warning: PySide2/PySide not available.")


def maya_main_window():
    """Get Maya's main window as a QWidget."""
    if not MAYA_AVAILABLE or not QT_AVAILABLE:
        return None
    try:
        ptr = omui.MQtUtil.mainWindow()
        return wrapInstance(int(ptr), QtWidgets.QWidget)
    except:
        return None


# Inline theme stylesheet
THEME_STYLESHEET = """
    QDialog { 
        background-color: #2d2d2d; 
        color: #ffffff; 
    }
    QGroupBox { 
        border: 1px solid #555555; 
        border-radius: 6px; 
        margin-top: 10px; 
        background-color: #2D2D2D;
        color: #e2e8f0;
        font-weight: bold;
    }
    QGroupBox::title { 
        subcontrol-origin: margin; 
        subcontrol-position: top left; 
        padding: 0 5px; 
        color: #cccccc;
    }
    QLabel { 
        color: #dddddd; 
    }
    QPushButton { 
        background-color: #4a4a4a; 
        color: #ffffff; 
        border: none; 
        padding: 6px; 
        border-radius: 4px; 
    }
    QPushButton:hover { 
        background-color: #6a6a6a; 
    }
    QPushButton:pressed { 
        background-color: #3a3a3a; 
    }
    QLineEdit { 
        background-color: #3a3a3a; 
        color: #ffffff; 
        border: 1px solid #555555; 
        border-radius: 4px; 
        padding: 4px;
    }
    QLineEdit:focus {
        border-color: #48bb78;
    }
"""


class SimpleBanner(QtWidgets.QWidget):
    """Simple banner widget without external dependencies."""
    def __init__(self, title, parent=None):
        super(SimpleBanner, self).__init__(parent)
        self.setFixedHeight(50)
        self.setStyleSheet("""
            QWidget {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #38A169, stop:1 #48BB78);
                border-radius: 4px;
            }
        """)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(15, 0, 15, 0)
        label = QtWidgets.QLabel(title)
        label.setStyleSheet("""
            QLabel {
                color: white;
                font-size: 16px;
                font-weight: bold;
            }
        """)
        layout.addWidget(label)
        layout.addStretch()


class RigXBlendshapeConnectUI(QtWidgets.QDialog):
    """UI for connecting blendshape attributes to a control."""
    
    def __init__(self, parent=None):
        super().__init__(parent or maya_main_window())
        self.setStyleSheet(THEME_STYLESHEET)
        self.setWindowTitle("rigX Blendshape Connect")
        self.setWindowFlags(QtCore.Qt.Window)
        self.resize(400, 300)
        
        self._build_ui()
        
    def _build_ui(self):
        """Build the UI components."""
        # Main layout
        main_layout = QtWidgets.QVBoxLayout(self)
        main_layout.setSpacing(8)
        main_layout.setContentsMargins(8, 8, 8, 8)
        
        # Add banner
        banner = SimpleBanner("Blendshape Connect")
        main_layout.addWidget(banner)
        
        # Control input section
        control_group = QtWidgets.QGroupBox("Control")
        control_group.setStyleSheet(self._get_group_style())
        control_layout = QtWidgets.QVBoxLayout(control_group)
        control_layout.setSpacing(8)
        
        control_input_layout = QtWidgets.QHBoxLayout()
        control_input_layout.setSpacing(8)
        
        control_label = QtWidgets.QLabel("Control:")
        control_label.setStyleSheet("color: #e2e8f0; font-weight: normal;")
        control_input_layout.addWidget(control_label)
        
        self.control_field = QtWidgets.QLineEdit()
        self.control_field.setPlaceholderText("Select control and click <<<")
        self.control_field.setStyleSheet(self._get_input_style())
        control_input_layout.addWidget(self.control_field)
        
        control_push_btn = QtWidgets.QPushButton("<<<")
        control_push_btn.setMaximumWidth(60)
        control_push_btn.setStyleSheet(self._get_push_button_style())
        control_push_btn.clicked.connect(self._on_push_control)
        control_input_layout.addWidget(control_push_btn)
        
        control_layout.addLayout(control_input_layout)
        main_layout.addWidget(control_group)
        
        # Blendshape input section
        blendshape_group = QtWidgets.QGroupBox("Blendshape Node")
        blendshape_group.setStyleSheet(self._get_group_style())
        blendshape_layout = QtWidgets.QVBoxLayout(blendshape_group)
        blendshape_layout.setSpacing(8)
        
        blendshape_input_layout = QtWidgets.QHBoxLayout()
        blendshape_input_layout.setSpacing(8)
        
        blendshape_label = QtWidgets.QLabel("Blendshape:")
        blendshape_label.setStyleSheet("color: #e2e8f0; font-weight: normal;")
        blendshape_input_layout.addWidget(blendshape_label)
        
        self.blendshape_field = QtWidgets.QLineEdit()
        self.blendshape_field.setPlaceholderText("Select blendshape node and click <<<")
        self.blendshape_field.setStyleSheet(self._get_input_style())
        blendshape_input_layout.addWidget(self.blendshape_field)
        
        blendshape_push_btn = QtWidgets.QPushButton("<<<")
        blendshape_push_btn.setMaximumWidth(60)
        blendshape_push_btn.setStyleSheet(self._get_push_button_style())
        blendshape_push_btn.clicked.connect(self._on_push_blendshape)
        blendshape_input_layout.addWidget(blendshape_push_btn)
        
        blendshape_layout.addLayout(blendshape_input_layout)
        main_layout.addWidget(blendshape_group)
        
        # Create and Connect button
        create_btn = QtWidgets.QPushButton("Create Attributes & Connect")
        create_btn.setStyleSheet(self._get_create_button_style())
        create_btn.clicked.connect(self._on_create_and_connect)
        main_layout.addWidget(create_btn)
        
        # Status label
        self.status_label = QtWidgets.QLabel("")
        self.status_label.setStyleSheet("color: #48bb78; padding: 4px;")
        self.status_label.setWordWrap(True)
        main_layout.addWidget(self.status_label)
        
        main_layout.addStretch()
        
    def _get_group_style(self):
        """Get styling for group boxes."""
        return """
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
        """
    
    def _get_input_style(self):
        """Get styling for input fields."""
        return """
            QLineEdit {
                background-color: #3a3a3a;
                border: 1px solid #555555;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 4px;
            }
            QLineEdit:focus {
                border-color: #48bb78;
            }
        """
    
    def _get_push_button_style(self):
        """Get styling for push buttons."""
        return """
            QPushButton {
                background-color: #4A4A4A;
                border: 1px solid #666666;
                border-radius: 4px;
                color: #e2e8f0;
                padding: 4px 8px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #48bb78;
                border-color: #48bb78;
                color: #ffffff;
            }
            QPushButton:pressed {
                background-color: #2d6a4f;
                border-color: #48bb78;
            }
        """
    
    def _get_create_button_style(self):
        """Get styling for create button."""
        return """
            QPushButton {
                background-color: #38A169;
                color: white;
                border: 2px solid #2F855A;
                border-radius: 6px;
                padding: 8px 16px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #48BB78;
                border-color: #38A169;
            }
            QPushButton:pressed {
                background-color: #2F855A;
                border-color: #276749;
            }
        """
    
    def _on_push_control(self):
        """Get selected control and populate field."""
        try:
            selection = cmds.ls(selection=True)
            if selection:
                selected_name = cmds.ls(selection[0], shortNames=True)[0]
                self.control_field.setText(selected_name)
                self.status_label.setText("")
            else:
                cmds.warning("Please select a control first.")
                self.status_label.setText("⚠ Please select a control first.")
        except Exception as e:
            cmds.warning(f"Error getting selection: {str(e)}")
            self.status_label.setText(f"⚠ Error: {str(e)}")
    
    def _on_push_blendshape(self):
        """Get selected blendshape node and populate field."""
        try:
            selection = cmds.ls(selection=True)
            if selection:
                selected_name = cmds.ls(selection[0], shortNames=True)[0]
                # Check if it's a blendshape node
                node_type = cmds.nodeType(selected_name)
                if node_type == "blendShape":
                    self.blendshape_field.setText(selected_name)
                    self.status_label.setText("")
                else:
                    cmds.warning("Please select a blendShape node.")
                    self.status_label.setText("⚠ Please select a blendShape node.")
            else:
                cmds.warning("Please select a blendShape node first.")
                self.status_label.setText("⚠ Please select a blendShape node first.")
        except Exception as e:
            cmds.warning(f"Error getting selection: {str(e)}")
            self.status_label.setText(f"⚠ Error: {str(e)}")
    
    def _on_create_and_connect(self):
        """Create attributes on control and connect to blendshape with IN/OUT logic."""
        try:
            control = self.control_field.text().strip()
            blendshape_node = self.blendshape_field.text().strip()
            
            if not control:
                cmds.warning("Please specify a control.")
                self.status_label.setText("⚠ Please specify a control.")
                return
            
            if not blendshape_node:
                cmds.warning("Please specify a blendshape node.")
                self.status_label.setText("⚠ Please specify a blendshape node.")
                return
            
            # Check if objects exist
            if not cmds.objExists(control):
                cmds.warning(f"Control '{control}' does not exist.")
                self.status_label.setText(f"⚠ Control '{control}' does not exist.")
                return
            
            if not cmds.objExists(blendshape_node):
                cmds.warning(f"Blendshape node '{blendshape_node}' does not exist.")
                self.status_label.setText(f"⚠ Blendshape node '{blendshape_node}' does not exist.")
                return
            
            # Check if it's actually a blendshape node
            if cmds.nodeType(blendshape_node) != "blendShape":
                cmds.warning(f"'{blendshape_node}' is not a blendShape node.")
                self.status_label.setText(f"⚠ '{blendshape_node}' is not a blendShape node.")
                return
            
            # Get blendshape attributes
            blend_attrs = cmds.listAttr(f"{blendshape_node}.w", multi=True) or []
            
            if not blend_attrs:
                cmds.warning(f"No blendshape targets found on '{blendshape_node}'.")
                self.status_label.setText(f"⚠ No blendshape targets found on '{blendshape_node}'.")
                return
            
            # Define the 4 main attributes we want to create
            main_attributes = ['UpperThroat', 'LowerThroat', 'Chest', 'Belly']
            
            # Group operation in undo chunk
            cmds.undoInfo(openChunk=True, chunkName="Create Blendshape Attributes")
            
            created_count = 0
            connected_count = 0
            
            # Create attributes and set up driven keys
            for main_attr in main_attributes:
                try:
                    # Find corresponding IN and OUT targets in blendshape
                    in_target = None
                    out_target = None
                    
                    # Look for targets with _GEO suffix or without suffix
                    for blend_attr in blend_attrs:
                        # Check for UpperThroatIN_GEO, UpperThroatOUT_GEO, etc.
                        if main_attr.lower() in blend_attr.lower():
                            if 'in' in blend_attr.lower() and '_geo' in blend_attr.lower():
                                in_target = blend_attr
                            elif 'out' in blend_attr.lower() and '_geo' in blend_attr.lower():
                                out_target = blend_attr
                    
                    # If not found with _GEO, try without suffix
                    if not in_target or not out_target:
                        for blend_attr in blend_attrs:
                            if main_attr.lower() in blend_attr.lower():
                                if 'in' in blend_attr.lower():
                                    in_target = blend_attr
                                elif 'out' in blend_attr.lower():
                                    out_target = blend_attr
                    
                    if not in_target or not out_target:
                        print(f"⚠ Warning: Could not find IN/OUT targets for '{main_attr}'. Skipping...")
                        continue
                    
                    # Create attribute on control if it doesn't exist
                    if not cmds.attributeQuery(main_attr, node=control, exists=True):
                        cmds.addAttr(
                            control,
                            longName=main_attr,
                            attributeType='float',
                            min=-1.0,
                            max=1.0,
                            defaultValue=0.0,
                            keyable=True
                        )
                        created_count += 1
                        print(f"✅ Created attribute '{main_attr}' on '{control}'")
                    
                    # Set up driven keys for IN target
                    # When main_attr = -1, IN target = 1
                    # When main_attr = 0, IN target = 0
                    # When main_attr = 1, IN target = 0
                    driver_attr = f"{control}.{main_attr}"
                    in_blendshape_attr = f"{blendshape_node}.{in_target}"
                    out_blendshape_attr = f"{blendshape_node}.{out_target}"
                    
                    # Delete existing driven keys if any
                    try:
                        cmds.delete(f"{in_blendshape_attr}", icn=True)
                    except:
                        pass
                    try:
                        cmds.delete(f"{out_blendshape_attr}", icn=True)
                    except:
                        pass
                    
                    # Set driven keys for IN target
                    # Key at -1: IN = 1, OUT = 0
                    cmds.setAttr(driver_attr, -1)
                    cmds.setAttr(in_blendshape_attr, 1)
                    cmds.setAttr(out_blendshape_attr, 0)
                    cmds.setDrivenKeyframe(in_blendshape_attr, currentDriver=driver_attr)
                    cmds.setDrivenKeyframe(out_blendshape_attr, currentDriver=driver_attr)
                    
                    # Key at 0: IN = 0, OUT = 0
                    cmds.setAttr(driver_attr, 0)
                    cmds.setAttr(in_blendshape_attr, 0)
                    cmds.setAttr(out_blendshape_attr, 0)
                    cmds.setDrivenKeyframe(in_blendshape_attr, currentDriver=driver_attr)
                    cmds.setDrivenKeyframe(out_blendshape_attr, currentDriver=driver_attr)
                    
                    # Key at 1: IN = 0, OUT = 1
                    cmds.setAttr(driver_attr, 1)
                    cmds.setAttr(in_blendshape_attr, 0)
                    cmds.setAttr(out_blendshape_attr, 1)
                    cmds.setDrivenKeyframe(in_blendshape_attr, currentDriver=driver_attr)
                    cmds.setDrivenKeyframe(out_blendshape_attr, currentDriver=driver_attr)
                    
                    # Reset to 0
                    cmds.setAttr(driver_attr, 0)
                    
                    connected_count += 1
                    print(f"✅ Connected '{main_attr}' -> '{in_target}' (IN) and '{out_target}' (OUT)")
                    
                except Exception as e:
                    cmds.warning(f"Failed to process attribute '{main_attr}': {str(e)}")
                    print(f"❌ Error processing '{main_attr}': {str(e)}")
                    import traceback
                    traceback.print_exc()
            
            cmds.undoInfo(closeChunk=True)
            
            # Update status
            self.status_label.setText(
                f"✅ Created {created_count} attribute(s), Connected {connected_count} attribute(s)"
            )
            cmds.confirmDialog(
                title="Success",
                message=f"Created {created_count} attribute(s) and connected {connected_count} attribute(s) to blendshape.\n\nAttributes: UpperThroat, LowerThroat, Chest, Belly\nRange: -1 (IN) to +1 (OUT)",
                button=['OK']
            )
            
        except Exception as e:
            cmds.undoInfo(closeChunk=True)
            error_msg = f"Error: {str(e)}"
            cmds.warning(error_msg)
            self.status_label.setText(f"⚠ {error_msg}")
            import traceback
            traceback.print_exc()


def launch_blendshape_connect():
    """Launch the Blendshape Connect tool."""
    if not QT_AVAILABLE:
        cmds.error("PySide2/PySide is required for this tool.")
        return None
    
    try:
        # Check if window already exists and close it
        app = QtWidgets.QApplication.instance()
        if app:
            for widget in app.allWidgets():
                if isinstance(widget, RigXBlendshapeConnectUI):
                    widget.close()
                    widget.deleteLater()
                    break
        
        tool = RigXBlendshapeConnectUI()
        tool.show()
        return tool
    except Exception as e:
        cmds.warning(f"Failed to launch Blendshape Connect tool: {str(e)}")
        import traceback
        traceback.print_exc()
        return None


# Run the tool when script is executed
if __name__ == "__main__" or __name__ == "<module>":
    launch_blendshape_connect()
