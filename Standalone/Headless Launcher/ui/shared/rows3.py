"""ui/shared/rows3.py

Screen 2's passes list -- the column strip, the lit .hip band, and the pass row.

PORTED FROM `design/zrow.py`, approved by Harshal on 2026-08-29
(`design/s2_passes/FINAL.png`) with the Local half drawn 2026-08-31.

THE .hip IS A LIT BAND, NOT A COLUMN. In the shipping 2.0 table "Hip File" is
column 0 and is blank on every pass row -- it was always a group pretending to
be a column. The band carries the same per-hip Priority / Chunk / Pools the
build puts there, plus a master toggle whose third state (0.5 = SOME passes on)
parks the bead centrally with no word beside it.

TWO THINGS ARE BOTH NEEDED TO KEEP IT READABLE, and each alone fails: every pass
row SCRIMS ITS OWN GROUND, and the card's aurora runs at a reduced gain. Scrim
alone leaves the glow between rows brighter than the rows themselves; a low gain
alone gives a flat card that looks like a different application.

BLUE = LABEL, ORANGE = STATE. Blue paints the column headers, the .hip name and
the count capsules. Orange is left to mean live or user-modified only --
[FML]/[LOF]/[CFR], an overridden resolution / priority / chunk, and ON toggles.
Before that split, orange did both jobs and the tags competed with the scene
name for attention.

LOCAL MODE IS A FLAT LIST (`FLAT = True`): no bands, no master toggle, no fold
arrows, no Priority / Chunk / Pools. That is not a simplification for the
picture -- it is what `func/app_core.py` actually builds. The group-header rows
are written ONLY by `_populate_deadline_table`; the local `_populate_table` sets
five plain headers and never writes a GROUP_HEADER role. An earlier note in the
harness AND in this project's CLAUDE.md claimed Local was "Deadline with three
columns hidden", and both were wrong.

THE MODULE-LEVEL SWITCHES (`FLAT`, `TOGGLE`, `SHOW_CONTROL`, `HEADER_COLOR`,
`HIP_COLOR`, `COLUMNS`) ARE SET IMMEDIATELY BEFORE A DRAW -- see `configure()`.
That is safe, and only because Qt painting is synchronous and single-threaded:
nothing else can render between the assignment and the draw. They are globals
rather than parameters so that every body below stays byte-identical to the
harness it was proved against.

ASCII-only source. hou / pxr are never imported here.
"""

from PySide6 import QtGui
from PySide6.QtCore import Qt, QRectF, QPointF

# Local aliases rebound to the shipping kit -- see toggle3 for why the names
# are kept.
from ui.shared import icons3 as zicon
from ui.shared import paint3 as paint


ROW_H = 38          # one pass

BAND_H = 44         # one .hip group header

GAP = 14            # between one group and the next

HEAD_H = 28         # the column-name strip

INSET = 22          # from the card edge to the content

#: (key, label, icon, width, align). Width 0 means STRETCH - it takes whatever
#: is left over. The eight columns are the eight the shipping Deadline table
#: has: Hip File | Pass Name | Output Path | Frame Range | Resolution |
#: Priority | Chunk | Pools. "Hip File" is not a column here because the hip is
#: the GROUP, which is what it always really was - in the build, that column is
#: blank on every pass row and only ever filled on the header row.
COLUMNS = (
    ("tick",  "",            None,       44,  Qt.AlignLeft),
    ("name",  "PASS NAME",   "layers",   300, Qt.AlignLeft),
    ("out",   "OUTPUT PATH", "folder",   0,   Qt.AlignLeft),
    ("range", "FRAME RANGE", "frames",   200, Qt.AlignCenter),
    ("res",   "RESOLUTION",  "res",      180, Qt.AlignCenter),
    ("prio",  "PRIORITY",    "priority", 100, Qt.AlignCenter),
    ("chunk", "CHUNK",       "chunk",    86,  Qt.AlignCenter),
    ("pools", "POOLS",       "pools",    132, Qt.AlignLeft),
)

#: WHICH CONTROL SWITCHES A PASS ON. `None` is the checkbox the first draft
#: shipped; any `ztoggle.STYLES` name swaps in that sliding toggle instead.
#:
#: Harshal, 2026-08-29: *"rather than these checkboxes, i want to add this ON
#: and OFF animation toggle where ON on the right side and OFF will be on the
#: leftside."* Left here as a switch rather than a rewrite, because six
#: candidates have to be drawn in the SAME row before one of them is chosen -
#: and a candidate judged anywhere but in a real row is judged wrongly.
TOGGLE = None

#: Draw the row WITHOUT its on/off control.
#:
#: Needed by the glass toggles, which have to be handed a picture of what is
#: behind them before they can refract it. The harness renders the row with
#: this False to build that backdrop, then draws the control on top of it. If
#: the control were in the backdrop, the glass would refract a picture of
#: itself.
SHOW_CONTROL = True

#: THE COLUMN HEADERS AND THE .hip NAME, IN THE PALETTE'S BLUE.
#:
#: Harshal, 2026-08-29, underlining exactly those two things: *"make these font
#: color to blue the gradent we added that blue color."*
#:
#: They are the two LABELS on this screen - one names the columns, the other
#: names the scene - and everything else is either data or a control. Giving
#: the labels the cool colour and leaving orange to mean "live / you changed
#: this" is a real division of work rather than decoration: after this, orange
#: on this screen only ever means state.
#:
#: `None` falls back to the old warm treatment, so the sheet that offers the
#: brightness ladder can draw both.
HEADER_COLOR = None

HIP_COLOR = None

#: LOCAL MODE IS A FLAT LIST, WITH NO .hip BANDS AT ALL.
#:
#: Not a simplification for the picture - it is what the build does, verified in
#: `func/app_core.py` 2026-08-31: the group-header rows are created ONLY by
#: `_populate_deadline_table`, while the local `_populate_table` sets five plain
#: column headers and never writes a `GROUP_HEADER` role. So Local is not
#: "Deadline with three columns hidden", which is what an earlier note in
#: `s2_passes.py` assumed; it is a different table that happens to share a row.
FLAT = False

#: A toggle is wider than a checkbox, so its column has to be.
TICK_W_CHECKBOX = 44.0

TICK_PAD_L = 12.0

TICK_PAD_R = 14.0

def tick_width():
    """How wide the first column has to be for the CURRENT control.

    MEASURED FROM THE CONTROL, NOT TYPED. A fixed 68 was fine for five of the
    six candidates and silently WRONG for T2, whose track has to hold the word
    "OFF" and so runs at a 2.9 aspect - 58 px plus padding against a 68 px
    column, so the toggle sat on top of the pass name. It looked like a design
    problem with T2 and it was an arithmetic one in the column.
    """
    if not TOGGLE:
        return TICK_W_CHECKBOX
    from ui.shared import toggle3 as ztoggle
    return (TICK_PAD_L + ztoggle.size(TOGGLE, ztoggle.ROW_TOGGLE_H).width()
            + TICK_PAD_R)

def columns(width):
    """Resolve `COLUMNS` against a real content width -> {key: (x, w, align)}.

    THE STRETCH COLUMN IS COMPUTED, not guessed. Output paths are the longest
    strings on the screen and the only ones that must be allowed to run: fixing
    their width would mean eliding a path that had room to be read.
    """
    tick_w = tick_width()
    fixed = sum((tick_w if c[0] == "tick" else c[3]) for c in COLUMNS)
    out = {}
    x = 0.0
    for key, _label, _ic, w, align in COLUMNS:
        if key == "tick":
            cw = tick_w
        else:
            cw = (width - fixed) if w == 0 else float(w)
        out[key] = (x, cw, align)
        x += cw
    return out

def _elide(fm, s, width):
    """Cut a string to fit, with an ellipsis.

    ELIDED IN THE MIDDLE for paths and at the end for names. A path cut at the
    end loses the filename, which is the only part of it an artist reads; a name
    cut in the middle loses the pass, which is the only part of THAT anyone
    reads. Same call, opposite mode, and getting it the wrong way round makes a
    screenful of paths useless without looking obviously broken.
    """
    return fm.elidedText(s, Qt.ElideMiddle if "/" in s else Qt.ElideRight,
                         int(width))

def _text(p, x, y, s, fnt, colour, align=Qt.AlignLeft | Qt.AlignVCenter,
          width=None):
    p.setFont(fnt)
    p.setPen(QtGui.QColor(colour))
    fm = QtGui.QFontMetrics(fnt)
    w = width if width is not None else fm.horizontalAdvance(s) + 4
    p.drawText(QRectF(x, y - fnt.pixelSize(), w, fnt.pixelSize() * 2).toRect(),
               align, s)

def _rounded(rect, radius):
    path = QtGui.QPainterPath()
    path.addRoundedRect(QRectF(rect), radius, radius)
    return path

def tickbox(p, tok, cx, cy, on, size=18.0):
    """The pass-enable box.

    CHECKED = A FILLED ACCENT BLOCK WITH DARK INK IN IT, which is deliberately
    the SAME object as the icon block on an S5 button. The screen then has one
    idea of "this is live" rather than two, and a row that is on looks like the
    button that will act on it.

    The shipping build draws an aqua tick on a tinted field via a real Qt
    resource PNG, because QSS `url()` silently ignores `data:` URIs - see
    CLAUDE.md, `[[qt-qss-data-uri-gotcha]]`. That constraint survives this
    redesign: whatever this becomes, it becomes a real `:/icons` file.
    """
    r = QRectF(cx - size / 2.0, cy - size / 2.0, size, size)
    path = _rounded(r, 5.0)
    if on:
        p.fillPath(path, QtGui.QColor(tok["accent"]))
        ic = zicon.icon("check", paint.ink(tok["accent"], tok["white"],
                                           tok["ink_dark"]), size * 0.82, 2.1)
        p.drawPixmap(int(cx - ic.width() / 2.0), int(cy - ic.height() / 2.0), ic)
    else:
        edge = QtGui.QColor(tok["text_off"])
        edge.setAlpha(150)
        p.strokePath(path, QtGui.QPen(edge, 1.2))

def chip(p, tok, rect, label, lit, fnt, tint=None):
    """A small tag - the frame-range mode, and the count on a group band.

    LIT MEANS OVERRIDDEN, and that is the only thing this colour ever says on
    this screen. `[FFR]` is the scene's own range and stays grey; `[FML]`,
    `[LOF]` and `[CFR]` are the artist having typed something and go accent. An
    artist scanning forty rows for "what did I change" then has exactly one
    colour to look for.

    `tint` overrides the accent. The band's "4 of 6" count takes the label blue
    on Harshal's instruction - *"also give the same blue color to these
    capsules as well"* - and it belongs there: that capsule is a LABEL for the
    scene, not a thing the artist typed, so it should not be wearing the colour
    that means "you changed this".
    """
    hue = tint or tok["accent"]
    path = _rounded(rect, rect.height() / 2.0)
    if lit:
        fill = QtGui.QColor(hue)
        fill.setAlpha(46)
        p.fillPath(path, fill)
        edge = QtGui.QColor(hue)
        edge.setAlpha(110)
        p.strokePath(path, QtGui.QPen(edge, 1.0))
        fg = hue if tint else paint.lift(hue, tok["white"], 0.42)
    else:
        # PURE WHITE, not a faint grey. An unmodified `[FFR]` is still a frame
        # range an artist has to read; only its CHIP stays quiet, so the tag
        # colour keeps meaning "you changed this" without the numbers paying
        # for it.
        fill = QtGui.QColor(tok["line"])
        fill.setAlpha(150)
        p.fillPath(path, fill)
        fg = tok["text"]
    p.setFont(fnt)
    p.setPen(QtGui.QColor(fg))
    p.drawText(rect.toRect(), Qt.AlignCenter, label)

def field(p, tok, rect, value, lit, fnt, placeholder=None):
    """One small editable box - a resolution half, a priority, a chunk size.

    DRAWN AS A REAL FIELD even when it is showing an inherited value, because
    every one of these IS editable in the build and a number that looks like a
    label does not get clicked. The difference between inherited and typed is
    carried by COLOUR, not by whether it has a box.
    """
    path = _rounded(rect, 5.0)
    base = QtGui.QColor(tok["field"])
    base.setAlpha(210)
    p.fillPath(path, base)
    edge = QtGui.QColor(tok["accent"] if lit else tok["line"])
    # 175 AND NOT 130 FOR A TYPED VALUE. At 130 the override border on a 52 px
    # field was, rendered and looked at, indistinguishable from the inherited
    # one - and "which of these did I change" is the only question this colour
    # exists to answer.
    edge.setAlpha(175 if lit else 190)
    p.strokePath(path, QtGui.QPen(edge, 1.0))
    p.setFont(fnt)
    if value:
        p.setPen(QtGui.QColor(paint.lift(tok["accent"], tok["white"], 0.40)
                              if lit else tok["text"]))
        p.drawText(rect.toRect(), Qt.AlignCenter, value)
    elif placeholder:
        p.setPen(QtGui.QColor(tok["text_off"]))
        p.drawText(rect.toRect(), Qt.AlignCenter, placeholder)

def master_rect(rect):
    """Where a .hip band's master toggle sits - hard left, before the arrow."""
    from ui.shared import toggle3 as ztoggle
    if not TOGGLE:
        return QRectF(rect.left() + 12, rect.center().y() - 9, 18, 18)
    tw = ztoggle.size(TOGGLE, ztoggle.ROW_TOGGLE_H)
    return QRectF(rect.left() + 12, rect.center().y() - tw.height() / 2.0,
                  tw.width(), tw.height())

def master_value(hip):
    """0 = no pass on, 1 = every pass on, 0.5 = some.

    THE MIDDLE POSITION IS THE INDETERMINATE STATE, and it falls out of the
    design for free: G4's track label fades to nothing at exactly v=0.5, so a
    partly-selected scene shows a bead parked in the centre with NO word on it.
    A tri-state checkbox has to invent a third glyph for this; a slider already
    has somewhere to stand.
    """
    n = len(hip["passes"])
    if not n:
        return 0.0
    on = sum(1 for r in hip["passes"] if r.get("on"))
    return 0.0 if on == 0 else (1.0 if on == n else 0.5)

def master(p, tok, rect, hip):
    """The master toggle for one .hip."""
    from ui.shared import toggle3 as ztoggle
    mr = master_rect(rect)
    if TOGGLE:
        ztoggle.draw(p, tok, mr, TOGGLE, master_value(hip))
    else:
        tickbox(p, tok, mr.center().x(), mr.center().y(),
                master_value(hip) > 0.5)

def band(p, tok, rect, cols, hip, font_fn):
    """One .hip, as a lit strip across the whole list.

    THE ACCENT LIVES HERE. The shipping build paints this band a warm brown
    (`QColor(40, 32, 24)`) that is not in any palette and reads as a stain; in
    the new system it is the one row allowed to be genuinely lit, because it
    carries no small text. Two scenes on screen then separate at a glance,
    which is the entire job of a group header.
    """
    path = _rounded(rect, 9.0)
    wash = QtGui.QLinearGradient(rect.topLeft(), rect.topRight())
    hot = QtGui.QColor(tok["accent"])
    hot.setAlpha(58)
    cool = QtGui.QColor(tok["accent"])
    cool.setAlpha(10)
    # THE FAR END IS TRANSPARENT, NOT A DARK ORANGE. The first version ramped
    # into `accent.darker(400)`, which is opaque #3F1601 - so the right third of
    # every band, exactly where the three farm controls live, came back the same
    # warm brown stain this redesign is replacing. Ramping to alpha 0 leaves the
    # card's own tone there instead, and the numbers sit on a neutral ground.
    gone = QtGui.QColor(tok["accent"])
    gone.setAlpha(0)
    wash.setColorAt(0.0, hot)
    wash.setColorAt(0.62, cool)
    wash.setColorAt(1.0, gone)
    p.fillPath(path, QtGui.QColor(tok["card"]))
    p.fillPath(path, QtGui.QBrush(wash))
    paint.bevel(p, rect, tok["bevel"] * 1.4)
    edge = QtGui.QColor(tok["accent"])
    edge.setAlpha(70)
    p.strokePath(path, QtGui.QPen(edge, 1.0))

    # THE LEFT EDGE IS A SOLID ACCENT BAR. A band that is only a wash gets lost
    # the moment two of them are on screen with rows between; a hard 3 px edge
    # is what the eye actually latches onto when scrolling.
    p.save()
    p.setClipPath(path)
    p.fillRect(QRectF(rect.left(), rect.top(), 3.0, rect.height()),
               QtGui.QColor(tok["accent"]))
    p.restore()

    cy = rect.center().y()

    # THE MASTER TOGGLE, before the fold arrow. Harshal, 2026-08-29: *"i want
    # to add a overall toggle per .hip file here before the arrow button."*
    if SHOW_CONTROL:
        master(p, tok, rect, hip)

    # fold arrow
    ic = zicon.icon("chev_down" if not hip.get("collapsed") else "chev_right",
                    paint.lift(tok["accent"], tok["white"], 0.30), 15, 1.6)
    x = master_rect(rect).right() + 16
    p.drawPixmap(int(x), int(cy - ic.height() / 2.0), ic)

    # the Houdini swirl, as the scene's own mark
    sw = zicon.houdini(paint.lift(tok["accent"], tok["white"], 0.22), 17)
    x = x + 15 + 10
    if sw is not None:
        p.drawPixmap(int(x), int(cy - sw.height() / 2.0), sw)
        x += sw.width() + 10
    else:
        x += 4

    nf = font_fn(13, QtGui.QFont.DemiBold, 0.3)
    _text(p, x, cy, hip["name"], nf,
          HIP_COLOR or paint.lift(tok["accent"], tok["white"], 0.62))
    x += QtGui.QFontMetrics(nf).horizontalAdvance(hip["name"]) + 12

    cf = font_fn(10, QtGui.QFont.Bold, 0.8)
    n = len(hip["passes"])
    on = sum(1 for r in hip["passes"] if r.get("on"))
    label = "%d of %d" % (on, n)
    cw = QtGui.QFontMetrics(cf).horizontalAdvance(label) + 20
    chip(p, tok, QRectF(x, cy - 9, cw, 18), label, True, cf, tint=HIP_COLOR)

    # --- the three per-hip controls, in their own columns -------------------
    # GUARDED, because `COLUMNS` is swappable. Local mode has no Priority,
    # Chunk or Pools, and an unguarded `cols["prio"]` turns a column-set swap
    # into a KeyError rather than into a different picture.
    if "prio" not in cols:
        return
    ff = font_fn(12, QtGui.QFont.DemiBold)
    px, pw, _ = cols["prio"]
    field(p, tok, QRectF(rect.left() + px + pw / 2 - 26, cy - 11, 52, 22),
          str(hip.get("priority", 50)), hip.get("priority_set", False), ff)
    cxx, cw2, _ = cols["chunk"]
    field(p, tok, QRectF(rect.left() + cxx + cw2 / 2 - 22, cy - 11, 44, 22),
          str(hip.get("chunk", 1)), hip.get("chunk_set", False), ff)

    # POOLS - a borderless trigger, exactly as the build has it. It is a control
    # with no box in ANY state (rest, hover, pressed, focus): a bordered widget
    # dropped into a coloured band renders its own lighter rectangle at the cell
    # edges and the band stops being one strip. See CLAUDE.md, the Pools note.
    ox, _ow, _ = cols["pools"]
    pools = hip.get("pools") or "None"
    pf = font_fn(11, QtGui.QFont.Medium, 0.2)
    lit = bool(hip.get("pools"))
    fg = (paint.lift(tok["accent"], tok["white"], 0.40) if lit
          else tok["text_dim"])
    px2 = rect.left() + ox + 8
    _text(p, px2, cy, pools, pf, fg)
    # THE DROPDOWN ARROW IS DRAWN, NOT TYPED. The first version appended a
    # literal U+25BE and it came back a TOFU BOX: Montserrat has no geometric-
    # shapes block, and an offscreen render shows a missing glyph as an empty
    # rectangle with no warning of any kind. Every other arrow on this screen is
    # already a vector for exactly this reason - this one now is too.
    caret = zicon.icon("chev_down", fg, 11, 1.4)
    p.drawPixmap(int(px2 + QtGui.QFontMetrics(pf).horizontalAdvance(pools) + 8),
                 int(cy - caret.height() / 2.0), caret)

def control_rect(rect, cols):
    """Where this row's on/off control sits. Public, because the glass toggles
    have to be drawn in a SECOND pass and the caller needs to know where."""
    from ui.shared import toggle3 as ztoggle
    cy = rect.center().y()
    if TOGGLE:
        tw = ztoggle.size(TOGGLE, ztoggle.ROW_TOGGLE_H)
        return QRectF(rect.left() + cols["tick"][0] + TICK_PAD_L,
                      cy - tw.height() / 2.0, tw.width(), tw.height())
    return QRectF(rect.left() + cols["tick"][0] + 24 - 9, cy - 9, 18, 18)

def row(p, tok, rect, cols, r, font_fn, stripe=False, controls_only=False):
    """One render pass.

    THE SCRIM IS THE POINT OF THIS FUNCTION. Everything else is text placement.

    `controls_only` draws NOTHING but the on/off control. It is how a glass
    toggle gets rendered: pass one draws the whole screen with `SHOW_CONTROL`
    off to make the backdrop, pass two comes back through with this on. Drawing
    the full row twice would lay its scrim down twice and darken every row.
    """
    if controls_only:
        v = r.get("v", 1.0 if r.get("on") else 0.0) if TOGGLE \
            else (1.0 if r.get("on") else 0.0)
        cr = control_rect(rect, cols)
        if TOGGLE:
            from ui.shared import toggle3 as ztoggle
            ztoggle.draw(p, tok, cr, TOGGLE, v)
        else:
            tickbox(p, tok, cr.center().x(), cr.center().y(), v > 0.5)
        return

    # THE ROW LAYS ITS OWN GROUND. Without it a 12 px path sits directly on the
    # aurora and its contrast changes as it crosses the card - readable on the
    # left, gone in the middle. With it, the light is still visible in the gaps
    # and round the edges, and every path on the screen is read on the same
    # ground it started on.
    scrim = QtGui.QColor(tok["bg"])
    scrim.setAlpha(150 if not stripe else 172)
    p.fillPath(_rounded(rect, 7.0), scrim)

    # THE WHOLE ROW SHARES THE TOGGLE'S VALUE, not just the toggle.
    #
    # `v` is 0..1, so the left edge bar, the warm wash and the pass name's
    # brightness all come up WITH the switch instead of snapping at the end of
    # its travel. Without this the toggle slides for a third of a second and
    # then the row it belongs to changes state in a single frame, which reads
    # as two unrelated events. With the checkbox there is nothing to animate,
    # so it stays a straight 0 or 1.
    v = r.get("v", 1.0 if r.get("on") else 0.0) if TOGGLE \
        else (1.0 if r.get("on") else 0.0)

    if v > 0.01:
        # A SELECTED ROW GETS A LIT LEFT EDGE AND A BREATH OF WARMTH, not a
        # filled highlight bar. Forty filled rows is a wall; forty lit edges is
        # a list with a column of light down one side, and the count at the top
        # is what says how many.
        p.save()
        p.setClipPath(_rounded(rect, 7.0))
        g = QtGui.QLinearGradient(rect.topLeft(), QPointF(rect.left() + 260,
                                                          rect.top()))
        warm = QtGui.QColor(tok["accent"])
        warm.setAlpha(int(30 * v))
        g.setColorAt(0.0, warm)
        g.setColorAt(1.0, QtGui.QColor(0, 0, 0, 0))
        p.fillRect(rect, QtGui.QBrush(g))
        bar = QtGui.QColor(tok["accent"])
        bar.setAlphaF(v)
        p.fillRect(QRectF(rect.left(), rect.top(), 2.5, rect.height()), bar)
        p.restore()

    cy = rect.center().y()
    x0 = rect.left()

    if not SHOW_CONTROL:
        pass
    elif TOGGLE:
        # `v` IS THE STATE, AND ALSO THE ANIMATION. A still row passes 0 or 1;
        # the motion harness passes an eased fraction. One code path, so the
        # picture he approves is the last frame of the animation by
        # construction - the `zdrop` rule, applied again.
        from ui.shared import toggle3 as ztoggle
        tw = ztoggle.size(TOGGLE, ztoggle.ROW_TOGGLE_H)
        ztoggle.draw(p, tok, QRectF(x0 + cols["tick"][0] + TICK_PAD_L,
                                    cy - tw.height() / 2.0,
                                    tw.width(), tw.height()), TOGGLE, v)
    else:
        tickbox(p, tok, x0 + cols["tick"][0] + 24, cy, bool(r.get("on")))

    nx, nw, _ = cols["name"]
    nf = font_fn(13, QtGui.QFont.Bold, 0.2)
    _text(p, x0 + nx, cy,
          _elide(QtGui.QFontMetrics(nf), r["name"], nw - 16), nf,
          paint.mix(tok["text_dim"], tok["text"], v))

    # THE OUTPUT PATH IS WHITE. Harshal, 2026-08-29, pointing at the column:
    # *"make these fonts white color."*
    #
    # It has now been raised twice - `text_faint`, then a quarter-lift, now the
    # full paper white - and the reason is worth keeping: this is the line an
    # artist reads to check WHERE a farm job is about to write. The type
    # hierarchy said it was secondary because it is long and repetitive; the
    # job says it is the thing you must not get wrong. The job wins.
    # BOLD, AND 13 px. *"make it bold as well the whole row for all the files.
    # and also increase the font size by 5-10%."* 12 -> 13 is 8%, inside the
    # range he asked for; 14 would have started eliding the longer paths inside
    # the same column.
    ox, ow, _ = cols["out"]
    of = font_fn(13, QtGui.QFont.DemiBold)
    _text(p, x0 + ox, cy, _elide(QtGui.QFontMetrics(of), r["out"], ow - 24),
          of, tok["text"])

    rx, rw, _ = cols["range"]
    rf = font_fn(12, QtGui.QFont.Bold, 0.2)
    mode = r.get("mode", "FFR")
    label = "%s  [%s]" % (r["range"], mode)
    cwid = QtGui.QFontMetrics(rf).horizontalAdvance(label) + 22
    chip(p, tok, QRectF(x0 + rx + rw / 2 - cwid / 2, cy - 10, cwid, 20),
         label, mode != "FFR", rf)

    sx, sw, _ = cols["res"]
    ff = font_fn(12, QtGui.QFont.DemiBold)
    lit = bool(r.get("res_set"))
    cx = x0 + sx + sw / 2
    field(p, tok, QRectF(cx - 62, cy - 11, 54, 22), str(r["res"][0]), lit, ff)
    _text(p, cx - 6, cy, "x", font_fn(11, QtGui.QFont.Normal),
          tok["text_faint"], Qt.AlignCenter | Qt.AlignVCenter, width=12)
    field(p, tok, QRectF(cx + 8, cy - 11, 54, 22), str(r["res"][1]), lit, ff)

    # --- STATUS, local mode only --------------------------------------------
    # A CAPSULE, AND ONLY THE FINISHED ONE IS FILLED. Same rule the Analyze
    # screen's Queued Files table already ships on Harshal's call (*"make this
    # capsule orange and text will be pure white"*): a solid capsule is the
    # loudest thing in a column, so it is spent on the one row-state an artist
    # scans for. Everything else is a tint.
    if "status" in cols:
        st = r.get("status", "Waiting")
        stx, stw, _ = cols["status"]
        sf = font_fn(11, QtGui.QFont.Bold, 0.6)
        wid = QtGui.QFontMetrics(sf).horizontalAdvance(st) + 24
        srect = QRectF(x0 + stx + stw / 2 - wid / 2, cy - 10, wid, 20)
        spath = _rounded(srect, 10.0)
        if st == "Done":
            p.fillPath(spath, QtGui.QColor(tok["accent"]))
            ink = tok["text"]
        elif st == "Rendering":
            fill = QtGui.QColor(tok["accent"])
            fill.setAlpha(46)
            p.fillPath(spath, fill)
            e = QtGui.QColor(tok["accent"])
            e.setAlpha(120)
            p.strokePath(spath, QtGui.QPen(e, 1.0))
            ink = paint.lift(tok["accent"], tok["white"], 0.45)
        elif st == "Failed":
            fill = QtGui.QColor("#E5484D")
            fill.setAlpha(52)
            p.fillPath(spath, fill)
            e = QtGui.QColor("#E5484D")
            e.setAlpha(150)
            p.strokePath(spath, QtGui.QPen(e, 1.0))
            ink = "#FF9AA0"
        else:
            fill = QtGui.QColor(tok["line"])
            fill.setAlpha(150)
            p.fillPath(spath, fill)
            ink = tok["text_faint"]
        _text(p, srect.left(), cy, st, sf, ink,
              Qt.AlignCenter | Qt.AlignVCenter, width=srect.width())

def header(p, tok, rect, cols, font_fn):
    """The column-name strip.

    IT GETS ITS OWN DARK BAND, AND IT IS NOT OPTIONAL. Harshal, 2026-08-29,
    pointing at this row: *"these texts are not readable in terms of color
    because its fadind away with the gradient behind it and the are very small
    too."* He is right on both counts, and they were two separate mistakes:

      SIZE   10 px with 1.3 of letter-spacing. Small caps that wide are already
             hard, and these are the labels that tell an artist what each column
             IS. Now 12 px with the spacing pulled back to 1.0 - wider tracking
             on bigger type would have eaten the narrow columns.
      COLOUR `text_off` (#504F4E) is the dimmest token in the palette, and it
             was sitting directly on the brightest part of the card's aurora.
             Dim type on a gradient does not read as quiet, it reads as broken.
             Now `text_dim` lifted, on a band of its own.

    THE BAND IS THE REAL FIX. Brightening the type alone would have made it
    readable over the light part and glaring over the dark part; a strip of the
    window's own ground behind the labels means every column header is read on
    the same tone, wherever the aurora happens to be underneath it.
    """
    band_bg = QtGui.QColor(tok["bg"])
    band_bg.setAlpha(168)
    p.fillPath(_rounded(rect.adjusted(-8, -2, 8, 2), 7.0), band_bg)

    hf = font_fn(12, QtGui.QFont.DemiBold, 1.0)
    ink = HEADER_COLOR or paint.mix(tok["text_dim"], tok["text"], 0.25)
    cy = rect.center().y()
    for key, label, ic_name, _w, align in COLUMNS:
        if not label:
            continue
        x, w, _a = cols[key]
        ic = zicon.icon(ic_name, HEADER_COLOR or tok["text_faint"], 14,
                        1.6) if ic_name else None
        if align == Qt.AlignCenter:
            tw = QtGui.QFontMetrics(hf).horizontalAdvance(label)
            gx = rect.left() + x + w / 2 - (tw + 20) / 2
        else:
            gx = rect.left() + x
        if ic is not None:
            p.drawPixmap(int(gx), int(cy - ic.height() / 2.0), ic)
            gx += 20
        _text(p, gx, cy, label, hf, ink)

    line = QtGui.QColor(tok["line"])
    line.setAlpha(200)
    p.setPen(QtGui.QPen(line, 1.0))
    p.drawLine(QPointF(rect.left(), rect.bottom()),
               QPointF(rect.right(), rect.bottom()))

def height(model):
    """How tall the list wants to be. Used to decide whether it scrolls."""
    if FLAT:
        return ROW_H * sum(len(hip["passes"]) for hip in model)
    h = 0.0
    for hip in model:
        h += BAND_H
        if not hip.get("collapsed"):
            h += ROW_H * len(hip["passes"])
        h += GAP
    return max(0.0, h - GAP)

def draw(p, tok, rect, model, font_fn, style="R1_ledger", controls_only=False):
    """The whole list, inside `rect` (the card's content area).

    `rect` is CONTENT, not the card: the caller has already taken the inset off,
    so this function never has to know how the card is drawn.
    """
    cols = columns(rect.width())

    head = QRectF(rect.left(), rect.top(), rect.width(), HEAD_H)
    if not controls_only:
        header(p, tok, head, cols, font_fn)

    y = head.bottom() + 12
    p.save()
    p.setClipRect(QRectF(rect.left() - 6, y - 4, rect.width() + 12,
                         rect.bottom() - y + 4))

    if FLAT:
        # LOCAL MODE: every pass of every scene, in one continuous run. No
        # bands, no master toggles, no gaps between scenes - which is exactly
        # what the local table does today. The stripe still alternates, so a
        # long list is still readable across.
        i = 0
        for hip in model:
            for r in hip["passes"]:
                rr = QRectF(rect.left(), y + 1, rect.width(), ROW_H - 2)
                row(p, tok, rr, cols, r, font_fn, stripe=(i % 2 == 1),
                    controls_only=controls_only)
                y += ROW_H
                i += 1
        p.restore()
        return y

    for hip in model:
        b = QRectF(rect.left(), y, rect.width(), BAND_H)
        if controls_only:
            master(p, tok, b, hip)
        else:
            band(p, tok, b, cols, hip, font_fn)
        y += BAND_H
        if not hip.get("collapsed"):
            for i, r in enumerate(hip["passes"]):
                rr = QRectF(rect.left(), y + 1, rect.width(), ROW_H - 2)
                row(p, tok, rr, cols, r, font_fn, stripe=(i % 2 == 1),
                    controls_only=controls_only)
                y += ROW_H
        y += GAP
    p.restore()
    return y


def configure(**kw):
    """Set the module switches for the next draw, in one call.

    Use it immediately before `draw()`. Qt painting is synchronous, so nothing
    can render between this and the draw that follows it -- which is the whole
    reason a module global is acceptable here at all.

    Unknown names RAISE rather than being ignored: a silently dropped switch
    would show up as a screen that quietly ignores local mode, and that is far
    harder to find than an exception.
    """
    allowed = {"COLUMNS", "TOGGLE", "SHOW_CONTROL", "HEADER_COLOR", "HIP_COLOR",
               "FLAT"}
    bad = set(kw) - allowed
    if bad:
        raise KeyError("rows3.configure: unknown switch(es) %s" % sorted(bad))
    g = globals()
    for k, v in kw.items():
        g[k] = v
