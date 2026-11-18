import os
import nuke
from PySide6 import QtWidgets, QtCore
import ctypes
import re
import time
import json

# main tool folder
MAIN_FOLDER = r"Q:\METAL\library\comp\Z_copy_data"
PINS_FILE = os.path.join(MAIN_FOLDER, ".pins.json")

def load_pins_metadata():
    if os.path.exists(PINS_FILE):
        try:
            with open(PINS_FILE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def save_pins_metadata(metadata):
    try:
        # Ensure MAIN_FOLDER exists
        if not os.path.exists(MAIN_FOLDER):
            os.makedirs(MAIN_FOLDER)
        with open(PINS_FILE, "w") as f:
            json.dump(metadata, f, indent=4)
    except Exception:
        pass



def get_friendly_username():
    """Get the friendly username on Windows, falling back to formatted env USERNAME."""
    username = os.environ.get("USERNAME", "user")
    try:
        # GetUserNameExW from secur32.dll
        # NameDisplay (3) gets the friendly display name
        GetUserNameEx = ctypes.windll.secur32.GetUserNameExW
        size = ctypes.c_ulong(256)
        buffer = ctypes.create_unicode_buffer(size.value)
        if GetUserNameEx(3, buffer, ctypes.byref(size)):
            friendly = buffer.value.strip()
            if friendly:
                return friendly
    except Exception:
        pass
    
    # Fallback to formatting USERNAME (e.g. "firstname.lastname" -> "Firstname Lastname")
    if username:
        parts = username.split('.')
        return " ".join([p.capitalize() for p in parts])
    return "User"

def sanitize_filename(filename):
    """Remove characters that are invalid in Windows filenames."""
    return re.sub(r'[\\/*?:"<>|]', "", filename)

def z_copy():
    """Copy selected nodes to the main folder as '<username> - <comment>.nk'."""
    selected = nuke.selectedNodes()
    if not selected:
        nuke.message("No nodes selected. Please select the nodes you want to copy.")
        return

    username = get_friendly_username()
    default_comment = "something"

    while True:
        # Prompt user for a comment with the default fill
        comment, ok = QtWidgets.QInputDialog.getText(
            None, "Copy Selected Nodes", "Enter a comment for the copied nodes:",
            QtWidgets.QLineEdit.Normal, default_comment
        )
        if not ok or not comment.strip():
            return

        comment = comment.strip()
        
        # Sanitize inputs for filename
        safe_comment = sanitize_filename(comment)
        safe_username = sanitize_filename(username)
        
        filename = f"{safe_username} - {safe_comment}.nk"
        filepath = os.path.join(MAIN_FOLDER, filename)
        
        # Check for overwrite
        if os.path.exists(filepath):
            confirm = nuke.ask(
                f"File '{filename}' already exists.\n\nDo you want to overwrite it?"
            )
            if not confirm:
                # Update default_comment to the current text and return to prompt
                default_comment = comment
                continue

        # Ensure MAIN_FOLDER exists
        if not os.path.exists(MAIN_FOLDER):
            try:
                os.makedirs(MAIN_FOLDER)
            except Exception as e:
                nuke.message(f"Failed to create directory {MAIN_FOLDER}:\n{str(e)}")
                return
                
        try:
            nuke.nodeCopy(filepath)
            print("Nodes successfully copied to:", filepath)
            break
        except Exception as e:
            nuke.message(f"Error copying nodes:\n{str(e)}")
            break

class ZCopyLoader(QtWidgets.QDialog):
    """Main dialog for zPaste asset loading."""
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Z Paste")
        self.resize(700, 500)
        self.setMinimumWidth(550)
        self.setMinimumHeight(400)
        self.layout = QtWidgets.QGridLayout()
        self.setLayout(self.layout)
        self.first_button = None
        self.build_ui()

    def keyPressEvent(self, event):
        """Close dialog on Escape key press."""
        if event.key() == QtCore.Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def get_nk_files(self, folder):
        """Get sorted list of .nk files from a folder."""
        if not folder or not os.path.exists(folder):
            return []
        files = [
            os.path.join(folder, f)
            for f in os.listdir(folder)
            if f.lower().endswith(".nk")
        ]
        files.sort(key=lambda x: os.path.getmtime(x), reverse=True)
        return files

    def clear_layout(self):
        """Remove all widgets from the layout."""
        while self.layout.count():
            item = self.layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def paste_file(self, filepath):
        """Load selected NK file into Nuke and close dialog."""
        nuke.nodePaste(filepath)
        self.close()

    def clean_old_files(self):
        """Delete files in MAIN_FOLDER that are older than 60 minutes based on pin logic."""
        if not os.path.exists(MAIN_FOLDER):
            return
        now = time.time()
        cutoff_duration = 60 * 60  # 60 minutes in seconds
        
        pins = load_pins_metadata()
        changed = False
        
        try:
            for f in os.listdir(MAIN_FOLDER):
                if f.lower().endswith(".nk"):
                    filepath = os.path.join(MAIN_FOLDER, f)
                    if os.path.isfile(filepath):
                        file_meta = pins.get(f, {})
                        if file_meta.get("pinned", False):
                            continue
                            
                        unpinned_time = file_meta.get("unpinned_time")
                        if unpinned_time is not None:
                            start_time = unpinned_time
                        else:
                            start_time = os.path.getmtime(filepath)
                            
                        if now - start_time > cutoff_duration:
                            try:
                                os.remove(filepath)
                                if f in pins:
                                    pins.pop(f)
                                    changed = True
                            except Exception:
                                pass
            if changed:
                save_pins_metadata(pins)
        except Exception:
            pass

    def build_ui(self):
        """Build the main UI with zPaste title, shot assets, and refresh button."""
        self.clean_old_files()
        self.clear_layout()
        self.first_button = None
        row = 0

        main_files = self.get_nk_files(MAIN_FOLDER)
        if main_files:
            title = QtWidgets.QLabel("zPaste")
            title.setStyleSheet("font-weight: bold;")
            self.layout.addWidget(title, row, 0, 1, 3)
            row += 1

            # Create Table Widget
            table = QtWidgets.QTableWidget()
            table.setColumnCount(4)
            table.setHorizontalHeaderLabels(["Username", "Comment", "Paste", "Pin"])
            table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Interactive)
            table.setRowCount(len(main_files))
            table.setMinimumHeight(200)
            table.setAlternatingRowColors(True)
            table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
            
            # Set proportional column widths (paste and pin half size, username and comment double size)
            table.setColumnWidth(0, 160)  # Username
            table.setColumnWidth(1, 320)  # Comment
            table.setColumnWidth(2, 80)   # Paste
            table.setColumnWidth(3, 80)   # Pin

            pins = load_pins_metadata()
            for idx, filepath in enumerate(main_files):
                filename = os.path.basename(filepath)
                basename = os.path.splitext(filename)[0]
                if " - " in basename:
                    parts = basename.split(" - ", 1)
                    user = parts[0]
                    comm = parts[1]
                else:
                    user = "Unknown"
                    comm = basename
                
                # Username Item
                user_item = QtWidgets.QTableWidgetItem(user)
                user_item.setFlags(user_item.flags() ^ QtCore.Qt.ItemIsEditable)
                table.setItem(idx, 0, user_item)
                
                # Comment Item
                comm_item = QtWidgets.QTableWidgetItem(comm)
                comm_item.setFlags(comm_item.flags() ^ QtCore.Qt.ItemIsEditable)
                table.setItem(idx, 1, comm_item)
                
                # Paste Button
                paste_btn = QtWidgets.QPushButton("Paste")
                paste_btn.clicked.connect(lambda checked=False, fp=filepath: self.paste_file(fp))
                table.setCellWidget(idx, 2, paste_btn)
                if idx == 0:
                    paste_btn.setDefault(True)
                    paste_btn.setFocus()
                
                # Pin Button
                is_pinned = pins.get(filename, {}).get("pinned", False)
                pin_btn = QtWidgets.QPushButton("Pinned" if is_pinned else "Pin")
                pin_btn.setCheckable(True)
                pin_btn.setChecked(is_pinned)
                
                def make_toggle_pin(fn, btn):
                    def toggle_pin():
                        p = load_pins_metadata()
                        now_pinned = btn.isChecked()
                        if fn not in p:
                            p[fn] = {}
                        p[fn]["pinned"] = now_pinned
                        if now_pinned:
                            p[fn].pop("unpinned_time", None)
                            btn.setText("Pinned")
                        else:
                            p[fn]["unpinned_time"] = time.time()
                            btn.setText("Pin")
                        save_pins_metadata(p)
                    return toggle_pin
                
                pin_btn.clicked.connect(make_toggle_pin(filename, pin_btn))
                table.setCellWidget(idx, 3, pin_btn)

            self.layout.addWidget(table, row, 0, 1, 3)
            row += 1



        refresh = QtWidgets.QPushButton("Refresh")
        refresh.clicked.connect(self.build_ui)
        self.layout.addWidget(refresh, row, 0, 1, 3)

# Launch
def z_paste():
    global z_paste_dialog
    try:
        z_paste_dialog.close()
    except Exception:
        pass
    z_paste_dialog = ZCopyLoader()
    z_paste_dialog.show()



