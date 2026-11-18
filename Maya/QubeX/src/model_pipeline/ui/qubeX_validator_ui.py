import os
import maya.cmds as cmds
import maya.api.OpenMaya as om
from PySide2 import QtWidgets, QtCore, QtGui
from shiboken2 import wrapInstance
from maya import OpenMayaUI as omui

from ..io.ui_banner import Banner
from ..tools.model_checker import commands as mcc
from ..tools.model_checker import command_list as mcl
from ..tools.model_checker import runner as mcr


def maya_main_window():
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QWidget)


class QubeXValidatorUI(QtWidgets.QWidget):
    """UI for the QubeX validation tool - Based on RigX validator UI layout"""
    
    def __init__(self, parent=maya_main_window(), validator=None):
        super().__init__(parent)
        
        self.setWindowTitle("QubeX Validator")
        self.setWindowFlags(QtCore.Qt.Window | QtCore.Qt.WindowMinimizeButtonHint | QtCore.Qt.WindowMaximizeButtonHint | QtCore.Qt.WindowCloseButtonHint)
        self.setMinimumSize(450, 400)
        self.resize(500, 900)
        
        # Set darker background similar to RigX Skin Tool Kit
        self.setStyleSheet("""
            QWidget {
                background-color: #2D2D2D;
                color: #e0e0e0;
            }
            QGroupBox {
                background-color: #2A2A2A ;
                border: 1px solid #404040;
                border-radius: 6px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 0 8px;
                color: #e0e0e0;
                font-weight: bold;
            }
            QCheckBox {
                color: #e0e0e0;
                font-size: 12px;
                font-weight: bold;
                padding: 5px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
            }
            QCheckBox::indicator:unchecked {
                border: 2px solid #404040;
                background-color: #2A2A2A ;
                border-radius: 4px;
            }
            QCheckBox::indicator:checked {
                border: 2px solid #3d405b;
                background-color: #3d405b;
                border-radius: 4px;
            }
            QCheckBox::indicator:hover {
                border: 2px solid #4a4e69;
            }
            QPushButton {
                background-color: #404040;
                color: #e0e0e0;
                border: none;
                padding: 6px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #505050;
            }
            QPushButton:pressed {
                background-color: #2A2A2A ;
            }
            QTextEdit {
                background-color: #2A2A2A ;
                border: 1px solid #404040;
                color: #e0e0e0;
                border-radius: 4px;
            }
            QScrollBar:vertical {
                background-color: #2A2A2A ;
                width: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background-color: #404040;
                border-radius: 6px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #505050;
            }
            QSplitter::handle {
                background-color: #404040;
                height: 3px;
            }
            QSplitter::handle:hover {
                background-color: #505050;
            }
        """)
        
        self.validator = validator
        self._updating_check_all = False
        self._did_verify = False
        
        # Initialize button dictionaries and category checkboxes
        self.module_verify_buttons = {}
        self.module_status_buttons = {}
        self.category_checkboxes = {}
        self.module_status_labels = {}
        self.module_verified = {}
        self.module_results_cache = {}  # Cache results per module for faster display
        
        # Cache for node data to speed up validations
        self._node_cache = None
        self._mesh_cache = None
        self._selection_list_cache = None
        self._uuid_to_name_cache = {}  # Cache UUID to name conversions
        
        self.build_ui()
    
    def build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        
        # Add the centralized banner with QubeX icon
        # Find qubeX.png in config/icons folder
        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir, os.pardir, os.pardir))
        icon_path = os.path.join(repo_root, "config", "icons", "qubeX.png")
        
        banner = Banner("QubeX Validator", "qubeX.png")
        layout.addWidget(banner)
        
        # ───── Main Splitter for Validations and Results ─────
        self.main_splitter = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        self.main_splitter.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        self.main_splitter.setStyleSheet("""
            QSplitter::handle {
                background-color: #2A2A2A ;
                height: 3px;
            }
            QSplitter::handle:hover {
                background-color: #666666;
            }
        """)
        
        # ───── Validations ─────
        validations_group = QtWidgets.QGroupBox("Validations")
        validations_layout = QtWidgets.QVBoxLayout(validations_group)
        
        # Check All row: use same left indent as scroll content so checkbox aligns with category checkboxes
        CHECK_LEFT_INDENT = 10
        check_all_row = QtWidgets.QHBoxLayout()
        check_all_row.setContentsMargins(CHECK_LEFT_INDENT, 0, 0, 0)
        check_all_row.setSpacing(0)
        self.checkbox_check_all = QtWidgets.QCheckBox("Check All")
        self.checkbox_check_all.clicked.connect(self.toggle_all_modules)
        self.checkbox_check_all.setStyleSheet("""
            QCheckBox {
                color: white;
                font-size: 12px;
                font-weight: bold;
                padding: 5px;
            }
            QCheckBox::indicator {
                width: 22px;
                height: 18px;
                border: 1.25px solid #8a8a8a;
                border-radius: 4px;
            }
            QCheckBox::indicator:unchecked {
                background-color: #2b2b2b;
            }
            QCheckBox::indicator:checked {
                background-color: #3d405b;
            }
            QCheckBox::indicator:hover {
                border: 2px solid #a0a0a0;
            }
        """)
        check_all_row.addWidget(self.checkbox_check_all)
        check_all_row.addStretch()
        validations_layout.addLayout(check_all_row)
        
        # Build validations list (simplified for QubeX - no RigX validator modules)
        self.build_validations_list(validations_layout)
        
        self.main_splitter.addWidget(validations_group)
        
        # ───── Action Buttons ─────
        button_layout = QtWidgets.QHBoxLayout()
        
        self.btn_validate = QtWidgets.QPushButton("Run Validation")
        self.btn_validate.clicked.connect(self.run_validation)
        self.btn_validate.setStyleSheet("""
            QPushButton { 
                background-color: #404040; 
                color: #e0e0e0; 
                border: none;
                padding: 10px 20px;
                border-radius: 4px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #505050;
            }
            QPushButton:pressed {
                background-color: #2A2A2A ;
            }
        """)
        
        self.btn_clear = QtWidgets.QPushButton("Clear Results")
        self.btn_clear.clicked.connect(lambda: self.clear_results("both"))
        self.btn_clear.setStyleSheet("""
            QPushButton { 
                background-color: #404040; 
                color: #e0e0e0; 
                border: none;
                padding: 10px 20px;
                border-radius: 4px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #505050;
            }
        """)
        
        button_layout.addWidget(self.btn_validate)
        button_layout.addWidget(self.btn_clear)
        
        # Add buttons to validations group
        validations_layout.addLayout(button_layout)
        
        # ───── Validation Results ─────
        results_group = QtWidgets.QGroupBox("Validation Results")
        results_layout = QtWidgets.QVBoxLayout(results_group)
        
        # Results header with folder icon
        results_header = QtWidgets.QHBoxLayout()
        results_label = QtWidgets.QLabel("📁 Results")
        results_label.setStyleSheet("""
            QLabel {
                color: #e0e0e0;
                font-size: 12px;
                font-weight: bold;
                padding: 5px;
            }
        """)
        results_header.addWidget(results_label)
        results_header.addStretch()
        results_layout.addLayout(results_header)
        
        # Results display area
        self.results_display = QtWidgets.QTextEdit()
        self.results_display.setStyleSheet("""
            QTextEdit { 
                background-color: #2A2A2A ; 
                border: 1px solid #404040;
                font-family: 'Consolas', 'Monaco', 'Courier New', monospace;
                font-size: 11px;
                min-height: 150px;
                color: #e0e0e0;
            }
        """)
        self.results_display.setReadOnly(True)
        # Enable context menu for right-click node selection
        self.results_display.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.results_display.customContextMenuRequested.connect(self.show_results_context_menu)
        # Store results with node information for selection (line_number -> node_name)
        self.results_line_data = {}  # Maps line number to node information
        results_layout.addWidget(self.results_display)
        
        self.main_splitter.addWidget(results_group)
        
        # Set initial splitter sizes (70% for validations, 30% for results)
        self.main_splitter.setSizes([700, 300])
        
        layout.addWidget(self.main_splitter)
        
        # Set initial state
        self.update_check_all_state()
        self.reset_all_module_statuses()
    
    def build_validations_list(self, parent_layout):
        """Build the validations list with individual items from modelChecker, organized by category"""
        # Get validation modules from modelChecker_list
        commands_list = mcl.mcCommandsList
        
        # Validations to hide in QubeX Validator UI
        skip_validations = {'selfPenetratingUVs'}
        
        # Group by category
        categories = {}
        for key, value in sorted(commands_list.items()):
            if key in skip_validations:
                continue
            category = value['category']
            if category not in categories:
                categories[category] = []
            categories[category].append((key, value['label']))
        # Pipeline validations (Asset Checker, Character Set) - part of main validation, not separate buttons
        categories['pipeline'] = [('asset_checker', 'Asset Checker'), ('character_set', 'Character Set')]
        
        # Create scroll area for all validations
        scroll_widget = QtWidgets.QWidget()
        scroll_widget.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        scroll_layout = QtWidgets.QVBoxLayout(scroll_widget)
        scroll_layout.setContentsMargins(10, 5, 10, 0)  # left/right margin so category checkboxes aren't clipped
        scroll_layout.setSpacing(0)
        
        # Store modules for later use
        self.validation_modules = {}
        
        # Category names for display
        category_display_names = {
            'naming': 'Naming',
            'general': 'General',
            'topology': 'Topology',
            'UVs': 'UVs',
            'pipeline': 'Pipeline'
        }
        
        # Category checkbox: width must fit indicator to avoid clipping
        CATEGORY_CHECKBOX_WIDTH = 32
        
        # Add each category with checkbox and header (aligned with Check All row)
        # Pipeline first, then others alphabetically
        category_order = sorted(categories.keys())
        if 'pipeline' in category_order:
            category_order.remove('pipeline')
            category_order.insert(0, 'pipeline')
        for category in category_order:
            # Category row: checkbox + label (outliner stroke on checkbox only)
            category_header_layout = QtWidgets.QHBoxLayout()
            category_header_layout.setContentsMargins(0, 0, 0, 0)
            category_header_layout.setSpacing(0)
            category_checkbox = QtWidgets.QCheckBox()
            category_checkbox.setChecked(True)
            category_checkbox.setFixedWidth(CATEGORY_CHECKBOX_WIDTH)
            category_checkbox.setToolTip("Check/uncheck all validations in {}".format(category_display_names.get(category, category.title())))
            category_checkbox.setStyleSheet("""
                QCheckBox::indicator {
                    width: 20px;
                    height: 18px;
                    border: 1.25px solid #8a8a8a;
                    border-radius: 4px;
                }
                QCheckBox::indicator:unchecked { background-color: #2A2A2A; }
                QCheckBox::indicator:checked { background-color: #3d405b; }
                QCheckBox::indicator:hover { border: 2px solid #a0a0a0; }
            """)
            category_checkbox.toggled.connect(lambda checked, cat=category: self.toggle_category(cat, checked))
            self.category_checkboxes[category] = category_checkbox
            category_header_layout.addWidget(category_checkbox)
            category_label = QtWidgets.QLabel(category_display_names.get(category, category.title()))
            category_label.setStyleSheet("""
                QLabel {
                    color: #e0e0e0;
                    font-size: 12px;
                    font-weight: bold;
                    padding: 5px;
                    background-color: transparent;
                }
            """)
            category_header_layout.addWidget(category_label)
            category_header_layout.addStretch()
            scroll_layout.addLayout(category_header_layout)
            
            # Category content widget (always visible)
            category_widget = QtWidgets.QWidget()
            category_layout = QtWidgets.QVBoxLayout(category_widget)
            category_layout.setContentsMargins(0, 5, 5, 5)  # 0 left so all checkboxes align in one vertical line
            category_layout.setSpacing(5)
            
            # Add each validation module in this category
            for module_key, module_name in categories[category]:
                # Create horizontal layout for each module
                module_layout = QtWidgets.QHBoxLayout()
                
                # Module checkbox with reduced width to bring verify button closer
                checkbox = QtWidgets.QCheckBox(module_name)
                checkbox.setChecked(True)
                checkbox.setMinimumWidth(200)  # Reduced width to bring buttons closer
                checkbox.setMaximumWidth(200)
                
                # Get description for tooltip (like RigX)
                description = self.get_validation_description(module_key)
                checkbox.setToolTip(description)
                checkbox.setStyleSheet("""
                    QCheckBox {
                        color: #e0e0e0;
                        font-size: 11px;
                        padding: 5px;
                        padding-right: 0px;
                    }
                    QCheckBox::indicator {
                        width: 16px;
                        height: 16px;
                    }
                    QCheckBox::indicator:unchecked {
                        border: 2px solid #404040;
                        background-color: #2A2A2A ;
                        border-radius: 3px;
                    }
                    QCheckBox::indicator:checked {
                        border: 2px solid #3d405b;
                        background-color: #3d405b;
                        border-radius: 3px;
                    }
                """)
                
                # Connect checkbox to module enabled state
                checkbox.toggled.connect(lambda checked, key=module_key: self.toggle_module(key, checked))
                
                # Verify button for this module - wider for easier click
                verify_btn = QtWidgets.QPushButton("Verify")
                verify_btn.setFixedSize(120, 25)
                verify_btn.setToolTip(description)
                verify_btn.clicked.connect(self.create_verify_connection(module_key))
                verify_btn.setStyleSheet("""
                    QPushButton { 
                        background-color: #404040; 
                        color: #e0e0e0; 
                        border: none;
                        border-radius: 3px;
                        font-size: 10px;
                        font-weight: bold;
                    }
                    QPushButton:hover {
                        background-color: #505050;
                    }
                    QPushButton:pressed {
                        background-color: #2A2A2A ;
                    }
                    QPushButton:disabled {
                        background-color: #2A2A2A ;
                        color: #a0a0a0;
                        border: 1px solid #404040;
                    }
                """)
                
                # Status button (tick/checkmark/X/warning) - fixed size for alignment
                status_btn = QtWidgets.QPushButton("✓")
                status_btn.setFixedSize(25, 25)
                status_btn.setEnabled(False)
                status_btn.setStyleSheet("""
                    QPushButton { 
                        background-color: #505050; 
                        color: #e0e0e0; 
                        border: none;
                        border-radius: 3px;
                        font-size: 12px;
                        font-weight: bold;
                    }
                    QPushButton:disabled {
                        background-color: #505050;
                        color: #e0e0e0;
                    }
                """)
                
                # Store buttons for later access
                self.module_verify_buttons[module_key] = verify_btn
                self.module_status_buttons[module_key] = status_btn
                self.module_verified[module_key] = False
                self.validation_modules[module_key] = {
                    'enabled': True,
                    'checkbox': checkbox,
                    'name': module_name,
                    'category': category,
                    'description': description
                }
                
                # Set initial button states
                verify_btn.setEnabled(checkbox.isChecked())
                
                # Add widgets to module layout with proper spacing and alignment
                module_layout.addWidget(checkbox)
                module_layout.addSpacing(2)
                module_layout.addWidget(verify_btn)
                module_layout.addSpacing(5)
                module_layout.addWidget(status_btn)
                module_layout.addStretch()
                
                # Add module layout to category layout
                category_layout.addLayout(module_layout)
            
            # Add category widget to scroll layout
            scroll_layout.addWidget(category_widget)
        
        scroll_layout.addStretch()
        
        # Create scroll area
        scroll_area = QtWidgets.QScrollArea()
        scroll_area.setWidget(scroll_widget)
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet("""
                QScrollArea {
                    border: none;
                    background-color: transparent;
                }
                QScrollBar:vertical {
                    background-color: #2A2A2A ;
                    width: 12px;
                    border-radius: 6px;
                }
                QScrollBar::handle:vertical {
                    background-color: #404040;
                    border-radius: 6px;
                    min-height: 20px;
                }
                QScrollBar::handle:vertical:hover {
                    background-color: #505050;
                }
            """)
        
        parent_layout.addWidget(scroll_area)
    
    def get_validation_description(self, module_key):
        """Get validation description for a module (like RigX)"""
        if module_key == 'asset_checker':
            return "Verify/rename top node to match asset from JOB_PATH"
        if module_key == 'character_set':
            return "Validate character sets exist ({name}Sets and {name}GeometrySet, name from JOB_PATH or scene)"
        # Get description from modelChecker_list
        module_info = mcl.mcCommandsList.get(module_key, {})
        description = module_info.get('description', f'Validation check for {module_key}')
        return description
    
    def update_check_all_state(self):
        """Update the Check All checkbox state based on individual module states"""
        if self._updating_check_all:
            return
        
        # Check if all modules are enabled
        all_enabled = all(module['enabled'] for module in self.validation_modules.values())
        self._updating_check_all = True
        self.checkbox_check_all.setChecked(all_enabled)
        self._updating_check_all = False
    
    def toggle_category(self, category, checked):
        """Toggle all validation modules in a category on/off"""
        if self._updating_check_all:
            return
        for module_key, module_data in self.validation_modules.items():
            if module_data.get('category') == category:
                module_data['enabled'] = checked
                module_data['checkbox'].setChecked(checked)
                if module_key in self.module_verify_buttons:
                    self.module_verify_buttons[module_key].setEnabled(checked)
        self.update_check_all_state()

    def update_category_checkbox_state(self, category):
        """Update category checkbox to reflect whether all modules in category are enabled"""
        if category not in self.category_checkboxes or self._updating_check_all:
            return
        module_keys_in_category = [k for k, m in self.validation_modules.items() if m.get('category') == category]
        if not module_keys_in_category:
            return
        all_checked = all(self.validation_modules[k]['enabled'] for k in module_keys_in_category)
        self._updating_check_all = True
        self.category_checkboxes[category].setChecked(all_checked)
        self._updating_check_all = False

    def toggle_module(self, module_key, enabled):
        """Toggle a validation module on/off"""
        if module_key in self.validation_modules:
            self.validation_modules[module_key]['enabled'] = enabled
            self.update_check_all_state()
            self.update_category_checkbox_state(self.validation_modules[module_key].get('category', ''))
            # Enable/disable the verify button for this module
            if module_key in self.module_verify_buttons:
                self.module_verify_buttons[module_key].setEnabled(enabled)
    
    def toggle_all_modules(self, checked):
        """Toggle all module checkboxes and category checkboxes"""
        if self._updating_check_all:
            return
        self._updating_check_all = True
        # Enable/disable all modules
        for module_key, module_data in self.validation_modules.items():
            module_data['enabled'] = checked
            module_data['checkbox'].setChecked(checked)
        # Update all category checkboxes
        for cat, cat_cb in self.category_checkboxes.items():
            cat_cb.setChecked(checked)
        # Update all button states
        for module_key in self.module_verify_buttons:
            self.module_verify_buttons[module_key].setEnabled(checked)
        self._updating_check_all = False
    
    def create_verify_connection(self, module_key):
        """Create a connection function for verify button"""
        def verify_connection():
            self.verify_single_module(module_key)
        return verify_connection
    
    def verify_single_module(self, module_key):
        """Verify a single validation module - optimized like RigX"""
        if module_key not in self.validation_modules:
            return
        
        module_data = self.validation_modules[module_key]
        if not module_data['enabled']:
            return
        
        # Pre-cache node data if not already cached (only once)
        self._get_cached_node_data()
        
        # Run validation for this specific module only (like RigX)
        results = self.run_module_validation(module_key, mode="check")
        
        # Cache results for this module (for fast display later)
        self.module_results_cache[module_key] = results
        
        # Update module status based on results
        self.update_module_status_from_results(module_key, results)
        
        # Display results for this single module only (optimized)
        self.display_results(action_type="verify", single_module_key=module_key)
        
        # Mark this module as verified
        self.module_verified[module_key] = True
        self._did_verify = True
    
    def run_validation(self):
        """Run validation on all enabled modules"""
        # Clear previous results
        self.results_display.clear()
        
        # Clear cache before running (in case scene changed)
        self._clear_cache()
        
        # Pre-cache all node data once for all validations
        self._get_cached_node_data()
        
        # Run validation for all enabled modules (store results without name conversion)
        all_results = {}
        for module_key, module_data in self.validation_modules.items():
            if module_data['enabled']:
                try:
                    results = self.run_module_validation(module_key, mode="check")
                except Exception as e:
                    results = {
                        "status": "error",
                        "issues": [{"object": "Scene", "message": str(e), "fixed": False}],
                        "total_checked": 1,
                        "total_issues": 1
                    }
                all_results[module_key] = results
                # Cache results for this module
                self.module_results_cache[module_key] = results
                # Mark modules as verified
                self.module_verified[module_key] = True
                # Update status (using UUIDs, no name conversion needed for status)
                self.update_module_status_from_results(module_key, results)
        
        # Display results (convert UUIDs to names only when displaying)
        self.display_results(action_type="validate", cached_results=all_results)
        
        self._did_verify = True
    
    def _get_cached_node_data(self):
        """Get cached node data to avoid repeated queries - optimized for speed"""
        if self._node_cache is None:
            # Skip default cameras early
            skip_names = ['persp', 'top', 'front', 'side']
            
            # Cache all node data once - use more efficient commands
            all_nodes = cmds.ls(type='transform', long=True) or []
            node_uuids = []
            # Get all UUIDs in one batch operation
            try:
                all_uuids = cmds.ls(all_nodes, uuid=True) or []
                for i, node in enumerate(all_nodes):
                    short_name = node.split('|')[-1]
                    if short_name not in skip_names and i < len(all_uuids):
                        node_uuids.append(all_uuids[i])
            except:
                # Fallback to individual queries if batch fails
                for node in all_nodes:
                    short_name = node.split('|')[-1]
                    if short_name not in skip_names:
                        try:
                            uuid = cmds.ls(node, uuid=True)
                            if uuid:
                                node_uuids.append(uuid[0])
                        except:
                            pass
            
            # Get meshes for mesh-based validations - more efficient
            meshes = cmds.ls(type='mesh', long=True) or []
            mesh_transforms = []
            # Get all mesh transforms in one go
            if meshes:
                try:
                    transforms = cmds.listRelatives(meshes, parent=True, fullPath=True) or []
                    if transforms:
                        transform_uuids = cmds.ls(transforms, uuid=True) or []
                        mesh_transforms = transform_uuids
                except:
                    # Fallback
                    for mesh in meshes:
                        try:
                            transform = cmds.listRelatives(mesh, parent=True, fullPath=True)[0]
                            uuid = cmds.ls(transform, uuid=True)
                            if uuid:
                                mesh_transforms.append(uuid[0])
                        except:
                            pass
            
            # Create selection list for mesh-based checks (only once)
            sl_mesh = om.MSelectionList()
            if meshes:
                try:
                    # Add all meshes at once if possible
                    for mesh in meshes:
                        try:
                            sl_mesh.add(mesh)
                        except:
                            pass
                except:
                    pass
            
            self._node_cache = node_uuids
            self._mesh_cache = mesh_transforms
            self._selection_list_cache = sl_mesh
        
        return self._node_cache, self._mesh_cache, self._selection_list_cache
    
    def _clear_cache(self):
        """Clear cached node data"""
        self._node_cache = None
        self._mesh_cache = None
        self._selection_list_cache = None
        self._uuid_to_name_cache.clear()  # Clear UUID to name cache
        # Clear modelChecker's internal cache
        try:
            mcc._clearNodeNameCache()
        except:
            pass
        # Note: We keep module_results_cache to avoid re-running validations unnecessarily
    
    def run_module_validation(self, module_key, mode="check"):
        """Run validation using the same logic as modelChecker (via core/runner). Pipeline modules run here."""
        if module_key not in self.validation_modules:
            return {"status": "error", "issues": [], "total_checked": 0, "total_issues": 0, "has_auto_fix": True}
        # Pipeline validations (Asset Checker, Character Set) - run backend directly
        if module_key == 'asset_checker':
            try:
                try:
                    from ..ui_backend.qubeX_validator.AssetChecker import run_validation
                except Exception:
                    from model_pipeline.ui_backend.qubeX_validator.AssetChecker import run_validation
                return run_validation(mode=mode)
            except Exception as e:
                return {"status": "error", "issues": [{"object": "Scene", "message": str(e), "fixed": False}], "total_checked": 1, "total_issues": 1}
        if module_key == 'character_set':
            try:
                try:
                    from ..ui_backend.qubeX_validator.CharacterSet import run_validation as _char_set_run
                except Exception:
                    from model_pipeline.ui_backend.qubeX_validator.CharacterSet import run_validation as _char_set_run
                out = _char_set_run(mode=mode)
                if not isinstance(out, dict) or 'issues' not in out:
                    return {"status": "error", "issues": [{"object": "Scene", "message": "Character Set returned invalid result", "fixed": False}], "total_checked": 1, "total_issues": 1}
                return out
            except Exception as e:
                return {"status": "error", "issues": [{"object": "Scene", "message": "Character Set: {}".format(str(e)), "fixed": False}], "total_checked": 1, "total_issues": 1}
        if self.validator:
            return self.validator.run_module_validation(module_key, mode)
        return {"status": "success", "issues": [], "total_checked": 1, "total_issues": 0, "has_auto_fix": True}
    
    def _apply_fixes(self, module_key, issues):
        """Apply fixes for validation issues"""
        fixed_issues = []
        
        # List of validations that have auto-fix capability
        auto_fixable = [
            "unfrozenTransforms", "history", "uncenteredPivots", "emptyGroups", 
            "lamina", "namespaces", "shapeNames", "layers", "shaders"
        ]
        
        # Check if this validation has auto-fix capability
        has_auto_fix = module_key in auto_fixable
        
        # Special handling for namespaces - collect all unique namespaces first, then remove them
        if module_key == "namespaces":
            # Collect all unique namespaces from all issues
            namespaces_to_remove = set()
            for issue in issues:
                node_identifier = issue.get('object')
                # Convert UUID if needed
                if issue.get('_needs_name_conversion'):
                    node_name = self._convert_uuid_to_name(issue.get('uuid') or node_identifier)
                else:
                    node_name = node_identifier
                
                if node_name and ':' in node_name:
                    # Extract namespace (first part before ':')
                    namespace = node_name.split(':')[0]
                    # Skip root namespace and Maya internal namespaces
                    if namespace and namespace not in ['', 'UI', 'shared']:
                        namespaces_to_remove.add(namespace)
            
            # Get all namespaces in scene to handle nested namespaces
            all_namespaces = cmds.namespaceInfo(listOnlyNamespaces=True, recurse=True) or []
            ignore_namespaces = {'UI', 'shared'}
            
            # Collect namespaces to remove (including nested ones)
            namespaces_to_process = []
            for ns in all_namespaces:
                # Check if this namespace or any parent is in our list
                ns_parts = ns.split(':')
                root_ns = ns_parts[0] if ns_parts else ns
                if root_ns in namespaces_to_remove and ns not in ignore_namespaces:
                    namespaces_to_process.append(ns)
            
            # Sort by depth (deepest first) to handle nested namespaces correctly
            namespaces_to_process.sort(key=lambda x: x.count(':'), reverse=True)
            
            # Remove each namespace (merge with root)
            removed_namespaces = set()
            for namespace in namespaces_to_process:
                try:
                    # Check if namespace still exists
                    if cmds.namespace(exists=namespace):
                        cmds.namespace(removeNamespace=namespace, mergeNamespaceWithRoot=True)
                        # Add all parent namespaces to removed set
                        parts = namespace.split(':')
                        for i in range(1, len(parts) + 1):
                            removed_namespaces.add(':'.join(parts[:i]))
                except Exception as e:
                    print(f"Failed to remove namespace '{namespace}': {str(e)}")
            
            # Mark all issues as fixed if their namespace was removed
            for issue in issues:
                fixed_issue = issue.copy()
                node_identifier = issue.get('object')
                if issue.get('_needs_name_conversion'):
                    node_name = self._convert_uuid_to_name(issue.get('uuid') or node_identifier)
                else:
                    node_name = node_identifier
                
                if node_name and ':' in node_name:
                    namespace = node_name.split(':')[0]
                    if namespace in removed_namespaces:
                        fixed_issue['fixed'] = True
                    else:
                        fixed_issue['fixed'] = False
                else:
                    fixed_issue['fixed'] = False
                
                fixed_issues.append(fixed_issue)
            
            return fixed_issues, has_auto_fix
        
        # Special handling for layers - delete all display layers and animation layers except defaults (like RigX)
        if module_key == "layers":
            try:
                # Get all display layers
                all_display_layers = cmds.ls(type="displayLayer") or []
                extra_display_layers = []
                for layer in all_display_layers:
                    if layer not in ["defaultLayer", "default"]:
                        extra_display_layers.append(layer)
                
                # Get all animation layers
                all_anim_layers = cmds.ls(type="animLayer") or []
                extra_anim_layers = []
                for layer in all_anim_layers:
                    if layer != "BaseAnimation":
                        extra_anim_layers.append(layer)
                
                total_layers = extra_display_layers + extra_anim_layers
                
                if total_layers:
                    deleted_count = 0
                    failed_layers = []
                    
                    # Delete display layers
                    for layer in extra_display_layers:
                        if cmds.objExists(layer):
                            try:
                                cmds.delete(layer)
                                deleted_count += 1
                            except Exception as e:
                                print(f"Failed to delete display layer '{layer}': {str(e)}")
                                failed_layers.append(layer)
                    
                    # Delete animation layers
                    for layer in extra_anim_layers:
                        if cmds.objExists(layer):
                            try:
                                cmds.delete(layer)
                                deleted_count += 1
                            except Exception as e:
                                print(f"Failed to delete animation layer '{layer}': {str(e)}")
                                failed_layers.append(layer)
                    
                    # Mark all issues as fixed
                    for issue in issues:
                        fixed_issue = issue.copy()
                        if deleted_count > 0:
                            layer_type_msg = "layers" if len(extra_display_layers) > 0 and len(extra_anim_layers) > 0 else ("display layers" if len(extra_display_layers) > 0 else "animation layers")
                            fixed_issue['fixed'] = True
                            fixed_issue['message'] = f"{layer_type_msg.capitalize()} cleared: {deleted_count} layers removed"
                            if failed_layers:
                                fixed_issue['message'] += f" (Failed: {', '.join(failed_layers)})"
                        else:
                            fixed_issue['fixed'] = True
                            fixed_issue['message'] = "No layers to clear"
                        fixed_issues.append(fixed_issue)
                else:
                    # No layers to delete
                    for issue in issues:
                        fixed_issue = issue.copy()
                        fixed_issue['fixed'] = True
                        fixed_issue['message'] = "No display or animation layers found - scene is clean"
                        fixed_issues.append(fixed_issue)
            except Exception as e:
                # Mark all issues as failed
                for issue in issues:
                    fixed_issue = issue.copy()
                    fixed_issue['fixed'] = False
                    fixed_issue['message'] = f"{issue['message']} (Fix failed: {str(e)})"
                    fixed_issues.append(fixed_issue)
            
            return fixed_issues, has_auto_fix
        
        # Normal fixes for other validations
        for issue in issues:
            fixed_issue = issue.copy()
            # Get node name - convert UUID if needed
            node_identifier = issue.get('object')
            if issue.get('_needs_name_conversion'):
                node_name = self._convert_uuid_to_name(issue.get('uuid') or node_identifier)
            else:
                node_name = node_identifier
            
            if not node_name or node_name == 'System':
                fixed_issues.append(fixed_issue)
                continue
            
            try:
                # Apply fixes based on module type
                if module_key == "unfrozenTransforms":
                    cmds.makeIdentity(node_name, apply=True, translate=True, rotate=True, scale=True)
                    fixed_issue['fixed'] = True
                elif module_key == "history":
                    cmds.delete(node_name, constructionHistory=True)
                    fixed_issue['fixed'] = True
                elif module_key == "uncenteredPivots":
                    # Center pivot to geometry's bounding box center
                    try:
                        # Use Maya's built-in command to center pivots to geometry
                        cmds.xform(node_name, centerPivots=True)
                        fixed_issue['fixed'] = True
                    except Exception as e:
                        # Fallback: manually calculate and set pivot to bounding box center
                        try:
                            bbox = cmds.xform(node_name, query=True, boundingBox=True, worldSpace=True)
                            if bbox:
                                center_x = (bbox[0] + bbox[3]) / 2.0
                                center_y = (bbox[1] + bbox[4]) / 2.0
                                center_z = (bbox[2] + bbox[5]) / 2.0
                                cmds.xform(node_name, worldSpace=True, rotatePivot=[center_x, center_y, center_z])
                                cmds.xform(node_name, worldSpace=True, scalePivot=[center_x, center_y, center_z])
                                fixed_issue['fixed'] = True
                            else:
                                fixed_issue['message'] = f"{issue['message']} (No geometry found)"
                        except Exception as e2:
                            fixed_issue['message'] = f"{issue['message']} (Fix failed: {str(e2)})"
                elif module_key == "emptyGroups":
                    cmds.delete(node_name)
                    fixed_issue['fixed'] = True
                elif module_key == "lamina":
                    # Fix lamina faces
                    shapes = cmds.listRelatives(node_name, shapes=True, type='mesh')
                    if shapes:
                        try:
                            cmds.polyClean(shapes[0], laminaFaces=True)
                            fixed_issue['fixed'] = True
                        except:
                            pass
                elif module_key == "shapeNames":
                    # Fix shape names - rename shape to transformName + "Shape"
                    try:
                        # Get the short name of the transform (last part after '|')
                        transform_parts = node_name.split('|')
                        short_name = transform_parts[-1]
                        # Remove namespace if present to get base name
                        if ':' in short_name:
                            base_name = short_name.split(':')[-1]
                            namespace = short_name.split(':')[0]
                        else:
                            base_name = short_name
                            namespace = None
                        
                        # Expected shape name
                        expected_shape_name = base_name + "Shape"
                        
                        # Get shapes for this transform
                        shapes = cmds.listRelatives(node_name, shapes=True)
                        if shapes:
                            # Rename the first shape (main shape) to match expected name
                            shape = shapes[0]
                            
                            # Build the new shape name with namespace if needed
                            if namespace:
                                new_shape_name = f"{namespace}:{expected_shape_name}"
                            else:
                                new_shape_name = expected_shape_name
                            
                            # Rename the shape
                            cmds.rename(shape, new_shape_name)
                            fixed_issue['fixed'] = True
                        else:
                            fixed_issue['message'] = f"{issue['message']} (No shapes found)"
                    except Exception as e:
                        fixed_issue['message'] = f"{issue['message']} (Fix failed: {str(e)})"
                elif module_key == "shaders":
                    # Fix shaders - assign initialShadingGroup to meshes with custom shaders
                    # Unused shader nodes will be cleaned up at the end using MLdeleteUnused
                    try:
                        # Check if this is a transform (mesh) or a shader node
                        if not node_name or node_name == 'System':
                            # This might be an unused shader node - mark for cleanup
                            fixed_issue['fixed'] = True
                            fixed_issue['needs_cleanup_unused_shaders'] = True
                        else:
                            # Check node type
                            try:
                                node_type = cmds.nodeType(node_name)
                                
                                # If it's a transform, try to get mesh shapes
                                if node_type == 'transform':
                                    shapes = cmds.listRelatives(node_name, shapes=True, type='mesh', fullPath=True) or []
                                    if shapes:
                                        # Assign initialShadingGroup to all mesh shapes
                                        for shape in shapes:
                                            try:
                                                # First, get current shading groups
                                                current_sgs = cmds.listConnections(shape, type='shadingEngine') or []
                                                
                                                # Remove from all current shading groups first
                                                for sg in current_sgs:
                                                    if sg != 'initialShadingGroup':
                                                        try:
                                                            # Try to unlock instObjGroups if locked
                                                            inst_obj_groups = f"{shape}.instObjGroups"
                                                            if cmds.objExists(inst_obj_groups):
                                                                if cmds.getAttr(inst_obj_groups, lock=True):
                                                                    cmds.setAttr(inst_obj_groups, lock=False)
                                                            
                                                            # Remove from current shading group
                                                            cmds.sets(shape, edit=True, remove=sg)
                                                        except Exception as e:
                                                            print(f"Warning: Could not remove {shape} from {sg}: {e}")
                                                
                                                # Now assign to initialShadingGroup
                                                # Use transform instead of shape (more reliable)
                                                transform = cmds.listRelatives(shape, parent=True, fullPath=True)
                                                if transform:
                                                    try:
                                                        cmds.sets(transform[0], edit=True, forceElement='initialShadingGroup')
                                                    except:
                                                        # Fallback to shape if transform doesn't work
                                                        cmds.sets(shape, edit=True, forceElement='initialShadingGroup')
                                                else:
                                                    cmds.sets(shape, edit=True, forceElement='initialShadingGroup')
                                            except Exception as e:
                                                print(f"Warning: Failed to assign initialShadingGroup to {shape}: {e}")
                                        
                                        fixed_issue['fixed'] = True
                                        fixed_issue['needs_cleanup_unused_shaders'] = True
                                    else:
                                        # Transform but no mesh shapes - might be unused shader node
                                        fixed_issue['fixed'] = True
                                        fixed_issue['needs_cleanup_unused_shaders'] = True
                                else:
                                    # It's a shader node (material, shadingEngine, etc.) - mark for cleanup
                                    fixed_issue['fixed'] = True
                                    fixed_issue['needs_cleanup_unused_shaders'] = True
                            except Exception as e:
                                # If we can't determine type, assume it needs cleanup
                                fixed_issue['fixed'] = True
                                fixed_issue['needs_cleanup_unused_shaders'] = True
                    except Exception as e:
                        fixed_issue['message'] = f"{issue['message']} (Fix failed: {str(e)})"
                # Note: Many validations (like triangles, ngons, topology issues) 
                # cannot be auto-fixed and require manual intervention
                
            except Exception as e:
                fixed_issue['message'] = f"{issue['message']} (Fix failed: {str(e)})"
            
            fixed_issues.append(fixed_issue)
        
        # Clean up unused shader groups if shaders were fixed
        if module_key == "shaders":
            try:
                # Check if any shader fix was applied
                needs_cleanup = any(issue.get('needs_cleanup_unused_shaders', False) for issue in fixed_issues)
                if needs_cleanup:
                    # Count unused materials before deletion (using RigX logic)
                    to_check_list = cmds.ls(selection=False, materials=True) or []
                    unused_count = 0
                    if to_check_list and len(to_check_list) > 3:
                        default_mat_list = ['lambert1', 'standardSurface1', 'particleCloud1']
                        all_mat_list = list(set(to_check_list) - set(default_mat_list))
                        
                        # Get used materials by checking shadingEngine connections to geometry
                        used_mat_list = []
                        for material in all_mat_list:
                            shading_engines = cmds.listConnections(material, type='shadingEngine') or []
                            for sg in shading_engines:
                                members = cmds.sets(sg, query=True) or []
                                if members:
                                    for member in members:
                                        if cmds.objectType(member) in ['mesh', 'nurbsSurface', 'nurbsCurve']:
                                            used_mat_list.append(material)
                                            break
                                    if material in used_mat_list:
                                        break
                        
                        unused_mat_list = list(set(all_mat_list) - set(used_mat_list))
                        unused_count = len(unused_mat_list)
                    
                    # Use Maya's built-in command to delete unused materials (RigX approach)
                    try:
                        import maya.mel as mel
                        deleted_count = mel.eval("MLdeleteUnused;")
                        
                        # Update fixed issues message
                        for fixed_issue in fixed_issues:
                            if fixed_issue.get('needs_cleanup_unused_shaders'):
                                if fixed_issue.get('fixed'):
                                    if deleted_count > 0:
                                        fixed_issue['message'] = f"Assigned initialShadingGroup and deleted {deleted_count} unused shader node(s)"
                                    else:
                                        fixed_issue['message'] = f"Assigned initialShadingGroup (no unused shaders found)"
                    except Exception as e:
                        print(f"Warning: Error using MLdeleteUnused: {e}")
                        # Fallback to manual deletion if MEL command fails
                        for fixed_issue in fixed_issues:
                            if fixed_issue.get('needs_cleanup_unused_shaders'):
                                if fixed_issue.get('fixed'):
                                    fixed_issue['message'] = f"Assigned initialShadingGroup (cleanup failed: {str(e)})"
            except Exception as e:
                print(f"Warning: Error cleaning up unused shaders: {e}")
        
        return fixed_issues, has_auto_fix
    
    def _convert_uuid_to_name(self, uuid):
        """Convert UUID to node name with caching"""
        if uuid in self._uuid_to_name_cache:
            return self._uuid_to_name_cache[uuid]
        
        # Try multiple methods to convert UUID to name
        try:
            # Method 1: Direct ls call (most reliable for valid UUIDs)
            node_name_list = cmds.ls(uuid)
            if node_name_list and node_name_list[0]:
                node_name = node_name_list[0]
                self._uuid_to_name_cache[uuid] = node_name
                return node_name
        except:
            pass
        
        try:
            # Method 2: Try with long flag
            node_name_list = cmds.ls(uuid, long=True)
            if node_name_list and node_name_list[0]:
                node_name = node_name_list[0]
                self._uuid_to_name_cache[uuid] = node_name
                return node_name
        except:
            pass
        
        try:
            # Method 3: Use modelChecker's function
            from model_pipeline.ui_backend.modelChecker import modelChecker_commands as mcc
            node_name = mcc._getNodeName(uuid)
            if node_name:
                self._uuid_to_name_cache[uuid] = node_name
                return node_name
        except:
            pass
        
        # If all methods fail, return UUID
        return uuid
    
    def _convert_issue_uuids_to_names(self, issues):
        """Batch convert UUIDs to names in issues"""
        skip_names = ['persp', 'top', 'front', 'side']
        converted_issues = []
        
        # Collect all UUIDs that need conversion
        uuids_to_convert = []
        for issue in issues:
            if issue.get('_needs_name_conversion') and isinstance(issue.get('object'), str):
                uuid = issue.get('uuid') or issue.get('object')
                if uuid and uuid not in self._uuid_to_name_cache:
                    uuids_to_convert.append(uuid)
        
        # Batch convert UUIDs
        if uuids_to_convert:
            try:
                # Method 1: Try using modelChecker's batch function first
                try:
                    from model_pipeline.ui_backend.modelChecker import modelChecker_commands as mcc
                    node_names = mcc._batchGetNodeNames(uuids_to_convert)
                    for i, uuid in enumerate(uuids_to_convert):
                        if i < len(node_names) and node_names[i]:
                            self._uuid_to_name_cache[uuid] = node_names[i]
                except:
                    pass
                
                # Method 2: Try direct ls call (this should work for valid UUIDs)
                remaining_uuids = [u for u in uuids_to_convert if u not in self._uuid_to_name_cache]
                if remaining_uuids:
                    try:
                        node_names = cmds.ls(remaining_uuids) or []
                        for i, uuid in enumerate(remaining_uuids):
                            if i < len(node_names) and node_names[i]:
                                self._uuid_to_name_cache[uuid] = node_names[i]
                    except:
                        pass
                
                # Method 3: Try individual conversion for any remaining
                for uuid in uuids_to_convert:
                    if uuid not in self._uuid_to_name_cache:
                        try:
                            node_name = self._convert_uuid_to_name(uuid)
                            if node_name and node_name != uuid:
                                self._uuid_to_name_cache[uuid] = node_name
                        except:
                            pass
            except Exception as e:
                print(f"Warning: Batch UUID conversion failed: {e}")
        
        # Convert issues
        for issue in issues:
            converted_issue = issue.copy()
            if issue.get('_needs_name_conversion'):
                uuid = issue.get('uuid') or issue.get('object')
                
                # Special handling for layers - use layer cache for better name display
                layer_name_found = False
                try:
                    if hasattr(mcc, '_getLayerName'):
                        layer_name, layer_type = mcc._getLayerName(uuid)
                        if layer_name:
                            # Use layer name directly from cache
                            converted_issue['object'] = layer_name
                            # Update message to include layer type if it's an animation layer
                            if layer_type == "animLayer":
                                original_msg = converted_issue.get('message', '')
                                if 'Display layer' in original_msg or 'layer found' in original_msg.lower():
                                    converted_issue['message'] = original_msg.replace('Display layer', 'Animation layer').replace('layer found', 'Animation layer found')
                            converted_issues.append(converted_issue)
                            layer_name_found = True
                except:
                    pass
                
                # If layer name not found, use standard UUID to name conversion
                if not layer_name_found:
                    # Check if conversion is needed
                    if issue.get('_needs_name_conversion'):
                        node_name = self._convert_uuid_to_name(uuid)
                        
                        # If conversion failed (still UUID), try multiple methods
                        if node_name == uuid or not node_name:
                            # Method 1: Try direct ls call
                            try:
                                result = cmds.ls(uuid)
                                if result:
                                    node_name = result[0]
                            except:
                                pass
                            
                            # Method 2: Try with long flag
                            if node_name == uuid or not node_name:
                                try:
                                    result = cmds.ls(uuid, long=True)
                                    if result:
                                        node_name = result[0]
                                except:
                                    pass
                            
                            # If still no result, keep UUID
                            if node_name == uuid or not node_name:
                                node_name = uuid
                    else:
                        # Already a name, use it directly
                        node_name = uuid
                    
                    short_name = node_name.split('|')[-1] if '|' in node_name else node_name
                    
                    # Special handling for shader issues - update message based on node type
                    if issue.get('_is_shader_issue'):
                        if node_name and node_name != uuid:
                            # Try to get node type to determine message
                            try:
                                if cmds.objExists(node_name):
                                    node_type = cmds.nodeType(node_name)
                                    if node_type == 'shadingEngine':
                                        converted_issue['message'] = f"Unused shading engine"
                                    elif node_type in ['lambert', 'blinn', 'phong', 'phongE', 'anisotropic', 'standardSurface', 'aiStandardSurface', 'file', 'place2dTexture']:
                                        converted_issue['message'] = f"Unused shader node"
                                    elif node_type == 'transform':
                                        # Check if it has mesh shapes with custom shaders
                                        converted_issue['message'] = f"Mesh with custom shader (not initialShadingGroup)"
                                    else:
                                        converted_issue['message'] = f"Unused shader node ({node_type})"
                                else:
                                    # Node doesn't exist - might have been deleted
                                    converted_issue['message'] = f"Shader issue (node not found)"
                            except Exception as e:
                                # If we can't determine type, at least show the name
                                converted_issue['message'] = f"Shader issue"
                        elif node_name == uuid:
                            # Couldn't convert UUID - show UUID in message
                            converted_issue['message'] = f"Shader issue (UUID: {uuid[:8]}...)"
                    
                    # Skip default cameras
                    if short_name not in skip_names:
                        converted_issue['object'] = node_name
                        converted_issues.append(converted_issue)
            else:
                converted_issues.append(converted_issue)
        
        return converted_issues
    
    def display_results(self, action_type="validate", use_check_results=False, cached_results=None, single_module_key=None):
        """Display validation results in the results area - optimized like RigX"""
        # Collect all results from enabled modules
        all_errors = []
        all_warnings = []
        all_info = []
        
        # For single module verify (like RigX), only process that module
        if single_module_key:
            # Only show results for the single module that was verified
            if single_module_key in self.module_results_cache:
                results_dict = {single_module_key: self.module_results_cache[single_module_key]}
            else:
                # Fallback: get results for this module only
                results_dict = {single_module_key: self.run_module_validation(single_module_key, mode="check")}
        elif cached_results:
            # Use cached results if provided (from run_validation)
            results_dict = cached_results
        else:
            # Otherwise collect results from cache (fast) or run validation (slower)
            results_dict = {}
            for module_key, module_data in self.validation_modules.items():
                if module_data['enabled']:
                    # Use cached results if available, otherwise run validation
                    if module_key in self.module_results_cache:
                        results_dict[module_key] = self.module_results_cache[module_key]
                    else:
                        results_dict[module_key] = self.run_module_validation(module_key, mode="check")
        
        # Clear results display and line data
        self.results_display.clear()
        self.results_line_data.clear()
        
        # Process results (only for modules in results_dict)
        line_number = 0
        for module_key, results in results_dict.items():
            if module_key not in self.validation_modules:
                continue
            
            module_data = self.validation_modules[module_key]
            raw_issues = results.get('issues') if results else None
            if results and raw_issues is not None:
                # Convert UUIDs to names only when displaying (batch conversion for speed)
                issues = self._convert_issue_uuids_to_names(raw_issues if isinstance(raw_issues, list) else [])
                for issue in issues:
                    node_name = issue.get('object', '')
                    message = f"{module_data['name']}: {issue['message']} - {node_name}"
                    can_select = node_name and node_name not in ('System', 'Scene')

                    if 'ERROR' in issue.get('message', '').upper() or 'error' in issue.get('message', '').lower():
                        all_errors.append(message)
                        if can_select:
                            base_node = node_name.split('.')[0] if '.' in node_name else node_name
                            component = node_name if '.' in node_name else None
                            self.results_line_data[line_number] = {'node_name': base_node, 'component': component, 'module_key': module_key}
                            line_number += 1
                    elif issue.get('fixed', False):
                        all_info.append(f"✅ {message}")
                    else:
                        all_warnings.append(message)
                        if can_select:
                            base_node = node_name.split('.')[0] if '.' in node_name else node_name
                            component = node_name if '.' in node_name else None
                            self.results_line_data[line_number] = {'node_name': base_node, 'component': component, 'module_key': module_key}
                            line_number += 1
        
        # Display results
        if not all_errors and not all_warnings and not all_info:
            self.results_display.append("✅ All validations passed successfully!")
            return
        
        if all_errors:
            for error in all_errors:
                self.results_display.append(f"❌ {error}")
        
        if all_warnings:
            for warning in all_warnings:
                self.results_display.append(f"⚠️ {warning}")
        
        if all_info:
            for info in all_info:
                self.results_display.append(info)
    
    def show_results_context_menu(self, position):
        """Show context menu for results display with node selection option"""
        # Get the cursor position and line number
        cursor = self.results_display.cursorForPosition(position)
        line_number = cursor.blockNumber()
        
        # Check if we have node data for this line
        node_data = self.results_line_data.get(line_number)
        
        # Create context menu
        menu = QtWidgets.QMenu(self)
        
        if node_data:
            node_name = node_data.get('node_name')
            
            # Add "Select Node" action (only base node, like modelChecker)
            select_action = menu.addAction("Select Node")
            select_action.triggered.connect(lambda: self.select_error_node(node_name))
            
            # Add "Select All Error Nodes" action
            select_all_action = menu.addAction("Select All Error Nodes")
            select_all_action.triggered.connect(self.select_all_error_nodes)
            
            menu.addSeparator()
        
        # Add "Copy" action
        copy_action = menu.addAction("Copy")
        copy_action.triggered.connect(self.copy_selected_text)
        
        # Show menu at cursor position
        menu.exec_(self.results_display.mapToGlobal(position))
    
    def parse_errors_for_selection(self, errors_dict):
        """Parse errors using modelChecker runner (same logic as modelChecker) and return base nodes only.
        
        Uses mcr.parse_errors for consistency; then derives unique base node names for selection.
        """
        if not errors_dict or 'uuids' not in errors_dict:
            return []
        selectable = mcr.parse_errors(errors_dict)
        base_nodes = []
        for sel in selectable:
            base = sel.split('.')[0] if '.' in sel else sel
            if base and base not in base_nodes:
                base_nodes.append(base)
        return base_nodes

    def select_error_components(self, module_key):
        """Select error nodes/components using modelChecker's parse_errors (same as Model Checker 'Select Error Nodes')."""
        if not self.validator or not getattr(self.validator, '_last_diagnostics', None):
            return
        entry = self.validator._last_diagnostics.get(module_key)
        if not entry:
            return
        selectable = mcr.parse_errors(entry)
        if selectable:
            try:
                cmds.select(selectable, replace=True)
            except Exception as e:
                print("Select error: {}".format(e))
    
    def select_error_node(self, node_name):
        """Select a specific error node in Maya - only base node, not components (like modelChecker)
        
        Uses modelChecker's parseErrors logic but selects only base nodes, ignoring components.
        """
        try:
            # Always select only the base node (ignore components, like modelChecker)
            if node_name and cmds.objExists(node_name):
                cmds.select(node_name, replace=True)
                print(f"Selected: {node_name}")
            else:
                print(f"Warning: Node '{node_name}' not found in scene")
        except Exception as e:
            print(f"Error selecting node '{node_name}': {str(e)}")
    
    def select_all_error_nodes(self):
        """Select all error nodes from results - only base nodes (like modelChecker)"""
        try:
            # Collect all unique base nodes from results
            nodes_to_select = []
            for line_num, node_data in self.results_line_data.items():
                node_name = node_data.get('node_name')
                
                # Only add base node (ignore components)
                if node_name and cmds.objExists(node_name):
                    if node_name not in nodes_to_select:
                        nodes_to_select.append(node_name)
            
            if nodes_to_select:
                cmds.select(nodes_to_select, replace=True)
                print(f"Selected {len(nodes_to_select)} error node(s)")
            else:
                print("No valid error nodes found to select")
        except Exception as e:
            print(f"Error selecting all error nodes: {str(e)}")
    
    def copy_selected_text(self):
        """Copy selected text from results display"""
        selected_text = self.results_display.textCursor().selectedText()
        if selected_text:
            clipboard = QtWidgets.QApplication.clipboard()
            clipboard.setText(selected_text)
    
    def clear_results(self, clear_type="both"):
        """Clear results display"""
        if clear_type in ["both", "results"]:
            self.results_display.clear()
            self.results_line_data.clear()
            self._did_verify = False
            # Reset per-module verified state
            for module_key in self.module_verified.keys():
                self.module_verified[module_key] = False
            # Reset all status buttons
            self.reset_all_module_statuses()
    
    def update_module_status(self, module_key, status):
        """Update the status button for a specific module"""
        if module_key in self.module_status_buttons:
            status_btn = self.module_status_buttons[module_key]
            
            if status == 'pass':
                status_btn.setText("✓")
                status_btn.setStyleSheet("""
                    QPushButton { 
                        background-color: #3d405b; 
                        color: #e0e0e0; 
                        border: none;
                        border-radius: 3px;
                        font-size: 12px;
                        font-weight: bold;
                    }
                    QPushButton:disabled {
                        background-color: #3d405b;
                        color: #e0e0e0;
                    }
                """)
            elif status == 'fail':
                status_btn.setText("✗")
                status_btn.setStyleSheet("""
                    QPushButton { 
                        background-color: #f44336; 
                        color: #e0e0e0; 
                        border: none;
                        border-radius: 3px;
                        font-size: 12px;
                        font-weight: bold;
                    }
                    QPushButton:disabled {
                        background-color: #f44336;
                        color: #e0e0e0;
                    }
                """)
            elif status == 'warning':
                status_btn.setText("?")
                status_btn.setStyleSheet("""
                    QPushButton { 
                        background-color: #ff9800; 
                        color: #e0e0e0; 
                        border: none;
                        border-radius: 3px;
                        font-size: 12px;
                        font-weight: bold;
                    }
                    QPushButton:disabled {
                        background-color: #ff9800;
                        color: #e0e0e0;
                    }
                """)
            else:  # default
                status_btn.setText("✓")
                status_btn.setStyleSheet("""
                    QPushButton { 
                        background-color: #505050; 
                        color: #e0e0e0; 
                        border: none;
                        border-radius: 3px;
                        font-size: 12px;
                        font-weight: bold;
                    }
                    QPushButton:disabled {
                        background-color: #505050;
                        color: #e0e0e0;
                    }
                """)
    
    def update_module_status_from_results(self, module_key, results):
        """Update module status based on validation results"""
        if not results or 'status' not in results:
            self.update_module_status(module_key, 'default')
            return
        
        # Check if there are any issues
        total_issues = results.get('total_issues', 0)
        
        if total_issues == 0:
            self.update_module_status(module_key, 'pass')
        else:
            # Check if all issues were fixed
            fixed_issues = 0
            if 'issues' in results:
                for issue in results['issues']:
                    if issue.get('fixed', False):
                        fixed_issues += 1
            
            if fixed_issues == total_issues:
                self.update_module_status(module_key, 'pass')
            elif fixed_issues > 0:
                self.update_module_status(module_key, 'warning')
            else:
                self.update_module_status(module_key, 'fail')
    
    def reset_all_module_statuses(self):
        """Reset all module statuses to default (grey)"""
        for module_key in self.module_status_buttons:
            self.update_module_status(module_key, 'default')

# Global dialog reference
_dialog = None


def show_validator_window():
    """Show the validator window."""
    global _dialog
    
    # Close any existing validator windows first
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QubeXValidatorUI):
            try:
                w.close()
                w.deleteLater()
            except:
                pass
    
    # Clear the global reference
    _dialog = None
    
    # Create validator core instance
    from ..ui_core.qubeX_validator import QubeXValidator
    validator = QubeXValidator()
    
    # Create a new window instance with validator
    _dialog = QubeXValidatorUI(validator=validator)
    _dialog.setParent(maya_main_window(), QtCore.Qt.Window)
    _dialog.setWindowFlags(QtCore.Qt.Window)
    _dialog.show()
    return _dialog


def qubeX_validator_ui():
    """Alias for show_validator_window() to match naming convention."""
    return show_validator_window()
