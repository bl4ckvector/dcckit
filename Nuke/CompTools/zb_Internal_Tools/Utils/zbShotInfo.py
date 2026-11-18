# vibecoded by Prasannakumar T Bhat, for zebuFX

import os
import re
import nuke

try:
    from PySide6 import QtWidgets, QtCore, QtGui
except ImportError:
    from PySide2 import QtWidgets, QtCore, QtGui

from zshotContextUI import ZShotContextWidget


# Keys and structural USD metadata words to ignore when parsing shot_meta.usda
IGNORE_KEYS = {
    "customlayerdata",
    "customdata",
    "doc",
    "tool_version",
    "toolversion",
    "sublayers",
    "inherits",
    "references",
    "variantsets",
    "def",
    "over",
    "class",
    "defaultprim",
    "upaxis",
    "metersperunit"
}


def humanize_key(key_str):
    """Converts raw USD attribute names (camelCase, snake_case, namespaces) into readable labels."""
    s = key_str.replace('_', ' ').replace('-', ' ').replace(':', ' - ')
    # Insert space before camelCase capital letters
    s = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', s)
    words = []
    for w in s.split():
        # Preserve capitalization for common short abbreviations
        if len(w) <= 3 and w.upper() in ["FPS", "ID", "URL", "ENV", "DPI", "LUT", "FOV", "REZ", "IN", "OUT"]:
            words.append(w.upper())
        else:
            words.append(w.capitalize())
    return " ".join(words)


def clean_usd_value(val_str):
    """Strips quotes, asset markers (@), brackets, and trailing syntax from USD values."""
    val = val_str.strip().rstrip(';,').strip()
    
    # Strip multi-line string quotes
    if val.startswith('"""') and val.endswith('"""'):
        val = val[3:-3].strip()
    # Strip standard string quotes
    elif (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        val = val[1:-1].strip()
    # Strip asset path markers (@...@)
    elif val.startswith('@') and val.endswith('@'):
        val = val[1:-1].strip()
    # Clean arrays / lists (e.g. ["comp", "fx"] or [1001, 1002])
    elif val.startswith('[') and val.endswith(']'):
        inner = val[1:-1].strip()
        items = [i.strip().strip('"').strip("'") for i in inner.replace('\n', '').split(',') if i.strip()]
        val = ", ".join(items)
        
    return val


def parse_usd_info(usd_path):
    """
    Parses shot_meta.usda line-by-line, extracting clean key-value pairs while
    stripping out data types and filtering out ignore keys and container constructs.
    """
    if not os.path.exists(usd_path):
        return {}
        
    info_dict = {}
    
    try:
        with open(usd_path, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()
            
        current_key = None
        current_val = []
        in_multiline_str = None
        in_multiline_array = False
        
        def commit():
            if current_key and current_val:
                val_str = "\n".join(current_val)
                val_clean = clean_usd_value(val_str)
                if not (val_clean in {"{", "}", "(", ")", ""} or val_clean.startswith("{")):
                    info_dict[current_key] = val_clean

        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or stripped.startswith("//"):
                continue
                
            # If we are currently parsing a multiline string
            if in_multiline_str:
                current_val.append(line.rstrip('\r\n'))
                if stripped.rstrip(';,').endswith(in_multiline_str):
                    in_multiline_str = None
                    commit()
                    current_key = None
                    current_val = []
                continue
                
            # If we are currently parsing a multiline array/dict
            if in_multiline_array:
                current_val.append(stripped)
                if stripped.endswith("]") or stripped.endswith("] ;") or stripped.endswith("}") or stripped.endswith("} ;") or stripped.endswith(")") or stripped.endswith(") ;"):
                    in_multiline_array = False
                    commit()
                    current_key = None
                    current_val = []
                continue
                
            if "=" in stripped:
                parts = stripped.split("=", 1)
                left_words = parts[0].strip().split()
                if not left_words:
                    continue
                    
                # The last word before '=' is the variable/attribute name
                key = left_words[-1]
                
                # Check against ignore list
                if key.lower() in IGNORE_KEYS or any(w.lower() in IGNORE_KEYS for w in left_words):
                    continue
                    
                val_part = parts[1].strip()
                val_clean_end = val_part.rstrip(';,')
                
                # Check for start of multiline
                if val_part.startswith('"""') and not (val_clean_end.endswith('"""') and len(val_clean_end) >= 6):
                    current_key = key
                    current_val = [val_part]
                    in_multiline_str = '"""'
                elif val_part.startswith('"') and not (val_clean_end.endswith('"') and len(val_clean_end) >= 2):
                    current_key = key
                    current_val = [val_part]
                    in_multiline_str = '"'
                elif val_part.startswith("'") and not (val_clean_end.endswith("'") and len(val_clean_end) >= 2):
                    current_key = key
                    current_val = [val_part]
                    in_multiline_str = "'"
                elif (val_part.startswith('[') and not val_part.endswith(']')) or \
                     (val_part.startswith('{') and not val_part.endswith('}')) or \
                     (val_part.startswith('(') and not val_part.endswith(')')):
                    current_key = key
                    current_val = [val_part]
                    in_multiline_array = True
                else:
                    # Single line value
                    val_clean = clean_usd_value(val_part)
                    
                    # Ignore dictionary openings / containers
                    if val_clean not in {"{", "}", "(", ")", ""} and not val_clean.startswith("{"):
                        info_dict[key] = val_clean
                        
    except Exception as e:
        print(f"Error reading USDA file {usd_path}: {e}")
        
    return info_dict


class ZShotInfoPanel(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super(ZShotInfoPanel, self).__init__(parent)
        self.setWindowTitle("Metal | Shot Info Panel")
        self.setMinimumSize(520, 560)
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.Window)
        
        self.setup_ui()
        self.reload_info()

    def keyPressEvent(self, event):
        """Allows ESC key to close the panel cleanly."""
        if event.key() == QtCore.Qt.Key_Escape:
            self.close()
        else:
            super(ZShotInfoPanel, self).keyPressEvent(event)

    def setup_ui(self):
        main_layout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(8)

        # 1. Top Bar: Context Widget & Thumbnail
        top_layout = QtWidgets.QHBoxLayout()
        top_layout.setSpacing(8)
        
        left_top_layout = QtWidgets.QVBoxLayout()
        left_top_layout.setSpacing(8)
        
        self.shot_context = ZShotContextWidget(self)
        self.shot_context.contextChanged.connect(self.reload_info)
        left_top_layout.addWidget(self.shot_context)

        # 2. Source File Path / Status Indicator
        self.lbl_source = QtWidgets.QLabel("Source: Loading...")
        self.lbl_source.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.lbl_source.setWordWrap(True)
        left_top_layout.addWidget(self.lbl_source)
        
        top_layout.addLayout(left_top_layout, 1)

        # Thumbnail Label
        self.lbl_thumbnail = QtWidgets.QLabel("No Thumbnail")
        self.lbl_thumbnail.setFixedSize(250, 141)
        self.lbl_thumbnail.setAlignment(QtCore.Qt.AlignCenter)
        self.lbl_thumbnail.setStyleSheet("background-color: #222; color: #777; border: 1px solid #333;")
        top_layout.addWidget(self.lbl_thumbnail, 0)
        
        main_layout.addLayout(top_layout)

        # 3. All / None Checkbox Toggle & Thumbnail Options
        header_layout = QtWidgets.QHBoxLayout()
        self.cb_all = QtWidgets.QCheckBox("All / None")
        self.cb_all.setToolTip("Toggle selection for all properties")
        self.cb_all.setChecked(True)
        self.cb_all.setTristate(True)
        self.cb_all.clicked.connect(self.on_all_clicked)
        header_layout.addWidget(self.cb_all)
        header_layout.addStretch()
        
        # Thumbnail Options
        self.cb_thumb_latest = QtWidgets.QCheckBox("latest")
        self.cb_thumb_latest.setToolTip("Ignore department selection and show latest thumbs")
        self.cb_thumb_latest.setChecked(False)
        self.cb_thumb_latest.stateChanged.connect(self.reload_thumbnail)
        
        self.cb_thumb_auto = QtWidgets.QCheckBox("auto")
        self.cb_thumb_auto.setToolTip("Fallback to other department if selected does not exist")
        self.cb_thumb_auto.setChecked(True)
        self.cb_thumb_auto.stateChanged.connect(self.reload_thumbnail)
        
        header_layout.addWidget(QtWidgets.QLabel("Thumb:"))
        header_layout.addWidget(self.cb_thumb_latest)
        header_layout.addWidget(self.cb_thumb_auto)
        
        main_layout.addLayout(header_layout)

        # 4. Compact Sortable Table Widget
        self.table = QtWidgets.QTableWidget()
        self.table.setColumnCount(2)
        self.table.setHorizontalHeaderLabels(["Property", "Value"])
        self.table.setWordWrap(True)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectItems)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        
        # Enable sortable columns
        self.table.setSortingEnabled(True)
        
        # Configure automatic word wrap row height adjustments on resize
        self.table.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        self.table.verticalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        
        # Signals & Copy functionality
        self.table.itemChanged.connect(self.on_table_item_changed)
        self.table.itemDoubleClicked.connect(self.on_item_double_clicked)
        self.table.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.show_context_menu)
        
        main_layout.addWidget(self.table, 1)

        # 5. Bottom Action Bar: Reload and Export StickyNote
        bottom_layout = QtWidgets.QHBoxLayout()
        
        self.btn_reload = QtWidgets.QPushButton("Reload")
        self.btn_reload.setToolTip("Reload shot_meta.usda from disk")
        self.btn_reload.setFixedWidth(75)
        self.btn_reload.clicked.connect(self.reload_info)
        
        self.btn_export = QtWidgets.QPushButton("Export StickyNote (Checked Only)")
        self.btn_export.setToolTip("Generate a StickyNote in the Nuke script with all check-marked properties")
        self.btn_export.clicked.connect(self.export_sticky_note)
        
        bottom_layout.addStretch(1)
        bottom_layout.addWidget(self.btn_reload, 0)
        bottom_layout.addWidget(self.btn_export, 2)
        bottom_layout.addStretch(1)
        main_layout.addLayout(bottom_layout)

    def reload_thumbnail(self):
        show = self.shot_context.get_show()
        seq = self.shot_context.get_seq()
        shot = self.shot_context.get_shot()
        dept = self.shot_context.get_dept()
        
        if not all([show, seq, shot]):
            self.lbl_thumbnail.clear()
            self.lbl_thumbnail.setText("No Thumbnail")
            return
            
        thumbnail_path = ""
        try:
            import glob
            def get_latest_jpg(pattern):
                files = glob.glob(pattern)
                if not files:
                    return ""
                return max(files, key=os.path.getmtime)
                
            if self.cb_thumb_latest.isChecked():
                pattern = f"Q:/METAL/makeDaily/{show}/shots/{seq}/{shot}/*/.thumbs/*.jpg"
                thumbnail_path = get_latest_jpg(pattern)
            else:
                pattern = f"Q:/METAL/makeDaily/{show}/shots/{seq}/{shot}/{dept}/.thumbs/*.jpg"
                thumbnail_path = get_latest_jpg(pattern)
                if not thumbnail_path and self.cb_thumb_auto.isChecked():
                    pattern = f"Q:/METAL/makeDaily/{show}/shots/{seq}/{shot}/*/.thumbs/*.jpg"
                    thumbnail_path = get_latest_jpg(pattern)
        except Exception as e:
            print(f"Error fetching thumbnail: {e}")
            
        if thumbnail_path and os.path.exists(thumbnail_path):
            pixmap = QtGui.QPixmap(thumbnail_path)
            if not pixmap.isNull():
                pixmap = pixmap.scaled(self.lbl_thumbnail.size(), QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
                self.lbl_thumbnail.setPixmap(pixmap)
            else:
                self.lbl_thumbnail.clear()
                self.lbl_thumbnail.setText("Invalid Image")
        else:
            self.lbl_thumbnail.clear()
            self.lbl_thumbnail.setText("No Thumbnail")

    def reload_info(self):
        self.table.blockSignals(True)
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        
        show = self.shot_context.get_show()
        seq = self.shot_context.get_seq()
        shot = self.shot_context.get_shot()
        
        self.reload_thumbnail()
        
        if not all([show, seq, shot]):
            self.lbl_source.setText("Source: Incomplete context selected.")
            self.table.setSortingEnabled(True)
            self.table.blockSignals(False)
            return
            
        shot_path = os.environ.get("METAL_SHOTPATH")
        if shot_path:
            usda_path = f"{shot_path}/data/shot_meta.usda"
        else:
            usda_path = f"Q:/METAL/projects/{show}/Production/Shots/{seq}/{shot}/data/shot_meta.usda"
            
        usda_path = os.path.normpath(usda_path).replace("\\", "/")
        
        if not os.path.exists(usda_path):
            self.lbl_source.setText(f"Source file not found: {usda_path}")
            self.table.setSortingEnabled(True)
            self.table.blockSignals(False)
            return
            
        self.lbl_source.setText(f"Source: {usda_path}")
        info_dict = parse_usd_info(usda_path)
        
        metal_items = []
        try:
            import metal_api
            
            project_data = metal_api.get_project(show)
            if project_data:
                if project_data.get("id"): metal_items.append(("*metal_show_id", " METAL Show ID", str(project_data.get("id"))))
                if project_data.get("status"): metal_items.append(("*metal_show_status", " METAL Show Status", str(project_data.get("status"))))
                
            seqs_data = metal_api.get_sequences(show)
            if seqs_data:
                seq_data = next((s for s in seqs_data if s.get("name") == seq), None)
                if seq_data:
                    if seq_data.get("id"): metal_items.append(("*metal_seq_id", " METAL Seq ID", str(seq_data.get("id"))))
                    if seq_data.get("status"): metal_items.append(("*metal_seq_status", " METAL Seq Status", str(seq_data.get("status"))))
                    if seq_data.get("description"): metal_items.append(("*metal_seq_desc", " METAL Seq Description", str(seq_data.get("description"))))
                    
            shots_data = metal_api.get_shots(show, seq)
            if shots_data:
                shot_data = next((s for s in shots_data if s.get("name") == shot), None)
                if shot_data:
                    if shot_data.get("id"): metal_items.append(("*metal_shot_id", " METAL Shot ID", str(shot_data.get("id"))))
                    if shot_data.get("status"): metal_items.append(("*metal_shot_status", " METAL Shot Status", str(shot_data.get("status"))))
                    if shot_data.get("description"): metal_items.append(("*metal_shot_desc", " METAL Shot Description", str(shot_data.get("description"))))
        except Exception as e:
            print(f"Pipeline Notice: Could not fetch metal_api info - {e}")
            
        all_items = []
        all_items.extend(metal_items)
        if info_dict:
            sorted_usd = sorted(info_dict.items(), key=lambda x: x[0].lower())
            for k, v in sorted_usd:
                all_items.append((k, humanize_key(k), v))
                
        if not all_items:
            self.lbl_source.setText(f"Source: {usda_path} (No parseable attributes found)")
            self.table.setSortingEnabled(True)
            self.table.blockSignals(False)
            return
            
        self.table.setRowCount(len(all_items))
        
        for row_idx, (raw_key, human_key, val_str) in enumerate(all_items):
            
            # Column 0: Property (with checkbox)
            item_key = QtWidgets.QTableWidgetItem(human_key)
            item_key.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsSelectable | QtCore.Qt.ItemIsUserCheckable)
            item_key.setCheckState(QtCore.Qt.Checked if self.cb_all.isChecked() else QtCore.Qt.Unchecked)
            item_key.setData(QtCore.Qt.UserRole, raw_key)
            item_key.setToolTip(f"Raw property: {raw_key}")
            
            # Column 1: Value
            item_val = QtWidgets.QTableWidgetItem(str(val_str))
            item_val.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsSelectable)
            item_val.setToolTip(str(val_str))
            
            self.table.setItem(row_idx, 0, item_key)
            self.table.setItem(row_idx, 1, item_val)
            
        self.table.setSortingEnabled(True)
        self.table.blockSignals(False)
        self.check_toggle_state()

    def on_all_clicked(self):
        target_state = self.cb_all.isChecked()
        check_val = QtCore.Qt.Checked if target_state else QtCore.Qt.Unchecked
        self.cb_all.setCheckState(check_val)
        
        self.table.blockSignals(True)
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item:
                item.setCheckState(check_val)
        self.table.blockSignals(False)

    def on_table_item_changed(self, item):
        if item and item.column() == 0:
            self.check_toggle_state()

    def check_toggle_state(self):
        row_count = self.table.rowCount()
        if row_count == 0:
            return
            
        checked_count = 0
        for row in range(row_count):
            item = self.table.item(row, 0)
            if item and item.checkState() == QtCore.Qt.Checked:
                checked_count += 1
                
        self.cb_all.blockSignals(True)
        if checked_count == row_count:
            self.cb_all.setCheckState(QtCore.Qt.Checked)
        elif checked_count == 0:
            self.cb_all.setCheckState(QtCore.Qt.Unchecked)
        else:
            self.cb_all.setCheckState(QtCore.Qt.PartiallyChecked)
        self.cb_all.blockSignals(False)

    def on_item_double_clicked(self, item):
        if item:
            text = item.text()
            QtWidgets.QApplication.clipboard().setText(text)
            self.lbl_source.setText(f"Copied to clipboard: {text}")

    def show_context_menu(self, pos):
        item = self.table.itemAt(pos)
        if not item:
            return
            
        menu = QtWidgets.QMenu(self.table)
        action_copy_cell = menu.addAction("Copy Cell Value")
        action_copy_row = menu.addAction("Copy Entire Row (Property: Value)")
        
        action = menu.exec_(self.table.viewport().mapToGlobal(pos))
        if action == action_copy_cell:
            QtWidgets.QApplication.clipboard().setText(item.text())
            self.lbl_source.setText(f"Copied to clipboard: {item.text()}")
        elif action == action_copy_row:
            row = item.row()
            item_key = self.table.item(row, 0)
            item_val = self.table.item(row, 1)
            if item_key and item_val:
                text = f"{item_key.text()}: {item_val.text()}"
                QtWidgets.QApplication.clipboard().setText(text)
                self.lbl_source.setText(f"Copied row to clipboard: {text}")

    def export_sticky_note(self):
        show = self.shot_context.get_show()
        seq = self.shot_context.get_seq()
        shot = self.shot_context.get_shot()
        
        selected_items = []
        for row in range(self.table.rowCount()):
            item_key = self.table.item(row, 0)
            item_val = self.table.item(row, 1)
            if item_key and item_key.checkState() == QtCore.Qt.Checked and item_val:
                selected_items.append((item_key.text(), item_val.text()))
                
        if not selected_items:
            nuke.message("No items checked for export! Please check at least one row.")
            return
            
        title = f"<b>[{show} / {seq} / {shot}] Shot Info</b>"
        lines = [title, "<hr>"]
        for k, v in selected_items:
            lines.append(f"<b>{k}:</b> {v}")
            
        note_text = "\n<br>".join(lines)
        
        try:
            note = nuke.createNode("StickyNote", inpanel=False)
            note["label"].setValue(note_text)
            if "note_font_size" in note.knobs():
                note["note_font_size"].setValue(16)
            print(f"Exported StickyNote with {len(selected_items)} properties.")
        except Exception as e:
            nuke.message(f"Error exporting StickyNote:\n{e}")


# Floating Window execution helper
zshot_info_window = None

def show_window():
    global zshot_info_window
    try:
        if zshot_info_window is not None:
            zshot_info_window.close()
            zshot_info_window.deleteLater()
    except Exception:
        pass
        
    parent = QtWidgets.QApplication.activeWindow() if nuke.GUI else None
    zshot_info_window = ZShotInfoPanel(parent)
    zshot_info_window.show()
