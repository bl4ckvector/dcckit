# -*- coding: utf-8 -*-
"""Screen 0 -- the REAL ModeSelectionDialog, held to the approved design.

    set QT_QPA_PLATFORM=offscreen
    python -m test.test_mode_dialog

WHAT THIS GUARDS, and why it is worth its own file.

`ModeSelectionDialog` is the FIRST thing an artist sees and the one surface that
cannot be reached from inside the running app -- `func.app_core.run()` shows it
before `RenderApp` exists, so a defect here is a defect in the tool's front
door. It is also the only screen whose entire appearance is one `paintEvent`,
which means an ordinary widget test (does the button exist, is the label right)
would pass over a completely broken picture.

So this compares TWO CODE PATHS, never a saved PNG. `design/s4_mode.py` renders
the approved variant; the widget renders itself; the two images must match
exactly. The distinction is not pedantry -- it is a mistake this project already
made and paid for. `test_paint3_parity` was first written against
`design/s1_analyze/FINAL.png` and reported 1.29% of pixels different, accusing a
port that was in fact correct: the PNG had been rendered hours before Harshal
asked for changes to the shared button style, so the picture was stale and the
code was right. A rendered reference has a timestamp; a code path does not.

The behaviour half matters just as much and is cheaper to get wrong: the two
mode strings are what `is_deadline_mode` routes on, and "Deadline Launcher"
instead of "Deadline Launch" silently gives Local mode with no error anywhere.

ASCII-only output. hou / pxr are never imported.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF, Qt, QRectF
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter
from PySide6.QtWidgets import QApplication

FAILURES = []


def check(ok, label, detail=""):
    print("[%s] %s%s" % ("OK" if ok else "FAIL", label,
                         ("  -- " + detail) if detail else ""))
    if not ok:
        FAILURES.append(label)
    return ok


def _render_widget(dlg):
    """The widget's own pixels, at 1x, on the same black the harness uses.

    `QWidget.render` into a pre-filled image and NOT `grab()`: the dialog is
    `WA_TranslucentBackground`, so its corners and its whole drop shadow are
    partly transparent. Grabbed onto nothing they composite against undefined
    contents; the design render puts them on #08090C, so this must too.
    """
    img = QImage(dlg.width(), dlg.height(), QImage.Format_ARGB32)
    img.fill(QColor("#08090C"))
    p = QPainter(img)
    try:
        # The painter overload REQUIRES the offset argument in PySide6 --
        # `render(p)` alone resolves to the QPaintDevice overload and raises.
        dlg.render(p, QPoint(0, 0))
    finally:
        p.end()
    return img


def _render_design(w, h):
    """The approved variant, straight out of the design harness."""
    from design import s4_mode, ztheme
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(QColor("#08090C"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.TextAntialiasing, True)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    try:
        s4_mode._backdrop(p)
        s4_mode._shadow(p, s4_mode.CARD, s4_mode.RADIUS)
        s4_mode.v8_glass_on_black(p, ztheme.volcanic_ash())
    finally:
        p.end()
    return img


def _diff(a, b):
    n = 0
    for y in range(a.height()):
        for x in range(a.width()):
            if a.pixel(x, y) != b.pixel(x, y):
                n += 1
    return n


def _click(dlg, pt):
    """A real left click at `pt`, through the widget's own event handler."""
    for kind, buttons in ((QMouseEvent.Type.MouseButtonPress, Qt.LeftButton),
                          (QMouseEvent.Type.MouseButtonRelease, Qt.NoButton)):
        ev = QMouseEvent(kind, QPointF(pt), Qt.LeftButton, buttons,
                         Qt.NoModifier)
        QApplication.sendEvent(dlg, ev)


def main():
    app = QApplication.instance() or QApplication(sys.argv)

    from ui.shared import theme3
    from ui.shared.dialogs import ModeSelectionDialog, MODES, _render_mode_icon

    # A MISSING FACE IS A SILENT FAILURE. Offscreen it renders as tofu boxes and
    # nothing raises; the parity check below would then compare two identically
    # wrong pictures and pass. Assert it before trusting anything else.
    check(theme3.load_fonts(), "Montserrat is registered",
          "type below is a fallback face otherwise")

    # --- the contract app_core routes on ------------------------------------
    keys = [m["key"] for m in MODES]
    check(keys == ["Local Render", "Deadline Launch"],
          "mode strings are exact", repr(keys))
    check(callable(_render_mode_icon),
          "_render_mode_icon still exists (func/app_core.py imports it)")

    dlg = ModeSelectionDialog()
    check((dlg.width(), dlg.height()) == (880, 412),
          "dialog is the approved size",
          "%dx%d" % (dlg.width(), dlg.height()))
    check(hasattr(dlg, "accept_with_mode") and hasattr(dlg, "get_selected_mode"),
          "mode API is unchanged")

    # --- the picture --------------------------------------------------------
    dlg.show()
    app.processEvents()
    mine = _render_widget(dlg)
    theirs = _render_design(dlg.width(), dlg.height())
    d = _diff(mine, theirs)
    total = dlg.width() * dlg.height()
    if not check(d == 0, "the widget draws the approved design",
                 "%d/%d pixels differ" % (d, total)):
        # A failure here is judged by LOOKING, so leave something to look at.
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           os.pardir, "scratch")
        try:
            os.makedirs(out, exist_ok=True)
            mine.save(os.path.join(out, "mode_dialog_widget.png"))
            theirs.save(os.path.join(out, "mode_dialog_design.png"))
            print("     wrote scratch/mode_dialog_{widget,design}.png")
        except OSError:
            pass
    dlg.hide()

    # --- clicking a tile returns that tile's mode ---------------------------
    for i, spec in enumerate(MODES):
        d2 = ModeSelectionDialog()
        d2.show()
        app.processEvents()
        d2._click_target = None
        _click(d2, d2._tile_rects()[i].center().toPoint())
        check(d2.get_selected_mode() == spec["key"],
              "clicking tile %d selects %r" % (i, spec["key"]),
              repr(d2.get_selected_mode()))
        d2.hide()

    # --- the close mark rejects, and does NOT pick a mode --------------------
    d3 = ModeSelectionDialog()
    d3.show()
    app.processEvents()
    _click(d3, d3._close_rect().center().toPoint())
    check(d3.get_selected_mode() is None,
          "the close mark selects no mode", repr(d3.get_selected_mode()))
    d3.hide()

    # --- empty card is draggable, not clickable -----------------------------
    d4 = ModeSelectionDialog()
    d4.show()
    app.processEvents()
    card = d4._card_rect()
    _click(d4, QPoint(int(card.center().x()), int(card.top() + 70)))
    check(d4.get_selected_mode() is None,
          "the header area picks no mode", repr(d4.get_selected_mode()))
    d4.hide()

    # --- hover leaves the resting picture alone -----------------------------
    d5 = ModeSelectionDialog()
    d5.show()
    app.processEvents()
    d5._hover = -1
    rest = _render_widget(d5)
    d5._hover = 0
    hot = _render_widget(d5)
    check(_diff(rest, hot) > 0, "hover is visible")
    d5._hover = -1
    check(_diff(_render_widget(d5), rest) == 0,
          "hover leaves no residue when the pointer goes")
    d5.hide()

    print("")
    if FAILURES:
        print("[FAIL] %d check(s) failed: %s" % (len(FAILURES),
                                                 ", ".join(FAILURES)))
        return 1
    print("[OK] mode dialog matches the approved design and routes correctly")
    return 0


if __name__ == "__main__":
    sys.exit(main())
