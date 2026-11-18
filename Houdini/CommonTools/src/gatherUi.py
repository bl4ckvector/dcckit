# // METAL_GATHER_LIGHTING
# Author:: Ritwik-G (ritwik.g@zebufx.com)
# Version:: 1.5.0

import sys
import subprocess
import os
import re
import stat
import json
import datetime
import uuid

import hou
from pxr import Sdf
from PySide2 import QtCore, QtGui, QtWidgets
from PySide2.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QGroupBox, 
                               QLabel, QLineEdit, QComboBox, QTextEdit, 
                               QFrame, QTabWidget, QTreeWidget, QTreeWidgetItem, QCheckBox)

# /////////////////////////////////////////////
# UI main Code Class
# \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

class mainWindow(QWidget):
    def __init__(self):
        super(mainWindow, self).__init__()
        self.setObjectName("mainWidget")
        self.setWindowTitle("METAL_GATHER_LIGHTING       ( v1.5.0 )")
        self.setGeometry(500*3, 500, 500+400, 500+20) #x,y,w,h

        # --- Base Layout Properties ---
        self.baseLayout = QVBoxLayout(self)
        self.baseLayout.setContentsMargins(5,5,5,5)
        self.baseLayout.setSpacing(10)

        self.clock_timer = QtCore.QTimer(self)

        # --- log browser ---
        self.template_logs = []
        self.current_log_index = -1
        self.shot_logs = []
        self.current_shot_log_index = -1

        # --- 1. Tab Widget Setup ---
        self.tabWidget = QTabWidget()
        self.shotTab = QWidget()
        self.shotTabLayout = QVBoxLayout(self.shotTab)
        self.templateTab = QWidget()
        self.templateTabLayout = QVBoxLayout(self.templateTab)

        self.tabWidget.addTab(self.shotTab, "Shot")
        self.tabWidget.addTab(self.templateTab, "Template")


        # --- 2. Create All Widgets and Layouts ---

        # Buttons & Layout for SHOT Tab
        self.gatherBtn = QPushButton("Gather Shot")
        self.gatherBtn.setEnabled(False)
        self.gatherBtn.setToolTip("Select a shot file from the tree to Gather/Open it.")
        self.cancelBtn = QPushButton("Cancel")
        self.cancelBtn.setToolTip("to Close/Cancel UI")
        self.houOpenBtn = QPushButton("Houdini Open")
        self.houOpenBtn.setToolTip("Click for the usual Houdini Open Dialogue")
        self.shotBtnLayout = QHBoxLayout()
        self.shotBtnLayout.addWidget(self.houOpenBtn)
        self.shotBtnLayout.addWidget(self.gatherBtn)
        self.shotBtnLayout.addWidget(self.cancelBtn)


        # --- Create browser buttons for the SHOT tab ---
        # self.prevShotBtn = QPushButton("▲")
        # self.nextShotBtn = QPushButton("▼")
        # self.prevShotBtn.setFixedWidth(30)
        # self.nextShotBtn.setFixedWidth(30)
        # self.prevShotBtn.setToolTip("View previous log entry (Disabled)")
        # self.nextShotBtn.setToolTip("View next log entry (Disabled)")
        # self.prevShotBtn.setEnabled(False) 
        # self.nextShotBtn.setEnabled(False)


        # Buttons & Layout for TEMPLATE Tab
        self.gatherTemplateBtn = QPushButton("Gather Template")
        self.templateCancelBtn = QPushButton("Cancel")
        self.templateBtnLayout = QHBoxLayout()
        self.templateBtnLayout.addStretch()
        self.templateBtnLayout.addWidget(self.gatherTemplateBtn)
        self.templateBtnLayout.addWidget(self.templateCancelBtn)
        
        # Top-level Author Box
        self.authorGBox = QGroupBox("(*_*)")
        self.authorGBox.setMaximumHeight(80)
        self.authorGBoxLayot = QHBoxLayout(self.authorGBox)
        
        # Widgets for SHOT Tab
        self.projectGBox = QGroupBox("Project")
        self.projectGBoxLayout = QVBoxLayout(self.projectGBox)
        self.commentGBox = QGroupBox("Comment History")
        self.commentGBoxLayout = QVBoxLayout(self.commentGBox)
        
        # Core Widgets (mostly for Shot Tab)
        self.artistLbl = QLabel("Artist")
        self.artistLineEdit = QLineEdit()
        self.deptLbl = QLabel("Dept")
        self.deptLineEdit = QLineEdit()
        self.dateLbl = QLabel("Date")
        self.dateLineEdit = QLineEdit()
        self.jobLbl = QLabel("Job")
        self.jobComBox = QComboBox()
        self.seqNameLbl = QLabel("Sequence")
        self.seqNameComBox = QComboBox()
        self.shotNameLbl = QLabel("Shot")
        self.shotNameComBox = QComboBox()
        
        # MODIFICATION: New Tree Widget for Shot Tab
        self.shotTreeWidget = QTreeWidget()
        self.shotTreeWidget.setHeaderLabels(["File Name", "User", "Date"])
        self.shotTreeWidget.setToolTip("Lists available files to be gathered from the release directory.")
        self.shotTreeWidget.setAlternatingRowColors(True)
        
        # MODIFICATION: Ignore List Checkboxes
        self.ignoreListLbl = QLabel("Ignore List:")
        self.charCheckBox = QCheckBox("CHAR")
        self.envCheckBox = QCheckBox("ENV")
        self.propCheckBox = QCheckBox("PROP")
        self.fxCheckBox = QCheckBox("FX")
        self.crowdCheckBox = QCheckBox("CROWD")

        self.commentTextEdit = QTextEdit()
        self.commentTextEdit.setPlaceholderText("Select a file from the tree above to see its release comment...\n.\n.\n.\nDeveloped by Ritwik.G")
        self.commentTextEdit.setToolTip("Shows the comment associated with the selected file")
        self.commentTextEdit.setReadOnly(True) # Comments are for viewing only now
        self.commentTextEdit.setMinimumHeight(100)
        self.separator = QFrame()
        self.separator.setFrameShape(QFrame.HLine)
        self.separator.setFrameShadow(QFrame.Sunken)
        
        # Widgets for TEMPLATE Tab
        self.templateTree = QtWidgets.QTreeWidget()
        self.templatePathLineEdit = QLineEdit()
        self.templateCommentTextEdit = QTextEdit()

        # --- Create browser buttons for TEMPLATE Tab ---
        self.prevTemplateBtn = QPushButton("▲")
        self.nextTemplateBtn = QPushButton("▼")
        self.prevTemplateBtn.setFixedWidth(30)
        self.nextTemplateBtn.setFixedWidth(30)
        self.prevTemplateBtn.setToolTip("View previous log entry")
        self.nextTemplateBtn.setToolTip("View next log entry")

        # Initial states
        self.gatherTemplateBtn.setEnabled(False)


        # --- 3. Assemble All Layouts ---

        # Assemble Author GroupBox
        self.authorGBoxLayot.addWidget(self.artistLbl)
        self.authorGBoxLayot.addWidget(self.artistLineEdit)
        self.authorGBoxLayot.addWidget(self.deptLbl)
        self.authorGBoxLayot.addWidget(self.deptLineEdit)
        self.authorGBoxLayot.addWidget(self.dateLbl)
        self.authorGBoxLayot.addWidget(self.dateLineEdit)

        # Assemble Project GroupBox for SHOT Tab
        self.inputFilterLayout = QHBoxLayout()
        # Columns for inputFilterLayout
        for label, widget in [(self.jobLbl, self.jobComBox), (self.seqNameLbl, self.seqNameComBox), (self.shotNameLbl, self.shotNameComBox)]:
            col = QVBoxLayout()
            col.addWidget(label)
            col.addWidget(widget)
            self.inputFilterLayout.addLayout(col)
        
        self.projectGBoxLayout.addLayout(self.inputFilterLayout)
        self.projectGBoxLayout.addWidget(self.separator)
        self.projectGBoxLayout.addWidget(self.shotTreeWidget)

        # MODIFICATION: Assemble and add Ignore List layout
        self.ignoreListLayout = QHBoxLayout()
        self.ignoreListLayout.addWidget(self.ignoreListLbl)
        self.ignoreListLayout.addWidget(self.charCheckBox)
        self.ignoreListLayout.addWidget(self.envCheckBox)
        self.ignoreListLayout.addWidget(self.propCheckBox)
        self.ignoreListLayout.addWidget(self.fxCheckBox)
        self.ignoreListLayout.addWidget(self.crowdCheckBox)
        self.ignoreListLayout.addStretch()
        self.projectGBoxLayout.addLayout(self.ignoreListLayout)

        # Assemble Comment GroupBox for SHOT Tab
        # self.shotBrowserLayout = QHBoxLayout()
        # self.shotBrowserLayout.addStretch()
        # self.shotBrowserLayout.addWidget(self.prevShotBtn)
        # self.shotBrowserLayout.addWidget(self.nextShotBtn)
        
        # self.commentGBoxLayout.addLayout(self.shotBrowserLayout)
        self.commentGBoxLayout.addWidget(self.commentTextEdit)

        # Add content to SHOT Tab layout
        self.shotTabLayout.addWidget(self.projectGBox)
        self.shotTabLayout.addWidget(self.commentGBox)
        self.shotTabLayout.addLayout(self.shotBtnLayout)

        # New horizontal layout for the path and browser buttons
        self.pathBrowserLayout = QHBoxLayout()
        self.pathBrowserLayout.addWidget(self.templatePathLineEdit)
        self.pathBrowserLayout.addWidget(self.prevTemplateBtn)
        self.pathBrowserLayout.addWidget(self.nextTemplateBtn)

        # Configure the Template Tree
        self.templateTree.setHeaderLabels(["Templates"])
        self.templateTree.setToolTip("Click on Drop Down Arrow to view released templates")
        self.show_root_item = QtWidgets.QTreeWidgetItem(self.templateTree, ["Show"])
        self.sequence_root_item = QtWidgets.QTreeWidgetItem(self.templateTree, ["Sequence"])
        self.templateTree.setAlternatingRowColors(True)
        self.show_root_item.addChild(QtWidgets.QTreeWidgetItem()) # Add dummy child to show expand arrow
        self.sequence_root_item.addChild(QtWidgets.QTreeWidgetItem()) # Add dummy child to show expand arrow
        
        # Configure the other new template widgets
        self.templatePathLineEdit.setPlaceholderText("Selected Template Path will appear here...")
        self.templatePathLineEdit.setToolTip("Select a released .hip file to view its path")
        self.templatePathLineEdit.setReadOnly(True)
        self.templateCommentTextEdit.setPlaceholderText("Select a template file or browse history to see comments...\n.\n.\n.\nDeveloped by Ritwik.G")
        self.templateCommentTextEdit.setToolTip("Shows comments from log history.")
        self.templateCommentTextEdit.setReadOnly(True)
        self.gatherTemplateBtn.setToolTip("Select a template (or file) from the tree to Gather/Open it.")
        self.templateCancelBtn.setToolTip("to Cancel/Close UI")
        
        # Add content to the TEMPLATE TAB layout in the correct order
        self.templateTabLayout.addWidget(self.templateTree)
        self.templateTabLayout.addLayout(self.pathBrowserLayout)
        self.templateTabLayout.addWidget(self.templateCommentTextEdit)
        self.templateTabLayout.addStretch()
        self.templateTabLayout.addLayout(self.templateBtnLayout)


        # --- Final Main Layout Assembly ---
        self.baseLayout.addWidget(self.authorGBox)
        self.baseLayout.addWidget(self.tabWidget)

        # --- 4. Connect Signals and Fetch Initial Data ---
        self.setup_connections()
        self._load_shot_logs()
        self._load_template_logs()
        self.initialize_ui_data()


    # ///////////////////////////////////////////////////////
    # Signal to slot connection for Dynamic UI state Changes
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\


    def setup_connections(self):
        """Connect all UI signals to their slots."""
        # --- SHOT Tab Connections ---
        self.gatherBtn.clicked.connect(self.gather_shot)
        self.houOpenBtn.clicked.connect(self.open_houdini_file)
        self.cancelBtn.clicked.connect(self.close)
        
        self.seqNameComBox.currentTextChanged.connect(self.updateShotList)
        self.seqNameComBox.currentTextChanged.connect(self._populate_shot_tree)
        self.shotNameComBox.currentTextChanged.connect(self._populate_shot_tree)
        self.shotTreeWidget.itemSelectionChanged.connect(self.update_gather_button_state)
        self.shotTreeWidget.itemClicked.connect(self._display_comment_for_selected_shot)
        
        # self.prevShotBtn.clicked.connect(self._browse_prev_shot_log)
        # self.nextShotBtn.clicked.connect(self._browse_next_shot_log)

        # --- TEMPLATE Tab Connections ---
        self.gatherTemplateBtn.clicked.connect(self.gather_template)
        self.templateCancelBtn.clicked.connect(self.close)
        self.templateTree.itemExpanded.connect(self._on_template_item_expanded)
        self.templateTree.itemClicked.connect(self._on_template_item_clicked)
        self.prevTemplateBtn.clicked.connect(self._browse_prev_template_log)
        self.nextTemplateBtn.clicked.connect(self._browse_next_template_log)

        # --- Clock Timer --
        self.clock_timer.timeout.connect(self._update_clock)
        self.clock_timer.start(1000) # The interval is in milliseconds (1000 ms = 1 second)



    # --- Timer Update ----

    def _update_clock(self):
        """Updates the date and time display."""
        current_time_str = datetime.datetime.now().strftime("D--%d-%m-%Y || T--%H:%M:%S")
        self.dateLineEdit.setText(current_time_str)

    # /////////////////////////////////////////////
    # Job In Environment fetch & Pupulate UI
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def initialize_ui_data(self):
        """Fetch initial data from environment and populate the UI."""
        self.artistLineEdit.setText((os.getenv('USERNAME', 'user')).replace(".", "_"))
        self.artistLineEdit.setReadOnly(True)
        self._update_clock() 
        self.dateLineEdit.setReadOnly(True)

        job_info = self.get_job_info()
        if not job_info:
            hou.ui.displayMessage("Could not determine project from JOB_PATH.\nPlease check your environment.", title="Initialization Error", severity=hou.severityType.Warning)
            return

        show = job_info.get("show")
        department = job_info.get("department")
        sequence = job_info.get("sequence")
        shot = job_info.get("shot")
        path = job_info.get("path")
        
        if not all([show, department, sequence, shot, path]):
            print("Error: Job info dictionary is missing required keys.")
            return

        seqPath = path.rsplit("/",3)[0]+'/'
        shotPath = path.rsplit("/",2)[0]+'/'

        self.jobComBox.addItem(show)
        self.deptLineEdit.setText(department)
        self.deptLineEdit.setReadOnly(True)

        try:
            self.seqNameComBox.clear()
            self.seqItems = os.listdir(seqPath)
            self.seqNameComBox.addItems(self.seqItems)
            if sequence in self.seqItems:
                self.seqNameComBox.setCurrentText(sequence)
            
            self.shotNameComBox.clear()
            self.shotItems = os.listdir(shotPath)
            self.shotNameComBox.addItems(self.shotItems)
            if shot in self.shotItems:
                self.shotNameComBox.setCurrentText(shot)

        except FileNotFoundError:
            print("Warning: Could not find sequence or shot directories.")

        self._populate_shot_tree()




    def get_job_info(self):
        """Safely parses the JOB_PATH environment variable."""
        try:
            job_path = os.environ.get("JOB_PATH")
            if not job_path:
                return {}
            data = str(job_path).split("/")
            if len(data) < 9:
                print(f"Warning: JOB_PATH is too short ({len(data)} parts) and cannot be parsed.")
                return {}
            job_info = {"asset":data[-2],"show":data[-6],"sequence":data[-3],"shot":data[-2],"department":data[-1],"path":job_path, "server":data[-9], "metal":data[-8], "projects":data[-7]}
            return job_info
        except (IndexError, TypeError):
            print("Warning: Could not parse JOB_PATH.")
            return {}


    # /////////////////////////
    # Populate Shot ComboBox
    # \\\\\\\\\\\\\\\\\\\\\\\\\

    def updateShotList(self, new_sequence):
        """Updates the shot combobox when the sequence changes."""
        current_job_path = os.environ.get("JOB_PATH", "")
        if not current_job_path or not new_sequence:
            return
        path_parts = current_job_path.split("/")
        path_parts[-3] = new_sequence
        new_shot_path = '/'.join(path_parts[:-2]) + '/'
        self.shotNameComBox.clear()
        try:
            self.shotItems = os.listdir(new_shot_path)
            self.shotNameComBox.addItems(self.shotItems)
        except FileNotFoundError:
            pass

    # /////////////////////////////////
    # MODIFIED: Populate Shot Tree View
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _populate_shot_tree(self):
        """Scans the release directory and populates the shot tree view with file, user, and date."""
        self.shotTreeWidget.clear()
        self.shotTreeWidget.setHeaderLabels(["File Name", "User", "Date"])
        
        job_path = os.environ.get("JOB_PATH", "")
        shot_name = self.shotNameComBox.currentText()

        if not job_path or not shot_name:
            return

        release_dir = os.path.join(job_path, "release", "work")

        if not os.path.exists(release_dir):
            return

        # Use a regex to capture version details for sorting
        version_pattern = re.compile(r'_v(\d{3})\.(\d{3})\.hip')
        
        files_with_versions = []
        for filename in os.listdir(release_dir):
            if filename.startswith(shot_name) and filename.endswith((".hip", ".hipnc")):
                match = version_pattern.search(filename)
                if match:
                    major = int(match.group(1))
                    minor = int(match.group(2))
                    files_with_versions.append((major, minor, filename))

        # Sort files by major, then minor version, in descending order
        files_with_versions.sort(key=lambda x: (x[0], x[1]), reverse=True)

        # Create a lookup map from filepath to log entry for efficiency
        log_lookup = {}
        for entry in self.shot_logs:
            for f_path in entry.get("released_files", []):
                if "release/work" in f_path:
                    log_lookup[f_path] = entry

        for major, minor, filename in files_with_versions:
            full_path = os.path.join(release_dir, filename).replace("\\", "/")
            
            log_entry = log_lookup.get(full_path)
            user, date = "N/A", "N/A"
            if log_entry:
                user = log_entry.get("user", "N/A")
                raw_date = log_entry.get("dateTime", "N/A")
                try:
                    # Format "2024-10-14 13:28:00" into "2024-10-14"
                    dt_obj = datetime.datetime.strptime(raw_date, "%Y-%m-%d %H:%M:%S")
                    date = dt_obj.strftime("%Y-%m-%d")
                except (ValueError, TypeError):
                    date = raw_date # Fallback if format is unexpected
            
            item = QTreeWidgetItem([filename, user, date])
            item.setData(0, QtCore.Qt.UserRole, full_path)
            self.shotTreeWidget.addTopLevelItem(item)
        
        # Auto-resize columns to fit the content
        for i in range(self.shotTreeWidget.columnCount()):
            self.shotTreeWidget.resizeColumnToContents(i)


    # /////////////////////////
    # Load lightingReleaseLog
    # \\\\\\\\\\\\\\\\\\\\\\\\\

    def _load_shot_logs(self):
        """Loads the lightingReleaseLog.JSON file into memory without displaying it."""
        self.shot_logs = []
        try:
            job_path = self.get_job_info().get("path")
            if not job_path: return
            
            shot_root = os.path.dirname(job_path)
            log_directory = os.path.join(shot_root, "data", "lighting")
            log_file_path = os.path.join(log_directory, "lightingReleaseLog.JSON")
            if os.path.exists(log_file_path):
                with open(log_file_path, 'r', encoding='utf-8') as f:
                    self.shot_logs = json.load(f)
        except Exception as e:
            print(f"Error loading shot log: {e}")
        finally:
            self._update_shot_browser_button_state()


    # /////////////////////////
    # Scan lightingReleaseLog
    # \\\\\\\\\\\\\\\\\\\\\\\\\

    def _browse_prev_shot_log(self):
        """Navigates to the previous entry in the shot log."""
        if not self.shot_logs: return

        if self.current_shot_log_index == -1:
            self.current_shot_log_index = len(self.shot_logs) - 1
        elif self.current_shot_log_index > 0:
            self.current_shot_log_index -= 1
            
        self._display_shot_log_entry(self.current_shot_log_index)




    def _browse_next_shot_log(self):
        """Navigates to the next entry in the shot log."""
        if not self.shot_logs: return

        if self.current_shot_log_index == -1:
            self.current_shot_log_index = 0
        elif self.current_shot_log_index < len(self.shot_logs) - 1:
            self.current_shot_log_index += 1
            
        self._display_shot_log_entry(self.current_shot_log_index)



    # ////////////////////////////
    # Display lightingReleaseLog
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _display_shot_log_entry(self, index):
        """Updates the UI to show the shot log entry at the given index."""
        if 0 <= index < len(self.shot_logs):
            log_entry = self.shot_logs[index]
            
            released_files_str = "\n".join(log_entry.get('released_files', []))
            display_text = (
                f"--- Log Entry {index + 1} of {len(self.shot_logs)} ---\n"
                f"Date: {log_entry.get('dateTime', 'N/A')}\n"
                f"User: {log_entry.get('user', 'N/A')}\n"
                f"Mode: {log_entry.get('release_mode', 'N/A')}\n"
                f"Files:\n{released_files_str}\n\n"
                f"Comment:\n{log_entry.get('comment', '')}"
            )
            
            self.commentTextEdit.setText(display_text)
            self._update_shot_browser_button_state()

    def _display_comment_for_selected_shot(self, item, column):
        """Finds the log entry for the selected file and displays its comment."""
        self.commentTextEdit.clear()
        selected_file_path = item.data(0, QtCore.Qt.UserRole)
        if not selected_file_path:
            return

        found_entry = None
        for entry in reversed(self.shot_logs):
            if selected_file_path in entry.get("released_files", []):
                found_entry = entry
                break
        
        if found_entry:
            comment = found_entry.get('comment', 'No comment found for this file.')
            user = found_entry.get('user', 'N/A')
            date = found_entry.get('dateTime', 'N/A')
            display_text = (
                f"User: {user}\n"
                f"Date: {date}\n"
                f"--------------------\n"
                f"{comment}"
            )
            self.commentTextEdit.setText(display_text)
        else:
            self.commentTextEdit.setText("No log entry found for the selected file.")


    # ////////////////////////////
    # Log Button State Dynamics
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _update_shot_browser_button_state(self):
        """Enables or disables the shot browser buttons based on the available index."""
        pass



    # ////////////////////////////
    # RENAMED: Gather Shot Function
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def gather_shot(self):
        """
        Opens the selected Houdini scene and, if any 'Ignore' boxes are checked,
        creates a temporary filtered USDA for the sublayer node.
        """
        # 1. Get selected file and ignore list
        selected_items = self.shotTreeWidget.selectedItems()
        if not selected_items:
            hou.ui.displayMessage("No file selected in the tree.", severity=hou.severityType.Warning)
            return
        
        file_path_to_open = selected_items[0].data(0, QtCore.Qt.UserRole)

        ignore_keywords = []
        if self.charCheckBox.isChecked(): ignore_keywords.append('char')
        if self.envCheckBox.isChecked(): ignore_keywords.append('layout')
        if self.propCheckBox.isChecked(): ignore_keywords.append('prop')
        if self.fxCheckBox.isChecked(): ignore_keywords.append('fx')
        if self.crowdCheckBox.isChecked(): ignore_keywords.append('crowd')

        # 2. Check for unsaved changes before doing anything
        try:
            if hou.hipFile.hasUnsavedChanges():
                result = hou.ui.displayMessage(
                    "Current scene has unsaved changes. Do you want to save before opening a new file?",
                    buttons=("Save and Continue", "Discard and Continue", "Cancel"),
                    title="Unsaved Changes"
                )
                if result == 0: hou.hipFile.save()
                elif result == 2: return
        except Exception as e:
            print(f"Could not check for unsaved changes: {e}")

        try:
            # Always determine the master USDA path first
            job_path = os.environ.get("JOB_PATH", "")
            shot_name = self.shotNameComBox.currentText()
            if not job_path or not shot_name:
                raise ValueError("JOB_PATH or shot name is not defined.")

            shot_root_path = os.path.dirname(job_path)
            master_usda_path = os.path.join(shot_root_path, "publish", "master", f"{shot_name}_master.usda").replace("\\", "/")

            # 3. If nothing is ignored, load the file and ensure the master path is set
            if not ignore_keywords:
                hou.hipFile.load(file_path_to_open)
                
                stage = hou.node("/stage")
                sublayer_node = None
                if stage:
                    for child in stage.allSubChildren():
                        if child.type().name() == "sublayer":
                            sublayer_node = child
                            break
                
                if sublayer_node:
                    # BUG FIX: Use 'filepath1' as the parameter name
                    sublayer_node.parm("filepath1").set(master_usda_path)
                    hou.ui.displayMessage(f"Successfully opened and set master USDA:\n{file_path_to_open}", title="Gather Successful")
                else:
                    hou.ui.displayMessage(f"Gathered successfully, but could not find a 'sublayer' node in /stage to repoint.", title="Gather Warning", severity=hou.severityType.Warning)
                
                self.close()
                return

            # 4. If ignoring, perform the USDA filtering logic
            if not os.path.exists(master_usda_path):
                raise FileNotFoundError(f"Master USDA not found at: {master_usda_path}")

            master_dir = os.path.dirname(master_usda_path)

            # --- ADDITION: Cleanup old temporary files ---
            for filename in os.listdir(master_dir):
                if "_filtered_" in filename and filename.endswith(".usda"):
                    try:
                        os.remove(os.path.join(master_dir, filename))
                        print(f"Removed old temp file: {filename}")
                    except Exception as e:
                        print(f"Could not remove old temp file {filename}: {e}")
            # --- END ADDITION ---

            original_layer = Sdf.Layer.FindOrOpen(master_usda_path)
            if not original_layer:
                raise IOError("Could not open original USDA layer.")

            # Create the temp file in the same directory as the master
            temp_filename = f"{shot_name}_filtered_{uuid.uuid4().hex[:8]}.usda"
            temp_usda_path = os.path.join(master_dir, temp_filename).replace("\\", "/")
            
            # Create a new empty layer for our filtered content
            temp_layer = Sdf.Layer.CreateNew(temp_usda_path)
            
            # Use TransferContent to copy all metadata (like upAxis) correctly
            temp_layer.TransferContent(original_layer)
            
            # Now, clear and repopulate only the subLayerPaths
            temp_layer.subLayerPaths.clear()

            for sublayer_path in original_layer.subLayerPaths:
                if not any(keyword in sublayer_path.lower() for keyword in ignore_keywords):
                    temp_layer.subLayerPaths.append(sublayer_path)

            # Save the modified layer to the temporary path
            temp_layer.Save()

            hou.hipFile.load(file_path_to_open)
            
            stage = hou.node("/stage")
            sublayer_node = None
            if stage:
                for child in stage.allSubChildren():
                    if child.type().name() == "sublayer":
                        sublayer_node = child
                        break
            
            if sublayer_node:
                # BUG FIX: Use 'filepath1' as the parameter name
                sublayer_node.parm("filepath1").set(temp_usda_path)
                hou.ui.displayMessage(f"Gathered with sublayers ignored!\nTemporary layer: {temp_usda_path}", title="Gather Successful")
            else:
                hou.ui.displayMessage(f"Gathered successfully, but could not find a 'sublayer' node in /stage to repoint.", title="Gather Warning", severity=hou.severityType.Warning)

            self.close()

        except Exception as e:
            hou.ui.displayMessage(f"An error occurred during the gather process:\n{e}", severity=hou.severityType.Error)
            return


    # ////////////////////////////
    # MODIFIED: Gather Button State
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def update_gather_button_state(self):
        """Enables the gather button only if an item is selected in the shot tree."""
        is_item_selected = bool(self.shotTreeWidget.selectedItems())
        self.gatherBtn.setEnabled(is_item_selected)



    # ////////////////////////////
    # RENAMED: Houdini Open PopUp
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def open_houdini_file(self):
        """Opens the native Houdini 'Open File' dialog."""
        options = {"title": "Houdini Open File...", "pattern": "*.hip*", "chooser_mode": hou.fileChooserMode.Read}
        open_path = hou.ui.selectFile(**options)
        if open_path:
            try:
                hou.hipFile.load(open_path)
                print(f"File opened successfully from: {open_path}")
                self.close()
            except hou.OperationFailed as e:
                print(f"Error opening file: {e}")
        else:
            print("Houdini Open File was cancelled.")


    # --------------------------------------------------------- template tab Functions -------------------------------------------------- #
    # //////////////////////////////////////////
    # MODIFIED: Template Path Helper
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _get_template_path(self, level, template_name=None, version=None):
        """
        Constructs the file path for templates based on the new structure:
        Level -> publish -> TemplateName -> Version -> File
        """
        job_info = self.get_job_info()
        if not job_info: 
            return ""

        base_path = ""
        try:
            # Get the root .../Houdini_template/ directory
            if level == "Show":
                show_root = "/".join(job_info["path"].split("/")[:-5])
                base_path = os.path.join(show_root, "Production/projectData/templates/lighting/Houdini_template/publish/")
            elif level == "Sequence":
                sequence_root = "/".join(job_info["path"].split("/")[:-2])
                base_path = os.path.join(sequence_root, f"{job_info['sequence']}_Seq/templates/lighting/Houdini_template/publish/")
            else:
                return "" # Invalid level

            # Append template name and version if provided
            if template_name:
                base_path = os.path.join(base_path, template_name)
            if version:
                base_path = os.path.join(base_path, version)
                
            return base_path.replace("\\", "/")
            
        except Exception as e:
            print(f"Error constructing template path: {e}")
            return ""



    # ///////////////////////////////////////
    # MODIFIED: Template Tree Expansion
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _on_template_item_expanded(self, item):
        """
        Dynamically loads children based on the new 3-level hierarchy.
        """
        item.takeChildren() # Clear dummy child
        
        parent = item.parent()
        
        # Case 1: Expanding a LEVEL item ("Show" or "Sequence")
        # Parent is None. Item is "Show" or "Sequence".
        if parent is None:
            level_text = item.text(0)
            base_path = self._get_template_path(level=level_text)
            if os.path.exists(base_path):
                # List template name directories
                for template_name in sorted(os.listdir(base_path)):
                    if os.path.isdir(os.path.join(base_path, template_name)):
                        template_item = QtWidgets.QTreeWidgetItem([template_name])
                        item.addChild(template_item)
                        template_item.addChild(QtWidgets.QTreeWidgetItem()) # Add dummy child

        # Case 2: Expanding a TEMPLATE NAME item
        # Parent is "Show" or "Sequence". Item is template name.
        elif parent.parent() is None:
            level_text = parent.text(0)
            template_name = item.text(0)
            template_path = self._get_template_path(level=level_text, template_name=template_name)
            if os.path.exists(template_path):
                # List version directories
                for version_name in sorted(os.listdir(template_path)):
                    if os.path.isdir(os.path.join(template_path, version_name)) and version_name.startswith('v'):
                        version_item = QtWidgets.QTreeWidgetItem([version_name])
                        item.addChild(version_item)
                        version_item.addChild(QtWidgets.QTreeWidgetItem()) # Add dummy child

        # Case 3: Expanding a VERSION item
        # Parent is template name. Item is "v1", "v2", etc.
        else:
            level_text = parent.parent().text(0)
            template_name = parent.text(0)
            version_name = item.text(0)
            version_path = self._get_template_path(level=level_text, template_name=template_name, version=version_name)
            if os.path.exists(version_path):
                # List .hip files
                for filename in sorted(os.listdir(version_path)):
                    if filename.endswith((".hip", ".hipnc")):
                        file_item = QtWidgets.QTreeWidgetItem([filename])
                        item.addChild(file_item)



    # ////////////////////////////////
    # MODIFIED: Template Item Click Logic
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _on_template_item_clicked(self, item, column):
        """
        Updates the UI when a template tree item is clicked.
        - Enables button if a template name (level 2) or hip file (level 4) is clicked.
        """
        self.templatePathLineEdit.clear()
        self.gatherTemplateBtn.setEnabled(False) # Disable by default
        
        try:
            parent = item.parent()
            if not parent: return # Clicked on "Show" or "Sequence" (level 1)

            grandparent = parent.parent()
            
            # Case 1: Clicked on Template Name (level 2)
            if grandparent is None:
                # This is a template name item. Enable button, leave path line empty.
                self.gatherTemplateBtn.setEnabled(True)
                return

            great_grandparent = grandparent.parent()
            
            # Case 2: Clicked on Version (level 3)
            if great_grandparent is None:
                # Clicked on "v1", "v2", etc. Do nothing.
                return
                
            # Case 3: Clicked on .hip file (level 4)
            if great_grandparent is not None:
                # This is a file item.
                level_text = great_grandparent.text(0)
                template_name = grandparent.text(0)
                version_name = parent.text(0)
                filename = item.text(0)

                final_path = self._get_template_path(level_text, template_name, version_name)
                full_file_path = os.path.join(final_path, filename).replace("\\", "/")

                if os.path.exists(full_file_path):
                    self.templatePathLineEdit.setText(full_file_path)
                    self.gatherTemplateBtn.setEnabled(True) # Enable button
        
        except Exception as e:
            print(f"Error in _on_template_item_clicked: {e}")
            pass

    # ////////////////////////////////
    # RENAMED: Gather Template Function
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def gather_template(self):
        """
        Gathers the selected template.
        - If a specific file is selected (path in text box), gathers that file.
        - If a template name is selected (text box empty), finds and gathers the latest version.
        """
        file_path_to_open = self.templatePathLineEdit.text()

        try:
            # Case 1: User clicked a specific file (path is populated)
            if file_path_to_open:
                if not os.path.exists(file_path_to_open):
                    hou.ui.displayMessage("Selected file path not found.", severity=hou.severityType.Warning)
                    return
            
            # Case 2: User clicked a template name (path is empty)
            else:
                selected_item = self.templateTree.currentItem()
                if not selected_item:
                    hou.ui.displayMessage("No template selected.", severity=hou.severityType.Warning)
                    return

                # Check if this is a template name item (level 2)
                level_item = selected_item.parent()
                if not level_item or level_item.parent() is not None:
                    hou.ui.displayMessage("Please select a template name (e.g., 'MyTemplate') or a specific .hip file.", severity=hou.severityType.Warning)
                    return

                level_text = level_item.text(0)
                template_name = selected_item.text(0)
                
                template_base_path = self._get_template_path(level=level_text, template_name=template_name)
                
                if not os.path.exists(template_base_path):
                    raise FileNotFoundError(f"Template directory not found: {template_base_path}")

                # Find the latest version folder
                versions = []
                for v_name in os.listdir(template_base_path):
                    if v_name.startswith('v') and os.path.isdir(os.path.join(template_base_path, v_name)):
                        try:
                            versions.append(int(v_name[1:]))
                        except ValueError:
                            continue
                
                if not versions:
                    raise FileNotFoundError(f"No version folders (e.g., 'v1') found in {template_base_path}")
                
                latest_version_num = max(versions)
                latest_version_folder = f"v{latest_version_num}"
                latest_version_path = os.path.join(template_base_path, latest_version_folder)

                # Find the hip file inside the latest version folder
                found_hip_file = None
                for f in os.listdir(latest_version_path):
                    if f.endswith((".hip", ".hipnc")):
                        # Check if file name contains the template name
                        if template_name in f:
                            found_hip_file = f
                            break
                        if not found_hip_file: # Fallback to first hip file
                            found_hip_file = f
                
                if not found_hip_file:
                    raise FileNotFoundError(f"No .hip file found in latest version: {latest_version_path}")
                    
                file_path_to_open = os.path.join(latest_version_path, found_hip_file).replace("\\", "/")

            # --- Proceed with loading the file (common to both cases) ---
            
            if hou.hipFile.hasUnsavedChanges():
                result = hou.ui.displayMessage(
                    "Current scene has unsaved changes. Do you want to save before opening a new file?",
                    buttons=("Save and Continue", "Discard and Continue", "Cancel"),
                    title="Unsaved Changes"
                )
                if result == 0: hou.hipFile.save()
                elif result == 2: return

            hou.hipFile.merge(file_path_to_open)
            hou.ui.displayMessage(f"Successfully opened template:\n{file_path_to_open}", title="Gather Successful")
            self.close()

        except Exception as e:
            hou.ui.displayMessage(f"Failed to gather template:\n{e}", severity=hou.severityType.Error)


    # ////////////////////////////////
    # Write Template Log as .JSON
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _write_template_log_entry(self, release_data):
        """
        Handles reading, updating, and writing to the templateReleaseLog.JSON file.
        """
        try:
            # Log file is always in the root "Show" template directory
            log_directory = self._get_template_path(level="Show")
            if not log_directory:
                print("Error: Could not determine template log directory.")
                return
            
            # MODIFICATION: Log file is now inside the 'publish' directory
            log_file_path = os.path.join(log_directory, "templateReleaseLog.JSON").replace("\\", "/")
            os.makedirs(log_directory, exist_ok=True)


            if os.path.exists(log_file_path):
                try:
                    current_perms = os.stat(log_file_path).st_mode
                    os.chmod(log_file_path, current_perms | stat.S_IWRITE)
                except Exception as e:
                    print(f"Warning: Could not make template log file writable. {e}")

            existing_logs = []
            if os.path.exists(log_file_path):
                with open(log_file_path, 'r', encoding='utf-8') as f:
                    try:
                        existing_logs = json.load(f)
                        if not isinstance(existing_logs, list): existing_logs = []
                    except json.JSONDecodeError:
                        existing_logs = []
            
            existing_logs.append(release_data)
            with open(log_file_path, 'w', encoding='utf-8') as f:
                json.dump(existing_logs, f, indent=4)

            try:
                current_perms = os.stat(log_file_path).st_mode
                os.chmod(log_file_path, current_perms & ~stat.S_IWRITE)
                print(f"Template log entry added and file set to read-only.")
            except Exception as e:
                print(f"Warning: Could not set template log file to read-only. {e}")
        except Exception as e:
            print(f"Error: Could not write to template log file. {e}")




    # ////////////////////////////////
    # Load Template log/ Reserve
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _load_template_logs(self):
        """Loads the template log file into memory on startup."""
        self.template_logs = [] # Reset
        try:
            # Log file is always in the root "Show" template directory
            log_directory = self._get_template_path(level="Show")
            if not log_directory: return
            
            # MODIFICATION: Log file is now inside the 'publish' directory
            log_file_path = os.path.join(log_directory, "templateReleaseLog.JSON").replace("\\", "/")

            if os.path.exists(log_file_path):
                with open(log_file_path, 'r', encoding='utf-8') as f:
                    self.template_logs = json.load(f)
                print(f"Loaded {len(self.template_logs)} template log entries.")
        except Exception as e:
            print(f"Error loading template log: {e}")
        finally:
            self._update_template_browser_button_state()




    # ////////////////////////////////
    # Log view Reset on Typing a Name
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _on_template_name_changed(self, text):
        """When user types a new template name, clear history view and disable browser."""
        # This function is no longer connected, but kept for future use
        if text:
            self.current_log_index = -1
            self.templateCommentTextEdit.clear()
            self.templateCommentTextEdit.setPlaceholderText("Add comments for the new template release...")
            self.templatePathLineEdit.clear()
            self.prevTemplateBtn.setEnabled(False)
            self.nextTemplateBtn.setEnabled(False)
        else:
            self._update_template_browser_button_state()



    # ////////////////////////////////
    # Scan Template Logs
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _browse_prev_template_log(self):
        """Navigates to the previous entry in the log."""
        if not self.template_logs: return
        
        if self.current_log_index == -1:
            self.current_log_index = len(self.template_logs) - 1
        elif self.current_log_index > 0:
            self.current_log_index -= 1
            
        self._display_template_log_entry(self.current_log_index)




    def _browse_next_template_log(self):
        """Navigates to the next entry in the log."""
        if not self.template_logs: return

        if self.current_log_index == -1:
            self.current_log_index = 0
        elif self.current_log_index < len(self.template_logs) - 1:
            self.current_log_index += 1
            
        self._display_template_log_entry(self.current_log_index)




    # ////////////////////////////////
    # Display Template Logs
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _display_template_log_entry(self, index):
        """Updates the UI to show the log entry at the given index."""
        if 0 <= index < len(self.template_logs):
            log_entry = self.template_logs[index]
            
            display_text = (
                f"--- Log Entry {index + 1} of {len(self.template_logs)} ---\n"
                f"Date: {log_entry.get('dateTime', 'N/A')}\n"
                f"User: {log_entry.get('user', 'N/A')}\n"
                f"Level: {log_entry.get('level', 'N/A')}\n"
                f"File: {log_entry.get('released_file', '')}\n\n"
                f"Comment:\n{log_entry.get('comment', '')}"
            )
            
            self.templateCommentTextEdit.setText(display_text)
            self.templatePathLineEdit.clear() 
            self._update_template_browser_button_state()


    # ////////////////////////////////
    # LogView button State Update
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _update_template_browser_button_state(self):
        """
        Enables or disables the template browser buttons based on the available index.
        """
        has_logs = bool(self.template_logs)
        
        if not has_logs:
            self.prevTemplateBtn.setEnabled(False)
            self.nextTemplateBtn.setEnabled(False)
            return

        if self.current_log_index == -1:
            self.prevTemplateBtn.setEnabled(True)
            self.nextTemplateBtn.setEnabled(True)
        else:
            self.prevTemplateBtn.setEnabled(self.current_log_index > 0)
            self.nextTemplateBtn.setEnabled(self.current_log_index < len(self.template_logs) - 1)

    def closeEvent(self, event):
        """Cleans up the UI instance reference when the window is closed."""
        print("Closing UI and cleaning up reference...")
        if hasattr(hou.session, 'ui_instance'):
            hou.session.ui_instance = None
        super(mainWindow, self).closeEvent(event)

# /////////////////////////////////////////////
# STYLESHEET AND LAUNCHER ||||||||||||||||||||
# \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

HOUDINI_STYLE = """
/* ================================
   HOUDINI-STYLE DARK THEME
   ================================ */

/* General widget styling */
QWidget {
    font-family: "Segoe UI Variable"; /* ADDED: Sets the font family */
    font-size: 8pt;                  /* ADDED: Sets a fixed font size */
    background-color: #3c3c3c;
    color: #f0f0f0;
}

/* General orange selection color for lists/tables */
QAbstractItemView::item:selected {
    background-color: #f39c12;
    color: #000000;
}

/* TextEdit styling */
QTextEdit {
    background-color: #2c2c2c;
    border: 1px solid #5a5a5a;
    padding: 4px;
    border-radius: 3px;
}

/* Specific fix for ComboBox dropdown selection */
QComboBox QAbstractItemView::item:selected {
    background-color: #f39c12;
    color: #000000;
}

/* ================================
   QPushButton Styling
   ================================ */
QPushButton {
    background-color: #5a5a5a;
    border: 1px solid #6a6a6a;
    padding: 5px;
    border-radius: 3px;
}
QPushButton:hover {
    background-color: #6a6a6a;
}
QPushButton:pressed {
    background-color: #7a7a7a;
}
QPushButton:disabled { 
    background-color: #2a2a2a; 
    color: #5a5a5a; 
}

/* ================================
   QCheckBox Styling (Recommended)
   ================================ */
QCheckBox {
    spacing: 5px;
}

QCheckBox:hover {
    color: #ffffff; /* Make text brighter on hover */
}

/* Style the box only when it is UNCHECKED */
QCheckBox::indicator:unchecked {
    background-color: #2a2a2a;
    border: 1px solid #9a9a9a;
    border-radius: 3px;
    width: 15px;
    height: 15px;
}

/* Add an orange border highlight on hover for the UNCHECKED box */
QCheckBox::indicator:unchecked:hover {
    border: 1px solid #f39c12;
}
/* ================================
   QRadioButton Styling
   ================================ */
QRadioButton {
    spacing: 5px;
}

QRadioButton:hover {
    color: #ffffff;
}

/* The circular indicator */
QRadioButton::indicator {
    width: 15px;
    height: 15px;
    background-color: #2a2a2a;
    border: 1px solid #9a9a9a;
    border-radius: 8px; /* Makes it a circle */
}

QRadioButton::indicator:hover {
    border: 1px solid #f39c12;
}

/* The indicator when checked */
QRadioButton::indicator:checked {
    border: 1px solid #f39c12;
    /* Use a radial gradient to create the inner dot */
    background-color: qradialgradient(
        cx: 0.5, cy: 0.5, radius: 0.5,
        fx: 0.5, fy: 0.5,
        stop: 0.4 #f39c12, /* The orange dot */
        stop: 0.5 #2a2a2a  /* The area outside the dot */
    );
}
/* ================================
   QTreeWidget / Tree View Styling
   ================================ */
QTreeWidget {
    border: none;
    background-color: #303030;         /* Base row color */
    alternate-background-color: #353535; /* Subtle alternate row color */
}

QTreeWidget::item {
    padding: 3px;
}

QTreeWidget::item:hover {
    background-color: rgba(243, 156, 18, 40); /* Dimmed orange highlight */
}

QTreeWidget::item:selected {
    background-color: #f39c12; /* Full orange for selection */
    color: #000000;
}
"""

def launch():
    """Launches the UI, ensuring only one instance exists."""
    app = QtWidgets.QApplication.instance()
    if app:
        app.setStyle("Fusion")
        app.setStyleSheet(HOUDINI_STYLE)

    if hasattr(hou.session, 'ui_instance') and hou.session.ui_instance:
        try:
            hou.session.ui_instance.close()
        except Exception as e:
            print(f"Error closing existing UI: {e}")
    
    hou.session.ui_instance = mainWindow()
    hou.session.ui_instance.show()

