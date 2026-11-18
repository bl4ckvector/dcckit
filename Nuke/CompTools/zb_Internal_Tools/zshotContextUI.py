import nuke
import os

try:
    from PySide6 import QtWidgets, QtCore, QtGui
except ImportError:
    from PySide2 import QtWidgets, QtCore, QtGui


def get_current_context():
    """Returns (show, seq, shot, dept) from METAL_* environment variables."""
    show = os.environ.get("METAL_SHOW", "")
    seq = os.environ.get("METAL_SEQ", "")
    shot = os.environ.get("METAL_SHOT", "")
    dept = os.environ.get("METAL_DEPT", "")
    return show, seq, shot, dept

def _get_metal_api():
    """Helper to import metal_api and dynamically patch SCHEMA_VERSION to 3 to support the new DB schema."""
    import metal_api
    try:
        import metal_api.projectdb
        metal_api.projectdb.SCHEMA_VERSION = 3
    except AttributeError:
        pass
    return metal_api


def update_favorite_dirs():
    """Updates Nuke's favorite directories in the file browser based on the current Metal context."""
    show, seq, shot, dept = get_current_context()
    
    # Try to remove old ones first to avoid duplicates
    for name in ['[ Shot ]', '[ Script ]', '[ Plates ]', '[ Publish ]', '[ Release ]']:
        try:
            nuke.removeFavoriteDir(name)
        except Exception:
            pass
            
    if not show:
        return
        
    shotFolder = os.environ.get("METAL_SHOTPATH", f"Q:/METAL/projects/{show}/Production/Shots/{seq}/{shot}")
    if not shotFolder.endswith("/"):
        shotFolder += "/"

        
    scriptFolder = f"{shotFolder}{dept}/nuke/scripts/"
    Plates = f"{shotFolder}publish/plates/"
    publish = f"{shotFolder}publish/"
    Release = f"{shotFolder}{dept}/release/"
    
    try:
        nuke.addFavoriteDir('[ Shot ]', shotFolder, nuke.IMAGE|nuke.SCRIPT|nuke.GEO|nuke.PYTHON|nuke.FONT|nuke.ALL, tooltip='job folder')
        nuke.addFavoriteDir('[ Script ]', scriptFolder, nuke.IMAGE|nuke.SCRIPT|nuke.GEO|nuke.PYTHON|nuke.FONT|nuke.ALL, tooltip='shot folder')
        nuke.addFavoriteDir('[ Plates ]', Plates, nuke.IMAGE|nuke.SCRIPT|nuke.GEO|nuke.PYTHON|nuke.FONT|nuke.ALL, tooltip='folder')
        nuke.addFavoriteDir('[ Publish ]', publish, nuke.IMAGE|nuke.SCRIPT|nuke.GEO|nuke.PYTHON|nuke.FONT|nuke.ALL, tooltip='folder')
        nuke.addFavoriteDir('[ Release ]', Release, nuke.IMAGE|nuke.SCRIPT|nuke.GEO|nuke.PYTHON|nuke.FONT|nuke.ALL, tooltip='folder')
    except Exception as e:
        print(f"Pipeline Notice: Could not add favorite dirs - {e}")


def parse_shot_meta(usda_path):
    """Parses simple key-value pairs from a USDA file."""
    if not os.path.exists(usda_path):
        return None
    meta = {}
    try:
        with open(usda_path, 'r') as f:
            content = f.read()
            
        for line in content.splitlines():
            line = line.strip()
            if "=" in line:
                parts = line.split("=", 1)
                left_words = parts[0].strip().split()
                if not left_words:
                    continue
                key = left_words[-1]
                val = parts[1].strip().strip(',').strip()
                
                # Strip string quotes
                if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
                    val = val[1:-1]
                else:
                    try:
                        if "." in val:
                            val = float(val)
                        else:
                            val = int(val)
                    except ValueError:
                        pass
                meta[key] = val
    except Exception as e:
        print("Error reading USDA file: " + str(e))
    return meta

def get_shot_data(show_warning=True):
    """
    Handy utility to fetch and cross-verify shot metadata from shot_meta.usda for the active Metal context.
    Returns a dictionary of metadata or None if invalid/missing.
    """
    show, seq, shot, dept = get_current_context()
    
    if not (show and seq and shot):
        msg = "Current session context is incomplete (Show/Seq/Shot missing).\nPlease sync from Metal first."
        if show_warning:
            nuke.warning(msg)
            nuke.message("Warning:\n" + msg)
        return None
        
    usda_path = "Q:/METAL/projects/{0}/Production/Shots/{1}/{2}/data/shot_meta.usda".format(show, seq, shot)
    usda_path = os.path.normpath(usda_path)
    
    if not os.path.exists(usda_path):
        msg = "shot_meta.usda file not found for current context:\n" + usda_path
        if show_warning:
            nuke.warning(msg)
            nuke.message("Warning:\n" + msg)
        return None
        
    meta = parse_shot_meta(usda_path)
    if not meta:
        msg = "Could not parse metadata from file:\n" + usda_path
        if show_warning:
            nuke.warning(msg)
            nuke.message("Warning:\n" + msg)
        return None
        
    # Cross verify project, sequence, and shot against active Metal context
    usda_proj = str(meta.get('project', '')).strip()
    usda_seq = str(meta.get('sequence', '')).strip()
    usda_shot = str(meta.get('shot', '')).strip()
    
    if usda_proj != show or usda_seq != seq or usda_shot != shot:
        msg = ("Context Mismatch in shot_meta.usda!\n\n"
               "Current Nuke Context: {0} / {1} / {2}\n"
               "USDA Metadata File:   {3} / {4} / {5}\n\n"
               "Path: {6}").format(show, seq, shot, usda_proj, usda_seq, usda_shot, usda_path)
        if show_warning:
            nuke.warning(msg)
            nuke.message("Warning:\n" + msg)
        return None
        
    return meta

def get_shot_info_string(show=None, seq=None, shot=None):
    """Returns a formatted string containing the project, seq, shot IDs and description."""
    if not show or not seq or not shot:
        show, seq, shot, dept = get_current_context()
        
    if not (show and seq and shot):
        return "No active shot context."
        
    try:
        metal_api = _get_metal_api()
        
        proj_data = metal_api.get_project(show)
        proj_id = proj_data.get("id", "?") if proj_data else "?"
        
        seqs = metal_api.get_sequences(show)
        seq_desc = "No sequence description"
        if seqs:
            for sq in seqs:
                if sq.get("name") == seq:
                    seq_desc = sq.get("description") or "No sequence description"
                    break
        
        shots = metal_api.get_shots(show, seq)
        if not shots:
            return f"Shot {shot} not found."
            
        for s in shots:
            if s.get("name") == shot:
                seq_id = s.get("sequence_id", "?")
                shot_id = s.get("id", "?")
                desc = s.get("description") or "No shot description"
                return f"Project ID: {proj_id} | Sequence ID: {seq_id} | Shot ID: {shot_id}\nSeq Desc: {seq_desc}\nShot Desc: {desc}"
                
        return f"Shot {shot} not found."
    except Exception as e:
        return f"Could not fetch shot info: {e}"

def sync_frame_range():
    """Updates Nuke root frame range and FPS directly from shot_meta.usda."""
    meta = get_shot_data(show_warning=True)
    if not meta:
        return
        
    start = meta.get('startTimeCode')
    end = meta.get('endTimeCode')
    fps = meta.get('framesPerSecond')
    
    root = nuke.root()
    if start not in (None, 'Undefined', '') and end not in (None, 'Undefined', ''):
        try:
            root['first_frame'].setValue(int(start))
            root['last_frame'].setValue(int(end))
            root['lock_range'].setValue(True)
                
            # show, seq, shot, dept = get_current_context()
            # if show and seq and shot and 'label' in root.knobs():
            #     root['label'].setValue(f"Shot: {show}/{seq}/{shot}\nFrame Range: {int(start)}-{int(end)}")
        except (ValueError, TypeError) as e:
            print(f"Pipeline Notice: Could not set frame range - {e}")
        
    if fps not in (None, 'Undefined', ''):
        try:
            root['fps'].setValue(float(fps))
        except (ValueError, TypeError) as e:
            print(f"Pipeline Notice: Could not set fps - {e}")
        
    msg = "Synced Root Settings -> Frames: {0}-{1}, FPS: {2}".format(start, end, fps)
    print(msg)

def set_cut_range():
    """Sets the active Viewer node frame range (Cut Range In/Out) from shot_meta.usda."""
    meta = get_shot_data(show_warning=True)
    if not meta:
        return
        
    cut_in = meta.get('cutIn')
    cut_out = meta.get('cutOut')
    
    if cut_in in (None, 'Undefined', '') or cut_out in (None, 'Undefined', ''):
        nuke.message("Warning: cut_in or cut_out metadata missing or undefined for shot")
        return
        
    viewer = nuke.activeViewer()
    viewer_node = viewer.node() if viewer else None
    
    if not viewer_node:
        viewers = nuke.allNodes("Viewer")
        if viewers:
            viewer_node = viewers[0]
            
    if not viewer_node:
        nuke.message("Warning: No active Viewer node found in the script!")
        return
        
    try:
        range_str = "{0}-{1}".format(int(cut_in), int(cut_out))
        viewer_node['frame_range'].setValue(range_str)
        if 'frame_range_lock' in viewer_node.knobs():
            viewer_node['frame_range_lock'].setValue(True)
            
        msg = "Set Viewer Cut Range ({0}) -> {1}".format(viewer_node.name(), range_str)
        print(msg)
    except (ValueError, TypeError) as e:
        nuke.message(f"Error setting cut range: {e}")

def open_ShotRead_Folder():
    """Opens folder from selected nodes' file knob, or METAL_SHOTPATH if none selected."""
    nodes = nuke.selectedNodes()
    paths_to_open = set()
    
    if nodes:
        if len(nodes) > 5:
            if not nuke.ask(f"You have selected {len(nodes)} nodes. Are you sure you want to open folders for all of them?"):
                return
                
        for node in nodes:
            if "file" in node.knobs():
                raw_path = node["file"].evaluate() or ""
                if raw_path:
                    folder = os.path.dirname(raw_path)
                    paths_to_open.add(os.path.normpath(folder))
                    
        if not paths_to_open:
            print("Selected nodes do not have a valid 'file' path.")
            return
    else:
        shot_path = os.environ.get("METAL_SHOTPATH")
        if shot_path:
            paths_to_open.add(os.path.normpath(shot_path))
        else:
            show, seq, shot, dept = get_current_context()
            if not show:
                print("Could not determine folder path. Please sync context first.")
                return
            if seq and shot:
                path = "Q:/METAL/projects/{0}/Production/Shots/{1}/{2}/".format(show, seq, shot)
            else:
                path = "Q:/METAL/projects/{0}/".format(show)
            paths_to_open.add(os.path.normpath(path))
            
    for p in paths_to_open:
        try:
            if os.path.exists(p):
                os.startfile(p)
            else:
                print("Folder does not exist: " + p)
        except Exception as e:
            print("Error opening folder: " + str(e))




class ZShotContextWidget(QtWidgets.QWidget):
    # used everywahre  to get list of shots , seq 
    contextChanged = QtCore.Signal(str, str, str, str)

    def __init__(self, parent=None):
        super(ZShotContextWidget, self).__init__(parent)
        self.projects = []
        self.departments = []
        
        self.load_database()
        self.setup_ui()
        self.fill_from_env_context(silent=True)
        self.validate()

    def load_database(self):
        self.projects = []
        self.departments = []
        try:
            metal_api = _get_metal_api()
            
            projects_data = metal_api.get_projects()
            if projects_data:
                for p in projects_data:
                    name = p.get("name")
                    if name:
                        self.projects.append(name)
            self.projects.sort()
            
            try:
                show_name = self.projects[0] if self.projects else None
                if show_name:
                    dept_data = metal_api.get_departments("shot", show_name)
                else:
                    dept_data = metal_api.get_departments("shot")
                    
                if dept_data:
                    for d in dept_data:
                        name = d.get("name")
                        if name:
                            self.departments.append(name)
                self.departments.sort()
            except Exception as e:
                print(f"Error loading departments from metal_api: {e}")
                
        except Exception as e:
            print(f"Error loading projects from metal_api: {e}")

    def setup_searchable_combo(self, combo):
        combo.setEditable(True)
        combo.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
        completer = combo.completer()
        if completer:
            completer.setCompletionMode(QtWidgets.QCompleter.PopupCompletion)
            if hasattr(QtCore.Qt, 'MatchContains'):
                completer.setFilterMode(QtCore.Qt.MatchContains)




    def _set_combo_if_valid(self, combo, text):
        if text and combo.findText(text, QtCore.Qt.MatchExactly) != -1:
            combo.setCurrentText(text)
            return True
        return False

    def setup_ui(self):
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        self.show_input = QtWidgets.QComboBox()
        self.setup_searchable_combo(self.show_input)
        self.show_input.setFixedWidth(120)
        self.show_input.addItems(self.projects)
        self.show_input.setCurrentText("")
        self.show_input.currentTextChanged.connect(self.on_show_changed)
        
        self.seq_input = QtWidgets.QComboBox()
        self.setup_searchable_combo(self.seq_input)
        self.seq_input.setFixedWidth(120)
        self.seq_input.currentTextChanged.connect(self.on_seq_changed)
        
        self.shot_input = QtWidgets.QComboBox()
        self.setup_searchable_combo(self.shot_input)
        self.shot_input.setFixedWidth(120)
        self.shot_input.currentTextChanged.connect(self.on_shot_changed)
        
        self.dept_input = QtWidgets.QComboBox()
        self.setup_searchable_combo(self.dept_input)
        self.dept_input.setFixedWidth(120)
        self.dept_input.addItems(self.departments)
        self.dept_input.setCurrentText("")
        self.dept_input.currentTextChanged.connect(self.on_dept_changed)
        
        layout.addWidget(self.show_input)
        layout.addWidget(QtWidgets.QLabel("/"))
        layout.addWidget(self.seq_input)
        layout.addWidget(QtWidgets.QLabel("/"))
        layout.addWidget(self.shot_input)
        layout.addWidget(QtWidgets.QLabel("/"))
        layout.addWidget(self.dept_input)
        
        layout.addSpacing(10)
        
        self.btn_fill_c = QtWidgets.QPushButton("C")
        self.btn_fill_c.setFixedWidth(24)
        self.btn_fill_c.setToolTip("Fill from Context (Env Variables)")
        self.btn_fill_c.clicked.connect(self.fill_from_env_context)
        layout.addWidget(self.btn_fill_c)
        
        self.btn_fill_s = QtWidgets.QPushButton("S")
        self.btn_fill_s.setFixedWidth(24)
        self.btn_fill_s.setToolTip("Fill from Selected Node File Path")
        self.btn_fill_s.clicked.connect(self.fill_from_selected_node)
        layout.addWidget(self.btn_fill_s)
        
        layout.addStretch()

    def on_show_changed(self, show_name):
        self.seq_input.blockSignals(True)
        self.seq_input.clear()
        
        seqs = []
        if show_name:
            try:
                metal_api = _get_metal_api()
                
                seq_data = metal_api.get_sequences(show_name)
                if seq_data:
                    for s in seq_data:
                        name = s.get("name")
                        if name:
                            seqs.append(name)
            except Exception as e:
                print(f"Error loading sequences from metal_api: {e}")

        seqs.sort()
        self.seq_input.addItems(seqs)
        self.seq_input.setCurrentText("")
        self.seq_input.blockSignals(False)
        self.on_seq_changed("")
        self.emit_context_changed()

    def on_seq_changed(self, seq_name):
        self.shot_input.blockSignals(True)
        self.shot_input.clear()
        
        show_name = self.show_input.currentText()
        shot_names = []
        
        if show_name and seq_name:
            try:
                metal_api = _get_metal_api()
                
                shots_data = metal_api.get_shots(show_name, seq_name)
                if shots_data:
                    for s in shots_data:
                        name = s.get("name")
                        if name:
                            shot_names.append(name)
            except Exception as e:
                print(f"Error loading shots from metal_api: {e}")

        shot_names.sort()
        self.shot_input.addItems(shot_names)
        self.shot_input.setCurrentText("")
        self.shot_input.blockSignals(False)
        self.emit_context_changed()

    def on_shot_changed(self, shot_name):
        self.emit_context_changed()

    def on_dept_changed(self, dept_name):
        self.emit_context_changed()

    def emit_context_changed(self):
        self.validate()
        self.contextChanged.emit(
            self.show_input.currentText().strip(),
            self.seq_input.currentText().strip(),
            self.shot_input.currentText().strip(),
            self.dept_input.currentText().strip()
        )

    def fill_from_env_context(self, silent=False):
        try:
            show = os.environ.get("METAL_SHOW", "")
            seq = os.environ.get("METAL_SEQ", "")
            shot = os.environ.get("METAL_SHOT", "")
            dept = os.environ.get("METAL_DEPT", "")

            if show or seq or shot or dept:
                if show:
                    self._set_combo_if_valid(self.show_input, show)
                if seq:
                    self._set_combo_if_valid(self.seq_input, seq)
                if shot:
                    self._set_combo_if_valid(self.shot_input, shot)
                if dept:
                    self._set_combo_if_valid(self.dept_input, dept)
                self.emit_context_changed()
            else:
                if not silent:
                    nuke.message("No METAL_* context environment variables found!")
        except Exception as e:
            if not silent:
                print(f"Error reading context from environment variables: {e}")

    def fill_from_selected_node(self):
        try:
            resolved = False
            
            def parse_path(path_str):
                parts = [p for p in path_str.replace("\\", "/").split("/") if p]
                if "projects" in parts:
                    idx = parts.index("projects")
                    if len(parts) > idx + 5 and parts[idx+2] == "Production" and parts[idx+3] == "Shots":
                        self._set_combo_if_valid(self.show_input, parts[idx+1])
                        self._set_combo_if_valid(self.seq_input, parts[idx+4])
                        self._set_combo_if_valid(self.shot_input, parts[idx+5])
                        if len(parts) > idx + 6:
                            self._set_combo_if_valid(self.dept_input, parts[idx+6])
                        self.emit_context_changed()
                        return True
                elif len(parts) > 7:
                    self._set_combo_if_valid(self.show_input, parts[3])
                    self._set_combo_if_valid(self.seq_input, parts[6])
                    self._set_combo_if_valid(self.shot_input, parts[7])
                    if len(parts) > 8:
                        self._set_combo_if_valid(self.dept_input, parts[8])
                    self.emit_context_changed()
                    return True
                return False

            nodes = nuke.selectedNodes()
            if nodes:
                node = nodes[0]
                if node.knob("file") and node.knob("file").value():
                    resolved = parse_path(node.knob("file").value())
                    
            if not resolved:
                script_path = nuke.root().name()
                if script_path and script_path != 'Root':
                    resolved = parse_path(script_path)
        except Exception as e:
            print(f"Error filling from node/script: {e}")

    def get_show(self):
        return self.show_input.currentText().strip()

    def get_seq(self):
        return self.seq_input.currentText().strip()

    def get_shot(self):
        return self.shot_input.currentText().strip()

    def get_dept(self):
        return self.dept_input.currentText().strip()

    def validate(self):
        valid = True
        for combo in (self.show_input, self.seq_input, self.shot_input, self.dept_input):
            if not combo.currentText().strip():
                combo.setStyleSheet("QComboBox { border: 1px solid red; }")
                valid = False
            else:
                combo.setStyleSheet("")
        return valid

    def fill_from_metal(self, silent=False):
        """Fills the dropdowns live from metal_api."""
        try:
            metal_api = _get_metal_api()
            job = metal_api.current_job()
            if job:
                show = str(job.show or "")
                seq = str(job.sequence or "")
                shot = str(job.shot or "")
                dept = str(job.department or "")

                if show:
                    self._set_combo_if_valid(self.show_input, show)
                if seq:
                    self._set_combo_if_valid(self.seq_input, seq)
                if shot:
                    self._set_combo_if_valid(self.shot_input, shot)
                if dept:
                    self._set_combo_if_valid(self.dept_input, dept)
                self.emit_context_changed()
            else:
                if not silent and nuke.GUI:
                    nuke.message("No current metal_api job context found!")
        except Exception as e:
            if not silent:
                err_msg = f"Error reading context from metal_api: {e}"
                print(err_msg)
                if nuke.GUI:
                    nuke.message(err_msg)
