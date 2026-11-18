"""Shared dialog classes.

Extracted from batchRender_v22.0_Beta_Testing.py (the single source of truth).
Contains the startup mode-selection dialog, the configuration dialog, and the
custom frame-list dialog.

EVERY DIALOG IN THIS FILE IS NOW 3.0. `ModeSelectionDialog` is Screen 0 (V8
GLASS ON BLACK, one paintEvent, no child widgets); the other four --
`ConfigDialog`, `CustomFrameRangeDialog`, `CustomFrameRangeInputDialog` and
`ThemedMessageDialog` -- all sit on the shared `_Glass3Dialog` shell.

NOT ONE BEHAVIOUR CONTRACT MOVED, and that was the constraint the whole way
through: same class names, the exact mode strings "Local Render" /
"Deadline Launch" that `is_deadline_mode` routes on, and the same getters
(`get_selected_mode`, `get_config_data`, `get_frame_list`, `get_range`).
`func/app_core.py` only ever constructs these, `exec()`s them and reads a
getter, which is precisely why re-skinning them is safe and why re-skinning the
passes TABLE is not.
"""

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QLineEdit, QPushButton, QGroupBox,
    QFileDialog, QDialogButtonBox, QGraphicsDropShadowEffect,
    QFrame, QSizePolicy, QScrollArea, QWidget,
)
from PySide6.QtCore import Qt, QRect, QRectF, QPointF, Signal
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QPainter, QPen, QPixmap, QLinearGradient,
    QRadialGradient, QPainterPath, QGuiApplication,
)

from ui.shared.widgets import DESIGN_TOKENS
# THE 3.0 KIT. Screen 0 is drawn from it; every other dialog in this file is
# still the 2.0 ocean theme and still reads DESIGN_TOKENS, which is why both
# imports stand. Each of these is a NAME THIS MODULE USES AT MODULE LEVEL or
# inside a method that resolves against globals -- after the package split, a
# name that is only "obviously available" is a NameError waiting for the first
# artist to open the dialog (see CLAUDE.md, "Split-package import invariant").
from ui.shared import controls3, icons3, theme3, widgets3
from ui.shared import paint3
from func.config import CONFIG_FILE_PATH, logger


# Aqua primitive (matches DESIGN_TOKENS 'accent_primary' = #68CFEB). Used for the
# painted glass gradient where a QColor with explicit alpha is needed -- note
# QColor("rgba(...)") is INVALID in Qt, so painters use integer RGBA.
_AQUA = (104, 207, 235)


def _render_mode_icon(kind, color_hex, size=46, stroke_width=2.2):
    """Crisp monochrome vector icon (offscreen-safe; no font-glyph dependency).

    KEPT DELIBERATELY, though `ModeSelectionDialog` no longer calls it: the 3.0
    dialog draws `icons3.icon("m_workstation" / "f_servers")` instead. This name
    is on `func/app_core.py`'s import line, and after the package split a name
    that vanishes from here does NOT fail at import time -- it fails the first
    time that module is loaded by an artist. Deleting it is a one-line change
    with a crash on the other end of it.
    """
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
        # a monitor: screen + stand (this machine)
        p.drawRoundedRect(QRectF(size * 0.15, size * 0.18, size * 0.70, size * 0.46), 4.0, 4.0)
        p.drawLine(QPointF(size * 0.50, size * 0.64), QPointF(size * 0.50, size * 0.78))
        p.drawLine(QPointF(size * 0.33, size * 0.82), QPointF(size * 0.67, size * 0.82))
    else:
        # a stacked rack: three server bars w/ status dots (render farm)
        for i in range(3):
            y = size * 0.20 + i * (size * 0.21)
            p.drawRoundedRect(QRectF(size * 0.17, y, size * 0.66, size * 0.145), 3.0, 3.0)
            p.setBrush(QColor(color_hex))
            p.drawEllipse(QPointF(size * 0.27, y + size * 0.0725), 1.7, 1.7)
            p.setBrush(Qt.NoBrush)
    p.end()
    return pm


#: The two choices, exactly as the design harness spells them.
#:
#: `key` IS THE CONTRACT. `func/app_core.py` routes on `is_deadline_mode`, which
#: tests the string for "Deadline Launch" -- "Deadline Launcher" silently gives
#: Local mode, with no error anywhere. Never retype these by hand.
def _card_shadow(p, rect, radius, layers=16, alpha=30):
    """A card's lift off the desktop, as expanding hairlines.

    Concentric strokes and NOT a `QGraphicsDropShadowEffect`: the effect exists
    only for a widget, and this has to draw identically in a `paintEvent` and in
    the design harness that the parity tests compare against.

    MODULE LEVEL, shared by every 3.0 dialog here. It was briefly a method on
    `ModeSelectionDialog` that `_Glass3Dialog` called unbound with a foreign
    `self` -- legal Python and a trap: it works until someone gives the method a
    line that actually touches `self`.
    """
    p.setBrush(Qt.NoBrush)
    for i in range(1, layers + 1):
        f = 1.0 - i / float(layers)
        c = QColor(0, 0, 0)
        c.setAlpha(max(0, int(alpha * f * f)))
        p.setPen(QPen(c, 1.0))
        p.drawRoundedRect(rect.adjusted(-i, -i + 2, i, i + 3),
                          radius + i, radius + i)


MODES = (
    {"key": "Local Render",
     "icon": "m_workstation",
     "warm": True,
     "desc": "Render on this machine using your local Houdini install.",
     "bullets": ("This machine", "hython", "Single job")},
    {"key": "Deadline Launch",
     "icon": "f_servers",
     "warm": False,
     "desc": "Submit to the Deadline render farm. Supports multiple .hip files.",
     "bullets": ("Render farm", "Multi .hip", "Pools / priority")},
)


class ModeSelectionDialog(QDialog):
    """Startup dialog to select render mode -- the 3.0 design, V8 GLASS ON BLACK.

    Harshal picked V8 off the ten-variant sheet on 2026-08-31 and then, having
    seen four rounds of frosted alternatives, held to it: *"no just revert back
    to here and only update theh icons i chose with."* So what ships is V8 as
    drawn, with `m_workstation` and `f_servers` in place of the old monitor and
    rack. `design/s4_mode/V08_FINAL.png` is the approved picture and
    `test/test_mode_dialog.py` holds this widget to it.

    THE WHOLE SCREEN IS ONE `paintEvent` AND THERE ARE NO CHILD WIDGETS. That is
    not a stylistic preference:

    * The look is ADDITIVE light, and Qt style sheets have no additive blend and
      cannot draw outside a widget's own rectangle. The 2.0 version of this
      dialog needed a `QFrame` per tile, a `QGraphicsDropShadowEffect` per tile,
      a `QLabel` per line and a rich-text span per bullet to approximate far
      less than this.
    * Two big rectangles are cheaper to HIT-TEST than to build. `_hit()` maps a
      point to a mode, which is all a `QFrame` subclass was ever doing here.

    THE RESTING STATE IS PIXEL-IDENTICAL TO THE APPROVED PNG. The one thing
    added beyond it is a hover lift, because a modal whose two targets do not
    react to the pointer feels broken -- and a still image cannot show that
    either way. It only brightens the tile's existing edge and adds a very faint
    white, so with the mouse away from the card nothing differs from V8.

    BEHAVIOUR IS UNCHANGED from the 2.0 dialog: same class name, same
    `accept_with_mode` / `get_selected_mode`, same mode strings, same
    drag-to-move, same centre-on-primary-monitor.
    """

    #: The card, and everything on it, in design pixels. Taken from
    #: `design/s4_mode.py` so the two cannot drift; `MARGIN` is the drop
    #: shadow's room, which is why the widget is bigger than the card.
    W, H = 880, 412
    MARGIN = 22
    RADIUS = 20
    TILE_RADIUS = 15
    TILE_GAP = 20

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Select Render Mode")
        self.setModal(True)
        self.selected_mode = None
        self._drag_pos = None
        self._hover = -1
        self._close_hover = False
        # CHECKED, NOT ASSUMED. app.py normally registers Montserrat from the Qt
        # resource before this dialog is built, but this dialog is also the
        # FIRST thing the tool shows, and a source run with no `res_rc.py` gets
        # here with nothing loaded. An unregistered face falls back silently --
        # the only symptom is that the type is wrong in a screenshot nobody
        # takes.
        theme3.load_fonts()
        self.setObjectName("modeDialog")
        self.setFixedSize(self.W, self.H)
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setStyleSheet("QDialog#modeDialog { background: transparent; }")
        self.setMouseTracking(True)
        self._center_on_primary()

    # --- geometry -----------------------------------------------------------

    def _card_rect(self):
        m = self.MARGIN
        return QRectF(self.rect().adjusted(m, m, -m, -m))

    def _tile_rects(self):
        card = self._card_rect()
        top, bot = card.top() + 104, card.bottom() - 30
        tw = (card.width() - 64 - self.TILE_GAP) / 2.0
        return [QRectF(card.left() + 32, top, tw, bot - top),
                QRectF(card.left() + 32 + tw + self.TILE_GAP, top, tw,
                       bot - top)]

    def _close_rect(self):
        card = self._card_rect()
        return QRectF(card.right() - 44, card.top() + 20, 28, 28)

    def _hit(self, pos):
        """Which tile is under `pos`, or -1. Replaces two QFrame subclasses."""
        for i, r in enumerate(self._tile_rects()):
            if r.contains(QPointF(pos)):
                return i
        return -1

    def _center_on_primary(self):
        """Always open centered on the PRIMARY monitor (any multi-monitor layout)."""
        scr = QGuiApplication.primaryScreen()
        if scr is None:
            return
        ag = scr.availableGeometry()
        self.move(ag.x() + (ag.width() - self.width()) // 2,
                  ag.y() + (ag.height() - self.height()) // 2)

    # --- painting -----------------------------------------------------------

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        try:
            self._paint(p)
        finally:
            p.end()

    def _paint(self, p):
        tok = theme3.TOKENS
        card = self._card_rect()
        _card_shadow(p, card, self.RADIUS)
        controls3.mode_card(p, tok, card, self.RADIUS)
        self._header(p, tok, card)
        for i, (r, spec) in enumerate(zip(self._tile_rects(), MODES)):
            self._tile(p, tok, r, spec, hover=(i == self._hover))

    def _header(self, p, tok, card):
        """Houdini badge, title, sub-line, close mark.

        THE TITLE IS PURE WHITE, not the accent and not the 2.0 dialog's aqua.
        The accent is doing work as MEANING on this screen -- the two marks, the
        bullets, the lit tile edges -- and a headline painted in it spends the
        loudest colour in the palette on the one thing nobody has to be pointed
        at.
        """
        x = card.left() + 32
        ty = card.top() + 40
        mark = icons3.houdini(tok["accent"], 24)
        if mark is not None:
            p.drawPixmap(QRect(int(x), int(ty - 12), 24, 24), mark)
            x += 36
        controls3.text(p, x, ty, "Select Render Mode",
                       theme3.font(21, QFont.Weight.Bold, 0.3), tok["text"])
        controls3.text(p, x, ty + 26, "Choose how you want to render",
                       theme3.font(12.5, QFont.Weight.Normal, 0.25),
                       paint3.mix(tok["text_dim"], tok["white"], 0.22).name())
        cr = self._close_rect()
        ic = icons3.icon("cross",
                         tok["text"] if self._close_hover else tok["text_dim"],
                         13, 1.5)
        p.drawPixmap(int(cr.center().x() - 6.5), int(cr.center().y() - 6.5), ic)

    def _tile(self, p, tok, r, spec, hover=False):
        controls3.mode_tile(p, tok, r, self.TILE_RADIUS, spec["warm"])
        if hover:
            # THE RESTING STATE IS UNTOUCHED. This only re-strokes the edge the
            # tile already has, brighter, and lays a very faint white over it --
            # so the approved picture is what an artist sees until the pointer
            # actually arrives.
            path = paint3.rounded(r, self.TILE_RADIUS)
            p.save()
            p.setClipPath(path)
            p.fillRect(r, QColor(255, 255, 255, 10))
            p.restore()
            edge = QColor(tok["accent"] if spec["warm"] else tok["cyan"])
            edge.setAlpha(165)
            p.strokePath(path, QPen(edge, 1.2))

        controls3.mode_block(p, tok, QRectF(r.left() + 22, r.top() + 22, 46, 46),
                             spec["icon"], 12, 24)
        controls3.text(p, r.left() + 22, r.top() + 96, spec["key"],
                       theme3.font(17, QFont.Weight.Bold, 0.2), tok["text"])

        # WORD-WRAPPED, not one line. Both descriptions run to two lines in a
        # tile this wide, and a single-line draw would simply clip the second.
        f = theme3.font(12, QFont.Weight.Normal, 0.15)
        p.setFont(f)
        p.setPen(QColor(paint3.mix(tok["text_dim"], tok["white"], 0.40).name()))
        p.drawText(QRectF(r.left() + 22, r.top() + 112, r.width() - 44, 46),
                   int(Qt.AlignLeft | Qt.AlignTop) | int(Qt.TextWordWrap),
                   spec["desc"])

        controls3.feature_dots(p, tok, r.left() + 22, r.bottom() - 26,
                               spec["bullets"],
                               theme3.font(10.5, QFont.Weight.DemiBold, 0.35))

    # --- mouse --------------------------------------------------------------

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos = event.position().toPoint()
            if self._close_rect().contains(QPointF(pos)):
                self.reject()
                event.accept()
                return
            hit = self._hit(pos)
            if hit >= 0:
                self.accept_with_mode(MODES[hit]["key"])
                event.accept()
                return
            # Anything that is NOT a target drags the window -- the same
            # frameless idiom the 2.0 dialog used.
            self._drag_pos = (event.globalPosition().toPoint()
                              - self.frameGeometry().topLeft())
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        pos = event.position().toPoint()
        hit = self._hit(pos)
        close = self._close_rect().contains(QPointF(pos))
        if hit != self._hover or close != self._close_hover:
            self._hover, self._close_hover = hit, close
            self.setCursor(Qt.PointingHandCursor if (hit >= 0 or close)
                           else Qt.ArrowCursor)
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover != -1 or self._close_hover:
            self._hover, self._close_hover = -1, False
            self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    # --- mode contract (UNCHANGED -- app_core.py depends on these) ----------
    def accept_with_mode(self, mode):
        self.selected_mode = mode
        self.accept()

    def get_selected_mode(self):
        return self.selected_mode


class _Glass3Dialog(QDialog):
    """The shell every small 3.0 popup wears: a painted card, a painted header
    and a drawn close mark, with REAL widgets laid out inside it.

    ONE SHELL, THREE POPUPS. The 2.0 versions each rebuilt their own header,
    their own close button and their own card gradient, which is how three
    dialogs that are meant to look identical end up three shades apart. Here the
    chrome is painted once in `paintEvent` and the subclass only fills
    `body_layout` -- so a change to the popup surface reaches all of them.

    IT IS A HYBRID ON PURPOSE, and the split is not arbitrary. The CARD is
    painted because additive light cannot be expressed in a stylesheet and
    cannot spill past a widget's rectangle. The FIELDS stay real `QLineEdit`s
    because a text box has no glow outside itself -- and re-implementing a
    caret, selection, clipboard, undo and IME to gain a rounded rectangle would
    be a bad trade at any budget.
    """

    MARGIN = 20          # the drop shadow's room, outside the card
    RADIUS = 18
    PAD_X, PAD_TOP = 30, 74   # from the card edge to the content
    PAD_BOTTOM = 24

    def __init__(self, title, parent=None, width=560):
        super().__init__(parent)
        self._title = title
        self._drag_pos = None
        self._close_hover = False
        theme3.load_fonts()
        self.setWindowTitle(title)
        self.setModal(True)
        self.setObjectName("glass3Dialog")
        self.setFixedWidth(width)
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setStyleSheet("QDialog#glass3Dialog { background: transparent; }"
                           + widgets3.field3_qss())
        self.setMouseTracking(True)

        m = self.MARGIN
        self.body_layout = QVBoxLayout(self)
        self.body_layout.setContentsMargins(m + self.PAD_X, m + self.PAD_TOP,
                                            m + self.PAD_X,
                                            m + self.PAD_BOTTOM)
        self.body_layout.setSpacing(10)

    # --- geometry -----------------------------------------------------------

    def _card_rect(self):
        m = self.MARGIN
        return QRectF(self.rect().adjusted(m, m, -m, -m))

    def _close_rect(self):
        card = self._card_rect()
        return QRectF(card.right() - 44, card.top() + 18, 28, 28)

    def _center_on_primary(self):
        scr = QGuiApplication.primaryScreen()
        if scr is None:
            return
        ag = scr.availableGeometry()
        self.move(ag.x() + (ag.width() - self.width()) // 2,
                  ag.y() + (ag.height() - self.height()) // 2)

    def add_buttons(self, ok_text="OK", cancel_text="Cancel",
                    ok_icon="check", cancel_icon="cross"):
        """The S5 pair, right-aligned. Primary loud, secondary quiet.

        THE LOUD/QUIET DIAL BELONGS HERE and not on a fork: this IS a primary vs
        secondary pair, which is exactly what it is for. (On the mode dialog it
        would have told the artist one of two equal options was disabled -- see
        the note in `design/s4_mode.py`.)
        """
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addStretch(1)
        self.cancel_btn = widgets3.SplitButton(cancel_text, cancel_icon, 0.0)
        self.cancel_btn.clicked.connect(self.reject)
        self.ok_btn = widgets3.SplitButton(ok_text, ok_icon, 1.0)
        self.ok_btn.clicked.connect(self.accept)
        self.ok_btn.setDefault(True)
        row.addWidget(self.cancel_btn)
        row.addWidget(self.ok_btn)
        self.body_layout.addLayout(row)

    # --- painting -----------------------------------------------------------

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        try:
            tok = theme3.TOKENS
            card = self._card_rect()
            _card_shadow(p, card, self.RADIUS)
            controls3.popup_card(p, tok, card, self.RADIUS)
            x = card.left() + self.PAD_X
            ty = card.top() + 38
            mark = icons3.houdini(tok["accent"], 20)
            if mark is not None:
                p.drawPixmap(QRect(int(x), int(ty - 10), 20, 20), mark)
                x += 30
            controls3.text(p, x, ty, self._title,
                           theme3.font(17, QFont.Weight.Bold, 0.3),
                           tok["text"])
            cr = self._close_rect()
            ic = icons3.icon("cross",
                             tok["text"] if self._close_hover
                             else tok["text_dim"], 13, 1.5)
            p.drawPixmap(int(cr.center().x() - 6.5),
                         int(cr.center().y() - 6.5), ic)
        finally:
            p.end()

    # --- mouse (close, and drag-to-move) ------------------------------------

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos = event.position().toPoint()
            if self._close_rect().contains(QPointF(pos)):
                self.reject()
                event.accept()
                return
            self._drag_pos = (event.globalPosition().toPoint()
                              - self.frameGeometry().topLeft())
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        hot = self._close_rect().contains(QPointF(event.position().toPoint()))
        if hot != self._close_hover:
            self._close_hover = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._close_hover:
            self._close_hover = False
            self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)


class ConfigDialog(_Glass3Dialog):
    """The gear Settings popup: where Houdini and RenderMan are installed.

    RESTYLED to 3.0 on 2026-08-31 -- the last of the small dialogs to move off
    the 2.0 ocean theme. It sits below `_Glass3Dialog` in this file for the
    ordinary reason that it now subclasses it.

    THE BEHAVIOUR CONTRACT IS UNCHANGED, and one line of it matters more than
    the rest. `func/app_core.py` (~5987) does:

        dialog = ConfigDialog(self.config, self)
        if dialog.exec(): self.config = dialog.get_config_data(); self.save_config()

    -- so `get_config_data()` returns the WHOLE config, not the two fields. It
    merges the edits onto the full incoming dict, because this dialog exposes two
    keys out of a file that also holds the `deadline` block and
    `analysis_timeout_sec`. Returning only what is on screen was a real bug once:
    saving Settings silently wiped every key the dialog did not show.

    The widget names (`houdini_path_edit`, `renderman_path_btn`, `save_button`
    ...) are kept even though nothing outside the class reads them today. After
    the package split a name deleted from a module does not fail at import -- it
    fails the first time an artist runs that path.
    """

    def __init__(self, current_config, parent=None):
        super().__init__("Configuration", parent, width=640)
        self._current_config = dict(current_config) if current_config else {}
        cfg = current_config or {}

        hint = QLabel("Where Houdini and RenderMan are installed on this machine")
        hint.setObjectName("hint")
        self.body_layout.addWidget(hint)
        self.body_layout.addSpacing(4)

        self.houdini_path_edit = QLineEdit(cfg.get('houdini_path', ''))
        self.houdini_path_btn = widgets3.SplitButton("Browse", "search", 0.0)
        self.body_layout.addLayout(
            self._path_row("Houdini", self.houdini_path_edit,
                           self.houdini_path_btn,
                           "C:\\Program Files\\Side Effects Software\\Houdini 20.5.445"))

        self.renderman_path_edit = QLineEdit(cfg.get('renderman_path', ''))
        self.renderman_path_btn = widgets3.SplitButton("Browse", "search", 0.0)
        self.body_layout.addLayout(
            self._path_row("RenderMan", self.renderman_path_edit,
                           self.renderman_path_btn,
                           "C:\\Program Files\\Pixar\\RenderManForHoudini-26.3"))

        note = QLabel("Leave RenderMan empty if this machine does not have it. "
                      "A scene saved in a different Houdini version still "
                      "renders - the matching install is found from the .hip.")
        note.setObjectName("note")
        note.setWordWrap(True)
        self.body_layout.addWidget(note)
        self.body_layout.addSpacing(6)

        # SAVE / CLOSE, not OK / Cancel: the words the 2.0 dialog used, because
        # they are the words in his muscle memory.
        self.add_buttons(ok_text="Save", cancel_text="Close")
        self.save_button = self.ok_btn
        self.close_button = self.cancel_btn

        self.houdini_path_btn.clicked.connect(self.browse_houdini)
        self.renderman_path_btn.clicked.connect(self.browse_renderman)

        # THE HEIGHT IS MEASURED, NOT TYPED, and that is the fix for a mistake
        # this project has now made three times. A hand-picked number was right
        # the moment it was picked and wrong the moment a line of copy changed:
        # the first build of this dialog was pinned at 324 px and the RenderMan
        # field printed straight through its own label and into the note.
        #
        # `sizeHint()` is trustworthy here only because the width is FIXED --
        # the note wraps, so its height depends on a width, and asking for one
        # before the other is settled gives a number for a layout that will
        # never exist.
        self.adjustSize()
        self.setFixedHeight(self.sizeHint().height())
        self._center_on_primary()

    def _path_row(self, label, edit, button, placeholder):
        """One labelled path field with its Browse button, as a two-line block.

        LABEL ABOVE, FIELD BELOW -- not the 2.0 three-column grid. These are long
        Windows paths; a label column steals width from the only widget on the
        row that needs it, and the field then shows the middle of a path with
        both ends cut off.
        """
        col = QVBoxLayout()
        col.setSpacing(5)
        cap = QLabel(label)
        col.addWidget(cap)
        row = QHBoxLayout()
        row.setSpacing(9)
        edit.setPlaceholderText(placeholder)
        edit.setMinimumHeight(36)
        row.addWidget(edit, 1)
        row.addWidget(button)
        col.addLayout(row)
        return col

    def get_config_data(self):
        # Merge edits onto the full original config so unknown keys survive the
        # round-trip. See the class docstring -- this is load-bearing.
        cfg = dict(self._current_config)
        cfg['houdini_path'] = self.houdini_path_edit.text()
        cfg['renderman_path'] = self.renderman_path_edit.text()
        return cfg

    def browse_houdini(self):
        path = QFileDialog.getExistingDirectory(self, "Select Houdini Dir")
        if path:
            self.houdini_path_edit.setText(path)

    def browse_renderman(self):
        path = QFileDialog.getExistingDirectory(self, "Select RenderMan Dir")
        if path:
            self.renderman_path_edit.setText(path)


class CustomFrameRangeDialog(_Glass3Dialog):
    """The "List of Frames..." picker: a DISCRETE comma-separated frame list for a
    render pass (e.g. 1001,1005,1009,1025,1037). (Class name kept for the split's
    re-export surface; the user-facing feature is "List of Frames". The bounded
    Start-End-Step "Custom Frame Range" is CustomFrameRangeInputDialog below.)

    RESTYLED to 3.0 on 2026-08-31. The API is untouched: same constructor
    signature and the same `get_frame_list()`, which is all `func/app_core.py`
    ever calls (line ~6578: build it, `exec()`, read the getter).
    """

    def __init__(self, current_frame_list="", parent=None):
        super().__init__("List of Frames", parent, width=560)

        hint = QLabel("Enter a list of frames separated by commas")
        hint.setObjectName("hint")
        self.body_layout.addWidget(hint)

        self.frames_edit = QLineEdit(current_frame_list)
        self.frames_edit.setPlaceholderText("1001, 1005, 1009, 1025, 1037, 1044")
        self.frames_edit.setMinimumHeight(36)
        self.body_layout.addWidget(self.frames_edit)

        note = QLabel("Spaces around commas are ignored. Each frame is submitted "
                      "as its own task.")
        note.setObjectName("note")
        note.setWordWrap(True)
        self.body_layout.addWidget(note)
        self.body_layout.addSpacing(6)
        self.add_buttons()
        self.setFixedHeight(266)
        self._center_on_primary()

    def get_frame_list(self):
        """Returns a cleaned comma-separated frame string, or raises ValueError on bad input."""
        raw = self.frames_edit.text().strip()
        if not raw:
            raise ValueError("Frame list cannot be empty.")
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if not parts:
            raise ValueError("No valid frames entered.")
        validated = []
        for p in parts:
            try:
                validated.append(str(int(p)))
            except ValueError:
                raise ValueError(f"'{p}' is not a valid integer frame number.")
        return ",".join(validated)


class CustomFrameRangeInputDialog(_Glass3Dialog):
    """The "Custom Frame Range..." picker: a CONTIGUOUS bounded range for a render
    pass -- Start + End + optional Step (e.g. 1010-1050 or 1010-1050x2). Distinct
    from CustomFrameRangeDialog above, which takes a discrete list of frames.

    RESTYLED to 3.0 on 2026-08-31. Constructor signature and `get_range()` are
    untouched -- `func/app_core.py` (line ~6595) builds it with three positional
    strings, `exec()`s it and reads the getter.
    """

    def __init__(self, start="", end="", step="1", parent=None):
        super().__init__("Custom Frame Range", parent, width=560)

        hint = QLabel("Start and End frame, with an optional Step")
        hint.setObjectName("hint")
        self.body_layout.addWidget(hint)

        row = QHBoxLayout()
        row.setSpacing(9)
        self.start_edit = QLineEdit(str(start))
        self.start_edit.setPlaceholderText("Start")
        self.end_edit = QLineEdit(str(end))
        self.end_edit.setPlaceholderText("End")
        self.step_edit = QLineEdit(str(step) if str(step) else "1")
        self.step_edit.setPlaceholderText("Step")
        self.step_edit.setFixedWidth(84)
        for w in (self.start_edit, self.end_edit, self.step_edit):
            w.setMinimumHeight(36)
            w.setAlignment(Qt.AlignCenter)
        # THE SEPARATORS ARE DRAWN AS TEXT, and they are ASCII "-" and "x" --
        # the same two characters the app writes into a frame-range string. A
        # typographic dash or a multiplication sign would look better and would
        # stop matching what the field beside it produces.
        dash, exx = QLabel("-"), QLabel("x")
        for lbl in (dash, exx):
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setFixedWidth(14)
        row.addWidget(self.start_edit, 1)
        row.addWidget(dash)
        row.addWidget(self.end_edit, 1)
        row.addWidget(exx)
        row.addWidget(self.step_edit)
        self.body_layout.addLayout(row)

        note = QLabel("Step defaults to 1.  Example: 1010-1050x2 renders every "
                      "2nd frame.")
        note.setObjectName("note")
        note.setWordWrap(True)
        self.body_layout.addWidget(note)
        self.body_layout.addSpacing(6)
        self.add_buttons()
        self.setFixedHeight(266)
        self._center_on_primary()

    def get_range(self):
        """Returns (start, end, step) as ints, or raises ValueError on bad input."""
        s_raw = self.start_edit.text().strip()
        e_raw = self.end_edit.text().strip()
        st_raw = self.step_edit.text().strip() or "1"
        if not s_raw or not e_raw:
            raise ValueError("Please enter both Start and End frames.")
        try:
            start = int(s_raw)
            end = int(e_raw)
            step = int(float(st_raw))
        except ValueError:
            raise ValueError("Start, End and Step must be whole numbers.")
        if start <= 0 or end <= 0 or step <= 0:
            raise ValueError("Start, End and Step must be positive.")
        if start > end:
            raise ValueError("Start frame must be less than or equal to End frame.")
        return start, end, step


#: The app's label blue (== app_core.PASS_HIGHLIGHT_BLUE). Shot headers and the
#: RenderMan renderer-coding on the jobs list use it, so this popup, the passes
#: table and the splash all speak the same blue.
_LABEL_BLUE = "#60A5E5"


class _JobsList(QWidget):
    """The painted body of the Jobs-Submitted dialog (design "D09").

    A shot header in the label blue, then one renderer-coded row per layer: a
    soft scrim + dot tinted by renderer (Karma orange / RenderMan blue), the
    layer name, the renderer, and the frame-mode tag pill. Painted rather than a
    stack of QLabels so the scrim, dot and pill match the approved design
    exactly; the QScrollArea it sits in handles any overflow.
    """

    HEADER_H = 26
    ROW_H = 28
    GROUP_GAP = 12
    TOP = 16
    BOTTOM = 8

    def __init__(self, groups, parent=None):
        super().__init__(parent)
        self._groups = groups
        self.setStyleSheet("background: transparent;")

    def total_height(self):
        h = self.TOP + self.BOTTOM
        for _shot, rows in self._groups:
            h += self.HEADER_H + len(rows) * self.ROW_H + self.GROUP_GAP
        return int(h)

    def _tag(self, p, tok, right, cy, mode):
        """The frame-mode pill, anchored at `right`. Orange, quiet for FFR."""
        mode = str(mode or "")
        if not mode:
            return 0
        quiet = mode.upper() == "FFR"
        col = (tok["text_dim"] if quiet
               else paint3.lift(tok["accent"], tok["white"], 0.45))
        f = theme3.font(9.5, QFont.Weight.Bold, 0.6)
        w = QFontMetrics(f).horizontalAdvance(mode) + 18
        r = QRectF(right - w, cy - 9, w, 18)
        path = paint3.rounded(r, 9)
        fill = QColor(tok["accent"]); fill.setAlpha(15 if quiet else 40)
        p.fillPath(path, fill)
        edge = QColor(tok["accent"]); edge.setAlpha(70 if quiet else 150)
        p.strokePath(path, QPen(edge, 1.0))
        p.setFont(f)
        p.setPen(QColor(col))
        p.drawText(r.toRect(), Qt.AlignCenter, mode)
        return w

    def paintEvent(self, event):
        tok = theme3.TOKENS
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        try:
            W = self.width()
            left, right = 6, W - 6
            y = self.TOP + 8
            for shot, rows in self._groups:
                hf = theme3.font(12.5, QFont.Weight.Bold)
                p.setFont(hf)
                p.setPen(QColor(_LABEL_BLUE))
                p.drawText(int(left), int(y), shot)
                adv = QFontMetrics(hf).horizontalAdvance(shot)
                cf = theme3.font(10.5, QFont.Weight.Bold)
                p.setFont(cf)
                p.setPen(QColor(tok["text_faint"]))
                p.drawText(int(left + adv + 8), int(y), "[%d]" % len(rows))
                y += self.HEADER_H
                for layer, rend, mode in rows:
                    cy = y - 3
                    col = tok["accent"] if rend == "Karma" else _LABEL_BLUE
                    band = QRectF(left, cy - 12, right - left, 24)
                    scrim = QColor(col)
                    scrim.setAlpha(16)
                    p.fillPath(paint3.rounded(band, 7), scrim)
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(col))
                    p.drawEllipse(QPointF(left + 15, cy), 3.2, 3.2)
                    tag_w = self._tag(p, tok, right, cy, mode)
                    rf = theme3.font(10.5, QFont.Weight.DemiBold)
                    rlbl = rend if rend and rend != "unknown" else ""
                    rlw = QFontMetrics(rf).horizontalAdvance(rlbl)
                    rlbl_x = right - tag_w - 14 - rlw
                    if rlbl:
                        p.setFont(rf)
                        p.setPen(QColor(col))
                        p.drawText(int(rlbl_x), int(cy + 4), rlbl)
                    name_x = left + 28
                    right_lim = (rlbl_x if rlbl else right - tag_w - 14) - 12
                    nf = theme3.font(12, QFont.Weight.Medium)
                    p.setFont(nf)
                    p.setPen(QColor(tok["text"]))
                    avail = max(30, int(right_lim - name_x))
                    p.drawText(int(name_x), int(cy + 4),
                               QFontMetrics(nf).elidedText(layer, Qt.ElideRight,
                                                           avail))
                    y += self.ROW_H
                y += self.GROUP_GAP
        finally:
            p.end()


class ThemedMessageDialog(_Glass3Dialog):
    """The Deadline-submission summary (design "D09"): jobs GROUPED BY SHOT, each
    layer row colour-coded by RENDERER (Karma orange / RenderMan blue) with its
    frame-mode tag (FFR / FML / LOF / CFR). `jobs` is a list of dicts -- the rich
    form is {'shot','layer','renderer','mode','name'}; a bare {'name','mode'}
    (or a plain string) still works, with shot/layer parsed from a 'SHOT__layer'
    name and the renderer inferred.

    RESTYLED to 3.0 on 2026-08-31. It keeps the constructor
    `(parent, title, jobs, batch_name=None)` that `func/app_core.py` calls at
    line ~4114, and it is still the thing that replaced the native Windows
    MessageBox.

    THE MODE TAG IS ORANGE NOW, AND THAT IS MEANING RATHER THAN PALETTE. On
    this screen family orange says "live / not the default": FFR is the plain
    full range, so it is quiet, and FML / LOF / CFR are per-pass overrides the
    artist deliberately set -- exactly the rows worth spotting in a list of
    twenty submitted jobs.
    """

    def __init__(self, parent, title, jobs, batch_name=None):
        jobs = list(jobs or [])
        super().__init__(title, parent, width=660)
        tok = theme3.TOKENS

        groups = self._group_by_shot(jobs)
        n_shots = len(groups)
        summary = QLabel("Successfully submitted %d job%s across %d shot%s"
                         % (len(jobs), "" if len(jobs) == 1 else "s",
                            n_shots, "" if n_shots == 1 else "s"))
        summary.setObjectName("hint")
        self.body_layout.addWidget(summary)
        if batch_name:
            batch = QLabel("Batch:  %s" % batch_name)
            batch.setObjectName("note")
            self.body_layout.addWidget(batch)
        self.body_layout.addSpacing(4)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        # THE SCROLLBAR HAD TO BE STYLED TOO. Left native it renders as a pale
        # grey Windows bar down the right edge of a near-black card -- the one
        # 2.0 artefact left on the whole popup, and the kind of thing only a
        # screenshot shows.
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollBar:vertical { background: transparent; width: 8px;"
            " margin: 2px 0 2px 0; }"
            "QScrollBar::handle:vertical { background: %s; border-radius: 4px;"
            " min-height: 30px; }"
            "QScrollBar::handle:vertical:hover { background: %s; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {"
            " height: 0px; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {"
            " background: transparent; }"
            % (tok["line"],
               paint3.mix(tok["line"], tok["accent"], 0.55).name()))
        scroll.viewport().setStyleSheet("background: transparent;")
        # THE LIST IS SIZED BY WHAT IS IN IT, capped. With a maximum only, five
        # jobs got the same 300 px the cap allows and the dialog wore a dead
        # band across its bottom half -- the same mistake the mode-dialog design
        # round made at 880x470 and had to undo. Rows are measured, not counted:
        # a hand-typed row height is wrong the moment the font changes.
        # D09: jobs GROUPED BY SHOT, each layer row colour-coded by RENDERER.
        # One painted widget draws the rows (see _JobsList); the scroll area
        # sizes it and shows a scrollbar only when it genuinely overflows.
        self._list = _JobsList(groups)
        list_h = self._list.total_height()
        self._list.setMinimumHeight(list_h)
        # Sized by what is in it, capped -- no dead band under a short list, a
        # scrollbar only when the content is taller than the cap. Measured, not
        # counted: it stays right when a font or the shot count changes.
        scroll.setFixedHeight(int(min(340, list_h + 6)))
        scroll.setWidget(self._list)
        self.body_layout.addWidget(scroll)

        self.body_layout.addSpacing(8)
        row = QHBoxLayout()
        row.addStretch(1)
        # ONE BUTTON, AND IT IS NOT A FORK. There is nothing to cancel -- the
        # jobs are already on the farm -- so a Cancel beside it would offer to
        # undo something that cannot be undone.
        self.ok_btn = widgets3.SplitButton("Done", "check", 1.0)
        self.ok_btn.clicked.connect(self.accept)
        self.ok_btn.setDefault(True)
        row.addWidget(self.ok_btn)
        self.body_layout.addLayout(row)

        # LET QT ADD IT UP. Every child now has a real height, so `adjustSize`
        # produces the exact card the content needs -- and it keeps producing
        # the right one when a string or a font changes, which a hand-counted
        # constant would not.
        self.adjustSize()
        self.setFixedHeight(self.height())
        self._center_on_primary()

    @staticmethod
    def _group_by_shot(jobs):
        """Order-preserving grouping of the submitted jobs by SHOT.

        Rich jobs carry {'shot','layer','renderer','mode'}; a bare {'name','mode'}
        (or a plain string) still works -- shot/layer are parsed from a
        'SHOT__layer' name and the renderer inferred from a 'karma' prefix. So an
        older caller that only passes name+mode still renders correctly.
        """
        order, by = [], {}
        for job in jobs:
            if isinstance(job, dict):
                name = str(job.get("name", ""))
                shot = str(job.get("shot") or "").strip()
                layer = str(job.get("layer") or job.get("rop") or "").strip()
                rend = str(job.get("renderer") or "").strip()
                mode = str(job.get("mode") or "")
            else:
                name, shot, layer, rend, mode = str(job), "", "", "", ""
            if not shot or not layer:
                if "__" in name:
                    sp, _, rest = name.partition("__")
                    shot = shot or sp
                    layer = layer or rest
                else:
                    shot = shot or "Submitted"
                    layer = layer or name
            if not rend or rend == "unknown":
                rend = "Karma" if layer.lower().startswith("karma") else "RenderMan"
            if shot not in by:
                by[shot] = []
                order.append(shot)
            by[shot].append((layer, rend, mode))
        return [(s, by[s]) for s in order]

    # The card, the header, the close mark, the drag and the hover all come
    # from `_Glass3Dialog`. The 2.0 version of this class carried its own copy
    # of every one of them, which is how two dialogs meant to look identical end
    # up two shades apart.


class ThemedWarningDialog(_Glass3Dialog):
    """A small 3.0 warning popup: title + a message paragraph + one OK button.

    ADDED 2026-09-03. It replaces the plain native `QMessageBox.warning` the
    pool guard used, so a blocked launch is refused in the app's own look rather
    than a grey Windows box. It sits on the same `_Glass3Dialog` shell every
    other 3.0 popup uses, so the card, header, close mark and drag are shared.

    Use `ThemedWarningDialog.warn(parent, title, message)` -- it builds, shows
    modally and returns, matching how `QMessageBox.warning` was called.
    """

    def __init__(self, parent, title, message, width=600):
        super().__init__(title, parent, width=width)
        tok = theme3.TOKENS
        msg = QLabel(str(message))
        msg.setWordWrap(True)
        msg.setStyleSheet(
            "color: %s; font-size: 13px; background: transparent; border: none;"
            % tok["text"])
        self.body_layout.addWidget(msg)
        self.body_layout.addSpacing(8)
        row = QHBoxLayout()
        row.addStretch(1)
        # ONE button: a warning is acknowledged, not chosen between.
        self.ok_btn = widgets3.SplitButton("OK", "check", 1.0)
        self.ok_btn.clicked.connect(self.accept)
        self.ok_btn.setDefault(True)
        row.addWidget(self.ok_btn)
        self.body_layout.addLayout(row)
        self.adjustSize()
        self.setFixedHeight(self.height())
        self._center_on_primary()

    @staticmethod
    def warn(parent, title, message):
        dlg = ThemedWarningDialog(parent, title, message)
        return dlg.exec()
