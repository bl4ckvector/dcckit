# vibecoded by Prasannakumar T Bhat, for zebuFX

import nuke
import os
import re
import json
import subprocess
from datetime import datetime

try:
    from PySide6 import QtWidgets, QtCore, QtGui
except ImportError:
    from PySide2 import QtWidgets, QtCore, QtGui

from zshotContextUI import ZShotContextWidget

try:
    import metal_api
except ImportError:
    metal_api = None

# Constants
MAYADAILY_BIN = r"Q:/METAL/softwares/Launchers/mayadaily.exe"
MAKE_DAILY_OUTPUT_ROOT = "Q:/METAL/makeDaily"
MAKE_DAILY_VENDOR = "ZebuFX"


def expand_write_output_path(path, frame):
    if not path or frame is None: return path
    fi = int(frame)
    out = path
    if "#" in out:
        out = re.sub(r"#+", lambda m: str(fi).zfill(len(m.group(0))), out)
    out = re.sub(r"%([0-9]+)d", lambda m: str(fi).zfill(int(m.group(1))), out)
    if "%d" in out:
        out = out.replace("%d", str(fi), 1)
    return out

class MakeDailyWorker(QtCore.QThread):
    finished_signal = QtCore.Signal(bool, str, str)
    log_signal = QtCore.Signal(str)
    
    def __init__(self, cmd, output_mov, parent=None):
        super(MakeDailyWorker, self).__init__(parent)
        self.cmd = cmd
        self.output_mov = output_mov
        
    def run(self):
        try:
            os.makedirs(os.path.dirname(self.output_mov), exist_ok=True)
            # Use CREATE_NO_WINDOW (0x08000000) to prevent popups
            proc = subprocess.Popen(
                self.cmd, 
                stdout=subprocess.PIPE, 
                stderr=subprocess.STDOUT, 
                text=True, 
                creationflags=0x08000000,
                bufsize=1
            )
            
            full_log = []
            for line in iter(proc.stdout.readline, ''):
                if line:
                    clean_line = line.strip()
                    if clean_line:
                        full_log.append(clean_line)
                        self.log_signal.emit(clean_line)
                        
            proc.stdout.close()
            proc.wait()
            
            full_log_str = "\n".join(full_log)
            if proc.returncode == 0:
                self.finished_signal.emit(True, self.output_mov, full_log_str)
            else:
                err_msg = "\n".join(full_log[-10:]) if full_log else f"Exit code {proc.returncode}"
                self.finished_signal.emit(False, err_msg, full_log_str)
        except Exception as e:
            self.finished_signal.emit(False, str(e), str(e))

class ZMakeDailyPanel(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super(ZMakeDailyPanel, self).__init__(parent)
        self.setWindowTitle("Metal | Make Daily")

        self.load_database()
        self.setup_ui()
        self.auto_populate()

    def load_database(self):
        self.tasks = []
        self.submitting_for_list = []
        daily_db_path = r"Q:\METAL\data\daily_data.json"
        if os.path.exists(daily_db_path):
            try:
                with open(daily_db_path, "r", encoding="utf-8") as f:
                    daily_data = json.load(f)
                    self.tasks = daily_data.get("tasks", [])
                    self.submitting_for_list = daily_data.get("for", [])
            except Exception as e:
                print(f"Error loading daily_data.json: {e}")

    def setup_searchable_combo(self, combo):
        combo.setEditable(True)
        combo.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
        completer = combo.completer()
        if completer:
            completer.setCompletionMode(QtWidgets.QCompleter.PopupCompletion)
            if hasattr(QtCore.Qt, 'MatchContains'):
                completer.setFilterMode(QtCore.Qt.MatchContains)
        combo.lineEdit().editingFinished.connect(lambda c=combo: self._validate_combo(c))

    def _validate_combo(self, combo):
        text = combo.currentText()
        if text and combo.findText(text, QtCore.Qt.MatchExactly) == -1:
            combo.setCurrentText("")

    def _validate_task(self):
        text = self.task_input.currentText().strip()
        if text and text not in self.tasks:
            self.task_input.setCurrentText("comp")

    def _validate_submit_for(self):
        text = self.submit_for_input.currentText().strip()
        if text and text not in self.submitting_for_list:
            default_for = "internal" if "internal" in self.submitting_for_list else (self.submitting_for_list[0] if self.submitting_for_list else "")
            self.submit_for_input.setCurrentText(default_for)

    def setup_ui(self):
        main_layout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(10)

        # Header
        #header_label = QtWidgets.QLabel("Make Daily Submission")
        #header_font = header_label.font()
        #header_font.setPointSize(16)
        #header_font.setBold(True)
        #header_label.setFont(header_font)

        #main_layout.addWidget(header_label)

        # Input Node Group
        node_group = QtWidgets.QGroupBox("Fill From:")
        node_layout = QtWidgets.QGridLayout(node_group)
        node_layout.setColumnStretch(1, 1)

        # Removed Context Buttons as per request
        
        # Extracted Information
        # Shot Hierarchy Row (Show / Seq / Shot)
        node_layout.addWidget(QtWidgets.QLabel("SHOT:"), 1, 0)
        self.shot_context = ZShotContextWidget(self)
        self.shot_context.contextChanged.connect(self.update_auto_version)
        node_layout.addWidget(self.shot_context, 1, 1, 1, 2)
        
        node_layout.addWidget(QtWidgets.QLabel("Frames:"), 4, 0)
        version_frame_layout = QtWidgets.QHBoxLayout()
        
        self.frame_range_input = QtWidgets.QLineEdit()
        self.frame_range_input.setPlaceholderText("e.g. 1001-1100")
        self.frame_range_input.editingFinished.connect(self.validate_output)
        
        self.version_input = QtWidgets.QLineEdit("v001")
        self.version_input.setMaximumWidth(80)
        self.version_input.textChanged.connect(self.validate_output)
        
        self.auto_version_cb = QtWidgets.QCheckBox("Auto")
        self.auto_version_cb.setToolTip("Automatically find the next available version in the output folder")
        self.auto_version_cb.toggled.connect(self.on_auto_version_toggled)
        
        version_frame_layout.addWidget(self.frame_range_input)
        version_frame_layout.addSpacing(15)
        version_frame_layout.addWidget(QtWidgets.QLabel("Version:"))
        version_frame_layout.addWidget(self.version_input)
        version_frame_layout.addWidget(self.auto_version_cb)
        
        node_layout.addLayout(version_frame_layout, 4, 1, 1, 2)

        node_layout.addWidget(QtWidgets.QLabel("Script Path:"), 5, 0)
        script_path_layout = QtWidgets.QHBoxLayout()
        self.script_path_input = QtWidgets.QLineEdit()
        self.script_path_input.textChanged.connect(self.validate_output)
        self.meta_cb = QtWidgets.QCheckBox("meta")
        self.meta_cb.setChecked(False)
        self.meta_cb.setToolTip("Fill script path from EXR metadata (if available)")
        self.meta_cb.toggled.connect(self.auto_populate)
        script_path_layout.addWidget(self.script_path_input)
        script_path_layout.addWidget(self.meta_cb)
        node_layout.addLayout(script_path_layout, 5, 1, 1, 2)

        main_layout.addWidget(node_group)

        # Settings Group
        settings_group = QtWidgets.QGroupBox("Submit To:")
        settings_layout = QtWidgets.QGridLayout(settings_group)
        
        dept_type_layout = QtWidgets.QHBoxLayout()
        dept_type_layout.setSpacing(10)
        
        # Type group
        type_group_layout = QtWidgets.QHBoxLayout()
        type_group_layout.setSpacing(5)
        type_group_label = QtWidgets.QLabel("Task:")
        self.task_input = QtWidgets.QComboBox()
        self.setup_searchable_combo(self.task_input)
        self.task_input.addItems(self.tasks)
        self.task_input.setCurrentText("comp")
        self.task_input.lineEdit().editingFinished.connect(self._validate_task)
        self.task_input.currentTextChanged.connect(self.update_auto_version)
        type_group_layout.addWidget(type_group_label)
        type_group_layout.addWidget(self.task_input)

        submit_for_label = QtWidgets.QLabel("For:")
        self.submit_for_input = QtWidgets.QComboBox()
        self.setup_searchable_combo(self.submit_for_input)
        self.submit_for_input.addItems(self.submitting_for_list)
        default_for = "internal" if "internal" in self.submitting_for_list else (self.submitting_for_list[0] if self.submitting_for_list else "")
        self.submit_for_input.setCurrentText(default_for)
        self.submit_for_input.lineEdit().editingFinished.connect(self._validate_submit_for)
        
        type_group_layout.addSpacing(15)
        type_group_layout.addWidget(submit_for_label)
        type_group_layout.addWidget(self.submit_for_input)

        dept_type_layout.addLayout(type_group_layout)
        dept_type_layout.addStretch()
        
        settings_layout.addLayout(dept_type_layout, 0, 0, 1, 2)

        # Tabs for Description, Scope of Work, and Submission Note
        self.note_tabs = QtWidgets.QTabWidget()
        self.note_tabs.setMinimumHeight(100)

        # Description Tab
        self.description_input = QtWidgets.QTextEdit("-")
        self.note_tabs.addTab(self.description_input, "Description")
        
        # Scope of Work Tab
        self.scope_input = QtWidgets.QTextEdit("-")
        self.note_tabs.addTab(self.scope_input, "Scope of Work")
        
        # Submission Note Tab
        self.note_input = QtWidgets.QTextEdit()
        self.note_input.setPlaceholderText("Enter submission note here (required)")
        self.note_tabs.addTab(self.note_input, "Submission Note")
        
        # Set default tab to Submission Note (index 2)
        self.note_tabs.setCurrentIndex(2)
        
        settings_layout.addWidget(self.note_tabs, 2, 0, 1, 2)

        main_layout.addWidget(settings_group, 1)

        # Warning Message Area
        self.warning_box = QtWidgets.QFrame()
        warning_layout = QtWidgets.QHBoxLayout(self.warning_box)
        warning_layout.setContentsMargins(10, 2, 10, 2)
        
        self.warning_icon = QtWidgets.QLabel()
        self.warning_label = QtWidgets.QLabel("")
        self.warning_label.setWordWrap(True)
        # Use a standard red/orange color for warning text but keep it simple
        self.warning_label.setStyleSheet("color: #ffaa00;") 
        
        warning_layout.addWidget(self.warning_icon)
        warning_layout.addWidget(self.warning_label)
        warning_layout.addStretch()
        
        self.warning_box.hide()
        main_layout.addWidget(self.warning_box)

        # Action Buttons
        btn_layout = QtWidgets.QHBoxLayout()
        btn_layout.setSpacing(15)
        
        self.local_btn = QtWidgets.QPushButton("Make Daily")

        self.local_btn.clicked.connect(self.execute_make_daily)
        self.local_btn.setMinimumHeight(40)
        btn_layout.addWidget(self.local_btn)
        
        main_layout.addLayout(btn_layout)

        # Progress bar
        self.progress_bar = QtWidgets.QProgressBar()
        self.progress_bar.setRange(0, 0) # Indeterminate mode defaults
        self.progress_bar.setTextVisible(False)
        self.progress_bar.hide()
        main_layout.addWidget(self.progress_bar)
        
    def auto_populate(self):
        # Auto-detect frame range
        try:
            root = nuke.root()
            start_frame = int(root.knob("first_frame").value())
            end_frame = int(root.knob("last_frame").value())
            self.frame_range_input.setText(f"{start_frame}-{end_frame}")
        except:
            pass

        # Auto-detect script path
        curr_script = ""
        try:
            name = nuke.root().name()
            if name and name != "Root":
                curr_script = name
        except:
            pass

        if hasattr(self, 'meta_cb') and self.meta_cb.isChecked():
            # Metadata mode: Start blank, metadata block later will fill if found
            self.script_path_input.setText("")
        else:
            # Session mode: Use current nuke script path (blank if untitled)
            self.script_path_input.setText(curr_script)

        # Try to get selected node
        try:
            nodes = nuke.selectedNodes()
            if nodes:
                node = nodes[0]
                
                # Handle version and frame range for Read or Write nodes
                if node.Class() == "Read":
                    version_val = None
                    if node.knob("file") and node.knob("file").value():
                        matches = list(re.finditer(r'[vV]\d{2,}', node.knob("file").value()))
                        if matches:
                            version_val = matches[-1].group()
                    
                    if not (hasattr(self, 'auto_version_cb') and self.auto_version_cb.isChecked()):
                        if version_val:
                            self.version_input.setText(version_val)
                        else:
                            self.version_input.setText("v001")
                    
                    # Try getting frame range
                    if node.knob("frame_range") and node.knob("frame_range").value():
                        self.frame_range_input.setText(node.knob("frame_range").value())
                    elif node.knob("first") and node.knob("last"):
                        try:
                            f_start = int(node.knob("first").value())
                            f_end = int(node.knob("last").value())
                            self.frame_range_input.setText(f"{f_start}-{f_end}")
                        except:
                            pass

                    # Try getting script path from common metadata keys (only if meta checkbox is on)
                    if self.meta_cb.isChecked():
                        script_meta = None
                        for key in ["exr/nuke/nuke/script_path", "exr/nuke/script_path", "nuke/script_path"]:
                            try:
                                val = node.metadata(key)
                                if val:
                                    script_meta = val
                                    break
                            except:
                                continue
                                
                        if script_meta:
                            self.script_path_input.setText(script_meta)
                        else:
                            self.script_path_input.setText("")
                            

            else:
                pass
        except:
            pass

        self.update_auto_version()

    def parse_frames(self, frames_str):
        if not frames_str: return (None, 1, 1, 1)
        try:
            if 'x' in frames_str and '-' in frames_str:
                range_part, step_part = frames_str.split('x', 1)
                start_str, end_str = range_part.split('-', 1)
                return (None, int(start_str), int(end_str), int(step_part))
            elif '-' in frames_str:
                parts = frames_str.split('-')
                return (None, int(parts[0]), int(parts[1]), 1)
            else:
                tokens = [t for t in frames_str.replace(',', ' ').split() if t.strip()]
                return (sorted(set(int(t) for t in tokens)), None, None, None)
        except:
            return (None, 1, 1, 1)

    def execute_make_daily(self):
        try:
            nodes = nuke.selectedNodes()
            if not nodes:
                nuke.message("Please select a Read node.")
                return
            node = nodes[0]
            if node.Class() != "Read":
                nuke.message("Selected node must be a Read node.")
                return
        except:
            nuke.message("Please select a Read node.")
            return

        note = self.note_input.toPlainText().strip()
        description = self.description_input.toPlainText().strip() or "-"
        scope = self.scope_input.toPlainText().strip() or "-"

        if not note:
            nuke.message("Submission Note is required for Make Daily.")
            return

        script_path = self.script_path_input.text().strip()
        if not script_path:
            try:
                script_path = nuke.root().name()
                if not script_path or script_path == "Root":
                    script_path = ""
            except:
                script_path = ""

        show = self.shot_context.get_show()
        seq = self.shot_context.get_seq()
        shot = self.shot_context.get_shot()
        dept = self.shot_context.get_dept()
        
        if not all([show, seq, shot, dept]):
            nuke.message("Show, Sequence, Shot, and Department fields must be filled out before generating.")
            return

        custom_frames, sf, ef, st = self.parse_frames(self.frame_range_input.text().strip())
        if custom_frames:
            first_f = int(custom_frames[0])
            frames_str = f"{min(custom_frames)}-{max(custom_frames)}"
        elif st == 1:
            first_f = int(sf)
            frames_str = f"{sf}-{ef}"
        else:
            first_f = int(sf)
            frames_str = f"{sf}-{ef}x{st}"

        try:
            first_exr = nuke.filename(node, first_f)
            if not first_exr:
                raise Exception("Empty path")
        except Exception as e:
            nuke.message(f"Could not extract file path from '{node.name()}' for frame {first_f}.")
            return

        first_exr = expand_write_output_path(first_exr, first_f)
        if not os.path.exists(first_exr):
            nuke.message(f"EXR not found on disk: {first_exr}\nPlease render frames locally before generating Make Daily.")
            return

        exr_dir = os.path.dirname(first_exr)
        input_glob = os.path.join(exr_dir, "*").replace("\\", "/")

        version = self.version_input.text().strip() or ""
        dept = self.shot_context.get_dept()
        daily_type = self.task_input.currentText().strip()
        submitting_for = self.submit_for_input.currentText().strip()
        
        frames_file = frames_str.replace(",", "_")
        mov_basename = f"{version}.{show}.{daily_type}.{seq}-{shot}-{dept}.{frames_file}.mov"
        out_dir = self.get_output_dir()
        if not out_dir:
            nuke.message("Could not determine output directory.")
            return
        output_mov = os.path.join(out_dir, mov_basename).replace("\\", "/")

        artist = os.environ.get("USERNAME", "user").replace(".", "_")
        date_str = datetime.now().strftime("%Y-%m-%d")
        stype = dept.upper()

        sp = script_path.replace("\\", "/")
        title_meta = first_exr.replace("\\", "/")
        album = f"{seq}/{shot}/{dept}"

        #keep workfile key, which is used in info display. not showing in slate.
        slate = {
            "show": show, "submitting_for": submitting_for, "vname": version,
            "date": date_str, "stype": stype, "des": description, "scope": scope,
            "note": note, "vendor": MAKE_DAILY_VENDOR, "shot": shot.upper(), "epi": "-",
            "seq": seq.upper(), "scn": "-", "frames": frames_str,
            "color": "rec709 with show LUT", "res": "HD", "overrides": "",
            "workfile": sp
        }
        burnin_fields = {
            "show": show,
            "artist": artist,
            "date": date_str,
            "entity": f"{seq}/{shot}",
            "dept": dept,
            "task": daily_type,
            "des": description,
            "cam": "-",
            "frames": frames_str,
        }
        
        packed_desc = f"Workfile: {sp};For: {submitting_for};SGTask: Comp_Review; Description: {description}; SubmissionNote: {note}; ScopeOfWork: {scope}; UHD:-"
        meta = [
            "-metadata", f"title={title_meta}",
            "-metadata", f"comment={note}",
            "-metadata", f"artist={artist}",
            "-metadata", f"genre={daily_type}",
            "-metadata", f"album={album}",
            "-metadata", f"description={packed_desc}"
        ]

        production_path = f"Q:\\METAL\\projects\\{show}\\Production"
        job_path = f"{production_path}\\Shots\\{seq}\\{shot}\\{dept}"

        if metal_api:
            try:
                # Best practice: ask metal_api to build a fresh job context
                job_dict = metal_api.JobContext(flow="shot", show=show, sequence=seq, shot=shot, department=dept).as_dict()
            except Exception:
                # Fallback: patch current_job() and explicitly update the paths
                job_dict = metal_api.current_job().as_dict()
                job_dict["show"] = show
                job_dict["sequence"] = seq
                job_dict["shot"] = shot
                job_dict["department"] = dept
                job_dict["flow"] = "shot"
                job_dict["production_path"] = production_path
                job_dict["job_path"] = job_path
        else:
            job_dict = {
                "job_path": job_path,
                "production_path": production_path,
                "flow": "shot",
                "show": show,
                "department": dept,
                "asset": None,
                "sequence": seq,
                "shot": shot
            }

        maya_daily_exe = os.path.normpath(MAYADAILY_BIN)
        cmd = [
            maya_daily_exe, "--input", input_glob,
            "--job", json.dumps(job_dict),
            "--strict",
            "--task", daily_type,
            "--tag", "shots",
            "--frames", frames_str,
            "--slate_data", json.dumps(slate), 
            "--burnin-fields", json.dumps(burnin_fields),
            "--metadata", json.dumps(meta),
            "--use_uhd", "False"
        ]

        # Start the worker thread
        self.local_btn.setEnabled(False)
        self.local_btn.setText("Generating...")
        self.progress_bar.show()
        
        # We assign worker to self so it isn't garbage collected
        self.worker = MakeDailyWorker(cmd, output_mov, self)
        self.worker.log_signal.connect(self.on_worker_log)
        self.worker.finished_signal.connect(self.on_make_daily_finished)
        self.worker.start()

    def get_output_dir(self):
        show = self.shot_context.get_show()
        seq = self.shot_context.get_seq()
        shot = self.shot_context.get_shot()
        dept = self.shot_context.get_dept()
        if not all([show, seq, shot, dept]):
            return None
        return os.path.join(MAKE_DAILY_OUTPUT_ROOT, show, "shots", seq, shot, dept).replace("\\", "/")

    def find_latest_version(self):
        out_dir = self.get_output_dir()
        if not out_dir:
            return "v001"
            
        if not os.path.exists(out_dir):
            return "v001"
            
        daily_type = self.task_input.currentText().strip()
        dept = self.shot_context.get_dept()
        
        versions = []
        try:
            for f in os.listdir(out_dir):
                if not f.lower().endswith(".mov"):
                    continue
                
                # Expected: {version}.{show}.{daily_type}.{seq}-{shot}-{dept}.{frames_file}.mov
                parts = f.split('.')
                if len(parts) < 4:
                    continue
                
                f_version = parts[0]
                # f_show = parts[1]
                f_daily_type = parts[2]
                f_context = parts[3]
                
                # Filter by daily type
                if f_daily_type != daily_type:
                    continue
                    
                # Filter by department in context (seq-shot-dept)
                if not f_context.endswith(f"-{dept}"):
                    continue

                # Match version pattern at the start of filename
                match = re.match(r'^v(\d+)', f_version, re.IGNORECASE)
                if match:
                    versions.append(int(match.group(1)))
        except Exception as e:
            print(f"Error scanning versions: {e}")
            return "v001"
        
        if not versions:
            return "v001"
            
        next_version = max(versions) + 1
        return f"v{next_version:03d}"

    def update_auto_version(self):
        auto_on = hasattr(self, 'auto_version_cb') and self.auto_version_cb.isChecked()
        if auto_on:
            latest = self.find_latest_version()
            self.version_input.setText(latest)
        
        # Check for existence and other warnings
        self.validate_output()

    def validate_output(self):
        warnings = []
        
        show = self.shot_context.get_show()
        seq = self.shot_context.get_seq()
        shot = self.shot_context.get_shot()
        version = self.version_input.text().strip()
        dept = self.shot_context.get_dept()
        daily_type = self.task_input.currentText().strip()
        
        if not all([show, seq, shot, dept, version]):
            # self.warning_box.hide()
            return

        # Check if file exists
        out_dir = self.get_output_dir()
        if out_dir:
            # Need frames to check exact filename
            custom_frames, sf, ef, st = self.parse_frames(self.frame_range_input.text().strip())
            if custom_frames:
                frames_str = f"{min(custom_frames)}-{max(custom_frames)}"
            elif sf is not None:
                frames_str = f"{sf}-{ef}" if st == 1 else f"{sf}-{ef}x{st}"
            else:
                frames_str = "0-0" # Fallback
            
            frames_file = frames_str.replace(",", "_")
            mov_basename = f"{version}.{show}.{daily_type}.{seq}-{shot}-{dept}.{frames_file}.mov"
            output_mov = os.path.join(out_dir, mov_basename).replace("\\", "/")
            
            if os.path.exists(output_mov):
                warnings.append(f"Daily already exists!")

        # Check if script path exists
        script_path = self.script_path_input.text().strip()
        if script_path and not os.path.exists(script_path):
            warnings.append(f"Script path not found on disk")

        if warnings:
            self.warning_label.setText(" | ".join(warnings))
            self.warning_box.show()
        else:
            self.warning_box.hide()

    def on_auto_version_toggled(self, checked):
        self.version_input.setEnabled(not checked)
        if checked:
            self.update_auto_version()
        else:
            # Refresh from selected node when unticked
            self.auto_populate()

    def on_worker_log(self, message):
        try:
            nuke.tprint(f"Make Daily: {message}")
        except Exception:
            print(f"Make Daily: {message}")

    def on_make_daily_finished(self, success, message, full_log=""):
        self.local_btn.setEnabled(True)
        self.local_btn.setText("Generate Make Daily")
        self.progress_bar.hide()
        
        try:
            if success:
                nuke.tprint(f"Make Daily Success:\n{message}")
            else:
                nuke.tprint(f"Make Daily Error:\n{message}")
        except Exception:
            print(f"Make Daily: {message}")
        
        msg_box = QtWidgets.QMessageBox(self)
        if success:
            msg_box.setWindowTitle("Success")
            msg_box.setIcon(QtWidgets.QMessageBox.Information)
            msg_box.setText(f"Daily generated successfully!\n\nOutput saved to:\n{message}")
        else:
            msg_box.setWindowTitle("Error")
            msg_box.setIcon(QtWidgets.QMessageBox.Critical)
            msg_box.setText(f"Daily failed:\n\n{message}")
            
        msg_box.addButton(QtWidgets.QMessageBox.Ok)
        
        if hasattr(msg_box, "exec_"):
            msg_box.exec_()
        else:
            msg_box.exec()
            
        clipboard = QtWidgets.QApplication.clipboard()
        clipboard.setText(full_log if full_log else message)
            
        if success:
            self.close()

# Launch floating window directly from menu
def show_window():
    global zmake_daily_window
    zmake_daily_window = ZMakeDailyPanel()
    zmake_daily_window.setMinimumSize(500, 480)
    zmake_daily_window.show()
