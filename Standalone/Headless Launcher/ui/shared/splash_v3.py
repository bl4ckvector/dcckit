"""ui/shared/splash_v3.py

The 3.0 splash composition -- layout V2 "VIDEO RAIL", approved 2026-08-30.

Harshal picked layout P3 (video left, content right) and then asked for the
right-hand side to be rebuilt: *"it looks very ameture level design and texts
placements and size variations as well... currently it looks very empty"*, with
the Adobe CC splash screens as the reference, *"glassy and semi transparent
smooth frosted blurry"*. V2 on `design/s3_splash/SPLASH10.png` is that rebuild.

WHY THIS IS A SEPARATE MODULE. `splash.py` owns a lifecycle that works and has
been debugged in a frozen build: the QVideoSink pipeline, the nested QEventLoop
that drives 0->100% before the main event loop exists, the fade in/out, and the
Nuitka-visible top-level QtMultimedia import. None of that changes. This module
owns only the PICTURE, so a design change can never break the startup path.

THE PERFORMANCE POINT, which decided the layout's implementation:
`paintEvent` runs ~60x/second for 8 seconds. Frosted glass means sampling the
backdrop, scaling it down and back up -- far too expensive per frame. In V2 the
glass sits over the AURORA, not over the video (the video is the left rail, the
glass is the right panel), so everything behind the glass is STATIC. The whole
right-hand panel is therefore rendered ONCE into a QPixmap at construction and
blitted each frame; only the boot log, the status line and the progress bar are
redrawn live. Had the glass been laid over the video, this splash would have
had to re-blur 460x514 pixels sixty times a second.

Palette note: the 3.0 colours are spelled here as constants rather than read
from DESIGN_TOKENS, because DESIGN_TOKENS is still the 2.0 ocean theme and the
two main screens have not been re-skinned yet. When the theme lands, these move
out. See CLAUDE.md, "The 3.0 look".

ASCII-only source. hou / pxr are never imported here.
"""

import math
import os

from PySide6.QtCore import Qt, QRect, QRectF, QPointF
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QImage, QLinearGradient, QPainter,
    QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient,
)

# ---- the 3.0 palette ---------------------------------------------------------
BG = "#0D1014"
ACCENT = "#FB5607"          # Volcanic Ash orange
AMBER = "#FF8A2B"
EMBER = "#C24405"
BLUE = "#1C7FDB"            # Clustr Core Navy, lifted so a glow can carry it
CYAN = "#36ECDE"            # Clustr Neon Mint
CARD = "#15181D"
LINE = "#212630"
TRACK = "#181B21"
TEXT = "#FFFFFF"            # letters
LIGHT = "#F5EFE9"           # LIGHT -- what glows blend toward. Not the same.
TEXT_DIM = "#A09D99"
TEXT_FAINT = "#787674"
TEXT_OFF = "#504F4E"
OK = "#00E6A0"

#: The app's LABEL BLUE (== app_core.PASS_HIGHLIGHT_BLUE / the credit byline).
#: A clean sky blue, NOT the cyan-leaning aurora BLUE above. Used for the
#: element accents Harshal picked on 2026-09-10 ("elem_02"): the capsules and
#: the rule under the title take a little of this blue to balance the orange,
#: WITHOUT tinting the video or the glass -- the artwork is left untouched.
UI_BLUE = "#60A5E5"

#: The label blue: the palette blue lifted toward pure white. Same value the
#: Screen 2 column headers use.
LABEL_BLUE_LIFT = 0.55

# ---- geometry ----------------------------------------------------------------
SPLIT = 306.0               # where the video rail ends and the glass begins
PAD = 44.0                  # content inset inside the glass

# ---- content -----------------------------------------------------------------
EYEBROW = "ZEBUFX   -   LIGHTING PIPELINE"
WORD_A, WORD_B = "Headless", "Launcher"
DESC = ("Batch-render Houdini scenes on this machine with hython,",
        "or submit straight to a Deadline render farm.")
CHIPS = ("SOLARIS / USD", "KARMA", "RENDERMAN", "DEADLINE")
CREDIT = "Developed by Harshal Raval"

#: The boot log. Each step completes at its share of the progress bar, so the
#: list actually ticks across the eight seconds instead of standing still --
#: which is the entire reason it is here. A splash that does not visibly move
#: reads as a hang.
STEPS = ("Loading configurations",
         "Detecting Houdini installs",
         "Connecting to Deadline",
         "Preparing render passes")


def mix(a, b, t):
    ca, cb = QColor(a), QColor(b)
    return QColor(int(ca.red() + (cb.red() - ca.red()) * t),
                  int(ca.green() + (cb.green() - ca.green()) * t),
                  int(ca.blue() + (cb.blue() - ca.blue()) * t))


def lift(colour, t=0.30, toward=LIGHT):
    return mix(colour, toward, t)


def ink_on(background):
    """Black or white, whichever is readable on `background` -- measured."""
    c = QColor(background)
    lum = 0.2126 * c.redF() + 0.7152 * c.greenF() + 0.0722 * c.blueF()
    return QColor("#060607") if lum > 0.55 else QColor(LIGHT)


def font(px, weight=QFont.Weight.Medium, spacing=0.0):
    """Montserrat at an exact PIXEL size, with a Segoe UI fallback.

    PIXELS, NOT POINTS. A point size is resolved against the device DPI, so the
    same number lands at a different size on a 4K screen than in the offscreen
    render the design was approved from -- and a splash whose type does not
    match the approved picture is a splash nobody approved.
    """
    f = QFont()
    f.setFamilies(["Montserrat", "Segoe UI"])
    f.setPixelSize(int(round(px)))
    f.setWeight(weight)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


def _text(p, x, y, s, fnt, colour):
    """Draw one line, vertically centred on `y`."""
    p.setFont(fnt)
    p.setPen(QColor(colour))
    fm = QFontMetrics(fnt)
    w = fm.horizontalAdvance(s) + 6
    p.drawText(QRect(int(x), int(y - fnt.pixelSize()), int(w),
                     int(fnt.pixelSize() * 2)),
               Qt.AlignLeft | Qt.AlignVCenter, s)
    return fm.horizontalAdvance(s)


def _rounded(rect, radius):
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect), radius, radius)
    return path


# ---- light -------------------------------------------------------------------

def bloom(p, centre, radius, colour, gain=0.4, squash=1.0):
    """An additive glow. `squash` below 1 flattens it into an ellipse.

    Flattening matters more than it sounds: a round glow under a wide element
    balloons into whatever sits above it, while a flat one stays put.
    """
    if gain <= 0.002 or radius <= 1.0:
        return
    p.save()
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    g = QRadialGradient(QPointF(centre), float(radius))
    c = QColor(colour)
    for stop, a in ((0.0, 1.0), (0.35, 0.42), (0.65, 0.12), (1.0, 0.0)):
        cc = QColor(c)
        cc.setAlphaF(max(0.0, min(1.0, gain * a)))
        g.setColorAt(stop, cc)
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.translate(QPointF(centre))
    p.scale(1.0, squash)
    p.drawEllipse(QPointF(0, 0), radius, radius)
    p.restore()


def aurora(p, rect, gain=1.0):
    """The window's own light: a few huge, very faint additive blobs.

    ORANGE ON ONE SIDE, COOL ON THE OTHER, WITH A GAP DOWN THE MIDDLE. These
    two hues are opposites, so what sits between them on the wheel is grey --
    ordering them round a ring the way a six-hue palette wants would put a band
    of dishwater through the panel. They meet across the dark ground instead.
    """
    spots = ((0.10, 0.18, 0.62, ACCENT, 0.170),
             (0.06, 0.74, 0.62, ACCENT, 0.150),
             (0.02, 0.46, 0.56, AMBER, 0.105),
             (0.24, 0.96, 0.58, EMBER, 0.100),
             (0.92, 0.16, 0.66, CYAN, 0.120),
             (0.98, 0.58, 0.72, BLUE, 0.165),
             (0.80, 0.92, 0.62, BLUE, 0.115))
    longest = max(rect.width(), rect.height())
    for fx, fy, rad, colour, g in spots:
        bloom(p, QPointF(rect.left() + rect.width() * fx,
                         rect.top() + rect.height() * fy),
              longest * rad, colour, g * gain)


def grain(p, rect, strength=8):
    """Very light film grain -- kills the plastic flatness of a big dark fill."""
    if strength <= 0:
        return
    tile = QImage(64, 64, QImage.Format.Format_ARGB32)
    tile.fill(QColor(0, 0, 0, 0))
    seed = 7
    for y in range(64):
        for x in range(64):
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            v = (seed >> 16) % 255
            a = int(abs(v - 127) / 127.0 * strength)
            tile.setPixelColor(x, y, QColor(255, 255, 255, a))
    p.save()
    p.setOpacity(0.5)
    p.drawTiledPixmap(QRectF(rect).toRect(), QPixmap.fromImage(tile))
    p.restore()


def frost(p, back, rect, blur=8, dark=112, tint=ACCENT, tint_a=0.04):
    """A sheet of frosted glass over whatever `back` already holds.

    THE BLUR IS THE EFFECT. A translucent flat fill over a picture is a tinted
    rectangle; blurring what shows through is what makes it read as a MATERIAL
    with thickness. The blur is done by scaling down and back up with smooth
    transformation -- a box blur for two scales, instead of a convolution or a
    QGraphicsEffect (which needs a scene and a whole second render pass).
    """
    src = QRect(int(rect.left()), int(rect.top()),
                max(2, int(rect.width())), max(2, int(rect.height())))
    src = src.intersected(QRect(0, 0, back.width(), back.height()))
    p.save()
    # Intersect for the same reason `_cover` does: this is a reusable part and
    # a caller may already have a non-rectangular clip in place.
    p.setClipRect(QRectF(rect), Qt.ClipOperation.IntersectClip)
    if src.width() > 2 and src.height() > 2:
        cut = back.copy(src)
        small = cut.scaled(max(1, cut.width() // blur),
                           max(1, cut.height() // blur),
                           Qt.AspectRatioMode.IgnoreAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
        p.drawImage(QRectF(src),
                    small.scaled(cut.width(), cut.height(),
                                 Qt.AspectRatioMode.IgnoreAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation))
    p.fillRect(QRectF(rect), QColor(0, 0, 0, dark))
    if tint is not None:
        c = QColor(tint)
        c.setAlphaF(tint_a)
        p.fillRect(QRectF(rect), c)
    sheen = QLinearGradient(QPointF(rect.left(), rect.top()),
                            QPointF(rect.left(), rect.bottom()))
    sheen.setColorAt(0.0, QColor(255, 255, 255, 22))
    sheen.setColorAt(1.0, QColor(255, 255, 255, 3))
    p.fillRect(QRectF(rect), sheen)
    p.restore()


# ---- marks -------------------------------------------------------------------

def _asset_pixmap(name):
    """One bundled image out of res/icons, by filename.

    THE QT RESOURCE IS TRIED FIRST AND THE DISK SECOND, and that order is the
    whole point of this helper. `res_rc.py` bakes res/icons into the binary, so
    `:/icons/<name>` still resolves inside a Nuitka onefile -- where the res/
    folder simply does not exist on disk, because only the files named in
    `--include-data-files` are extracted.

    Reading disk-only is exactly why this splash looked right in dev and would
    have shipped wrong: the product tile would have carried NO Houdini swirl and
    the three vendor marks would have fallen back to the drawn outlines Harshal
    rejected -- with no error anywhere, because both call sites treat a missing
    file as "draw the fallback" rather than as a failure.

    Dev is unaffected either way: if `res_rc` was never imported the resource
    lookup just comes back null and the copy on disk answers.
    """
    pm = QPixmap(":/icons/%s" % name)
    if not pm.isNull():
        return pm
    root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    path = os.path.join(root, "res", "icons", name)
    if not os.path.isfile(path):
        return None
    pm = QPixmap(path)
    return None if pm.isNull() else pm


def houdini_mark(colour, size):
    """The real SideFX swirl, recoloured.

    The bundled asset is an OPAQUE ORANGE FIELD with the swirl KNOCKED OUT to
    transparency, so recolouring means INVERTING the alpha -- the transparent
    swirl becomes opaque and the orange field becomes clear -- then cropping to
    the swirl's true bounding box, because the mark is full-bleed and a plain
    scale-down still lets the longest arm touch the edge.

    Returns None if the asset is missing; the caller draws a fallback. A splash
    must never fail to open over an icon.
    """
    pm = _asset_pixmap("houdini_badge_flat.png")
    if pm is None:
        return None
    img = pm.scaled(160, 160, Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation).toImage()
    img = img.convertToFormat(QImage.Format.Format_ARGB32)
    c = QColor(colour)
    tr, tg, tb = c.red(), c.green(), c.blue()
    minx = miny = img.width()
    maxx = maxy = -1
    for y in range(img.height()):
        for x in range(img.width()):
            a = 255 - ((img.pixel(x, y) >> 24) & 0xFF)
            img.setPixel(x, y, (a << 24) | (tr << 16) | (tg << 8) | tb)
            if a > 24:
                minx, maxx = min(minx, x), max(maxx, x)
                miny, maxy = min(miny, y), max(maxy, y)
    if maxx < minx:
        return None
    crop = QPixmap.fromImage(img).copy(minx, miny, maxx - minx + 1,
                                       maxy - miny + 1)
    return crop.scaled(int(size), int(size),
                       Qt.AspectRatioMode.KeepAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)


def border_lights(p, path, phase, width=2.0):
    """Two lights travelling CLOCKWISE round the card edge.

    Harshal, 2026-08-30: *"overall card border should have the same animatioed
    lights travelling clockwise as we have in left side video... blue and
    orange lights."*

    A CONICAL GRADIENT, NOT A MARCHING DASH PATTERN. A rotating dash offset
    travels at a constant rate along the PERIMETER, so it visibly speeds up
    along the short edges and crawls along the long ones. A conical gradient
    centred on the card sweeps at a constant ANGLE instead, which is what the
    eye reads as one light orbiting a rectangle.

    Qt measures conical angles ANTI-clockwise, so the phase is negated - get
    that wrong and the lights orbit the wrong way, which is the one detail he
    actually specified.
    """
    r = path.boundingRect()
    g = QRadialGradient()  # placeholder so the import stays obvious
    from PySide6.QtGui import QConicalGradient
    g = QConicalGradient(r.center(), (-phase * 360.0) % 360.0)
    warm = QColor(ACCENT)
    cool = QColor(BLUE)
    cyan = QColor(CYAN)
    dim = QColor(LINE)
    dim.setAlpha(150)
    # two lit arcs on opposite sides, with dark run-in and run-out either side
    stops = ((0.00, warm, 235), (0.08, warm, 120), (0.17, dim, 150),
             (0.34, dim, 150), (0.46, cool, 200), (0.52, cyan, 235),
             (0.58, cool, 170), (0.70, dim, 150), (0.88, dim, 150),
             (1.00, warm, 235))
    for pos, colour, alpha in stops:
        c = QColor(colour)
        c.setAlpha(alpha)
        g.setColorAt(pos, c)
    pen = QPen(g, width)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setBrush(Qt.NoBrush)
    p.setPen(pen)
    p.drawPath(path)


#: Which set of capability marks the bottom-right corner uses.
#: See `design/s3_marks.py` for the candidates drawn side by side.
MARK_SET = "logo"

#: THE REAL VENDOR MARKS. Harshal, 2026-08-30, after rejecting every drawn
#: version: *"Finad Pixar Renderman logo and Houdinisolaris Karma Renderer Logo
#: and add it here."*
#:
#: THEY COME OFF THIS MACHINE, NOT OFF THE WEB - the official artwork ships
#: inside the software already installed here:
#:     solaris    icons.zip!MISC/solaris.svg      (Houdini 20.5.445)
#:     karma      icons.zip!MISC/karma.svg        (Houdini 20.5.445)
#:     renderman  rman_logo.svg                   (RenderManForHoudini 26.3)
#:
#: BAKED TO PNG AT DESIGN TIME, deliberately. Rendering SVG at runtime means
#: shipping QtSvg and telling the Nuitka build about another Qt plugin, and
#: this project has already lost a release to a missing multimedia backend.
#: A PNG on disk needs nothing. Regenerate with the snippet in
#: `design/s3_marks.py`.
LOGO_FILES = {"solaris": "renderer_solaris.png",
              "karma": "renderer_karma.png",
              "renderman": "renderer_renderman.png"}

_LOGO_CACHE = {}


def logo_pixmap(which, size, tint=None):
    """One vendor mark, scaled, optionally flattened to a single colour.

    Cached by (name, size, tint): the splash repaints ~60x a second and a
    per-frame reload plus rescale of three PNGs is exactly the kind of quiet
    cost that turns a smooth splash into a stuttering one.
    """
    key = (which, int(size), str(tint))
    hit = _LOGO_CACHE.get(key)
    if hit is not None:
        return hit
    name = LOGO_FILES.get(which)
    if not name:
        return None
    pm = _asset_pixmap(name)
    if pm is None:
        return None
    if tint is not None:
        # KEEP THE SHAPE, REPLACE THE COLOUR. Painting over the pixmap with
        # SourceIn keeps every alpha value - including the antialiased edges -
        # and swaps the RGB, which is what makes a flattened logo still look
        # like the logo rather than like a cut-out.
        img = pm.toImage().convertToFormat(QImage.Format.Format_ARGB32)
        tinted = QPixmap.fromImage(img)
        pp = QPainter(tinted)
        pp.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        pp.fillRect(tinted.rect(), QColor(tint))
        pp.end()
        pm = tinted
    pm = pm.scaled(int(size), int(size), Qt.AspectRatioMode.KeepAspectRatio,
                   Qt.TransformationMode.SmoothTransformation)
    _LOGO_CACHE[key] = pm
    return pm


def renderer_mark(p, which, colour, cx, cy, size=17, style=None):
    """One capability mark.

    `style` picks the drawing:
        "line"   the original thin outlines - what shipped first, and what
                 Harshal rejected: *"they are going totally off from the
                 design."* Three different visual weights, and a teapot whose
                 spout and handle collapse into fuzz at 17 px.
        "solid"  filled silhouettes at one optical weight. Reads at 17 px.
        "tile"   each mark in a small filled square, echoing the product tile.
    """
    style = style or MARK_SET
    if style in ("logo", "logo_mono"):
        pm = logo_pixmap(which, size * 1.25,
                         tint=(colour if style == "logo_mono" else None))
        if pm is not None:
            p.drawPixmap(int(cx - pm.width() / 2.0),
                         int(cy - pm.height() / 2.0), pm)
            return
        # asset missing -> fall through to a drawn mark rather than a gap
    if style == "tile":
        _mark_tile(p, which, colour, cx, cy, size)
        return
    if style == "solid":
        _mark_solid(p, which, colour, cx, cy, size)
        return
    _mark_line(p, which, colour, cx, cy, size)


def _mark_solid(p, which, colour, cx, cy, size):
    """Filled silhouettes, one optical weight.

    THE FIX IS UNIFORM MASS, not better drawing. Three outline marks at 17 px
    read as three different greys because a hexagon outline, an eight-spoke
    burst and a teapot enclose wildly different amounts of ink. Filled shapes
    of similar area read as a SET.
    """
    s = size / 2.0
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(colour))
    if which == "solaris":
        poly = QPolygonF([QPointF(cx + s * 0.92 * math.cos(math.pi / 3 * i - math.pi / 2),
                                  cy + s * 0.92 * math.sin(math.pi / 3 * i - math.pi / 2))
                          for i in range(6)])
        p.drawPolygon(poly)
    elif which == "karma":
        # a four-point spark: the shape "light source" is drawn as everywhere
        star = QPolygonF()
        for i in range(8):
            a = math.pi * 2 * i / 8.0 - math.pi / 2.0
            rad = s * (0.98 if i % 2 == 0 else 0.34)
            star.append(QPointF(cx + rad * math.cos(a), cy + rad * math.sin(a)))
        p.drawPolygon(star)
    else:
        # RenderMan: the teapot silhouette, simplified to a body + spout + lid
        body = QPainterPath()
        body.moveTo(cx - s * 0.74, cy - s * 0.18)
        body.cubicTo(cx - s * 0.74, cy + s * 0.72,
                     cx + s * 0.62, cy + s * 0.72,
                     cx + s * 0.62, cy - s * 0.18)
        body.closeSubpath()
        p.drawPath(body)
        p.drawRect(QRectF(cx - s * 0.86, cy - s * 0.30, s * 1.60, s * 0.20))
        p.drawEllipse(QPointF(cx - s * 0.10, cy - s * 0.48), s * 0.17, s * 0.17)
        spout = QPolygonF([QPointF(cx + s * 0.58, cy - s * 0.06),
                           QPointF(cx + s * 1.00, cy - s * 0.44),
                           QPointF(cx + s * 1.00, cy - s * 0.14),
                           QPointF(cx + s * 0.58, cy + s * 0.22)])
        p.drawPolygon(spout)


def _mark_tile(p, which, colour, cx, cy, size):
    """The mark inside a small filled square - the product tile, shrunk."""
    r = QRectF(cx - size * 0.62, cy - size * 0.62, size * 1.24, size * 1.24)
    path = _rounded(r, size * 0.30)
    fill = QColor(colour)
    fill.setAlpha(40)
    p.fillPath(path, fill)
    edge = QColor(colour)
    edge.setAlpha(90)
    p.strokePath(path, QPen(edge, 1.0))
    _mark_solid(p, which, colour, cx, cy, size * 0.72)


def _mark_line(p, which, colour, cx, cy, size=17):
    """Solaris / Karma / RenderMan, drawn rather than loaded.

    Vectors and not brand PNGs: a recoloured logo cannot follow the palette,
    and three vendor marks at three different weights make a corner look like a
    sponsor board rather than a capability list.
    """
    pen = QPen(QColor(colour), 1.6)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    s = size / 2.0
    if which == "solaris":
        poly = QPolygonF([QPointF(cx + s * math.cos(math.pi / 3 * i - math.pi / 2),
                                  cy + s * math.sin(math.pi / 3 * i - math.pi / 2))
                          for i in range(6)])
        p.drawPolygon(poly)
        p.drawEllipse(QPointF(cx, cy), s * 0.30, s * 0.30)
    elif which == "karma":
        p.drawEllipse(QPointF(cx, cy), s * 0.36, s * 0.36)
        for i in range(8):
            a = math.pi * 2 * i / 8.0
            p.drawLine(QPointF(cx + math.cos(a) * s * 0.58,
                               cy + math.sin(a) * s * 0.58),
                       QPointF(cx + math.cos(a) * s * 0.95,
                               cy + math.sin(a) * s * 0.95))
    else:
        p.drawArc(QRectF(cx - s * 0.72, cy - s * 0.30, s * 1.44, s * 1.20),
                  0, -180 * 16)
        p.drawLine(QPointF(cx - s * 0.72, cy - s * 0.28),
                   QPointF(cx + s * 0.72, cy - s * 0.28))
        p.drawLine(QPointF(cx - s * 0.72, cy - s * 0.10),
                   QPointF(cx - s * 1.02, cy - s * 0.40))
        p.drawArc(QRectF(cx + s * 0.52, cy - s * 0.22, s * 0.60, s * 0.56),
                  90 * 16, -180 * 16)
        p.drawLine(QPointF(cx - s * 0.06, cy - s * 0.28),
                   QPointF(cx - s * 0.06, cy - s * 0.46))


def tile(p, rect, mark, radius=13):
    """The Adobe product tile: a solid colour square carrying the mark.

    IT IS THE ONLY FULLY OPAQUE THING ON THE CARD, and that is why it works --
    one hard, saturated shape against a soft blurred field. Make it translucent
    like everything else and the whole composition goes to mush.
    """
    path = _rounded(rect, radius)
    bloom(p, QRectF(rect).center(), rect.width() * 1.15, ACCENT, 0.34,
          squash=0.9)
    g = QLinearGradient(QPointF(rect.left(), rect.top()),
                        QPointF(rect.right(), rect.bottom()))
    g.setColorAt(0.0, mix(ACCENT, LIGHT, 0.16))
    g.setColorAt(1.0, mix(ACCENT, BG, 0.20))
    p.fillPath(path, g)
    # the 1px lit line just inside the top edge -- a lit edge, not a border
    p.save()
    p.setClipPath(path)
    p.setPen(QPen(QColor(255, 255, 255, 90), 1.0))
    p.drawLine(QPointF(rect.left() + 4, rect.top() + 1),
               QPointF(rect.right() - 4, rect.top() + 1))
    p.restore()
    if mark is not None and not mark.isNull():
        p.drawPixmap(int(rect.center().x() - mark.width() / 2.0),
                     int(rect.center().y() - mark.height() / 2.0), mark)


def chips(p, x, y, max_w, gap=8):
    """Capability chips -- what this launcher can actually drive.

    REAL INFORMATION, NOT DECORATION. An artist opening the tool learns in one
    glance that it speaks Solaris, both renderers and the farm -- exactly what
    the empty right-hand side was failing to say. They WRAP: four chips need
    ~350 px and a narrow panel gives less, and a tag row that runs off its
    container is the most amateur thing a layout can do.
    """
    f = font(9.5, QFont.Weight.Bold, 1.4)
    fm = QFontMetrics(f)
    cx, cy = x, y
    for c in CHIPS:
        w = fm.horizontalAdvance(c) + 22
        if cx + w > x + max_w and cx > x:
            cx, cy = x, cy + 26
        r = QRectF(cx, cy - 10, w, 20)
        path = _rounded(r, 10)
        # BLUE CAPSULES (Harshal 2026-09-10, "elem_02"): a faint blue fill, a
        # blue rim and blue text in the app's label blue, so the chips carry a
        # little blue to balance the orange. The artwork behind is untouched.
        _fill = QColor(UI_BLUE); _fill.setAlpha(26)
        _edge = QColor(UI_BLUE); _edge.setAlpha(150)
        p.fillPath(path, _fill)
        p.strokePath(path, QPen(_edge, 1.0))
        p.setFont(f)
        p.setPen(QColor(UI_BLUE))
        p.drawText(r.toRect(), Qt.AlignCenter, c)
        cx += w + gap
    return (cy - y) + 26


def progress_bar(p, rect, t):
    """The determinate 0 -> 100% bar.

    LIT, BECAUSE IT IS THE ONE MOVING THING. Everything else on a splash is
    static for eight seconds; the bar is what says the app is alive rather than
    hung, so it gets the accent and a real glow rather than being a grey trough
    with a grey fill.
    """
    h = rect.height()
    track = _rounded(rect, h / 2.0)
    base = QColor(TRACK)
    base.setAlpha(220)
    p.fillPath(track, base)
    e = QColor(LINE)
    e.setAlpha(200)
    p.strokePath(track, QPen(e, 1.0))
    if t <= 0.0:
        return
    fill = QRectF(rect.left(), rect.top(), max(h, rect.width() * t), h)
    bloom(p, QPointF(fill.right() - h, fill.center().y()), h * 5.0, ACCENT,
          0.30, squash=0.45)
    g = QLinearGradient(QPointF(fill.left(), 0), QPointF(fill.right(), 0))
    g.setColorAt(0.0, mix(ACCENT, BG, 0.30))
    g.setColorAt(1.0, QColor(ACCENT))
    p.fillPath(_rounded(fill, h / 2.0), g)
    # the hot head: a gradient alone reads as a static stripe, a bright cap at
    # the leading edge is what makes it look like it is travelling
    p.save()
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    hg = QLinearGradient(QPointF(fill.right() - h * 1.6, 0),
                         QPointF(fill.right(), 0))
    hot = QColor(mix(ACCENT, LIGHT, 0.62))
    hot.setAlpha(0)
    hg.setColorAt(0.0, hot)
    hot2 = QColor(hot)
    hot2.setAlpha(140)
    hg.setColorAt(1.0, hot2)
    p.fillRect(QRectF(fill.right() - h * 1.6, fill.top(), h * 1.6, h), hg)
    p.restore()
