"""Shared UI widgets and style tokens.

Extracted VERBATIM from batchRender_v22.0_Beta_Testing.py (single source of
truth). Contains DESIGN_TOKENS plus the shared custom delegates and widgets:
StatusColorDelegate, _PassesForegroundDelegate, GlassyProgressBar, DropArea,
TreeArrowDelegate. No sibling imports (pure widgets module).
"""

import time

from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QGridLayout,
    QSizePolicy, QGraphicsDropShadowEffect,
    QStyledItemDelegate, QStyleOptionViewItem, QStyle, QTableWidget,
)
from PySide6.QtCore import Signal, Qt, QSize, QTimer, QRect, QPoint, QRectF, QPointF, QBuffer, QByteArray
from PySide6.QtGui import (
    QFont, QFontMetrics, QColor, QPainter, QPen, QGuiApplication, QLinearGradient,
    QPalette, QBrush, QPolygon, QPainterPath, QPixmap, QImage, QIcon,
)
from ui.shared.themes import build_tokens, rgba
# 3.0 UI overhaul (DIVERGES FROM MONOLITH): the drop area is hand-painted from
# the 3.0 kit. Imported at module top -- the split-package rule is that every
# bare module-level name a module uses must be bound at the top of that module,
# or it surfaces as a NameError only when that exact path runs.
from ui.shared import controls3 as _c3
from ui.shared import icons3 as _icons3
from ui.shared import paint3 as _paint3
from ui.shared import theme3 as _theme3
# ONE NUMBER, NOT TWO. The cell padding lives in `widgets3.table3_qss`; the
# sizeHint below has to add the same amount or `resizeColumnToContents` sizes a
# column too narrow for what the stylesheet will actually draw. There is no
# import cycle -- widgets3 imports controls3/icons3/paint3/theme3 and never this
# module.
from ui.shared.widgets3 import TABLE_ITEM_PAD_X, status3
# The G4 "iOS liquid glass" pass toggle. Same reasoning as the four imports
# above: toggle3 pulls in icons3 + paint3 only, so there is no cycle back here.
from ui.shared import toggle3 as _toggle3


#: The size of the slot the passes-table stylesheet must reserve for the pass
#: toggle, in logical pixels.
#:
#: EXPORTED SO THERE IS ONE DEFINITION. `func/app_core.py` spells the
#: `QTableWidget::indicator` rule and this module blits the control into the
#: rect that rule produces; if the two numbers ever disagree the toggle sits
#: off-centre in its own cell, or the pass name starts on top of it. Same
#: reasoning as `TABLE_ITEM_PAD_X` above -- a measurement used in two files
#: belongs to neither of them.
PASS_TOGGLE_W, PASS_TOGGLE_H = _toggle3.row_toggle_size()

#: Room for the ON state's glow, either side of the pill.
#:
#: MEASURED, NOT CHOSEN. The control was rendered over its ground with 40 px to
#: spare and diffed against the bare ground: the lit state changes pixels up to
#: 3 px to its RIGHT, 1 px left, 1 px above and 6 px BELOW. So the vertical
#: spill is already covered -- a 34 px row leaves 7 px above and below a 20 px
#: control -- but horizontally the slot was exactly the pill's own width, which
#: sliced the glow off with a straight vertical edge. 4 px clears the measured 3
#: with a pixel to spare. The asymmetry is not a bug: the knob sits RIGHT when
#: the pass is on, so that is where its light goes.
PASS_TOGGLE_GLOW = 4

#: What the stylesheet must reserve: the control, plus its glow either side.
PASS_TOGGLE_SLOT_W = PASS_TOGGLE_W + PASS_TOGGLE_GLOW * 2


def _check_state_is(value, want=2):
    """True when a CheckStateRole payload means `want` (2 = Checked).

    Qt hands this back as an int from some paths and as a `Qt.CheckState` from
    others, and `int()` on a PySide6 enum is not something to rely on. Returns
    False for None, which is also how "this cell has no checkbox" is spelled.
    """
    if value is None:
        return False
    try:
        return int(getattr(value, "value", value)) == want
    except (TypeError, ValueError):
        return False


class DenoiseToggle(QWidget):
    """The per-pass Denoise control -- the T4 "SPLIT BLOCK" toggle (Harshal's
    pick, 2026-09-03): a dark rounded track with a small square block that slides
    and carries a tick.

    ON  -> block sits RIGHT, accent-orange, white tick. Meaning: render the ZRS
           /out denoise chain (denoise happens).
    OFF -> block sits LEFT, muted grey, white cross. Meaning: render the /stage
           ROP directly (no denoise).

    It is a CELL WIDGET, not a delegate -- like the per-hip Pools button. That
    keeps it off the pass-enable toggle's CheckStateRole (column 1) and out of
    the column-index coupling the delegate would need. Transparent background, so
    the passes-table aurora ground shows behind it. Emits `toggled(bool)`.
    """

    toggled = Signal(bool)

    W, H = 56, 26

    def __init__(self, on=True, parent=None):
        super().__init__(parent)
        self._on = bool(on)
        self.setFixedSize(self.W, self.H)
        self.setCursor(Qt.PointingHandCursor)
        self._sync_tip()

    def _sync_tip(self):
        self.setToolTip(
            "Denoise: %s\nON  = render from /out (ZRS denoise chain runs)\n"
            "OFF = render from /stage (no denoise)"
            % ("ON" if self._on else "OFF"))

    def isOn(self):
        return self._on

    def setOn(self, on):
        on = bool(on)
        if on != self._on:
            self._on = on
            self._sync_tip()
            self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._on = not self._on
            self._sync_tip()
            self.update()
            self.toggled.emit(self._on)
            event.accept()
        else:
            super().mousePressEvent(event)

    @staticmethod
    def _off_track_color(tok):
        """The OFF-state track fill: the dark track lifted a touch toward the
        theme blue so its capsule shape is visible against the near-black ground.
        A small factor on purpose -- 'very subtle' (Harshal). Returns a QColor."""
        t = QColor(tok["track"])
        b = QColor(tok["blue"])
        f = 0.16
        return QColor(
            round(t.red()   + (b.red()   - t.red())   * f),
            round(t.green() + (b.green() - t.green()) * f),
            round(t.blue()  + (b.blue()  - t.blue())  * f))

    def paintEvent(self, event):
        tok = _theme3.TOKENS
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        track = QRectF(3, 3, w - 6, h - 6)
        rad = track.height() / 2.0
        p.setPen(Qt.NoPen)
        if self._on:
            p.setBrush(QColor(tok["track"]))
        else:
            # OFF: give the track a very subtle theme-blue tint so the capsule
            # SHAPE reads against the near-black tool ground (Harshal 2026-09-09:
            # the plain #181B21 track "completely blends with the tool's
            # background"). ON keeps the plain dark track -- its orange block and
            # ring already make the shape obvious.
            p.setBrush(self._off_track_color(tok))
        p.drawRoundedRect(track, rad, rad)
        if self._on:
            pen = QPen(QColor(tok["accent"])); pen.setWidthF(1.4)
            p.setPen(pen); p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(track, rad, rad)
        else:
            # a faint blue hairline (mirrors the ON accent ring) to lift the
            # capsule outline out of the background.
            _rim = QColor(tok["blue"]); _rim.setAlpha(105)
            pen = QPen(_rim); pen.setWidthF(1.1)
            p.setPen(pen); p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(track, rad, rad)
        bsz = h - 8
        by = (h - bsz) / 2.0
        if self._on:
            bx = track.right() - bsz - 3
            bcol = QColor(tok["accent"])
        else:
            bx = track.left() + 3
            bcol = QColor("#6E6A66")
        block = QRectF(bx, by, bsz, bsz)
        p.setPen(Qt.NoPen); p.setBrush(bcol)
        p.drawRoundedRect(block, 5, 5)
        pen = QPen(QColor("#FFFFFF")); pen.setWidthF(2.0)
        pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        c = block.center()
        if self._on:
            path = QPainterPath()
            path.moveTo(c.x() - 5, c.y() + 0)
            path.lineTo(c.x() - 1, c.y() + 4)
            path.lineTo(c.x() + 6, c.y() - 5)
            p.drawPath(path)
        else:
            p.drawLine(QPointF(c.x() - 4, c.y() - 4), QPointF(c.x() + 4, c.y() + 4))
            p.drawLine(QPointF(c.x() + 4, c.y() - 4), QPointF(c.x() - 4, c.y() + 4))
        p.end()


# Active theme -- 4 primitive role colors. Swap these 4 hexes (or paste a
# winning theme's primitives) to re-skin the WHOLE app; build_tokens() derives
# all 40 DESIGN_TOKENS keys. Correct role mapping:
#   bg         = global background      (Charcoal)
#   text       = foreground text        (Soft White)
#   selected   = active/selected state  (Aqua: selected tab/row/toggle)
#   unselected = inactive/non-selected  (Ocean Blue: unselected tab/row/toggle)
DESIGN_TOKENS = build_tokens(
    bg="#1F1E19",          # Charcoal
    text="#FAFAFA",        # Soft White
    selected="#68CFEB",    # Aqua
    unselected="#1F4B5D",  # Ocean Blue
)

# Removed CustomCheckBox - using standard QCheckBox with stylesheet instead

class StatusColorDelegate(QStyledItemDelegate):
    """Renders queue-table Analysis Status cells as colored pill badges.

    3.0 PALETTE, and the colour choices are meaning and not decoration:
    ORANGE = RUNNING (the accent means "live"), GREEN = DONE, RED = FAILED,
    GREY = NOT STARTED. The 2.0 version painted Done in the accent, which on
    this palette would make a finished row shout louder than a running one.
    DIVERGES FROM MONOLITH (3.0 UI overhaul).
    """
    _STATUS_STYLE = {
        "Waiting":   (_theme3.TOKENS["text_faint"], "rgba(120,118,116,0.14)"),
        "Analyzing": (_theme3.TOKENS["accent"],     "rgba(251,86,7,0.20)"),
        # DONE IS A SOLID ORANGE CAPSULE WITH PURE WHITE TYPE. Harshal,
        # 2026-08-30: *"make this capsule orange and text will be pure white."*
        # It also gives the column a real hierarchy: the FINISHED row is the
        # only filled capsule, running is an orange outline-weight tint, and
        # waiting/failed stay quiet.
        "Done":      ("#FFFFFF",                    _theme3.TOKENS["accent"]),
        "Failed":    ("#FF4D3D",                    "rgba(255,77,61,0.18)"),
    }

    def paint(self, painter, option, index):
        text = index.data(Qt.DisplayRole) or ""
        # Strip progress suffix ("Analyzing 75%" → key "Analyzing")
        status_key = text.split()[0] if text else ""
        fg_hex, bg_rgba = self._STATUS_STYLE.get(status_key, ("#c0c0cc", "rgba(100,100,110,0.12)"))

        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)

        # Pill background
        pill = opt.rect.adjusted(8, 5, -8, -5)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(bg_rgba))
        painter.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)

        # Text
        painter.setPen(QColor(fg_hex))
        font = painter.font()
        font.setBold(True)
        font.setPointSize(max(font.pointSize() - 1, 8))
        painter.setFont(font)
        painter.drawText(pill, Qt.AlignCenter, text)
        painter.restore()


class _PassesForegroundDelegate(QStyledItemDelegate):
    """Passes-table delegate that respects Qt::ForegroundRole even when the table stylesheet sets color:."""
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        fg = index.data(Qt.ForegroundRole)
        if fg is not None:
            color = fg.color() if isinstance(fg, QBrush) else (fg if isinstance(fg, QColor) else None)
            if color and color.isValid():
                option.palette.setColor(QPalette.ColorRole.Text, color)
                option.palette.setColor(QPalette.ColorRole.HighlightedText, color)


#: The 3.0 label colour -- the palette blue lifted toward the paper.
#:
#: The same 0.55 lift `widgets3.label_blue()` applies.
#:
#: THE OLD NOTE HERE WAS STALE (corrected 2026-09-02). It said importing this
#: from `ui.shared.widgets3` "is how an import cycle starts". There is no cycle:
#: this module ALREADY imports widgets3 (see TABLE_ITEM_PAD_X / status3 above),
#: and widgets3 imports only controls3, icons3, paint3 and theme3 -- nothing
#: from here. Left spelled out because it is one arithmetic call and changing it
#: buys nothing; the point is that the stated REASON was wrong, and a wrong
#: reason in a comment stops the next person importing something they may.
_LABEL_BLUE = _paint3.lift(_theme3.TOKENS["blue"], _theme3.TOKENS["text"], 0.55)

#: THE STATUS COLUMN'S STATE -> INK, resolved once at import (as _LABEL_BLUE is).
#: Sourced from `widgets3.status3()`, the ONE app-wide state->colour map, so a
#: failed pass in this table is the same red as a failed job in every other
#: window. Re-spelling these locally is precisely the drift status3 exists to
#: stop -- see its docstring, where the same five meanings had once been three
#: different reds.
_STATUS_INK = status3()


class PassStatusDelegate(_PassesForegroundDelegate):
    """Renders the Render Passes STATUS column as an Enabled/Disabled pill badge
    (aqua / muted, with a leading dot). ANY other text falls back to the parent
    delegate's ForegroundRole behavior -- so it is safe to install on a column
    whose meaning changes between modes (e.g. Output Path in Deadline mode)."""
    # Deadline hip-file group-header rows are a non-interactive grouping band:
    # they must NEVER paint a cross-column tint, neither the QSS `::item:hover`
    # tint (0.06 aqua) NOR the `::item:selected` tint (0.14 aqua, far more
    # visible) that otherwise bands across Hip File / Priority / Chunk when the
    # row is hovered, selected, or current. Both are stripped from option.state.
    _GROUP_BAND_STATES = (QStyle.StateFlag.State_MouseOver | QStyle.StateFlag.State_Selected)

    #: Finished pass toggles, shared by every instance. See `_toggle_pixmap`.
    _TOGGLE_CACHE = {}

    # Hip-header layout constants -- shared by _paint_group_header AND sizeHint so
    # the column is always sized to fit exactly what is drawn (else the name/[N]
    # count clips). CHEV_LEFT=0 keeps the arrow flush with 0 surrounding padding.
    CHEV_LEFT = 0    # arrow x-offset from the cell's left edge (no left padding)
    CHEV_GAP = 6     # gap between the arrow's glyph and the hip name
    CHEV_PX = 18     # chevron pixel size (bigger + visible)
    RIGHT_PAD = 10   # trailing margin after the [N] count

    # The NO POOL warning tag (Harshal's Q3 pick, 2026-09-01). A .hip with no
    # pool BLOCKS submission, and until now said nothing until Launch Render
    # refused -- i.e. after the artist had ticked everything. The flag comes
    # from the model (UserRole+6), stamped by `RenderApp._refresh_pool_warnings`
    # off the SAME condition the launch guard uses, so the two cannot disagree.
    TAG_TEXT = "NO POOL"
    TAG_GAP = 12     # gap between the [N] count and the tag
    TAG_PAD_X = 10   # horizontal padding inside the tag capsule
    TAG_H = 18
    TAG_INK = "#FF9AA0"
    TAG_EDGE = "#E5484D"

    # THE STATUS COLUMN'S WHOLE VOCABULARY (Local mode, column 4).
    #
    # "Enabled"/"Disabled" mirror the pass checkbox. The rest are LIVE RENDER
    # states, written by `RenderApp._set_local_pass_status` as the local render
    # queue advances.
    #
    # WHY THIS MAP HAD TO EXIST AT ALL: before it, the gate here was a literal
    # `text not in ("Enabled", "Disabled")`, and EVERYTHING else fell through to
    # the parent delegate as plain text. So the first "Rendering" written into
    # this column would have appeared as bare grey type in a column of capsules
    # -- not a crash, not a test failure, just quietly wrong. A two-value literal
    # is fine until the column gains a third value; then it fails silently.
    #
    # Keys are lower-case; the value is the state name in `status3()`.
    _STATUS_STATES = {
        "enabled":   "running",     # ticked -> the accent, same ink as a live pass
        "disabled":  "waiting",     # unticked -> quiet grey
        "waiting":   "waiting",     # queued for this render, not started
        "rendering": "rendering",
        "done":      "done",
        "failed":    "failed",
        "cancelled": "cancelled",
    }

    #: States drawn at the quieter capsule alpha (nothing is happening to them).
    _STATUS_QUIET = ("disabled", "waiting")

    @classmethod
    def _status_key(cls, text):
        """The STATUS state this cell holds, or None if it is not a STATUS cell.

        MATCHES ON THE FIRST WORD ON PURPOSE. A later "Rendering 42%" must keep
        its capsule rather than silently reverting to plain text -- which is the
        exact failure the literal tuple this replaced would have had.
        """
        if not text:
            return None
        head = text.split()[0].lower()
        return head if head in cls._STATUS_STATES else None

    def initStyleOption(self, option, index):
        # CANONICAL suppression point: QStyledItemDelegate.paint() copies the
        # incoming option and re-runs initStyleOption() on the copy before
        # handing it to QStyle.drawControl, and the QSS hover/selected pseudo-
        # classes (per-table rule + global build_qss rule) are resolved from
        # option.state at THAT moment -- so the strip must happen HERE.
        super().initStyleOption(option, index)
        if index.data(Qt.UserRole + 2) == "GROUP_HEADER":
            option.state = option.state & ~self._GROUP_BAND_STATES

    def paint(self, painter, option, index):
        if index.data(Qt.UserRole + 2) == "GROUP_HEADER":
            # Strip the per-cell hover/selected pseudo-states (belt-and-suspenders
            # with initStyleOption). That alone is NOT enough for selection: the
            # view paints the row-selection band via PE_PanelItemViewRow (driven
            # by the selection model, BEFORE the delegate runs), which no option-
            # state strip can reach. So we overpaint the cell with its own
            # BackgroundRole brush, covering any row-level hover/selection band so
            # the hip-file grouping row never shows a tint across its columns.
            option.state = option.state & ~self._GROUP_BAND_STATES
            bg = index.data(Qt.BackgroundRole)
            if bg is not None:
                painter.fillRect(option.rect, bg)
            if index.column() == 0:
                # Hip-file parent cell: paint a bigger AQUA fold chevron + the hip
                # name/count in neutral white. Hand-drawn so ONLY the chevron is
                # aqua and it can be sized independently of the label text.
                self._paint_group_header(painter, option, index)
                return
        text = (index.data(Qt.DisplayRole) or "").strip()
        state = self._status_key(text)
        if state is None:
            # THE PASS ON/OFF CONTROL. A cell that carries a CheckStateRole is
            # the pass-enable cell -- keyed off the ROLE and not off a column
            # number ON PURPOSE, because the two modes put it in two different
            # places: Deadline has Hip File at column 0 and the pass name at 1,
            # Local is a flat list with the pass name at 0. A hardcoded column
            # would have drawn the toggle onto the wrong cell in one of them.
            if index.data(Qt.CheckStateRole) is not None:
                self._paint_pass_toggle(painter, option, index)
                return
            super().paint(painter, option, index)
            return
        # STATE, NOT LABEL -- the accent for anything live or ticked, green for
        # done, one red for failed/cancelled, quiet grey for anything idle.
        fg = QColor(_STATUS_INK[self._STATUS_STATES[state]])
        bg = QColor(fg); bg.setAlpha(26 if state in self._STATUS_QUIET else 40)

        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        pill = option.rect.adjusted(12, 9, -12, -9)
        painter.setPen(Qt.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(pill, pill.height() / 2.0, pill.height() / 2.0)
        dot = 7
        cy = pill.center().y()
        painter.setBrush(fg)
        painter.drawEllipse(QRect(pill.left() + 12, int(cy - dot / 2), dot, dot))
        painter.setPen(fg)
        f = painter.font(); f.setBold(True)
        f.setPointSize(max(f.pointSize() - 1, 8))
        painter.setFont(f)
        painter.drawText(pill.adjusted(12 + dot + 7, 0, -6, 0),
                         Qt.AlignVCenter | Qt.AlignLeft, text)
        painter.restore()

    def _paint_pass_toggle(self, painter, option, index):
        """A pass row, with the G4 glass toggle standing in for the checkbox.

        WHAT THIS DELIBERATELY DOES NOT DO IS TAKE THE CONTROL OVER. The style
        still lays the cell out and still draws the check indicator -- the
        stylesheet has simply made that indicator a transparent 44x20 slot
        (`func/app_core.py`, the passes-table QSS). So the text position, the
        column width, the click target and `QStyledItemDelegate.editorEvent`'s
        toggling of `CheckStateRole` are all EXACTLY what they were before the
        glass arrived, and the submit path -- which reads checkState from the
        MODEL, for collapsed rows too -- cannot have moved. Re-implementing the
        text, the eliding and the hit-testing to gain a prettier switch would
        have put the live Deadline submission behind a repaint.

        THE GROUND IS THE STYLE'S OWN PIXELS, NOT A GUESS AT THEM. Glass needs
        an opaque surface to stand on. The first version rebuilt that surface by
        hand -- the card tone plus the selection wash at 26/255 -- and on a
        SELECTED row it came out a visibly different brown, so the control wore
        its own rectangle. So the cell background is now painted a second time
        into a small image by the SAME `drawControl` call, and those pixels are
        the backdrop. Nothing has to be kept in step with the stylesheet, which
        is the only version of this that stays right after somebody edits
        `widgets3.table3_qss`.
        """
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)

        rect = style.subElementRect(
            QStyle.SubElement.SE_ItemViewItemCheckIndicator, opt, opt.widget)
        if rect.isEmpty():
            return

        dev = painter.device()
        try:
            dpr = float(dev.devicePixelRatioF()) or 1.0
        except Exception:
            dpr = 1.0
        pm = self._toggle_pixmap(
            opt, style, _check_state_is(index.data(Qt.CheckStateRole)), dpr)
        if pm is None:
            return
        painter.drawPixmap(
            QPointF(rect.center().x() + 0.5 - (pm.width() / dpr) / 2.0,
                    rect.center().y() + 0.5 - (pm.height() / dpr) / 2.0),
            pm)

    def _toggle_pixmap(self, opt, style, checked, dpr):
        """Just the toggle capsule on a TRANSPARENT ground, cached.

        NO BACKDROP BOX (Harshal, 2026-09-02: *"if we can remove this box totally
        and just keep only toggle capsule that would be much much better"*). The
        previous version blitted an OPAQUE slot-sized rectangle -- the cell
        background reproduced so the glass could refract it -- and on his display
        that rectangle stood proud of the row as a visible square box, top and
        bottom crossing the row lines.

        `toggle3.draw` renders a SELF-CONTAINED control: the pill is opaque and
        the knob refracts the pill's OWN track, not the row behind it, so it
        needs no external backdrop. Drawn onto a transparent pixmap, only the
        capsule's pixels are opaque -- there is no rectangle to see. A
        transparent pixmap also cannot overpaint the rows either side, so the old
        'must be exactly row height' rule (and the whole aurora-aware backdrop
        machinery) is gone with it.

        Cache key drops `ground` and `selected` -- the control no longer depends
        on either. On x hover x size x dpr is at most a handful of pictures.
        """
        cell_h = int(opt.rect.height())
        slot_w = int(round(PASS_TOGGLE_SLOT_W))
        h = float(PASS_TOGGLE_H)
        if cell_h < 2 or slot_w < 2:
            return None
        hover = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        key = (bool(checked), hover, slot_w, cell_h, round(float(dpr), 3))
        hit = self._TOGGLE_CACHE.get(key)
        if hit is not None:
            return hit

        # DEVICE resolution: the rim is a hairline; a 1x pixmap stretched onto a
        # 150% display smears it.
        pw, ph = int(round(slot_w * dpr)), int(round(cell_h * dpr))
        img = QImage(pw, ph, QImage.Format.Format_ARGB32)
        img.fill(QColor(0, 0, 0, 0))          # TRANSPARENT -> no box
        tw = h * dpr
        aspect = _toggle3.ASPECT[_toggle3.STYLE]
        pen = QPainter(img)
        pen.setRenderHint(QPainter.Antialiasing, True)
        try:
            _toggle3.draw(
                pen, _theme3.TOKENS,
                QRectF((pw - tw * aspect) / 2.0, (ph - tw) / 2.0,
                       tw * aspect, tw),
                v=1.0 if checked else 0.0, hover=hover)
        finally:
            pen.end()
        pm = QPixmap.fromImage(img)
        pm.setDevicePixelRatio(dpr)
        self._TOGGLE_CACHE[key] = pm
        return pm

    def _pool_tag_font(self, base):
        f = QFont(base)
        f.setPixelSize(10)
        f.setBold(True)
        return f

    def _pool_tag_width(self, base):
        """The tag's full painted width.

        ONE definition, called by BOTH the paint and the sizeHint. A band that
        paints a tag the hint does not know about is the `char...auty` bug
        again, one column over -- and this one would clip the very warning it
        exists to show.
        """
        return (QFontMetrics(self._pool_tag_font(base))
                .horizontalAdvance(self.TAG_TEXT) + self.TAG_PAD_X * 2)

    def _paint_pool_tag(self, painter, base, x, cy):
        """A small red capsule reading NO POOL, left-aligned at `x`."""
        w = self._pool_tag_width(base)
        r = QRectF(x, cy - self.TAG_H / 2.0, w, self.TAG_H)
        fill = QColor(self.TAG_EDGE)
        fill.setAlpha(46)
        painter.setPen(Qt.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(r, self.TAG_H / 2.0, self.TAG_H / 2.0)
        edge = QColor(self.TAG_EDGE)
        edge.setAlpha(150)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(edge, 1.0))
        painter.drawRoundedRect(r, self.TAG_H / 2.0, self.TAG_H / 2.0)
        painter.setPen(QColor(self.TAG_INK))
        painter.setFont(self._pool_tag_font(base))
        painter.drawText(r, Qt.AlignCenter, self.TAG_TEXT)

    def _group_header_fonts(self, option, index):
        """The (label_font, chevron_font) used to paint+measure a hip-header cell."""
        base = index.data(Qt.FontRole)
        if not isinstance(base, QFont):
            base = QFont(option.font)
        chev_font = QFont(base); chev_font.setPixelSize(self.CHEV_PX); chev_font.setBold(True)
        return base, chev_font

    def _paint_group_header(self, painter, option, index):
        """Hip-file parent cell: a DRAWN orange fold triangle flush at the left
        edge, then the scene name and its [N] count in LABEL BLUE.

        THE ARROW IS DRAWN, NOT TYPED, and that is a bug fix rather than a
        restyle. It used to be a literal solid-triangle character in the ITEM'S
        OWN FONT, which `_populate_deadline_table` sets to Montserrat -- and
        Montserrat has no geometric-shapes block. A missing glyph renders as a
        TOFU BOX while raising nothing and logging nothing; whether an artist saw
        an arrow or an empty rectangle depended entirely on which font Qt happened
        to substitute. It is the same trap that ate the pools dropdown's caret and
        the drop area's clear cross.

        Drawing it as geometry also makes it exactly as wide as we ask, which is
        why `sizeHint` below no longer measures a glyph that may not exist. That
        measurement is load-bearing: a custom-painted left indent with a
        mismatched sizeHint lets `resizeColumnToContents(0)` undersize column 0
        and clip the trailing [N].

        BLUE NAMES, ORANGE STATES -- Harshal's Screen 2 rule. The scene name is
        what the row is CALLED, so it is blue; the arrow reports whether the
        group is open, which is a state, so it is orange.
        """
        rect = option.rect
        collapsed = bool(index.data(Qt.UserRole + 5))
        base, _chev_font = self._group_header_fonts(option, index)
        ic = _icons3.icon("chev_right" if collapsed else "chev_down",
                          _theme3.TOKENS["accent"], self.CHEV_PX,
                          self.CHEV_PX * 0.10)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.drawPixmap(int(rect.left() + self.CHEV_LEFT),
                           int(rect.center().y() - self.CHEV_PX / 2.0), ic)
        painter.setFont(base)
        painter.setPen(QColor(_LABEL_BLUE))
        label = (index.data(Qt.DisplayRole) or "").strip()
        text_x = self.CHEV_LEFT + self.CHEV_PX + self.CHEV_GAP
        painter.drawText(rect.adjusted(text_x, 0, -self.RIGHT_PAD, 0),
                         Qt.AlignVCenter | Qt.AlignLeft, label)
        if index.data(Qt.UserRole + 6):
            label_w = QFontMetrics(base).horizontalAdvance(label)
            self._paint_pool_tag(
                painter, base,
                rect.left() + text_x + label_w + self.TAG_GAP,
                rect.center().y())
        painter.restore()

    def sizeHint(self, option, index):
        # For hip-header col-0 cells the cell is custom-painted (arrow + label), so
        # the inherited sizeHint (text width only) is BLIND to the arrow gutter and
        # the column ends up too narrow -> the trailing "[N]" clips. Report the true
        # painted width here so resizeColumnToContents(0) sizes col 0 correctly.
        if index.column() == 0 and index.data(Qt.UserRole + 2) == "GROUP_HEADER":
            base, _chev_font = self._group_header_fonts(option, index)
            # The arrow is a DRAWN pixmap of exactly CHEV_PX, so its width is a
            # number we chose rather than one we have to measure -- and it can no
            # longer disagree with the paint above because of a font
            # substitution.
            chev_w = self.CHEV_PX
            label = index.data(Qt.DisplayRole) or ""
            label_w = QFontMetrics(base).horizontalAdvance(label)
            w = self.CHEV_LEFT + chev_w + self.CHEV_GAP + label_w + self.RIGHT_PAD
            if index.data(Qt.UserRole + 6):
                # The NO POOL tag is painted, so the hint has to carry it too --
                # otherwise the column clips the warning itself.
                w += self.TAG_GAP + self._pool_tag_width(base)
            h = option.rect.height() or 34
            return QSize(int(w), int(h))
        # EVERY OTHER CELL: the inherited hint measures the TEXT and knows
        # nothing about the padding the stylesheet adds around it, so
        # `resizeColumnToContents` came up 28 px short and Qt elided a pass name
        # that would have fitted. `char_beauty` (75 px) elided while the LONGER
        # `char_utility` (67 px) did not -- narrow letters, not a long word,
        # which is exactly why this had to be measured rather than eyeballed.
        hint = super().sizeHint(option, index)
        extra = TABLE_ITEM_PAD_X * 2
        if index.data(Qt.CheckStateRole) is not None:
            # AND THE INDICATOR SLOT, for the same reason one line up. The
            # inherited hint measures the style's DEFAULT check indicator, not
            # the one the stylesheet actually reserves -- and this table's is
            # 44 px wide because it holds the glass toggle. Without this the
            # column comes up short and Qt elides the pass name, which is how
            # `char...auty` came back a SECOND time, on the very next change to
            # touch this column.
            extra += int(round(PASS_TOGGLE_SLOT_W))
        return QSize(hint.width() + extra, hint.height())


#: How much faster than the base drift the animated gradients run. Harshal
#: picked 3x on 2026-09-10. Shared by the Analyze drop box (DropArea) and the
#: Render Passes ground (PassesTable) so BOTH tabs animate at one speed.
DRIFT_SPEED = 3.0


class PassesTable(QTableWidget):
    """The Render Passes table, standing on the approved Screen 2 CARD.

    ROWS3 PAINTS THE GROUND; QT STILL PAINTS EVERYTHING ELSE. This is the last
    piece of the 3.0 look to land, and it is deliberately the GROUND only.
    `design/rows3` is a complete painted list -- it draws the text, the chips,
    the editable fields and the toggle itself -- but this table's cells hold
    REAL widgets (the per-hip Pools button, the resolution QLineEdits, the
    editable Priority / Chunk items) and a right-click frame-range menu, and it
    is the live Deadline submit path. Repainting all of that would mean
    re-implementing a caret, a selection, a clipboard and an IME, which is
    exactly what the popups round decided not to do
    (`[[project_glass3_popups]]`: paint what has light outside its own rect,
    keep a real field for what does not).

    What the design actually adds over a flat table is the CARD's aurora and
    the way each row lays its own ground on it -- and that is what this paints,
    underneath cells Qt goes on drawing normally. Both halves are needed and
    the reason is in `s2_passes.MESH_GAIN`: scrim alone leaves the glow between
    the rows brighter than the rows, and a dimmer aurora alone gives a flat
    card that reads as a different application.

    THE CARD IS CACHED BY SIZE, THE SCRIMS ARE NOT. `mesh` + `wash` + `glass` +
    `bevel` over the whole viewport is far too expensive to repeat on every
    repaint of a scrolling table -- the same lesson the splash paid for -- but
    it only ever changes when the viewport resizes. The per-row scrims are
    rounded-rect fills, cheap enough to draw live, and they MUST be live
    because they move with the scroll while the card does not.
    """

    #: Matches `design/s2_passes.MESH_GAIN`. See that constant for why 0.82 and
    #: not 1.0 or 0.66 -- it was picked by looking, twice.
    MESH_GAIN = 0.82

    #: How much of the design's CARD WASH this table takes.
    #:
    #: THE DESIGN'S NUMBERS DO NOT TRANSPLANT UNCHANGED, and that is a fact
    #: about the two layouts rather than about the numbers. `s2_passes` insets
    #: a 38 px-row list inside a large card with real spacing, so the wash
    #: reads as a lit ROOM behind the list. Qt's table is dense, flush and
    #: edge-to-edge: at full strength the light has only a 1 px gap to show
    #: through, so instead of a room it draws a hard orange RIM around every
    #: row. Looked at, twice, before touching this.
    #:
    #: 0 turns the ground off entirely and the table is exactly what shipped
    #: before P4 -- which is why this is a knob and not a rewrite.
    WASH_GAIN = 0.55

    #: Set False to paint no ground at all (the pre-P4 flat table).
    GROUND = True

    #: The ground a row lays down for itself.
    #:
    #: `rows3` uses 150 over a card whose rows are INSET and separated by real
    #: gaps -- the light shows BETWEEN the slabs, and the rows themselves stay
    #: dark. Dropped straight onto this table, where Qt's rows are flush and
    #: run edge to edge, 150 has nowhere to leak except THROUGH the rows: the
    #: whole panel came up pale and `char_utility` in its dimmed state stopped
    #: being readable. Looked at, not calculated.
    #:
    #: So the rows get their gap back (`SCRIM_INSET_*`) and a heavier scrim.
    #: The light lives in the gaps, the bands and the empty space below the
    #: last row -- which is where the approved design puts it.
    SCRIM_ALPHA = 196
    SCRIM_RADIUS = 6.0
    SCRIM_INSET_X = 5.0
    SCRIM_INSET_Y = 1.0

    #: THE ANIMATED ANALYZE GRADIENT, ON THIS TABLE TOO (Harshal 2026-09-10:
    #: "match this gradient with the main analyze section... replicate the same
    #: here in renderpass section too"). The ground now paints the SAME G02 veil
    #: gradient the Analyze drop box uses (controls3.drop_card scope="box"),
    #: drifting at the shared DRIFT_SPEED so the two tabs move as one -- at 0.6
    #: strength (his pick) so the rows stay readable over it.
    DRIFT_STRENGTH = 0.6
    DRIFT_FPS = 15
    ANIMATE_DRIFT = True

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._card_img = None
        self._card_key = None
        self._drift_start = None
        self._drift_val = 0.0
        self._drift_timer = QTimer(self)
        self._drift_timer.setInterval(int(round(1000.0 / self.DRIFT_FPS)))
        self._drift_timer.timeout.connect(self._drift_tick)

    # -- the gradient drift (matches the Analyze drop box) --------------------
    def showEvent(self, event):
        super().showEvent(event)
        if self.ANIMATE_DRIFT and self.GROUND:
            if self._drift_start is None:
                self._drift_start = time.monotonic()
            if not self._drift_timer.isActive():
                self._drift_timer.start()

    def hideEvent(self, event):
        # Freeze while the tab is not visible -- a moving gradient nobody is
        # looking at is wasted CPU. The clock is kept, so the phase is continuous
        # on the next show (same contract as DropArea).
        try:
            self._drift_timer.stop()
        except Exception:
            pass
        super().hideEvent(event)

    def _drift_tick(self):
        if self._drift_start is None:
            return
        self._drift_val = (time.monotonic() - self._drift_start) * DRIFT_SPEED
        self.viewport().update()

    # -- the card ------------------------------------------------------------
    def _card(self, drift):
        """The lit card -- the animated Analyze G02 gradient at DRIFT_STRENGTH.

        SAME RECIPE AS controls3.drop_card(scope="box"): a blue veil + an orange
        veil + a centre VELVET bloom over near-black, on the same drift paths, so
        this ground and the Analyze drop box read as one animated surface.

        CACHED BY (size, drift): a scroll / hover / selection repaint reuses the
        image; only the drift timer (DRIFT_FPS) changes `drift` and forces a
        rebuild. Rendered at HALF RESOLUTION and scaled up on blit -- the gradient
        is three soft blobs, so nothing is lost and the per-frame cost is a
        quarter, which is what keeps a 4K-wide table cheap to animate.

        `drift` 0.0 (the resting value before the timer runs, and what an
        offscreen grab sees) gives the exact still gradient -- every sine term is
        0 at t=0, so the animation eases OUT of the still.
        """
        vp = self.viewport().size()
        if vp.width() < 2 or vp.height() < 2 or not self.GROUND:
            return None
        key = (vp.width(), vp.height(), round(float(drift), 3),
               self.DRIFT_STRENGTH, self.GROUND)
        if self._card_key == key and self._card_img is not None:
            return self._card_img
        import math
        tok = _theme3.TOKENS
        hw, hh = max(1, vp.width() // 2), max(1, vp.height() // 2)
        img = QImage(hw, hh, QImage.Format.Format_ARGB32)
        img.fill(QColor(tok["bg"]))
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        try:
            rect = QRectF(0, 0, hw, hh)
            w, h = rect.width(), rect.height()
            big = max(w, h)
            g = self.DRIFT_STRENGTH
            t = float(drift)
            tau = math.tau
            bx = 0.62 + 0.12 * math.sin(t * (tau / 29.0))
            by = 0.42 + 0.09 * math.sin(t * (tau / 19.0))
            ox = 0.16 + 0.12 * math.sin(t * (tau / 23.0))
            oy = 0.30 + 0.09 * math.sin(t * (tau / 31.0))
            lx = 0.50 + 0.05 * math.sin(t * (tau / 37.0))
            ly = 0.44 + 0.04 * math.sin(t * (tau / 17.0))
            _paint3.veil(p, rect, rect.left() + w * bx, rect.top() + h * by,
                         big * 1.15, tok["blue"], 0.30 * g)
            _paint3.veil(p, rect, rect.left() + w * ox, rect.top() + h * oy,
                         big * 0.62, tok["accent"], 0.24 * g)
            _paint3.bloom(p, QPointF(rect.left() + w * lx, rect.top() + h * ly),
                          big * 0.42, tok["accent"], 0.055 * g, bounds=rect,
                          falloff=_paint3.VELVET)
            p.fillRect(rect, _paint3.glass(rect, tok["sheen_top"],
                                           tok["sheen_bottom"]))
        finally:
            p.end()
        self._card_img = img
        self._card_key = key
        return img

    def ground_color_at(self, x, y, scrimmed=True):
        """What the row ground ACTUALLY is at this point, as an opaque colour.

        The glass toggle needs an opaque surface to stand on and cannot sample
        the widget it is being painted into. Before this table had an aurora it
        could assume the flat card tone; now the ground varies across the
        panel, so it has to ask. Sampling ONE point is enough: the aurora's
        blobs are hundreds of pixels across, so it is effectively constant over
        a 52 px control -- and a single colour keeps the toggle cache small.
        """
        tok = _theme3.TOKENS
        img = self._card_img
        base = QColor(tok["card"])
        if img is not None and 0 <= x < img.width() and 0 <= y < img.height():
            base = img.pixelColor(int(x), int(y))
        if not scrimmed:
            return base
        a = self.SCRIM_ALPHA / 255.0
        s = QColor(tok["bg"])
        return QColor(
            int(round(base.red() * (1 - a) + s.red() * a)),
            int(round(base.green() * (1 - a) + s.green() * a)),
            int(round(base.blue() * (1 - a) + s.blue() * a)))

    def _is_band(self, row):
        it = self.item(row, 0)
        return it is not None and it.data(Qt.UserRole + 2) == "GROUP_HEADER"

    def paintEvent(self, event):
        card = self._card(self._drift_val)
        p = QPainter(self.viewport())
        try:
            if card is not None:
                # card is HALF resolution -- scale it up smoothly to the viewport
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                p.drawImage(QRectF(0, 0, self.viewport().width(),
                                   self.viewport().height()), card)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            scrim = QColor(_theme3.TOKENS["bg"])
            scrim.setAlpha(self.SCRIM_ALPHA)
            w = self.viewport().width()
            # Only the rows on screen. A 400-pass queue must not cost 400
            # rounded-rect fills to scroll one line.
            top = self.rowAt(0)
            bot = self.rowAt(self.viewport().height() - 1)
            first = 0 if top < 0 else top
            last = (self.rowCount() - 1) if bot < 0 else bot
            path = QPainterPath()
            for r in range(first, last + 1):
                if self.isRowHidden(r) or self._is_band(r):
                    continue
                y = self.rowViewportPosition(r)
                h = self.rowHeight(r)
                if h <= 0:
                    continue
                path.addRoundedRect(
                    QRectF(self.SCRIM_INSET_X, y + self.SCRIM_INSET_Y,
                           w - self.SCRIM_INSET_X * 2,
                           h - self.SCRIM_INSET_Y * 2),
                    self.SCRIM_RADIUS, self.SCRIM_RADIUS)
            if not path.isEmpty():
                p.fillPath(path, scrim)
        finally:
            p.end()
        super().paintEvent(event)


class GlassyProgressBar(QWidget):
    """Custom glassy progress bar with animated aqua gradient, glossy bloom, and soft glow effects."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._value = 0.0
        self._animation_offset = 0.0
        self._pulse_offset = 0.0
        self._glow_intensity = 0.0
        self.setMinimumHeight(1)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        # Animation timer for shimmer and pulse effects
        self._animation_timer = QTimer(self)
        self._animation_timer.timeout.connect(self._update_animations)
        self._animation_timer.setInterval(16)  # ~60 FPS for smooth animation

    def setValue(self, value):
        """Set progress value (0-100)."""
        new_value = max(0.0, min(100.0, float(value)))
        if abs(new_value - self._value) > 0.01:
            self._value = new_value
            if new_value > 0 and new_value < 100:
                if not self._animation_timer.isActive():
                    self._animation_timer.start()
            else:
                if new_value >= 100:
                    # Continue animation briefly for completion effect
                    QTimer.singleShot(500, self._animation_timer.stop)
            self.update()

    def value(self):
        return self._value

    def _update_animations(self):
        """Update all animation effects."""
        # Shimmer animation
        self._animation_offset += 0.015
        if self._animation_offset > 1.0:
            self._animation_offset = 0.0

        # Pulse animation for glow
        self._pulse_offset += 0.03
        if self._pulse_offset > 2 * 3.14159:  # 2π for full cycle
            self._pulse_offset = 0.0

        # Calculate pulsing glow intensity (smooth sine wave)
        import math
        self._glow_intensity = 0.5 + 0.3 * math.sin(self._pulse_offset)

        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            rect = self.rect()

            if self._value <= 0:
                return

            # Calculate progress height
            progress_height = rect.height() * (self._value / 100.0)
            progress_rect = QRect(0, int(rect.height() - progress_height), rect.width(), int(progress_height))

            # Enhanced aqua gradient colors with more depth
            # Bottom (deepest, most saturated)
            orange_bottom = QColor(63, 180, 216, 250)  # Deep orange
            orange_bottom_mid = QColor(104, 207, 235, 240)  # #68cfeb
            orange_mid = QColor(121, 214, 239, 220)  # Mid aqua
            orange_top_mid = QColor(139, 221, 243, 180)  # Light orange
            orange_top = QColor(169, 226, 244, 150)  # Very light, almost white-orange

            # Create multi-stop gradient from bottom to top (more stops = smoother)
            gradient = QLinearGradient(0, progress_rect.bottom(), 0, progress_rect.top())
            gradient.setColorAt(0.0, orange_bottom)      # Bottom - deepest
            gradient.setColorAt(0.2, orange_bottom_mid)
            gradient.setColorAt(0.4, orange_mid)       # Lower middle
            gradient.setColorAt(0.6, orange_top_mid)  # Upper middle
            gradient.setColorAt(0.85, orange_top)       # Top - lightest
            gradient.setColorAt(1.0, QColor(200, 240, 250, 100))  # Very top - almost transparent

            # Draw multiple layers for depth and bloom effect

            # Layer 1: Outer glow/bloom (softest, largest)
            if progress_height > 5:
                bloom_rect = progress_rect.adjusted(-8, -8, 8, 8)
                bloom_alpha = int(30 * self._glow_intensity)
                bloom_gradient = QLinearGradient(0, bloom_rect.bottom(), 0, bloom_rect.top())
                bloom_gradient.setColorAt(0.0, QColor(104, 207, 235, bloom_alpha))
                bloom_gradient.setColorAt(0.5, QColor(139, 221, 243, bloom_alpha // 2))
                bloom_gradient.setColorAt(1.0, QColor(200, 240, 250, 0))
                painter.setPen(Qt.NoPen)
                painter.setBrush(bloom_gradient)
                painter.drawRoundedRect(bloom_rect, 20, 20, Qt.AbsoluteSize)

            # Layer 2: Medium glow (medium softness)
            if progress_height > 5:
                medium_glow_rect = progress_rect.adjusted(-4, -4, 4, 4)
                medium_alpha = int(50 * self._glow_intensity)
                medium_glow_gradient = QLinearGradient(0, medium_glow_rect.bottom(), 0, medium_glow_rect.top())
                medium_glow_gradient.setColorAt(0.0, QColor(104, 207, 235, medium_alpha))
                medium_glow_gradient.setColorAt(0.6, QColor(139, 221, 243, medium_alpha // 2))
                medium_glow_gradient.setColorAt(1.0, QColor(200, 240, 250, 0))
                painter.setBrush(medium_glow_gradient)
                painter.drawRoundedRect(medium_glow_rect, 18, 18, Qt.AbsoluteSize)

            # Layer 3: Main progress fill with gradient
            painter.setPen(Qt.NoPen)
            painter.setBrush(gradient)
            painter.drawRoundedRect(progress_rect, 16, 16, Qt.AbsoluteSize)

            # Layer 4: Inner glow (bright edge)
            if progress_height > 5:
                inner_glow_rect = progress_rect.adjusted(2, 2, -2, -2)
                inner_glow_gradient = QLinearGradient(0, inner_glow_rect.bottom(), 0, inner_glow_rect.top())
                inner_glow_gradient.setColorAt(0.0, QColor(169, 226, 244, 80))
                inner_glow_gradient.setColorAt(0.5, QColor(200, 240, 250, 40))
                inner_glow_gradient.setColorAt(1.0, QColor(255, 255, 255, 0))
                painter.setBrush(inner_glow_gradient)
                painter.drawRoundedRect(inner_glow_rect, 14, 14, Qt.AbsoluteSize)

            # Layer 5: Glossy highlight overlay (top portion - glass effect)
            if progress_height > 20:
                highlight_height = min(progress_height * 0.35, 40)
                highlight_rect = QRect(
                    progress_rect.x(),
                    int(progress_rect.top()),
                    progress_rect.width(),
                    int(highlight_height)
                )
                # Multi-stop highlight gradient for more realistic glass
                highlight_gradient = QLinearGradient(0, highlight_rect.top(), 0, highlight_rect.bottom())
                highlight_gradient.setColorAt(0.0, QColor(255, 255, 255, 120))  # Strong white at top
                highlight_gradient.setColorAt(0.3, QColor(255, 255, 255, 80))
                highlight_gradient.setColorAt(0.6, QColor(255, 255, 255, 40))
                highlight_gradient.setColorAt(1.0, QColor(255, 255, 255, 0))  # Fade to transparent
                painter.setBrush(highlight_gradient)
                painter.drawRoundedRect(highlight_rect, 16, 16, Qt.AbsoluteSize)

            # Layer 6: Animated shimmer/bloom effect
            if self._value > 0 and self._value < 100:
                shimmer_width = rect.width() * 0.4
                shimmer_x = (rect.width() + shimmer_width * 2) * self._animation_offset - shimmer_width
                shimmer_rect = QRect(
                    int(shimmer_x),
                    progress_rect.y(),
                    int(shimmer_width),
                    progress_rect.height()
                )

                # Enhanced shimmer gradient with multiple stops
                shimmer_gradient = QLinearGradient(shimmer_rect.left(), 0, shimmer_rect.right(), 0)
                shimmer_gradient.setColorAt(0.0, QColor(255, 255, 255, 0))
                shimmer_gradient.setColorAt(0.3, QColor(255, 255, 255, 60))
                shimmer_gradient.setColorAt(0.5, QColor(255, 255, 255, 120))  # Brightest at center
                shimmer_gradient.setColorAt(0.7, QColor(255, 255, 255, 60))
                shimmer_gradient.setColorAt(1.0, QColor(255, 255, 255, 0))
                painter.setBrush(shimmer_gradient)
                painter.drawRoundedRect(shimmer_rect, 16, 16, Qt.AbsoluteSize)

            # Layer 7: Subtle edge glow (animated pulse)
            if progress_height > 5:
                edge_glow_alpha = int(40 + 20 * self._glow_intensity)
                edge_glow_pen = QPen(QColor(169, 226, 244, edge_glow_alpha), 2)
                edge_glow_pen.setCapStyle(Qt.RoundCap)
                edge_glow_pen.setJoinStyle(Qt.RoundJoin)
                painter.setPen(edge_glow_pen)
                painter.setBrush(Qt.NoBrush)
                edge_glow_rect = progress_rect.adjusted(1, 1, -1, -1)
                painter.drawRoundedRect(edge_glow_rect, 16, 16, Qt.AbsoluteSize)

            # Layer 8: Percentage text overlay with enhanced styling
            if progress_height > 30:
                # Text with glow effect
                percent_text = f"{int(self._value)}%"

                # Outer text glow (soft orange)
                painter.setPen(QPen(QColor(104, 207, 235, 100), 3))
                font = QFont("Montserrat", 11)
                font.setWeight(QFont.Weight.Bold)
                painter.setFont(font)
                text_rect = progress_rect

                # Draw glow multiple times for bloom effect
                for offset in [(1, 1), (-1, 1), (1, -1), (-1, -1), (0, 2), (0, -2), (2, 0), (-2, 0)]:
                    glow_text_rect = text_rect.adjusted(offset[0], offset[1], offset[0], offset[1])
                    painter.drawText(glow_text_rect, Qt.AlignCenter | Qt.AlignVCenter, percent_text)

                # Main text (white with slight aqua tint)
                painter.setPen(QColor(255, 255, 255, 250))
                painter.drawText(text_rect, Qt.AlignCenter | Qt.AlignVCenter, percent_text)

                # Inner text highlight (subtle)
                painter.setPen(QColor(210, 240, 250, 180))
                highlight_text_rect = text_rect.adjusted(0, -1, 0, -1)
                painter.drawText(highlight_text_rect, Qt.AlignCenter | Qt.AlignVCenter, percent_text)
        finally:
            # CRITICAL: Always end the painter to prevent "A paint device can only be painted by one painter at a time" errors
            painter.end()


def _draw_mode_icon(kind, color_hex, size=46, stroke_width=2.2):
    """Crisp monochrome vector mode icon -- a local copy of
    dialogs._render_mode_icon (widgets.py must NOT import dialogs.py: circular)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color_hex))
    pen.setWidthF(stroke_width)
    pen.setJoinStyle(Qt.RoundJoin)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    if kind == "local":
        p.drawRoundedRect(QRectF(size * 0.15, size * 0.18, size * 0.70, size * 0.46), 4.0, 4.0)
        p.drawLine(QPointF(size * 0.50, size * 0.64), QPointF(size * 0.50, size * 0.78))
        p.drawLine(QPointF(size * 0.33, size * 0.82), QPointF(size * 0.67, size * 0.82))
    else:
        for i in range(3):
            y = size * 0.20 + i * (size * 0.21)
            p.drawRoundedRect(QRectF(size * 0.17, y, size * 0.66, size * 0.145), 3.0, 3.0)
            p.setBrush(QColor(color_hex))
            p.drawEllipse(QPointF(size * 0.27, y + size * 0.0725), 1.7, 1.7)
            p.setBrush(Qt.NoBrush)
    p.end()
    return pm


def _icon_data_uri(kind, color_hex, size=56, stroke_width=2.0):
    """Render a mode icon to a base64 PNG data: URI for inline use in QLabel
    rich text (lets an icon sit centered above the drop-label title)."""
    pm = _draw_mode_icon(kind, color_hex, size, stroke_width)
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QBuffer.WriteOnly)
    pm.save(buf, "PNG")
    buf.close()
    import base64
    return "data:image/png;base64," + base64.b64encode(bytes(ba)).decode("ascii")


class DropArea(QWidget):
    """The .hip drag-and-drop area -- 3.0: a hand-painted lit card.

    THE WIDGET PAINTS THE CARD; THE LABEL ONLY EVER CARRIES TEXT. In 2.0 the
    whole look lived in a QSS gradient + border + drop-shadow on `drop_label`.
    That cannot express the 3.0 box: the aurora inside it is ADDITIVE light and
    QSS has no additive blend, and the card's key glow reaches past the label's
    own rectangle. So `paintEvent` draws the surface (`controls3.drop_card`) and
    the idle composition (`controls3.drop_block`), and the label sits on top,
    transparent, for the loading and loaded states only.

    EVERY PUBLIC NAME IS UNCHANGED -- `fileDropped`, `clear_button_clicked`,
    `drop_label`, `clear_button`, `set_progress`, `reset_progress`,
    `set_loading_state`, `set_loaded_state`, `clear_file_visuals`. `app_core`
    hangs a QGraphicsOpacityEffect on `drop_label` and drives all of these from
    the analysis flow, and a UI round must not make the analysis flow a
    participant. DIVERGES FROM MONOLITH (3.0 UI overhaul).
    """
    fileDropped = Signal(list)
    clear_button_clicked = Signal()

    #: Which composition `paintEvent` draws: "idle" (badge + headline + note)
    #: or nothing at all, because the label is showing progress / a filename.
    _IDLE, _BUSY = "idle", "busy"

    #: THE ENTRANCE -- motion B "SLIDE", approved 2026-08-29, built 2026-08-31.
    #:
    #: SET THIS FALSE IN ANY SUITE THAT SCREENSHOTS THE REAL WINDOW. A running
    #: entrance means a `render()` taken shortly after `show()` catches the block
    #: mid-slide, so an otherwise correct screenshot check fails intermittently
    #: -- which is the single most annoying kind of test to own. `finish_entrance
    #: ()` is the other way out: it snaps straight to the finished frame.
    #:
    #: The two suites that guard this widget need neither, and that is not luck:
    #: `test_paint3_parity` calls `controls3.drop_block` directly and
    #: `test_dropzone_states` never shows the widget, so no entrance ever starts
    #: in either.
    ANIMATE_ENTRANCE = True

    #: 0.78 s at 30 fps, exactly as approved.
    ENTRANCE_MS = 780.0
    ENTRANCE_FPS = 30

    #: THE SLOW GRADIENT DRIFT (Harshal approved 2026-09-02). The two colours
    #: float on `controls3.drop_card`'s drift paths whenever the drop area is
    #: shown. Set False to freeze it (screenshot suites). 15 fps ON PURPOSE:
    #: the motion is very slow, so a low frame rate is still smooth, and this
    #: repaints the whole lit card continuously -- half the cost of 30 fps for
    #: no visible loss. See the perf note in `_drift_tick`.
    ANIMATE_DRIFT = True
    DRIFT_FPS = 15

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._state = self._IDLE
        self._drag_over = False

        # 1.0 means "finished". The widget therefore paints the FINISHED
        # composition from the moment it is constructed, and only a real
        # showEvent can ever wind it back -- so anything that renders the widget
        # without showing it (both guard suites, the offscreen screenshot
        # recipe) sees the still and cannot catch a half-drawn block.
        self._entrance_t = 1.0
        self._entrance_started = False
        self._entrance_clock = None
        self._entrance_timer = QTimer(self)
        self._entrance_timer.setInterval(int(round(1000.0 / self.ENTRANCE_FPS)))
        self._entrance_timer.timeout.connect(self._entrance_tick)

        # THE GRADIENT DRIFT. `_drift_start` is None until the widget is really
        # shown, so anything that renders it WITHOUT showing (both guard suites,
        # the offscreen screenshot recipe) draws the resting card. And every
        # drift term is zero at elapsed=0, so even a widget shown and grabbed in
        # the same instant is still at the resting positions -- the animation
        # eases OUT of the still, it does not start away from it.
        self._drift_start = None
        self._drift_timer = QTimer(self)
        self._drift_timer.setInterval(int(round(1000.0 / self.DRIFT_FPS)))
        self._drift_timer.timeout.connect(self._drift_tick)
        # Kept: `_update_percentage` and the local/analysing view still build
        # rich text, and app_core's opacity effect is attached to this label.
        self._drop_icon_uri = _icon_data_uri("deadline", _theme3.TOKENS["accent"], 56, 2.0)
        self.drop_label = QLabel("")
        self.drop_label.setAlignment(Qt.AlignCenter)
        self.drop_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.drop_label.setMinimumHeight(240)
        # TRANSPARENT, AND THAT IS THE WHOLE CHANGE. Any fill here would sit on
        # top of the painted card and hide it.
        self.drop_label.setStyleSheet(
            "QLabel { background: transparent; border: none; padding: 0px; }")

        # Local-mode logo (monitor vector) shown above the "Analyzing... N%" text.
        self._local_icon_uri = _icon_data_uri("local", _theme3.TOKENS["accent"], 56, 2.0)

        # The old GlassyProgressBar fill was REMOVED from the analysing view (it read
        # as an ugly bottom-to-top block). Only the "Analyzing... N%" text remains --
        # the smooth percentage counter still runs off these two timers.
        self._target_progress = 0.0
        self._current_animated_progress = 0.0
        self._current_display_percent = 0

        self.progress_timer = QTimer()
        self.progress_timer.timeout.connect(self._animate_progress)
        self.progress_timer.setInterval(16)

        self.percent_timer = QTimer()
        self.percent_timer.timeout.connect(self._update_percentage)
        self.percent_timer.setInterval(20)

        # The clear affordance. 3.0: A DRAWN CROSS, NOT A TYPED GLYPH. The 2.0
        # button carried a literal U+2715 in its text; Montserrat has no
        # geometric-shapes block, and a missing glyph renders as a TOFU BOX
        # while raising nothing and logging nothing. Same trap that ate Screen
        # 2's dropdown caret. See ui/shared/icons3.
        self.clear_button = QPushButton("")
        self.clear_button.setFixedSize(QSize(30, 30))
        self.clear_button.setCursor(Qt.PointingHandCursor)
        self.clear_button.setIcon(QIcon(_icons3.icon("cross", _theme3.TOKENS["text_dim"], 14, 1.7)))
        self.clear_button.setIconSize(QSize(14, 14))
        self.clear_button.setStyleSheet(
            "QPushButton { background: transparent; border: none; padding: 0px; }")
        self.clear_button.hide()
        self.clear_button.clicked.connect(self.clear_button_clicked.emit)

        layout = QGridLayout(self)
        # THE INSET IS THE CARD'S OWN. The painted card fills this widget, so
        # the text must sit inside the dashed border rather than under it.
        layout.setContentsMargins(40, 40, 40, 40)
        layout.addWidget(self.drop_label, 0, 0)
        layout.addWidget(self.clear_button, 0, 0, Qt.AlignTop | Qt.AlignRight)

    def resizeEvent(self, event):
        super().resizeEvent(event)

    # -- the entrance ----------------------------------------------------------
    def showEvent(self, event):
        """First time the widget is really shown, play the entrance.

        ON SHOW AND NOT IN `__init__`, because the block has to slide in while
        somebody is looking at it. The app builds RenderApp behind an eight
        second splash; an entrance started at construction would be over before
        the window appeared, which is indistinguishable from not having built it
        -- and that is exactly the failure this phase exists to fix.
        """
        super().showEvent(event)
        self.start_entrance()
        self.start_drift()

    def start_entrance(self):
        """Play the entrance once. Later calls are ignored.

        ONCE, deliberately. `showEvent` fires again every time the window is
        restored from the taskbar or the user switches back to this tab, and an
        artist who has been working for an hour does not want the drop box
        re-introducing itself each time.
        """
        if self._entrance_started or not self.ANIMATE_ENTRANCE:
            return
        self._entrance_started = True
        self._entrance_t = 0.0
        # WALL CLOCK, NOT A FRAME COUNT. Startup is the busiest moment in the
        # app's life and frames WILL be dropped; counting them would stretch a
        # 0.78 s move into whatever the machine felt like. Same reason the
        # splash's border lights run on elapsed time.
        self._entrance_clock = time.monotonic()
        self._entrance_timer.start()
        self.update()

    def finish_entrance(self):
        """Snap to the finished frame. For screenshots and for tests."""
        self._entrance_started = True
        self._entrance_timer.stop()
        self._entrance_t = 1.0
        self.update()

    def _entrance_tick(self):
        start = self._entrance_clock
        if start is None:
            self.finish_entrance()
            return
        t = (time.monotonic() - start) * 1000.0 / max(1.0, self.ENTRANCE_MS)
        if t >= 1.0:
            self.finish_entrance()
            return
        self._entrance_t = t
        self.update()

    # -- the gradient drift ----------------------------------------------------
    def start_drift(self):
        """Run the slow gradient drift while the drop area is visible.

        The clock is set ONCE (first show) and then kept, so switching away and
        back does not snap the colours to their start -- they carry on from
        wherever they had floated to. Later shows just make sure the timer is
        ticking again.
        """
        if not self.ANIMATE_DRIFT or self._state != self._IDLE:
            return
        if self._drift_start is None:
            self._drift_start = time.monotonic()
        if not self._drift_timer.isActive():
            self._drift_timer.start()

    def hideEvent(self, event):
        # Stop repainting while nobody is looking -- a moving gradient behind a
        # hidden tab is pure wasted CPU. The clock is left running so the phase
        # is continuous on the next show.
        try:
            self._drift_timer.stop()
        except Exception:
            pass
        super().hideEvent(event)

    def _drift_phase(self):
        """Seconds since the drift began, or None if it is not running.

        PERF: this drives a full repaint of the lit card (two veils + a bloom)
        at DRIFT_FPS. It is the only lit surface on the idle Analyze screen and
        the timer stops the moment the widget hides, so the cost is bounded to
        that one screen. If it ever shows on a slow box, drop DRIFT_FPS before
        anything else -- the motion is slow enough that 10 fps still reads.
        """
        if (not self.ANIMATE_DRIFT or self._drift_start is None
                or self._state != self._IDLE):
            return None
        # x DRIFT_SPEED so the Analyze box drifts faster (Harshal picked 3x,
        # 2026-09-10). drift stays 0 at elapsed=0, so it still eases from the
        # still. The Render Passes ground shares this same DRIFT_SPEED.
        return (time.monotonic() - self._drift_start) * DRIFT_SPEED

    def _drift_tick(self):
        self.update()

    # -- painting --------------------------------------------------------------
    def _card_rect(self):
        """The card fills the widget, inset a half pixel so its 1px edge is
        fully inside and does not come back soft."""
        return QRectF(0.5, 0.5, max(2.0, self.width() - 1.0),
                      max(2.0, self.height() - 1.0))

    def paintEvent(self, event):
        tok = _theme3.TOKENS
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        try:
            card = self._card_rect()
            _c3.drop_card(p, tok, card, scope="box", drift=self._drift_phase())
            if self._drag_over:
                # DRAG-OVER IS THE CARD BRIGHTENING, not a second border. A
                # heavier outline on top of the dashed one reads as two boxes.
                _paint3.bloom(p, card.center(), card.width() * 0.42,
                              tok["accent"], 0.14, bounds=card, squash=0.5)
                edge = QColor(tok["accent"])
                edge.setAlpha(190)
                p.strokePath(_paint3.rounded(card, tok["radius"]), QPen(edge, 1.8))
            if self._state == self._IDLE:
                if self._entrance_t < 1.0:
                    _c3.drop_block(p, tok, card, _theme3.font,
                                   motion="slide", t=self._entrance_t)
                else:
                    # THE FINISHED FRAME GOES THROUGH THE ORIGINAL CALL, with no
                    # motion argument at all. `entrance_steps` returns the
                    # identity at t=1 either way, but routing the still down the
                    # untouched path is what makes "the animation cannot change
                    # the resting screen" a fact rather than an argument.
                    _c3.drop_block(p, tok, card, _theme3.font)
        finally:
            p.end()

    def _set_state(self, state):
        if state != self._state:
            self._state = state
            # The drift is an IDLE welcome effect. Freeze it while BUSY: the
            # card still shows behind the "Analyzing... N%" counter, and an
            # analysis can run for many minutes -- repainting a lit card at
            # 15 fps for all of it is wasted CPU for motion nobody is watching.
            if state == self._IDLE:
                self.start_drift()
            else:
                self._drift_timer.stop()
            self.update()

    def set_progress(self, value):
        # The animated fill bar was removed; this now only drives the smooth
        # "Analyzing... N%" text counter. Counters are zeroed by reset_progress()
        # at run start (app_core calls it); the timers self-stop at 100%.
        target_value = max(0.0, min(100.0, float(value)))
        self._target_progress = target_value
        if target_value > 0:
            if not self.progress_timer.isActive():
                self.progress_timer.start()
            if not self.percent_timer.isActive():
                self.percent_timer.start()

    def _animate_progress(self):
        try:
            current = self._current_animated_progress
            target = self._target_progress
            if abs(target - current) < 0.1:
                self._current_animated_progress = target
                if target >= 100: self.progress_timer.stop()
            else:
                step = 2.0
                self._current_animated_progress = min(current + step, target) if target > current else max(current - step, target)
        except Exception:
            # Never let a timer callback bubble up and abort the app (e.g. widget
            # deleted mid-animation). Stop the timer and move on.
            try: self.progress_timer.stop()
            except Exception: pass

    def _update_percentage(self):
        try:
            current_text = self.drop_label.text()
            if "Analyzing" in current_text or "analyzing" in current_text.lower():
                current_progress = self._current_animated_progress
                current_percent = int(round(current_progress))
                if self._current_display_percent < current_percent: self._current_display_percent += 1
                elif self._current_display_percent > current_percent: self._current_display_percent = current_percent
                self.drop_label.setText(self._icon_text_html(f"Analyzing... {self._current_display_percent}%"))
                if self._current_display_percent >= 100: self.percent_timer.stop()
            else: self.percent_timer.stop()
        except Exception:
            try: self.percent_timer.stop()
            except Exception: pass

    def _icon_text_html(self, text):
        """Centered local-mode logo above a themed bold line (analysing view)."""
        return (
            f"<div align='center'>"
            f"<img src='{self._local_icon_uri}' width='34' height='34'><br>"
            f"<span style='font-size:{DESIGN_TOKENS['font_size_lg']}; font-weight:700; "
            f"color:{DESIGN_TOKENS['accent_primary']};'>{text}</span>"
            f"</div>"
        )

    def reset_progress(self):
        self.progress_timer.stop()
        self.percent_timer.stop()
        self._target_progress = 0.0
        self._current_animated_progress = 0.0
        self._current_display_percent = 0

    def dragEnterEvent(self, event):
        if not event.mimeData().hasUrls():
            return
        urls = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if any(p.lower().endswith(".hip") for p in urls):
            event.acceptProposedAction()
            self._drag_over = True
            self.update()

    def dragLeaveEvent(self, event):
        self._drag_over = False
        self.update()

    def dropEvent(self, event):
        self._drag_over = False
        self.update()
        if not event.mimeData().hasUrls():
            return
        files = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile() and u.toLocalFile().lower().endswith(".hip")]
        if files:
            self.fileDropped.emit(files)

    def set_loading_state(self, msg):
        # Local-mode logo above the themed "Analyzing... N%" text (no fill bar).
        # The painted idle block is suppressed so the two never overlap.
        self.drop_label.setText(self._icon_text_html(msg))
        self._set_state(self._BUSY)
        self.clear_button.hide()

    def set_loaded_state(self, fname):
        tok = _theme3.TOKENS
        # LIFTED ACCENT FOR THE HEADLINE, muted paper for the name. Straight
        # accent on the lit part of this card loses most of its separation --
        # the same reason the idle sub-line is lifted halfway to the paper.
        self.drop_label.setText(
            f"<div align='center'>"
            f"<span style='font-size:22px; font-weight:700; "
            f"color:{_paint3.lift(tok['accent'], tok['white'], 0.30)};'>Loaded:</span><br>"
            f"<span style='font-size:15px; font-weight:600; "
            f"color:{tok['text']};'>{fname}</span>"
            f"</div>"
        )
        self._set_state(self._BUSY)
        self.clear_button.show()

    def clear_file_visuals(self):
        # BACK TO THE PAINTED COMPOSITION. The idle badge + headline + note are
        # drawn by paintEvent, not by rich text, so clearing means emptying the
        # label and letting the card speak again.
        self.drop_label.setText("")
        self._set_state(self._IDLE)
        self.clear_button.hide()


class TreeArrowDelegate(QStyledItemDelegate):
    """Custom delegate to draw arrow icons for expand/collapse in tree widget."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.arrow_size = 10
        self.arrow_color = QColor("#f5f5f5")
        self.arrow_hover_color = QColor("#68cfeb")

    def paint(self, painter, option, index):
        """Draw the item with custom arrow icon for parent items."""
        # Only draw arrow for first column and if item has children
        if index.column() == 0:
            model = index.model()
            if hasattr(model, 'itemFromIndex'):
                item = model.itemFromIndex(index)
                if item and hasattr(item, 'childCount') and item.childCount() > 0:
                    tree_widget = option.widget
                    if tree_widget:
                        # Draw arrow at the left edge of the item content area
                        # Position it where the branch indicator would normally be
                        arrow_x = option.rect.left() + 2
                        arrow_y = option.rect.top() + (option.rect.height() - self.arrow_size) // 2
                        arrow_rect = QRect(arrow_x, arrow_y, self.arrow_size, self.arrow_size)

                        # Check if mouse is over the arrow area
                        is_hover = False
                        try:
                            cursor_pos = tree_widget.mapFromGlobal(QGuiApplication.cursor().pos())
                            is_hover = arrow_rect.contains(cursor_pos)
                        except:
                            pass

                        # Determine arrow color
                        arrow_color = self.arrow_hover_color if is_hover else self.arrow_color

                        # Save painter state
                        painter.save()
                        painter.setRenderHint(QPainter.Antialiasing)
                        painter.setPen(Qt.NoPen)
                        painter.setBrush(QBrush(arrow_color))

                        # Draw arrow based on expanded state
                        center_x = arrow_rect.center().x()
                        center_y = arrow_rect.center().y()

                        if item.isExpanded():
                            # Draw down arrow (▼) for expanded - triangle pointing down
                            triangle = QPolygon([
                                QPoint(center_x, center_y + 3),
                                QPoint(center_x - 4, center_y - 2),
                                QPoint(center_x + 4, center_y - 2)
                            ])
                        else:
                            # Draw right arrow (▶) for collapsed - triangle pointing right
                            triangle = QPolygon([
                                QPoint(center_x - 2, center_y),
                                QPoint(center_x + 3, center_y - 4),
                                QPoint(center_x + 3, center_y + 4)
                            ])

                        painter.drawPolygon(triangle)
                        painter.restore()

        # Call parent paint to draw the rest of the item (text, etc.)
        # But we need to shift the text to the right to make room for the arrow
        if index.column() == 0:
            model = index.model()
            if hasattr(model, 'itemFromIndex'):
                item = model.itemFromIndex(index)
                if item and hasattr(item, 'childCount') and item.childCount() > 0:
                    # Adjust the option rect to shift text to the right
                    option_copy = QStyleOptionViewItem(option)
                    option_copy.rect = QRect(option.rect.left() + 18, option.rect.top(),
                                            option.rect.width() - 18, option.rect.height())
                    super().paint(painter, option_copy, index)
                    return

        # Normal paint for items without children or non-first column
        super().paint(painter, option, index)
