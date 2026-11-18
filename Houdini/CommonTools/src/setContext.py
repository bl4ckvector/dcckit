# -*- coding: utf-8 -*-

"""
PySide2 UI for building and setting a JOB_PATH environment variable in Houdini.
- Dynamically scans the file system to populate dropdowns.
- Sets the 'JOB_PATH' and 'JOB' variables for the current Houdini session.
"""

import os
from PySide2 import QtWidgets, QtCore, QtGui

try:
    import hou
except ImportError:
    # This allows the script to run outside Houdini for testing,
    # though the hou-specific functions will fail.
    class hou:
        @staticmethod
        def ui(): return None
        @staticmethod
        def putenv(key, value): print(f"hou.putenv('{key}', '{value}')")
        class HUi:
            @staticmethod
            def displayMessage(msg, title=""): print(f"Houdini Message ({title}):\n{msg}")
            @staticmethod
            def mainQtWindow(): return None
    print("Warning: 'hou' module not found. Running in standalone mode.")


class SetJobPathUI(QtWidgets.QWidget):
    """A UI to browse and set the JOB_PATH for a Houdini session."""

    def __init__(self, parent=None):
        super(SetJobPathUI, self).__init__(parent)

        # --- Basic Window Setup ---
        self.setWindowTitle("Set JOB Context")
        self.setObjectName("SetJobPathUI")
        self.setWindowFlags(QtCore.Qt.Window)
        self.setMinimumSize(550, 300)

        # --- Create UI Elements and Layout ---
        self._create_widgets()
        self._create_layout()
        self._create_connections()
        self._apply_stylesheet()

        # --- Initial Population ---
        self._populate_shows()

    def _create_widgets(self):
        """Create all the widgets needed for the UI."""
        # Path Components
        self.root_path_edit = QtWidgets.QLineEdit("Q:/METAL/projects")
        self.root_path_edit.setReadOnly(True)
        self.show_combo = QtWidgets.QComboBox()
        self.sequence_combo = QtWidgets.QComboBox()
        self.shot_combo = QtWidgets.QComboBox()
        self.department_combo = QtWidgets.QComboBox()
        
        # Static elements based on your structure
        self.production_label = QtWidgets.QLabel("Production/Shots/")
        self.production_label.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        
        # Display and Action
        self.final_path_display = QtWidgets.QLineEdit()
        self.final_path_display.setReadOnly(True)
        self.final_path_display.setPlaceholderText("Final constructed path will appear here...")
        
        self.set_path_button = QtWidgets.QPushButton("Set JOB_PATH and Apply")
        
        # Add default department items
        self.department_combo.addItems(["lighting", "FX", "animation", "comp", "layout"])

    def _create_layout(self):
        """Create and arrange layouts for the widgets."""
        main_layout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(10)

        form_layout = QtWidgets.QFormLayout()
        form_layout.setVerticalSpacing(12)
        
        form_layout.addRow("Server Root:", self.root_path_edit)
        form_layout.addRow("Show:", self.show_combo)

        # Special layout for the static "Production/Shots" part
        seq_layout = QtWidgets.QHBoxLayout()
        # seq_layout.addWidget(self.production_label)
        seq_layout.addWidget(self.sequence_combo)
        form_layout.addRow("Sequence:", seq_layout)
        
        form_layout.addRow("Shot:", self.shot_combo)
        form_layout.addRow("Department:", self.department_combo)

        main_layout.addLayout(form_layout)
        main_layout.addSpacing(15)
        main_layout.addWidget(QtWidgets.QLabel("Constructed Path:"))
        main_layout.addWidget(self.final_path_display)
        main_layout.addSpacing(10)
        main_layout.addWidget(self.set_path_button)
        main_layout.addStretch()

    def _create_connections(self):
        """Connect widget signals to corresponding slots (functions)."""
        self.root_path_edit.textChanged.connect(self._populate_shows)
        self.show_combo.currentIndexChanged.connect(self._populate_sequences)
        self.sequence_combo.currentIndexChanged.connect(self._populate_shots)
        
        # Any change should update the final path display
        self.root_path_edit.textChanged.connect(self._update_final_path)
        self.show_combo.currentIndexChanged.connect(self._update_final_path)
        self.sequence_combo.currentIndexChanged.connect(self._update_final_path)
        self.shot_combo.currentIndexChanged.connect(self._update_final_path)
        self.department_combo.currentIndexChanged.connect(self._update_final_path)
        
        self.set_path_button.clicked.connect(self._set_job_path)

    def _get_subdirectories(self, path):
        """Safely gets a list of subdirectories from a given path."""
        if not os.path.isdir(path):
            return []
        try:
            # Use os.scandir for better performance
            dirs = [entry.name for entry in os.scandir(path) if entry.is_dir()]
            return sorted(dirs)
        except OSError:
            return []

    def _populate_shows(self):
        """Populate the 'Show' combobox based on the root path."""
        self.show_combo.clear()
        root_path = self.root_path_edit.text()
        shows = self._get_subdirectories(root_path)
        if shows:
            self.show_combo.addItems(shows)
        else:
            self.show_combo.addItem("[No shows found]")
            self._populate_sequences() # Cascade to clear subsequent boxes

    def _populate_sequences(self):
        """Populate the 'Sequence' combobox based on the selected show."""
        self.sequence_combo.clear()
        root_path = self.root_path_edit.text()
        current_show = self.show_combo.currentText()
        # This path is based on your example structure
        seq_path = os.path.join(root_path, current_show, "Production", "Shots")
        sequences = self._get_subdirectories(seq_path)
        if sequences:
            self.sequence_combo.addItems(sequences)
        else:
            self.sequence_combo.addItem("[No sequences found]")
            self._populate_shots() # Cascade to clear shot box
            
    def _populate_shots(self):
        """Populate the 'Shot' combobox based on the selected sequence."""
        self.shot_combo.clear()
        root_path = self.root_path_edit.text()
        current_show = self.show_combo.currentText()
        current_seq = self.sequence_combo.currentText()
        shot_path = os.path.join(root_path, current_show, "Production", "Shots", current_seq)
        shots = self._get_subdirectories(shot_path)
        if shots:
            self.shot_combo.addItems(shots)
        else:
            self.shot_combo.addItem("[No shots found]")
        self._update_final_path() # Final update

    def _update_final_path(self):
        """Construct the final path string and display it."""
        parts = [
            self.root_path_edit.text(),
            self.show_combo.currentText(),
            "Production",
            "Shots",
            self.sequence_combo.currentText(),
            self.shot_combo.currentText(),
            self.department_combo.currentText(),
        ]
        
        # Filter out any placeholder text before joining
        valid_parts = [p for p in parts if p and not p.startswith("[No")]
        
        # Use os.path.join for correct slashes, then convert to forward slashes for consistency
        final_path = os.path.join(*valid_parts).replace("\\", "/")
        self.final_path_display.setText(final_path)

    def _set_job_path(self):
        """Set the constructed path as JOB_PATH and JOB in the Houdini environment."""
        final_path = self.final_path_display.text()
        if not final_path or not os.path.isdir(final_path):
            hou.ui.displayMessage(
                "The constructed path is invalid or does not exist.\nPlease check your selections.",
                title="Path Error"
            )
            return

        # 1. Set for the current Python process
        os.environ['JOB_PATH'] = final_path
        
        # 2. Set for the Houdini session (this is the most important part)
        # It's standard practice to set both JOB and JOB_PATH
        hou.putenv('JOB_PATH', final_path)
        hou.putenv('JOB', final_path)
        
        # 3. Inform the user
        hou.ui.displayMessage(
            f"Environment variables 'JOB' and 'JOB_PATH' have been set to:\n\n{final_path}\n\nYou may need to restart Houdini or source project settings for all changes to take effect.",
            title="Success"
        )
        print(f"INFO: JOB_PATH set to {final_path}")
        self.close()

    def _apply_stylesheet(self):
        """Apply the Fusion-inspired grey and orange QSS stylesheet."""
        self.setStyleSheet("""
            QWidget#SetJobPathUI {
                background-color: #3c3c3c;
                color: #f0f0f0;
                font-family: 'Segoe UI Variable';
                font-size: 8pt;
            }
            QLabel {
                color: #f0f0f0;
            }
            QLineEdit {
                background-color: #2a2a2a;
                color: #f0f0f0;
                border: 1px solid #555555;
                border-radius: 4px;
                padding: 5px;
                font-size: 7.2pt;
            }
            QLineEdit:read-only {
                background-color: #333333;
            }
        """)

def show():
    """Function to create and show the UI instance in Houdini."""
    parent = hou.ui.mainQtWindow()
    # Close existing instance if it exists
    if hasattr(parent, '_set_job_path_ui_instance'):
        try:
            parent._set_job_path_ui_instance.close()
        except RuntimeError:
            pass

    ui_instance = SetJobPathUI(parent=parent)
    ui_instance.show()
    # Store the instance on the parent to prevent garbage collection
    if parent:
        parent._set_job_path_ui_instance = ui_instance

# Example of how to run it from Houdini's Python Source Editor or a shelf tool:
# show()