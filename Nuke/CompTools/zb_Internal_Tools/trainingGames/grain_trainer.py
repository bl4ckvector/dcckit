import sys
import random
import json
import os
import datetime
import getpass
import math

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
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        self.leaderboard_dir = os.path.join(base_dir, "Nuke_Data/training/leaderboards")
        
        if not os.path.exists(self.leaderboard_dir):
            try:
                os.makedirs(self.leaderboard_dir)
            except OSError:
                pass

        self.filepath = os.path.join(self.leaderboard_dir, "grain_leaderboard.json")
        self.data = self._load_or_reset()

    def _get_current_monday(self):
        today = datetime.date.today()
        monday = today - datetime.timedelta(days=today.weekday())
        return monday.strftime("%Y-%m-%d")

    def _load_or_reset(self):
        current_monday = self._get_current_monday()
        default_data = {
            "week_start": current_monday,
            "Standard": {} 
        }

        if not os.path.exists(self.filepath):
            return default_data

        try:
            with open(self.filepath, 'r') as f:
                data = json.load(f)
            if data.get("week_start") != current_monday:
                return default_data
            return data
        except:
            return default_data

    def save_data(self):
        try:
            with open(self.filepath, 'w') as f:
                json.dump(self.data, f, indent=4)
        except:
            pass

    def update_score(self, score):
        user = getpass.getuser()
        current_high = self.data["Standard"].get(user, 0.0)
        # Higher accuracy is better
        if score > current_high:
            self.data["Standard"][user] = score
            self.save_data()
            return True
        return False

    def get_leaderboard(self):
        scores = self.data.get("Standard", {})
        return sorted(scores.items(), key=lambda item: item[1], reverse=True)

# -----------------------------------------------------------------------------
# NOISE ENGINE
# -----------------------------------------------------------------------------
class NoiseTileGenerator:
    """Creates a base noise tile efficiently using byte arrays."""
    _shared_tile = None

    @classmethod
    def get_tile(cls):
        if cls._shared_tile is None:
            size = 256
            # Generate random bytes
            raw_data = os.urandom(size * size)
            # Create QImage from data
            img = QtGui.QImage(raw_data, size, size, QtGui.QImage.Format_Grayscale8)
            # Convert to Pixmap for fast drawing
            cls._shared_tile = QtGui.QPixmap.fromImage(img)
        return cls._shared_tile

class GrainDisplay(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super(GrainDisplay, self).__init__(parent)
        self.setMinimumSize(250, 250)
        self.tile = NoiseTileGenerator.get_tile()
        self.view_mode = 'RGB' # Can be 'R', 'G', 'B', or 'RGB'
        
        # Grain Parameters (0.0 to 1.0)
        self.params = {
            'r_amt': 0.0, 'r_size': 0.5,
            'g_amt': 0.0, 'g_size': 0.5,
            'b_amt': 0.0, 'b_size': 0.5
        }

    def set_params(self, params):
        self.params = params.copy()
        self.update()

    def set_view_mode(self, mode):
        self.view_mode = mode
        self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform) # Essential for grain scaling
        
        # 1. Fill Background (Mid Grey)
        painter.fillRect(self.rect(), QtGui.QColor(128, 128, 128))
        
        # 2. Draw Channels
        # We use Overlay mode to simulate grain addition without clamping too hard
        painter.setCompositionMode(QtGui.QPainter.CompositionMode_Overlay)
        
        if self.view_mode == 'RGB':
            # Draw Red Grain
            self._draw_channel(painter, QtGui.QColor(255, 0, 0), self.params['r_amt'], self.params['r_size'])
            # Draw Green Grain
            self._draw_channel(painter, QtGui.QColor(0, 255, 0), self.params['g_amt'], self.params['g_size'])
            # Draw Blue Grain
            self._draw_channel(painter, QtGui.QColor(0, 0, 255), self.params['b_amt'], self.params['b_size'])
            
            # Draw View Label
            self._draw_label(painter, "RGB")
            
        elif self.view_mode == 'R':
            # Draw Red as Grayscale
            self._draw_channel(painter, None, self.params['r_amt'], self.params['r_size'], is_gray=True)
            self._draw_label(painter, "RED CHANNEL")
            
        elif self.view_mode == 'G':
            # Draw Green as Grayscale
            self._draw_channel(painter, None, self.params['g_amt'], self.params['g_size'], is_gray=True)
            self._draw_label(painter, "GREEN CHANNEL")
            
        elif self.view_mode == 'B':
            # Draw Blue as Grayscale
            self._draw_channel(painter, None, self.params['b_amt'], self.params['b_size'], is_gray=True)
            self._draw_label(painter, "BLUE CHANNEL")

    def _draw_label(self, painter, text):
        painter.setCompositionMode(QtGui.QPainter.CompositionMode_SourceOver)
        painter.setPen(QtGui.QColor(255, 255, 0))
        painter.setFont(QtGui.QFont("Arial", 10, QtGui.QFont.Bold))
        painter.drawText(10, 20, text)

    def _draw_channel(self, painter, color, amount, size, is_gray=False):
        if amount <= 0.01:
            return

        # Boost amount slightly to make it visible
        # Note: Opacity only goes to 1.0 (255)
        
        # Calculate transform for size
        # Size 0.0 = Tiny (0.5 scale), Size 1.0 = Big (4.0 scale)
        scale = 0.5 + (size * 3.5)
        transform = QtGui.QTransform()
        transform.scale(scale, scale)
        
        painter.save()
        painter.setOpacity(amount)
        
        if is_gray:
            tile = self.tile
        else:
            tile = NoiseTileGenerator.get_colored_tile(color)
        
        brush = QtGui.QBrush(tile)
        brush.setTransform(transform)
        painter.setBrush(brush)
        painter.setPen(QtCore.Qt.NoPen)
        
        painter.drawRect(self.rect())
        painter.restore()

# Extend Generator for colors
def get_colored_tile(cls, color):
    key = (color.red(), color.green(), color.blue())
    if not hasattr(cls, '_color_cache'):
        cls._color_cache = {}
    
    if key not in cls._color_cache:
        # Create colored version
        base = cls.get_tile().toImage() # Grayscale
        
        result = QtGui.QImage(base.size(), QtGui.QImage.Format_ARGB32_Premultiplied)
        result.fill(color) # Fill with pure Red/Green/Blue
        
        # Copy gray noise into Alpha channel
        painter = QtGui.QPainter(result)
        painter.setCompositionMode(QtGui.QPainter.CompositionMode_DestinationIn) # Alpha mask
        painter.drawImage(0, 0, base)
        painter.end()
        
        cls._color_cache[key] = QtGui.QPixmap.fromImage(result)
        
    return cls._color_cache[key]

# Monkey patch the class method in
NoiseTileGenerator.get_colored_tile = classmethod(get_colored_tile)

# -----------------------------------------------------------------------------
# MAIN DIALOG
# -----------------------------------------------------------------------------
class GrainTrainerDialog(QtWidgets.QDialog):
    def __init__(self):
        super(GrainTrainerDialog, self).__init__()
        self.setWindowTitle("Grain Trainer")
        self.resize(1000, 600)
        
        self.leaderboard = LeaderboardManager()
        
        self.target_params = {}
        self.user_params = {
            'r_amt': 0.0, 'r_size': 0.5,
            'g_amt': 0.0, 'g_size': 0.5,
            'b_amt': 0.0, 'b_size': 0.5
        }
        
        self.init_ui()
        self.start_new_round()

    def init_ui(self):
        main_layout = QtWidgets.QHBoxLayout(self)
        
        # --- LEFT: VIEWPORTS ---
        view_layout = QtWidgets.QVBoxLayout()
        
        # Viewports Row
        vp_row = QtWidgets.QHBoxLayout()
        
        # Target
        t_group = QtWidgets.QGroupBox("Target Plate")
        t_layout = QtWidgets.QVBoxLayout(t_group)
        self.target_display = GrainDisplay()
        t_layout.addWidget(self.target_display)
        vp_row.addWidget(t_group)
        
        # User
        u_group = QtWidgets.QGroupBox("Your Match")
        u_layout = QtWidgets.QVBoxLayout(u_group)
        self.user_display = GrainDisplay()
        u_layout.addWidget(self.user_display)
        vp_row.addWidget(u_group)
        
        view_layout.addLayout(vp_row, 2)
        
        # --- SLIDERS ---
        controls_group = QtWidgets.QGroupBox("Grain Controls")
        controls_layout = QtWidgets.QGridLayout(controls_group)
        
        self.sliders = {}
        
        # Helper to make slider
        def add_control(label, key, row, col_start, color_style):
            lbl = QtWidgets.QLabel(label)
            lbl.setStyleSheet(f"color: {color_style}; font-weight: bold;")
            controls_layout.addWidget(lbl, row, col_start)
            
            slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
            slider.setRange(0, 100)
            slider.setValue(50 if 'size' in key else 0)
            slider.valueChanged.connect(lambda v: self.update_grain(key, v))
            controls_layout.addWidget(slider, row, col_start+1)
            
            self.sliders[key] = slider

        # Red
        add_control("Red Intensity", "r_amt", 0, 0, "#FF4444")
        add_control("Red Size", "r_size", 0, 2, "#FF4444")
        
        # Green
        add_control("Green Intensity", "g_amt", 1, 0, "#44FF44")
        add_control("Green Size", "g_size", 1, 2, "#44FF44")
        
        # Blue
        add_control("Blue Intensity", "b_amt", 2, 0, "#4488FF")
        add_control("Blue Size", "b_size", 2, 2, "#4488FF")
        
        view_layout.addWidget(controls_group, 0)
        
        # --- CHECK BUTTON ---
        self.check_btn = QtWidgets.QPushButton("CHECK MATCH")
        self.check_btn.setMinimumHeight(50)
        self.check_btn.setStyleSheet("background-color: #d48806; color: white; font-weight: bold; font-size: 16px;")
        self.check_btn.clicked.connect(self.check_match)
        view_layout.addWidget(self.check_btn)
        
        main_layout.addLayout(view_layout, 3)
        
        # --- RIGHT: SIDEBAR ---
        side_layout = QtWidgets.QVBoxLayout()
        side_layout.addWidget(QtWidgets.QLabel("<b>INSTRUCTIONS</b>"))
        help_txt = QtWidgets.QLabel("Match the grain structure of the\nTarget Plate.\n\nShortcuts:\n'R', 'G', 'B': View Channel\n'A': View RGB (All)")
        help_txt.setStyleSheet("color: #AAA;")
        side_layout.addWidget(help_txt)
        
        self.next_btn = QtWidgets.QPushButton("Next Round")
        self.next_btn.clicked.connect(self.start_new_round)
        self.next_btn.setEnabled(False)
        side_layout.addWidget(self.next_btn)
        
        side_layout.addSpacing(20)
        side_layout.addWidget(QtWidgets.QLabel("<b>WEEKLY LEADERS</b>"))
        self.lb_list = QtWidgets.QListWidget()
        self.lb_list.setFocusPolicy(QtCore.Qt.NoFocus)
        side_layout.addWidget(self.lb_list)
        self.refresh_leaderboard()
        
        main_layout.addLayout(side_layout, 1)

    def keyPressEvent(self, event):
        key = event.key()
        mode = None
        if key == QtCore.Qt.Key_R: mode = 'R'
        elif key == QtCore.Qt.Key_G: mode = 'G'
        elif key == QtCore.Qt.Key_B: mode = 'B'
        elif key == QtCore.Qt.Key_A: mode = 'RGB' # A for All/RGB reset
        
        if mode:
            self.target_display.set_view_mode(mode)
            self.user_display.set_view_mode(mode)

    def update_grain(self, key, value):
        # Convert 0-100 to 0.0-1.0
        float_val = value / 100.0
        self.user_params[key] = float_val
        self.user_display.set_params(self.user_params)

    def start_new_round(self):
        # Generate random target
        self.target_params = {
            'r_amt': random.uniform(0.1, 0.6), 'r_size': random.uniform(0.0, 1.0),
            'g_amt': random.uniform(0.1, 0.6), 'g_size': random.uniform(0.0, 1.0),
            'b_amt': random.uniform(0.1, 0.6), 'b_size': random.uniform(0.0, 1.0)
        }
        self.target_display.set_params(self.target_params)
        
        # Reset User
        self.user_params = {k: (0.5 if 'size' in k else 0.0) for k in self.target_params}
        for k, v in self.user_params.items():
            self.sliders[k].blockSignals(True)
            self.sliders[k].setValue(int(v * 100))
            self.sliders[k].blockSignals(False)
        self.user_display.set_params(self.user_params)
        
        # Reset View to RGB
        self.target_display.set_view_mode('RGB')
        self.user_display.set_view_mode('RGB')
        
        self.check_btn.setEnabled(True)
        self.next_btn.setEnabled(False)
        self.check_btn.setStyleSheet("background-color: #d48806; color: white; font-weight: bold; font-size: 16px;")
        self.check_btn.setText("CHECK MATCH")

    def check_match(self):
        # Calculate Difference
        total_diff = 0.0
        
        # Weighted difference: Intensity matters more than size visually
        w_amt = 1.0
        w_size = 0.5
        
        for char in ['r', 'g', 'b']:
            diff_amt = abs(self.target_params[f'{char}_amt'] - self.user_params[f'{char}_amt'])
            diff_size = abs(self.target_params[f'{char}_size'] - self.user_params[f'{char}_size'])
            total_diff += (diff_amt * w_amt) + (diff_size * w_size)
        
        # Normalize score
        # Max possible diff roughly 3 * (1.0 + 0.5) = 4.5
        # Let's say anything below 0.1 total diff is 100%
        
        score_raw = max(0, 1.0 - (total_diff / 1.5)) # Steep curve
        accuracy = score_raw * 100.0
        
        # Display Result
        if accuracy > 90:
            color = "#00FF00"
            msg = "Excellent Match!"
        elif accuracy > 70:
            color = "#FFAA00"
            msg = "Good Match"
        else:
            color = "#FF4444"
            msg = "Needs Improvement"
            
        self.check_btn.setText(f"{msg} ({accuracy:.1f}%)")
        self.check_btn.setStyleSheet(f"background-color: {color}; color: black; font-weight: bold; font-size: 16px;")
        self.check_btn.setEnabled(False)
        self.next_btn.setEnabled(True)
        
        # Update Leaderboard
        is_high = self.leaderboard.update_score(accuracy)
        self.refresh_leaderboard()
        if is_high:
            QtWidgets.QMessageBox.information(self, "New Record", f"New Personal Best: {accuracy:.1f}%")

    def refresh_leaderboard(self):
        self.lb_list.clear()
        data = self.leaderboard.get_leaderboard()
        for i, (user, score) in enumerate(data[:10]):
            self.lb_list.addItem(f"{i+1}. {user}: {score:.1f}%")

# -----------------------------------------------------------------------------
# RUNNER
# -----------------------------------------------------------------------------
def start_grain_trainer():
    global grain_trainer_instance
    try:
        grain_trainer_instance.close()
    except:
        pass
    
    grain_trainer_instance = GrainTrainerDialog()
    grain_trainer_instance.show()
    grain_trainer_instance.raise_()
    grain_trainer_instance.activateWindow()

if __name__ == "__main__":
    app = QtWidgets.QApplication.instance()
    if not app:
        app = QtWidgets.QApplication(sys.argv)
    start_grain_trainer()
    if not nuke:
        app.exec_()