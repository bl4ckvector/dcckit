# // METAL_RELEASE_AS_FOR_HOUDINI
# Author:: Ritwik-G (ritwik.g@zebufx.com)
# Version:: 1.5.0

import sys
import subprocess
import os
import re
import stat
import json
import datetime

import hou
from PySide2 import QtCore, QtGui, QtWidgets
from PySide2.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QGroupBox, 
                               QLabel, QLineEdit, QComboBox, QSpinBox, QTextEdit, 
                               QFrame, QCheckBox, QRadioButton, QTabWidget)

# /////////////////////////////////////////////
# UI main Code Class
# \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

class mainWindow(QWidget):
    def __init__(self):
        super(mainWindow, self).__init__()
        self.setObjectName("mainWidget")
        self.setWindowTitle("Metal_Release_Lighting        ( v1.5.0 )")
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
        self.saveBtn = QPushButton("Release As")
        self.saveBtn.setEnabled(False)
        self.saveBtn.setToolTip("Release/Save in pipeline rule. Add Comment to Activate this Button")
        self.cancelBtn = QPushButton("Cancel")
        self.cancelBtn.setToolTip("to Close/Cancel UI")
        self.houSaveAsBtn = QPushButton("Houdini Save As")
        self.houSaveAsBtn.setToolTip("Click for Usual houdini Save As Dialogue")
        self.shotBtnLayout = QHBoxLayout()
        self.shotBtnLayout.addWidget(self.houSaveAsBtn)
        self.shotBtnLayout.addWidget(self.saveBtn)
        self.shotBtnLayout.addWidget(self.cancelBtn)


        # --- Create browser buttons for the SHOT tab ---
        self.prevShotBtn = QPushButton("▲")
        self.nextShotBtn = QPushButton("▼")
        self.prevShotBtn.setFixedWidth(30)
        self.nextShotBtn.setFixedWidth(30)
        self.prevShotBtn.setToolTip("View previous log entry")
        self.nextShotBtn.setToolTip("View next log entry")
        self.prevShotBtn.setEnabled(False) # Will be enabled when logs are loaded
        self.nextShotBtn.setEnabled(False)


        # Buttons & Layout for TEMPLATE Tab
        self.templateReleaseBtn = QPushButton("Release Template")
        self.templateCancelBtn = QPushButton("Cancel")
        self.templateBtnLayout = QHBoxLayout()
        self.templateBtnLayout.addStretch()
        self.templateBtnLayout.addWidget(self.templateReleaseBtn)
        self.templateBtnLayout.addWidget(self.templateCancelBtn)
        
        # Top-level Author Box
        self.authorGBox = QGroupBox("(*_*)")
        self.authorGBox.setMaximumHeight(80)
        self.authorGBoxLayot = QHBoxLayout(self.authorGBox)
        
        # Widgets for SHOT Tab
        self.projectGBox = QGroupBox("Project")
        self.projectGBoxLayout = QVBoxLayout(self.projectGBox)
        self.commentGBox = QGroupBox("Comment")
        # self.commentGBox.setMaximumHeight(120)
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
        self.releaseModeLbl = QLabel("Release_Mode")
        self.releaseModeCheckBox = QRadioButton("Release To Render")
        self.releaseModeCheckBox.setToolTip("✓ - to Release for Render. Uncheck for WIP")
        self.verMajorLbl = QLabel("Version_Major")
        self.verMajorSpinBox = QSpinBox()
        self.verMajorSpinBox.setRange(1,999)
        self.verMajorSpinBox.setPrefix("v")
        self.verMajorSpinBox.setValue(1)
        self.verMajorSpinBox.textFromValue = lambda val:f"{val:03}"
        self.verMinorLbl = QLabel("Version_Minor")
        self.verMinorSpinBox = QSpinBox()
        self.verMinorSpinBox.setRange(1,999)
        self.verMinorSpinBox.setValue(1)
        self.verMinorSpinBox.textFromValue = lambda val:f"{val:03}"
        self.deptSufixLbl = QLabel("Sufix")
        self.deptSufixLineEdit = QLineEdit()
        self.deptSufixLineEdit.setPlaceholderText("eg:Blocking")
        self.deptSufixLineEdit.setClearButtonEnabled(True)
        self.deptSufixLineEdit.setMaximumWidth(300)
        self.commentTextEdit = QTextEdit()
        self.commentTextEdit.setPlaceholderText("Add your Comment. Note: Without a Comment, Release won't work... \n.\n.\n.\nDeveloped by Ritwik.G")
        self.commentTextEdit.setToolTip("Add Comment for record/Log while releasing")
        self.commentTextEdit.setMinimumHeight(100)
        self.separator = QFrame()
        self.separator.setFrameShape(QFrame.HLine)
        self.separator.setFrameShadow(QFrame.Sunken)
        
        # Widgets for TEMPLATE Tab
        self.templateTree = QtWidgets.QTreeWidget()
        self.templateNameLineEdit = QLineEdit()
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
        self.templateNameLineEdit.setEnabled(False)
        self.templateReleaseBtn.setEnabled(False)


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
        self.outputFilterLayout = QHBoxLayout()
        # Columns for inputFilterLayout
        for label, widget in [(self.jobLbl, self.jobComBox), (self.seqNameLbl, self.seqNameComBox), (self.shotNameLbl, self.shotNameComBox)]:
            col = QVBoxLayout()
            col.addWidget(label)
            col.addWidget(widget)
            self.inputFilterLayout.addLayout(col)
        # Columns for outputFilterLayout
        for label, widget in [(self.releaseModeLbl, self.releaseModeCheckBox), (self.verMajorLbl, self.verMajorSpinBox), (self.verMinorLbl, self.verMinorSpinBox), (self.deptSufixLbl, self.deptSufixLineEdit)]:
            col = QVBoxLayout()
            col.addWidget(label)
            col.addWidget(widget)
            self.outputFilterLayout.addLayout(col)
        self.projectGBoxLayout.addLayout(self.inputFilterLayout)
        self.projectGBoxLayout.addWidget(self.separator)
        self.projectGBoxLayout.addLayout(self.outputFilterLayout)

        # Assemble Comment GroupBox for SHOT Tab
        self.shotBrowserLayout = QHBoxLayout()
        # self.shotBrowserLayout.addWidget(QLabel("Browse History:"))
        self.shotBrowserLayout.addStretch()
        self.shotBrowserLayout.addWidget(self.prevShotBtn)
        self.shotBrowserLayout.addWidget(self.nextShotBtn)
        
        self.commentGBoxLayout.addLayout(self.shotBrowserLayout)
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

        # Configure the Tree
        self.templateTree.setHeaderLabels(["Templates"])
        self.templateTree.setToolTip("Click on Drop Down Arrow to view released templates")
        self.show_root_item = QtWidgets.QTreeWidgetItem(self.templateTree, ["Show"])
        self.sequence_root_item = QtWidgets.QTreeWidgetItem(self.templateTree, ["Sequence"])
        self.templateTree.setAlternatingRowColors(True)
        self.show_root_item.addChild(QtWidgets.QTreeWidgetItem())
        self.sequence_root_item.addChild(QtWidgets.QTreeWidgetItem())
        
        # Configure the other new template widgets
        self.templateNameLineEdit.setPlaceholderText("Select the ROOT (Show or Sequence) & Enter New Template Name Here, to RELEASE...")
        self.templateNameLineEdit.setToolTip("Provide the NAME of the template. Ignore .hip extension")
        self.templateNameLineEdit.setClearButtonEnabled(True)
        self.templatePathLineEdit.setPlaceholderText("Selected Release Path will appear here...")
        self.templatePathLineEdit.setToolTip("Select A released .hip file to view path")
        self.templatePathLineEdit.setReadOnly(True)
        self.templateCommentTextEdit.setPlaceholderText("Add comments for the template release... \n.\n.\n.\nDeveloped by Ritwik.G")
        self.templateCommentTextEdit.setToolTip("Add comments while releasing.")
        self.templateReleaseBtn.setToolTip("Click to Release Template. Selections to Activate this Button::Show/Sequence > [Add a template Name] > Add Comment")
        self.templateCancelBtn.setToolTip("to Cancel/Close UI")
        
        # Add content to the TEMPLATE TAB layout in the correct order
        self.templateTabLayout.addWidget(self.templateTree)
        self.templateTabLayout.addWidget(self.templateNameLineEdit) 
        self.templateTabLayout.addLayout(self.pathBrowserLayout)
        self.templateTabLayout.addWidget(self.templateCommentTextEdit)
        self.templateTabLayout.addStretch()
        self.templateTabLayout.addLayout(self.templateBtnLayout)


        # --- Final Main Layout Assembly ---
        self.baseLayout.addWidget(self.authorGBox)
        self.baseLayout.addWidget(self.tabWidget)

        # --- 4. Connect Signals and Fetch Initial Data ---
        self.setup_connections()
        self.initialize_ui_data()
        self._load_shot_logs()
        self._load_template_logs()


    # ///////////////////////////////////////////////////////
    # Signal to slot connection for Dynamic UI state Changes
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\


    def setup_connections(self):
        """Connect all UI signals to their slots."""
        # Main buttons
        self.saveBtn.clicked.connect(self.release_file)
        self.houSaveAsBtn.clicked.connect(self.open_houdini_save_as)
        self.cancelBtn.clicked.connect(self.close)
        self.templateCancelBtn.clicked.connect(self.close)
        
        # Dynamic UI updates
        self.seqNameComBox.currentTextChanged.connect(self.updateShotList)
        self.commentTextEdit.textChanged.connect(self.update_button_state)
        self.releaseModeCheckBox.toggled.connect(self._update_versions_from_folder)
        self.seqNameComBox.currentTextChanged.connect(self._update_versions_from_folder)
        self.shotNameComBox.currentTextChanged.connect(self._update_versions_from_folder)
        self.prevShotBtn.clicked.connect(self._browse_prev_shot_log)
        self.nextShotBtn.clicked.connect(self._browse_next_shot_log)

        # --- Connect the template tree's itemExpanded signal ---
        self.templateTree.itemExpanded.connect(self._on_template_item_expanded)
        self.templateTree.itemClicked.connect(self._on_template_item_clicked)
        self.templateNameLineEdit.textChanged.connect(self._update_template_release_button_state)
        self.templateCommentTextEdit.textChanged.connect(self._update_template_release_button_state)
        self.templateNameLineEdit.textChanged.connect(self._on_template_name_changed)
        self.templateReleaseBtn.clicked.connect(self._release_template)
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
        # Fetch author and date
        self.artistLineEdit.setText((os.getenv('USERNAME', 'user')).replace(".", "_"))
        self.artistLineEdit.setReadOnly(True)
        self._update_clock() # Set the initial time immediately
        self.dateLineEdit.setReadOnly(True)

        # Fetch job info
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
            # --- CORRECTED SEQUENCE POPULATION ---
            self.seqNameComBox.clear()
            self.seqItems = os.listdir(seqPath)
            self.seqNameComBox.addItems(self.seqItems)
            if sequence in self.seqItems:
                self.seqNameComBox.setCurrentText(sequence)
            
            # --- CORRECTED SHOT POPULATION ---
            self.shotNameComBox.clear()
            self.shotItems = os.listdir(shotPath)
            self.shotNameComBox.addItems(self.shotItems)
            if shot in self.shotItems:
                self.shotNameComBox.setCurrentText(shot)

        except FileNotFoundError:
            print("Warning: Could not find sequence or shot directories.")

        # Set initial version number
        self._update_versions_from_folder()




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


    # /////////////////////////
    # Major Minor version fetch
    # \\\\\\\\\\\\\\\\\\\\\\\\\

    def _get_next_version(self, directory, shot_name, dept_name):
        """Scans a directory to find the next available version number."""
        highest_major, highest_minor = 0, 0
        if not os.path.exists(directory) or not all([shot_name, dept_name]):
            return (1, 1)

        version_pattern = re.compile(r'v(\d{3})\.(\d{3})')
        prefix_to_check = f"{shot_name}_{dept_name}"

        for filename in os.listdir(directory):
            if filename.startswith(prefix_to_check) and filename.endswith((".hip", ".hipnc")):
                match = version_pattern.search(filename)
                if match:
                    try:
                        major_ver, minor_ver = int(match.group(1)), int(match.group(2))
                        if major_ver > highest_major:
                            highest_major, highest_minor = major_ver, minor_ver
                        elif major_ver == highest_major and minor_ver > highest_minor:
                            highest_minor = minor_ver
                    except (ValueError, IndexError):
                        continue
        
        if highest_major > 0:
            return (highest_major, highest_minor + 1)
        else:
            return (1, 1)


    # /////////////////////////
    # major Minor version Set
    # \\\\\\\\\\\\\\\\\\\\\\\\\

    def _update_versions_from_folder(self):
        """Updates the UI spin boxes with the next version based on the selected mode."""
        job_path = os.environ.get("JOB_PATH", "")
        artist_name = (os.getenv('USERNAME', 'user')).replace(".", "_")
        shot_name = self.shotNameComBox.currentText()
        dept_name = self.deptLineEdit.text()

        is_work_mode = self.releaseModeCheckBox.isChecked()
        directory_to_check = ""

        if is_work_mode:
            directory_to_check = os.path.join(job_path, "release", "work")
        else: # User mode
            directory_to_check = os.path.join(job_path, "houdini", artist_name, "hip")
        
        if not job_path: return # Stop if JOB_PATH is not set

        next_major, next_minor = self._get_next_version(directory_to_check, shot_name, dept_name)
        self.verMajorSpinBox.setValue(next_major)
        self.verMinorSpinBox.setValue(next_minor)


    # /////////////////////////
    # Load lightingReleaseLog
    # \\\\\\\\\\\\\\\\\\\\\\\\\

    def _load_shot_logs(self):
        """Loads the lightingReleaseLog.JSON file into memory without displaying it."""
        self.shot_logs = []
        try:
            job_path = self.get_job_info().get("path")
            if not job_path: return
            
            # log_file_path = os.path.join(job_path, "houdini", "lightingReleaseLog.JSON")
            shot_root = os.path.dirname(job_path)
            log_directory = os.path.join(shot_root, "data", "lighting")
            log_file_path = os.path.join(log_directory, "lightingReleaseLog.JSON")
            if os.path.exists(log_file_path):
                with open(log_file_path, 'r', encoding='utf-8') as f:
                    self.shot_logs = json.load(f)
        except Exception as e:
            print(f"Error loading shot log: {e}")
        finally:
            # Only update the button state, don't display a log entry
            self._update_shot_browser_button_state()


    # /////////////////////////
    # Scan lightingReleaseLog
    # \\\\\\\\\\\\\\\\\\\\\\\\\

    def _browse_prev_shot_log(self):
        """Navigates to the previous entry in the shot log."""
        if not self.shot_logs: return

        # If not currently viewing, start from the LAST entry
        if self.current_shot_log_index == -1:
            self.current_shot_log_index = len(self.shot_logs) - 1
        elif self.current_shot_log_index > 0:
            self.current_shot_log_index -= 1
            
        self._display_shot_log_entry(self.current_shot_log_index)




    def _browse_next_shot_log(self):
        """Navigates to the next entry in the shot log."""
        if not self.shot_logs: return

        # If not currently viewing, start from the FIRST entry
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
            
            # Format the display text for the comment box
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



    # ////////////////////////////
    # Log Button State Dynamics
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _update_shot_browser_button_state(self):
        """
        Enables or disables the shot browser buttons based on the available index.
        """
        has_logs = bool(self.shot_logs)
        
        # If there are no logs at all, disable both and stop.
        if not has_logs:
            self.prevShotBtn.setEnabled(False)
            self.nextShotBtn.setEnabled(False)
            return

        # If we are in the initial state (before any button has been clicked),
        # keep both buttons enabled so the user can start browsing.
        if self.current_shot_log_index == -1:
            self.prevShotBtn.setEnabled(True)
            self.nextShotBtn.setEnabled(True)
        else:
            # Otherwise, we are actively browsing, so use the index-based logic.
            self.prevShotBtn.setEnabled(self.current_shot_log_index > 0)
            self.nextShotBtn.setEnabled(self.current_shot_log_index < len(self.shot_logs) - 1)



    # ////////////////////////////
    # Release File/Shot Function
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def release_file(self):
        """Gathers data from the UI, saves the Houdini scene, and writes a log entry."""
        try:
            job_path = os.environ["JOB_PATH"]
            artist_name = (os.getenv('USERNAME', 'user')).replace(".", "_")
            host_name = os.getenv('COMPUTERNAME', 'localhost')
            is_work_mode = self.releaseModeCheckBox.isChecked()
            release_mode = "RELEASE" if is_work_mode else "WIP"
            shot_name = self.shotNameComBox.currentText()
            dept_name = self.deptLineEdit.text()
            suffix = self.deptSufixLineEdit.text()
            major_ver_ui = self.verMajorSpinBox.value()
            minor_ver_ui = self.verMinorSpinBox.value()
            comment = self.commentTextEdit.toPlainText()
        except Exception as e:
            hou.ui.displayMessage(f"Error gathering UI data: {e}", severity=hou.severityType.Error)
            return

        base_name_parts = [shot_name, dept_name]
        if suffix:
            base_name_parts.append(suffix)
        base_name = "_".join(base_name_parts)

        if release_mode == 'WIP':
            user_dir = os.path.join(job_path, "houdini", artist_name, "hip")
            version_str = f"v{major_ver_ui:03d}.{minor_ver_ui:03d}"
            filename = f"{base_name}_{version_str}.hip"
            full_save_path = os.path.join(user_dir, filename).replace("\\", "/")
            
            if os.path.exists(full_save_path):
                hou.ui.displayMessage(f"File with this version already exists:\n{full_save_path}", title="Version Exists", severity=hou.severityType.Warning)
                return
            try:
                os.makedirs(user_dir, exist_ok=True)
                hou.hipFile.save(file_name=full_save_path)
                log_data = {"user": artist_name, "host": host_name, "dateTime": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "release_mode": release_mode, "released_files": [full_save_path], "comment": comment}
                self._write_log_entry(log_data)
                hou.ui.displayMessage(f"File saved to WIP directory!\n{full_save_path}", title="Save Successful")
                self.close()
            except Exception as e:
                hou.ui.displayMessage(f"Failed to save WIP file:\n{e}", severity=hou.severityType.Error)
        
        elif release_mode == 'RELEASE':
            work_dir = os.path.join(job_path, "release", "work")
            version_str_work = f"v{major_ver_ui:03d}.{minor_ver_ui:03d}"
            filename_work = f"{base_name}_{version_str_work}.hip"
            full_save_path_work = os.path.join(work_dir, filename_work).replace("\\", "/")

            if os.path.exists(full_save_path_work):
                hou.ui.displayMessage(f"RELEASE file with this version already exists:\n{full_save_path_work}", title="Version Exists", severity=hou.severityType.Warning)
                return
            
            user_dir = os.path.join(job_path, "houdini", artist_name, "hip")
            next_user_major, next_user_minor = self._get_next_version(user_dir, shot_name, dept_name)
            version_str_user = f"v{next_user_major:03d}.{next_user_minor:03d}"
            filename_user = f"{base_name}_{version_str_user}.hip"
            full_save_path_user = os.path.join(user_dir, filename_user).replace("\\", "/")

            try:
                os.makedirs(work_dir, exist_ok=True)
                hou.hipFile.save(file_name=full_save_path_work)
                os.makedirs(user_dir, exist_ok=True)
                hou.hipFile.save(file_name=full_save_path_user)
                log_data = {"user": artist_name, "host": host_name, "dateTime": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "release_mode": release_mode, "released_files": [full_save_path_work, full_save_path_user], "comment": comment}
                self._write_log_entry(log_data)
                hou.ui.displayMessage(f"Release Successful!\n\nRELEASE:\n{full_save_path_work}\n\nWIP:\n{full_save_path_user}", title="Release Successful")
                self.close()
            except Exception as e:
                hou.ui.displayMessage(f"An error occurred during save:\n{e}", severity=hou.severityType.Error)



    # ////////////////////////////
    # Save Log File as .JSON
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\


    def _write_log_entry(self, release_data):
        """Reads, updates, and writes release data to a JSON log file."""
        try:
            job_path = os.environ["JOB_PATH"]
            shot_root = os.path.dirname(job_path)
            log_directory = os.path.join(shot_root, "data", "lighting")
            log_file_path = os.path.join(log_directory, "lightingReleaseLog.JSON").replace("\\", "/")
            os.makedirs(log_directory, exist_ok=True)

            if os.path.exists(log_file_path):
                try:
                    current_perms = os.stat(log_file_path).st_mode
                    os.chmod(log_file_path, current_perms | stat.S_IWRITE)
                except Exception as e:
                    print(f"Warning: Could not make log file writable. {e}")

            existing_logs = []
            if os.path.exists(log_file_path):
                with open(log_file_path, 'r', encoding='utf-8') as f:
                    try:
                        existing_logs = json.load(f)
                        if not isinstance(existing_logs, list):
                            existing_logs = []
                    except json.JSONDecodeError:
                        existing_logs = []
            
            existing_logs.append(release_data)
            with open(log_file_path, 'w', encoding='utf-8') as f:
                json.dump(existing_logs, f, indent=4)

            try:
                current_perms = os.stat(log_file_path).st_mode
                os.chmod(log_file_path, current_perms & ~stat.S_IWRITE)
                print(f"Log entry added and file set to read-only: {log_file_path}")
            except Exception as e:
                print(f"Warning: Could not set log file to read-only. {e}")
        except Exception as e:
            print(f"Error: Could not write to log file. {e}")




    # ////////////////////////////
    # Display lightingReleaseLog
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _fetch_info_for_version(self):
        """
        Reads the JSON log to find a release based on the user's WIP version
        and displays its history in the comment box, regardless of the current UI mode.
        """
        self.commentTextEdit.clear()

        # 1. Get current UI values for the search
        shot_name = self.shotNameComBox.currentText()
        dept_name = self.deptLineEdit.text()
        major_ver = self.verMajorSpinBox.value()
        minor_ver = self.verMinorSpinBox.value()
        artist_name = (os.getenv('USERNAME', 'user')).replace(".", "_")

        if not shot_name:
            return

        known_prefix = f"{shot_name}_{dept_name}"
        known_version_str = f"v{major_ver:03d}.{minor_ver:03d}"

        # 2. Find and read the log file
        try:
            job_path = os.environ["JOB_PATH"]

            # --- MODIFIED LOGIC (Must match the writer function) ---
            shot_root = os.path.dirname(job_path)
            log_directory = os.path.join(shot_root, "data", "lighting")
            # --- END MODIFIED LOGIC ---
            
            log_file_path = os.path.join(log_directory, "lightingReleaseLog.JSON")
            
            if not os.path.exists(log_file_path):
                return
            with open(log_file_path, 'r', encoding='utf-8') as f:
                all_logs = json.load(f)
        except (KeyError, FileNotFoundError, json.JSONDecodeError):
            return


        # containing the specified user WIP file version.
        found_entry = None
        for entry in reversed(all_logs):
            for file_path in entry.get("released_files", []):
                # The primary key for our search is always the user's WIP file
                is_user_file = artist_name in file_path and "/houdini/" in file_path
                if is_user_file and known_prefix in file_path and known_version_str in file_path:
                    found_entry = entry
                    break
            if found_entry:
                break
        
        # 4. If an entry was found, format the comment string as requested
        if found_entry:
            original_comment = found_entry.get("comment", "")
            log_mode = found_entry.get("release_mode", "N/A")
            released_files = found_entry.get("released_files", [])
            version_pattern = re.compile(r'(v\d{3}\.\d{3})')
            
            wip_version = "N/A"
            release_version = "N/A"

            # Extract both WIP and Release versions from the log entry
            for file_path in released_files:
                match = version_pattern.search(file_path)
                if match:
                    if "release/work" in file_path:
                        release_version = match.group(1)
                    else: # It's the user/WIP file
                        wip_version = match.group(1)
            
            # Build the display string based on the mode found in the log
            if log_mode == 'RELEASE':
                display_text = (f'Previous Comment: "{original_comment}"\n'
                                f'WIP-({wip_version}) | Release - ({release_version})')
            else: # Default to the USER/WIP format
                display_text = (f'Previous Comment: "{original_comment}"\n'
                                f'WIP-({wip_version})')
            
            self.commentTextEdit.setText(display_text)



    # ////////////////////////////
    # Release Shot Button State
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def update_button_state(self):
        """Enables the release button only if there is a new, user-written comment."""
        comment_text = self.commentTextEdit.toPlainText().strip()
        # Check for the new history header
        is_historical_comment = comment_text.startswith("--- Log Entry")
        self.saveBtn.setEnabled(bool(comment_text) and not is_historical_comment)



    # ////////////////////////////
    # houdini save As PopUp
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def open_houdini_save_as(self):
        """Opens the native Houdini 'Save As' dialog."""
        options = {"title": "Houdini Save As...", "pattern": "*.hip*", "chooser_mode": hou.fileChooserMode.Write}
        save_path = hou.ui.selectFile(**options)
        if save_path:
            try:
                hou.hipFile.save(file_name=save_path)
                print(f"File saved successfully to: {save_path}")
            except hou.OperationFailed as e:
                print(f"Error saving file: {e}")
        else:
            print("Houdini Save As was cancelled.")


    # --------------------------------------------------------- template tab Functions -------------------------------------------------- #
    # //////////////////////////////////////////
    # For template tab arrane the Release path
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _get_template_path(self, level, template_name=None, version=None):
        """
        Constructs the file path for a given template level, optional name, and optional version.
        Returns an empty string on failure.
        """
        job_info = self.get_job_info()
        if not job_info: 
            return ""

        base_path = ""
        try:
            # Step 1: Get the new root 'publish' directory
            if level == "Show":
                show_root = "/".join(job_info["path"].split("/")[:-5])
                base_path = os.path.join(show_root, "Production/projectData/templates/lighting/Houdini_template/publish/")
            elif level == "Sequence":
                sequence_root = "/".join(job_info["path"].split("/")[:-2])
                base_path = os.path.join(sequence_root, f"{job_info['sequence']}_Seq/templates/lighting/Houdini_template/publish/")

            # Step 2: Add the template name if provided
            if template_name:
                base_path = os.path.join(base_path, template_name)
            
            # Step 3: Add the version if provided
            if version:
                base_path = os.path.join(base_path, version)

            return base_path.replace("\\", "/")
            
        except Exception as e:
            print(f"Error constructing template path: {e}")
            return ""



    # ///////////////////////////////////////
    # Populate versions for Dropdown Click
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _on_template_item_expanded(self, item):
        """
        Dynamically loads children when a tree item is expanded.
        """
        item.takeChildren()
        
        item_text = item.text(0)
        parent = item.parent()

        # Case 1: Expanding a LEVEL item ("Show" or "Sequence")
        # Parent is None. Load Template Name folders.
        if parent is None:
            base_path = self._get_template_path(level=item_text)
            if os.path.exists(base_path):
                for folder_name in sorted(os.listdir(base_path)):
                    if os.path.isdir(os.path.join(base_path, folder_name)):
                        template_name_item = QtWidgets.QTreeWidgetItem([folder_name])
                        item.addChild(template_name_item)
                        template_name_item.addChild(QtWidgets.QTreeWidgetItem()) # Add dummy for expansion

        # Case 2: Expanding a TEMPLATE NAME item
        # Parent is a Level. Load Version folders.
        elif parent.parent() is None:
            level_text = parent.text(0)
            template_name_text = item.text(0)
            template_path = self._get_template_path(level=level_text, template_name=template_name_text)
            
            if os.path.exists(template_path):
                for folder_name in sorted(os.listdir(template_path)):
                    if os.path.isdir(os.path.join(template_path, folder_name)) and folder_name.startswith('v'):
                        version_item = QtWidgets.QTreeWidgetItem([folder_name])
                        item.addChild(version_item)
                        version_item.addChild(QtWidgets.QTreeWidgetItem()) # Add dummy for expansion

        # Case 3: Expanding a VERSION item
        # Parent is a Template Name. Load hip files.
        else:
            level_text = parent.parent().text(0)
            template_name_text = parent.text(0)
            version_text = item.text(0)
            version_path = self._get_template_path(level=level_text, template_name=template_name_text, version=version_text)
            
            if os.path.exists(version_path):
                for filename in sorted(os.listdir(version_path)):
                    if filename.endswith((".hip", ".hipnc")):
                        template_item = QtWidgets.QTreeWidgetItem([filename])
                        item.addChild(template_item)




    # ////////////////////////////////
    # Released Path Print in LineEdit
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _on_template_item_clicked(self, item, column):
        """
        Updates UI state based on the item clicked in the template tree.
        """
        self.templatePathLineEdit.clear()
        parent = item.parent()
        
        # Case 1: Clicked a Level 1 item ("Show" or "Sequence")
        # Action: Enable the name field and clear it for a NEW template.
        if parent is None:
            self.templateNameLineEdit.setEnabled(True)
            self.templateNameLineEdit.clear()
            self.templateNameLineEdit.setPlaceholderText("Enter NEW Template Name Here...")

        # Case 2: Clicked a Level 2 item (A Template Name)
        # Action: Enable the name field and auto-populate it for a NEW VERSION.
        elif parent.parent() is None:
            self.templateNameLineEdit.setEnabled(True)
            self.templateNameLineEdit.setText(item.text(0)) # Auto-populate the name
        
        # Case 3: Clicked a Level 3 or 4 item ("v1" or a .hip file)
        # Action: Disable the name field.
        else:
            self.templateNameLineEdit.setEnabled(False)
            self.templateNameLineEdit.clear()
            
            # If it's a template file (Level 4), show its path
            if parent.parent().parent(): # Check for great-grandparent
                level_text = parent.parent().parent().text(0)
                template_name_text = parent.parent().text(0)
                version_text = parent.text(0)
                filename_text = item.text(0)
                
                version_path = self._get_template_path(level_text, template_name_text, version_text)
                if version_path and os.path.exists(version_path):
                    full_path = os.path.join(version_path, filename_text).replace("\\", "/")
                    self.templatePathLineEdit.setText(full_path)



    # ////////////////////////////////
    # Template Release btn State
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\


    def _update_template_release_button_state(self):
        """
        Enables the 'Release Template' button only if both the name
        and comment fields have text.
        """
        name_ok = bool(self.templateNameLineEdit.text().strip())
        comment_ok = bool(self.templateCommentTextEdit.toPlainText().strip())
        self.templateReleaseBtn.setEnabled(name_ok and comment_ok)




    # ////////////////////////////////
    # Release Template Function
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    # Function to perform the template release ---
    def _release_template(self):
        """
        Saves the current scene as a new template.
        - If "Show" or "Sequence" is selected, it creates a new prefixed template.
        - If an existing template is selected, it creates a new version.
        """
        # 1. Gather data from UI
        selected_item = self.templateTree.currentItem()
        user_entered_name = self.templateNameLineEdit.text().strip()
        comment = self.templateCommentTextEdit.toPlainText().strip()
        artist_name = (os.getenv('USERNAME', 'user')).replace(".", "_")
        host_name = os.getenv('COMPUTERNAME', 'localhost')
        
        # Get prefix info from the Shot tab widgets
        show_name = self.jobComBox.currentText()
        department_name = self.deptLineEdit.text()

        if not user_entered_name:
            hou.ui.displayMessage("Template Name field cannot be empty.", severity=hou.severityType.Warning)
            return

        # 2. Determine Level and Final Template Name based on selection
        level = ""
        final_template_name = ""
        
        if selected_item.parent() is None:
            # Case 1: NEW TEMPLATE (clicked "Show" or "Sequence")
            # Apply the prefix to the user-entered name.
            level = selected_item.text(0)
            final_template_name = f"{show_name}_{department_name}_{user_entered_name}"

        elif selected_item.parent().parent() is None:
            # Case 2: NEW VERSION (clicked an existing template name)
            # The name is already populated and correct.
            level = selected_item.parent().text(0)
            final_template_name = user_entered_name # This name already has the prefix
        else:
            hou.ui.displayMessage("Please select a 'Show', 'Sequence', or Template Name item to release.", severity=hou.severityType.Warning)
            return

        # 3. Determine base path (using the new final_template_name)
        template_name_path = self._get_template_path(level=level, template_name=final_template_name)
        if not template_name_path:
            hou.ui.displayMessage(f"Could not construct a valid template path for '{level}'.", severity=hou.severityType.Error)
            return
        
        # 4. Create the Template Name directory if it doesn't exist
        try:
            os.makedirs(template_name_path, exist_ok=True)
        except OSError as e:
            hou.ui.displayMessage(f"Could not create template directory:\n{template_name_path}\n\nError: {e}", severity=hou.severityType.Error)
            return

        # 5. Find the next available version number *inside* this template's folder
        highest_version = 0
        for folder_name in os.listdir(template_name_path):
            if os.path.isdir(os.path.join(template_name_path, folder_name)) and folder_name.startswith('v'):
                try:
                    version_num = int(folder_name[1:])
                    if version_num > highest_version: highest_version = version_num
                except ValueError:
                    continue
        new_version_folder = f"v{highest_version + 1}"

        # 6. Construct the final save path
        new_folder_path = os.path.join(template_name_path, new_version_folder)
        final_filename = f"{final_template_name}.hip" # Filename matches template name
        full_save_path = os.path.join(new_folder_path, final_filename).replace("\\", "/")

        # 7. Save the file and log the release
        try:
            os.makedirs(new_folder_path, exist_ok=True)
            hou.hipFile.save(file_name=full_save_path)
            
            log_data = {
                "user": artist_name, "host": host_name,
                "dateTime": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "level": level, "released_file": full_save_path, "comment": comment
            }
            # Log file is always stored in the base "Show" template directory
            template_log_path = os.path.join(self._get_template_path(level="Show"), "templateReleaseLog.JSON").replace("\\", "/")
            self._write_template_log_entry(log_data)
            
            hou.ui.displayMessage(f"Template released successfully!\n{full_save_path}", title="Template Release Successful")
            self.close()
        except Exception as e:
            hou.ui.displayMessage(f"An error occurred during template release:\n{e}", severity=ho.severityType.Error)




    # ////////////////////////////////
    # Write Template Log as .JSON
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _write_template_log_entry(self, release_data):
        """
        Handles reading, updating, and writing to the templateReleaseLog.JSON file.
        This is separate from the shot logger.
        """
        try:
            # Determine the log file path (always in the base "Show" template directory)
            log_directory = self._get_template_path(level="Show")
            if not log_directory:
                print("Error: Could not determine template log directory.")
                return
            
            log_file_path = os.path.join(log_directory, "templateReleaseLog.JSON").replace("\\", "/")
            os.makedirs(log_directory, exist_ok=True)

            # Temporarily make the file writable if it exists
            if os.path.exists(log_file_path):
                try:
                    current_perms = os.stat(log_file_path).st_mode
                    os.chmod(log_file_path, current_perms | stat.S_IWRITE)
                except Exception as e:
                    print(f"Warning: Could not make template log file writable. {e}")

            # Read existing data, append new entry, and write back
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

            # Make the file read-only again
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
            log_directory = self._get_template_path(level="Show")
            if not log_directory: return
            
            log_file_path = os.path.join(log_directory, "templateReleaseLog.JSON")
            if os.path.exists(log_file_path):
                with open(log_file_path, 'r', encoding='utf-8') as f:
                    self.template_logs = json.load(f)
                print(f"Loaded {len(self.template_logs)} template log entries.")
        except Exception as e:
            print(f"Error loading template log: {e}")
        finally:
            # Update button state based on whether logs were found
            self._update_template_browser_button_state()




    # ////////////////////////////////
    # Log view Reset on Typing a Name
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _on_template_name_changed(self, text):
        """When user types a new template name, clear history view and disable browser."""
        if text:
            # User is creating a new template, so clear history and disable browsing
            self.current_log_index = -1
            self.templateCommentTextEdit.clear()
            self.templateCommentTextEdit.setPlaceholderText("Add comments for the new template release...")
            self.templatePathLineEdit.clear()
            self.prevTemplateBtn.setEnabled(False)
            self.nextTemplateBtn.setEnabled(False)
        else:
            # User cleared the name field, so re-enable browsing
            self._update_template_browser_button_state()



    # ////////////////////////////////
    # Scan Template Logs
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _browse_prev_template_log(self):
        """Navigates to the previous entry in the log."""
        if not self.template_logs: return
        
        # If not currently viewing, start from the last entry
        if self.current_log_index == -1:
            self.current_log_index = len(self.template_logs) - 1
        elif self.current_log_index > 0:
            self.current_log_index -= 1
            
        self._display_template_log_entry(self.current_log_index)




    def _browse_next_template_log(self):
        """Navigates to the next entry in the log."""
        if not self.template_logs: return

        # If not currently viewing, start from the first entry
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
            
            # --- MODIFIED: New text format for the comment box ---
            display_text = (
                f"--- Log Entry {index + 1} of {len(self.template_logs)} ---\n"
                f"Date: {log_entry.get('dateTime', 'N/A')}\n"
                f"User: {log_entry.get('user', 'N/A')}\n"
                f"Level: {log_entry.get('level', 'N/A')}\n"
                f"File: {log_entry.get('released_file', '')}\n\n"
                f"Comment:\n{log_entry.get('comment', '')}"
            )
            
            self.templateCommentTextEdit.setText(display_text)
            self.templatePathLineEdit.clear() # Path is now shown in the comment box
            self._update_template_browser_button_state()


    # ////////////////////////////////
    # LogView button State Update
    # \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\

    def _update_template_browser_button_state(self):
        """
        Enables or disables the template browser buttons based on the available index.
        """
        has_logs = bool(self.template_logs)
        
        # If there are no logs at all, disable both and stop.
        if not has_logs:
            self.prevTemplateBtn.setEnabled(False)
            self.nextTemplateBtn.setEnabled(False)
            return

        # If we are in the initial state (before any button has been clicked),
        # keep both buttons enabled so the user can start browsing.
        if self.current_log_index == -1:
            self.prevTemplateBtn.setEnabled(True)
            self.nextTemplateBtn.setEnabled(True)
        else:
            # Otherwise, we are actively browsing, so use the index-based logic.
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
    background-color: #303030;           /* Base row color */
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