"""test/test_entrance_motion.py

Guards the Analyze screen's ENTRANCE -- motion B "SLIDE", approved 2026-08-29,
built 2026-08-31.

WHY THIS TEST EXISTS AT ALL. The motion was approved as a picture, written into
CLAUDE.md beside the palette and the button style, and never built. It stayed
missing for two days because the document described a DECISION and was read as
describing a THING THAT EXISTS. Harshal found it, not a test:

    "by the way im not seeing this animation here. i want you to test headless
     first."

So the point of this file is not "the easing curve is correct". It is that the
thing MOVES, in the real widget, on its own, without being told to -- and that
it stops, and that it cannot alter the resting screen.

FOUR MEASURES, AND THE FIRST THREE ARE THE ONES THAT LIE:

  * A render at a hand-set `t` proves the PAINT PATH can animate. It proves
    nothing about whether anything ever sets `t`. That was true the whole time
    the animation did not exist.
  * "Consecutive frames differ" is worthless without a CONTROL. Zero differences
    is equally consistent with "the screen is still" and "my probe is broken",
    and only a known-moving comparison separates them.
  * THE FIRST FRAME IS DISCARDED. A widget grabbed before its first layout comes
    back blank, and a blank differs from every later frame -- so an unguarded
    probe reports "it animates" for a completely still screen.
  * Only the last one is real: show the widget, let the clock run, and watch `t`
    advance by itself.

    set QT_QPA_PLATFORM=offscreen
    python -m test.test_entrance_motion

ASCII-only output.
"""

import os
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRectF  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

W, H = 900, 500

#: Where along the timeline the two code paths are compared. 0.0 and 1.0 are the
#: ends; the three in between are inside each piece's stagger, so a drift in the
#: easing, the rise, the fade window or the mask shows up in at least one.
SAMPLES = (0.0, 0.18, 0.45, 0.72, 1.0)

#: Where MOVEMENT is measured, and it is a different list on purpose.
#:
#: MEASURED, NOT ASSUMED: an ease-out quintic has effectively STOPPED by about
#: 70% of its timeline -- that is the whole reason it was chosen over an
#: exponential, and it is what makes the landing feel expensive. At t=0.72 the
#: last piece still has 0.3% of its mask left to open, which on a 24 px line is
#: 0.07 px, so 0.72 and 1.0 render IDENTICALLY. The first version of this test
#: sampled that pair and reported "the block barely moves" for an animation that
#: was working perfectly.
#:
#: A probe that samples where the curve is flat measures nothing. Sample where
#: the movement IS.
MOVE_SAMPLES = (0.0, 0.08, 0.18, 0.32, 0.50)


def _blank(w=W, h=H):
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    return img


def _paint(fn, w=W, h=H):
    img = _blank(w, h)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    try:
        fn(p)
    finally:
        p.end()
    return img


def _grab(widget):
    img = QImage(widget.size(), QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    widget.render(img, QPoint(0, 0))
    return img


def _differing(a, b, step=3):
    """How many sampled pixels differ. Sampled, not exhaustive -- this runs on
    a dozen frame pairs and exactness buys nothing here."""
    a = a.convertToFormat(QImage.Format.Format_ARGB32)
    b = b.convertToFormat(QImage.Format.Format_ARGB32)
    if a.size() != b.size():
        return -1
    n = 0
    for y in range(0, a.height(), step):
        for x in range(0, a.width(), step):
            if a.pixel(x, y) != b.pixel(x, y):
                n += 1
    return n


def _exact_diff(a, b):
    a = a.convertToFormat(QImage.Format.Format_ARGB32)
    b = b.convertToFormat(QImage.Format.Format_ARGB32)
    n = 0
    for y in range(a.height()):
        for x in range(a.width()):
            if a.pixel(x, y) != b.pixel(x, y):
                n += 1
    return n


def test_entrance_motion():
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        import res_rc  # noqa: F401
    except Exception:
        pass

    from ui.shared import controls3 as c3
    from ui.shared import theme3
    assert theme3.load_fonts(), \
        "Montserrat did not load - every comparison here would be between two " \
        "fields of tofu boxes and would pass while proving nothing"

    tok = theme3.TOKENS
    card = QRectF(0.5, 0.5, W - 1, H - 1)

    # ---- 1. the resting frame is untouched ---------------------------------
    still = _paint(lambda p: c3.drop_block(p, tok, card, theme3.font))
    landed = _paint(lambda p: c3.drop_block(p, tok, card, theme3.font,
                                            motion="slide", t=1.0))
    n = _exact_diff(still, landed)
    assert n == 0, (
        "the entrance changes the RESTING screen: %d pixels differ between the "
        "still and the animation's final frame. At t=1 every Step must be the "
        "identity, or the approved screen and the shipped one are two "
        "different pictures." % n)
    print("[OK] t=1 is byte-identical to the still (0 pixels differ)")

    # ---- 2. it actually moves, and the probe is known-good -------------------
    frames = [_paint(lambda p, t=t: c3.drop_block(p, tok, card, theme3.font,
                                                  motion="slide", t=t))
              for t in MOVE_SAMPLES]
    moved = [_differing(frames[i], frames[i + 1])
             for i in range(len(frames) - 1)]
    assert all(m > 200 for m in moved), (
        "the block barely moves across the timeline (%s differing samples per "
        "step). A motion nobody can see is the same as no motion." % (moved,))
    # THE CONTROL. Two renders at the SAME t must be identical; if this is not
    # zero the comparison above is measuring noise rather than movement.
    ctrl = _differing(frames[2],
                      _paint(lambda p: c3.drop_block(p, tok, card, theme3.font,
                                                     motion="slide",
                                                     t=MOVE_SAMPLES[2])))
    assert ctrl == 0, ("the probe is not deterministic (%d differing samples "
                       "between two renders of the SAME frame)" % ctrl)
    print("[OK] the block moves across the timeline %s, control = 0" % (moved,))

    # ---- 3. the shipped motion IS the approved motion -----------------------
    # Two code paths, never a saved GIF or PNG -- the same lesson
    # test_paint3_parity paid for. If either side is edited this fails the same
    # day, which a picture on disk can never do.
    from design import zdrop
    from design import ztheme
    d_tok = ztheme.volcanic_ash()
    for t in SAMPLES:
        a = _paint(lambda p, t=t: zdrop.draw(p, d_tok, card,
                                             style="D1_badge_stack",
                                             motion="slide", t=t,
                                             font_fn=theme3.font))
        b = _paint(lambda p, t=t: c3.drop_block(p, tok, card, theme3.font,
                                                motion="slide", t=t))
        n = _exact_diff(a, b)
        assert n == 0, (
            "the shipped entrance has drifted from the approved one at t=%.2f: "
            "%d pixels differ" % (t, n))
    print("[OK] shipped entrance == design/zdrop at t=%s (0 pixels each)"
          % (SAMPLES,))

    # ---- 4. the REAL widget animates by itself -------------------------------
    from ui.shared.widgets import DropArea

    d = DropArea()
    d.resize(W, H)
    assert d._entrance_t == 1.0, \
        "a freshly constructed DropArea must paint the FINISHED frame, so " \
        "anything that renders it without showing it cannot catch a half-draw"

    d.show()
    app.processEvents()
    assert d._entrance_timer.isActive(), \
        "showing the widget did not start the entrance - this is exactly the " \
        "state the app shipped in for two days"

    seen, shots = [], []
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        app.processEvents()
        seen.append(d._entrance_t)
        shots.append(_grab(d))
        if not d._entrance_timer.isActive():
            break
        time.sleep(0.008)

    assert len(seen) > 4, "not enough samples to say anything (%d)" % len(seen)
    assert min(seen) < 0.9, (
        "the entrance never left its finished state (min t = %.3f) - it is "
        "being skipped rather than played" % min(seen))
    assert seen[-1] == 1.0 and not d._entrance_timer.isActive(), (
        "the entrance did not finish and stop (t = %.3f, timer active = %s). "
        "An animation that never ends keeps repainting forever."
        % (seen[-1], d._entrance_timer.isActive()))

    # DISCARD THE FIRST GRAB. A widget rendered before its first layout comes
    # back blank and differs from every later frame, which would report motion
    # on a completely still screen.
    shots = shots[1:]
    changed = sum(1 for i in range(len(shots) - 1)
                  if _differing(shots[i], shots[i + 1]) > 200)
    assert changed >= 2, (
        "the real widget repainted %d times with a visible change during the "
        "entrance - the driver advances t but the paint path is not using it"
        % changed)
    print("[OK] the real widget animates on show: t %.3f -> 1.000 over %d "
          "frames, %d visibly different" % (min(seen), len(seen), changed))

    d.finish_entrance()
    d.hide()
    d.deleteLater()

    # ---- 5. the screenshot guard works --------------------------------------
    # Without this a suite that grabs the real window shortly after show() would
    # fail intermittently, and an intermittent screenshot failure is the most
    # expensive kind of test to own.
    try:
        DropArea.ANIMATE_ENTRANCE = False
        g = DropArea()
        g.resize(W, H)
        g.show()
        app.processEvents()
        assert not g._entrance_timer.isActive() and g._entrance_t == 1.0, (
            "ANIMATE_ENTRANCE = False did not suppress the entrance "
            "(t = %.3f, timer active = %s)"
            % (g._entrance_t, g._entrance_timer.isActive()))
        g.hide()
        g.deleteLater()
    finally:
        DropArea.ANIMATE_ENTRANCE = True
    print("[OK] ANIMATE_ENTRANCE = False suppresses it, for screenshot suites")

    del app


if __name__ == "__main__":
    test_entrance_motion()
    print("[OK] all entrance motion tests passed")
