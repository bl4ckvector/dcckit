"""ui/shared/titlebar.py

Custom client-side titlebar for the FRAMELESS main window (RenderApp).

The native Windows title bar is removed (Qt.FramelessWindowHint on the
QMainWindow) and replaced by this themed bar so the main window matches the
aqua/charcoal "glass card" design language of ModeSelectionDialog +
BrandedSplash. The feature is "frameless window with custom window chrome".

All colors flow from DESIGN_TOKENS -- no new hardcoded hex. The caption glyphs
are hand-drawn vectors (QPainter, no font/emoji dependency), exactly like
_render_mode_icon in ui/shared/dialogs.py, so they stay crisp at any DPI and
render correctly OFFSCREEN (no tofu boxes in the preview harness).

Behavior:
  * app icon + title text on the left
  * minimize / maximize-restore / close caption buttons on the right
  * drag the bar to move the window -> windowHandle().startSystemMove() so native
    aero-snap / Win+Arrow keep working; manual delta-drag fallback if there is no
    window handle yet (matches the ModeSelectionDialog fallback idiom)
  * double-click the bar toggles maximize/restore
  * an event filter on the owning window catches QEvent.WindowStateChange to swap
    the maximize<->restore glyph, drop the rounded top corners when maximized, and
    restyle the owning rounded "window frame" (square + borderless when maximized)
"""

import math
import os

from PySide6.QtWidgets import QWidget, QPushButton, QHBoxLayout, QLabel, QApplication, QAbstractButton
from PySide6.QtCore import Qt, QEvent, QRectF, QPointF, QPoint, QObject
from PySide6.QtGui import (
    QPainter, QColor, QPen, QPainterPath, QLinearGradient, QRadialGradient, QIcon,
    QPixmap, QCursor, QImage, QFont, QFontMetrics,
)

from ui.shared.widgets import DESIGN_TOKENS
from ui.shared.themes import adjust_l
from ui.shared import controls3 as _c3
from ui.shared import icons3 as _icons3
from ui.shared import paint3 as _paint3
from ui.shared import theme3 as _theme3

# Geometry. THE 3.0 NUMBERS, taken off `design/s1_analyze._draw` so the shipped
# chrome lands where the approved picture put it: a 46 px bar and a 14 px window
# radius (2.0 used 40 / 10).
TITLEBAR_HEIGHT = 46
CORNER_RADIUS = 14
# Edge/corner grab band for frameless resize (logical px).
RESIZE_MARGIN = 8


def _houdini_spiral_icon(color_hex, size=64):
    """Themed Houdini mark: a monochrome aqua Archimedean spiral (the recognizable
    SideFX swirl, re-drawn in the palette accent instead of brand orange).

    Same hand-drawn vector idiom as _render_mode_icon (ui/shared/dialogs.py) so it
    is crisp at any DPI and offscreen-safe (no font/PNG dependency). Rendered at a
    generous native `size` (default 64) and returned as a QIcon so the titlebar's
    18px request downscales smoothly (downsampling stays sharp; upsampling blurs).
    All color comes from the caller (pass DESIGN_TOKENS['accent_primary'])."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color_hex))
    pen.setWidthF(max(1.5, size * 0.085))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    cx = cy = size / 2.0
    turns = 2.75
    max_theta = turns * 2.0 * math.pi
    max_r = size * 0.40
    steps = 260
    path = QPainterPath()
    for i in range(steps + 1):
        th = max_theta * (i / steps)
        r = max_r * (th / max_theta)
        x = cx + r * math.cos(th)
        y = cy - r * math.sin(th)
        if i == 0:
            path.moveTo(x, y)
        else:
            path.lineTo(x, y)
    p.drawPath(path)
    p.end()
    return QIcon(pm)


def _houdini_logo_icon(color_hex, size=64):
    """The REAL SideFX Houdini swirl, recolored to the palette accent.

    Loads the bundled mark (res/icons/houdini_badge_flat.png -- the genuine SideFX
    swirl) and re-tints it to `color_hex` on transparent. The asset is an OPAQUE
    orange field with the spiral KNOCKED OUT to transparency, so the recolor
    INVERTS the alpha: the (transparent) swirl becomes opaque accent and the
    (opaque) orange field becomes transparent -- anti-aliased edges blend. Resolves
    the asset from the Qt resource system first (works in dev with res_rc + the
    frozen exe), then the on-disk res/icons path. Falls back to the hand-drawn
    vector spiral if the asset can't be loaded, so it never breaks. All color comes
    from the caller (pass DESIGN_TOKENS['accent_primary'])."""
    try:
        src = QPixmap(":/icons/houdini_badge_flat.png")
        if src.isNull():
            disk = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                "res", "icons", "houdini_badge_flat.png")
            if os.path.exists(disk):
                src = QPixmap(disk)
        if src.isNull():
            return _houdini_spiral_icon(color_hex, size)

        render_px = 160
        src = src.scaled(render_px, render_px, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        img = src.toImage().convertToFormat(QImage.Format.Format_ARGB32)
        tgt = QColor(color_hex)
        tr, tg, tb = tgt.red(), tgt.green(), tgt.blue()
        # Recolor (invert alpha -> aqua) AND track the swirl's true bounding box.
        minx = miny = render_px
        maxx = maxy = -1
        for y in range(img.height()):
            for x in range(img.width()):
                src_a = (img.pixel(x, y) >> 24) & 0xFF
                alpha = 255 - src_a  # swirl knockout -> opaque accent, field -> clear
                img.setPixel(x, y, (alpha << 24) | (tr << 16) | (tg << 8) | tb)
                if alpha > 24:
                    if x < minx: minx = x
                    if x > maxx: maxx = x
                    if y < miny: miny = y
                    if y > maxy: maxy = y
        if maxx < minx:  # no swirl pixels found -> fall back
            return _houdini_spiral_icon(color_hex, size)

        # Crop to the swirl's ACTUAL extent (the source mark is full-bleed, so a
        # plain scale-down still lets the longest arm touch the edge). Then fit
        # that crop into ~70% of the canvas, centered, for even breathing room.
        swirl = QPixmap.fromImage(img).copy(minx, miny, maxx - minx + 1, maxy - miny + 1)
        inner = int(round(render_px * 0.70))
        swirl = swirl.scaled(inner, inner, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        canvas = QPixmap(render_px, render_px)
        canvas.fill(Qt.transparent)
        ox = (render_px - swirl.width()) // 2
        oy = (render_px - swirl.height()) // 2
        p = QPainter(canvas)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.drawPixmap(ox, oy, swirl)
        p.end()
        return QIcon(canvas)
    except Exception:
        return _houdini_spiral_icon(color_hex, size)


class _FramelessResizer(QObject):
    """Application-level event filter that gives a FRAMELESS window working
    edge/corner resize + the correct directional resize cursors.

    Why an app-level filter (not QMainWindow.mousePressEvent): the content fills
    the window, so child widgets consume the press before the top-level window
    ever sees it -- which is exactly why the old override never fired ("fixed
    state"). Installed on QApplication, this filter sees every mouse event first,
    regardless of which child is under the cursor.

    On a left-press inside the grab band it hands the drag to the OS via
    windowHandle().startSystemResize(edge) (so Windows aero-snap + native resize
    cursors during the drag keep working). On hover it shows the matching resize
    cursor via an app override cursor. Caption buttons are never hijacked, and it
    is a no-op while maximized/fullscreen."""

    def __init__(self, window):
        super().__init__(window)
        self._win = window
        self._override = False
        self._override_shape = None
        appp = QApplication.instance()
        if appp is not None:
            appp.installEventFilter(self)

    # --- geometry ----------------------------------------------------------
    def _edge_at(self, gpos):
        # By design: a maximized/fullscreen window is NOT edge-resizable -- the
        # user clicks the restore caption button first, then drags an edge. The
        # window also opens maximized (run() -> showMaximized).
        w = self._win
        if (w is None or not w.isVisible() or w.isMinimized()
                or w.isMaximized() or w.isFullScreen()):
            return None
        tl = w.mapToGlobal(QPoint(0, 0))
        x = gpos.x() - tl.x()
        y = gpos.y() - tl.y()
        wd, ht = w.width(), w.height()
        if x < 0 or y < 0 or x > wd or y > ht:
            return None
        m = RESIZE_MARGIN
        v = 0
        if x <= m:
            v |= Qt.LeftEdge.value
        elif x >= wd - m:
            v |= Qt.RightEdge.value
        if y <= m:
            v |= Qt.TopEdge.value
        elif y >= ht - m:
            v |= Qt.BottomEdge.value
        return Qt.Edge(v) if v else None

    def _cursor_for(self, edge):
        L, R = Qt.LeftEdge.value, Qt.RightEdge.value
        T, B = Qt.TopEdge.value, Qt.BottomEdge.value
        # PySide6 Qt.Edge is a non-int flag enum -> use .value, NOT int(edge)
        # (int(Qt.Edge(...)) raises "int() argument must be ... not 'Edge'").
        e = edge.value
        if e in (L | T, R | B):
            return Qt.SizeFDiagCursor
        if e in (R | T, L | B):
            return Qt.SizeBDiagCursor
        if e in (L, R):
            return Qt.SizeHorCursor
        return Qt.SizeVerCursor

    def _over_button(self, gpos):
        w = QApplication.widgetAt(gpos)
        while w is not None:
            if isinstance(w, QAbstractButton):
                return True
            w = w.parentWidget()
            if w is self._win:
                break
        return False

    # --- override-cursor bookkeeping (single push/pop) ---------------------
    def _set_override(self, shape):
        if not self._override:
            QApplication.setOverrideCursor(QCursor(shape))
            self._override = True
            self._override_shape = shape
        elif shape != self._override_shape:
            QApplication.changeOverrideCursor(QCursor(shape))
            self._override_shape = shape

    def _clear_override(self):
        if self._override:
            QApplication.restoreOverrideCursor()
            self._override = False
            self._override_shape = None

    # --- filter ------------------------------------------------------------
    def eventFilter(self, obj, event):
        et = event.type()
        if et in (QEvent.MouseMove, QEvent.HoverMove):
            gpos = QCursor.pos()
            edge = self._edge_at(gpos)
            if edge is not None and not self._over_button(gpos):
                self._set_override(self._cursor_for(edge))
            else:
                self._clear_override()
            return False
        if et == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            gpos = event.globalPosition().toPoint()
            if not self._over_button(gpos):
                edge = self._edge_at(gpos)
                if edge is not None:
                    handle = self._win.windowHandle()
                    if handle is not None:
                        self._clear_override()
                        try:
                            handle.startSystemResize(edge)
                            return True
                        except Exception:
                            pass
            return False
        if et in (QEvent.Leave, QEvent.WindowDeactivate):
            self._clear_override()
        return False


def _aqua(alpha):
    """accent_primary as a QColor with an explicit 0..255 alpha (QColor('rgba(...)')
    is invalid in Qt, so painted translucent aqua must go through integer RGBA)."""
    c = QColor(DESIGN_TOKENS['accent_primary'])
    c.setAlpha(alpha)
    return c


class WindowFrame(QWidget):
    """The frameless main window's single CONTINUOUS glass surface.

    Mirrors ModeSelectionDialog.paintEvent so the titlebar zone and the content
    read as ONE seamless rounded card -- no internal divider, no stacked-bar
    look ("infinite window"). It paints (in one pass over the whole widget):
      * a soft charcoal vertical gradient (lifted top -> deep bottom),
      * a top-left aqua bloom + a softer bottom-right aqua bloom,
      * a single crisp aqua hairline border around the whole card.
    Restored => rounded corners + border; maximized => flat fill, no border.
    The AppTitleBar above paints NOTHING (transparent glass), so the title,
    icon and caption buttons float directly on this shared surface.

    All colors derive from DESIGN_TOKENS. Used as RenderApp's central widget
    (objectName 'windowFrame'); its QSS background MUST stay transparent so the
    style engine never overpaints this gradient.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._maximized = False
        self.setObjectName("windowFrame")
        # transparent QSS bg -> the paintEvent gradient is the only fill
        self.setStyleSheet("#windowFrame { background: transparent; border: none; }")

    def set_maximized(self, maximized):
        maximized = bool(maximized)
        if maximized != self._maximized:
            self._maximized = maximized
            self.update()

    def paintEvent(self, event):
        """The 3.0 window ground: FLAT near-black, grain, one accent hairline.

        THE LIGHT MOVED INSIDE THE BOX. Harshal, 2026-08-29, drawing a ring
        round the drop area: *"show me one more design where you add gradient
        only inside this box."* That is not a setting -- it turns the colour
        from the ROOM the app sits in into the CONTENT of one panel. So the
        aurora this surface used to carry is gone from here entirely and now
        lives clipped inside the drop card (`controls3.drop_card`).

        THE GRAIN IS NOT DECORATION. A big flat near-black fill reads as plastic;
        a very light additive grain is most of what stops it. It is drawn from a
        cached 128x128 tile, so a resize costs a tiled blit and not a per-pixel
        loop.

        Restored -> rounded + hairline; maximized -> flat, borderless.
        """
        tok = _theme3.TOKENS
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect())
        radius = 0.0 if self._maximized else float(CORNER_RADIUS)

        if radius > 0:
            # HALF-PIXEL INSET, like the design. A 1px stroke centred on the
            # widget's own edge is half outside it and comes back soft.
            shape = _paint3.rounded(QRectF(r.left() + 0.5, r.top() + 0.5,
                                           r.width() - 1, r.height() - 1),
                                    radius)
            p.save()
            p.setClipPath(shape)
            p.fillRect(r, QColor(tok["bg"]))
            _paint3.grain(p, r, tok["grain"])
            p.restore()
            edge = QColor(tok["accent"])
            edge.setAlpha(46)
            p.strokePath(shape, QPen(edge, 1.0))
        else:
            p.fillRect(r, QColor(tok["bg"]))
            _paint3.grain(p, r, tok["grain"])
        p.end()


# Backwards-friendly private alias (the build prompt / app_core import this name).
_WindowFrame = WindowFrame


class _CaptionButton(QPushButton):
    """A small flat caption button (minimize / maximize / restore / close) that
    paints a vector glyph + a rounded hover wash. No text, so no font dependency."""

    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self._kind = kind  # "min" | "max" | "restore" | "close"
        # 3.0 SPACING. The approved chrome puts 46 px between caption glyph
        # centres; at the old 36 px the three marks bunched up against the right
        # edge and read as one control.
        self.setFixedSize(46, 30)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFlat(True)
        # neutralise the app-wide QPushButton styling -- this button paints itself
        self.setStyleSheet("QPushButton { background: transparent; border: none; padding: 0px; }")

    def set_kind(self, kind):
        if kind != self._kind:
            self._kind = kind
            self.update()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        """3.0 caption glyph: text_dim at rest, accent wash on hover.

        DRAWN, NEVER A FONT GLYPH. Qt's offscreen platform ships no native
        caption glyphs, so a font-drawn chrome screenshots as three empty boxes
        -- and the same trap has bitten this project twice by other routes.
        """
        tok = _theme3.TOKENS
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect())
        hovered = self.underMouse() and self.isEnabled()

        # rounded hover wash
        if hovered:
            if self._kind == "close":
                bg = QColor(DESIGN_TOKENS['accent_error'])
            else:
                bg = QColor(tok["accent"])
                bg.setAlpha(46)
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(r.adjusted(4, 3, -4, -3), 7, 7)

        # glyph color: muted by default, bright on hover (white over the red close)
        if self._kind == "close" and hovered:
            glyph = QColor("#ffffff")
        elif hovered:
            glyph = QColor(tok["text"])
        else:
            glyph = QColor(tok["text_dim"])
        pen = QPen(glyph)
        pen.setWidthF(1.3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        cx, cy = r.center().x(), r.center().y()
        s = 5.0  # glyph half-extent (~10px box) -- the approved size
        if self._kind == "min":
            p.drawLine(QPointF(cx - s, cy + 0.5), QPointF(cx + s, cy + 0.5))
        elif self._kind == "max":
            p.drawRect(QRectF(cx - s, cy - s, 2 * s, 2 * s))
        elif self._kind == "restore":
            d = 2.4  # depth offset for the rear square
            front = QRectF(cx - s, cy - s + d, 2 * s - d, 2 * s - d)
            p.drawRect(front)
            # rear square: top + right edges peeking up-right
            p.drawLine(QPointF(cx - s + d, cy - s), QPointF(cx + s, cy - s))
            p.drawLine(QPointF(cx + s, cy - s), QPointF(cx + s, cy + s - d))
        else:  # close
            p.drawLine(QPointF(cx - s, cy - s), QPointF(cx + s, cy + s))
            p.drawLine(QPointF(cx + s, cy - s), QPointF(cx - s, cy + s))
        p.end()


class _ModeTag(QWidget):
    """The current render mode, as a quiet tag beside the window title.

    A WIDGET AND NOT A STYLED QLABEL, because the tag's fill is a blend of two
    palette colours plus a translucent accent edge -- QSS can express neither a
    colour mix nor an alpha-on-a-named-colour without hardcoding a hex, and a
    hardcoded hex is exactly what the token system exists to stop.
    """

    def __init__(self, label, parent=None):
        super().__init__(parent)
        self._label = str(label or "")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        f = _theme3.font(10, QFont.Weight.Bold, 1.5)
        self.setFixedSize(QFontMetrics(f).horizontalAdvance(self._label) + 22, 22)

    def set_label(self, label):
        self._label = str(label or "")
        f = _theme3.font(10, QFont.Weight.Bold, 1.5)
        self.setFixedSize(QFontMetrics(f).horizontalAdvance(self._label) + 22, 22)
        self.update()

    def paintEvent(self, event):
        if not self._label:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        try:
            _c3.mode_tag(p, _theme3.TOKENS, 0, self.height() / 2.0,
                         self._label)
        finally:
            p.end()


class AppTitleBar(QWidget):
    """Themed custom titlebar for a frameless top-level window.

    Args:
        window: the top-level QWidget/QMainWindow this bar controls.
        title:  caption text.
        icon:   optional QIcon shown left of the title.
        frame:  optional rounded "window frame" QWidget (objectName 'windowFrame')
                whose corners/border this bar flattens when the window maximizes.
    """

    def __init__(self, window, title="", icon=None, frame=None, parent=None,
                 mode_tag=None):
        super().__init__(parent)
        self._win = window
        self._frame = frame
        self._title = title or ""
        self._drag_pos = None

        self.setObjectName("appTitleBar")
        self.setFixedHeight(TITLEBAR_HEIGHT)
        self.setStyleSheet("#appTitleBar { background: transparent; }")
        self.setAutoFillBackground(False)

        tok = _theme3.TOKENS

        # THE MARGINS ARE THE APPROVED GEOMETRY, not taste. `design/s1_analyze`
        # puts the swirl at x=24 and the title at x=58, so: 24 left margin +
        # a 22 px mark + a 12 px gap = 58. Spacing is 0 because the caption
        # buttons are 46 px wide and the design steps them by exactly 46 -- any
        # layout spacing would push them off that grid.
        lay = QHBoxLayout(self)
        lay.setContentsMargins(24, 0, 17, 0)
        lay.setSpacing(0)

        self._icon_lbl = QLabel()
        self._icon_lbl.setFixedSize(22, 22)
        self._icon_lbl.setStyleSheet("background: transparent;")
        # THE 3.0 MARK IS THE REAL SWIRL IN THE ACCENT, drawn by icons3 (which
        # reads the asset out of the Qt resource system, so it survives the
        # frozen exe). `icon` is still honoured if a caller passes one.
        _mark = _icons3.houdini(tok["accent"], 22)
        if _mark is not None and not _mark.isNull():
            self._icon_lbl.setPixmap(_mark)
        elif isinstance(icon, QIcon) and not icon.isNull():
            self._icon_lbl.setPixmap(icon.pixmap(22, 22))
        lay.addWidget(self._icon_lbl, 0, Qt.AlignVCenter)
        lay.addSpacing(12)

        self._title_lbl = QLabel(self._title)
        self._title_lbl.setFont(_theme3.font(15, QFont.Weight.DemiBold, 0.7))
        self._title_lbl.setStyleSheet(
            "background: transparent; color: %s;" % tok["text"])
        lay.addWidget(self._title_lbl, 0, Qt.AlignVCenter)

        # THE MODE TAG. Harshal removed the bottom-left Deadline Mode switch
        # (*"also remove this"*), which also removed the only place the screen
        # said WHICH MODE YOU ARE IN -- and that decides whether the button
        # renders here or hands the job to the farm. It comes back here, beside
        # the window title, as a tag: it REPORTS, it is not pressed.
        self._mode_tag = _ModeTag(mode_tag, self) if mode_tag else None
        if self._mode_tag is not None:
            lay.addSpacing(18)
            lay.addWidget(self._mode_tag, 0, Qt.AlignVCenter)

        lay.addStretch(1)

        self._btn_min = _CaptionButton("min", self)
        self._btn_max = _CaptionButton("restore" if window.isMaximized() else "max", self)
        self._btn_close = _CaptionButton("close", self)
        self._btn_min.clicked.connect(self._win.showMinimized)
        self._btn_max.clicked.connect(self._toggle_max)
        self._btn_close.clicked.connect(self._win.close)
        for b in (self._btn_min, self._btn_max, self._btn_close):
            lay.addWidget(b, 0, Qt.AlignVCenter)

        # follow the window's maximize/restore state
        self._win.installEventFilter(self)
        self.refresh_state()

    # --- public API ---------------------------------------------------------
    def set_title(self, text):
        self._title = text or ""
        self._title_lbl.setText(self._title)

    def refresh_state(self):
        """Sync glyphs + frame styling to the current window state."""
        maxed = bool(self._win.isMaximized())
        self._btn_max.set_kind("restore" if maxed else "max")
        self._apply_frame_style(maxed)
        self.update()

    # --- internals ----------------------------------------------------------
    def _toggle_max(self):
        if self._win.isMaximized():
            self._win.showNormal()
        else:
            self._win.showMaximized()

    def _apply_frame_style(self, maxed):
        if self._frame is None:
            return
        # The WindowFrame paints its own continuous surface (gradient + blooms +
        # border) -- just hand it the maximize state. Never set an opaque QSS
        # background here or it would overpaint that gradient.
        setter = getattr(self._frame, "set_maximized", None)
        if callable(setter):
            setter(maxed)
        else:
            self._frame.setStyleSheet("#windowFrame { background: transparent; border: none; }")

    def eventFilter(self, obj, event):
        if obj is self._win and event.type() == QEvent.WindowStateChange:
            self.refresh_state()
        return False

    # NOTE: AppTitleBar deliberately paints NOTHING. It is transparent glass
    # (#appTitleBar background: transparent + autoFillBackground(False)) so the
    # WindowFrame's single continuous gradient/bloom surface shows straight
    # through the titlebar zone -- no separate bar, no divider seam ("infinite
    # window", matching ModeSelectionDialog). The icon, title and caption
    # buttons float directly on that shared surface.

    # --- drag-to-move (frameless) -------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            handle = self._win.windowHandle()
            if handle is not None and not self._win.isMaximized():
                try:
                    handle.startSystemMove()
                    event.accept()
                    return
                except Exception:
                    pass
            self._drag_pos = (event.globalPosition().toPoint()
                              - self._win.frameGeometry().topLeft())
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (self._drag_pos is not None and (event.buttons() & Qt.LeftButton)
                and not self._win.isMaximized()):
            self._win.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._toggle_max()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)
