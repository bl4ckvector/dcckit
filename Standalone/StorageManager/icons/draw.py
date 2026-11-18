from PySide6 import QtGui, QtCore


def _make_lock_pixmap(size: int = 14) -> "QtGui.QPixmap":
    pix = QtGui.QPixmap(size, size)
    pix.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pix)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    green = QtGui.QColor("#2EC866")
    # Shackle arc (top half)
    thick = max(1, size // 7)
    pen = QtGui.QPen(green, thick)
    pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    sw = int(size * 0.50)
    sh = int(size * 0.46)
    sx = (size - sw) // 2
    sy = int(size * 0.03)
    p.drawArc(sx, sy, sw, sh, 0, 180 * 16)
    # Body filled rounded rect
    bm = int(size * 0.06)
    bh = int(size * 0.52)
    bt = size - bh
    r = max(1, size // 8)
    p.setPen(QtCore.Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QBrush(green))
    p.drawRoundedRect(bm, bt, size - 2 * bm, bh, r, r)
    # Keyhole circle
    kr = max(1, int(size * 0.12))
    kx = size // 2 - kr
    ky = bt + int(bh * 0.25)
    p.setBrush(QtGui.QBrush(QtGui.QColor("#1A3A22")))
    p.drawEllipse(kx, ky, kr * 2, kr * 2)
    p.end()
    return pix


def _make_lock_pixmap_dim(size: int = 14) -> "QtGui.QPixmap":
    pix = QtGui.QPixmap(size, size)
    pix.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pix)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    gray = QtGui.QColor("#555555")
    thick = max(1, size // 7)
    pen = QtGui.QPen(gray, thick)
    pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    sw = int(size * 0.50); sh = int(size * 0.46)
    sx = (size - sw) // 2; sy = int(size * 0.03)
    p.drawArc(sx, sy, sw, sh, 0, 180 * 16)
    bm = int(size * 0.06); bh = int(size * 0.52); bt = size - bh
    r = max(1, size // 8)
    p.setPen(QtCore.Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QBrush(gray))
    p.drawRoundedRect(bm, bt, size - 2 * bm, bh, r, r)
    kr = max(1, int(size * 0.12))
    kx = size // 2 - kr; ky = bt + int(bh * 0.25)
    p.setBrush(QtGui.QBrush(QtGui.QColor("#2A2A2A")))
    p.drawEllipse(kx, ky, kr * 2, kr * 2)
    p.end()
    return pix


def _draw_excl_icon(s: int, color: "QtGui.QColor") -> "QtGui.QPixmap":
    """Draw a no-entry icon (thick outline circle + slash) at s×s pixels."""
    pix = QtGui.QPixmap(s, s)
    pix.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pix)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    thick = s * 0.18
    pen = QtGui.QPen(color, thick)
    pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    margin = thick / 2.0 + s * 0.02
    p.drawEllipse(QtCore.QRectF(margin, margin, s - 2 * margin, s - 2 * margin))
    off = s * 0.25
    p.drawLine(QtCore.QLineF(s - off, off, off, s - off))
    p.end()
    return pix


def _make_excl_pixmap(size: int = 16) -> "QtGui.QPixmap":
    big = _draw_excl_icon(size * 8, QtGui.QColor("#FF3A3A"))
    return big.scaled(size, size, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                      QtCore.Qt.TransformationMode.SmoothTransformation)


def _make_excl_pixmap_dim(size: int = 16) -> "QtGui.QPixmap":
    big = _draw_excl_icon(size * 8, QtGui.QColor("#666666"))
    return big.scaled(size, size, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                      QtCore.Qt.TransformationMode.SmoothTransformation)
