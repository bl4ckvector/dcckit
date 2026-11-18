import sys
import random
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
# DATA: NUKE SHORTCUTS & COLORS
# -----------------------------------------------------------------------------
# Format: KEY: (NodeName, R, G, B)
# Using standard Nuke default colors roughly
SHORTCUT_DATA = {
    'G': ('Grade', 100, 150, 255),       # Blueish
    'B': ('Blur', 220, 100, 100),        # Reddish
    'M': ('Merge', 70, 70, 150),         # Dark Blue
    'T': ('Transform', 180, 100, 180),   # Purple
    'C': ('ColorCorrect', 100, 150, 255),# Blueish
    'R': ('Read', 50, 50, 50),           # Grey
    'W': ('Write', 200, 200, 100),       # Yellow
    'O': ('Roto', 200, 100, 50),         # Orange
    'K': ('Copy', 70, 150, 70),          # Green
    '.': ('Dot', 150, 150, 150),         # Grey
    'P': ('RotoPaint', 150, 100, 100)      # Brownish
}

KEYS_LIST = list(SHORTCUT_DATA.keys())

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

        self.filepath = os.path.join(self.leaderboard_dir, "hotkey_leaderboard.json")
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
        current_high = self.data["Standard"].get(user, 0)
        if score > current_high:
            self.data["Standard"][user] = score
            self.save_data()
            return True
        return False

    def get_leaderboard(self):
        scores = self.data.get("Standard", {})
        return sorted(scores.items(), key=lambda item: item[1], reverse=True)

# -----------------------------------------------------------------------------
# GAME WIDGET
# -----------------------------------------------------------------------------
class FallingNode:
    def __init__(self, key, x, start_y=-50):
        self.key = key
        self.name = SHORTCUT_DATA[key][0]
        self.color = QtGui.QColor(*SHORTCUT_DATA[key][1:])
        self.x = x
        self.y = start_y
        self.width = 60
        self.height = 30
        self.active = True

class HotkeyGameWidget(QtWidgets.QWidget):
    gameInfo = QtCore.Signal(int, int) # Score, Lives
    gameOver = QtCore.Signal(int)      # Final Score

    def __init__(self, parent=None):
        super(HotkeyGameWidget, self).__init__(parent)
        self.setFocusPolicy(QtCore.Qt.StrongFocus)
        self.timer = QtCore.QBasicTimer()
        
        self.nodes = []
        self.score = 0
        self.lives = 3
        self.speed = 2.0
        self.spawn_rate = 60 # Frames between spawns
        self.frame_count = 0
        self.is_running = False
        self.is_paused = False
        
        # Geometry
        self.target_y = 0 # Calculated in paint event

    def start_game(self):
        self.nodes = []
        self.score = 0
        self.lives = 5
        self.speed = 2.5
        self.spawn_rate = 60
        self.frame_count = 0
        self.is_running = True
        self.is_paused = False
        
        self.timer.start(16, self) # ~60 FPS
        self.gameInfo.emit(self.score, self.lives)
        self.setFocus()
        self.update()

    def stop_game(self):
        self.is_running = False
        self.timer.stop()

    def toggle_pause(self):
        if not self.is_running:
            return
            
        if self.is_paused:
            # Resume
            self.timer.start(16, self)
            self.is_paused = False
        else:
            # Pause
            self.timer.stop()
            self.is_paused = True
        
        self.update()
        return self.is_paused

    def timerEvent(self, event):
        if not self.is_running:
            return

        # Spawning Logic
        self.frame_count += 1
        if self.frame_count >= self.spawn_rate:
            self.frame_count = 0
            self.spawn_node()
            
            # Difficulty Ramp
            if self.spawn_rate > 20:
                self.spawn_rate -= 0.5 # Spawn faster over time
            self.speed += 0.05 # Fall faster

        # Movement & Collision
        dead_nodes = []
        self.target_y = self.height() - 80
        
        for node in self.nodes:
            node.y += self.speed
            
            # Missed Condition
            if node.y > self.height():
                dead_nodes.append(node)
                self.lose_life()

        for d in dead_nodes:
            if d in self.nodes:
                self.nodes.remove(d)

        self.update()

    def spawn_node(self):
        key = random.choice(KEYS_LIST)
        margin = 20
        max_w = self.width() - 80
        x = random.randint(margin, max_w)
        self.nodes.append(FallingNode(key, x))

    def lose_life(self):
        self.lives -= 1
        self.gameInfo.emit(self.score, self.lives)
        # Screen shake effect logic could go here
        if self.lives <= 0:
            self.stop_game()
            self.gameOver.emit(self.score)

    def keyPressEvent(self, event):
        if not self.is_running or self.is_paused:
            return

        pressed_text = event.text().upper()
        # Handle dot separately
        if event.key() == QtCore.Qt.Key_Period:
            pressed_text = "."

        hit = False
        
        # Check nodes near target line
        # Target Zone is roughly target_y +/- 40 pixels
        zone_top = self.target_y - 50
        zone_bot = self.target_y + 40
        
        # Prioritize lowest node in zone
        valid_targets = [n for n in self.nodes if zone_top < n.y < zone_bot]
        valid_targets.sort(key=lambda n: n.y, reverse=True) # Check bottom-most first
        
        for node in valid_targets:
            if node.key == pressed_text:
                # HIT!
                self.score += 10
                self.nodes.remove(node)
                hit = True
                self.gameInfo.emit(self.score, self.lives)
                break
        
        if not hit:
            # Penalize spamming? 
            pass

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        
        # Background
        painter.fillRect(self.rect(), QtGui.QColor(20, 20, 20))
        
        # Target Line
        self.target_y = self.height() - 80
        pen = QtGui.QPen(QtGui.QColor(100, 100, 100), 2, QtCore.Qt.DashLine)
        painter.setPen(pen)
        painter.drawLine(0, self.target_y, self.width(), self.target_y)
        
        # Label for Target Line
        painter.setPen(QtGui.QColor(150, 150, 150))
        painter.setFont(QtGui.QFont("Arial", 8))
        painter.drawText(5, self.target_y - 5, "PRESS HOTKEY HERE")

        # Draw Nodes
        font = QtGui.QFont("Arial", 10, QtGui.QFont.Bold)
        painter.setFont(font)
        
        for node in self.nodes:
            # Node Body
            rect = QtCore.QRectF(node.x, node.y, node.width, node.height)
            painter.fillRect(rect, node.color)
            
            # 3D Bevel look
            painter.setPen(node.color.lighter(130))
            painter.drawLine(node.x, node.y, node.x + node.width, node.y)
            painter.drawLine(node.x, node.y, node.x, node.y + node.height)
            
            painter.setPen(node.color.darker(130))
            painter.drawLine(node.x, node.y+node.height, node.x+node.width, node.y+node.height)
            painter.drawLine(node.x+node.width, node.y, node.x+node.width, node.y+node.height)
            
            # Text
            painter.setPen(QtCore.Qt.white)
            painter.drawText(rect, QtCore.Qt.AlignCenter, node.name)

        # Draw Paused Overlay
        if self.is_running and self.is_paused:
            painter.fillRect(self.rect(), QtGui.QColor(0, 0, 0, 100))
            painter.setPen(QtCore.Qt.yellow)
            painter.setFont(QtGui.QFont("Arial", 24, QtGui.QFont.Bold))
            painter.drawText(self.rect(), QtCore.Qt.AlignCenter, "PAUSED")

        # Game Over Overlay
        if not self.is_running and self.lives <= 0:
            painter.fillRect(self.rect(), QtGui.QColor(0, 0, 0, 180))
            painter.setPen(QtCore.Qt.red)
            painter.setFont(QtGui.QFont("Arial", 24, QtGui.QFont.Bold))
            painter.drawText(self.rect(), QtCore.Qt.AlignCenter, "GAME OVER")

# -----------------------------------------------------------------------------
# MAIN DIALOG
# -----------------------------------------------------------------------------
class HotkeyHeroDialog(QtWidgets.QDialog):
    def __init__(self):
        super(HotkeyHeroDialog, self).__init__()
        self.setWindowTitle("Hotkey Hero")
        self.resize(900, 700) # Increased window size for better interface
        self.leaderboard = LeaderboardManager()
        
        self.init_ui()

    def init_ui(self):
        layout = QtWidgets.QHBoxLayout(self)
        
        # --- Left: Game Area ---
        game_col = QtWidgets.QVBoxLayout()
        
        # HUD
        hud_layout = QtWidgets.QHBoxLayout()
        self.score_lcd = QtWidgets.QLCDNumber()
        self.score_lcd.setDigitCount(5)
        self.score_lcd.setFixedHeight(50) # Fixed height for Score
        self.lives_lbl = QtWidgets.QLabel("Lives: 5")
        self.lives_lbl.setStyleSheet("color: #FF4444; font-weight: bold; font-size: 14pt;")
        
        hud_layout.addWidget(QtWidgets.QLabel("Score:"))
        hud_layout.addWidget(self.score_lcd)
        hud_layout.addStretch()
        hud_layout.addWidget(self.lives_lbl)
        
        game_col.addLayout(hud_layout, 0) # HUD takes minimal vertical space
        
        # Widget
        self.game = HotkeyGameWidget()
        self.game.setMinimumWidth(600) # Ensure game area remains large
        self.game.gameInfo.connect(self.update_hud)
        self.game.gameOver.connect(self.on_game_over)
        game_col.addWidget(self.game, 1) # Game takes all remaining space
        
        # Use stretch factor 3 for game area, 1 for sidebar
        layout.addLayout(game_col, 3)
        
        # --- Right: Sidebar ---
        side_layout = QtWidgets.QVBoxLayout()
        side_layout.setSpacing(10)
        
        side_layout.addWidget(QtWidgets.QLabel("<b>INSTRUCTIONS</b>"))
        help_txt = QtWidgets.QLabel("Nodes will fall from the top.\n\nPress the keyboard shortcut\n(e.g. 'M' for Merge)\nwhen the node crosses\nthe dashed line.")
        help_txt.setStyleSheet("color: #AAA;")
        side_layout.addWidget(help_txt)
        
        self.start_btn = QtWidgets.QPushButton("Start Game")
        self.start_btn.setMinimumHeight(40)
        self.start_btn.setStyleSheet("background-color: #228B22; color: white; font-weight: bold;")
        self.start_btn.clicked.connect(self.start_game)
        self.start_btn.setFocusPolicy(QtCore.Qt.NoFocus)
        side_layout.addWidget(self.start_btn)
        
        # Pause Button
        self.pause_btn = QtWidgets.QPushButton("Pause")
        self.pause_btn.setMinimumHeight(30)
        self.pause_btn.clicked.connect(self.toggle_pause)
        self.pause_btn.setFocusPolicy(QtCore.Qt.NoFocus)
        self.pause_btn.setEnabled(False) # Disabled until game starts
        side_layout.addWidget(self.pause_btn)
        
        side_layout.addSpacing(20)
        side_layout.addWidget(QtWidgets.QLabel("<b>WEEKLY LEADERS</b>"))
        self.lb_list = QtWidgets.QListWidget()
        self.lb_list.setFocusPolicy(QtCore.Qt.NoFocus)
        side_layout.addWidget(self.lb_list)
        
        self.refresh_leaderboard()
        
        layout.addLayout(side_layout, 1)

    def start_game(self):
        self.start_btn.setEnabled(False)
        self.pause_btn.setEnabled(True)
        self.pause_btn.setText("Pause")
        self.game.start_game()

    def toggle_pause(self):
        is_paused = self.game.toggle_pause()
        if is_paused:
            self.pause_btn.setText("Resume")
        else:
            self.pause_btn.setText("Pause")
            self.game.setFocus() # Ensure focus returns to game immediately

    def update_hud(self, score, lives):
        self.score_lcd.display(score)
        self.lives_lbl.setText(f"Lives: {lives}")

    def on_game_over(self, final_score):
        self.start_btn.setEnabled(True)
        self.start_btn.setText("Play Again")
        self.pause_btn.setEnabled(False)
        self.pause_btn.setText("Pause")
        
        # Check Leaderboard
        is_high = self.leaderboard.update_score(final_score)
        self.refresh_leaderboard()
        
        msg = f"Score: {final_score}"
        if is_high:
            msg += "\n\nNEW HIGH SCORE!"
        
        QtWidgets.QMessageBox.information(self, "Finished", msg)

    def refresh_leaderboard(self):
        self.lb_list.clear()
        data = self.leaderboard.get_leaderboard()
        for i, (user, score) in enumerate(data[:15]):
            self.lb_list.addItem(f"{i+1}. {user}: {score}")

# -----------------------------------------------------------------------------
# RUNNER
# -----------------------------------------------------------------------------
def start_hotkey_hero():
    global hotkey_instance
    try:
        hotkey_instance.close()
    except:
        pass
    
    hotkey_instance = HotkeyHeroDialog()
    hotkey_instance.show()
    hotkey_instance.raise_()
    hotkey_instance.activateWindow()

if __name__ == "__main__":
    app = QtWidgets.QApplication.instance()
    if not app:
        app = QtWidgets.QApplication(sys.argv)
    start_hotkey_hero()
    if not nuke:
        app.exec_()