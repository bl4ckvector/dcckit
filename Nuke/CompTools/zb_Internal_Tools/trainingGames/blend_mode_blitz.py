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
# BLEND MODES DEFINITION
# -----------------------------------------------------------------------------
# Maps Nuke terminology to Qt Composition Modes
BLEND_MODES = {
    "Multiply": (QtGui.QPainter.CompositionMode_Multiply, "A * B"),
    "Screen":   (QtGui.QPainter.CompositionMode_Screen,   "A + B - AB"),
    "Plus":     (QtGui.QPainter.CompositionMode_Plus,     "A + B"),
    "Over":     (QtGui.QPainter.CompositionMode_SourceOver, "A over B"),
    "Overlay":  (QtGui.QPainter.CompositionMode_Overlay,  "Multiply if B<0.5, Screen if B>0.5"),
    "Difference": (QtGui.QPainter.CompositionMode_Difference, "abs(A - B)"),
    "Exclusion":  (QtGui.QPainter.CompositionMode_Exclusion,  "A + B - 2AB"),
    "Darken":     (QtGui.QPainter.CompositionMode_Darken,     "min(A, B)"),
    "Lighten":    (QtGui.QPainter.CompositionMode_Lighten,    "max(A, B)")
}

MODE_NAMES = list(BLEND_MODES.keys())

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

        self.filepath = os.path.join(self.leaderboard_dir, "blend_leaderboard.json")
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
# IMAGE GENERATOR
# -----------------------------------------------------------------------------
class ImageGenerator:
    """Generates procedural QPixmaps for testing"""
    def __init__(self, size=200):
        self.size = size

    def _get_blank(self):
        img = QtGui.QImage(self.size, self.size, QtGui.QImage.Format_ARGB32_Premultiplied)
        img.fill(QtCore.Qt.transparent)
        return img

    def generate_base(self):
        """Generates 'Image B' (Background) - usually gradients or noise"""
        img = self._get_blank()
        painter = QtGui.QPainter(img)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        style = random.choice(['linear', 'radial', 'solid'])
        
        # Random colors
        c1 = QtGui.QColor(random.randint(0,255), random.randint(0,255), random.randint(0,255))
        c2 = QtGui.QColor(random.randint(0,255), random.randint(0,255), random.randint(0,255))

        if style == 'linear':
            grad = QtGui.QLinearGradient(0, 0, self.size, self.size)
            grad.setColorAt(0, c1)
            grad.setColorAt(1, c2)
            painter.fillRect(img.rect(), grad)
        elif style == 'radial':
            grad = QtGui.QRadialGradient(self.size/2, self.size/2, self.size/2)
            grad.setColorAt(0, c1)
            grad.setColorAt(1, c2)
            painter.fillRect(img.rect(), grad)
        else:
            painter.fillRect(img.rect(), c1)
            
            # Add some stripes
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(c2)
            for i in range(0, self.size, 40):
                painter.drawRect(i, 0, 20, self.size)

        painter.end()
        return QtGui.QPixmap.fromImage(img)

    def generate_mix(self):
        """Generates 'Image A' (Foreground) - shapes with alpha"""
        img = self._get_blank()
        painter = QtGui.QPainter(img)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        style = random.choice(['circle', 'rect', 'cross'])
        c = QtGui.QColor(random.randint(50,255), random.randint(50,255), random.randint(50,255), random.randint(100, 255))
        
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(c)

        margin = 40
        rect = QtCore.QRect(margin, margin, self.size-(margin*2), self.size-(margin*2))

        if style == 'circle':
            painter.drawEllipse(rect)
        elif style == 'rect':
            painter.setBrush(QtGui.QColor(c.red(), c.green(), c.blue(), 180)) # Semi transp
            painter.translate(self.size/2, self.size/2)
            painter.rotate(45)
            painter.drawRect(-rect.width()/2, -rect.height()/2, rect.width(), rect.height())
        elif style == 'cross':
            w = 50
            painter.drawRect((self.size/2)-(w/2), 20, w, self.size-40)
            painter.drawRect(20, (self.size/2)-(w/2), self.size-40, w)

        painter.end()
        return QtGui.QPixmap.fromImage(img)

    def create_composite(self, base_pix, mix_pix, mode_enum):
        """Composites Mix OVER Base using the specific mode"""
        # We need to draw Base first, then Mix on top with the mode
        
        # Create a result image initialized with Base
        result_img = QtGui.QImage(base_pix.toImage())
        
        painter = QtGui.QPainter(result_img)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        
        # Set the composition mode
        painter.setCompositionMode(mode_enum)
        
        # Draw the mix image
        painter.drawImage(0, 0, mix_pix.toImage())
        
        painter.end()
        return QtGui.QPixmap.fromImage(result_img)

# -----------------------------------------------------------------------------
# MAIN DIALOG
# -----------------------------------------------------------------------------
class BlendModeBlitzDialog(QtWidgets.QDialog):
    def __init__(self):
        super(BlendModeBlitzDialog, self).__init__()
        self.setWindowTitle("Blend Mode Blitz")
        self.resize(800, 600)
        
        self.leaderboard = LeaderboardManager()
        self.generator = ImageGenerator(200)
        
        self.score = 0
        self.round_count = 0
        self.current_mode = ""
        self.lives = 3
        
        self.init_ui()

    def init_ui(self):
        main_layout = QtWidgets.QHBoxLayout(self)
        
        # --- GAME AREA ---
        game_layout = QtWidgets.QVBoxLayout()
        
        # HUD
        hud_layout = QtWidgets.QHBoxLayout()
        self.score_lbl = QtWidgets.QLabel("Score: 0")
        self.score_lbl.setStyleSheet("font-size: 18px; font-weight: bold;")
        self.lives_lbl = QtWidgets.QLabel("Lives: 3")
        self.lives_lbl.setStyleSheet("font-size: 18px; color: #FF4444; font-weight: bold;")
        hud_layout.addWidget(self.score_lbl)
        hud_layout.addStretch()
        hud_layout.addWidget(self.lives_lbl)
        game_layout.addLayout(hud_layout)
        
        # IMAGES DISPLAY
        # We show: B (Background), A (Foreground), Result
        img_layout = QtWidgets.QHBoxLayout()
        
        self.lbl_base = self.create_image_label("Image B (Bg)")
        self.lbl_mix = self.create_image_label("Image A (Fg)")
        
        # Arrow / Plus signs
        plus_lbl = QtWidgets.QLabel("+")
        plus_lbl.setStyleSheet("font-size: 24px; font-weight: bold; color: #888;")
        eq_lbl = QtWidgets.QLabel("=")
        eq_lbl.setStyleSheet("font-size: 24px; font-weight: bold; color: #888;")
        
        self.lbl_result = self.create_image_label("RESULT")
        self.lbl_result.setStyleSheet("border: 2px solid #d48806; background-color: #222;") # Highlight result
        
        img_layout.addWidget(self.lbl_mix) # A
        img_layout.addWidget(plus_lbl)
        img_layout.addWidget(self.lbl_base) # B (Note: A over B usually, but standard math is A+B)
        img_layout.addWidget(eq_lbl)
        img_layout.addWidget(self.lbl_result)
        
        game_layout.addStretch()
        game_layout.addLayout(img_layout)
        game_layout.addStretch()
        
        # ANSWER BUTTONS
        self.btn_group = QtWidgets.QButtonGroup(self)
        self.btn_group.buttonClicked.connect(self.check_answer)
        
        self.btn_layout = QtWidgets.QGridLayout()
        self.answer_btns = []
        for i in range(4):
            btn = QtWidgets.QPushButton(f"Option {i}")
            btn.setMinimumHeight(50)
            btn.setStyleSheet("font-size: 14px; font-weight: bold;")
            btn.setFocusPolicy(QtCore.Qt.NoFocus)
            self.btn_layout.addWidget(btn, i // 2, i % 2)
            self.answer_btns.append(btn)
            self.btn_group.addButton(btn)
            
        game_layout.addLayout(self.btn_layout)
        
        main_layout.addLayout(game_layout, 3)
        
        # --- SIDEBAR ---
        side_layout = QtWidgets.QVBoxLayout()
        side_layout.addWidget(QtWidgets.QLabel("<b>INSTRUCTIONS</b>"))
        help = QtWidgets.QLabel("Identify the math operation used to merge\nImage A and Image B into the Result.")
        help.setStyleSheet("color: #AAA;")
        side_layout.addWidget(help)
        
        self.start_btn = QtWidgets.QPushButton("Start Game")
        self.start_btn.setStyleSheet("background-color: #228B22; color: white; font-weight: bold; padding: 10px;")
        self.start_btn.clicked.connect(self.start_game)
        side_layout.addWidget(self.start_btn)
        
        side_layout.addSpacing(20)
        self.lb_list = QtWidgets.QListWidget()
        self.lb_list.setFocusPolicy(QtCore.Qt.NoFocus)
        side_layout.addWidget(QtWidgets.QLabel("<b>WEEKLY LEADERS</b>"))
        side_layout.addWidget(self.lb_list)
        self.refresh_leaderboard()
        
        main_layout.addLayout(side_layout, 1)
        
        # Initial State
        self.set_buttons_enabled(False)

    def create_image_label(self, title):
        container = QtWidgets.QWidget()
        l = QtWidgets.QVBoxLayout(container)
        l.setContentsMargins(0,0,0,0)
        
        txt = QtWidgets.QLabel(title)
        txt.setAlignment(QtCore.Qt.AlignCenter)
        l.addWidget(txt)
        
        img_lbl = QtWidgets.QLabel()
        img_lbl.setFixedSize(200, 200)
        img_lbl.setStyleSheet("background-color: #222; border: 1px solid #444;")
        img_lbl.setAlignment(QtCore.Qt.AlignCenter)
        l.addWidget(img_lbl)
        
        container.img_lbl = img_lbl # Attach reference
        return container

    def start_game(self):
        self.score = 0
        self.lives = 3
        self.update_hud()
        self.set_buttons_enabled(True)
        self.start_btn.setEnabled(False)
        self.next_round()

    def next_round(self):
        # 1. Generate Images
        self.pix_base = self.generator.generate_base()
        self.pix_mix = self.generator.generate_mix()
        
        # 2. Pick Correct Answer
        self.current_mode = random.choice(MODE_NAMES)
        qt_mode, math_hint = BLEND_MODES[self.current_mode]
        
        # 3. Generate Composite
        self.pix_result = self.generator.create_composite(self.pix_base, self.pix_mix, qt_mode)
        
        # 4. Update UI Images
        self.lbl_base.img_lbl.setPixmap(self.pix_base)
        self.lbl_mix.img_lbl.setPixmap(self.pix_mix)
        self.lbl_result.img_lbl.setPixmap(self.pix_result)
        
        # 5. Setup Buttons (1 Correct, 3 Wrong)
        options = [self.current_mode]
        distractors = [m for m in MODE_NAMES if m != self.current_mode]
        options.extend(random.sample(distractors, 3))
        random.shuffle(options)
        
        for btn, name in zip(self.answer_btns, options):
            btn.setText(name)
            btn.setProperty("is_correct", name == self.current_mode)
            # Reset style
            btn.setStyleSheet("font-size: 14px; font-weight: bold;")

    def check_answer(self, btn):
        if not self.start_btn.isEnabled(): # Game running
            is_correct = btn.property("is_correct")
            
            if is_correct:
                self.score += 10
                self.update_hud()
                self.flash_message("Correct!", "#88FF00")
                QtCore.QTimer.singleShot(500, self.next_round)
            else:
                self.lives -= 1
                self.update_hud()
                
                # Show hint
                mode_name = self.current_mode
                _, formula = BLEND_MODES[mode_name]
                QtWidgets.QMessageBox.warning(self, "Wrong!", f"Correct was: {mode_name}\n\nMath: {formula}")
                
                if self.lives <= 0:
                    self.game_over()
                else:
                    self.next_round()

    def update_hud(self):
        self.score_lbl.setText(f"Score: {self.score}")
        self.lives_lbl.setText(f"Lives: {self.lives}")

    def game_over(self):
        self.set_buttons_enabled(False)
        self.start_btn.setEnabled(True)
        self.start_btn.setText("Play Again")
        
        is_high = self.leaderboard.update_score(self.score)
        self.refresh_leaderboard()
        
        msg = f"Final Score: {self.score}"
        if is_high: msg += "\n\nNEW HIGH SCORE!"
        QtWidgets.QMessageBox.information(self, "Game Over", msg)

    def set_buttons_enabled(self, enabled):
        for btn in self.answer_btns:
            btn.setEnabled(enabled)

    def flash_message(self, text, color):
        # Optional: Temporary overlay label could go here
        # For now, just title bar update or simple status
        self.setWindowTitle(f"Blend Mode Blitz - {text}")

    def refresh_leaderboard(self):
        self.lb_list.clear()
        data = self.leaderboard.get_leaderboard()
        for i, (user, score) in enumerate(data[:10]):
            self.lb_list.addItem(f"{i+1}. {user}: {score}")

# -----------------------------------------------------------------------------
# RUNNER
# -----------------------------------------------------------------------------
def start_blend_blitz():
    global blend_blitz_instance
    try:
        blend_blitz_instance.close()
    except:
        pass
    
    blend_blitz_instance = BlendModeBlitzDialog()
    blend_blitz_instance.show()
    blend_blitz_instance.raise_()
    blend_blitz_instance.activateWindow()

if __name__ == "__main__":
    app = QtWidgets.QApplication.instance()
    if not app:
        app = QtWidgets.QApplication(sys.argv)
    start_blend_blitz()
    if not nuke:
        app.exec_()