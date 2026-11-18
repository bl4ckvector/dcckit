import nuke
import os
import json
import re

try:
    from PySide6 import QtWidgets, QtCore, QtGui
except ImportError:
    try:
        from PySide2 import QtWidgets, QtCore, QtGui
    except ImportError:
        # Fallback to Nuke's internal Qt
        from nuke.Qt import QtWidgets, QtCore, QtGui

# -------------------------------------------------------------
# FUNCTION DEFINE FOR JSON
# -------------------------------------------------------------
def load_dimatte_data():
    show_json_path = r"Q:\METAL\projects\A6\meta\nukeCompData\DIMatte_Main.json"    
    seq_json_path = r"Q:\METAL\projects\A6\meta\nukeCompData\DIMatte_Seq.json"

    with open(show_json_path,"r") as file:
        show_data = json.load(file)

    with open(seq_json_path,"r") as file:
        seq_data = json.load(file)
        
        show_data.update(seq_data)
        return show_data

# -------------------------------------------------------------
# USER SETTINGS
# -------------------------------------------------------------

DIMATTE_DATA = load_dimatte_data()

CHANNEL_LIST = ["red", "green", "blue"]


# -------------------------------------------------------------
# DYNAMIC POPUP MENU CLASS
# -------------------------------------------------------------

class DynamicPopupWindow(QtWidgets.QDialog):
    """
    A persistent, data-driven popup window.
    Displays items in a grid layout (3 items per row).
    """
    def __init__(self, title="DImattes", parent=None):
        super(DynamicPopupWindow, self).__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlags(QtCore.Qt.WindowStaysOnTopHint | QtCore.Qt.Tool) # | QtCore.Qt.FramelessWindowHint
       # self.apply_style()
        self.init_ui()

    def apply_style(self):
        """Apply a sleek, dark Nuke-style aesthetic."""
        self.setStyleSheet("""
            DynamicPopupWindow {
                background-color: #282828;
                border: 2px solid #111;
                border-radius: 4px;
            }
            QLabel#Title {
                color: #aaa;
                font-weight: bold;
                padding: 5px;
                background-color: #1a1a1a;
            }
            QPushButton {
                background-color: #333;
                border: 1px solid #444;
                color: #ccc;
                padding: 8px;
                border-radius: 2px;
                min-width: 80px;
            }
            QPushButton:hover {
                background-color: #444;
                border: 1px solid #666;
                color: white;
            }
            QPushButton#CloseBtn {
                background-color: #442222;
                border: 1px solid #553333;
            }
            QPushButton#CloseBtn:hover {
                background-color: #663333;
            }
            QLabel#CategoryHeader {
                color: #ff9d00;
                font-size: 11px;
                font-weight: bold;
                padding-top: 10px;
                background: transparent;
            }
        """)

    def init_ui(self):
        self.main_layout = QtWidgets.QVBoxLayout(self)
        self.main_layout.setContentsMargins(10, 5, 10, 10)
        self.main_layout.setSpacing(10)

        # Holdout button at the top
        self.holdout_btn = QtWidgets.QPushButton("Holdout")
        self.holdout_btn.setObjectName("HoldoutBtn")
        self.holdout_btn.setStyleSheet("""
            QPushButton#HoldoutBtn {
                background-color: #2b4c6b;
                border: 1px solid #3c6a9c;
                color: white;
                font-weight: bold;
                padding: 10px;
                border-radius: 4px;
                margin-bottom: 5px;
            }
            QPushButton#HoldoutBtn:hover {
                background-color: #3c6a9c;
            }
            QPushButton#HoldoutBtn:disabled {
                background-color: #333;
                color: #777;
                border: 1px solid #444;
            }
        """)
        self.holdout_btn.clicked.connect(self.create_holdout)
        self.main_layout.addWidget(self.holdout_btn)
        
        # Add a timer to update the button text based on selection
        self.update_timer = QtCore.QTimer(self)
        self.update_timer.timeout.connect(self.update_holdout_btn)
        self.update_timer.start(2000) # update every 2000ms

        # Header
#        header = QtWidgets.QLabel(self.windowTitle())
#        header.setObjectName("Title")
#        header.setAlignment(QtCore.Qt.AlignCenter)
#        self.main_layout.addWidget(header)

        # Grid for items
        self.grid_layout = QtWidgets.QGridLayout()
        self.grid_layout.setSpacing(6)
        self.main_layout.addLayout(self.grid_layout)

        # Close button at the bottom
        self.close_btn = QtWidgets.QPushButton("Close")
        self.close_btn.setObjectName("CloseBtn")
        self.close_btn.clicked.connect(self.close)
        self.main_layout.addWidget(self.close_btn)

    def update_holdout_btn(self):
        asset_name = get_holdout_asset_name()
        if asset_name:
            self.holdout_btn.setText(f"{asset_name}_holdout")
            self.holdout_btn.setEnabled(True)
            self.current_holdout_asset = asset_name
        else:
            self.holdout_btn.setText("Holdout: No valid asset selected")
            self.holdout_btn.setEnabled(False)
            self.current_holdout_asset = None

    def create_holdout(self):
        if hasattr(self, 'current_holdout_asset') and self.current_holdout_asset:
            layer_name = f"{self.current_holdout_asset}_holdout"
            create_holdout_shuffle(layer_name)

    def set_items(self, data, callback=None):
        """Populate the grid with categories and buttons."""
        self.update_holdout_btn() # Initial check for holdout button
        # Clear existing
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        current_row = 0
        col_count = 5

        for category, items in data.items():
            # Add Category Header
            header = QtWidgets.QLabel(category.upper())
            header.setObjectName("CategoryHeader")
            self.grid_layout.addWidget(header, current_row, 0, 1, col_count)
            current_row += 1

            # Add Items in 3-column grid
            for index, item in enumerate(items):
                label = item.get("label") if isinstance(item, dict) else item
                icon_path = item.get("icon") if isinstance(item, dict) else None
                specific_cmd = item.get("cmd") if isinstance(item, dict) else None
                
                btn = QtWidgets.QPushButton(label)
                if icon_path:
                    btn.setIcon(QtGui.QIcon(icon_path))

                def create_handler(l=label, s=specific_cmd):
                    def handler():
                        if s: s()
                        elif callback: callback(l)
                    return handler

                btn.clicked.connect(create_handler())
                
                row_offset = index // col_count
                col = index % col_count
                self.grid_layout.addWidget(btn, current_row + row_offset, col)
            
            # Update current_row for next category
            current_row += (len(items) + col_count - 1) // col_count

    @classmethod
    def show_window(cls, items, callback=None, title="Popup"):
        """Show the window at the cursor position."""
        parent = QtWidgets.QApplication.activeWindow()
        win = cls(title, parent)
        win.set_items(items, callback)
        
        # Position at cursor
        pos = QtGui.QCursor.pos()
        win.move(pos.x() - win.width() // 2, pos.y() - 10)
        win.show()
        return win




# -------------------------------------------------------------
# HOLDOUT LOGIC
# -------------------------------------------------------------

def get_holdout_asset_name():
    try:
        nodes = nuke.selectedNodes()
        if not nodes:
            return None
        node = nodes[0]
    except Exception:
        return None
        
    file_path = ""
    if "file" in node.knobs():
        file_path = node.knob("file").value()
    elif "base_path" in node.knobs():
        file_path = node.knob("base_path").value()
        
    if not file_path:
        return None
        
    parts = [p for p in file_path.replace('\\', '/').split("/") if p]
    
    # We look for a part that is v### and the part before it.
    for i in range(len(parts) - 1, 0, -1):
        if re.match(r'^v\d{3}$', parts[i], re.IGNORECASE):
            asset_name = parts[i-1]
            if re.search(r'_[0-9]+$', asset_name):
                return asset_name
    return None

def create_holdout_shuffle(layer_name):
    # build full channel name for alpha only
    channels = [f"{layer_name}.alpha"]

    # create layer if missing
    if layer_name not in nuke.layers():
        nuke.Layer(layer_name, channels)

    # create Remove node to keep rgba before the shuffle
    remove_node = nuke.createNode("Remove", inpanel=False)
    remove_node["operation"].setValue("keep")
    remove_node["channels"].setValue("rgba")

    # create node using native Nuke behavior (will be connected to the Remove node)
    shuffle = nuke.createNode("Shuffle2", inpanel=False)

    shuffle.setName("Holdout_" + shuffle.name())

    shuffle["in1"].setValue("rgba")
    shuffle["out1"].setValue(layer_name)
    shuffle["label"].setValue("[value out1]")

    # mapping rgba.alpha → layer_name.alpha
    mapping = f"1 rgba.alpha 0 3 {layer_name}.alpha 0 0"

    shuffle["mappings"].fromScript(mapping)

# -------------------------------------------------------------
# CREATE DIMATTE SHUFFLE
# -------------------------------------------------------------

def create_dimatte_shuffle(layer_name):

    # build full channel names
    channels = [f"{layer_name}.{c}" for c in CHANNEL_LIST]

    # create layer if missing
    if layer_name not in nuke.layers():
        nuke.Layer(layer_name, channels)

    # create node using native Nuke behavior
    shuffle = nuke.createNode("Shuffle2", inpanel=False)

    # prefix the existing node name
    shuffle.setName("DIMatte_" + shuffle.name())

    shuffle["in1"].setValue("alpha")
    shuffle["out1"].setValue(layer_name)
    shuffle["label"].setValue("[value out1]")

    # mapping alpha → first channel
    target = CHANNEL_LIST[0]

    if len(CHANNEL_LIST) >= 3:
        mapping = (
            f"3 black -1 -1 {layer_name}.{CHANNEL_LIST[1]} 0 1 "
            f"black -1 -1 {layer_name}.{CHANNEL_LIST[2]} 0 2 "
            f"rgba.alpha 0 0 {layer_name}.{target} 0 0"
        )
    else:
        mapping = f"rgba.alpha 0 0 {layer_name}.{target} 0 0"

    shuffle["mappings"].fromScript(mapping)


# -------------------------------------------------------------
# BUILD MENU
# -------------------------------------------------------------

def build_dimatte_menu():

    dimatte_menu = nuke.menu("Nodes").addMenu("Channel/DImattes", icon = 'Shuffle.png')

    for category, items in DIMATTE_DATA.items():
        # Create a sub-menu for each category
        category_menu = dimatte_menu.addMenu(category)
        
        for layer in items:
            category_menu.addCommand(
                layer,
                lambda l=layer: create_dimatte_shuffle(l)
            )


# -------------------------------------------------------------
# RUN POPUP
# -------------------------------------------------------------

# Global variable to hold reference and prevent garbage collection
_DIMATTE_WINDOW = None

def show_dimatte_popup():
    """Trigger the dynamic popup window for DIMattes."""
    global _DIMATTE_WINDOW
    _DIMATTE_WINDOW = DynamicPopupWindow.show_window(
        items=DIMATTE_DATA, 
        callback=create_dimatte_shuffle, 
        title="DImattes"
    )


build_dimatte_menu()
nuke_menu = nuke.menu("Nuke")
nuke_menu.addCommand("ZebuFX/DIMattes", show_dimatte_popup, icon = 'Shuffle.png')
