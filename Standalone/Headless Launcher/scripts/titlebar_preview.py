"""Titlebar preview harness -- render the frameless main-window shell (rounded
#windowFrame card + AppTitleBar + a little dummy content) to a PNG, OFFSCREEN
(no desktop, no exe rebuild). Lets you eyeball the custom window chrome.

Usage (from the package root):
  set QT_QPA_PLATFORM=offscreen
  python scripts/titlebar_preview.py                 # restored (rounded) look
  python scripts/titlebar_preview.py --maximized     # maximized (flat) look
  python scripts/titlebar_preview.py --name my_label

Output: scratch/theme_previews/<name>.png   (printed as an absolute path)
ASCII output only.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QLabel, QPushButton, QHBoxLayout,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from ui.shared.themes import build_qss
from ui.shared.widgets import DESIGN_TOKENS
from ui.shared.titlebar import (
    AppTitleBar, WindowFrame, CORNER_RADIUS, _houdini_logo_icon, _houdini_spiral_icon,
)


def _load_preview_font(app):
    """Offscreen Qt has no usable system font DB -> tofu boxes. Load a real TTF."""
    from PySide6.QtGui import QFontDatabase, QFont
    mv = os.path.join(ROOT, "res", "fonts", "Montserrat-Variable.ttf")
    if os.path.exists(mv):
        i = QFontDatabase.addApplicationFont(mv)
        fams = QFontDatabase.applicationFontFamilies(i)
        if fams:
            app.setFont(QFont(fams[0], 9))
            return
    win = os.environ.get("WINDIR", r"C:\Windows")
    for ttf in ("segoeui.ttf", "arial.ttf", "tahoma.ttf"):
        p = os.path.join(win, "Fonts", ttf)
        if os.path.exists(p):
            fid = QFontDatabase.addApplicationFont(p)
            fams = QFontDatabase.applicationFontFamilies(fid)
            if fams:
                app.setFont(QFont(fams[0], 10))
                return


class _FakeWindow(QWidget):
    """Stand-in for the frameless RenderApp so AppTitleBar has a window to drive."""
    def __init__(self, maximized):
        super().__init__()
        self._maxed = maximized

    def isMaximized(self):
        return self._maxed

    def isFullScreen(self):
        return False


def build_shell(maximized):
    t = DESIGN_TOKENS
    win = _FakeWindow(maximized)
    win.setObjectName("previewRoot")
    win.resize(1024, 560)
    # contrasting backdrop so the rounded transparent corners are visible
    win.setStyleSheet("#previewRoot { background-color: #6b7280; }")

    outer = QVBoxLayout(win)
    margin = 0 if maximized else 14
    outer.setContentsMargins(margin, margin, margin, margin)
    outer.setSpacing(0)

    frame = WindowFrame()
    frame.set_maximized(maximized)

    content = QWidget()
    content.setObjectName("centralWidget")
    content.setStyleSheet("#centralWidget { background: transparent; }")
    cl = QVBoxLayout(content)
    cl.setContentsMargins(16, 14, 16, 14)
    heading = QLabel("Render Passes")
    heading.setStyleSheet(
        f"color: {t['accent_primary']}; font-size: {t['font_size_lg']}; font-weight: 800;")
    cl.addWidget(heading)
    row = QHBoxLayout()
    b1 = QPushButton("Analyze"); b2 = QPushButton("Launch Render"); b2.setObjectName("primary")
    row.addWidget(b1); row.addWidget(b2); row.addStretch(1)
    cl.addLayout(row)
    cl.addWidget(QLabel("Custom titlebar shell preview -- no native Windows chrome."))
    cl.addStretch(1)

    titlebar = AppTitleBar(
        win, title="Houdini Render Launcher",
        icon=_houdini_logo_icon(t['accent_primary'], size=64), frame=frame)

    fl = QVBoxLayout(frame)
    fl.setContentsMargins(0, 0, 0, 0)
    fl.setSpacing(0)
    fl.addWidget(titlebar)
    fl.addWidget(content, 1)
    outer.addWidget(frame)
    return win


def main():
    args = sys.argv[1:]
    maximized = "--maximized" in args
    icon_only = "--icon-only" in args
    spiral_only = "--spiral-only" in args
    args = [a for a in args if a not in ("--maximized", "--icon-only", "--spiral-only")]
    name = "titlebar_check"
    if "--name" in args:
        i = args.index("--name"); name = args[i + 1]

    app = QApplication.instance() or QApplication(["preview", "-platform", "offscreen"])
    _load_preview_font(app)
    app.setStyleSheet(build_qss(DESIGN_TOKENS))

    out_dir = os.path.join(ROOT, "scratch", "theme_previews")
    os.makedirs(out_dir, exist_ok=True)

    # --icon-only: the recolored REAL SideFX Houdini mark at 64px on charcoal.
    # --spiral-only: the hand-drawn vector fallback, for side-by-side comparison.
    if icon_only or spiral_only:
        maker = _houdini_spiral_icon if spiral_only else _houdini_logo_icon
        w = QWidget(); w.setObjectName("previewRoot"); w.resize(96, 96)
        w.setStyleSheet("#previewRoot { background-color: %s; }" % DESIGN_TOKENS['bg_content'])
        lab = QLabel(w); lab.setGeometry(16, 16, 64, 64)
        lab.setStyleSheet("background: transparent;")
        lab.setPixmap(maker(DESIGN_TOKENS['accent_primary'], size=64).pixmap(64, 64))
        w.show(); app.processEvents(); app.processEvents()
        out = os.path.join(out_dir, "%s.png" % name)
        ok = w.grab().save(out, "PNG")
        if ok and os.path.getsize(out) > 0:
            print("[OK] icon preview saved: %s" % os.path.abspath(out))
            return 0
        print("[FAIL] could not save icon preview PNG")
        return 1

    win = build_shell(maximized)
    win.show()
    app.processEvents()
    app.processEvents()
    pm = win.grab()

    out_dir = os.path.join(ROOT, "scratch", "theme_previews")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "%s.png" % name)
    ok = pm.save(out, "PNG")
    if ok and os.path.getsize(out) > 0:
        print("[OK] titlebar preview saved: %s" % os.path.abspath(out))
        return 0
    print("[FAIL] could not save preview PNG")
    return 1


if __name__ == "__main__":
    sys.exit(main())
