"""FarmModeSwitch -- the title-bar switch between LEGACY and MANAGED farm mode.

Sits beside the DEADLINE MODE tag in Deadline mode. Unlike that tag (which
reports and is never pressed), this one is a control: one click moves the
lighter between

  FARM - LEGACY   jobs submit exactly as the tool always has (the default)
  FARM - MANAGED  jobs carry the Deadline license limit (houdini_hython), so
                  they wait in the queue instead of crashing on licenses

so if anything goes wrong in managed mode, the way back is one click and work
does not stop. Drawn with the same tokens and helpers as the mode tag
(controls3.mode_tag); MANAGED uses the accent, LEGACY stays neutral.

The widget only reports clicks through `on_change(managed: bool)`; persisting
the choice is the caller's job (func/farm_managed/ui_hook.py). If on_change
raises, the switch flips back so it never shows a mode that was not saved.
"""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ui.shared import paint3 as _paint3
from ui.shared import theme3 as _theme3

LABEL_MANAGED = "FARM · MANAGED"
LABEL_LEGACY = "FARM · LEGACY"

TIP_MANAGED = (
    "Farm mode: MANAGED\n"
    "Jobs carry the Deadline license limit, so they wait in the queue\n"
    "instead of failing when Houdini licenses run out.\n\n"
    "Click to switch back to LEGACY (submit exactly as before).")
TIP_LEGACY = (
    "Farm mode: LEGACY\n"
    "Jobs submit exactly as the tool always has.\n\n"
    "Click to switch to MANAGED (license-limited farm submits).")


def _font():
    return _theme3.font(10, QFont.Weight.Bold, 1.5)


class FarmModeSwitch(QWidget):
    def __init__(self, managed=False, on_change=None, parent=None):
        super().__init__(parent)
        self._managed = bool(managed)
        self._on_change = on_change
        self.setCursor(Qt.PointingHandCursor)
        self._resize()

    def is_managed(self):
        return self._managed

    def set_managed(self, managed):
        """Show a state without reporting it (used to load the saved choice)."""
        self._managed = bool(managed)
        self._resize()
        self.update()

    def _label(self):
        return LABEL_MANAGED if self._managed else LABEL_LEGACY

    def _resize(self):
        width = QFontMetrics(_font()).horizontalAdvance(self._label()) + 22
        self.setFixedSize(width, 22)
        self.setToolTip(TIP_MANAGED if self._managed else TIP_LEGACY)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            super().mousePressEvent(event)
            return
        event.accept()
        previous = self._managed
        self.set_managed(not previous)
        if self._on_change is None:
            return
        try:
            self._on_change(self._managed)
        except Exception:
            self.set_managed(previous)
            raise

    def paintEvent(self, event):
        tok = _theme3.TOKENS
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        try:
            rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
            path = _paint3.rounded(rect, 11)
            if self._managed:
                fill = _paint3.mix(tok["card"], tok["accent"], 0.30)
                edge = QColor(tok["accent"])
                text = QColor(_paint3.lift(tok["accent"], tok["white"], 0.42))
            else:
                fill = _paint3.mix(tok["card"], tok["text_dim"], 0.18)
                edge = QColor(tok["text_dim"])
                text = QColor(tok["text_dim"])
            fill.setAlpha(200)
            edge.setAlpha(78 if self._managed else 60)
            p.fillPath(path, fill)
            p.strokePath(path, QPen(edge, 1.0))
            p.setFont(_font())
            p.setPen(text)
            p.drawText(rect.toRect(), Qt.AlignCenter, self._label())
        finally:
            p.end()
