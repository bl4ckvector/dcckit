"""test/test_paint3_parity.py

Proves the SHIPPING 3.0 paint kit (`ui/shared/{paint3,theme3,icons3,controls3}`)
draws the Analyze screen pixel-for-pixel identically to the DESIGN harness
(`design/{zpaint,ztheme,zicon,zstyles,zdrop}`) that Harshal approved it from.

WHY THIS COMPARES TWO CODE PATHS AND NOT A SAVED PNG. The first version of this
check compared the port against `design/s1_analyze/FINAL.png` and reported a
1.29% difference -- and the port was RIGHT. The PNG was rendered at 16:34 on
2026-08-29; `design/zstyles.py` was then edited at 21:16 during the Screen 2
round, when Harshal asked for *"more glow to the selected button"* and
*"whichever is not selected, make them bit more Dim"*. Screen 1 inherits those
because every control on it is the same S5 button. So the picture on disk had
quietly gone stale against the code that draws it.

A saved reference image is a snapshot of a moment. Two code paths compared in
one process cannot go stale: if either side changes, this fails the same day.

    set QT_QPA_PLATFORM=offscreen
    python -m test.test_paint3_parity

Renders 1920x1160 twice, so it takes a few seconds. ASCII-only output.
"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QRect, QRectF  # noqa: E402
from PySide6.QtGui import (  # noqa: E402
    QColor, QFont, QImage, QPainter, QPen,
)
from PySide6.QtWidgets import QApplication  # noqa: E402

W, H = 1920, 1160


def _blank():
    img = QImage(W, H, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    return img


def _paint(img, fn):
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    try:
        fn(p)
    finally:
        p.end()
    return img


def _draw_design(p):
    """The approved screen, straight out of the design harness."""
    from design import s1_analyze as s1
    from design import ztheme
    s1.MODE_TAG = True
    s1.GRADIENT_SCOPE = "box"
    s1._draw(p, ztheme.volcanic_ash())


def _draw_shipping(p):
    """The same screen, composed from ui/shared -- what the widgets will call.

    Deliberately spelled out rather than factored: this is the CONTRACT between
    the harness and the app, and reading it beside `s1_analyze._draw` is how a
    future change gets checked.
    """
    from ui.shared import controls3 as c3
    from ui.shared import icons3
    from ui.shared import paint3 as paint
    from ui.shared import theme3

    tok = theme3.TOKENS
    font = theme3.font

    full = QRectF(0, 0, W, H)
    frame = QRectF(0.5, 0.5, W - 1, H - 1)
    shape = paint.rounded(frame, 14)
    p.save()
    p.setClipPath(shape)
    p.fillRect(full, QColor(tok["bg"]))
    paint.grain(p, full, tok["grain"])
    p.restore()
    edge = QColor(tok["accent"])
    edge.setAlpha(46)
    p.strokePath(shape, QPen(edge, 1.0))

    bar_h = 46
    mark = icons3.houdini(tok["accent"], 22)
    if mark is not None:
        p.drawPixmap(QRect(24, int(bar_h / 2 - 11), 22, 22), mark)
    tw = c3.text(p, 58, bar_h / 2, "Houdini Render Launcher",
                 font(15, QFont.Weight.DemiBold, 0.7), tok["text"])
    c3.mode_tag(p, tok, 58 + tw + 18, bar_h / 2)
    c3.caption_buttons(p, tok, W - 18, bar_h / 2)

    tab_y, tab_h = 62, 34
    tf = font(13, QFont.Weight.DemiBold, 0.4)
    x = 24
    for label, ic, loud in (("Analyze", "search", 1.0),
                            ("Render Passes", "layers", 0.0)):
        w = c3.s5_width(label, tf, tab_h)
        c3.s5_split(p, tok, QRectF(x, tab_y, w, tab_h), label, ic, tf,
                    primary=loud)
        x += w + 10

    log_w = c3.s5_width("Analysis Log", tf, tab_h)
    c3.s5_split(p, tok, QRectF(W - 24 - 40 - log_w, tab_y, log_w, tab_h),
                "Analysis Log", "log", tf, primary=0.0)
    c3.gear(p, tok, W - 24 - 14, tab_y + tab_h / 2)

    card = QRectF(24, tab_y + tab_h + 16, W - 48,
                  H - (tab_y + tab_h + 16) - 118)
    c3.drop_card(p, tok, card, scope="box")
    c3.drop_block(p, tok, card, font)

    strip_cy, right, bh = H - 66, W - 26, 40
    bf = font(13, QFont.Weight.DemiBold, 0.4)
    clear_w = c3.s5_width("Clear Queue", bf, bh)
    start_w = c3.s5_width("Start Analyzing", bf, bh)
    c3.s5_split(p, tok, QRectF(right - clear_w, strip_cy - bh / 2, clear_w, bh),
                "Clear Queue", "clear", bf, primary=0.0)
    c3.s5_split(p, tok, QRectF(right - clear_w - 14 - start_w,
                               strip_cy - bh / 2, start_w, bh),
                "Start Analyzing", "play", bf, primary=1.0)
    c3.text(p, 26, strip_cy, "Developed by Harshal Raval",
            font(11, QFont.Weight.Medium, 0.6), tok["text_faint"])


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


def test_paint3_matches_design_harness():
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        import res_rc  # noqa: F401
    except Exception:
        pass
    from ui.shared import theme3
    # CHECKED, NOT ASSUMED: an unloaded face renders offscreen as tofu boxes,
    # both sides would agree, and the test would pass while proving nothing.
    assert theme3.load_fonts(), "Montserrat did not load - parity is meaningless"

    a = _paint(_blank(), _draw_design)
    b = _paint(_blank(), _draw_shipping)
    assert a.size() == b.size(), "size mismatch %s vs %s" % (a.size(), b.size())

    n, worst = _diff(a, b)
    total = W * H
    if n:
        out = os.path.join(_ROOT, "scratch")
        os.makedirs(out, exist_ok=True)
        a.save(os.path.join(out, "PARITY_design.png"))
        b.save(os.path.join(out, "PARITY_shipping.png"))
        raise AssertionError(
            "ui/shared 3.0 kit has drifted from design/: %d/%d pixels differ "
            "(%.4f%%), worst channel delta %d. Both renders written to "
            "scratch/PARITY_*.png" % (n, total, 100.0 * n / total, worst))
    print("[OK] 3.0 paint kit matches the design harness exactly "
          "(0/%d pixels differ)" % total)
    del app


def test_every_shared_mark_matches_design_harness():
    """Every mark drawn in BOTH places must be the SAME mark.

    The screen-level check above only sees the handful of icons Screen 1 puts on
    screen. This walks `icons3.NAMES` and compares each one against `zicon`.

    WHY IT EXISTS. Twice now a mark has had two definitions that quietly parted
    company: `design/zicon.cross` sat at 0.28/0.72 while `icons3.cross` sat at
    0.26/0.74 (22 pixels, found only because the mode dialog happened to put
    both copies of a 13 px glyph in the same place), and `design/zicon.houdini`
    was left inverting the alpha for a day after Harshal rejected that on
    2026-08-30. Neither was caught by a screen test, because neither mark was on
    the screen being tested.

    Marks `zicon` does not draw at all are SKIPPED, not failed -- the harness is
    allowed to lag the app. `icons3` drawing nothing is a failure, because that
    means a name in NAMES has no case in `_draw`.

    Rendered at 64 px, not the 17-18 px the app uses: a two-percent difference
    in a control point rounds away at icon size and is plain at 64.
    """
    app = QApplication.instance() or QApplication(sys.argv)
    from design import zicon
    from ui.shared import icons3

    def _blank_img(img):
        return not any(img.pixel(x, y) >> 24
                       for y in range(img.height())
                       for x in range(img.width()))

    checked, skipped, bad = [], [], []
    for name in icons3.NAMES:
        mine = icons3.icon(name, "#FFFFFF", 64, 4.0).toImage()
        theirs = zicon.icon(name, "#FFFFFF", 64, 4.0).toImage()
        assert not _blank_img(mine), (
            "icons3.NAMES lists %r but _draw has no case for it -- it renders "
            "an empty pixmap, which in the app is an invisible button." % name)
        if _blank_img(theirs):
            skipped.append(name)
            continue
        n, worst = _diff(mine, theirs)
        checked.append(name)
        if n:
            bad.append("%s (%d px, worst delta %d)" % (name, n, worst))

    # The swirl is not drawn through icon(); it is the mark that went stale.
    if hasattr(zicon, "houdini") and hasattr(icons3, "houdini"):
        m, t = icons3.houdini("#FFFFFF", 64), zicon.houdini("#FFFFFF", 64)
        if m is not None and t is not None:
            n, worst = _diff(m.toImage(), t.toImage())
            checked.append("houdini")
            if n:
                bad.append("houdini (%d px, worst delta %d)" % (n, worst))

    if bad:
        raise AssertionError(
            "a shared mark has two definitions that disagree: %s. THE APP IS "
            "AUTHORITATIVE -- align design/zicon.py to ui/shared/icons3.py, "
            "then re-render any approved PNG that carries the mark."
            % "; ".join(bad))
    print("[OK] %d shared marks identical (%s not drawn in design/zicon)"
          % (len(checked), ", ".join(skipped) if skipped else "none"))
    del app


if __name__ == "__main__":
    test_paint3_matches_design_harness()
    test_every_shared_mark_matches_design_harness()
    print("[OK] all paint3 parity tests passed")
