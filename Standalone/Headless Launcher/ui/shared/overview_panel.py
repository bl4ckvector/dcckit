"""ui/shared/overview_panel.py

The bottom SUBMISSION OVERVIEW panel (Harshal 2026-09-10, "Style 2"). It fills
the space between the passes table and the window bottom with a live, at-a-glance
summary of what WILL be submitted -- computed from the ENABLED passes only -- so
the artist can sanity-check before Launch.

Layout (compact, ~138 px tall):
  row 1  : up to 8 stat blocks inline (label small-caps + value)
  row 2  : a NEEDS ATTENTION banner (red) OR a "Ready to submit" note (green),
           with the Launch Render button pinned to its right, on the same row
  footer : "N passes selected" (left). The developer credit is the shared
           window-bottom label, NOT drawn here, so it never shifts on tab switch.

The RenderApp computes the data (`_compute_submission_overview`) and pushes it in
via `set_data`; the panel just draws. It HOSTS the app's real launch_button (a
SplitButton) so the existing render wiring is untouched -- it is reparented in
and positioned in resizeEvent.

Pure PySide6 + theme3; no hou, ASCII source.
"""

from PySide6.QtWidgets import QWidget
from PySide6.QtGui import (
    QPainter, QColor, QFont, QPen, QFontMetrics, QPainterPath,
)
from PySide6.QtCore import Qt, QRectF, QPointF

from . import theme3 as _theme3

# blue that matches the tool (app_core.PASS_HIGHLIGHT_BLUE == #60a5e5)
_BLUE = "#60A5E5"
_RED = "#FF5A47"
# amber = the WARNING colour (Harshal 2026-09-10): the banner is a warning, not
# an error, so the red box is gone and the label reads amber. volcanic_ash amber.
_AMBER = "#FF8A2B"
_INK = "#060607"


def _role_color(role):
    tok = _theme3.TOKENS
    return {
        "blue":  _BLUE,
        "white": tok["text"],
        "orange": tok["accent"],
        "red":   _RED,
        "dim":   tok["text_dim"],
    }.get(role, tok["text"])


class SubmissionOverviewPanel(QWidget):
    PANEL_H = 138
    LAUNCH_W = 190
    LAUNCH_H = 44

    def __init__(self, launch_button, parent=None):
        super().__init__(parent)
        self.setFixedHeight(self.PANEL_H)
        self._data = {"stats": [], "warnings": [], "count": "0 passes selected",
                      "credit": "Harshal Raval"}
        self.launch_button = launch_button
        if launch_button is not None:
            launch_button.setParent(self)
            launch_button.show()

    # ---- data ----------------------------------------------------------------
    def set_data(self, data):
        if isinstance(data, dict):
            self._data = data
        self.update()

    # ---- geometry ------------------------------------------------------------
    def _banner_rect(self):
        m = 14
        by = 62
        bh = 38
        lw = self.LAUNCH_W
        gap = 14
        bx = m + 6
        bw = self.width() - 2 * m - 12 - lw - gap
        return QRectF(bx, by, max(60, bw), bh), by, bh, lw, gap

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.launch_button is None:
            return
        _r, by, bh, lw, gap = self._banner_rect()
        bx = _r.right() + gap
        self.launch_button.setGeometry(int(bx), int(by), int(lw), int(bh))

    # ---- paint ---------------------------------------------------------------
    def _font(self, px, w=QFont.Weight.Medium, sp=0.0):
        f = QFont(_theme3.UI_FAMILY)
        f.setPixelSize(int(px))
        f.setWeight(w)
        if sp:
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, sp)
        return f

    def _text(self, p, x, y, s, col, px, w=QFont.Weight.Medium, sp=0.0, center_x=None):
        f = self._font(px, w, sp)
        p.setFont(f)
        p.setPen(QColor(col))
        if center_x is not None:
            x = center_x - QFontMetrics(f).horizontalAdvance(s) / 2.0
        p.drawText(int(x), int(y), s)
        return x + QFontMetrics(f).horizontalAdvance(s)

    def _warn_icon(self, p, cx, cy, s, col):
        """A filled caution triangle with a dark '!' -- the warning mark."""
        tri = QPainterPath()
        tri.moveTo(cx, cy - s)
        tri.lineTo(cx + s * 1.12, cy + s * 0.86)
        tri.lineTo(cx - s * 1.12, cy + s * 0.86)
        tri.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(col))
        p.drawPath(tri)
        pen = QPen(QColor(_INK), max(1.6, s * 0.22))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(cx, cy - s * 0.26), QPointF(cx, cy + s * 0.30))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(_INK))
        p.drawEllipse(QPointF(cx, cy + s * 0.58), s * 0.12, s * 0.12)

    def _ok_icon(self, p, cx, cy, s):
        """A filled green disc with a white tick -- the all-clear mark."""
        tok = _theme3.TOKENS
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tok["ok"]))
        p.drawEllipse(QPointF(cx, cy), s, s)
        pen = QPen(QColor("#062017"), max(2.0, s * 0.24))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPolyline([QPointF(cx - s * 0.42, cy + s * 0.02),
                        QPointF(cx - s * 0.10, cy + s * 0.36),
                        QPointF(cx + s * 0.46, cy - s * 0.34)])

    def paintEvent(self, event):
        tok = _theme3.TOKENS
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        W, H = self.width(), self.height()
        m = 14

        # panel card
        p.setPen(QPen(QColor(tok["line"]), 1))
        p.setBrush(QColor("#0F131A"))
        p.drawRoundedRect(QRectF(m, 0, W - 2 * m, H - 2), 11, 11)

        FAINT = tok["text_faint"]

        # row 1 : stats inline
        stats = self._data.get("stats", []) or []
        if stats:
            inx = m + 12
            usable = (W - 2 * m - 24)
            step = usable / max(1, len(stats))
            for i, (lab, val, role) in enumerate(stats):
                sx = inx + i * step
                self._text(p, sx, 26, str(lab), FAINT, 9, QFont.Weight.DemiBold, 1.0)
                self._text(p, sx, 48, str(val), _role_color(role), 16, QFont.Weight.Bold)

        # row 2 : warning banner (or ready note) + launch (positioned separately)
        banner, by, bh, lw, gap = self._banner_rect()
        warnings = self._data.get("warnings", []) or []
        # NO BOX (Harshal 2026-09-10): the banner is a WARNING, not an error, so
        # the red border + red fill are gone. The state reads from an icon + an
        # amber (warning) or green (all-clear) label, sitting on the panel.
        cy = by + bh / 2.0
        if warnings:
            self._warn_icon(p, banner.x() + 20, cy, 8, _AMBER)
            xe = self._text(p, banner.x() + 38, by + 24, "NEEDS ATTENTION",
                            _AMBER, 10, QFont.Weight.Bold, 1.2)
            msg = "     ·     ".join(str(w) for w in warnings)
            msg_x = xe + 16
            fm = QFontMetrics(self._font(12))
            avail = int(banner.right() - msg_x)
            msg = fm.elidedText(msg, Qt.ElideRight, max(40, avail))
            self._text(p, msg_x, by + 24, msg, tok["text"], 12)
        else:
            # ALL CLEAR: a green tick + "Good to launch".
            self._ok_icon(p, banner.x() + 20, cy, 8)
            xe = self._text(p, banner.x() + 38, by + 24, "GOOD TO LAUNCH",
                            tok["ok"], 10, QFont.Weight.Bold, 1.2)
            self._text(p, xe + 16, by + 24, "all enabled passes look good",
                       tok["text_dim"], 12)

        # footer : count (left) ONLY. The developer credit is NOT drawn here --
        # it is the single window-bottom QLabel that both tabs share, so it never
        # shifts when switching Analyze <-> Render Passes (Harshal 2026-09-10).
        fy = H - 18
        self._text(p, m + 14, fy, str(self._data.get("count", "")),
                   "#9fd0ff", 13, QFont.Weight.Medium)
        p.end()
