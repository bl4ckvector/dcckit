"""ui/shared/splash_v3_layout.py

Layout V2 "VIDEO RAIL" -- the composition itself, built from `splash_v3`.

Split from the parts module for one reason: the STATIC half of this picture is
rendered once and cached, and keeping the cache-building code next to the
per-frame code is what stops the two drifting apart. `build_static()` and
`draw()` must always agree about where things sit.

WHAT IS STATIC AND WHAT IS NOT:
    static (built once, blitted)  the aurora, the frost, the tile, the eyebrow,
                                  the wordmark, the rule, the description, the
                                  chips, the version lines, the credit, the
                                  renderer marks
    live (redrawn every frame)    the video rail, the lit seam, the boot log,
                                  the status line, the progress bar

That division is the whole reason this splash can afford real frosted glass at
60 fps: nothing behind the glass ever moves, because the video is beside it
rather than under it.

ASCII-only source. hou / pxr are never imported here.
"""

from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QImage, QPainter, QPainterPath, QPen, QPixmap,
)

from ui.shared import splash_v3 as v3


def _cover(p, img, rect, dark=0):
    """Paint `img` into `rect`, cropped to fill.

    COVER, NOT FIT. The clip is 1080x1920 portrait and this rail is tall and
    narrow but not that tall; fitting it would letterbox black bars into the
    middle of the splash.
    """
    iw, ih = img.width(), img.height()
    if iw <= 0 or ih <= 0:
        return
    scale = max(rect.width() / iw, rect.height() / ih)
    sw, sh = iw * scale, ih * scale
    p.save()
    # INTERSECT, NOT REPLACE. `setClipRect(rect)` defaults to Qt.ReplaceClip,
    # which throws away the rounded-card clip the caller set -- so the video
    # painted straight into the two square corners of the rail and the splash
    # showed a hard-edged box overlapping its own rounded corner on the left
    # while the right side stayed clean. The right side was fine only because
    # it is drawn AFTER this save/restore pair puts the card clip back.
    p.setClipRect(rect, Qt.ClipOperation.IntersectClip)
    p.drawImage(QRectF(rect.x() + (rect.width() - sw) / 2.0,
                       rect.y() + (rect.height() - sh) / 2.0, sw, sh), img)
    if dark:
        p.fillRect(rect, QColor(0, 0, 0, dark))
    p.restore()


def _fallback_rail(p, rect):
    """If the video will not decode, the rail still has to look deliberate.

    AT 2.2x THE NORMAL GAIN, and that is not a guess: rendered and looked at,
    the aurora at its panel strength left this rail reading as a plain black
    box beside a lit panel - which looks like the splash failed rather than
    like it chose not to play a video. The rail is 306 px wide against a 462 px
    height, so the blob radii (fractions of the LONGEST side) are wide relative
    to it and most of each blob falls outside; turning the gain up is what puts
    the light back inside the visible strip.
    """
    p.fillRect(rect, QColor(v3.BG))
    v3.aurora(p, rect, gain=2.2)
    v3.grain(p, rect, 8)


def build_static(card_w, card_h, version):
    """The right-hand glass panel, rendered ONCE.

    Everything here is fixed for the life of the splash, so paying for the
    aurora, the frost blur and the type once at construction costs a few
    milliseconds and saves doing it 480 times.
    """
    w = int(card_w - v3.SPLIT)
    h = int(card_h)
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))

    # --- pass 1: the ground the glass will see through itself ---------------
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.fillRect(QRectF(0, 0, w, h), QColor(v3.BG))
    v3.aurora(p, QRectF(0, 0, w, h))
    v3.grain(p, QRectF(0, 0, w, h), 8)
    p.end()

    back = QImage(img)          # what the frost is allowed to see

    # --- pass 2: the glass, then the static content --------------------------
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    v3.frost(p, back, QRectF(0, 0, w, h), blur=8, dark=112, tint=v3.ACCENT,
             tint_a=0.04)

    x = v3.PAD
    label_blue = v3.lift(v3.BLUE, v3.LABEL_BLUE_LIFT, toward="#FFFFFF")

    # the product tile + the wordmark beside it: the size jump that carries
    # the whole identity block
    t = QRectF(x, 42, 62, 62)
    v3.tile(p, t, v3.houdini_mark(v3.ink_on(v3.ACCENT), 38), radius=13)

    # THE EYEBROW: BIGGER, LIGHTER, LESS TRACKED. Harshal, 2026-08-30: *"this
    # fonts or texts looks squeezed horizontally.. not readable actually and
    # also reduce the boldness slightly."*
    #
    # It reads squeezed because of a combination, not one setting: Montserrat
    # at Bold has fairly narrow caps, 9 px is below where its counters survive,
    # and 2.6 px of tracking opens the GAPS without widening the LETTERS - so
    # the glyphs look compressed between airy spaces, which is exactly the
    # "squeezed" effect. Bigger + lighter + less tracking fixes all three.
    v3._text(p, t.right() + 18, 60, v3.EYEBROW,
             v3.font(10, QFont.Weight.DemiBold, 2.0), v3.lift(v3.ACCENT, 0.30))

    # VERSION at the TOP-RIGHT, opposite the eyebrow (Harshal 2026-09-10:
    # "also keep version here at the top"). Moved up from above the progress bar.
    _vf = v3.font(9.5, QFont.Weight.Medium, 1.0)
    _vs = "Version %s" % version
    _vw = QFontMetrics(_vf).horizontalAdvance(_vs)
    v3._text(p, (w - v3.PAD) - _vw, 34, _vs, _vf, v3.TEXT_FAINT)

    # BOTH WORDS BOLD, on his call. The light/bold pairing was the Adobe
    # wordmark trick; he wants the weight even, so the size jump against the
    # eyebrow now carries the hierarchy on its own.
    fw = v3.font(25, QFont.Weight.Bold, 0.5)
    wa = v3._text(p, t.right() + 18, 90, v3.WORD_A + " ", fw, v3.TEXT)
    gap = QFontMetrics(fw).horizontalAdvance(" ")
    _wb_x = t.right() + 18 + wa + gap
    v3._text(p, _wb_x, 90, v3.WORD_B, fw, v3.TEXT)
    _title_right = _wb_x + QFontMetrics(fw).horizontalAdvance(v3.WORD_B)

    # DEVELOPER CREDIT as a small byline UNDER the main title (Harshal 2026-09-10:
    # "bring this tag here at the bottom of the main title ... font size smaller",
    # then "set it to right ... Harshal Raval text color should match ... blue one").
    # RIGHT-aligned to the content column's right edge; the name in the SAME blue the
    # tool uses (app_core.PASS_HIGHLIGHT_BLUE == #60a5e5), so window + splash match.
    _cf1 = v3.font(8, QFont.Weight.Medium, 0.5)
    _cf2 = v3.font(8, QFont.Weight.DemiBold, 0.5)
    _cs1, _cs2 = "Developed by  ", "Harshal Raval"
    _cw1 = QFontMetrics(_cf1).horizontalAdvance(_cs1)
    _cw2 = QFontMetrics(_cf2).horizontalAdvance(_cs2)
    # RIGHT edge aligns with the TITLE's right edge (end of "Launcher"), not the
    # rule (Harshal 2026-09-10: "align with launcher text").
    _cx = _title_right - (_cw1 + _cw2)
    v3._text(p, _cx, 112, _cs1, _cf1, v3.TEXT_OFF)
    v3._text(p, _cx + _cw1, 112, _cs2, _cf2, "#60A5E5")

    # a rule, not a box: it gives the column an edge to hang from without
    # putting a second rectangle inside the panel
    # THE RULE RUNS THE FULL CONTENT WIDTH. It was 150 px, which stopped under
    # the middle of the wordmark and read as an accident; he drew it out to the
    # right-hand edge of the text column. It now ends where the description
    # lines and the chips end, so the block has one consistent measure.
    rule_w = w - v3.PAD * 2
    from PySide6.QtGui import QLinearGradient
    g = QLinearGradient(QPointF(x, 0), QPointF(x + rule_w, 0))
    # THE RULE UNDER THE TITLE IS BLUE (Harshal 2026-09-10, "elem_02") -- the
    # app's label blue, matching the capsules, so the block carries a little
    # blue to balance the orange. The artwork stays untouched.
    g.setColorAt(0.0, QColor(v3.UI_BLUE))
    g.setColorAt(0.72, QColor(v3.UI_BLUE))
    g.setColorAt(1.0, QColor(0, 0, 0, 0))
    p.fillRect(QRectF(x, 128, rule_w, 1.6), g)

    df = v3.font(10.5, QFont.Weight.Normal)
    v3._text(p, x, 156, v3.DESC[0], df, v3.TEXT_FAINT)
    v3._text(p, x, 172, v3.DESC[1], df, v3.TEXT_FAINT)

    v3.chips(p, x, 206, max_w=w - v3.PAD * 2)

    # (Version moved to the TOP-RIGHT, 2026-09-10.) The one-line descriptor stays
    # here above the progress bar.
    mf = v3.font(9.5, QFont.Weight.Medium, 1.1)
    v3._text(p, x, 345, "USD / Solaris render pipeline launcher", mf,
             v3.TEXT_OFF)

    # (the developer credit moved UP to under the main title, 2026-09-10 -- see above)

    right = w - v3.PAD
    for i, name in enumerate(("solaris", "karma", "renderman")):
        v3.renderer_mark(p, name, v3.TEXT_FAINT, right - 34 * (2 - i), h - 28,
                         17)
    p.end()
    return QPixmap.fromImage(img)


def _steps_state(progress):
    """Which boot-log lines are done, which one is running.

    Tied to the progress bar rather than to real work: the bar is already a
    truthful 0->100% over the splash's fixed duration, and inventing a second,
    unrelated clock for the log would make the two disagree on screen.
    """
    n = len(v3.STEPS)
    out = []
    for i in range(n):
        done_at = (i + 1) / float(n)
        start_at = i / float(n)
        if progress >= done_at:
            out.append(1.0)
        elif progress >= start_at:
            out.append(0.5)
        else:
            out.append(0.0)
    return out


def draw(p, card_w, card_h, static_pm, frame_img, progress, status, radius=22,
         phase=0.0):
    """One frame. `phase` (0..1, wrapping) drives the travelling border."""
    card = QRectF(0.5, 0.5, card_w - 1, card_h - 1)
    clip = QPainterPath()
    clip.addRoundedRect(card, radius, radius)
    p.setClipPath(clip)

    rail = QRectF(0, 0, v3.SPLIT, card_h)
    if frame_img is not None and not frame_img.isNull():
        _cover(p, frame_img, rail, dark=28)
    else:
        _fallback_rail(p, rail)

    if static_pm is not None and not static_pm.isNull():
        p.drawPixmap(int(v3.SPLIT), 0, static_pm)

    # THE SEAM IS LIT. Where footage meets glass, a 2 px accent edge plus a
    # hard-squashed bloom; without it the join reads as an accident of
    # cropping rather than as a decision.
    p.fillRect(QRectF(v3.SPLIT - 1, 0, 2, card_h), QColor(v3.ACCENT))
    v3.bloom(p, QPointF(v3.SPLIT, card_h / 2.0), 150, v3.ACCENT, 0.22,
             squash=3.0)

    # --- the live half -------------------------------------------------------
    x = v3.SPLIT + v3.PAD
    states = _steps_state(progress)
    sf = v3.font(10.5, QFont.Weight.DemiBold, 0.4)
    y = 248
    for label, state in zip(v3.STEPS, states):
        if state >= 1.0:
            col, dot = v3.TEXT_DIM, QColor(v3.OK)
        elif state > 0.0:
            col, dot = v3.TEXT, QColor(v3.lift(v3.ACCENT, 0.35))
        else:
            col, dot = v3.TEXT_OFF, QColor(v3.TEXT_OFF)
        p.setPen(Qt.NoPen)
        p.setBrush(dot)
        if state >= 1.0:
            pen = QPen(dot, 2.0)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPolyline([QPointF(x + 1, y), QPointF(x + 4, y + 3),
                            QPointF(x + 10, y - 4)])
        else:
            p.drawEllipse(QPointF(x + 5, y), 2.4, 2.4)
        v3._text(p, x + 20, y, label, sf, col)
        y += 21

    bar = QRectF(x, card_h - 64, card_w - x - v3.PAD - 54, 6)
    v3._text(p, x, bar.top() - 14, status,
             v3.font(10, QFont.Weight.Medium, 0.8), v3.TEXT_DIM)
    v3.progress_bar(p, bar, progress)
    v3._text(p, bar.right() + 12, bar.center().y(),
             "%d%%" % int(round(progress * 100)),
             v3.font(11, QFont.Weight.Bold, 0.4), v3.lift(v3.ACCENT, 0.42))

    # THE TRAVELLING BORDER, drawn last so nothing paints over it. Two lights -
    # one orange, one blue/cyan - orbiting the card clockwise, echoing the
    # colours moving in the video rail beside them.
    p.setClipping(False)
    inset = QRectF(1.0, 1.0, card_w - 2.0, card_h - 2.0)
    edge = QPainterPath()
    edge.addRoundedRect(inset, radius - 1, radius - 1)
    v3.border_lights(p, edge, phase, width=2.0)
