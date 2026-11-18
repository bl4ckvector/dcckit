"""
Houdini Python Panel to fetch and set frame range from a shot_data.json file
based on the $JOB_PATH environment variable.

To launch, save this file (e.g., in $HOUDINI_USER_PREF_DIR/scripts/python)
and in a menu or shelf, run:

import set_shot_range_ui
set_shot_range_ui.show()

"""

import hou
import os
import json

# Use PySide2, which is standard in Houdini
from PySide2 import QtWidgets, QtCore, QtGui

# --- Global variable to store the UI instance ---
# This prevents the window from being garbage-collected and disappearing,
# and also prevents duplicate windows.
shot_range_ui_instance = None

class ShotRangeUI(QtWidgets.QWidget):
    """
    Main UI window class for the Shot Frame Range Setter.
    """
    
    def __init__(self, parent=None):
        # Initialize the QWidget
        super(ShotRangeUI, self).__init__(parent)
        
        # --- Class variables to store data ---
        self.start_frame = None
        self.end_frame = None
        self.json_path = ""
        self.job_path = ""

        # --- Window Setup ---
        self.setWindowTitle("Set Frame Range")
        # Set to be a floating tool window
        self.setWindowFlags(QtCore.Qt.Tool) 
        
        # --- Create UI Elements ---
        
        # 1. Main Layout
        main_layout = QtWidgets.QVBoxLayout()
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(10, 10, 10, 10)
        self.setGeometry(500*3, 500, 700, 300) #x,y,w,h
        # self.setMinimumSize(1500, 300)

        # 2. Info Group Box
        info_group = QtWidgets.QGroupBox("Shot Information")
        info_layout = QtWidgets.QFormLayout()
        
        self.job_path_label = QtWidgets.QLabel("...")
        self.job_path_label.setWordWrap(True)
        self.json_path_label = QtWidgets.QLabel("...")
        self.json_path_label.setWordWrap(True)
        self.range_label = QtWidgets.QLabel("N/A")
        
        info_layout.addRow("JOB Path:", self.job_path_label)
        info_layout.addRow("JSON File:", self.json_path_label)
        info_layout.addRow("Detected Range:", self.range_label)
        
        info_group.setLayout(info_layout)

        # 3. Status Label
        self.status_label = QtWidgets.QLabel("Click 'Fetch Data' to begin.")
        self.status_label.setAlignment(QtCore.Qt.AlignCenter)
        self.status_label.setStyleSheet("padding: 5px; border-radius: 4px; background-color: #333;")

        # 4. Buttons
        button_layout = QtWidgets.QHBoxLayout()
        
        self.fetch_button = QtWidgets.QPushButton("Fetch Data")
        self.fetch_button.setToolTip("Fetch frame range data from the shot_data.json file.")
        
        self.apply_button = QtWidgets.QPushButton("Apply to Scene")
        self.apply_button.setToolTip("Set the global frame range and playback bar.")
        self.apply_button.setEnabled(False) # Disabled until data is fetched
        
        button_layout.addWidget(self.fetch_button)
        button_layout.addWidget(self.apply_button)

        # --- Assemble the Layout ---
        main_layout.addWidget(info_group)
        main_layout.addWidget(self.status_label)
        main_layout.addLayout(button_layout)
        
        self.setLayout(main_layout)
        self.setMinimumWidth(450)
        
        # --- Connect Signals to Slots (Functions) ---
        self.fetch_button.clicked.connect(self.fetch_shot_data)
        self.apply_button.clicked.connect(self.apply_frame_range)

        # --- Initial Data Fetch ---
        self.fetch_shot_data()

    def fetch_shot_data(self):
        """
        The main logic function. Finds and reads the JSON file.
        """
        self.apply_button.setEnabled(False)
        self.set_status("Fetching...", "#555")

        # 1. Get $JOB_PATH
        self.job_path = hou.getenv("JOB_PATH")
        if not self.job_path:
            self.job_path_label.setText("- Not Set -")
            self.json_path_label.setText("-")
            self.range_label.setText("N/A")
            self.set_status("$JOB_PATH environment variable is not set.", "error")
            return

        self.job_path = self.job_path.replace("\\", "/")
        self.job_path_label.setText(self.job_path)

        # 2. Construct JSON path
        try:
            shot_root = os.path.dirname(self.job_path)
            self.json_path = os.path.join(shot_root, "publish", "master", "shot_data.json")
            self.json_path = self.json_path.replace("\\", "/")
            self.json_path_label.setText(self.json_path)
        except Exception as e:
            self.set_status(f"Error constructing path: {e}", "error")
            return

        # 3. Check if file exists
        if not os.path.exists(self.json_path):
            self.range_label.setText("N/A")
            self.set_status("JSON file not found at path.", "error")
            return

        # 4. Read the file
        try:
            with open(self.json_path, 'r') as f:
                shot_data = json.load(f)
        except Exception as e:
            self.range_label.setText("N/A")
            self.set_status(f"Error reading JSON file: {e}", "error")
            return

        # 5. Extract frame range
        # Get the metadata object first
        metadata = shot_data.get("metadata")
        
        if not metadata:
            self.range_label.setText("N/A")
            self.set_status("'metadata' key not found in JSON.", "error")
            return

        # Now get the keys from within the metadata object
        start = metadata.get("startTimeCode")
        end = metadata.get("endTimeCode")

        if start is None or end is None:
            self.range_label.setText("N/A")
            self.set_status("'startTimeCode' or 'endTimeCode' not found in JSON.", "error")
            return

        # 6. Validate and store data
        try:
            self.start_frame = int(start)
            self.end_frame = int(end)
            
            self.range_label.setText(f"{self.start_frame} - {self.end_frame}")
            self.set_status("Successfully fetched data!", "success")
            self.apply_button.setEnabled(True)
            
        except ValueError:
            self.range_label.setText("N/A")
            self.set_status(f"Frame data is not a valid number: '{start}', '{end}'", "error")
            self.start_frame = None
            self.end_frame = None

    def apply_frame_range(self):
        """
        Applies the stored frame range to the Houdini session.
        """
        if self.start_frame is None or self.end_frame is None:
            self.set_status("No valid frame range loaded to apply.", "error")
            return
            
        try:
            
            # Set global frame range ($FSTART, $FEND)
            hou.playbar.setFrameRange(self.start_frame, self.end_frame)
            
            # Set the timeline playback range
            hou.playbar.setPlaybackRange(self.start_frame, self.end_frame)
            
            # --- End of Fix ---
            
            # Set the current frame to the start
            hou.setFrame(self.start_frame)
            
            self.set_status(f"Frame range set to {self.start_frame} - {self.end_frame}", "success")
            
        except Exception as e:
            self.set_status(f"Error applying frame range: {e}", "error")

    def set_status(self, message, level="info"):
        """
        Helper function to update the status label with color.
        """
        self.status_label.setText(message)
        
        if level == "error":
            # Red
            self.status_label.setStyleSheet("padding: 5px; border-radius: 4px; background-color: #803333;")
        elif level == "success":
            # Green
            self.status_label.setStyleSheet("padding: 5px; border-radius: 4px; background-color: #338033;")
        else:
            # Neutral / Info
            self.status_label.setStyleSheet("padding: 5px; border-radius: 4px; background-color: #555;")

    def closeEvent(self, event):
        """
        When the window is closed, set the global instance to None
        so a new one can be created.
        """
        global shot_range_ui_instance
        shot_range_ui_instance = None
        event.accept()
        

def show():
    """
    Public function to create and show the UI.
    This is what to call from menu item.
    It ensures only one instance of the window exists.
    """
    global shot_range_ui_instance
    
    if shot_range_ui_instance:
        # If window exists, just bring it to the front
        shot_range_ui_instance.show()
        shot_range_ui_instance.raise_()
        shot_range_ui_instance.activateWindow()
    else:
        # Create a new window
        # We parent it to the Houdini main window
        parent = hou.qt.mainWindow()
        shot_range_ui_instance = ShotRangeUI(parent=parent)
        shot_range_ui_instance.show()

# --- End of Script ---


