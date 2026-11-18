"""ui/shared/icons3.py

The 3.0 icons -- hand-drawn QPainter vectors, plus the real SideFX swirl.

PORTED FROM `design/zicon.py` (the subset Screen 1 uses). Two rules behind every
mark here, both paid for on this project:

1. **NEVER A FONT GLYPH.** A typed unicode arrow / tick / caret renders as a
   TOFU BOX and raises nothing and logs nothing -- Montserrat carries no
   geometric-shapes block, and Qt's offscreen platform ships no native caption
   glyphs either. Screen 2's pools dropdown and Screen 1's caption buttons were
   both bitten by this, by different routes. Every arrow in this file is drawn.
2. **NEVER A BRAND PNG for a UI mark.** A recoloured logo cannot follow the
   palette. The ONE exception is the Houdini swirl, which is the product's own
   identity rather than a UI affordance -- and it comes out of the Qt resource
   system, not off the disk, for the reason in
   `[[qt-resource-vs-disk-in-frozen-exe]]`.

Icons are CACHED by (name, colour, size, stroke): a widget repaints on every
hover and resize, and rebuilding a pixmap per paint is exactly the quiet cost
that turns a smooth window into a stuttering one. The harness could afford to
skip this; the app cannot.

ASCII-only source. hou / pxr are never imported here.
"""

import math

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import (
    QColor, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
)

NAMES = ("search", "layers", "log", "play", "rocket", "clear", "gear", "cog",
         "tray",
         "cross", "check", "m_workstation", "f_servers",
         "chev_down", "chev_right",
         # Screen 2's column headings
         "folder", "frames", "res", "priority", "chunk", "pools")

#: How much of its box the Houdini badge fills. It needs a little air beside a
#: text baseline; the artwork itself already carries ~7% margin.
SWIRL_FIT = 0.92

#: The Houdini mark artwork, best first.
#:
#: `houdini_swirl.png` is baked from **Houdini's own** `MISC/logo.svg`
#: (`Houdini 20.5.445/houdini/config/Icons/icons.zip`) at 512 px, cropped to its
#: ink and re-mounted with a real margin -- so it is vector-clean and has room
#: around it. `houdini_badge_flat.png` is the older bundled copy and is the same
#: badge without the margin; it stays as the fallback so a missing asset can
#: never leave the titlebar blank.
SWIRL_SOURCES = (":/icons/houdini_swirl.png", ":/icons/houdini_badge_flat.png")

_CACHE = {}


def _pen(colour, w):
    p = QPen(QColor(colour), w)
    p.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return p


def icon(name, colour, size=18, stroke=1.7):
    """One icon as a transparent QPixmap, `size` square.

    An unknown name returns an EMPTY pixmap rather than raising: a window must
    not die because a caller asked for a mark that has not been drawn yet, and
    an obviously missing icon is easy to see in a screenshot.
    """
    key = (name, str(colour), int(size), round(float(stroke), 2))
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    pm = QPixmap(int(size), int(size))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = float(size)
    p.setPen(_pen(colour, stroke))
    p.setBrush(Qt.NoBrush)
    try:
        _draw(p, name, colour, s, stroke)
    finally:
        p.end()
    _CACHE[key] = pm
    return pm


def cog_path(cx, cy, r_out, teeth=8, root=0.76, hole=0.34, tip=0.34):
    """The silhouette of a gear, as one filled path with a hole punched in it.

    `root` is the valley radius as a fraction of `r_out`, `hole` the centre bore,
    `tip` the share of one tooth pitch the tooth TIP occupies. The tooth flanks
    are drawn by stepping tip -> root at a wider angle, which is what gives the
    teeth their trapezoid taper; equal angles make a flower, not a gear.

    ODD-EVEN FILL is what makes the bore a HOLE. With the default winding rule
    the inner circle is simply filled in and the result is a cogwheel-shaped
    blob -- readable at 60 px and a smudge at 17.

    Shared by `icon("cog")` and by `controls3.gear()` so the tab-strip mark and
    any button icon are the same shape at two sizes.
    """
    path = QPainterPath()
    step = math.pi * 2.0 / teeth
    w_tip = step * tip / 2.0
    w_root = step * 0.5 * 0.92
    r_root = r_out * root
    for i in range(teeth):
        base = -math.pi / 2.0 + i * step
        for ang, rad in ((base - w_root, r_root), (base - w_tip, r_out),
                         (base + w_tip, r_out), (base + w_root, r_root)):
            pt = QPointF(cx + math.cos(ang) * rad, cy + math.sin(ang) * rad)
            if i == 0 and ang == base - w_root:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
    path.closeSubpath()
    path.addEllipse(QPointF(cx, cy), r_out * hole, r_out * hole)
    path.setFillRule(Qt.FillRule.OddEvenFill)
    return path


def _draw(p, name, colour, s, stroke):
    if name == "search":
        # ANALYZE. A magnifier, not a chart: the tab reads a scene and reports,
        # it does not plot anything.
        p.drawEllipse(QPointF(s * 0.44, s * 0.42), s * 0.24, s * 0.24)
        p.drawLine(QPointF(s * 0.62, s * 0.60), QPointF(s * 0.82, s * 0.80))

    elif name == "layers":
        # RENDER PASSES. Stacked sheets seen edge-on - one pass per sheet.
        for i, y in enumerate((0.30, 0.50, 0.70)):
            poly = QPolygonF([
                QPointF(s * 0.50, s * (y - 0.14)),
                QPointF(s * 0.86, s * y),
                QPointF(s * 0.50, s * (y + 0.14)),
                QPointF(s * 0.14, s * y)])
            if i == 0:
                p.setBrush(QColor(colour))
                p.drawPolygon(poly)
                p.setBrush(Qt.NoBrush)
            else:
                p.drawPolygon(poly)

    elif name == "log":
        # ANALYSIS LOG. A page with lines on it.
        p.drawRoundedRect(QRectF(s * 0.20, s * 0.14, s * 0.60, s * 0.72),
                          s * 0.10, s * 0.10)
        for y in (0.34, 0.50, 0.66):
            p.drawLine(QPointF(s * 0.34, s * y), QPointF(s * 0.66, s * y))

    elif name == "play":
        # START ANALYZING. Filled, because it is the one thing on the screen
        # that starts work - an outline triangle reads as "preview".
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(colour))
        p.drawPolygon(QPolygonF([
            QPointF(s * 0.30, s * 0.20),
            QPointF(s * 0.82, s * 0.50),
            QPointF(s * 0.30, s * 0.80)]))

    elif name == "rocket":
        # LAUNCH RENDER. A capsule with a nose, two fins and a porthole, going
        # up -- the button says LAUNCH, and this is the most literal reading of
        # it. Harshal picked it as L2 off `design/s2_launch.py` on 2026-08-29,
        # replacing an arrow-into-a-rack that collapsed into two grey dashes at
        # 17 px and read as a stray arrow.
        #
        # PORTED VERBATIM from `design/zicon.py`. The explicit join/cap calls
        # below are redundant -- `_pen` already sets both -- and are kept so the
        # two copies of this mark stay line-for-line comparable.
        pen = _pen(colour, stroke)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        path = QPainterPath()
        path.moveTo(s * 0.50, s * 0.08)
        path.cubicTo(s * 0.74, s * 0.30, s * 0.72, s * 0.52, s * 0.66, s * 0.70)
        path.lineTo(s * 0.34, s * 0.70)
        path.cubicTo(s * 0.28, s * 0.52, s * 0.26, s * 0.30, s * 0.50, s * 0.08)
        p.drawPath(path)
        p.drawEllipse(QPointF(s * 0.50, s * 0.36), s * 0.085, s * 0.085)
        # fins
        p.drawPolyline(QPolygonF([
            QPointF(s * 0.34, s * 0.54), QPointF(s * 0.17, s * 0.72),
            QPointF(s * 0.30, s * 0.72)]))
        p.drawPolyline(QPolygonF([
            QPointF(s * 0.66, s * 0.54), QPointF(s * 0.83, s * 0.72),
            QPointF(s * 0.70, s * 0.72)]))
        # exhaust
        pen2 = _pen(colour, stroke * 0.85)
        pen2.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen2)
        p.drawLine(QPointF(s * 0.43, s * 0.80), QPointF(s * 0.43, s * 0.90))
        p.drawLine(QPointF(s * 0.57, s * 0.80), QPointF(s * 0.57, s * 0.90))

    elif name == "clear":
        # CLEAR QUEUE. A bin, not a cross: a cross means "close this", and the
        # button throws work away. The difference matters at the moment it is
        # clicked by mistake.
        p.drawLine(QPointF(s * 0.18, s * 0.28), QPointF(s * 0.82, s * 0.28))
        p.drawLine(QPointF(s * 0.40, s * 0.28), QPointF(s * 0.42, s * 0.17))
        p.drawLine(QPointF(s * 0.42, s * 0.17), QPointF(s * 0.58, s * 0.17))
        p.drawLine(QPointF(s * 0.58, s * 0.17), QPointF(s * 0.60, s * 0.28))
        path = QPainterPath()
        path.moveTo(s * 0.26, s * 0.28)
        path.lineTo(s * 0.32, s * 0.84)
        path.lineTo(s * 0.68, s * 0.84)
        path.lineTo(s * 0.74, s * 0.28)
        p.drawPath(path)
        for x in (0.44, 0.56):
            p.drawLine(QPointF(s * x, s * 0.40), QPointF(s * x, s * 0.72))

    elif name in ("gear", "cog"):
        # A REAL COG. Harshal, 2026-08-30, on what shipped: *"we fixed this icon
        # but still it not updated here."*
        #
        # What shipped was a circle with eight straight rays coming out of it,
        # which is the universal drawing of a SUN, not of a setting. The two are
        # only distinguishable by their SILHOUETTE: a cog's teeth are joined to
        # its body and its body is a ring with a hole, while a sun's rays are
        # detached strokes around a disc. No amount of stroke tuning fixes a
        # sun; it has to be drawn as a solid.
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(colour))
        p.drawPath(cog_path(s * 0.5, s * 0.5, s * 0.47))

    elif name == "cross":
        # DISMISS. A cross means "clear this away" -- distinct from the BIN,
        # which means "throw the work away". Used by the drop area's clear
        # affordance, which in 2.0 was a typed U+2715 in a QPushButton's text.
        p.drawLine(QPointF(s * 0.26, s * 0.26), QPointF(s * 0.74, s * 0.74))
        p.drawLine(QPointF(s * 0.74, s * 0.26), QPointF(s * 0.26, s * 0.74))

    elif name == "tray":
        # THE DROP MARK. An arrow dropping INTO an open tray - the most literal
        # reading of "drop it here" there is, and the one that needs no
        # learning. It REPLACES the server rack the 2.0 build carried; Harshal,
        # 2026-08-29: *"find a good icon this is not looking so cool."* He was
        # right for a reason worth keeping: a rack says "send this to the farm",
        # which is what the MODE is, not what this box does. This box takes a
        # file off his desktop.
        p.drawLine(QPointF(s * 0.50, s * 0.12), QPointF(s * 0.50, s * 0.52))
        p.drawPolyline(QPolygonF([
            QPointF(s * 0.33, s * 0.36),
            QPointF(s * 0.50, s * 0.54),
            QPointF(s * 0.67, s * 0.36)]))
        p.drawPolyline(QPolygonF([
            QPointF(s * 0.16, s * 0.62),
            QPointF(s * 0.16, s * 0.84),
            QPointF(s * 0.84, s * 0.84),
            QPointF(s * 0.84, s * 0.62)]))

    # -----------------------------------------------------------------------
    # THE TWO MODE MARKS - Screen 0.
    #
    # Harshal picked these off `design/s4_mode/ICONS.png` on 2026-08-31: *"L-B
    # and F-D for icons."* They replace the 2.0 dialog's pair (an outlined
    # monitor and an outlined three-bar rack), which failed for one reason worth
    # keeping written down: at the ~27 px they are drawn at, BOTH of those were
    # "a few horizontal strokes inside a rectangle", so the two options wore
    # what read as the same mark twice - and telling the two options apart at a
    # glance is the only job an icon has on this screen.
    #
    # These two differ by SILHOUETTE, which is the only difference that survives
    # being small: one compact object with a screen beside it, against two tall
    # cabinets. Both are drawn in the same stroke weight as the rest of this
    # file and both carry at least one FILLED element (the lamps), because a
    # purely outlined mark is thin against the solid accent block it sits in.
    # -----------------------------------------------------------------------

    # -----------------------------------------------------------------------
    # SCREEN 2'S COLUMN MARKS. One per column heading in the passes list, ported
    # from `design/zicon.py` with the Screen 2 row kit on 2026-08-31.
    # -----------------------------------------------------------------------

    elif name == "folder":
        # OUTPUT PATH - an open folder: a back panel with a tab, and a front
        # flap tilted away from it.
        #
        # THE FIRST VERSION RAN OFF THE CANVAS. Its front flap reached x=1.00,
        # so with a stroke on it the right-hand corner was clipped by the pixmap
        # edge and the shape came back as a lopsided trapezoid with no folder in
        # it. Every coordinate here now stops at 0.90 so the stroke has room --
        # an icon is drawn to its OPTICAL margin, not to its box.
        p.drawPolyline(QPolygonF([
            QPointF(s * 0.10, s * 0.82),
            QPointF(s * 0.10, s * 0.24),
            QPointF(s * 0.38, s * 0.24),
            QPointF(s * 0.46, s * 0.36),
            QPointF(s * 0.78, s * 0.36),
            QPointF(s * 0.78, s * 0.50)]))
        path = QPainterPath()
        path.moveTo(s * 0.10, s * 0.82)
        path.lineTo(s * 0.24, s * 0.50)
        path.lineTo(s * 0.90, s * 0.50)
        path.lineTo(s * 0.76, s * 0.82)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "frames":
        # FRAME RANGE. Two brackets with a run of ticks between them - a span,
        # which is what a frame range IS.
        #
        # NOT A FILM STRIP. A strip needs sprocket holes to be a strip, and four
        # holes inside a 13 px square is a dotted smudge.
        p.drawPolyline(QPolygonF([
            QPointF(s * 0.26, s * 0.20), QPointF(s * 0.14, s * 0.20),
            QPointF(s * 0.14, s * 0.80), QPointF(s * 0.26, s * 0.80)]))
        p.drawPolyline(QPolygonF([
            QPointF(s * 0.74, s * 0.20), QPointF(s * 0.86, s * 0.20),
            QPointF(s * 0.86, s * 0.80), QPointF(s * 0.74, s * 0.80)]))
        for x in (0.38, 0.50, 0.62):
            p.drawLine(QPointF(s * x, s * 0.38), QPointF(s * x, s * 0.62))

    elif name == "res":
        # RESOLUTION. A frame with its corner pulled - the universal "how big is
        # the picture" mark, and the one shape here that is unmistakably a frame.
        p.drawRect(QRectF(s * 0.14, s * 0.22, s * 0.60, s * 0.46))
        p.drawPolyline(QPolygonF([
            QPointF(s * 0.58, s * 0.86), QPointF(s * 0.86, s * 0.86),
            QPointF(s * 0.86, s * 0.58)]))

    elif name == "priority":
        # PRIORITY. Three bars climbing left to right - higher is louder, which
        # is exactly the number in that column.
        pen = _pen(colour, stroke)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        for i, (x, top) in enumerate(((0.22, 0.66), (0.50, 0.46), (0.78, 0.22))):
            p.drawLine(QPointF(s * x, s * 0.82), QPointF(s * x, s * top))

    elif name == "chunk":
        # CHUNK SIZE. One long bar cut into pieces - the job, divided into
        # tasks. Gaps and not dividers: a divider line at this size merges with
        # the outline it crosses.
        for x in (0.14, 0.40, 0.66):
            p.drawRoundedRect(QRectF(s * x, s * 0.36, s * 0.20, s * 0.28),
                              s * 0.05, s * 0.05)

    elif name == "pools":
        # POOLS. Two bays with a lamp each - the rack mark, shortened. The full
        # three-bay rack means DEADLINE MODE elsewhere in this app; the pool is
        # a part of the farm, so it is a smaller piece of the same shape.
        for i in range(2):
            y = s * 0.26 + i * (s * 0.30)
            p.drawRoundedRect(QRectF(s * 0.14, y, s * 0.72, s * 0.20),
                              s * 0.06, s * 0.06)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(colour))
            p.drawEllipse(QPointF(s * 0.28, y + s * 0.10), s * 0.04, s * 0.04)
            p.setPen(_pen(colour, stroke))
            p.setBrush(Qt.NoBrush)

    elif name in ("chev_down", "chev_right"):
        # THE FOLD ARROW on a hip group. Down = open, right = closed.
        #
        # A TRIANGLE AND NOT A CARET, unlike the 2.0 build. That one draws a text
        # glyph and its delegate then has to hand-tune a gutter to fit it -- the
        # `[[qt-sizehint-custom-paint-indent]]` scar, where a mismatched sizeHint
        # let `resizeColumnToContents` undersize column 0 and clip the row count.
        # Drawn as geometry it is exactly as wide as it is asked to be, so the
        # gutter is a number we choose rather than one we discover.
        #
        # It is also NOT a typed unicode arrow. Montserrat has no
        # geometric-shapes block and a missing glyph renders as a tofu box while
        # raising nothing -- the same trap that ate the pools dropdown's caret.
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(colour))
        if name == "chev_down":
            p.drawPolygon(QPolygonF([
                QPointF(s * 0.22, s * 0.36),
                QPointF(s * 0.78, s * 0.36),
                QPointF(s * 0.50, s * 0.70)]))
        else:
            p.drawPolygon(QPolygonF([
                QPointF(s * 0.36, s * 0.22),
                QPointF(s * 0.70, s * 0.50),
                QPointF(s * 0.36, s * 0.78)]))

    elif name == "check":
        # CONFIRM. Just the tick, never a box - the box belongs to whatever the
        # tick sits in, and an icon carrying its own frame can never be lit by
        # its container. Used by the popups' OK button.
        p.drawPolyline(QPolygonF([
            QPointF(s * 0.22, s * 0.52),
            QPointF(s * 0.42, s * 0.72),
            QPointF(s * 0.80, s * 0.28)]))

    elif name == "m_workstation":
        # LOCAL RENDER. The box under the desk, lamp on, beside its screen -
        # the machine that will actually do the work.
        p.drawRoundedRect(QRectF(s * 0.10, s * 0.20, s * 0.26, s * 0.64),
                          s * 0.05, s * 0.05)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(colour))
        p.drawEllipse(QPointF(s * 0.23, s * 0.31), s * 0.038, s * 0.038)
        p.setPen(_pen(colour, stroke * 0.9))
        p.setBrush(Qt.NoBrush)
        for y in (0.46, 0.55):
            p.drawLine(QPointF(s * 0.16, s * y), QPointF(s * 0.30, s * y))
        p.setPen(_pen(colour, stroke))
        p.drawRoundedRect(QRectF(s * 0.45, s * 0.28, s * 0.45, s * 0.34),
                          s * 0.05, s * 0.05)
        p.drawLine(QPointF(s * 0.675, s * 0.62), QPointF(s * 0.675, s * 0.76))
        p.drawLine(QPointF(s * 0.56, s * 0.78), QPointF(s * 0.79, s * 0.78))

    elif name == "f_servers":
        # DEADLINE LAUNCH. Two cabinets side by side - the farm as a PLACE.
        # Reads as "more than one machine" without asking anyone to decode a
        # network diagram, and its tall pair of bodies is nothing like the
        # workstation's single wide one.
        for x in (0.09, 0.55):
            p.drawRoundedRect(QRectF(s * x, s * 0.16, s * 0.36, s * 0.68),
                              s * 0.06, s * 0.06)
            for y in (0.34, 0.53):
                p.drawLine(QPointF(s * x, s * y),
                           QPointF(s * (x + 0.36), s * y))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(colour))
            for y in (0.25, 0.44):
                p.drawEllipse(QPointF(s * (x + 0.09), s * y),
                              s * 0.035, s * 0.035)
            p.setPen(_pen(colour, stroke))
            p.setBrush(Qt.NoBrush)


# ---------------------------------------------------------------------------
# the Houdini swirl
# ---------------------------------------------------------------------------

_SWIRL = {}


def houdini(colour, size=22):
    """The SideFX Houdini mark as its BADGE: a filled field with the swirl
    KNOCKED OUT of it, recoloured to the palette lead.

    THE BADGE, NOT THE EXTRACTED SWIRL -- and this is the fix for a real defect,
    not a preference. Harshal reported the mark as clipped twice; measuring the
    artwork settled it:

        res/icons/houdini_badge_flat.png   2084x2085, ink margin LEFT 0, TOP 0
        icons.zip!MISC/logo.svg            the same badge, from Houdini itself

    **SideFX draws this logo as a square field with the swirl cut out of it, and
    the swirl's tail meets that edge BY DESIGN.** So pulling the swirl out and
    padding it can never stop it ending on a straight edge -- padding only makes
    it smaller. The badge has no such problem, because the straight edge IS the
    logo. Harshal picked it on 2026-08-30 off `scratch/SWIRL_COMPARE.png`:
    *"second one is looks good. lets use this icon wherevr we have this icon."*

    So there is NO alpha inversion any more: the artwork's opaque field becomes
    the accent and the knocked-out swirl stays transparent, letting whatever is
    behind show through as the swirl. That is also why it needs no crop -- the
    field is meant to be full-bleed.

    Returns None if every source is missing; the caller draws a fallback. A
    window must never fail to open over an icon.

    Cached by (colour, size): a per-pixel recolour is fine once and absurd on
    every repaint.
    """
    key = (str(colour), int(size))
    hit = _SWIRL.get(key)
    if hit is not None:
        return hit

    # RESOURCE FIRST, DISK SECOND -- the frozen exe has no res/ folder at all.
    # See [[qt-resource-vs-disk-in-frozen-exe]]; this is the same trap that
    # would have shipped the splash's product tile empty.
    pm = None
    for src in SWIRL_SOURCES:
        cand = QPixmap(src)
        if cand.isNull():
            import os
            root = os.path.dirname(os.path.dirname(os.path.dirname(
                os.path.abspath(__file__))))
            disk = os.path.join(root, "res", "icons",
                                src.rsplit("/", 1)[-1])
            if os.path.isfile(disk):
                cand = QPixmap(disk)
        if not cand.isNull():
            pm = cand
            break
    if pm is None:
        return None

    inner = max(1, int(round(size * SWIRL_FIT)))
    img = pm.scaled(inner * 4, inner * 4, Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation).toImage()
    img = img.convertToFormat(QImage.Format.Format_ARGB32)
    c = QColor(colour)
    rgb = (c.red() << 16) | (c.green() << 8) | c.blue()
    # KEEP THE ALPHA, REPLACE THE RGB. That preserves every antialiased edge of
    # the knockout, which is what makes a recoloured logo still look like the
    # logo rather than like a cut-out.
    for y in range(img.height()):
        for x in range(img.width()):
            img.setPixel(x, y,
                         (((img.pixel(x, y) >> 24) & 0xFF) << 24) | rgb)

    fitted = QPixmap.fromImage(img).scaled(
        inner, inner, Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation)
    out = QPixmap(int(size), int(size))
    out.fill(Qt.transparent)
    pp = QPainter(out)
    pp.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    pp.drawPixmap(int((size - fitted.width()) / 2.0),
                  int((size - fitted.height()) / 2.0), fitted)
    pp.end()
    _SWIRL[key] = out
    return out
