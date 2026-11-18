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

# Handle Python 2/3 URL imports
try:
    from urllib.request import urlopen # Python 3
except ImportError:
    from urllib2 import urlopen # Python 2

# -----------------------------------------------------------------------------
# LEADERBOARD MANAGER
# -----------------------------------------------------------------------------
class LeaderboardManager:
    def __init__(self):
        # Renamed leaderboard file
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        self.leaderboard_dir = os.path.join(base_dir, "Nuke_Data/training/leaderboards")
        
        if not os.path.exists(self.leaderboard_dir):
            try:
                os.makedirs(self.leaderboard_dir)
            except OSError:
                pass

        self.filepath = os.path.join(self.leaderboard_dir, "hunter_leaderboard.json")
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

    def update_score(self, level):
        user = getpass.getuser()
        current_high = self.data["Standard"].get(user, 0)
        # Higher level is better
        if level > current_high:
            self.data["Standard"][user] = level
            self.save_data()
            return True
        return False

    def get_leaderboard(self):
        scores = self.data.get("Standard", {})
        return sorted(scores.items(), key=lambda item: item[1], reverse=True)

# -----------------------------------------------------------------------------
# CUSTOM VIEWER (GraphicsView)
# -----------------------------------------------------------------------------
class QCViewer(QtWidgets.QGraphicsView):
    artifactFound = QtCore.Signal()
    missClick = QtCore.Signal()

    def __init__(self, parent=None):
        super(QCViewer, self).__init__(parent)
        
        # Setup Scene
        self.scene = QtWidgets.QGraphicsScene(self)
        self.setScene(self.scene)
        
        # Optimization
        self.setRenderHint(QtGui.QPainter.Antialiasing, False)
        self.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, False) # Pixelated zoom is better for QC
        self.setDragMode(QtWidgets.QGraphicsView.NoDrag)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.setTransformationAnchor(QtWidgets.QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QtWidgets.QGraphicsView.AnchorUnderMouse)
        
        # Navigation State
        self._is_panning = False
        self._pan_start = QtCore.QPoint()

        # Game Items
        self.bg_item = None
        self.artifact_item = None
        self.marker_item = None

    def generate_level(self, level):
        self.scene.clear()
        self.resetTransform()
        self.artifact_item = None
        self.marker_item = None
        
        # 1. Determine Resolution
        # Level 1-3: HD (1920x1080)
        # Level 4+: 2K (2048x1556)
        # Level 7+: 4K UHD (3840x2160)
        timeout_duration = 3 # Default timeout
        
        if level < 4:
            w, h = 1920, 1080
        elif level < 7:
            w, h = 2048, 1556
        else:
            w, h = 3840, 2160
            timeout_duration = 6 # Give more time for 4K images
            
        # 2. Generate Base Plate (Internet Image with Noise Fallback)
        final_img = None
        
        # Try fetching from internet first
        try:
            # Use picsum for random nice images
            url = "https://picsum.photos/{}/{}?random={}".format(w, h, random.randint(0, 100000))
            
            data = urlopen(url, timeout=timeout_duration).read()
            
            img_from_data = QtGui.QImage.fromData(data)
            if not img_from_data.isNull():
                final_img = img_from_data
        except Exception as e:
            # Silent fail to fallback
            print("Pixel Hunter: Online image fetch failed, using fallback noise. Error: {}".format(e))

        # Fallback: Procedural Noise Generation
        if final_img is None:
            noise_size = 512
            raw_gray = os.urandom(noise_size * noise_size)
            noise_img = QtGui.QImage(raw_gray, noise_size, noise_size, QtGui.QImage.Format_Grayscale8)
            
            final_img = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
            painter = QtGui.QPainter(final_img)
            painter.fillRect(0, 0, w, h, QtGui.QColor(20, 20, 20))
            painter.fillRect(0, 0, w, h, QtGui.QBrush(noise_img))
            painter.setPen(QtGui.QPen(QtGui.QColor(0,0,0, 100), 200))
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.drawRect(0, 0, w, h)
            painter.end()
        
        self.bg_item = self.scene.addPixmap(QtGui.QPixmap.fromImage(final_img))
        self.bg_item.setZValue(0)
        
        # 3. Plant Artifact
        a_type = random.choice([0, 1, 2])
        
        ax = random.randint(100, w-100)
        ay = random.randint(100, h-100)
        
        if a_type == 0: # Dead Pixel (Single bright pixel)
            size = 1 if level > 5 else 2
            color = random.choice([QtCore.Qt.green, QtCore.Qt.magenta, QtCore.Qt.cyan, QtCore.Qt.red])
            self.artifact_item = self.scene.addRect(ax, ay, size, size, QtCore.Qt.NoPen, QtGui.QBrush(color))
            
        elif a_type == 1: # Dust (Dark spot)
            size = random.randint(3, 6)
            color = QtGui.QColor(0, 0, 0, 180)
            self.artifact_item = self.scene.addEllipse(ax, ay, size, size, QtCore.Qt.NoPen, QtGui.QBrush(color))
            
        elif a_type == 2: # Glitch (Small block of color)
            size = random.randint(4, 8)
            color = QtGui.QColor(random.randint(0,255), random.randint(0,255), random.randint(0,255))
            self.artifact_item = self.scene.addRect(ax, ay, size, size, QtCore.Qt.NoPen, QtGui.QBrush(color))
            
        # Make artifact selectable but invisible to selection rect logic
        self.artifact_item.setZValue(10)
        
        # Fit in view initially
        self.fitInView(self.scene.itemsBoundingRect(), QtCore.Qt.KeepAspectRatio)

    def show_answer(self):
        if not self.artifact_item: return
        
        rect = self.artifact_item.boundingRect()
        pos = self.artifact_item.pos()
        x = pos.x() + rect.x()
        y = pos.y() + rect.y()
        
        self.marker_item = self.scene.addEllipse(x - 50, y - 50, 100, 100)
        pen = QtGui.QPen(QtCore.Qt.red)
        pen.setWidth(5)
        self.marker_item.setPen(pen)
        self.marker_item.setZValue(200)
        
        self.centerOn(x, y)

    # --- INPUT HANDLING ---

    def wheelEvent(self, event):
        zoom_factor = 1.15
        if event.angleDelta().y() > 0:
            self.scale(zoom_factor, zoom_factor)
        else:
            self.scale(1 / zoom_factor, 1 / zoom_factor)

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.MiddleButton:
            self._is_panning = True
            self._pan_start = event.pos()
            self.setCursor(QtCore.Qt.ClosedHandCursor)
            event.accept()
        elif event.button() == QtCore.Qt.LeftButton:
            scene_pos = self.mapToScene(event.pos())
            items = self.scene.items(scene_pos)
            
            hit_artifact = False
            hit_bg = False
            
            for item in items:
                if item == self.artifact_item:
                    hit_artifact = True
                    break
                if item == self.bg_item:
                    hit_bg = True
            
            if hit_artifact:
                self.artifactFound.emit()
            elif hit_bg:
                self.missClick.emit()
            super(QCViewer, self).mousePressEvent(event)
        else:
            super(QCViewer, self).mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._is_panning:
            delta = event.pos() - self._pan_start
            self._pan_start = event.pos()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            event.accept()
        else:
            super(QCViewer, self).mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == QtCore.Qt.MiddleButton:
            self._is_panning = False
            self.setCursor(QtCore.Qt.ArrowCursor)
            event.accept()
        else:
            super(QCViewer, self).mouseReleaseEvent(event)

# -----------------------------------------------------------------------------
# MAIN DIALOG
# -----------------------------------------------------------------------------
class PixelHunterDialog(QtWidgets.QDialog):
    def __init__(self):
        super(PixelHunterDialog, self).__init__()
        self.setWindowTitle("Pixel Hunter - QC Training")
        self.resize(1600, 900)
        
        self.leaderboard = LeaderboardManager()
        self.level = 1
        self.time_left = 0
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.tick)
        
        self.init_ui()

    def init_ui(self):
        layout = QtWidgets.QHBoxLayout(self)
        
        # --- VIEWER ---
        self.viewer = QCViewer()
        self.viewer.artifactFound.connect(self.level_complete)
        self.viewer.missClick.connect(self.on_miss)
        layout.addWidget(self.viewer, 20)
        
        # --- SIDEBAR CONTAINER ---
        sidebar_widget = QtWidgets.QWidget()
        sidebar_widget.setMaximumWidth(200)
        
        side_layout = QtWidgets.QVBoxLayout(sidebar_widget)
        side_layout.setContentsMargins(0, 0, 0, 0)
        
        # Info
        self.lvl_lbl = QtWidgets.QLabel("LEVEL 1")
        self.lvl_lbl.setStyleSheet("font-size: 24px; font-weight: bold; color: #DDD;")
        side_layout.addWidget(self.lvl_lbl)
        
        self.timer_lcd = QtWidgets.QLCDNumber()
        self.timer_lcd.setDigitCount(3)
        self.timer_lcd.setFixedHeight(60)
        self.timer_lcd.setStyleSheet("border: 2px solid #555; color: #00FF00; background: #000;")
        side_layout.addWidget(self.timer_lcd)
        
        side_layout.addSpacing(20)
        
        self.status_lbl = QtWidgets.QLabel("Find the artifact!")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setStyleSheet("font-size: 14px; color: #AAA;")
        side_layout.addWidget(self.status_lbl)
        
        self.start_btn = QtWidgets.QPushButton("Start QC")
        self.start_btn.setMinimumHeight(50)
        self.start_btn.setStyleSheet("background-color: #d48806; color: white; font-weight: bold;")
        self.start_btn.clicked.connect(self.start_game)
        side_layout.addWidget(self.start_btn)
        
        # Instructions
        side_layout.addSpacing(20)
        help_txt = QtWidgets.QLabel(
            "<b>CONTROLS:</b>\n"
            "- Middle Mouse: Pan\n"
            "- Scroll Wheel: Zoom\n"
            "- Left Click: Identify Error\n\n"
            "<b>REWARD:</b>\n"
            "- +5 Seconds for every find!"
        )
        help_txt.setWordWrap(True)
        help_txt.setStyleSheet("color: #888;")
        side_layout.addWidget(help_txt)
        
        side_layout.addStretch()
        
        # Leaderboard
        side_layout.addWidget(QtWidgets.QLabel("<b>TOP INSPECTORS</b>"))
        self.lb_list = QtWidgets.QListWidget()
        self.lb_list.setFocusPolicy(QtCore.Qt.NoFocus)
        side_layout.addWidget(self.lb_list)
        self.refresh_leaderboard()
        
        # Add Sidebar Widget to main layout
        layout.addWidget(sidebar_widget)

    def start_game(self):
        self.level = 1
        
        # Time Attack Mode: Set global time once at start
        self.time_left = 120
        self.timer_lcd.display(self.time_left)
        self.timer.start(1000)
        
        self.start_level()
        self.start_btn.setEnabled(False)

    def start_level(self):
        self.lvl_lbl.setText(f"LEVEL {self.level}")
        
        # Generate new image
        self.viewer.generate_level(self.level)
        
        self.status_lbl.setText("Scanning...")
        self.status_lbl.setStyleSheet("color: #DDD;")

    def tick(self):
        self.time_left -= 1
        self.timer_lcd.display(self.time_left)
        
        if self.time_left <= 10:
            self.timer_lcd.setStyleSheet("border: 2px solid #FF0000; color: #FF0000; background: #000;")
        else:
            self.timer_lcd.setStyleSheet("border: 2px solid #555; color: #00FF00; background: #000;")

        if self.time_left <= 0:
            self.handle_timeout()

    def handle_timeout(self):
        self.timer.stop()
        
        # Dialog
        msg_box = QtWidgets.QMessageBox(self)
        msg_box.setWindowTitle("Time's Up!")
        msg_box.setText(f"Global time limit reached!\nYou made it to Level {self.level}.")
        
        btn_answer = msg_box.addButton("Show Last Artifact", QtWidgets.QMessageBox.ActionRole)
        btn_finish = msg_box.addButton("Finish Game", QtWidgets.QMessageBox.AcceptRole)
        
        msg_box.exec_()
        
        clicked = msg_box.clickedButton()
        
        # Calculate score: score is the number of fully completed levels
        final_score = max(0, self.level - 1)
        
        if clicked == btn_answer:
            self.viewer.show_answer()
            self.finalize_game("Time's Up - Answer Revealed", final_score)
        else:
            self.finalize_game("Run Complete", final_score)

    def on_miss(self):
        # Penalty for wrong click?
        self.time_left -= 5
        self.status_lbl.setText("MISS! -5 Seconds")
        self.status_lbl.setStyleSheet("color: #FF4444; font-weight: bold;")
        self.timer_lcd.display(self.time_left)
        if self.time_left <= 0:
            self.handle_timeout()

    def level_complete(self):
        self.timer.stop()
        
        # ADD TIME REWARD
        self.time_left += 5
        self.timer_lcd.display(self.time_left)
        
        self.status_lbl.setText("FOUND! +5 SECONDS")
        self.status_lbl.setStyleSheet("color: #00FF00; font-weight: bold;")
        
        QtCore.QTimer.singleShot(1000, self.next_level_logic)

    def next_level_logic(self):
        # Resume timer
        self.timer.start(1000)
        
        # Normal progression
        self.level += 1
        self.start_level()

    def finalize_game(self, reason, score):
        self.start_btn.setEnabled(True)
        self.start_btn.setText("New Game")
        
        # Update Leaderboard with the calculated score
        is_high = self.leaderboard.update_score(score)
        self.refresh_leaderboard()
        
        if is_high:
            self.status_lbl.setText(f"{reason}\nNEW HIGH SCORE: {score}!")
            self.status_lbl.setStyleSheet("color: #00FF00; font-weight: bold;")
        else:
            self.status_lbl.setText(f"{reason}\nFinal Score: {score}")
            self.status_lbl.setStyleSheet("color: #DDD;")

    def refresh_leaderboard(self):
        self.lb_list.clear()
        data = self.leaderboard.get_leaderboard()
        for i, (user, lvl) in enumerate(data[:10]):
            self.lb_list.addItem(f"{i+1}. {user}: Lvl {lvl}")

# -----------------------------------------------------------------------------
# RUNNER
# -----------------------------------------------------------------------------
def start_pixel_hunter():
    global pixel_hunter_instance
    try:
        pixel_hunter_instance.close()
    except:
        pass
    
    pixel_hunter_instance = PixelHunterDialog()
    pixel_hunter_instance.show()
    pixel_hunter_instance.raise_()
    pixel_hunter_instance.activateWindow()

if __name__ == "__main__":
    app = QtWidgets.QApplication.instance()
    if not app:
        app = QtWidgets.QApplication(sys.argv)
    start_pixel_hunter()
    if not nuke:
        app.exec_()