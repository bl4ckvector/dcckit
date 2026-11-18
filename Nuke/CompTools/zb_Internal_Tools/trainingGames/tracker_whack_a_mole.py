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

        self.filepath = os.path.join(self.leaderboard_dir, "tracker_leaderboard.json")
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
# GAME LOGIC
# -----------------------------------------------------------------------------
class FeatureMole:
    # Types
    GOOD_CORNER = 0
    GOOD_DOT = 1
    BAD_EDGE = 2
    BAD_SOFT = 3
    
    def __init__(self, x, y, f_type):
        self.x = x
        self.y = y
        self.type = f_type
        self.max_life = 120.0 # Frames (approx 2 sec at 60fps)
        self.life = self.max_life
        self.scale = 0.0
        self.active = True
        
        # Random rotation for variety
        self.angle = random.uniform(0, 360)

    def update(self):
        self.life -= 1
        
        # Pop in animation
        if self.life > (self.max_life - 10):
            self.scale = (self.max_life - self.life) / 10.0
        # Fade out animation
        elif self.life < 10:
            self.scale = self.life / 10.0
        else:
            self.scale = 1.0
            
        if self.life <= 0:
            self.active = False

    def is_good(self):
        return self.type in [self.GOOD_CORNER, self.GOOD_DOT]

class TrackerGameWidget(QtWidgets.QWidget):
    scoreUpdated = QtCore.Signal(int, int) # Score, Lives
    gameOver = QtCore.Signal(int)

    def __init__(self, parent=None):
        super(TrackerGameWidget, self).__init__(parent)
        self.setMouseTracking(True)
        self.setCursor(QtCore.Qt.CrossCursor)
        
        self.timer = QtCore.QBasicTimer()
        self.features = []
        self.score = 0
        self.lives = 3
        self.is_running = False
        self.frame_count = 0
        self.spawn_rate = 60
        self.bg_offset = 0.0 # Simulate camera pan
        
        # Generate a static background texture once
        self.bg_pixmap = self.generate_bg_texture()

    def generate_bg_texture(self):
        # Create a large texture to scroll
        size = 2048
        img = QtGui.QImage(size, size, QtGui.QImage.Format_RGB32)
        img.fill(QtGui.QColor(50, 50, 50))
        
        painter = QtGui.QPainter(img)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        
        # Draw random shapes to simulate "image content"
        for _ in range(300):
            gray = random.randint(30, 80)
            painter.setBrush(QtGui.QColor(gray, gray, gray))
            painter.setPen(QtCore.Qt.NoPen)
            w = random.randint(50, 300)
            h = random.randint(50, 300)
            x = random.randint(0, size)
            y = random.randint(0, size)
            if random.random() > 0.5:
                painter.drawRect(x, y, w, h)
            else:
                painter.drawEllipse(x, y, w, h)
        painter.end()
        return QtGui.QPixmap.fromImage(img)

    def start_game(self):
        self.features = []
        self.score = 0
        self.lives = 3
        self.frame_count = 0
        self.spawn_rate = 60
        self.is_running = True
        self.scoreUpdated.emit(self.score, self.lives)
        self.timer.start(16, self) # ~60fps

    def timerEvent(self, event):
        if not self.is_running:
            return

        # 1. Update Background (Pan)
        self.bg_offset += 1.0
        if self.bg_offset >= 2048:
            self.bg_offset = 0

        # 2. Spawn Logic
        self.frame_count += 1
        if self.frame_count >= int(self.spawn_rate):
            self.frame_count = 0
            self.spawn_feature()
            
            # Difficulty Ramp
            if self.spawn_rate > 20:
                self.spawn_rate *= 0.98

        # 3. Update Features
        dead_features = []
        for f in self.features:
            f.update()
            if not f.active:
                dead_features.append(f)
                # Penalty for missing a GOOD feature
                if f.is_good():
                    self.lives -= 1
                    self.scoreUpdated.emit(self.score, self.lives)

        for f in dead_features:
            if f in self.features:
                self.features.remove(f)

        # 4. Check Game Over
        if self.lives <= 0:
            self.is_running = False
            self.timer.stop()
            self.gameOver.emit(self.score)

        self.update()

    def spawn_feature(self):
        margin = 50
        x = random.randint(margin, self.width() - margin)
        y = random.randint(margin, self.height() - margin)
        
        # 50/50 Good vs Bad
        is_good = random.random() > 0.5
        
        if is_good:
            f_type = random.choice([FeatureMole.GOOD_CORNER, FeatureMole.GOOD_DOT])
        else:
            f_type = random.choice([FeatureMole.BAD_EDGE, FeatureMole.BAD_SOFT])
            
        self.features.append(FeatureMole(x, y, f_type))

    def mousePressEvent(self, event):
        if not self.is_running:
            return
        
        click_pos = event.pos()
        hit = False
        
        # Check hits (reverse order to hit top-most first)
        for f in reversed(self.features):
            # Distance check (approx radius 25)
            dx = click_pos.x() - f.x
            dy = click_pos.y() - f.y
            dist = math.sqrt(dx*dx + dy*dy)
            
            if dist < 30:
                hit = True
                self.features.remove(f)
                
                if f.is_good():
                    # GOOD CLICK
                    self.score += 100
                    # Small bonus: remove a bit of accumulated speed
                    self.spawn_rate += 1.0
                else:
                    # BAD CLICK
                    self.lives -= 1
                    # Visual feedback could go here
                
                self.scoreUpdated.emit(self.score, self.lives)
                break
        
        if not hit:
            # Missed click (Penalty?)
            pass
            
        if self.lives <= 0:
            self.is_running = False
            self.timer.stop()
            self.gameOver.emit(self.score)
            self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        
        # 1. Draw Scrolling Background
        # We tile the bg_pixmap
        # Calculate texture coords based on offset
        # A simple way is to draw the pixmap translated
        painter.fillRect(self.rect(), QtGui.QColor(20, 20, 20))
        
        # Simulating a camera pan by drawing the texture offset
        offset_x = int(self.bg_offset) % self.bg_pixmap.width()
        
        # Draw 2 copies to loop
        painter.drawPixmap(-offset_x, 0, self.bg_pixmap)
        painter.drawPixmap(-offset_x + self.bg_pixmap.width(), 0, self.bg_pixmap)
        
        # 2. Draw Features
        for f in self.features:
            painter.save()
            painter.translate(f.x, f.y)
            painter.scale(f.scale, f.scale)
            painter.rotate(f.angle)
            
            if f.type == FeatureMole.GOOD_CORNER:
                self.draw_corner(painter)
            elif f.type == FeatureMole.GOOD_DOT:
                self.draw_dot(painter)
            elif f.type == FeatureMole.BAD_EDGE:
                self.draw_edge(painter)
            elif f.type == FeatureMole.BAD_SOFT:
                self.draw_soft(painter)
                
            painter.restore()

        # Game Over Overlay
        if not self.is_running and self.lives <= 0:
            painter.fillRect(self.rect(), QtGui.QColor(0, 0, 0, 180))
            painter.setPen(QtCore.Qt.red)
            painter.setFont(QtGui.QFont("Arial", 24, QtGui.QFont.Bold))
            painter.drawText(self.rect(), QtCore.Qt.AlignCenter, "GAME OVER")

    # --- Feature Drawing Helpers ---
    
    def draw_corner(self, p):
        # Sharp high contrast corner (L-shape or square)
        p.setPen(QtGui.QPen(QtCore.Qt.black, 3))
        p.setBrush(QtCore.Qt.white)
        p.drawRect(-15, -15, 30, 30)
        # Inner detail
        p.fillRect(-5, -5, 10, 10, QtCore.Qt.black)

    def draw_dot(self, p):
        # Sharp high contrast dot
        p.setPen(QtGui.QPen(QtCore.Qt.white, 2))
        p.setBrush(QtCore.Qt.black)
        p.drawEllipse(-10, -10, 20, 20)
        p.setBrush(QtCore.Qt.white)
        p.drawEllipse(-4, -4, 8, 8)

    def draw_edge(self, p):
        # Long straight line (Bad feature)
        p.setPen(QtGui.QPen(QtGui.QColor(200, 200, 200), 4))
        p.drawLine(-30, 0, 30, 0)
        # Maybe faint crosshatch to suggest it's just an edge
        p.setPen(QtGui.QPen(QtGui.QColor(150, 150, 150), 2))
        p.drawLine(-30, -5, -30, 5)
        p.drawLine(30, -5, 30, 5)

    def draw_soft(self, p):
        # Blurry gradient blob (Bad feature)
        grad = QtGui.QRadialGradient(0, 0, 25)
        grad.setColorAt(0, QtGui.QColor(255, 255, 255, 200))
        grad.setColorAt(1, QtGui.QColor(255, 255, 255, 0))
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(grad)
        p.drawEllipse(-25, -25, 50, 50)


# -----------------------------------------------------------------------------
# MAIN DIALOG
# -----------------------------------------------------------------------------
class TrackerDialog(QtWidgets.QDialog):
    def __init__(self):
        super(TrackerDialog, self).__init__()
        self.setWindowTitle("Tracker Whack-a-Mole")
        self.resize(900, 600)
        self.leaderboard = LeaderboardManager()
        
        self.init_ui()

    def init_ui(self):
        layout = QtWidgets.QHBoxLayout(self)
        
        # --- LEFT: GAME ---
        game_layout = QtWidgets.QVBoxLayout()
        
        # HUD
        hud = QtWidgets.QHBoxLayout()
        self.score_lbl = QtWidgets.QLabel("Score: 0")
        self.score_lbl.setStyleSheet("font-size: 16px; font-weight: bold;")
        self.lives_lbl = QtWidgets.QLabel("Lives: 3")
        self.lives_lbl.setStyleSheet("font-size: 16px; font-weight: bold; color: #FF4444;")
        
        hud.addWidget(self.score_lbl)
        hud.addStretch()
        hud.addWidget(self.lives_lbl)
        game_layout.addLayout(hud)
        
        # Viewport
        self.game = TrackerGameWidget()
        self.game.scoreUpdated.connect(self.update_hud)
        self.game.gameOver.connect(self.on_game_over)
        game_layout.addWidget(self.game)
        
        layout.addLayout(game_layout, 3)
        
        # --- RIGHT: SIDEBAR ---
        side = QtWidgets.QVBoxLayout()
        side.addWidget(QtWidgets.QLabel("<b>INSTRUCTIONS</b>"))
        help_txt = QtWidgets.QLabel(
            "Click the <b>GOOD</b> tracking features.\n"
            "Avoid the <b>BAD</b> ones!\n\n"
            "<b>GOOD:</b>\n- Sharp Corners (Squares)\n- High Contrast Dots\n\n"
            "<b>BAD:</b>\n- Straight Edges (Lines)\n- Soft/Blurry Blobs\n\n"
            "Missing a Good feature loses a life!"
        )
        help_txt.setWordWrap(True)
        help_txt.setStyleSheet("color: #AAA;")
        side.addWidget(help_txt)
        
        self.start_btn = QtWidgets.QPushButton("Start Tracking")
        self.start_btn.setMinimumHeight(40)
        self.start_btn.setStyleSheet("background-color: #d48806; color: white; font-weight: bold;")
        self.start_btn.clicked.connect(self.start_game)
        side.addWidget(self.start_btn)
        
        side.addSpacing(20)
        side.addWidget(QtWidgets.QLabel("<b>WEEKLY LEADERS</b>"))
        self.lb_list = QtWidgets.QListWidget()
        self.lb_list.setFocusPolicy(QtCore.Qt.NoFocus)
        side.addWidget(self.lb_list)
        self.refresh_leaderboard()
        
        layout.addLayout(side, 1)

    def start_game(self):
        self.start_btn.setEnabled(False)
        self.game.start_game()

    def update_hud(self, score, lives):
        self.score_lbl.setText(f"Score: {score}")
        self.lives_lbl.setText(f"Lives: {lives}")

    def on_game_over(self, final_score):
        self.start_btn.setEnabled(True)
        self.start_btn.setText("Try Again")
        
        is_high = self.leaderboard.update_score(final_score)
        self.refresh_leaderboard()
        
        msg = f"Final Score: {final_score}"
        if is_high:
            msg += "\n\nNEW HIGH SCORE!"
        QtWidgets.QMessageBox.information(self, "Sequence Ended", msg)

    def refresh_leaderboard(self):
        self.lb_list.clear()
        data = self.leaderboard.get_leaderboard()
        for i, (user, score) in enumerate(data[:10]):
            self.lb_list.addItem(f"{i+1}. {user}: {score}")

# -----------------------------------------------------------------------------
# RUNNER
# -----------------------------------------------------------------------------
def start_tracker_game():
    global tracker_game_instance
    try:
        tracker_game_instance.close()
    except:
        pass
    
    tracker_game_instance = TrackerDialog()
    tracker_game_instance.show()
    tracker_game_instance.raise_()
    tracker_game_instance.activateWindow()

if __name__ == "__main__":
    app = QtWidgets.QApplication.instance()
    if not app:
        app = QtWidgets.QApplication(sys.argv)
    start_tracker_game()
    if not nuke:
        app.exec_()