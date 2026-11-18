"""test/test_rows3_parity.py

Proves the SHIPPING Screen 2 row kit (`ui/shared/{rows3,toggle3}`) draws
pixel-for-pixel the same list as the DESIGN harness (`design/{zrow,ztoggle}`)
Harshal approved on 2026-08-29 (`design/s2_passes/FINAL.png`), in BOTH modes.

TWO CODE PATHS, NEVER A SAVED PNG -- the lesson `test_paint3_parity` paid for.
A reference image is a snapshot of a moment: that check first compared against
`design/s1_analyze/FINAL.png`, reported 1.29% different, and the PORT WAS RIGHT
-- the picture on disk had gone stale against the code that draws it. Two code
paths compared in one process cannot go stale.

THE GLASS NEEDS A BACKDROP, so both sides are rendered the same way the harness
renders the real screen -- and if that seems like a lot of ceremony for a test,
it is the ceremony the CONTROL ITSELF requires:

    1. draw the list with SHOW_CONTROL = False   -> the backdrop
    2. set_backdrop(that image)
    3. draw again with controls_only = True      -> the toggles refract it

A STRAIGHT RULE IS DRAWN BEHIND THE ROWS ON PURPOSE. Glass that is not really
refracting looks fine over a flat colour and is only exposed by a hard straight
edge passing behind it -- the bar has to bend. So the ground here is diagonal
stripes rather than the card tone: it gives the refraction something to get
wrong.

    set QT_QPA_PLATFORM=offscreen
    python -m test.test_rows3_parity

ASCII-only output.
"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QPolygonF  # noqa: E402
from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

W, H = 1180, 620

#: The blue the labels are lifted to. Harshal's Screen 2 value.
LABEL_BLUE = 0.55


def _ground(p, tok):
    """A dark field with hard diagonal bars -- something for glass to bend."""
    p.fillRect(QRectF(0, 0, W, H), QColor(tok["bg"]))
    bar = QColor(tok["blue"])
    bar.setAlpha(120)
    for i in range(-2, 14):
        x = i * 110.0
        p.setPen(QColor(0, 0, 0, 0))
        p.setBrush(bar)
        p.drawPolygon(QPolygonF([
            QPointF(x, 0), QPointF(x + 26, 0),
            QPointF(x + 26 + H * 0.35, H), QPointF(x + H * 0.35, H)]))


def _render(rows, toggle, tok, model, font_fn, flat):
    """One side's list, both passes, with the module switches restored after."""
    keep = (rows.TOGGLE, rows.SHOW_CONTROL, rows.HEADER_COLOR, rows.HIP_COLOR,
            rows.FLAT)
    rows.TOGGLE = "G4_ios_liquid"
    rows.FLAT = flat
    blue = _lift(tok["blue"], LABEL_BLUE)
    rows.HEADER_COLOR = rows.HIP_COLOR = blue
    rect = QRectF(20, 16, W - 40, H - 32)

    try:
        back = QImage(W, H, QImage.Format.Format_ARGB32)
        back.fill(QColor(0, 0, 0, 0))
        p = QPainter(back)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        try:
            _ground(p, tok)
            rows.SHOW_CONTROL = False
            rows.draw(p, tok, rect, model, font_fn=font_fn)
        finally:
            p.end()

        img = QImage(back)
        toggle.set_backdrop(back)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        try:
            rows.SHOW_CONTROL = True
            rows.draw(p, tok, rect, model, font_fn=font_fn, controls_only=True)
        finally:
            p.end()
            toggle.set_backdrop(None)
        return img
    finally:
        (rows.TOGGLE, rows.SHOW_CONTROL, rows.HEADER_COLOR, rows.HIP_COLOR,
         rows.FLAT) = keep


def _lift(colour, t):
    # paint3.lift(colour, white, t) -- the same spelling as design/zpaint.lift,
    # which is NOT the (colour, t, toward=) shape splash_v3 uses. Two lift()s
    # with different argument orders is a trap worth naming rather than
    # tidying: splash_v3 predates the shared kit and its callers are its own.
    from ui.shared import paint3
    return paint3.lift(colour, "#FFFFFF", t)


def _diff(a, b):
    a = a.convertToFormat(QImage.Format.Format_ARGB32)
    b = b.convertToFormat(QImage.Format.Format_ARGB32)
    n = worst = 0
    for y in range(a.height()):
        for x in range(a.width()):
            pa, pb = a.pixel(x, y), b.pixel(x, y)
            if pa != pb:
                n += 1
                for sh in (0, 8, 16, 24):
                    worst = max(worst,
                                abs(((pa >> sh) & 255) - ((pb >> sh) & 255)))
    return n, worst


def _save_pair(a, b, tag):
    out = os.path.join(_ROOT, "scratch")
    os.makedirs(out, exist_ok=True)
    a.save(os.path.join(out, "ROWS_design_%s.png" % tag))
    b.save(os.path.join(out, "ROWS_shipping_%s.png" % tag))
    return out


def test_rows3_matches_design_harness():
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        import res_rc  # noqa: F401
    except Exception:
        pass

    from ui.shared import theme3
    # CHECKED, NOT ASSUMED: an unloaded face renders offscreen as tofu boxes,
    # BOTH sides would agree, and this test would pass while proving nothing.
    assert theme3.load_fonts(), "Montserrat did not load - parity is meaningless"

    from ui.shared import rows3, toggle3
    from design import zrow, ztoggle, zdata

    tok = theme3.TOKENS
    font = theme3.font
    model = zdata.queue()

    total = W * H
    for tag, flat in (("deadline", False), ("local", True)):
        a = _render(zrow, ztoggle, tok, model, font, flat)
        b = _render(rows3, toggle3, tok, model, font, flat)
        assert a.size() == b.size()
        n, worst = _diff(a, b)
        if n:
            out = _save_pair(a, b, tag)
            raise AssertionError(
                "ui/shared row kit has drifted from design/ in %s mode: "
                "%d/%d pixels differ (%.4f%%), worst channel delta %d. Both "
                "renders written to %s" % (tag, n, total, 100.0 * n / total,
                                           worst, out))
        print("[OK] %s list matches the design harness exactly (0/%d pixels)"
              % (tag, total))

    # -- the toggle on its own, across its travel ----------------------------
    # The list above draws each toggle at whatever value its row carries, so a
    # bug that only appears part-way through the slide could hide. Walk it.
    rect = QRectF(30, 30, 44, 20)
    for v in (0.0, 0.25, 0.5, 0.75, 1.0):
        imgs = []
        for mod in (ztoggle, toggle3):
            img = QImage(110, 80, QImage.Format.Format_ARGB32)
            img.fill(QColor(0, 0, 0, 0))
            p = QPainter(img)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            try:
                _ground(p, tok)
                mod.draw(p, tok, rect, "G4_ios_liquid", v)
            finally:
                p.end()
            imgs.append(img)
        n, _ = _diff(imgs[0], imgs[1])
        assert n == 0, ("the G4 toggle differs at v=%.2f: %d pixels" % (v, n))
    print("[OK] the G4 toggle matches at v = 0.00 .. 1.00 (0 pixels each)")

    # -- and the module switch that Local mode depends on --------------------
    # A guard, not a formality: the claim "Local is a flat list" was WRONG in
    # two places for two days, so the code that acts on it gets asserted.
    # EXACT, not "flat is shorter". A loose inequality passes for the wrong
    # reason: the sample queue has a COLLAPSED scene, so a banded layout hides
    # five rows a flat one shows, and the two effects nearly cancelled -- 684 vs
    # 712 across four bands, which looks like the bands are barely there. Expand
    # everything first, then the difference is arithmetic: one band per scene
    # plus the gaps between them.
    expanded = [dict(h, collapsed=False) for h in model]
    k = len(expanded)
    n = sum(len(h["passes"]) for h in expanded)
    keep = rows3.FLAT
    try:
        rows3.FLAT = True
        flat_h = rows3.height(expanded)
        rows3.FLAT = False
        band_h = rows3.height(expanded)
    finally:
        rows3.FLAT = keep
    want_flat = rows3.ROW_H * n
    want_band = want_flat + rows3.BAND_H * k + rows3.GAP * (k - 1)
    assert flat_h == want_flat, ("FLAT height is %s, expected %s"
                                 % (flat_h, want_flat))
    assert band_h == want_band, ("banded height is %s, expected %s"
                                 % (band_h, want_band))
    print("[OK] FLAT drops exactly the bands (%d rows: %dpx flat, %dpx banded "
          "= +%d bands +%d gaps)"
          % (n, flat_h, band_h, rows3.BAND_H * k, rows3.GAP * (k - 1)))

    try:
        rows3.configure(NOPE=1)
    except KeyError:
        print("[OK] configure() rejects an unknown switch")
    else:
        raise AssertionError("configure() silently accepted an unknown switch "
                             "- a dropped switch is far harder to find than an "
                             "exception")
    del app


if __name__ == "__main__":
    test_rows3_matches_design_harness()
    print("[OK] all rows3 parity tests passed")
