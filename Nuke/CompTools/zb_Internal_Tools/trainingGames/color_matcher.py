import sys
import random
import math
import json
import os
import datetime
import getpass

# -----------------------------------------------------------------------------
# COMPATIBILITY LAYERS
# -----------------------------------------------------------------------------
try:
    from PySide2 import QtCore, QtGui, QtWidgets
except ImportError:
    try:
        from PySide6 import QtCore, QtGui, QtWidgets
    except ImportError:
        try:
            from PySide import QtCore, QtGui
            QtWidgets = QtGui
        except ImportError:
            raise ImportError("PySide not found.")

try:
    import nuke
except ImportError:
    nuke = None 

# -----------------------------------------------------------------------------
# LEADERBOARD MANAGER
# -----------------------------------------------------------------------------
class LeaderboardManager:
    def __init__(self):
        # Renamed to specific filename to avoid conflicts
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        self.leaderboard_dir = os.path.join(base_dir, "Nuke_Data/training/leaderboards")
        
        # Ensure the directory exists before trying to use the file
        if not os.path.exists(self.leaderboard_dir):
            try:
                os.makedirs(self.leaderboard_dir)
            except OSError:
                pass # Handle permissions issues gracefully

        self.filepath = os.path.join(self.leaderboard_dir, "color_leaderboard.json")
        self.data = self._load_or_reset()

    def _get_current_monday(self):
        """Returns the date string (YYYY-MM-DD) of the Monday of the current week."""
        today = datetime.date.today()
        monday = today - datetime.timedelta(days=today.weekday())
        return monday.strftime("%Y-%m-%d")

    def _load_or_reset(self):
        """Loads data, checks if it's from this week. If not, resets."""
        current_monday = self._get_current_monday()
        default_data = {
            "week_start": current_monday,
            "Level 1": {},
            "Level 2": {}
        }

        if not os.path.exists(self.filepath):
            return default_data

        try:
            with open(self.filepath, 'r') as f:
                data = json.load(f)
            
            # Check for weekly reset
            if data.get("week_start") != current_monday:
                # It's a new week! Reset scores.
                return default_data
            
            return data
        except (ValueError, IOError):
            return default_data

    def save_data(self):
        try:
            with open(self.filepath, 'w') as f:
                json.dump(self.data, f, indent=4)
        except IOError:
            print("Color Matcher: Could not save leaderboard (Permission Error?)")

    def update_score(self, level_name, score):
        """Updates score if it's higher than the user's previous best."""
        user = getpass.getuser()
        
        # Ensure level key exists
        if level_name not in self.data:
            self.data[level_name] = {}
            
        current_high = self.data[level_name].get(user, 0.0)
        
        if score > current_high:
            self.data[level_name][user] = score
            self.save_data()
            return True # New high score
        return False

    def get_leaderboard(self, level_name):
        """Returns list of (user, score) sorted by score desc."""
        scores = self.data.get(level_name, {})
        # Sort by score descending
        return sorted(scores.items(), key=lambda item: item[1], reverse=True)

# -----------------------------------------------------------------------------
# CUSTOM WIDGETS
# -----------------------------------------------------------------------------
class ColorSwatch(QtWidgets.QWidget):
    def __init__(self, color=(128, 128, 128), label=""):
        super(ColorSwatch, self).__init__()
        self.color = color # Tuple (r, g, b) 0-255
        self.label_text = label
        self.setMinimumSize(150, 150)

    def set_color(self, r, g, b):
        self.color = (r, g, b)
        self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        r, g, b = self.color
        painter.fillRect(self.rect(), QtGui.QColor(r, g, b))
        painter.setPen(QtGui.QPen(QtGui.QColor(20, 20, 20), 4))
        painter.drawRect(self.rect())
        
        # Calculate luminance for text contrast
        lum = (0.299*r + 0.587*g + 0.114*b)
        painter.setPen(QtGui.QColor(255, 255, 255) if lum < 128 else QtGui.QColor(0, 0, 0))
        painter.setFont(QtGui.QFont("Arial", 12, QtGui.QFont.Bold))
        painter.drawText(self.rect(), QtCore.Qt.AlignCenter, self.label_text)

class LeaderboardWidget(QtWidgets.QWidget):
    def __init__(self, manager):
        super(LeaderboardWidget, self).__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        
        # Selector
        self.level_combo = QtWidgets.QComboBox()
        self.level_combo.addItems(["Level 1", "Level 2"])
        self.level_combo.currentIndexChanged.connect(self.refresh)
        layout.addWidget(QtWidgets.QLabel("Select Difficulty:"))
        layout.addWidget(self.level_combo)

        # Table
        self.table = QtWidgets.QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["Rank", "User", "Accuracy"])
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers) # Read only
        layout.addWidget(self.table)
        
        self.refresh()

    def refresh(self):
        # Reload data from disk to catch updates from other users
        self.manager.data = self.manager._load_or_reset()
        
        level_map = {0: "Level 1", 1: "Level 2"}
        level_name = level_map.get(self.level_combo.currentIndex(), "Level 1")
        
        scores = self.manager.get_leaderboard(level_name)
        
        self.table.setRowCount(len(scores))
        for i, (user, score) in enumerate(scores):
            self.table.setItem(i, 0, QtWidgets.QTableWidgetItem(str(i + 1)))
            self.table.setItem(i, 1, QtWidgets.QTableWidgetItem(user))
            self.table.setItem(i, 2, QtWidgets.QTableWidgetItem(f"{score:.2f}%"))

# -----------------------------------------------------------------------------
# MAIN GAME CLASS
# -----------------------------------------------------------------------------
class ColorMatcher(QtWidgets.QDialog):
    def __init__(self):
        super(ColorMatcher, self).__init__()
        
        self.setWindowTitle("Nuke Color Matcher")
        self.resize(550, 650)
        
        # State
        self.current_color = QtGui.QColor(128, 128, 128)
        self.target_rgb = (0, 0, 0)
        
        # Managers
        self.leaderboard_manager = LeaderboardManager()
        
        self.init_ui()
        self.start_new_round()

    def init_ui(self):
        self.main_layout = QtWidgets.QVBoxLayout(self)
        
        # --- TAB WIDGET ---
        self.tabs = QtWidgets.QTabWidget()
        self.main_layout.addWidget(self.tabs)
        
        # --- TAB 1: GAME ---
        self.game_widget = QtWidgets.QWidget()
        self.setup_game_ui()
        self.tabs.addTab(self.game_widget, "Play")
        
        # --- TAB 2: LEADERBOARD ---
        self.leaderboard_widget = LeaderboardWidget(self.leaderboard_manager)
        self.tabs.addTab(self.leaderboard_widget, "Leaderboard")
        
        # Connect tab change to refresh leaderboard
        self.tabs.currentChanged.connect(self.on_tab_changed)

    def on_tab_changed(self, index):
        if index == 1: # Leaderboard tab
            self.leaderboard_widget.refresh()

    def setup_game_ui(self):
        layout = QtWidgets.QVBoxLayout(self.game_widget)
        layout.setSpacing(10)

        # Difficulty
        diff_layout = QtWidgets.QHBoxLayout()
        diff_layout.addWidget(QtWidgets.QLabel("Difficulty:"))
        self.diff_combo = QtWidgets.QComboBox()
        self.diff_combo.addItems(["Level 1 (Standard)", "Level 2 (Hard - RGB Only)"])
        self.diff_combo.currentIndexChanged.connect(self.update_difficulty)
        diff_layout.addWidget(self.diff_combo)
        diff_layout.addStretch()
        layout.addLayout(diff_layout)

        # Swatches
        swatch_layout = QtWidgets.QHBoxLayout()
        self.target_swatch = ColorSwatch(label="TARGET")
        self.user_swatch = ColorSwatch(label="YOUR MATCH")
        swatch_layout.addWidget(self.target_swatch)
        swatch_layout.addWidget(self.user_swatch)
        layout.addLayout(swatch_layout)

        # Sliders
        self.sliders_layout = QtWidgets.QGridLayout()
        layout.addLayout(self.sliders_layout)
        
        row_idx = 0
        self.sl_red = self.create_slider("Red", row_idx, self.sliders_layout, self.on_rgb_change)
        row_idx += 1
        self.sl_green = self.create_slider("Green", row_idx, self.sliders_layout, self.on_rgb_change)
        row_idx += 1
        self.sl_blue = self.create_slider("Blue", row_idx, self.sliders_layout, self.on_rgb_change)
        row_idx += 1
        
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.HLine)
        sep.setFrameShadow(QtWidgets.QFrame.Sunken)
        self.sliders_layout.addWidget(sep, row_idx, 0, 1, 3)
        row_idx += 1

        self.sl_sat = self.create_slider("Saturation", row_idx, self.sliders_layout, self.on_hsv_change)
        row_idx += 1
        self.sl_val = self.create_slider("Intensity", row_idx, self.sliders_layout, self.on_hsv_change)
        
        # Controls
        layout.addStretch()
        
        # Score Label Group
        score_container = QtWidgets.QVBoxLayout()
        self.score_lbl = QtWidgets.QLabel("Match Accuracy: ???")
        self.score_lbl.setAlignment(QtCore.Qt.AlignCenter)
        self.score_lbl.setStyleSheet("font-size: 18px; font-weight: bold; color: #BBB;")
        
        self.details_lbl = QtWidgets.QLabel("")
        self.details_lbl.setAlignment(QtCore.Qt.AlignCenter)
        self.details_lbl.setStyleSheet("font-size: 12px; color: #888; font-family: Monospace;")
        
        score_container.addWidget(self.score_lbl)
        score_container.addWidget(self.details_lbl)
        layout.addLayout(score_container)

        btn_layout = QtWidgets.QHBoxLayout()
        self.check_btn = QtWidgets.QPushButton("Reveal / Check Score")
        self.check_btn.setMinimumHeight(40)
        self.check_btn.setStyleSheet("background-color: #444; color: white; font-weight: bold;")
        self.check_btn.clicked.connect(self.check_score)
        
        self.next_btn = QtWidgets.QPushButton("Reset")
        self.next_btn.setMinimumHeight(40)
        self.next_btn.setStyleSheet("background-color: #d48806; color: white; font-weight: bold;")
        self.next_btn.clicked.connect(self.start_new_round)
        self.next_btn.setEnabled(False) 

        btn_layout.addWidget(self.check_btn)
        btn_layout.addWidget(self.next_btn)
        layout.addLayout(btn_layout)

        if nuke:
            self.export_btn = QtWidgets.QPushButton("Export 'Your Match' to Grade Node")
            self.export_btn.clicked.connect(self.export_to_nuke)
            layout.addWidget(self.export_btn)

    def create_slider(self, label_text, row, layout, callback):
        lbl = QtWidgets.QLabel(label_text)
        layout.addWidget(lbl, row, 0)
        
        slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        slider.setRange(0, 255)
        slider.setValue(128)
        slider.valueChanged.connect(callback)
        layout.addWidget(slider, row, 1)
        
        val_lbl = QtWidgets.QLabel("0.500")
        val_lbl.setFixedWidth(50)
        val_lbl.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        layout.addWidget(val_lbl, row, 2)
        
        slider.val_label = val_lbl
        slider.text_label = lbl 
        return slider

    def update_difficulty(self, index):
        show_helpers = (index == 0)
        helper_sliders = ['sl_sat', 'sl_val']
        for name in helper_sliders:
            if hasattr(self, name):
                slider = getattr(self, name)
                slider.setVisible(show_helpers)
                slider.val_label.setVisible(show_helpers)
                slider.text_label.setVisible(show_helpers)
        self.start_new_round()

    def sync_ui(self):
        r, g, b, _ = self.current_color.getRgb()
        sliders_map = {'sl_red': r, 'sl_green': g, 'sl_blue': b}
        
        if hasattr(self, 'sl_sat'):
            sliders_map['sl_sat'] = self.current_color.hsvSaturation()
        if hasattr(self, 'sl_val'):
            sliders_map['sl_val'] = self.current_color.value()

        for attr_name, val in sliders_map.items():
            if hasattr(self, attr_name):
                slider = getattr(self, attr_name)
                slider.blockSignals(True)
                slider.setValue(val)
                float_val = val / 255.0
                slider.val_label.setText(f"{float_val:.3f}")
                slider.blockSignals(False)
        self.user_swatch.set_color(r, g, b)

    def on_rgb_change(self):
        r = self.sl_red.value()
        g = self.sl_green.value()
        b = self.sl_blue.value()
        self.current_color.setRgb(r, g, b)
        self.sync_ui()

    def on_hsv_change(self):
        h = self.current_color.hue()
        if h == -1: h = 0 
        s = 0; v = 0
        if hasattr(self, 'sl_sat'): s = self.sl_sat.value()
        if hasattr(self, 'sl_val'): v = self.sl_val.value()
        self.current_color.setHsv(h, s, v)
        self.sync_ui()

    def start_new_round(self):
        self.target_rgb = (random.randint(0, 255), random.randint(0, 255), random.randint(0, 255))
        self.target_swatch.set_color(*self.target_rgb)
        self.current_color.setRgb(128, 128, 128)
        self.sync_ui()
        self.score_lbl.setText("Match Accuracy: ???")
        self.details_lbl.setText("")
        self.check_btn.setEnabled(True)
        self.next_btn.setEnabled(False)
        self.check_btn.setStyleSheet("background-color: #444; color: white; font-weight: bold;")

    def check_score(self):
        r1, g1, b1 = self.target_rgb
        r2, g2, b2, _ = self.current_color.getRgb()
        
        max_dist = 441.67
        dist = math.sqrt((r1-r2)**2 + (g1-g2)**2 + (b1-b2)**2)
        accuracy = max(0, 100 - (dist / max_dist * 100))
        
        color_hex = "#FF4444" 
        if accuracy > 80: color_hex = "#FFAA00"
        if accuracy > 90: color_hex = "#88FF00" 
        if accuracy > 95: color_hex = "#00FF00"
        
        self.score_lbl.setText(f"Accuracy: {accuracy:.1f}%")
        self.score_lbl.setStyleSheet(f"font-size: 20px; font-weight: bold; color: {color_hex};")
        
        # Show RGB Details as floats (0.0 - 1.0)
        t_r, t_g, t_b = r1/255.0, g1/255.0, b1/255.0
        u_r, u_g, u_b = r2/255.0, g2/255.0, b2/255.0
        
        details = f"Target: ({t_r:.3f}, {t_g:.3f}, {t_b:.3f})  |  Yours: ({u_r:.3f}, {u_g:.3f}, {u_b:.3f})"
        self.details_lbl.setText(details)
        
        self.check_btn.setEnabled(False)
        self.next_btn.setEnabled(True)
        self.next_btn.setFocus()
        
        # --- Update Leaderboard ---
        diff_idx = self.diff_combo.currentIndex()
        level_map = {0: "Level 1", 1: "Level 2"}
        level_name = level_map.get(diff_idx, "Level 1")
        
        is_new_record = self.leaderboard_manager.update_score(level_name, accuracy)
        if is_new_record:
            self.score_lbl.setText(f"NEW WEEKLY HIGH SCORE! {accuracy:.1f}%")

    def export_to_nuke(self):
        if not nuke: return
        g = nuke.createNode("Grade")
        g['label'].setValue(f"Color Match\nAcc: {self.score_lbl.text()}")
        r = self.current_color.redF()
        g_val = self.current_color.greenF()
        b = self.current_color.blueF()
        g['multiply'].setValue([r, g_val, b, 1.0])

# -----------------------------------------------------------------------------
# RUNNER
# -----------------------------------------------------------------------------
def start_color_matcher():
    global color_matcher_instance
    try:
        color_matcher_instance.close()
    except:
        pass
    
    color_matcher_instance = ColorMatcher()
    color_matcher_instance.show()
    color_matcher_instance.raise_()
    color_matcher_instance.activateWindow()

if __name__ == "__main__":
    app = QtWidgets.QApplication.instance()
    if not app:
        app = QtWidgets.QApplication(sys.argv)
    start_color_matcher()
    if not nuke:
        app.exec_()