"""ui/shared/widgets3.py

The 3.0 controls as real Qt widgets: the S5 split button and the S5 tab bar.

WHY THESE ARE QPainter WIDGETS AND NOT QSS. Qt stylesheets have no additive
blending and cannot draw outside a widget's own rectangle -- and on this design
the light spilling PAST the border is the whole effect. So every lit control
paints itself. See `[[project-additive-light-cannot-be-qss]]`.

WHY THEY SUBCLASS THE ORIGINAL CLASSES. `SplitButton` is a QPushButton and
`SplitTabBar` is a QTabBar, so every existing call site keeps working untouched:
`.clicked.connect(...)`, `.setEnabled(...)`, `.setText(...)`, `addTab(...)`,
`currentChanged`, the lot. That matters more than usual here, because the code
that wires these buttons lives in `func/app_core.py` -- which is also the live
render and Deadline submission path, and is not somewhere to be refactoring.

ASCII-only source. hou / pxr are never imported here.
"""

from PySide6.QtCore import Qt, QRectF, QSize
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QPushButton, QTabBar

from ui.shared import controls3 as c3
from ui.shared import icons3
from ui.shared import paint3 as paint
from ui.shared import theme3

#: The two sizes the screen uses: a 34 px tab and a 40 px action button. Both
#: are the SAME control -- the S5 icon block is keyed to the height (x1.05), so
#: a tab and an action read as one button at two sizes rather than as two
#: different widgets. Spelling the block as a constant is what breaks that.
TAB_H = 34
ACTION_H = 40


class SplitButton(QPushButton):
    """One S5 SPLIT button: colour icon block, hairline, label on glass.

    `primary` is the loud/quiet axis, 0..1 -- above 0.45 the button is lit. It
    is a dial and not a style name because the SELECTED tab, the PRIMARY action
    and a hovered secondary are the same button at different gains; giving each
    its own style is how a screen stops reading as one interface.
    """

    def __init__(self, text="", icon_name="play", primary=0.0, height=ACTION_H,
                 reverse=False, bold=False, parent=None):
        super().__init__(text, parent)
        self._icon_name = icon_name
        self._primary = float(primary)
        self._reverse = bool(reverse)
        # BOLD label (Harshal 2026-09-10, All / None buttons): a per-instance
        # opt-in, so only the buttons that ask for it go heavy. _font() feeds
        # s5_width + sizeHint too, so the button re-sizes to the bolder text.
        self._bold = bool(bold)
        self._h = int(height)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFlat(True)
        # NEUTRALISE THE APP-WIDE QSS. The 2.0 stylesheet still styles every
        # QPushButton; without this the style engine paints a pill UNDER the
        # hand-painted button and the corners show through as aqua crescents.
        self.setStyleSheet(
            "QPushButton { background: transparent; border: none; padding: 0px; "
            "outline: none; } QPushButton:focus { border: none; outline: none; }")
        self.setAttribute(Qt.WA_Hover, True)
        self._sync_size()

    # -- geometry --------------------------------------------------------------
    def _font(self):
        return theme3.font(13,
                           QFont.Weight.Bold if self._bold else QFont.Weight.DemiBold,
                           0.4)

    def _sync_size(self):
        w = c3.s5_width(self.text(), self._font(), self._h)
        self.setFixedSize(int(round(w)), self._h)

    def sizeHint(self):
        return QSize(int(round(c3.s5_width(self.text(), self._font(), self._h))),
                     self._h)

    def setText(self, text):
        super().setText(text)
        self._sync_size()

    # -- state -----------------------------------------------------------------
    def set_primary(self, value):
        value = float(value)
        if value != self._primary:
            self._primary = value
            self.update()

    def primary(self):
        return self._primary

    def set_icon_name(self, name):
        if name != self._icon_name:
            self._icon_name = name
            self.update()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    # -- painting --------------------------------------------------------------
    def paintEvent(self, event):
        tok = theme3.TOKENS
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        try:
            gain = self._primary
            if not self.isEnabled():
                # DISABLED IS DIMMER, NOT GREY. A grey button on this palette
                # reads as a different widget; the same button at a low gain
                # reads as the same button, switched off.
                gain = 0.0
            elif self.underMouse() and gain <= 0.45:
                # A quiet button warms toward lit on hover, but never crosses
                # 0.45 -- crossing it would make a hovered secondary look
                # exactly like the primary action beside it.
                gain = 0.40
            c3.s5_split(p, tok, QRectF(0.5, 0.5,
                                       self.width() - 1, self.height() - 1),
                        self.text(), self._icon_name, self._font(),
                        primary=gain, reverse=self._reverse)
            if not self.isEnabled():
                # one flat scrim, so a disabled control cannot be clicked by eye
                p.fillRect(self.rect(), QColor(13, 16, 20, 130))
        finally:
            p.end()


class SplitTabBar(QTabBar):
    """The Analyze / Render Passes tabs, drawn as S5 SPLIT buttons.

    A CUSTOM QTabBar RATHER THAN A REPLACEMENT WIDGET: `func/app_core.py` builds
    the screen with `QTabWidget.addTab(...)` and reads `currentChanged`, and
    every one of those call sites keeps working if only the BAR is swapped.
    Rebuilding the tab system as a button row would have meant touching the
    render path to change a colour.
    """

    #: Which icon each tab carries, by tab text. A tab whose label is not listed
    #: falls back to the search mark rather than drawing nothing.
    ICONS = {"Analyze": "search", "Render Passes": "layers"}

    GAP = 10        # the approved spacing between tabs
    LEFT = 24       # ... and the inset the strip starts at

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDrawBase(False)
        self.setExpanding(False)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setStyleSheet("QTabBar { background: transparent; border: none; }"
                           "QTabBar::tab { background: transparent; border: none; }")
        self.setAttribute(Qt.WA_Hover, True)

    def _font(self):
        return theme3.font(13, QFont.Weight.DemiBold, 0.4)

    def tabSizeHint(self, index):
        """The S5 width, plus the gap, plus the strip inset on the first tab.

        A CUSTOM-PAINTED CONTROL NEEDS A MATCHING sizeHint or it is drawn into a
        box the layout sized for something else -- the exact trap that clipped
        the `[N]` count off the Screen 2 hip header. The gap is carried in the
        hint rather than as a stylesheet margin so the paint and the hit-testing
        agree about where a tab ends.
        """
        w = c3.s5_width(self.tabText(index), self._font(), TAB_H) + self.GAP
        if index == 0:
            w += self.LEFT
        return QSize(int(round(w)), TAB_H)

    def _tab_body(self, index):
        """The rectangle the button is PAINTED in -- the tab rect minus the gap
        (and minus the leading inset on tab 0) that `tabSizeHint` added."""
        r = QRectF(self.tabRect(index))
        left = r.left() + (self.LEFT if index == 0 else 0)
        return QRectF(left + 0.5, r.top() + 0.5,
                      r.width() - (self.LEFT if index == 0 else 0)
                      - self.GAP - 1, TAB_H - 1)

    def paintEvent(self, event):
        tok = theme3.TOKENS
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        try:
            cur = self.currentIndex()
            hover = self.tabAt(self.mapFromGlobal(self.cursor().pos()))
            for i in range(self.count()):
                label = self.tabText(i)
                gain = 1.0 if i == cur else (0.40 if i == hover else 0.0)
                c3.s5_split(p, tok, self._tab_body(i), label,
                            self.ICONS.get(label, "search"), self._font(),
                            primary=gain)
        finally:
            p.end()


class GearButton(QPushButton):
    """The settings cog, drawn in the accent -- not a loaded PNG.

    The 2.0 build built this from a bitmap and a QSS hover gradient. Drawn, it
    follows the palette for free and cannot go missing in the frozen exe.
    """

    def __init__(self, size=30, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFlat(True)
        self.setStyleSheet(
            "QPushButton { background: transparent; border: none; padding: 0px; "
            "outline: none; } QPushButton:focus { border: none; outline: none; }")
        self.setAttribute(Qt.WA_Hover, True)

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        tok = theme3.TOKENS
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        try:
            cx, cy = self.width() / 2.0, self.height() / 2.0
            colour = tok["accent"]
            if self.underMouse():
                # lifted toward the LIGHT colour, not toward pure white -- on an
                # orange palette a hover ramping to #FFFFFF goes chalky
                colour = paint.lift(tok["accent"], tok["white"], 0.40)
                paint.bloom(p, self.rect().center(), self.width() * 0.9,
                            tok["accent"], 0.22, squash=0.9)
            c3.gear(p, tok, cx, cy, 10.5, colour)
        finally:
            p.end()


def label_blue(tok=None):
    """The 3.0 label colour: the palette blue lifted toward white.

    **BLUE = LABEL, ORANGE = STATE.** Harshal's rule from the Screen 2 round,
    and it is what keeps the interface readable: blue paints the things that
    NAME something -- column headers, a scene name, a count -- and orange is
    left to mean live / user-modified / running. Paint a header orange and the
    screen stops being able to say "this one is different".
    """
    tok = tok or theme3.TOKENS
    return paint.lift(tok["blue"], tok["text"], 0.55)


#: The horizontal padding `table3_qss` puts inside every cell.
#:
#: EXPORTED BECAUSE A sizeHint HAS TO KNOW IT. `resizeColumnToContents` sizes a
#: column from the delegate's hint, and a hint that ignores the stylesheet's
#: padding produces a column too narrow for the text it will actually render --
#: which showed up as a pass called "char...auty". Anything that measures a cell
#: must add this; `PassStatusDelegate.sizeHint` does.
TABLE_ITEM_PAD_X = 14


def table3_qss(tok=None, item_color=True):
    """The 3.0 data-table skin: queue table, and any list that follows it.

    Uppercase headers in LABEL BLUE, hairline row dividers, a low-alpha ORANGE
    selection (selection is a state), no grid. Sits on the card tone so it reads
    as a surface on the flat window ground rather than as a hole in it.

    ROW TEXT IS PURE WHITE, not the dimmed secondary. Harshal, 2026-08-30:
    *"make this text pure white color"*, which is his standing palette rule --
    *"wherever we have white text make them pure white"*. The hierarchy is
    carried by the BLUE headers and the status capsule instead of by dimming the
    data, which is the right way round: the scene name is the thing an artist
    reads.
    """
    tok = tok or theme3.TOKENS
    # 0.10, NOT 0.15. Rendered and looked at: a 15% orange laid across a full
    # table row on a near-black card reads as a SOLID BROWN BAR, not as a tint --
    # a wide uniform fill carries far more weight than the same colour in a
    # small control, and white text on it makes it look heavier still.
    # HALVED ON 2026-09-01, BECAUSE QT APPLIES EACH OF THESE TWICE.
    #
    # These used to be 26 and 14 -- the numbers Harshal actually tuned. But a
    # view resolves the `::item` pseudo-element BOTH in `PE_PanelItemViewRow`
    # and in `CE_ItemViewItem`, so each wash was laid down twice and the
    # SELECTED row rendered at an effective ~19%: heavier than the 15% he had
    # already rejected with *"a 15% orange laid across a full table row reads
    # as a SOLID BROWN BAR"*. The comment ABOVE promising 0.10 was describing
    # the source, not the screen.
    #
    # MEASURED, on a PLAIN QTableWidget carrying nothing but this stylesheet,
    # so it is the sheet and not any delegate: card (21,24,29) + one wash =
    # (44,30,27), + two = (66,36,25), and the table rendered (66,37,25).
    # Hover measured the same way: (46,31,26) against a two-wash (46,31,27).
    # Knocking the `::item:selected` BACKGROUND out entirely gave the bare card,
    # which is what proves both applications come from this one rule rather
    # than from a second colour somewhere else.
    #
    # 13 and 7 are the halves that make the RENDERED result the intended 26 and
    # 14: 1-(1-13/255)^2 = 25.3/255, 1-(1-7/255)^2 = 13.8/255.
    #
    # SO DO NOT "RESTORE" THESE TO 26 AND 14. If a future Qt stops
    # double-applying, the rows go pale and THAT is the signal to double them
    # back -- check with the plain-table measurement above, never by eye.
    sel = QColor(tok["accent"])
    sel.setAlpha(13)
    hov = QColor(tok["accent"])
    hov.setAlpha(7)
    # THE VIEW-LEVEL SELECTION COLOUR IS TRANSPARENT ON PURPOSE. Qt applies BOTH
    # `selection-background-color` on the view AND `::item:selected`, and the two
    # COMPOSITE -- so the same alpha spelled in both places lands at roughly
    # double, and a 15% orange tint rendered as a solid brown bar across the row.
    # Rendered and looked at, not reasoned about. One rule owns the selection.
    # `item_color=False` OMITS the per-item colour, and it is the only way to
    # let a table colour its own cells.
    #
    # MEASURED, NOT REASONED ABOUT. A stylesheet's `::item { color: ... }` beats
    # the model's ForegroundRole, so in the render-job window every
    # `status_item.setForeground(...)` -- orange Rendering, green Done, red
    # Terminated -- came out plain white and three different states read as
    # three identical rows. `_PassesForegroundDelegate` was tried first (it
    # copies ForegroundRole into the option palette) and DID NOT FIX IT: Qt's
    # stylesheet style re-applies its own rule inside drawControl, after the
    # delegate has had its say. Not specifying the colour is what works.
    #
    # The view-level `color` below is the fallback, so a table that opts out
    # still shows plain cells in pure white.
    item_col = "            color: {text};\n" if item_color else ""
    return ("""
        QTableWidget, QTreeWidget {{
            background-color: {card};
            color: {text};
            border: 1px solid {line};
            border-radius: 12px;
            gridline-color: transparent;
            selection-background-color: transparent;
            selection-color: {text};
            outline: 0;
        }}
        QTableWidget::item, QTreeWidget::item {{
            background-color: transparent;
""" + item_col + """            border: none;
            border-bottom: 1px solid {line};
            padding: 0px {padx}px;
        }}
        QTableWidget::item:hover {{ background-color: rgba({sr},{sg},{sb},{ha}); }}
        QTableWidget::item:selected, QTreeWidget::item:selected {{
            background-color: rgba({sr},{sg},{sb},{sa});
            color: {text};
        }}
        QHeaderView::section {{
            background-color: {panel};
            color: {blue};
            border: none;
            border-right: 1px solid {line};
            border-bottom: 1px solid {line};
            padding: 10px 14px;
            font-weight: 700;
            font-size: 10px;
            letter-spacing: 0.8px;
        }}
        QHeaderView::section:last {{ border-right: none; }}
        QTableCornerButton::section {{ background: {panel}; border: none; }}
    """).format(card=tok["card"], line=tok["line"], panel=tok["panel"],
               padx=TABLE_ITEM_PAD_X,
               text=tok["text"], dim=tok["text_dim"], blue=label_blue(tok),
               sr=sel.red(), sg=sel.green(), sb=sel.blue(),
               sa=round(sel.alphaF(), 3), ha=round(hov.alphaF(), 3))


def log_console_qss(tok=None):
    """The analysis log surface -- same card tone as the tables.

    The log's own LEVEL colours (warn amber, error red, ok green) are set inline
    per line by `update_log_console`; this is only the panel it sits on.
    """
    tok = tok or theme3.TOKENS
    return """
        QTextEdit {{
            font-family: "Montserrat", "Segoe UI", sans-serif;
            font-size: 13px;
            background-color: {card};
            color: {dim};
            border: 1px solid {line};
            border-radius: 12px;
            padding: 8px 10px;
            selection-background-color: {accent};
            selection-color: {text};
        }}
    """.format(card=tok["card"], line=tok["line"], dim=tok["text_dim"],
               accent=tok["accent"], text=tok["text"])


def field3_qss(tok=None):
    """Text inputs and their labels, on a 3.0 popup card.

    A FIELD IS THE ONE CONTROL QSS CAN STILL DO HONESTLY. It has no glow outside
    its own rectangle -- it is a recessed box with a border that lights up on
    focus, and every part of that is expressible. So these stay real
    `QLineEdit`s rather than becoming painted widgets: the caret, selection,
    clipboard, undo and IME all keep working for free, and none of that is worth
    re-implementing for a rounded rectangle.

    THE FOCUS RING IS THE ACCENT, and it is the only orange in the popup besides
    the primary button. On this palette orange means "live / you changed this",
    and the field you are typing in is exactly that.
    """
    tok = tok or theme3.TOKENS
    return """
        QLabel {{
            font-family: "Montserrat", "Segoe UI", sans-serif;
            background: transparent;
            color: {dim};
            font-size: 12px;
        }}
        QLabel#hint {{ color: {text}; font-size: 13px; font-weight: 600; }}
        QLabel#note {{ color: {note}; font-size: 11px; }}
        QLineEdit {{
            font-family: "Montserrat", "Segoe UI", sans-serif;
            font-size: 13px;
            font-weight: 600;
            background-color: {field};
            color: {text};
            border: 1px solid {line};
            border-radius: 9px;
            padding: 7px 10px;
            selection-background-color: {accent};
            selection-color: {text};
        }}
        QLineEdit:hover {{ border: 1px solid {hover}; }}
        QLineEdit:focus {{ border: 1px solid {accent}; }}
        QLineEdit::placeholder {{ color: {off}; }}
    """.format(field=tok["field"], line=tok["line"], text=tok["text"],
               # THE QUIET LINES ARE LIFTED, and it is a readability fix rather
               # than taste. `text_faint` and `text_dim` are tuned to sit on a
               # near-black CARD; a popup card carries a clipped aurora, and
               # against the lit part of it the tip line was very nearly
               # invisible in the first render. The same lesson the drop
               # block's sub-line already carries -- lift toward the paper.
               dim=paint.mix(tok["text_dim"], tok["white"], 0.20).name(),
               note=paint.mix(tok["text_faint"], tok["white"], 0.42).name(),
               off=paint.mix(tok["text_off"], tok["white"], 0.28).name(),
               accent=tok["accent"],
               hover=paint.mix(tok["line"], tok["accent"], 0.45).name())


def status3(tok=None):
    """The states a render row can be in, as colours. ONE MAP, APP-WIDE.

    Before this the same five meanings were spelled as loose hex literals in
    three files -- `#ff6b6b` here, `#7bd88f` there, `accent_error` somewhere else
    -- so "failed" was three different reds depending on which window an artist
    happened to be looking at. A meaning that has no single definition drifts.

    FAILED IS NOT A RED NEAR THE ACCENT. On this palette the accent is a hot
    orange, so an orange-red would read as "running, but more so". #FF4B5C sits
    far enough round the wheel to be a different WORD, not a louder one.
    """
    tok = tok or theme3.TOKENS
    return {
        "waiting": tok["text_faint"],
        "queued": tok["text_faint"],
        "running": tok["accent"],
        "rendering": tok["accent"],
        "done": tok["ok"],
        "failed": "#FF4B5C",
        "cancelled": "#FF4B5C",
        "warn": "#FFB020",
        "info": label_blue(tok),
    }


def scroll3_qss(tok=None):
    """A scroll area and its bar, on a 3.0 card.

    LEFT NATIVE THIS IS THE ONE THING THAT GIVES A POPUP AWAY. A Windows
    scrollbar is a pale grey column, and against a near-black card it is the
    brightest object on screen -- it was the last 2.0 artefact on the Deadline
    submit popup and only a screenshot showed it. Extracted here from that
    dialog so the next scrolling surface cannot repeat it.
    """
    tok = tok or theme3.TOKENS
    return ("QScrollArea { background: transparent; border: none; }"
            "QScrollBar:vertical { background: transparent; width: 8px;"
            " margin: 2px 0 2px 0; }"
            "QScrollBar::handle:vertical { background: %s; border-radius: 4px;"
            " min-height: 30px; }"
            "QScrollBar::handle:vertical:hover { background: %s; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {"
            " height: 0px; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {"
            " background: transparent; }"
            % (tok["line"], paint.mix(tok["line"], tok["accent"], 0.55).name()))


def check3_qss(tok=None):
    """Check boxes on a 3.0 card.

    A FILLED ACCENT BLOCK, NOT A TICK GLYPH, and that is a deliberate choice
    rather than a shortcut. Qt's QSS `url()` cannot load a `data:` URI (it fails
    SILENTLY -- this project lost an afternoon to it once), so a tick has to be a
    real file in `res/app.qrc`, which means a new asset, a `pyside6-rcc` run and
    a build-order dependency. A filled block needs none of that AND it is already
    the language of this interface: every S5 button says "on" with exactly the
    same shape in exactly the same orange.

    The CHECKED label goes bold as well as coloured. Weight survives being small
    and being looked at sideways; a colour change on its own does not.
    (`QCheckBox:checked { font-weight }` does NOT work in Qt -- the label keeps
    the base weight -- so anything needing that must drive it from a
    `stateChanged` handler with `setFont`.)
    """
    tok = tok or theme3.TOKENS
    return """
        QCheckBox {{
            font-family: "Montserrat", "Segoe UI", sans-serif;
            font-size: 12px;
            color: {dim};
            background: transparent;
            spacing: 9px;
            padding: 2px 0px;
        }}
        QCheckBox:checked {{ color: {text}; }}
        QCheckBox::indicator {{
            width: 15px; height: 15px;
            border-radius: 5px;
            border: 1px solid {line};
            background-color: {field};
        }}
        QCheckBox::indicator:hover {{ border: 1px solid {hover}; }}
        QCheckBox::indicator:checked {{
            background-color: {accent};
            border: 1px solid {accent};
        }}
        QCheckBox::indicator:disabled {{ border: 1px solid {line};
            background-color: {panel}; }}
    """.format(line=tok["line"], field=tok["field"], panel=tok["panel"],
               accent=tok["accent"], text=tok["text"],
               dim=paint.mix(tok["text_dim"], tok["white"], 0.20).name(),
               hover=paint.mix(tok["line"], tok["accent"], 0.45).name())


def credit_label_style(tok=None):
    """QSS for the bottom-left credit line.

    Plain type on a flat ground is the one thing on this screen that a
    stylesheet CAN express honestly, so it stays a styled QLabel.
    """
    tok = tok or theme3.TOKENS
    return ("background: transparent; color: %s; letter-spacing: 0.6px;"
            % tok["text_faint"])
