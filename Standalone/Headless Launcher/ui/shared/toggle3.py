"""ui/shared/toggle3.py

The pass on/off control -- G4 "iOS LIQUID GLASS", at aspect 2.20.

PORTED FROM `design/ztoggle.py`. Harshal picked it on 2026-08-29 after seeing
six candidates drawn in a REAL row: *"check out ios latest update with glassy
effect i want the same here"*, then *"go with G4"*, then *"it looks very long
toggle button"* -- which is where the 2.20 aspect came from.

ONLY G4 IS HERE. The harness carries ten candidates (T1..T6 and G1..G3); nine of
them were not chosen, and an unshipped alternative belongs in the harness where
it can be re-rendered, not in the application where it is dead weight that still
has to be maintained. Same rule the entrance motion followed: "slide" shipped,
"bouncy" stayed behind.

IT IS REAL GLASS, WHICH MEANS IT NEEDS A BACKDROP. Glass is transparency plus
REFRACTION plus a rim plus a bounce, and refraction means the control has to be
handed a picture of what is behind it -- it cannot invent one. So drawing is TWO
PASSES:

    1. render the surface WITHOUT its controls
    2. `set_backdrop(that_image)`
    3. render again with `controls_only=True`

If the control is in its own backdrop, the glass refracts a picture of itself
and the result is a smeared blob. That is not a theoretical failure; it is what
the first attempt looked like.

ASCII-only source. hou / pxr are never imported here.
"""

import math

from PySide6 import QtGui
from PySide6.QtCore import Qt, QRect, QRectF, QPointF

# The local aliases the ported bodies use, rebound to the shipping kit. Keeping
# the NAMES lets every function body below stay byte-identical to the harness,
# which is what makes the parity test meaningful.
from ui.shared import icons3 as zicon
from ui.shared import paint3 as paint

#: The one style that ships. Spelled as a constant so `rows3` and the parity
#: test cannot disagree about it.
STYLE = "G4_ios_liquid"


#: How wide each toggle is, as a multiple of its height. T2 has to hold a word,
#: so it is the only wide one - which is itself part of what he is judging: a
#: 2.9 ratio in a 20-row column is a visibly heavier column.
ASPECT = {
    "G1_clear_glass": 2.00,
    "G2_frosted_glass": 2.00,
    "G3_liquid_bead": 2.00,
    # 2.20, HIS PICK (W3) out of the four widths on `OPTIONS.png`: *"W3 and
    # C2."* 2.75 read as a long, slightly odd slab in a 38 px row; 2.00 was
    # tighter still but the word OFF started crowding the bead.
    "G4_ios_liquid": 2.20,
    "T1_liquid_glass": 2.00,
    "T2_state_track": 2.90,
    "T3_smooth_fill": 2.00,
    "T4_split_block": 2.05,
    "T5_lamp": 1.95,
    "T6_ring": 2.00,
}

#: The row height a pass row uses, and the toggle height that sits in it.
ROW_TOGGLE_H = 20.0

def size(style, h=ROW_TOGGLE_H):
    return QRectF(0, 0, h * ASPECT.get(style, 2.0), h)

def ease(t):
    """Quintic ease-out - the curve Harshal picked for the Screen 1 slide.

    Reused rather than re-chosen: he already said what he wants motion to feel
    like on this app (*"more smoothness and bit more fadeness"*), and a toggle
    that eases differently from the screen it lives on reads as a borrowed
    widget.
    """
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else float(t))
    return 1.0 - (1.0 - t) ** 5

def _pill(rect, radius=None):
    path = QtGui.QPainterPath()
    r = rect.height() / 2.0 if radius is None else radius
    path.addRoundedRect(QRectF(rect), r, r)
    return path

def _knob_gradient(rect, tok, hot=False):
    """A knob is a lit SPHERE, not a flat disc.

    Two stops top-to-bottom plus a specular cap. This is the single thing that
    separates a toggle that looks moulded from one that looks like a circle
    somebody filled in, and it costs three lines.
    """
    g = QtGui.QLinearGradient(QPointF(rect.left(), rect.top()),
                              QPointF(rect.left(), rect.bottom()))
    top = QtGui.QColor(tok["white"])
    bot = paint.mix(tok["white"], tok["bg"], 0.30 if not hot else 0.16)
    g.setColorAt(0.0, top)
    g.setColorAt(1.0, bot)
    return QtGui.QBrush(g)

def _specular(p, rect):
    """The highlight cap on top of a knob."""
    c = QtGui.QColor(255, 255, 255, 150)
    p.setPen(Qt.NoPen)
    p.setBrush(c)
    p.drawEllipse(QRectF(rect.left() + rect.width() * 0.22,
                         rect.top() + rect.height() * 0.13,
                         rect.width() * 0.56, rect.height() * 0.34))

#: WHAT THE GLASS SEES THROUGH ITSELF.
#:
#: A transparent object can only be drawn if the painter knows what is BEHIND
#: it, and QPainter does not: it is a write-only pipe. So the harness hands the
#: toggle a copy of the ground it is being drawn onto, in the SAME coordinate
#: space, and the lens samples that.
#:
#: A COPY, NOT THE TARGET IMAGE. Sampling the image a painter is currently
#: active on works on the raster engine and is undefined everywhere else, and
#: this code has to survive being lifted into a real widget later. Handing it a
#: separate, already-finished backdrop keeps it honest.
#:
#: When it is None the lens falls back to a synthesised gradient, so nothing
#: ever fails over a missing backdrop - it just looks less convincing, and
#: obviously so.
BACKDROP = None

def set_backdrop(img):
    global BACKDROP
    BACKDROP = img

def _sample(rect, zoom, blur=0, src_img=None, ox=0.0, oy=0.0):
    """The backdrop under `rect`, magnified by `zoom` about its centre.

    THE MAGNIFICATION IS THE WHOLE ILLUSION. A transparent disc that shows the
    background at 1:1 does not read as glass - it reads as a HOLE. Bending what
    is behind is the only cue that says there is a solid transparent object
    here, and it is why T1 failed: it had a highlight but nothing behind it.

    `src_img` + (`ox`, `oy`) let the caller sample something OTHER than the
    window - specifically the local backdrop built in `_glass`, which is the
    window with the track already composited onto it. Without that the knob
    refracts the window it is standing in front of and completely ignores the
    orange track it is standing ON, so the ON state bends no colour at all and
    the whole effect disappears at exactly the moment it should be loudest.
    """
    img = BACKDROP if src_img is None else src_img
    if img is None:
        return None
    w = max(2.0, rect.width() / zoom)
    h = max(2.0, rect.height() / zoom)
    src = QRect(int(round(rect.center().x() - w / 2.0 - ox)),
                int(round(rect.center().y() - h / 2.0 - oy)),
                int(round(w)), int(round(h)))
    src = src.intersected(QRect(0, 0, img.width(), img.height()))
    if src.width() < 2 or src.height() < 2:
        return None
    cut = img.copy(src)
    if blur:
        # A REAL BLUR FOR NOTHING. Scaling down and back up with smooth
        # transformation IS a box-ish blur, and it costs two scales instead of
        # a convolution or a QGraphicsEffect (which needs a scene, a widget and
        # a whole second render pass).
        small = max(1, int(cut.width() / float(blur)))
        cut = cut.scaled(small, max(1, int(cut.height() / float(blur))),
                         Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return QtGui.QPixmap.fromImage(
        cut.scaled(int(round(rect.width())), int(round(rect.height())),
                   Qt.IgnoreAspectRatio, Qt.SmoothTransformation))

def _track_label(p, tok, rect, v, accent, h, kx, kd):
    """ON / OFF printed in the empty half, glass-track version.

    Same rule as T2: the word swaps sides with the knob, because a label on a
    fixed side ends up UNDER the bead at one of the two states.
    """
    # 0.42 OF THE TRACK HEIGHT, NOT 0.36. At row scale the track is 20 px, so
    # 0.36 put this label at 7 px - and Harshal had just rejected 10 px column
    # headers as too small. A word nobody can read is worse than no word, and
    # this one is the whole reason G4 has a labelled track.
    f = QtGui.QFont(tok["font"])
    f.setPixelSize(max(8, int(round(h * 0.42))))
    f.setWeight(QtGui.QFont.Bold)
    f.setLetterSpacing(QtGui.QFont.AbsoluteSpacing, max(0.3, h * 0.022))
    p.setFont(f)
    pad = h * 0.11
    if v < 0.5:
        p.setPen(QtGui.QColor(tok["text_faint"]))
        box = QRectF(kx + kd, rect.top(), rect.right() - (kx + kd) - pad * 1.6,
                     h)
        p.setOpacity(1.0 - v * 2.0)
        p.drawText(box, Qt.AlignCenter, "OFF")
    else:
        p.setPen(QtGui.QColor(tok["white"]))
        box = QRectF(rect.left() + pad * 1.6, rect.top(),
                     kx - rect.left() - pad * 1.6, h)
        p.setOpacity((v - 0.5) * 2.0)
        p.drawText(box, Qt.AlignCenter, "ON")
    p.setOpacity(1.0)

def _glass_track(p, tok, rect, v, accent):
    """A see-through track: the window's light passes through it.

    THE TRACK HAS TO BE GLASS TOO. T1's track was 225/255 opaque, so even a
    perfect glass knob would have been a jewel sitting in a plastic slot. Here
    the OFF track is barely there - it is a darkened, slightly milky pane over
    whatever the window is doing behind it.
    """
    path = _pill(rect)
    samp = _sample(rect, 1.0)
    if samp is not None:
        p.save()
        p.setClipPath(path)
        p.drawPixmap(rect.topLeft(), samp)
        # 96, NOT 150. The first pass darkened what shows through by 150/255 so
        # the knob would stay readable - and that made the track a smoked pane
        # you cannot actually see anything through. A test rule drawn behind the
        # control disappeared under the track before it ever reached the bead,
        # so the lens had nothing to bend and the whole effect died one layer
        # too early. The knob is bright enough to hold its own against a lighter
        # track; the track being genuinely transparent is the point.
        p.fillRect(rect, QtGui.QColor(0, 0, 0, int(96 - 30 * v)))
        p.restore()
    else:
        base = QtGui.QColor(tok["field"])
        base.setAlpha(170)
        p.fillPath(path, base)

    if v > 0.01:
        # 0.66 AND NOT 0.80, for the same reason: an ON track at 0.80 is
        # effectively opaque orange, and a glass control whose lit state is
        # opaque is only glass half the time.
        on = QtGui.QColor(accent)
        on.setAlphaF(0.66 * v)
        p.fillPath(path, on)

    # INNER SHADOW AT THE TOP, RIM LIGHT AT THE BOTTOM. That pairing is what
    # makes a shape read as a RECESS rather than as a button: light comes from
    # above, so the near wall of a groove is dark and the far wall is lit.
    p.save()
    p.setClipPath(path)
    g = QtGui.QLinearGradient(rect.topLeft(), rect.bottomLeft())
    g.setColorAt(0.0, QtGui.QColor(0, 0, 0, 90))
    g.setColorAt(0.45, QtGui.QColor(0, 0, 0, 0))
    g.setColorAt(1.0, QtGui.QColor(255, 255, 255, 26))
    p.fillRect(rect, QtGui.QBrush(g))
    p.restore()

    edge = QtGui.QColor(accent if v > 0.5 else tok["white"])
    edge.setAlphaF(0.42 if v > 0.5 else 0.16)
    p.strokePath(path, QtGui.QPen(edge, 1.0))

def _ios_wall(p, tok, kr, v, accent, s_img, s_ox, s_oy):
    """The THICK part of a thick lens: its wall, seen from the front.

    Three things stacked in a ring just inside the rim, and together they are
    most of what separates Apple's material from a soap bubble:

      1. the background squeezed HARD (zoom 3.4) - a real edge compresses far
         more violently than the middle;
      2. a dark inner shadow, because you are looking through more glass there
         than anywhere else;
      3. a warm/cool split - one thin arc warm, the opposite arc cool. A real
         lens disperses, and this is the cheapest honest way to say so.
    """
    ring = QtGui.QPainterPath()
    ring.addEllipse(kr)
    inner = QtGui.QPainterPath()
    inner.addEllipse(kr.adjusted(kr.width() * 0.17, kr.height() * 0.17,
                                 -kr.width() * 0.17, -kr.height() * 0.17))
    wall = ring.subtracted(inner)

    p.save()
    p.setClipPath(wall)
    squeeze = _sample(kr, 3.4, src_img=s_img, ox=s_ox, oy=s_oy)
    if squeeze is not None:
        p.drawPixmap(kr.topLeft(), squeeze)
    g = QtGui.QRadialGradient(kr.center(), kr.width() / 2.0)
    g.setColorAt(0.72, QtGui.QColor(0, 0, 0, 0))
    g.setColorAt(0.94, QtGui.QColor(0, 0, 0, 110))
    g.setColorAt(1.0, QtGui.QColor(0, 0, 0, 40))
    p.fillRect(kr, QtGui.QBrush(g))
    p.restore()

    # the dispersion arcs - warm on the lower-left, cool on the upper-right
    p.setBrush(Qt.NoBrush)
    warm = QtGui.QColor(paint.mix(accent, tok["white"], 0.30))
    warm.setAlpha(110)
    cool = QtGui.QColor("#7FD8FF")
    cool.setAlpha(80)
    pen = QtGui.QPen(warm, max(1.0, kr.height() * 0.035))
    p.setPen(pen)
    p.drawArc(kr.adjusted(1, 1, -1, -1), 150 * 16, 110 * 16)
    pen.setColor(cool)
    p.setPen(pen)
    p.drawArc(kr.adjusted(1, 1, -1, -1), -30 * 16, 110 * 16)

def _glass_knob(p, tok, kr, v, accent, tok_white, frosted=0, caustic=False,
                src=None, ios=False):
    """The bead itself - refraction, rim, two speculars and a bounce.

    `src` is (image, ox, oy): what this bead is allowed to see through itself.
    """
    s_img, s_ox, s_oy = src if src else (None, 0.0, 0.0)
    path = QtGui.QPainterPath()
    path.addEllipse(kr)

    # --- 1. the shadow it casts on the track --------------------------------
    p.save()
    sh = QtGui.QPainterPath()
    sh.addEllipse(kr.adjusted(kr.width() * 0.10, kr.height() * 0.22,
                              -kr.width() * 0.02, kr.height() * 0.16))
    p.fillPath(sh, QtGui.QColor(0, 0, 0, 66))
    p.restore()

    # --- 2. what you see THROUGH it -----------------------------------------
    samp = _sample(kr, 1.45 if not frosted else 1.15, blur=frosted,
                   src_img=s_img, ox=s_ox, oy=s_oy)
    p.save()
    p.setClipPath(path)
    if samp is not None:
        p.drawPixmap(kr.topLeft(), samp)
    else:
        p.fillPath(path, QtGui.QColor(tok["field"]))
    # THE EDGE SQUEEZE. A real lens compresses the background hard in the last
    # few percent of its radius; drawing a MORE magnified copy in a thin outer
    # ring fakes exactly that, and it is the difference between a bead and a
    # flat disc with a picture on it.
    ring = QtGui.QPainterPath()
    ring.addEllipse(kr)
    inner = QtGui.QPainterPath()
    inner.addEllipse(kr.adjusted(kr.width() * 0.13, kr.height() * 0.13,
                                 -kr.width() * 0.13, -kr.height() * 0.13))
    p.setClipPath(ring.subtracted(inner))
    edge_s = _sample(kr, 2.6 if not frosted else 1.9, blur=frosted,
                     src_img=s_img, ox=s_ox, oy=s_oy)
    if edge_s is not None:
        p.drawPixmap(kr.topLeft(), edge_s)
    p.restore()

    if ios:
        _ios_wall(p, tok, kr, v, accent, s_img, s_ox, s_oy)

    # --- 3. the body tint ---------------------------------------------------
    # Glass is not colourless on screen: it pools light toward the bottom where
    # rays converge. Frosted gets much more of this - that milkiness IS what
    # "frosted" means.
    p.save()
    p.setClipPath(path)
    g = QtGui.QLinearGradient(kr.topLeft(), kr.bottomLeft())
    top_a = 40 if not frosted else 120
    bot_a = 96 if not frosted else 190
    if ios:
        top_a, bot_a = 34, 74
    g.setColorAt(0.0, QtGui.QColor(255, 255, 255, top_a))
    g.setColorAt(1.0, QtGui.QColor(255, 255, 255, bot_a))
    p.fillRect(kr, QtGui.QBrush(g))
    if ios and v > 0.03:
        # IT CARRIES THE COLOUR IT SITS ON. Apple's glass is not neutral - it
        # gathers the tint of whatever is under it and pools it toward the
        # bottom, which is a large part of why the material looks alive rather
        # than like a white pebble.
        cg = QtGui.QLinearGradient(kr.topLeft(), kr.bottomLeft())
        pick = QtGui.QColor(accent)
        pick.setAlphaF(0.0)
        cg.setColorAt(0.0, pick)
        pick2 = QtGui.QColor(accent)
        pick2.setAlphaF(0.30 * v)
        cg.setColorAt(1.0, pick2)
        p.fillRect(kr, QtGui.QBrush(cg))
    p.restore()

    # --- 4. the rim ---------------------------------------------------------
    # HOT AT THE TOP, DIM AT THE SIDES, WARM AGAIN AT THE BOTTOM - a conic
    # would be ideal and a vertical ramp is indistinguishable at this size.
    rg = QtGui.QLinearGradient(kr.topLeft(), kr.bottomLeft())
    rg.setColorAt(0.0, QtGui.QColor(255, 255, 255, 235))
    rg.setColorAt(0.45, QtGui.QColor(255, 255, 255, 60))
    rg.setColorAt(1.0, QtGui.QColor(255, 255, 255, 150))
    pen = QtGui.QPen(QtGui.QBrush(rg), max(1.0, kr.height() * 0.055))
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(kr)

    # --- 5. two speculars ---------------------------------------------------
    p.setPen(Qt.NoPen)
    p.setBrush(QtGui.QColor(255, 255, 255, 225))
    p.drawEllipse(QRectF(kr.left() + kr.width() * 0.20,
                         kr.top() + kr.height() * 0.11,
                         kr.width() * 0.34, kr.height() * 0.24))
    p.setBrush(QtGui.QColor(255, 255, 255, 70))
    p.drawEllipse(QRectF(kr.left() + kr.width() * 0.46,
                         kr.top() + kr.height() * 0.64,
                         kr.width() * 0.36, kr.height() * 0.18))

    # --- 6. the bounce ------------------------------------------------------
    if caustic and v > 0.05:
        paint.bloom(p, QPointF(kr.center().x(),
                               kr.bottom() + kr.height() * 0.18),
                    kr.width() * 0.9, accent, 0.42 * v, squash=0.45)

def _glass(p, tok, rect, v, accent, h, frosted=0, stretch=0.0, caustic=False,
           ios=False, label=False):
    """Track, then bead - with a LOCAL BACKDROP built between the two.

    THE ORDER HERE IS THE WHOLE FIX. The bead has to see the track, and the
    track has to see the window. So:

        1. build `local` = the window region, with the track painted onto it;
        2. paint the track for real, onto the actual target;
        3. paint the bead, sampling `local`.

    `local` is a SAMPLING SOURCE ONLY and is never blitted to the target. It
    was, in the first cut, and that quietly erased the row's own dark scrim in
    a rectangle around every toggle - a pale patch behind each control that
    looked like a rendering bug and was actually this shortcut.
    """
    pad = h * 0.11
    kd = h - pad * 2
    travel = rect.width() - pad * 2 - kd

    margin = h * 0.75
    lr = rect.adjusted(-margin, -margin, margin, margin)
    local = None
    if BACKDROP is not None:
        local = QtGui.QImage(max(2, int(lr.width())), max(2, int(lr.height())),
                             QtGui.QImage.Format_ARGB32)
        local.fill(QtGui.QColor(0, 0, 0, 0))
        lp = QtGui.QPainter(local)
        lp.setRenderHint(QtGui.QPainter.Antialiasing, True)
        # Painter coords inside `local` are shifted so every helper below can
        # go on using ordinary screen coordinates.
        lp.translate(-lr.left(), -lr.top())
        win = _sample(lr, 1.0)
        if win is not None:
            lp.drawPixmap(lr.topLeft(), win)
        _glass_track(lp, tok, rect, v, accent)
        lp.end()

    _glass_track(p, tok, rect, v, accent)

    swell = 1.0 + stretch * math.sin(math.pi * v)
    kw = kd * swell
    kx = rect.left() + pad + travel * v - (kw - kd) * v
    if label:
        _track_label(p, tok, rect, v, accent, h, kx, kd)
    _glass_knob(p, tok, QRectF(kx, rect.top() + pad, kw, kd), v, accent,
                tok["white"], frosted=frosted, caustic=caustic, ios=ios,
                src=(local, lr.left(), lr.top()) if local is not None else None)


def paint_over(tok, img, rect, on, hover=False):
    """Draw the toggle into `img` at `rect`, using `img` ITSELF as the backdrop.

    THE TWO-PASS RECIPE, IN ONE CALL. `img` arrives already carrying the surface
    the control stands on -- that is pass one, done by the caller -- and this
    snapshots it as the backdrop before drawing the control into it.

    HAND IN REAL PIXELS, NEVER A RECOMPUTED COLOUR. The passes table lets Qt
    paint the cell into a small image and passes that, after a first attempt
    that rebuilt the card tone plus the selection wash by hand and got a
    visibly different brown on the selected row. Anything reconstructed by
    arithmetic is a second copy of a number the stylesheet already owns.

    AND IT DOES NEED A BACKDROP -- CHECKED, NOT ASSUMED. Rendered three ways
    side by side: with NO backdrop the knob is a dull grey marble; with a flat
    row colour, and with the lit card `design/s2_passes.py` gives it, the
    control is indistinguishable. The reason is in `_sample`'s docstring -- the
    knob refracts the LOCAL backdrop `_glass` composites (the ground with the
    track already on it), so nearly all the colour it bends comes from the
    track it stands on, not from the room. A plain ground costs nothing; NO
    ground costs the entire effect.

    Whatever you hand in must be OPAQUE: a see-through backdrop lets the row
    show through the control's own body.

    Mutates and returns `img`. Coordinates are `img`'s own, so at 2x hand it a
    2x image and a 2x rect: the backdrop and the rect must agree, because
    `_sample` reads one with the other.
    """
    prev = BACKDROP
    set_backdrop(img.copy())          # PASS 1: the surface, without the control
    try:
        p = QtGui.QPainter(img)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        try:                          # PASS 2: the control only
            draw(p, tok, QRectF(rect), v=1.0 if on else 0.0, hover=hover)
        finally:
            p.end()
    finally:
        # Restored so a caller that IS driving a full-screen two-pass render --
        # the design harness does exactly that -- does not silently lose its
        # backdrop to a table cell that borrowed the global for a moment.
        set_backdrop(prev)
    return img


def row_toggle_size(h=ROW_TOGGLE_H):
    """(width, height) of the CONTROL itself, without the glow padding.

    A sizeHint has to reserve this much gutter. It is a separate function from
    `size()` because a column measured against the PADDED pixmap would carry
    36 px of empty air it does not need.
    """
    return h * ASPECT.get(STYLE, 2.0), float(h)


def draw(p, tok, rect, style=STYLE, v=0.0, hover=False):
    """One toggle. `v` is 0 (OFF, knob left) .. 1 (ON, knob right).

    `style` is accepted so this is a drop-in for the harness's `draw`, but only
    G4 is implemented -- anything else draws G4 rather than nothing, because a
    control that silently fails to paint is a row an artist cannot switch off.
    """
    rect = QRectF(rect)
    h = rect.height()
    v = 0.0 if v < 0.0 else (1.0 if v > 1.0 else float(v))
    accent = tok["accent"]

    p.save()
    p.setRenderHint(QtGui.QPainter.Antialiasing, True)
    try:
        _glass(p, tok, rect, v, accent, h, ios=True, label=True,
               stretch=0.16, caustic=True)
    finally:
        p.restore()
