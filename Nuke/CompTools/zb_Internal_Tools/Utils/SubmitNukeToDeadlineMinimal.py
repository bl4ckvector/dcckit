# -- coding: utf-8 --
"""
Minimal UI version of SubmitNukeToDeadline.py
Only essential knobs are shown to users; most settings are hardcoded.
Separate menu entry in Nuke.
"""

# vibecoded by Prasannakumar T Bhat, for zebuFX


from __future__ import print_function
import json
import os
import re
import subprocess
import sys
import threading
import traceback

try:
    import ConfigParser as configparser  # Python 2
except ImportError:
    import configparser  # type: ignore  # Python 3

import nuke
import nukescripts
import shutil
import tempfile
import re
import goofy_Words

try:
    from Utils import zbScriptBackup
except ImportError:
    try:
        import zbScriptBackup
    except ImportError:
        import sys
        utils_dir = os.path.dirname(os.path.abspath(__file__))
        if utils_dir not in sys.path:
            sys.path.append(utils_dir)
        import zbScriptBackup

# PySide6/PySide2 compatibility
try:
    from PySide6 import QtCore, QtGui, QtWidgets
except ImportError:
    try:
        from PySide2 import QtCore, QtGui, QtWidgets
    except ImportError:
        try:
            from PySide import QtCore, QtGui, QtWidgets
        except ImportError:
            nuke.message("PySide is required for this tool.")
            raise

def get_current_nuke_path():
    """Dynamically determine the executable path of the active Nuke session."""
    try:
        path = nuke.env.get("ExecutablePath") or sys.executable
        if path:
            return os.path.normpath(path)
    except Exception:
        pass
    return os.path.normpath(sys.executable)


def get_current_nuke_version():
    """Dynamically determine the Major.Minor version string of the active Nuke session (e.g. '16.0')."""
    try:
        return "{}.{}".format(nuke.NUKE_VERSION_MAJOR, nuke.NUKE_VERSION_MINOR)
    except Exception:
        try:
            return str(nuke.NUKE_VERSION_MAJOR)
        except Exception:
            return "16.0"


# ============================================================================
# HARDCODED DEFAULTS - Modify these to match your studio's pipeline
# ============================================================================
PRIORITY_OPTIONS = [40, 45, 50]
CONCURRENT_TASKS_OPTIONS = [1, 2, 3, 4, 5]

HARDCODED_SETTINGS = {
    # Job Description
    "job_name": None,  # None = auto from script name
    "comment": "abracadabra",  # Default if goofy_Words fails
    "department": os.getenv('DEPARTMENT', 'comp'),

    # Job Scheduling
    "pool": "zcomp",
    "secondary_pool": "",
    "group": "",
    "priority": 40,
    "task_timeout": 0,
    "auto_task_timeout": True,
    "concurrent_tasks": 2,
    "machine_limit": 0,
    "limit_groups": "",
    "dependencies": "",
    "on_complete": "Nothing",
    "submit_suspended": False,

    # Nuke Options
    "chunk_size": 1,
    "use_nuke_x": True,  # Auto-enabled if NukeX is running
    "batch_mode": True,
    "threads": 0,
    "choose_gpu": 1,
    "use_specific_gpu": False,
    "use_gpu": True,
    "render_mode": "Use Scene Settings",
    "memory_usage": 0,
    "enforce_render_order": False,
    "stack_size": 0,
    "continue_on_error": False,
    "submit_scene": False,
    "performance_profiler": False,
    "reload_plugin": False,
    "performance_profiler_path": "",

    # Submission Mode
    "separate_jobs": True,
    "use_node_range": False,
    "separate_job_dependencies": False,
    "separate_tasks": True,
    "selected_only": True,
    "read_file_only": False,
    "precomp_first": False,
    "precomp_only": False,
    "smart_vector_only": False,
    "eddy_cache_only": False,

    # Extra Info (for pipeline tools)
    "extra_info": [""] * 10,
}

# Global variables
submissionInfo = {}
dlRenderModes = ["Use Scene Settings", "Render Full Resolution", "Render using Proxies"]

# When True, BackdropNode and StickyNote nodes are included in the minimal
# script backup alongside the render dependency tree.
MINIMAL_BACKUP_INCLUDE_ANNOTATIONS = True


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================
def GetDeadlineCommand():
    # type: () -> str
    deadlineBin = ""
    try:
        deadlineBin = os.environ['DEADLINE_PATH']
    except KeyError:
        pass

    # On OSX, look for DEADLINE_PATH file
    if deadlineBin == "" and os.path.exists("/Users/Shared/Thinkbox/DEADLINE_PATH"):
        with open("/Users/Shared/Thinkbox/DEADLINE_PATH") as f:
            deadlineBin = f.read().strip()

    if deadlineBin == "":
        nuke.message("DEADLINE_PATH environment variable is not set. Please configure Deadline first.")
        raise EnvironmentError("DEADLINE_PATH not set")

    deadlineCommand = os.path.join(deadlineBin, "deadlinecommand")
    return deadlineCommand


def CallDeadlineCommand(arguments, hideWindow=True):
    # type: (list, bool) -> str
    deadlineCommand = GetDeadlineCommand()

    startupinfo = None
    if hideWindow and os.name == 'nt':
        if hasattr(subprocess, '_subprocess') and hasattr(subprocess._subprocess, 'STARTF_USESHOWWINDOW'):
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess._subprocess.STARTF_USESHOWWINDOW
        elif hasattr(subprocess, 'STARTF_USESHOWWINDOW'):
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    environment = {key: str(val) for key, val in os.environ.items()}

    # environment = {}
    # for key in os.environ.keys():
    #     environment[key] = str(os.environ[key])

    if os.name == 'nt':
        deadlineCommandDir = os.path.dirname(deadlineCommand)
        if not deadlineCommandDir == "":
            environment['PATH'] = deadlineCommandDir + os.pathsep + os.environ['PATH']

    arguments.insert(0, deadlineCommand)
    output = ""

    proc = subprocess.Popen(arguments, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, startupinfo=startupinfo, env=environment)
    output, errors = proc.communicate()

    if sys.version_info[0] > 2 and type(output) is bytes:
        output = output.decode()

    return output


def RecursiveFindNodes(nodeClasses, rootNode):
    # type: (list, any) -> list
    foundNodes = []
    allNodes = rootNode.nodes()
    for node in allNodes:
        if node.Class() in nodeClasses:
            foundNodes.append(node)
        elif node.Class() == "Group":
            foundNodes.extend(RecursiveFindNodes(nodeClasses, node))
    return foundNodes


def IsNodeReadingOrDisabled(node):
    # type: (any) -> bool
    if node.knob('disable') and node.knob('disable').value():
        return True
    if node.knob('reading') and node.knob('reading').value():
        return True
    return False


def IsPathLocal(path):
    # type: (str) -> bool
    lowerPath = path.lower()
    return lowerPath.startswith("c:") or lowerPath.startswith("d:") or lowerPath.startswith("e:")


def HasExtension(path):
    # type: (str) -> bool
    filename = os.path.basename(path)
    return filename.rfind(".") > -1


def IsMovie(path):
    # type: (str) -> bool
    lowerPath = path.lower()
    return lowerPath.endswith(".mov")


def IsPadded(path):
    # type: (str) -> bool
    paddingRe = re.compile(r"(#+)|%(\d*)d", re.IGNORECASE)
    return paddingRe.search(path) is not None


def get_filename(node):
    # type: (any) -> str
    try:
        return nuke.filename(node) or ""
    except:
        return ""


def get_job_name(node=None):
    # type: (any) -> str
    """Derive job name from write node output filename without padding and extension."""
    if node is None:
        writeNodes = RecursiveFindNodes(["Write", "DeepWrite", "WriteGeo"], nuke.Root())
        selectedWrites = [n for n in writeNodes if n['selected'].value() and not n['disable'].value()]
        if not selectedWrites:
            return "Untitled"
        node = selectedWrites[0]

    filepath = nuke.filename(node) or node.knob('file').value() or ""
    if not filepath:
        return "Untitled"

    filename = os.path.basename(filepath)

    # Remove extension
    name, _ = os.path.splitext(filename)

    # Remove padding patterns (e.g., filename_001 -> filename, filename_#### -> filename)
    padding_re = re.compile(r"[_\.](#+|%0*\d+d)$", re.IGNORECASE)
    name = padding_re.sub("", name)

    return name if name else "Untitled"


def _get_node_dependencies(write_node):
    return zbScriptBackup.get_node_dependencies(write_node)


def _get_annotation_nodes(dependency_nodes):
    return zbScriptBackup.get_annotation_nodes(dependency_nodes)


def _create_full_script_backup(write_node):
    return zbScriptBackup.create_full_script_backup(node=write_node)


def _create_minimal_script_backup(write_node):
    return zbScriptBackup.create_minimal_script_backup(node=write_node)

def remove_tab_completely(tab_name):
    root = nuke.root()
    knobs = list(root.allKnobs())

    inside = False
    to_delete = []

    for k in knobs:
        if isinstance(k, nuke.Tab_Knob):
            if k.label() == tab_name or k.name() == tab_name:
                inside = True
                to_delete.append(k)
                continue
            elif inside:
                # hit next tab → stop collecting
                break

        elif inside:
            to_delete.append(k)

    #  IMPORTANT: delete in reverse order
    for k in reversed(to_delete):
        try:
            root.removeKnob(k)
        except:
            pass

def _write_minimal_script(filepath, dependencies, write_node):
    return zbScriptBackup.write_minimal_script(filepath, dependencies, write_node)


# ============================================================================
# PYSIDE DIALOG CLASS
# ============================================================================
class MinimalDeadlineDialog(QtWidgets.QDialog):
    def __init__(self, maximumPriority, pools, groups, parent=None):
        super(MinimalDeadlineDialog, self).__init__(parent)
        
        self.setWindowTitle("Submit To Deadline (Minimal)")
        self.setMinimumSize(500, 350)
        self.setModal(True)
        
        # Store selected write node
        writeNodes = RecursiveFindNodes(["Write", "DeepWrite", "WriteGeo"], nuke.Root())
        self.selectedWrite = [n for n in writeNodes if n['selected'].value() and not n['disable'].value()][0] if [n for n in writeNodes if n['selected'].value() and not n['disable'].value()] else None
        
        # Layout
        mainLayout = QtWidgets.QVBoxLayout(self)
        mainLayout.setSpacing(10)
        
        # Form layout for knobs
        formLayout = QtWidgets.QFormLayout()
        formLayout.setSpacing(8)
        
        # Job Name
        job_name = HARDCODED_SETTINGS.get("job_name") or get_job_name()
        self.jobNameEdit = QtWidgets.QLineEdit(job_name)
        self.jobNameEdit.setToolTip("Name of the job in Deadline")
        formLayout.addRow("Job Name:", self.jobNameEdit)
        
        # Comment
        goofy_comment = goofy_Words.get_goofy_word()
        if "Missing goofy_words.txt" in goofy_comment or "Error reading" in goofy_comment:
             goofy_comment = HARDCODED_SETTINGS["comment"]
             
        self.commentEdit = QtWidgets.QLineEdit(goofy_comment)
        self.commentEdit.setToolTip("Optional description of the job")
        formLayout.addRow("Comment:", self.commentEdit)
        
        # Frame Range
        startFrame = nuke.Root().firstFrame()
        endFrame = nuke.Root().lastFrame()
        if startFrame is None:
            startFrame = 1
        if endFrame is None:
            endFrame = 100
        if startFrame == endFrame:
            frame_range = str(int(startFrame))
        else:
            frame_range = str(int(startFrame)) + "-" + str(int(endFrame))
        
        self.original_frame_range = frame_range
        self.frameListEdit = QtWidgets.QLineEdit(frame_range)
        self.frameListEdit.setToolTip("Frame range to render (e.g., 1-100 or 1,5,10-20)")
        self.frameListEdit.textChanged.connect(self.onFrameListChanged)
        
        self.missingFramesCheck = QtWidgets.QCheckBox("Missing frames only")
        self.missingFramesCheck.setToolTip("Scan output folder and only render missing frames")
        self.missingFramesCheck.toggled.connect(self.onMissingFramesToggled)
        
        frameLayout = QtWidgets.QHBoxLayout()
        frameLayout.addWidget(self.frameListEdit)
        frameLayout.addWidget(self.missingFramesCheck)
        
        formLayout.addRow("Frame List:", frameLayout)
        
        # Chunks
        self.chunksGroup = QtWidgets.QButtonGroup(self)
        self.chunksLayout = QtWidgets.QHBoxLayout()
        for ctask in CONCURRENT_TASKS_OPTIONS:
            btn = QtWidgets.QRadioButton(str(ctask))
            if ctask == HARDCODED_SETTINGS.get("chunk_size", 2):
                btn.setChecked(True)
            self.chunksGroup.addButton(btn, ctask)
            self.chunksLayout.addWidget(btn)
        self.chunksLayout.addStretch()
        formLayout.addRow("Chunks:", self.chunksLayout)
        
        # Priority
        self.priorityGroup = QtWidgets.QButtonGroup(self)
        self.priorityLayout = QtWidgets.QHBoxLayout()
        for prio in PRIORITY_OPTIONS:
            btn = QtWidgets.QRadioButton(str(prio))
            if prio == HARDCODED_SETTINGS.get("priority", 50):
                btn.setChecked(True)
            self.priorityGroup.addButton(btn, prio)
            self.priorityLayout.addWidget(btn)
        self.priorityLayout.addStretch()
        formLayout.addRow("Priority:", self.priorityLayout)
        
        # Use GPU and offline_comp
        self.gpuLayout = QtWidgets.QHBoxLayout()
        
        self.useGpuCheck = QtWidgets.QCheckBox("Use GPU")
        self.useGpuCheck.setChecked(HARDCODED_SETTINGS["use_gpu"])
        self.useGpuCheck.setToolTip("Use GPU for rendering")
        self.gpuLayout.addWidget(self.useGpuCheck)
        
        self.offlineCompCheck = QtWidgets.QCheckBox("Offline Machines_only")
        #self.offlineCompCheck.setChecked(False)
        self.offlineCompCheck.setToolTip("Submit to offline_comp group")
        self.gpuLayout.addWidget(self.offlineCompCheck)
        
        self.gpuLayout.addStretch()
        formLayout.addRow("", self.gpuLayout)
        
        # Minimal backup checkbox
        self.minimalBackupCheck = QtWidgets.QCheckBox("Minimal backup (dependencies only)")
        self.minimalBackupCheck.setChecked(True)
        self.minimalBackupCheck.setToolTip("When enabled, creates a backup with only nodes connected to selected Write node")
        formLayout.addRow("", self.minimalBackupCheck)
        
        # Department (display only)
        departmentValue = os.environ.get("DEPARTMENT", HARDCODED_SETTINGS["department"])
        self.departmentLabel = QtWidgets.QLabel(departmentValue)
        self.departmentLabel.setStyleSheet("color: #888;")
        formLayout.addRow("Department:", self.departmentLabel)
        
        mainLayout.addLayout(formLayout)
        
        # Progress bar (hidden initially)
        self.progressBar = QtWidgets.QProgressBar()
        self.progressBar.setVisible(False)
        self.progressBar.setRange(0, 100)
        mainLayout.addWidget(self.progressBar)
        
        # Status label
        self.statusLabel = QtWidgets.QLabel("")
        self.statusLabel.setVisible(False)
        self.statusLabel.setStyleSheet("color: #aaa; font-size: 11px;")
        mainLayout.addWidget(self.statusLabel)
        
        # Spacer
        mainLayout.addStretch()
        
        # Warning label
        self.warningLabel = QtWidgets.QLabel("")
        self.warningLabel.setStyleSheet("color: #FF9800; font-weight: bold;")
        self.warningLabel.setVisible(False)
        self.warningLabel.setAlignment(QtCore.Qt.AlignCenter)
        mainLayout.addWidget(self.warningLabel)
        
        # Submit button
        self.submitButton = QtWidgets.QPushButton("Submit to Deadline")
        self.submitButton.setMinimumHeight(35)
        self.submitButton.setDefault(True)
        self.submitButton.setAutoDefault(True)
        self.submitButton.clicked.connect(self.onSubmitClicked)
        mainLayout.addWidget(self.submitButton)
        
        self._result = False
        
        # Focus comment field on launch
        self.commentEdit.setFocus()
        
        # Initial scan
        self.scan_frames()
    
    def onMissingFramesToggled(self, checked):
        if not checked:
            self.frameListEdit.blockSignals(True)
            self.frameListEdit.setText(self.original_frame_range)
            self.frameListEdit.blockSignals(False)
        self.scan_frames()

    def onFrameListChanged(self, text):
        self.submitButton.setEnabled(bool(text.strip()))
        if not self.missingFramesCheck.isChecked():
            self.original_frame_range = text
            self.scan_frames()

    def _compress_frames(self, frames):
        if not frames:
            return ""
        frames = sorted(list(set(frames)))
        ranges = []
        start = frames[0]
        end = frames[0]
        for f in frames[1:]:
            if f == end + 1:
                end = f
            else:
                if start == end:
                    ranges.append(str(start))
                else:
                    ranges.append("{}-{}".format(start, end))
                start = f
                end = f
        if start == end:
            ranges.append(str(start))
        else:
            ranges.append("{}-{}".format(start, end))
        return ",".join(ranges)

    def scan_frames(self):
        self.submitButton.setEnabled(bool(self.frameListEdit.text().strip()))
        
        if not self.selectedWrite:
            self.warningLabel.setVisible(False)
            return
            
        output_filepath = get_filename(self.selectedWrite)
        if not output_filepath:
            self.warningLabel.setVisible(False)
            return
            
        out_dir = os.path.dirname(output_filepath)
        out_file = os.path.basename(output_filepath)
        
        if not os.path.exists(out_dir):
            self.warningLabel.setVisible(False)
            return
            
        padding_match = re.search(r"(%0(\d+)d|%d|#+)", out_file)
        if not padding_match:
            self.warningLabel.setVisible(False)
            return
            
        pad_str = padding_match.group(1)
        
        if self.missingFramesCheck.isChecked():
            try:
                frame_ranges = nuke.FrameRanges(self.original_frame_range)
            except Exception:
                return
                
            missing_frames = []
            
            for frame in frame_ranges.toFrameList():
                if pad_str.startswith('%0'):
                    pad_len = int(padding_match.group(2))
                    frame_str = str(frame).zfill(pad_len)
                elif pad_str == '%d':
                    frame_str = str(frame)
                elif pad_str.startswith('#'):
                    pad_len = len(pad_str)
                    frame_str = str(frame).zfill(pad_len)
                else:
                    frame_str = str(frame)
                    
                test_file = out_file.replace(pad_str, frame_str)
                test_path = os.path.join(out_dir, test_file)
                
                if not os.path.exists(test_path):
                    missing_frames.append(frame)
                    
            if missing_frames:
                missing_str = self._compress_frames(missing_frames)
                self.frameListEdit.blockSignals(True)
                self.frameListEdit.setText(missing_str)
                self.frameListEdit.blockSignals(False)
                self.warningLabel.setText("rendering missing frames only")
                self.warningLabel.setStyleSheet("color: #4CAF50; font-weight: bold;")
                self.warningLabel.setVisible(True)
                self.submitButton.setEnabled(True)
            else:
                self.frameListEdit.blockSignals(True)
                self.frameListEdit.setText("")
                self.frameListEdit.blockSignals(False)
                self.warningLabel.setText("No missing frames found, Nothing to render")
                self.warningLabel.setStyleSheet("color: #4CAF50; font-weight: bold;")
                self.warningLabel.setVisible(True)
                self.submitButton.setEnabled(False)
        else:
            try:
                current_ranges = nuke.FrameRanges(self.frameListEdit.text().strip())
                current_existing = False
                for frame in current_ranges.toFrameList():
                    if pad_str.startswith('%0'):
                        pad_len = int(padding_match.group(2))
                        frame_str = str(frame).zfill(pad_len)
                    elif pad_str == '%d':
                        frame_str = str(frame)
                    elif pad_str.startswith('#'):
                        pad_len = len(pad_str)
                        frame_str = str(frame).zfill(pad_len)
                    else:
                        frame_str = str(frame)
                        
                    test_file = out_file.replace(pad_str, frame_str)
                    test_path = os.path.join(out_dir, test_file)
                    if os.path.exists(test_path):
                        current_existing = True
                        break
                        
                if current_existing:
                    self.warningLabel.setText("OVERWRITING existing frames")
                    self.warningLabel.setStyleSheet("color: #FF9800; font-weight: bold;")
                    self.warningLabel.setVisible(True)
                else:
                    self.warningLabel.setVisible(False)
            except Exception:
                self.warningLabel.setVisible(False)
                
    def onSubmitClicked(self):
        self._result = True
        self.submitButton.setEnabled(False)
        self.progressBar.setVisible(True)
        self.progressBar.setValue(0)
        self.statusLabel.setVisible(True)
        self.statusLabel.setText("Submitting to deadline...")
        
        # Collect values
        job_name = self.jobNameEdit.text() or get_job_name(self.selectedWrite)
        comment = self.commentEdit.text()
        frame_list = self.frameListEdit.text().strip()
        department = self.departmentLabel.text()
        
        chunk_size = self.chunksGroup.checkedId()
        if chunk_size == -1:
            chunk_size = HARDCODED_SETTINGS.get("chunk_size", 2)
            
        concurrent_tasks = HARDCODED_SETTINGS.get("concurrent_tasks", 2)
            
        use_gpu = self.useGpuCheck.isChecked()
        is_offline_comp = self.offlineCompCheck.isChecked()
        minimal_backup = self.minimalBackupCheck.isChecked()
        
        priority = self.priorityGroup.checkedId()
        if priority == -1:
            priority = HARDCODED_SETTINGS.get("priority", 50)
        
        user_name = os.environ.get("USERNAME", "unknown")
        out_dir = ""
        out_file = ""
        
        if self.selectedWrite:
            output_filepath = get_filename(self.selectedWrite)
            if output_filepath:
                out_dir = os.path.dirname(output_filepath).replace("/", "\\")
                out_file = os.path.basename(output_filepath)
                
                # Convert Nuke padding %04d to #### for Deadline
                padding_match = re.search(r"%0(\d+)d", out_file)
                if padding_match:
                    pad_len = int(padding_match.group(1))
                    out_file = out_file.replace(padding_match.group(0), "#" * pad_len)
                elif "%d" in out_file:
                    out_file = out_file.replace("%d", "#")
        
        # Create script backup on main thread (before background thread)
        self.progressBar.setVisible(True)
        self.progressBar.setValue(10)
        self.statusLabel.setVisible(True)
        self.statusLabel.setText("Creating script backups...")
        QtWidgets.QApplication.processEvents()
        
        # Always take both minimal and full backups
        minimal_path, full_path = zbScriptBackup.create_script_backups(node=self.selectedWrite)
        
        # Deadline submission will use checkbox to decide which one to use
        scene_file = minimal_path if (minimal_backup and minimal_path) else full_path
        
        if not scene_file:
            # Fallback to original script path
            orig_script = nuke.scriptName()
            if not orig_script:
                nuke.message("Failed to create script backup, and the original script is not saved.\n\nPlease save your script and try again.")
                self.progressBar.setVisible(False)
                self.statusLabel.setVisible(False)
                self.submitButton.setEnabled(True)
                return

            if nuke.ask("Failed to create script backup.\n\nDo you want to proceed by submitting the original script instead?\n(Path: {})".format(orig_script)):
                scene_file = orig_script
            else:
                self.progressBar.setVisible(False)
                self.statusLabel.setVisible(False)
                self.submitButton.setEnabled(True)
                return
        
        # Build job info file
        deadlineHome = submissionInfo["UserHomeDir"].strip()
        deadlineTemp = os.path.join(deadlineHome, "temp")
        
        if not os.path.exists(deadlineTemp):
            os.makedirs(deadlineTemp)
        
        # Create job info file
        jobInfoPath = os.path.join(deadlineTemp, "nuke_job_info.job")
        pluginInfoPath = os.path.join(deadlineTemp, "nuke_plugin_info.job")
        
        def update_progress(value, message):
            QtCore.QMetaObject.invokeMethod(
                self,
                "updateProgressSlot",
                QtCore.Qt.QueuedConnection,
                QtCore.Q_ARG(int, value),
                QtCore.Q_ARG(str, message)
            )
        
        def submit_job():
            try:
                update_progress(0, "Creating Job Info File")
                
                # Write job info
                with open(jobInfoPath, 'w') as f:
                    f.write("Plugin=Nuke\n")
                    f.write("Name=%s\n" % job_name)
                    f.write("Comment=%s\n" % comment)
                    f.write("Pool=%s\n" % HARDCODED_SETTINGS["pool"])
                    f.write("SecondaryPool=%s\n" % HARDCODED_SETTINGS["secondary_pool"])
                    target_group = "offline_comp" if is_offline_comp else HARDCODED_SETTINGS["group"]
                    f.write("Group=%s\n" % target_group)
                    f.write("Priority=%d\n" % priority)
                    f.write("Frames=%s\n" % frame_list)
                    f.write("ChunkSize=%d\n" % chunk_size)
                    f.write("BatchName=%s\n" % get_job_name(self.selectedWrite))
                    f.write("ConcurrentTasks=%d\n" % concurrent_tasks)
                    f.write("MachineLimit=%d\n" % HARDCODED_SETTINGS["machine_limit"])
                    f.write("OnJobComplete=%s\n" % HARDCODED_SETTINGS["on_complete"])
                    f.write("InitialStatus=%s\n" % ("Suspended" if HARDCODED_SETTINGS["submit_suspended"] else "Active"))
                    f.write("Department=%s\n" % department)
                    f.write("LimitGroups=%s\n" % HARDCODED_SETTINGS["limit_groups"])
                    f.write("JobDependencies=%s\n" % HARDCODED_SETTINGS["dependencies"])
                    
                    # Extra Info fields
                    for i, extra in enumerate(HARDCODED_SETTINGS["extra_info"]):
                        if extra:
                            f.write("ExtraInfo%d=%s\n" % (i, extra))
                    
                    f.write("EnvironmentKeyValue0=NUKE_PATH=Q:\\METAL\\tools\\PIPELINETOOLS\\Nuke\\CommonTools;Q:\\METAL\\tools\\PIPELINETOOLS\\Nuke\\CompTools\n")
                    f.write("UserName=%s\n" % user_name)
                    if out_dir:
                        f.write("OutputDirectory0=%s\n" % out_dir)
                    if out_file:
                        f.write("OutputFilename0=%s\n" % out_file)
                
                update_progress(30, "Creating Job Info Files")
                
                # Write plugin info
                with open(pluginInfoPath, 'w') as f:
                    f.write("SceneFile=%s\n" % scene_file)
                    if self.selectedWrite:
                        f.write("WriteNode=%s\n" % self.selectedWrite.name())
                    f.write("Version=%s\n" % get_current_nuke_version())
                    f.write("NukePath=%s\n" % get_current_nuke_path())
                    f.write("Threads=%d\n" % HARDCODED_SETTINGS["threads"])
                    f.write("BatchMode=%s\n" % ("1" if HARDCODED_SETTINGS["batch_mode"] else "0"))
                    f.write("UseGpu=%s\n" % ("1" if use_gpu else "0"))
                    f.write("UseSpecificGpu=%s\n" % ("1" if HARDCODED_SETTINGS["use_specific_gpu"] else "0"))
                    f.write("ChooseGpu=%d\n" % HARDCODED_SETTINGS["choose_gpu"])
                    f.write("ContinueOnError=%s\n" % ("1" if HARDCODED_SETTINGS["continue_on_error"] else "0"))
                    f.write("MemoryUsage=%d\n" % HARDCODED_SETTINGS["memory_usage"])
                    f.write("StackSize=%d\n" % HARDCODED_SETTINGS["stack_size"])
                    f.write("EnforceRenderOrder=%s\n" % ("1" if HARDCODED_SETTINGS["enforce_render_order"] else "0"))
                    f.write("RenderMode=%s\n" % HARDCODED_SETTINGS["render_mode"])
                    f.write("PerformanceProfiler=%s\n" % ("1" if HARDCODED_SETTINGS["performance_profiler"] else "0"))
                    f.write("PerformanceProfilerDir=%s\n" % HARDCODED_SETTINGS["performance_profiler_path"])
                    f.write("ReloadPlugin=%s\n" % ("1" if HARDCODED_SETTINGS["reload_plugin"] else "0"))
                    f.write("SelectedOnly=%s\n" % ("1" if HARDCODED_SETTINGS["selected_only"] else "0"))
                    f.write("SeparateJobs=%s\n" % ("1" if HARDCODED_SETTINGS["separate_jobs"] else "0"))
                    f.write("UseNodeRange=%s\n" % ("1" if HARDCODED_SETTINGS["use_node_range"] else "0"))
                
                update_progress(60, "Submitting Job to Deadline")
                
                # Submit to Deadline
                print("Submitting job to Deadline...")
                output = CallDeadlineCommand([jobInfoPath, pluginInfoPath], hideWindow=False)
                
                update_progress(100, "Complete!")
                
                # Cleanup temp files
                try:
                    if os.path.exists(jobInfoPath):
                        os.remove(jobInfoPath)
                    if os.path.exists(pluginInfoPath):
                        os.remove(pluginInfoPath)
                except:
                    pass
                
                if "Error" in output or "error" in output.lower():
                    QtCore.QMetaObject.invokeMethod(
                        self,
                        "showErrorSlot",
                        QtCore.Qt.QueuedConnection,
                        QtCore.Q_ARG(str, "Error submitting job:\n\n" + output)
                    )
                else:
                    #remove_tab_completely("User")
                    #remove_tab_completely("Deadline")
                    print("Job submitted successfully")
                    QtCore.QMetaObject.invokeMethod(
                        self,
                        "accept",
                        QtCore.Qt.QueuedConnection
                    )
            
            except Exception as e:
                # Cleanup temp files
                try:
                    if os.path.exists(jobInfoPath):
                        os.remove(jobInfoPath)
                    if os.path.exists(pluginInfoPath):
                        os.remove(pluginInfoPath)
                except:
                    pass
                
                QtCore.QMetaObject.invokeMethod(
                    self,
                    "showErrorSlot",
                    QtCore.Qt.QueuedConnection,
                    QtCore.Q_ARG(str, "Failed to submit job:\n\n" + str(e) + "\n\n" + traceback.format_exc())
                )
        
        # Run submission in background thread
        submit_thread = threading.Thread(target=submit_job)
        submit_thread.start()
    
    @QtCore.Slot(int, str)
    def updateProgressSlot(self, value, message):
        self.progressBar.setValue(value)
        self.statusLabel.setText(message)
    
    @QtCore.Slot(str)
    def showErrorSlot(self, message):
        nuke.message(message)
        self.submitButton.setEnabled(True)
        self.progressBar.setVisible(False)
        self.statusLabel.setVisible(False)


# ============================================================================
# MAIN SUBMISSION FUNCTION
# ============================================================================
def SubmitToDeadlineMinimal():
    """
    Minimal UI version - most settings are hardcoded, only essential knobs shown.
    """
    global submissionInfo

    root = nuke.Root()
    
    # Check if script is saved (untitled)
    if root.name() == "Root":
        nuke.message("The Nuke script must be saved before it can be submitted to Deadline.\n\nPlease save the script and try again.")
        return

    # Auto-save if modified
    if root.modified():
        try:
            nuke.scriptSave()
        except Exception:
            return  # User cancelled save or save failed


    # Enforce single write node selection
    writeNodes = RecursiveFindNodes(["Write", "DeepWrite", "WriteGeo"], nuke.Root())
    selectedWrites = [n for n in writeNodes if n['selected'].value() and not n['disable'].value()]

    if not selectedWrites:
        nuke.message("Please select exactly one Write node to submit.")
        return

    if len(selectedWrites) > 1:
        nuke.message("Please select only one Write node to submit.")
        return

    # Get Deadline info
    print("Grabbing submitter info...")
    try:
        output = json.loads(CallDeadlineCommand([
            "-prettyJSON",
            "-GetSubmissionInfo",
            "Pools",
            "Groups",
            "MaxPriority",
            "UserHomeDir",
            "RepoDir:submission/Nuke/Main"
        ]))
    except Exception as e:
        nuke.message("Failed to connect to Deadline:\n\n" + str(e))
        return

    if not output.get("ok"):
        nuke.message("Deadline returned an error:\n\n" + output.get("result", "Unknown error"))
        return

    submissionInfo = output["result"]

    # Extract pools and groups
    maximumPriority = int(submissionInfo.get("MaxPriority", 100))

    pools = []
    for pool in submissionInfo.get("Pools", []):
        pool = pool.strip()
        pools.append(pool)

    if not pools:
        pools.append("none")

    groups = []
    for group in submissionInfo.get("Groups", []):
        groups.append(group.strip())

    if not groups:
        groups.append("none")

    # Find write nodes for validation
    writeNodes = RecursiveFindNodes(["Write", "DeepWrite", "WriteGeo"], nuke.Root())

    # Validate output paths
    warningMessages = ""
    outputCount = 0

    for node in writeNodes:
        if not IsNodeReadingOrDisabled(node):
            outputCount += 1
            filename = get_filename(node)

            if not filename:
                warningMessages += "Output path for '%s' node '%s' is empty\n\n" % (node.Class(), node.name())
            else:
                if IsPathLocal(filename):
                    warningMessages += "Output path for '%s' node '%s' is local:\n%s\n\n" % (node.Class(), node.name(), filename)
                if not HasExtension(filename):
                    warningMessages += "Output path for '%s' node '%s' has no extension:\n%s\n\n" % (node.Class(), node.name(), filename)
                if not IsMovie(filename) and not IsPadded(os.path.basename(filename)):
                    warningMessages += "Output path for '%s' node '%s' is not padded:\n%s\n\n" % (node.Class(), node.name(), filename)

    if outputCount == 0:
        warningMessages += "At least one enabled write node is required to render\n\n"

    # Show warnings
    if warningMessages:
        warningMessages += "\nDo you still wish to submit this job to Deadline?"
        if not nuke.ask(warningMessages):
            return

    # Create and show minimal dialog
    dialog = MinimalDeadlineDialog(maximumPriority, pools, groups)

    if not dialog.exec_():
        return


# ============================================================================
# MENU REGISTRATION
# ============================================================================
# def register_menu():
#     """Register the minimal submission tool in Nuke's menu."""
#     menubar = nuke.menu("Nuke")

#     # Create or get the custom menu
#     custom_menu = menubar.addMenu("Render")

#     # Add the submission command
#     custom_menu.addCommand("Submit to Deadline (Minimal)",
#                           "SubmitNukeToDeadlineMinimal.SubmitToDeadlineMinimal()",
#                           shortcut="f8")

#     print("DeadCircle Minimal Deadline Submitter registered")


# # Auto-register when imported
# register_menu()
