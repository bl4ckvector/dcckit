"""ui/shared/paint3.py

Light, drawn by QPainter -- the paint engine behind the 3.0 look.

PORTED FROM `design/zpaint.py`, which is itself a behaviour-port of the
Multi-Agent-Workflow tool's `app/paint.py`. The design harness stays the place a
LOOK is decided; this module is the place it is SHIPPED from. The two must not
drift, so `design/s1_analyze.py` and this file are checked against each other by
`test/test_paint3_parity.py`, which redraws the approved screen through THIS
module and pixel-compares it with `design/s1_analyze/FINAL.png`.

WHY EVERYTHING COMPOSITES ADDITIVELY (`CompositionMode_Plus`). That single choice
is most of the difference between the approved look and a flat one. Alpha
blending a colour into a dark background is PAINT: it can only move toward the
colour, so a "glow" ends up a coloured smudge that stops dead at the widget
border. Light ADDS, and it spills.

No shader, no plugin, no CSS blur Qt does not have -- all QPainter, so it works
in a live widget, offscreen, and in the Nuitka exe alike.

RELATIONSHIP TO `splash_v3.py`. The splash carries its own small copy of `bloom`
/ `grain` / `mix`, plus a `frost` this module does not have. They are
deliberately NOT merged: the splash is shipping code that was debugged inside a
frozen build, and its whole module split exists so a design change cannot reach
it. If the two ever need to converge, converge them THEN and re-run the splash
pixel-diff -- not as a side effect of screen work.

ASCII-only source. hou / pxr are never imported here.
"""

import math
import random

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import (
    QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPixmap,
    QPolygonF, QRadialGradient,
)


# ---------------------------------------------------------------------------
# colour
# ---------------------------------------------------------------------------

def mix(a, b, t):
    """Blend two colours. `t` 0 gives `a`, 1 gives `b`."""
    ca, cb = QColor(a), QColor(b)
    return QColor(
        int(ca.red() + (cb.red() - ca.red()) * t),
        int(ca.green() + (cb.green() - ca.green()) * t),
        int(ca.blue() + (cb.blue() - ca.blue()) * t))


def lift(colour, white, t=0.30):
    """Toward white. Text printed ON its own glow needs this or it goes soft.

    Returns a NAME string, not a QColor -- kept exactly as `design/zpaint.lift`
    spells it, because the callers ported alongside it pass the result straight
    into `QColor(...)` and a signature change here is a silent colour change.
    """
    return mix(colour, white, t).name()


def ink(background, white, ink_dark):
    """Black or white, whichever is readable on `background`.

    Measured, not guessed: amber needs dark ink and deep blue needs light, and
    only the luminance knows which.
    """
    c = QColor(background)
    lum = 0.2126 * c.redF() + 0.7152 * c.greenF() + 0.0722 * c.blueF()
    return ink_dark if lum > 0.55 else white


def rounded(rect, radius):
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect), radius, radius)
    return path


# ---------------------------------------------------------------------------
# additive light
# ---------------------------------------------------------------------------

#: A hot small core with a long faint tail. One linear ramp never looks like a
#: bloom; these are (position, brightness) pairs down the falloff.
FALLOFF = ((0.0, 1.0), (0.14, 0.70), (0.34, 0.30), (0.62, 0.09), (1.0, 0.0))
TIGHT = ((0.0, 1.0), (0.08, 0.62), (0.24, 0.20), (0.55, 0.05), (1.0, 0.0))
#: Defocused: nearly flat in the middle, soft at the rim, with a faint
#: brightening just inside the edge.
BOKEH = ((0.0, 0.72), (0.55, 0.78), (0.80, 0.95), (0.93, 0.55), (1.0, 0.0))

#: A LONG FALLOFF WITH NO KNEE IN IT.
#:
#: Harshal, 2026-08-31, on the shipped drop card: *"this gradient separation is
#: very prominant and sharp.. it doesnt feel like smoothly blending"*. He was
#: right, and `FALLOFF` was one of three causes: its steepest drop is between
#: 0.14 and 0.34, which on a 200px button is invisible and on a 1000px blob
#: lands as a soft-edged DISC. Seventeen stops on `(1-t)^3` has no straight
#: section anywhere, so there is no edge for the eye to find.
VELVET = tuple((i / 16.0, (1.0 - i / 16.0) ** 3.0) for i in range(17))


def veil(painter, rect, cx, cy, radius, colour, alpha, stops=14):
    """An enormous, very soft radial TINT -- not a glow.

    NORMAL COMPOSITING, NOT ADDITIVE, and that is the whole point. Additive
    light stacked on additive light builds a hot core, and a hot core is what
    eventually needs an edge. A veil only moves the ground colour toward a hue,
    so it can cover the entire card and still never show a boundary.

    Fourteen stops on a squared ramp for the same reason `VELVET` exists: a
    two-stop QRadialGradient over 1800px is a textbook banding generator.
    """
    if alpha <= 0.0 or radius <= 0.0:
        return
    g = QRadialGradient(QPointF(cx, cy), float(radius))
    for i in range(stops + 1):
        t = i / float(stops)
        c = QColor(colour)
        c.setAlphaF(max(0.0, min(1.0, alpha * ((1.0 - t) ** 1.6))))
        g.setColorAt(t, c)
    painter.fillRect(QRectF(rect), QBrush(g))


def bloom(painter, center, radius, colour, gain=0.55, bounds=None,
          falloff=FALLOFF, squash=1.0):
    """An additive glow.

    `squash` below 1 flattens it into an ellipse, and it matters more than it
    sounds: a round glow under a wide button balloons into the row above and
    smears the whole strip into one light, while a flattened one stays that
    button's own.
    """
    if gain <= 0.0 or radius <= 0.0:
        return
    painter.save()
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    center = QPointF(center)
    if squash != 1.0:
        painter.translate(center.x(), center.y())
        painter.scale(1.0, squash)
        painter.translate(-center.x(), -center.y())
        if bounds is not None:
            cy = center.y()
            bounds = QRectF(bounds.left(), cy + (bounds.top() - cy) / squash,
                            bounds.width(), bounds.height() / squash)
    grad = QRadialGradient(center, float(radius))
    base = QColor(colour)
    for pos, mul in falloff:
        c = QColor(base)
        c.setAlpha(int(round(max(0.0, min(1.0, gain * mul)) * 255)))
        grad.setColorAt(max(0.0, min(1.0, pos)), c)
    if bounds is None:
        bounds = QRectF(center.x() - radius, center.y() - radius,
                        radius * 2, radius * 2)
    painter.fillRect(QRectF(bounds), QBrush(grad))
    painter.restore()


def streak(painter, rect, colour, white, gain=0.5, height=2.0):
    """A bright horizontal filament -- the hot core of a rim light."""
    painter.save()
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    g = QLinearGradient(QPointF(rect.left(), 0), QPointF(rect.right(), 0))
    hot = QColor(mix(colour, white, 0.62))
    hot.setAlpha(int(max(0.0, min(1.0, gain)) * 255))
    dead = QColor(hot)
    dead.setAlpha(0)
    for pos, c in ((0.0, dead), (0.18, hot), (0.82, hot), (1.0, dead)):
        g.setColorAt(pos, c)
    painter.fillRect(QRectF(rect.left(), rect.center().y() - height / 2.0,
                            rect.width(), height), QBrush(g))
    painter.restore()


# ---------------------------------------------------------------------------
# surfaces
# ---------------------------------------------------------------------------

def glass(rect, top=0.058, bottom=0.012):
    """The faint white sheen that makes a dark panel read as a lit surface."""
    g = QLinearGradient(QPointF(rect.left(), rect.top()),
                        QPointF(rect.left(), rect.bottom()))
    g.setColorAt(0.0, QColor(255, 255, 255, int(top * 255)))
    g.setColorAt(1.0, QColor(255, 255, 255, int(bottom * 255)))
    return QBrush(g)


def bevel(painter, rect, alpha=0.16, span=0.76):
    """A 1px light line just INSIDE the top edge -- a lit edge, not a border.

    Every premium dark interface has this and no flat one does. It costs a
    single line and it is most of what separates "a box" from "a surface".
    """
    painter.save()
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    w = rect.width() * span
    x = rect.left() + (rect.width() - w) / 2.0
    g = QLinearGradient(QPointF(x, 0), QPointF(x + w, 0))
    mid = QColor(255, 255, 255, int(alpha * 255))
    end = QColor(255, 255, 255, 0)
    for pos, c in ((0.0, end), (0.5, mid), (1.0, end)):
        g.setColorAt(pos, c)
    painter.fillRect(QRectF(x, rect.top() + 0.6, w, 1.0), QBrush(g))
    painter.restore()


_GRAIN = {}


def grain(painter, rect, strength=8, tile=128, seed=7):
    """Very light film grain. Kills the plastic flatness of a big dark fill.

    The tile is built once and cached -- a per-pixel loop at 128x128 costs a few
    milliseconds on the first call and nothing afterwards. THIS MATTERS MORE IN
    THE APP THAN IN THE HARNESS: a design script draws one picture, a widget
    repaints on every resize and every hover.
    """
    if strength <= 0:
        return
    key = (strength, tile, seed)
    pix = _GRAIN.get(key)
    if pix is None:
        rnd = random.Random(seed)
        img = QImage(tile, tile, QImage.Format.Format_ARGB32)
        img.fill(QColor(0, 0, 0, 0))
        for y in range(tile):
            for x in range(tile):
                img.setPixelColor(x, y, QColor(255, 255, 255,
                                               rnd.randint(0, strength)))
        pix = QPixmap.fromImage(img)
        _GRAIN[key] = pix
    painter.save()
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    painter.drawTiledPixmap(QRectF(rect).toRect(), pix)
    painter.restore()


def mesh(painter, rect, spots):
    """The aurora: a few huge, very faint additive blobs.

    A flat near-black window is the single biggest reason a dark interface reads
    as ordinary. `spots` is (x fraction, y fraction, radius fraction, colour,
    gain).

    THE FRACTIONS ARE MEASURED AGAINST WHATEVER `rect` YOU HAND IT. On the 3.0
    Analyze screen the aurora is clipped INSIDE the drop card, so the card's
    rectangle is what must be passed -- handing it the window's would put half
    the spots outside the clip and the box would wear a lopsided corner of a
    ring instead of the ring.
    """
    for fx_, fy, radius, colour, gain in spots:
        bloom(painter,
              QPointF(rect.left() + rect.width() * fx_,
                      rect.top() + rect.height() * fy),
              max(rect.width(), rect.height()) * radius, colour, gain,
              bounds=rect)


def wash(rect, fill, tint, ground, alpha,
         grad_top=0.30, grad_mid=0.06, grad_bot=0.35, scale=1.0):
    """The full-bleed card gradient: one diagonal ramp filling the whole card.

    THREE STOPS, AND THE MIDDLE ONE IS THE POINT. A straight two-stop ramp puts
    its most saturated end in the top-left CORNER, which is exactly where a
    headline sits, so the one part that has to be READ fights the strongest
    colour. The middle stop lands the card tone back at 45% and holds it under
    the text; the last sinks toward the window's ground so the bottom edge still
    separates from whatever sits below.

    THE ALPHA IS CARRIED ON EVERY STOP, not applied to the finished brush. A
    gradient of opaque colours drawn over the aurora would make the card the one
    flat thing on a lit window.
    """
    a = int(max(0.0, min(1.0, alpha)) * 255)
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    stops = ((0.0, mix(fill, tint, min(0.72, grad_top * scale))),
             (0.45, mix(fill, tint, grad_mid * scale)),
             (1.0, mix(fill, ground, grad_bot)))
    for at, colour in stops:
        colour.setAlpha(a)
        grad.setColorAt(at, colour)
    return grad


def prism(painter, rect, colour, t=0.0, count=3, gain=0.20, clip=None):
    """Slow diagonal shafts of light rising out of the glow.

    A BUTTON EFFECT. Across a 1870 px card each shaft becomes a 250 px polygon
    whose straight edge is plainly visible, and it reads as gradient banding
    rather than as light -- round 1 of the Analyze screen shipped it and it was
    the worst thing in the picture. Kept because a small control can still use
    it; do not put it on a card.
    """
    painter.save()
    if clip is not None:
        painter.setClipPath(clip)
    else:
        painter.setClipRect(QRectF(rect))
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    painter.setPen(Qt.NoPen)
    w, h = rect.width(), rect.height()
    for i in range(count):
        f = (i + 1) / float(count + 1)
        slide = math.sin(2 * math.pi * (t * 0.05 + i * 0.31)) * w * 0.04
        x0 = rect.left() + w * (0.30 + f * 0.66) + slide
        wide = w * (0.13 + 0.09 * f)
        poly = QPolygonF([
            QPointF(x0, rect.bottom() + 6),
            QPointF(x0 + wide, rect.bottom() + 6),
            QPointF(x0 + wide + h * 0.8, rect.top() - 6),
            QPointF(x0 + h * 0.8, rect.top() - 6)])
        g = QLinearGradient(QPointF(0, rect.bottom()), QPointF(0, rect.top()))
        c0 = QColor(colour)
        c0.setAlpha(int(gain * 255 * (1.0 - f * 0.35)))
        c1 = QColor(colour)
        c1.setAlpha(0)
        g.setColorAt(0.0, c0)
        g.setColorAt(1.0, c1)
        painter.setBrush(QBrush(g))
        painter.drawPolygon(poly)
    painter.restore()
