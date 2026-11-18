"""test/test_gradient_drift.py

Guards the slow gradient drift on the drop card (approved 2026-09-02).

The animation must satisfy three things, and each could break silently:

    1. it EASES OUT OF THE STILL -- drop_card(drift=0) is byte-identical to
       drop_card(drift=None), so switching it on cannot jump the card. (Every
       drift term is a sine that is zero at t=0.)
    2. it actually MOVES -- a few seconds in, the card is visibly different.
    3. it FREEZES WHEN BUSY -- the drift timer runs only on the idle drop
       screen, never during a (possibly many-minute) analysis.

    set QT_QPA_PLATFORM=offscreen
    python -m test.test_gradient_drift

ASCII-only output.
"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


def _card(drift, w=1200, h=640):
    from ui.shared import theme3, controls3
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    controls3.drop_card(p, theme3.TOKENS, QRectF(0, 0, w, h),
                        scope="box", drift=drift)
    p.end()
    return img


def _differs(a, b, step=6):
    n = 0
    for y in range(0, a.height(), step):
        for x in range(0, a.width(), step):
            if a.pixelColor(x, y).rgb() != b.pixelColor(x, y).rgb():
                n += 1
    return n


def test_gradient_drift():
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        import res_rc  # noqa: F401
    except Exception:
        pass
    from ui.shared.theme3 import load_fonts
    load_fonts()

    # 1. eases out of the still: drift(0) == drift(None), exactly.
    still = _card(None)
    zero = _card(0.0)
    assert _differs(still, zero) == 0, \
        "drift(0) is not identical to the resting card -- it would jump on start"
    print("[OK] the animation eases out of the still (drift 0 == resting)")

    # 2. it moves.
    later = _card(3.5)
    moved = _differs(still, later)
    assert moved > 500, \
        "the card barely changed after 3.5 s (%d sampled px) -- it is not moving" % moved
    print("[OK] the gradient moves (%d sampled px changed by t=3.5 s)" % moved)

    # 3. freezes when busy: the drift timer runs in IDLE, stops when BUSY.
    from ui.shared.widgets import DropArea
    DropArea.ANIMATE_ENTRANCE = False
    d = DropArea()
    d.resize(1000, 600)
    d.show()
    app.processEvents()
    assert d._drift_timer.isActive(), \
        "the drift timer is not running on the idle drop screen"
    d._set_state(d._BUSY)
    assert not d._drift_timer.isActive(), \
        "the drift timer kept running while BUSY -- wasted CPU during analysis"
    assert d._drift_phase() is None, "drift must report None while BUSY"
    d._set_state(d._IDLE)
    assert d._drift_timer.isActive(), "the drift did not resume when idle again"
    print("[OK] the drift runs only on the idle screen, freezes while busy")

    # hiding stops it too (nobody is looking).
    d.hide()
    app.processEvents()
    assert not d._drift_timer.isActive(), \
        "the drift timer kept running while the widget was hidden"
    print("[OK] the drift stops when the widget is hidden")
    d.close()

    print("[OK] all gradient drift tests passed")


if __name__ == "__main__":
    test_gradient_drift()
