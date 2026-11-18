"""ui/shared/controls3.py

The 3.0 controls, as DRAWING functions -- style S5 SPLIT and the drop block.

PORTED FROM `design/zstyles.py` (the S5 branch) and `design/zdrop.py` (the
D1 BADGE STACK block). Both were picked by Harshal on 2026-08-29:
*"S5 is much better."*

WHY DRAWING FUNCTIONS AND NOT WIDGET CLASSES. A widget owns its own rectangle
and nothing else; this look needs the OUTSIDE half of every glow painted by the
PARENT, before the child draws, because Qt cannot paint outside a widget's
rect and the spill IS the effect. So the geometry stays with the painter and
the widgets (next phase) become thin shells that call in here. It also means
the harness and the app can share one draw, which is the only thing that stops
an approved picture and a shipped screen quietly diverging.

EVERY CONTROL ON THE SCREEN IS THE SAME BUTTON. The selected tab is not a
different SHAPE from the unselected one -- it is the same one with its icon
block lit. That is what makes a screen read as one interface rather than as a
pile of widgets, and it is why `primary` is a 0..1 loud/quiet dial rather than
a set of style names.

ASCII-only source. hou / pxr are never imported here.
"""

import math

from PySide6.QtCore import Qt, QPointF, QRect, QRectF
from PySide6.QtGui import QColor, QFontMetrics, QPainterPath, QPen

from ui.shared import icons3
from ui.shared import paint3 as paint

TITLE_TEXT = "Drag & drop .hip file(s)"
SUB_TEXT = "Multiple .hip files are supported"


# ---------------------------------------------------------------------------
# chrome primitives
# ---------------------------------------------------------------------------

def text(p, x, y, s, fnt, colour, align=Qt.AlignLeft | Qt.AlignVCenter,
         width=None):
    """Draw one line, vertically centred on `y`. Returns its advance."""
    p.setFont(fnt)
    p.setPen(QColor(colour))
    fm = QFontMetrics(fnt)
    w = width if width is not None else fm.horizontalAdvance(s) + 4
    p.drawText(QRect(int(x), int(y - fnt.pixelSize()), int(w),
                     int(fnt.pixelSize() * 2)), align, s)
    return fm.horizontalAdvance(s)


def caption_buttons(p, tok, right, cy, step=46):
    """Minimise / maximise / close, hand-drawn as vectors.

    VECTORS AND NOT A FONT GLYPH: Qt's offscreen platform ships no native
    caption glyphs, so a font-drawn chrome screenshots as three empty boxes --
    and the same trap bites the frozen exe on a machine missing the face. See
    the note at the top of `icons3`.
    """
    pen = QPen(QColor(tok["text_dim"]), 1.3)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    x = right - 22
    p.drawLine(QPointF(x - 5, cy - 5), QPointF(x + 5, cy + 5))       # close
    p.drawLine(QPointF(x + 5, cy - 5), QPointF(x - 5, cy + 5))
    x -= step
    p.drawRect(QRectF(x - 5, cy - 5, 10, 10))                        # maximise
    x -= step
    p.drawLine(QPointF(x - 5.5, cy), QPointF(x + 5.5, cy))           # minimise


def gear(p, tok, cx, cy, radius=10.5, colour=None):
    """The settings cog, drawn rather than loaded -- same reason as above.

    A FILLED SILHOUETTE, NOT A RING WITH RAYS. The first version drew a circle
    with eight straight strokes radiating out of it, and Harshal called it on
    2026-08-30: that is the universal drawing of a SUN. A cog and a sun differ
    by SILHOUETTE -- joined teeth on a bored ring versus detached strokes around
    a disc -- so no stroke tuning fixes it. See `icons3.cog_path`.
    """
    colour = colour or tok["accent"]
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(colour))
    p.drawPath(icons3.cog_path(cx, cy, radius))


def mode_tag(p, tok, x, cy, label="DEADLINE MODE", font_fn=None):
    """The current mode, as a quiet tag beside the window title.

    THE BOTTOM-LEFT SWITCH IS GONE -- Harshal, 2026-08-29, pointing straight at
    it: *"also remove this."* But removing it outright also removed the only
    place the screen said WHICH MODE YOU ARE IN, and that decides whether
    pressing the button renders here or hands the job to the farm. So this is
    the same fact, moved to where a window normally states what it is, and drawn
    as a tag rather than as a control: it REPORTS, it is not pressed.
    """
    from PySide6.QtGui import QFont
    if font_fn is None:
        from ui.shared.theme3 import font as font_fn
    f = font_fn(10, QFont.Weight.Bold, 1.5)
    fm = QFontMetrics(f)
    w = fm.horizontalAdvance(label) + 22
    r = QRectF(x, cy - 11, w, 22)
    path = paint.rounded(r, 11)
    fill = paint.mix(tok["card"], tok["accent"], 0.30)
    fill.setAlpha(200)
    p.fillPath(path, fill)
    edge = QColor(tok["accent"])
    edge.setAlpha(78)
    p.strokePath(path, QPen(edge, 1.0))
    p.setFont(f)
    p.setPen(QColor(paint.lift(tok["accent"], tok["white"], 0.42)))
    p.drawText(r.toRect(), Qt.AlignCenter, label)
    return r


# ---------------------------------------------------------------------------
# S5 SPLIT
# ---------------------------------------------------------------------------

def s5_width(text, fnt, height, S=1.0):
    """How wide an S5 button has to be to hold `text`.

    THE CALLER NEEDS THIS BEFORE IT CAN PLACE THE BUTTON, because the two bottom
    actions are right-aligned -- their left edge is only known once their width
    is. Spelled here, beside the drawing code, so a padding change cannot move
    the text without moving the box it sits in. A hand-counted constant was fine
    while a label sat in the middle of a fixed pill; an S5 button's text starts
    after its icon block, so a guessed width crops the last letter and nothing
    in the code says it will.
    """
    fm = QFontMetrics(fnt)
    return height * 1.05 + 12 * S + fm.horizontalAdvance(text) + 18 * S


def s5_split(p, tok, rect, text, ic_name, fnt, primary=1.0, S=1.0,
             reverse=False):
    """One S5 SPLIT button: a colour icon block, a hairline, the label on glass.

    `primary` is the loud/quiet axis, 0..1. Above 0.45 the button is "lit" --
    selected tab, or the primary action.
    """
    r = QRectF(rect)
    accent = tok["accent"]
    lit = primary > 0.45
    radius = 10 * S
    path = QPainterPath()
    path.addRoundedRect(r, radius, radius)

    # THE SELECTED BUTTON EMITS. Harshal, 2026-08-29, circling the tab strip:
    # *"add more glow to the selected button and brighten the button border with
    # glow so it will be more highlighted... currently its not that visible
    # between Dim button and seleccted one."*
    #
    # SQUASHED, AND SIZED OFF THE HEIGHT. A round bloom under a 176x40 control
    # balloons into whatever sits 40 px above it -- on this screen that is the
    # window title. `min(w*0.58, h*1.55)` is the formula the rest of the system
    # already uses for exactly this reason.
    if lit:
        paint.bloom(p, r.center(),
                    min(r.width() * 0.58, r.height() * 1.55) * 1.35,
                    accent, 0.40 * primary, squash=0.62)

    # REVERSE swaps the two halves: the body becomes the orange field with white
    # type on it and the icon block becomes the dark one with a white mark in
    # it. Harshal, spelling it out after a first wrong reading of "reverse the
    # color coding": *"Launch render bg section will filled with orange color
    # and text will be in pure white. and left side icon will be pure white and
    # surrounding will be black."* Normal S5 is the other way round.
    if reverse and lit:
        base = QColor(accent)
    else:
        base = QColor(tok["card"])
        base.setAlpha(int(tok["card_alpha"] * 255))
    p.fillPath(path, base)

    p.save()
    p.setClipPath(path)
    p.fillRect(r, paint.glass(r, tok["sheen_top"], tok["sheen_bottom"]))
    # THE ICON BLOCK IS KEYED TO THE HEIGHT, not to a fixed 42. The approved
    # sheet drew 40px buttons at 2x, so its block was 84 wide beside an 80 tall
    # body -- a ratio of 1.05. Spelled as a constant, the same block would be 42
    # wide on a 34px tab, which is 1.24 and reads as a different button. Keyed
    # to the height, a tab and an action button are visibly the same control at
    # two sizes, which is the whole point of picking one style for the screen.
    block = QRectF(r.left(), r.top(), r.height() * 1.05, r.height())
    if reverse and lit:
        bf = QColor(tok["ink_dark"])
    else:
        bf = QColor(accent)
        # 0.14 FOR AN UNSELECTED BLOCK, down from 0.26. *"whichever is not
        # selected, make them bit more Dim including icons and texts too."*
        bf.setAlphaF(0.92 if lit else 0.14)
    p.fillRect(block, bf)
    p.restore()

    ic_col = ("#FFFFFF" if reverse
              else paint.ink(accent, tok["white"], tok["ink_dark"])) if lit \
        else tok["text_faint"]
    ic = icons3.icon(ic_name, ic_col, 17 * S, 1.7 * S)
    p.drawPixmap(int(block.center().x() - ic.width() / 2.0),
                 int(block.center().y() - ic.height() / 2.0), ic)
    p.setPen(QPen(QColor(tok["bg"]), 1.0 * S))
    p.drawLine(QPointF(block.right(), r.top() + 1),
               QPointF(block.right(), r.bottom() - 1))

    # THE BORDER IS THE OTHER HALF OF "SELECTED". A glow with a dead edge reads
    # as a smudge BEHIND the button; a lit EDGE is what makes it read as the
    # button itself being on.
    if lit:
        edge = QColor(accent)
        edge.setAlpha(225)
        p.strokePath(path, QPen(edge, 1.5 * S))
    else:
        p.strokePath(path, QPen(paint.mix(tok["line"], accent, 0.10), 1.0 * S))

    p.setFont(fnt)
    # PURE WHITE ON THE ORANGE, on his instruction -- not the palette's warm
    # off-white. tok["text"] is already #FFFFFF.
    p.setPen(QColor(tok["text"] if lit else tok["text_faint"]))
    p.drawText(QRectF(block.right() + 12 * S, r.top(),
                      r.width(), r.height()).toRect(),
               Qt.AlignLeft | Qt.AlignVCenter, text)


# ---------------------------------------------------------------------------
# the drop block  (D1 BADGE STACK)
# ---------------------------------------------------------------------------

def _badge(p, tok, rect, radius, icon_px, lit=True):
    """The drop mark in a filled tile -- the S5 button's icon block, grown.

    THE SAME BLOCK AS THE BUTTONS ON PURPOSE. S5 is every control on this
    screen; a drop mark drawn in some other idiom would be the one thing in the
    window speaking a different language.
    """
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect), radius, radius)
    fill = QColor(tok["accent"])
    fill.setAlphaF(0.92 if lit else 0.26)
    p.fillPath(path, fill)
    paint.bevel(p, QRectF(rect), 0.30)
    ic = icons3.icon("tray",
                     paint.ink(tok["accent"], tok["white"], tok["ink_dark"])
                     if lit else tok["text_dim"],
                     icon_px, icon_px * 0.085)
    p.drawPixmap(int(QRectF(rect).center().x() - ic.width() / 2.0),
                 int(QRectF(rect).center().y() - ic.height() / 2.0), ic)


# ---------------------------------------------------------------------------
# the entrance motion  (MOTION B "SLIDE", approved 2026-08-29)
# ---------------------------------------------------------------------------
#
# PORTED VERBATIM FROM `design/zdrop.py`, and that is the point of it. The
# harness has been able to draw this since 2026-08-29; the app could not, and
# nobody noticed for two days because the decision was written into CLAUDE.md
# beside the palette and the button style, and a list of DECISIONS was read as a
# list of THINGS THAT EXIST. Harshal, 2026-08-31: *"by the way im not seeing this
# animation here."* He was right -- six frames of the real window, 0 pixels
# different.
#
# THE ANIMATION IS A TRANSFORM ON THE SAME DRAW, never a second implementation.
# Each of the three pieces is drawn through `_piece`, which supplies an offset,
# an opacity and a mask. At t=1 every Step is the identity, so the finished
# frame IS the still and the two cannot disagree.
#
# Only "slide" is ported. "bouncy" was the other candidate and was not picked,
# so it stays in the harness where unshipped alternatives belong.


def _clamp(t):
    return 0.0 if t < 0.0 else (1.0 if t > 1.0 else float(t))


def ease_out_cubic(t):
    t = _clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_out_quint(t):
    """Smoother than an exponential, and that is the whole point of it here.

    Harshal on the first slide, 2026-08-29: *"this motion is really nice but i
    need more smoothness and bit more fadeness to it."*

    An exponential dumps most of its distance into the first FEW PERCENT of its
    time -- at t=0.1 it has already travelled half the way -- so there are barely
    any frames in the fast part and the eye gets a couple of smeared positions
    and then a stop. A quintic covers half the distance by t=0.13 instead, gentle
    enough to actually SEE, and still lands with the ease-out settle.
    """
    t = _clamp(t)
    return 1.0 - (1.0 - t) ** 5


#: (start, duration) per piece, as fractions of the whole timeline.
#:
#: THE MARK LEADS AND THE SUB-LINE TRAILS, because that is the order the eye
#: reads them in; staggered the other way the block assembles backwards and
#: reads as a glitch even when nobody can say why. Round 3 tightened the stagger
#: to 0.12 / 0.24 so the three pieces overlap and the block arrives as ONE
#: movement rather than as three.
SLIDE_STEPS = ((0.00, 0.74), (0.12, 0.74), (0.24, 0.70))

#: How far below its final position each piece starts, in pixels, before the
#: 1.35 multiplier in `entrance_steps`. A short slide on a slow curve reads as
#: hesitation; give it further to travel and the same curve reads as weight.
SLIDE_RISE = 34.0


class Step(object):
    """One piece's state at time `t`: where it is, how solid, and its mask.

    `dy`     pixels below its final position
    `alpha`  0..1
    `mask`   0..1 of the piece's height that is visible, measured from the
             BOTTOM of its box -- 1.0 means no mask at all
    """

    __slots__ = ("dy", "alpha", "mask")

    def __init__(self, dy=0.0, alpha=1.0, mask=1.0):
        self.dy, self.alpha, self.mask = dy, alpha, mask


def entrance_steps(motion, t, rise=SLIDE_RISE):
    """The three Steps for this frame. `motion` is "slide" or None.

    Anything that is not "slide" returns three identity Steps, so an unknown
    motion name degrades to the still rather than to a surprise.
    """
    if motion != "slide":
        return [Step(), Step(), Step()]

    out = []
    for start, dur in SLIDE_STEPS:
        u = _clamp((t - start) / dur)
        e = ease_out_quint(u)
        # THE FADE RUNS OVER THE FIRST 55% ONLY, and is finished well before the
        # piece lands, so the MASK is still what completes the reveal. A fade
        # doing the whole job turns an Apple-style reveal into an ordinary web
        # one; he asked for "a bit more", and 0.55 is what a bit more looks like.
        out.append(Step(dy=(1.0 - e) * rise * 1.35,
                        alpha=ease_out_cubic(u / 0.55) if u < 0.55 else 1.0,
                        mask=e))
    return out


def _piece(p, box, step, body):
    """Draw one piece through its Step. `body` takes a painter and draws it."""
    if step.alpha <= 0.003:
        return
    p.save()
    if step.mask < 0.999:
        # ANCHORED TO THE BOTTOM OF THE BOX, opening upward, so the piece
        # appears to rise out of the line below it rather than to grow.
        h = box.height() * step.mask
        p.setClipRect(QRectF(box.left() - 40, box.bottom() - h,
                             box.width() + 80, h + 2))
    p.setOpacity(step.alpha)
    p.translate(0.0, step.dy)
    body(p)
    p.restore()


def drop_block(p, tok, card, font_fn, title=TITLE_TEXT, sub=SUB_TEXT,
               motion=None, t=1.0):
    """The centre composition of the drop area: badge, headline, note.

    `font_fn(px, weight, spacing)` builds a face -- injected rather than
    imported so this stays usable from the harness and from the widget alike.

    `motion="slide"` plays the approved entrance at time `t` (0..1). The DEFAULT
    IS THE STILL and is byte-identical to what shipped before the motion
    existed, which is what keeps `test_paint3_parity` at zero.
    """
    from PySide6.QtGui import QFont
    cx, cy = card.center().x(), card.center().y()
    st = entrance_steps(motion, t)

    title_c = paint.lift(tok["accent"], tok["white"], 0.30)
    # THE SUB-LINE IS LIFTED, and it is a readability fix rather than taste.
    # text_dim (#A09D99) is tuned to sit on a near-black CARD. This block sits
    # on the BRIGHTEST part of the box's own gradient, and against that the same
    # grey has almost no separation left -- in the first layout sheet the line
    # was very nearly invisible in three of five layouts. Halfway to the paper
    # puts it back.
    sub_c = paint.mix(tok["text_dim"], tok["white"], 0.50).name()

    ft = font_fn(30, QFont.Weight.Bold, 0.2)
    fs = font_fn(14, QFont.Weight.Normal, 0.4)
    fm, fms = QFontMetrics(ft), QFontMetrics(fs)
    tw = fm.horizontalAdvance(title)
    sw = fms.horizontalAdvance(sub)

    badge = 86.0
    # The block's own key light, so the eye lands in the middle of an otherwise
    # empty box. It sits with the COMPOSITION, not at a fixed window offset.
    p.save()
    paint.bloom(p, QPointF(cx, cy - 58), 180, tok["accent"], 0.12)
    p.restore()

    # THE HALO IS NOT A PIECE. It stays put while the three pieces arrive --
    # the same as the harness -- because a key light that slides in with the
    # content reads as the whole box moving rather than as the block landing in
    # a lit space.
    # Takes the painter `_piece` hands it rather than closing over `p`: they are
    # the same object today, but `_piece` is where the transform and the clip
    # live, so a body that reaches around it would be a bug waiting to happen.
    def _line(q, fnt, colour, box, s):
        q.setFont(fnt)
        q.setPen(QColor(colour))
        q.drawText(box.toRect(), Qt.AlignLeft | Qt.AlignVCenter, s)

    brect = QRectF(cx - badge / 2.0, cy - 118, badge, badge)
    _piece(p, brect, st[0], lambda q: _badge(q, tok, brect, 22, 46))

    tbox = QRectF(cx - tw / 2.0, cy - 8, tw + 6, 42)
    _piece(p, tbox, st[1], lambda q: _line(q, ft, title_c, tbox, title))

    sbox = QRectF(cx - sw / 2.0, cy + 32, sw + 6, 24)
    _piece(p, sbox, st[2], lambda q: _line(q, fs, sub_c, sbox, sub))


def drop_card(p, tok, card, scope="box", drift=None):
    """The drop area's own surface: ground, wash, aurora, sheen, bevel, dashes.

    `scope="box"` is the approved answer to Harshal's *"show me one more design
    where you add gradient only inside this box"* -- the window is flat
    near-black and the whole aurora is CLIPPED INSIDE this card, so the box is
    the only lit thing on screen. It turns the colour from the ROOM the app sits
    in into the CONTENT of one panel.

    `drift` is the SLOW GRADIENT ANIMATION Harshal approved 2026-09-02 (*"can we
    have a slow smooth gradient animation here... those two colours will float
    around in the space"*). It is a wall-clock time in SECONDS, or None.
    - None  -> the RESTING card, byte-for-byte the static design. The parity
      test and the design harness use this, so the approved still cannot move.
    - a float -> the two veils and the centre bloom float on slow sine paths
      that are EACH ZERO at drift=0, so switching the animation on does not jump
      the card -- it eases out of the exact resting positions. Periods are
      different primes (17..37 s) so the motion never visibly repeats, and the
      amplitudes keep orange on the left and blue on the right (they are colour
      opposites; the middle would go grey if they crossed).
    """
    cpath = paint.rounded(card, tok["radius"])

    # THE BOX BRINGS ITS OWN GROUND. In "window" scope the card is 34% opaque
    # BECAUSE the aurora is already behind it -- it only has to tint what is
    # there. With the window flat black there is nothing behind it, so the same
    # card would be a sheet of glass over nothing and every blob painted into it
    # would land on bare black.
    if scope == "box":
        # --- G02 BLUE RADIAL TINT, his pick on 2026-08-31 -------------------
        #
        # *"this gradient separation is very prominant and sharp.. it doesnt
        # feel like smoothly blending... what if we keep blue titn with radial
        # effect"* -- and the radial tint was his own suggestion, drawn as G02
        # on `design/s1_grad/SHEET.png` and picked off it.
        #
        # WHY THE OLD ONE HAD A VISIBLE SEAM, in three parts, because "make it
        # softer" applied to any one of them alone changes nothing:
        #   1. THE MEETING LINE. Warm-left / cool-right with a deliberate gap
        #      down the middle (orange and blue are opposites; what sits between
        #      them is grey). That gap IS the boundary -- two families of light
        #      stop near the same vertical and neither crosses it.
        #   2. THE KNEE in `FALLOFF` (see `paint3.VELVET`), which turns a big
        #      blob into a soft-edged disc, so four blobs read as four OBJECTS.
        #   3. 8-BIT BANDING: ~20 levels across 900px is a Mach band every 45px,
        #      and no arrangement of light cures that -- only dither.
        #
        # G02 removes all three at once. There is ONE cool source and it is a
        # VEIL covering the whole card, so nothing meets anything and there is
        # no line to find; the warm side is a single pool rather than a family;
        # the centre glow uses VELVET; and the grain dithers what is left.
        w, h = card.width(), card.height()
        big = max(w, h)
        # Positions. drift=None -> the exact resting values (unchanged, so the
        # still is byte-identical to the design). drift=<seconds> -> each blob
        # eases away from its resting spot on a slow sine (every term is 0 at
        # drift=0, so turning the animation on does not jump the card).
        bx, by = 0.62, 0.42        # blue veil
        ox, oy = 0.16, 0.30        # orange veil
        lx, ly = 0.50, 0.44        # centre bloom
        if drift is not None:
            t = float(drift)
            bx += 0.12 * math.sin(t * (math.tau / 29.0))
            by += 0.09 * math.sin(t * (math.tau / 19.0))
            ox += 0.12 * math.sin(t * (math.tau / 23.0))
            oy += 0.09 * math.sin(t * (math.tau / 31.0))
            lx += 0.05 * math.sin(t * (math.tau / 37.0))
            ly += 0.04 * math.sin(t * (math.tau / 17.0))
        p.fillPath(cpath, QColor(tok["bg"]))
        p.save()
        p.setClipPath(cpath)
        paint.veil(p, card, card.left() + w * bx, card.top() + h * by,
                   big * 1.15, tok["blue"], 0.30)
        paint.veil(p, card, card.left() + w * ox, card.top() + h * oy,
                   big * 0.62, tok["accent"], 0.24)
        paint.bloom(p, QPointF(card.left() + w * lx, card.top() + h * ly),
                    big * 0.42, tok["accent"], 0.055, bounds=card,
                    falloff=paint.VELVET)
        # GRAIN IS OFF ON THIS CARD (Harshal, 2026-09-02: *"the whole background
        # gradient feels grainy grainy... it desnt looks super soomth and clean
        # gradient... it very noisy"*). He picked "grain off" off a 1:1 sheet.
        #
        # IT WAS 10, AND THE COMMENT THAT USED TO BE HERE JUSTIFIED IT AS DITHER
        # "the only thing that breaks an 8-bit band". MEASURED, and that was
        # wrong on both counts:
        #   - with grain OFF the biggest single-pixel step anywhere in a clean
        #     strip is ALREADY 1 level, with ZERO steps of >=2. There is no band
        #     EDGE to break; the card is at the 8-bit floor as drawn.
        #   - the grain made it measurably ROUGHER, not smoother: strength 10
        #     random noise is speckle, and even a 1-level ORDERED (Bayer) dither
        #     pushed the max step to 2 and introduced 80 steps of >=2.
        # The soft rings that remain are ~19 luminance levels spread over
        # ~1400px (about 74px per level) -- Mach banding on a 1-level ramp, which
        # no stop count and no dither can improve. Raising the veil ALPHAS (more
        # levels across the same width) is the only lever left, and that is a
        # design change, not a smoothing fix.
        # Probes: `smooth_probe.py` / `GRAIN_OPTIONS.png` / `SMOOTH_OPTIONS.png`.
        #
        # Finer gradient stops were tried too (veil 14 -> 64, VELVET 17 -> 65):
        # numerically IDENTICAL (max step 1, 0 contour edges, 19 levels). Do not
        # re-attempt it expecting a win.
        paint.grain(p, card, 0)
        p.restore()
        paint.bevel(p, card, tok["bevel"])
        cedge = QColor(tok["accent"])
        cedge.setAlpha(64)
        p.strokePath(cpath, QPen(cedge, 1.0))
        _drop_dashes(p, tok, card)
        return

    p.fillPath(cpath, paint.wash(card, tok["card"], tok["accent"], tok["bg"],
                                 tok["drop_alpha"], tok["drop_grad_top"],
                                 tok["grad_mid"], tok["drop_grad_bot"]))
    p.save()
    p.setClipPath(cpath)
    if scope == "box":
        # THE WHOLE AURORA, CLIPPED TO THE CARD, AT THE WINDOW'S OWN GAIN.
        # Measured against the CARD's rectangle, not the window's -- the blob
        # positions are fractions, so handing them the window would put half the
        # spots outside the clip.
        #
        # x1.0 AND NOT x1.9. The first attempt reasoned that a panel has less
        # room for light to build up in and turned it up -- and the render came
        # back a pastel wash with the headline no longer readable on it. The
        # reasoning was wrong: the card is 1872x882 against a 1920x1160 window,
        # so the radii come out within 3% of each other and the light needed no
        # help at all.
        paint.mesh(p, card, tok["mesh"])
    p.fillRect(card, paint.glass(card, tok["sheen_top"], tok["sheen_bottom"]))
    # The card's own key light, under the drop mark. Flattened, or a round glow
    # in a card this wide balloons into the chrome above it.
    #
    # NO PRISM HERE. The diagonal shafts are a BUTTON effect -- across a 1870 px
    # card each shaft becomes a 250 px polygon whose straight edge is plainly
    # visible, and it reads as gradient banding rather than as light.
    paint.bloom(p, QPointF(card.center().x(), card.center().y() + 30),
                card.width() * 0.36, tok["accent"], 0.15, bounds=card,
                squash=0.52)
    p.restore()
    paint.bevel(p, card, tok["bevel"])
    cedge = QColor(tok["accent"])
    cedge.setAlpha(64)
    p.strokePath(cpath, QPen(cedge, 1.0))

    _drop_dashes(p, tok, card)


def _drop_dashes(p, tok, card):
    # THE DASHED INNER OUTLINE is what makes an empty card say DROP HERE rather
    # than merely being empty. The 2.0 build said it with a gradient, which
    # reads as decoration and not as an instruction.
    #
    # ITS OWN FUNCTION since the G02 branch returns early -- and it must run in
    # BOTH branches, or the card stops saying what it is for.
    inner = card.adjusted(34, 34, -34, -34)
    dash = QPen(QColor(tok["accent"]), 1.4)
    dash.setStyle(Qt.PenStyle.CustomDashLine)
    dash.setDashPattern([7, 9])
    c = QColor(tok["accent"])
    c.setAlpha(56)
    dash.setColor(c)
    p.setPen(dash)
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(inner, tok["radius"] - 4, tok["radius"] - 4)


# ---------------------------------------------------------------------------
# SCREEN 0 -- the mode dialog  (design V8, "GLASS ON BLACK")
# ---------------------------------------------------------------------------
#
# PORTED FROM `design/s4_mode.v8_glass_on_black`, which Harshal picked on
# 2026-08-31 after four rounds of alternatives: *"i liked this one more let
# keep this one but make it bit more frosted"*, then, having seen the frosted
# versions, *"no just revert back to here and only update theh icons i chose
# with."* So V8 ships EXACTLY as drawn, with the two marks swapped.
#
# THE ONE IDEA IN V8, and the reason it beat nine others: the card is flat and
# near-black, and ALL of the light lives inside the two tiles. Everywhere else
# in this app the window is lit and the panels sit in it; here that is inverted,
# so the light stops being decoration and starts saying WHERE THE CHOICES ARE.
# It is the same call Harshal made for the Analyze screen -- *"add gradient only
# inside this box"* -- taken one level further down, to two boxes.

#: The two extra hues V8's tiles use. They are `volcanic_ash`'s own amber and
#: ember, spelled here because `TOKENS` exposes the finished `mesh` rather than
#: the colours it was mixed from.
_AMBER, _EMBER = "#FF8A2B", "#C24405"


def mode_tile_mesh(tok, warm=True):
    """The aurora inside ONE tile: warm for the left, cool for the right.

    THESE ARE NOT `tok["mesh"]`. That set is fractioned against a whole WINDOW,
    and a mesh spot's radius is a fraction of the rect it is handed -- pass the
    window's spots to a 400 px tile and most of them land outside the clip while
    the few that remain are far too wide. These are re-fractioned for a tile.
    """
    if warm:
        return ((0.24, 0.20, 0.80, tok["accent"], 0.200),
                (0.14, 0.78, 0.78, tok["accent"], 0.175),
                (0.66, 0.48, 0.70, _AMBER, 0.095),
                (0.88, 0.94, 0.72, _EMBER, 0.100))
    return ((0.76, 0.20, 0.80, tok["cyan"], 0.130),
            (0.88, 0.64, 0.86, tok["blue"], 0.195),
            (0.30, 0.86, 0.76, tok["blue"], 0.130),
            (0.06, 0.36, 0.70, tok["blue"], 0.085))


def mode_card(p, tok, card, radius=20):
    """The dialog's own surface: flat, near-black, one quiet edge.

    ALPHA 0.14 AND NO MESH, which is most of what makes V8 V8. The normal card
    alpha is 0.72 and the drop area's is 0.34; at either of those this surface
    starts competing with the two tiles standing on it, and the screen goes back
    to being a lit window with panels in it.
    """
    path = paint.rounded(card, radius)
    p.fillPath(path, QColor(tok["bg"]))
    p.fillPath(path, paint.wash(card, tok["card"], tok["accent"], tok["bg"],
                                0.14, tok["drop_grad_top"], tok["grad_mid"],
                                tok["drop_grad_bot"]))
    p.save()
    p.setClipPath(path)
    p.fillRect(card, paint.glass(card, tok["sheen_top"], tok["sheen_bottom"]))
    paint.grain(p, card, tok["grain"])
    p.restore()
    paint.bevel(p, card, tok["bevel"])
    edge = QColor(tok["accent"])
    edge.setAlpha(40)
    p.strokePath(path, QPen(edge, 1.0))
    return path


def mode_tile(p, tok, rect, radius=15, warm=True):
    """One choice's surface: its own ground, wash, clipped aurora, sheen, edge.

    THE TILE BRINGS ITS OWN GROUND (`bg` first, then a 0.40 wash). The card
    behind it is nearly black and carries no light at all, so a see-through tile
    here would be a pane over nothing -- every blob painted into it would land
    on bare black and the tile would read as a smudge rather than as a lit
    object.

    The edge takes the tile's own side of the palette: warm on the left, cool on
    the right. That pairing is atmosphere, not meaning -- BOTH marks stay in the
    brand accent (see `mode_block`), which is what keeps blue free to go on
    meaning LABEL on the Render Passes screen.
    """
    path = paint.rounded(rect, radius)
    p.fillPath(path, QColor(tok["bg"]))
    p.fillPath(path, paint.wash(rect, tok["card"], tok["accent"], tok["bg"],
                                0.40, 0.34, tok["grad_mid"], 0.20))
    p.save()
    p.setClipPath(path)
    paint.mesh(p, rect, mode_tile_mesh(tok, warm))
    p.fillRect(rect, paint.glass(rect, tok["sheen_top"], tok["sheen_bottom"]))
    p.restore()
    paint.bevel(p, rect, tok["bevel"])
    edge = QColor(tok["accent"] if warm else tok["cyan"])
    edge.setAlpha(70)
    p.strokePath(path, QPen(edge, 1.0))
    return path


def mode_block(p, tok, rect, icon_name, radius=12, icon_px=24):
    """The mark, in the S5 button's icon block.

    EVERY MARK ON THIS DIALOG IS THIS BLOCK, and BOTH are the accent. The mode
    options are the biggest buttons in the application; drawing their marks in
    some other idiom would make the first screen the artist ever sees the one
    place that does not speak the same language as the rest of the app.
    """
    path = paint.rounded(rect, radius)
    fill = QColor(tok["accent"])
    fill.setAlphaF(0.92)
    p.fillPath(path, fill)
    paint.bevel(p, rect, 0.30)
    ic = icons3.icon(icon_name,
                     paint.ink(tok["accent"], tok["white"], tok["ink_dark"]),
                     icon_px, max(1.5, icon_px * 0.075))
    p.drawPixmap(int(rect.center().x() - ic.width() / 2.0),
                 int(rect.center().y() - ic.height() / 2.0), ic)


def popup_card(p, tok, card, radius=18, mesh_gain=0.50):
    """A small dialog's surface -- `mode_card`, plus a dimmed aurora inside it.

    THE MODE DIALOG CAN AFFORD A FLAT CARD AND THESE CANNOT. There the light
    lives in two big lit tiles standing on the card; a frame-range popup has one
    text field and a note, so a flat near-black card would be the one 3.0
    surface with no colour in it at all -- a grey box that happens to have the
    new type on it.

    The aurora is CLIPPED INSIDE and turned down (Screen 2's lesson: a card that
    holds readable content takes the light at less than full strength, or what
    survives between the words is brighter than the words). Measured against the
    CARD's rectangle, never the window's -- the blob positions are fractions, so
    handing them the window would put most of the spots outside the clip.
    """
    path = mode_card(p, tok, card, radius)
    p.save()
    p.setClipPath(path)
    paint.mesh(p, card, tuple((fx, fy, r, c, g * mesh_gain)
                              for fx, fy, r, c, g in tok["mesh"]))
    p.fillRect(card, paint.glass(card, tok["sheen_top"], tok["sheen_bottom"]))
    p.restore()
    paint.bevel(p, card, tok["bevel"])
    edge = QColor(tok["accent"])
    edge.setAlpha(64)
    p.strokePath(path, QPen(edge, 1.0))
    return path


def feature_dots(p, tok, x, y, items, fnt, gap=17, dot=2.4):
    """The feature list under a tile: a small filled dot, then the words.

    A DOT AND NOT A CHIP, kept from the 2.0 dialog deliberately. A bordered or
    filled chip reads as something you can press, and on a screen whose entire
    job is "press one of two things", a third pressable-looking object is a
    genuine misdirection.
    """
    fm = QFontMetrics(fnt)
    p.setFont(fnt)
    cx = x
    for s in items:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tok["accent"]))
        p.drawEllipse(QPointF(cx + dot, y), dot, dot)
        p.setPen(QColor(paint.mix(tok["text_dim"], tok["white"], 0.34).name()))
        p.drawText(QRect(int(cx + dot * 2 + 8), int(y - fnt.pixelSize()),
                         fm.horizontalAdvance(s) + 6,
                         int(fnt.pixelSize() * 2)),
                   Qt.AlignLeft | Qt.AlignVCenter, s)
        cx += dot * 2 + 8 + fm.horizontalAdvance(s) + gap
