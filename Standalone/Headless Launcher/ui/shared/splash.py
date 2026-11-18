"""ui/shared/splash.py

The branded startup splash -- the LIFECYCLE half.

THIS FILE OWNS THE PLUMBING, NOT THE PICTURE. The composition lives in
`ui/shared/splash_v3.py` (the parts) and `ui/shared/splash_v3_layout.py` (the
arrangement), and `paintEvent` below is a single call into it. That split is
deliberate: everything in this module has been debugged inside a frozen Nuitka
build -- the QVideoSink pipeline, the nested QEventLoop that fills the bar
0->100% before the main event loop exists, the fade in/out, and the top-level
QtMultimedia import that Nuitka's plugin scanner has to SEE -- so a design
change must never be able to reach it.

The picture is layout V2 "VIDEO RAIL", approved by Harshal on 2026-08-30: the
video on the left, a frosted-glass panel on the right carrying the product
tile, the wordmark, capability chips, a boot log and the progress bar, with two
lights travelling clockwise round the card edge.

Implementation note that decides everything else: the background video is
decoded through a QVideoSink and each QVideoFrame is painted BY HAND in
paintEvent(). There is no native video window, so the rounded corners, the
glass, the type and the travelling border all stay under our control. If video
playback is unavailable (a missing multimedia backend in a frozen build, say)
the rail falls back to the app's own aurora and everything else still works.

Lifecycle (driven by app.py):
  splash = BrandedSplash(app_path)
  splash.fade_in()
  splash.drive()                 # blocks ~SPLASH_DURATION_S, fills 0->100%
  splash.finish_to(main_window)  # fade out, then close

drive() runs a nested QEventLoop so the progress QTimer fires and the video
frames repaint smoothly even though the main Qt event loop has not started yet.
No time.sleep(), no CPU busy-spin.

ASCII-only source. hou / pxr are never imported here.
"""

import os
import time

from PySide6.QtWidgets import QWidget, QApplication
from PySide6.QtCore import (
    Qt, QTimer, QUrl, QPropertyAnimation, QEasingCurve, QEventLoop,
)
from PySide6.QtGui import QPainter

from ui.shared import splash_v3_layout as _v3_layout
from func.config import APP_VERSION

# Top-level (guarded) so Nuitka's pyside6 plugin detects QtMultimedia and bundles
# its backend plugins; a deferred/in-function import was NOT seen at build time
# and the multimedia plugin was omitted. Safe if the module is ever absent.
try:
    from PySide6.QtMultimedia import QMediaPlayer, QVideoSink
    _HAVE_QTMM = True
except Exception:
    QMediaPlayer = None
    QVideoSink = None
    _HAVE_QTMM = False

# ---- timing / geometry -------------------------------------------------------
SPLASH_DURATION_S = 8.0      # the splash stays up this long (hard minimum)
CARD_W, CARD_H = 820, 462    # ~16:9 landscape banner
CARD_RADIUS = 22

# ---- content -----------------------------------------------------------------
#: The line above the progress bar. The rest of the copy (eyebrow, wordmark,
#: description, chips, boot log) belongs to the composition and lives in
#: `splash_v3`, so there is exactly one place to edit each string.
STATUS_TEXT = "Loading Configurations..."


def _resource_dir():
    """Directory holding bundled splash assets.

    In dev this is the package root; in a Nuitka onefile build it is the
    extraction dir. Both are 3 levels up from this file
    (<root>/ui/shared/splash.py).

    ONLY the video is looked up this way. The splash IMAGES (the Houdini swirl
    on the product tile and the three vendor marks) go through the Qt resource
    system instead -- see `splash_v3._asset_pixmap` -- because res_rc.py bakes
    them into the binary and needs no extraction at all.
    """
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


#: The 3.0 clip, chosen by Harshal on 2026-08-29. It is defocused architecture
#: in ORANGE AND BLUE -- the exact two colours this overhaul runs on, which is
#: luck rather than planning and is worth not throwing away.
#:
#: `bg.mp4` stays as the fallback: it is still bundled, and a splash must never
#: fail to open because one asset went missing. BOTH must be listed in
#: build_onefile.bat's --include-data-files, or the exe silently plays the old
#: 2.0 clip and ships a splash nobody approved.
VIDEO_CANDIDATES = ("15439746-hd_1080_1920_30fps.mp4", "bg.mp4")

#: Where the clip starts, in milliseconds. Harshal, 2026-08-30: *"splashscreen
#: video should start from 0:03s."* The first three seconds are the dullest part
#: of the shot and the splash only lives for eight.
VIDEO_START_MS = 3000

#: Seconds for one full orbit of the travelling border lights. Two turns over
#: the splash's eight seconds - fast enough to read as alive, slow enough not
#: to look like a loading spinner.
BORDER_PERIOD_S = 4.0


def _video_path():
    folder = os.path.join(_resource_dir(), "splashscreen")
    for name in VIDEO_CANDIDATES:
        path = os.path.join(folder, name)
        if os.path.exists(path):
            return path
    return os.path.join(folder, VIDEO_CANDIDATES[-1])


class BrandedSplash(QWidget):
    """Frameless video-background splash. See the module docstring."""

    def __init__(self, app_path, parent=None):
        super().__init__(parent)
        self._app_path = app_path
        self._progress = 0.0
        self._status = STATUS_TEXT
        self._frame_img = None          # latest QImage decoded from the video
        self._got_frame = False
        self._seeked = False
        self._phase = 0.0               # travelling-border angle, 0..1

        # drive state (set in drive()).
        self._drive_start = None
        self._drive_timer = None
        self._loop = None
        self._duration_s = SPLASH_DURATION_S

        # video pipeline.
        self._player = None
        self._sink = None

        self.setWindowFlags(
            Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(CARD_W, CARD_H)
        self._center_on_screen()

        # THE STATIC HALF, BUILT ONCE. The aurora, the frost blur and all the
        # fixed type cost a few milliseconds here and would cost them ~480 times
        # if paintEvent rebuilt them at 60 fps for eight seconds. Nothing behind
        # the glass moves -- the video is the rail BESIDE it, not under it --
        # so this is safe to cache for the life of the splash.
        #
        # Guarded: a splash that cannot build its panel must still open and
        # still hand off to the app. draw() treats a null pixmap as "skip".
        try:
            self._static_pm = _v3_layout.build_static(CARD_W, CARD_H,
                                                      APP_VERSION)
        except Exception:
            self._static_pm = None

        self._setup_video()

        # Opacity animation for fade in / fade out.
        self.setWindowOpacity(0.0)
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(300)
        self._fade.setEasingCurve(QEasingCurve.InOutCubic)

    # -- video -----------------------------------------------------------------
    def _setup_video(self):
        path = _video_path()
        if not _HAVE_QTMM or not os.path.exists(path):
            return
        try:
            self._sink = QVideoSink(self)
            self._sink.videoFrameChanged.connect(self._on_frame)
            self._player = QMediaPlayer(self)
            self._player.setVideoSink(self._sink)
            try:
                self._player.setLoops(QMediaPlayer.Loops.Infinite)
            except Exception:
                pass
            self._player.setSource(QUrl.fromLocalFile(path))
            # SEEK ONLY ONCE THE MEDIA IS LOADED. setPosition() on a player
            # that has not finished opening the file is silently dropped, so
            # seeking straight after setSource() looks like it worked and the
            # clip still starts at zero.
            self._seeked = False

            def _seek_when_ready(status):
                if self._seeked:
                    return
                ready = getattr(QMediaPlayer.MediaStatus, "LoadedMedia", None)
                buffered = getattr(QMediaPlayer.MediaStatus, "BufferedMedia",
                                   None)
                if status in (ready, buffered):
                    try:
                        if self._player.duration() > VIDEO_START_MS:
                            self._player.setPosition(VIDEO_START_MS)
                        self._seeked = True
                    except Exception:
                        pass

            self._player.mediaStatusChanged.connect(_seek_when_ready)
        except Exception:
            self._player = None
            self._sink = None

    def _on_frame(self, frame):
        try:
            if frame is not None and frame.isValid():
                img = frame.toImage()
                if img is not None and not img.isNull():
                    self._frame_img = img
                    self._got_frame = True
                    self.update()
        except Exception:
            pass

    # -- geometry --------------------------------------------------------------
    def _center_on_screen(self):
        screen = QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()
        self.move(
            geo.center().x() - self.width() // 2,
            geo.center().y() - self.height() // 2,
        )

    # -- public API (called by app.py) -----------------------------------------
    def set_progress(self, value):
        try:
            v = float(value)
        except (TypeError, ValueError):
            return
        self._progress = 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)
        self.update()

    def set_stage(self, text):
        """Set the line above the progress bar.

        Kept for API compatibility with func.app_core.run(splash=...). app.py
        passes None there -- the splash is already faded out by then -- so in
        the shipping flow the status stays STATUS_TEXT for the whole eight
        seconds and the BOOT LOG is what visibly ticks.
        """
        self._status = str(text) if text else STATUS_TEXT
        self.update()

    def fade_in(self):
        self.show()
        self.raise_()
        if self._player is not None:
            try:
                self._player.play()
            except Exception:
                pass
        self._fade.stop()
        self._fade.setStartValue(self.windowOpacity())
        self._fade.setEndValue(1.0)
        self._fade.start()
        QApplication.processEvents()

    def drive(self, duration_s=None):
        """Fill the progress bar 0% -> 100% over `duration_s` (default
        SPLASH_DURATION_S) and return only once 100% is reached. Runs a nested
        QEventLoop so the progress QTimer and video frames keep flowing without
        the main event loop (which starts later in func.app_core.run())."""
        self._duration_s = float(duration_s) if duration_s else SPLASH_DURATION_S
        self._drive_start = time.monotonic()
        self._loop = QEventLoop()
        self._drive_timer = QTimer(self)
        self._drive_timer.setInterval(16)      # ~60 FPS
        self._drive_timer.timeout.connect(self._drive_tick)
        self._drive_timer.start()
        self._loop.exec()

    def _drive_tick(self):
        elapsed = time.monotonic() - (self._drive_start or time.monotonic())
        # THE BORDER RUNS ON WALL TIME, NOT ON PROGRESS. Tying it to the bar
        # would make it stall whenever the bar does, and a stalled "alive"
        # animation is worse than none.
        self._phase = (elapsed / BORDER_PERIOD_S) % 1.0
        p = elapsed / self._duration_s
        if p >= 1.0:
            p = 1.0
        self.set_progress(p)
        if p >= 1.0:
            if self._drive_timer is not None:
                self._drive_timer.stop()
            if self._loop is not None:
                self._loop.quit()

    def finish_to(self, window):
        """Fade out, stop the video, then close. `window` (or None) is shown by
        the caller afterwards."""
        if self._drive_timer is not None:
            self._drive_timer.stop()
        if self._player is not None:
            try:
                self._player.stop()
            except Exception:
                pass
        try:
            self._fade.stop()
            self._fade.setStartValue(self.windowOpacity())
            self._fade.setEndValue(0.0)

            def _done():
                try:
                    if window is not None:
                        window.show()
                except Exception:
                    pass
                self.close()

            self._fade.finished.connect(_done)
            self._fade.start()
            loops = 0
            while self._fade.state() == QPropertyAnimation.Running and loops < 60:
                QApplication.processEvents()
                loops += 1
        except Exception:
            if window is not None:
                try:
                    window.show()
                except Exception:
                    pass
            self.close()

    # -- painting --------------------------------------------------------------
    def paintEvent(self, event):
        """Delegates to the 3.0 composition -- see ui/shared/splash_v3_layout.

        THE LIFECYCLE ABOVE IS UNTOUCHED. Everything that was debugged in a
        frozen build -- the QVideoSink pipeline, the nested QEventLoop that
        drives 0->100% before the main event loop exists, the fade, the
        Nuitka-visible QtMultimedia import -- stays exactly as it was. Only the
        picture moved out, so a design change can never break startup.
        """
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setRenderHint(QPainter.TextAntialiasing)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            _v3_layout.draw(painter, CARD_W, CARD_H, self._static_pm,
                            self._frame_img, self._progress, self._status,
                            radius=CARD_RADIUS, phase=self._phase)
        finally:
            painter.end()
