"""
make_icon.py
------------
Generates the Asset Delivery Packager icon with QPainter (no image deps).

Draws a flat isometric shipping box in the UI's blue accent on a rounded dark
tile, with a downward delivery arrow. Outputs ``asset_packager.png`` (256px) and,
if Pillow is available, a multi-size ``asset_packager.ico``.

Run with any PySide6 Python (the embedded Metal Python works):
    Q:/METAL/softwares/ProgramFiles/python/python.exe config/icons/make_icon.py
"""

from __future__ import annotations

import os

from PySide6 import QtCore, QtGui

SIZE = 256
HERE = os.path.dirname(os.path.abspath(__file__))
PNG = os.path.join(HERE, "asset_packager.png")
ICO = os.path.join(HERE, "asset_packager.ico")


def _poly(points):
    return QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in points])


def render(size: int = SIZE) -> QtGui.QImage:
    img = QtGui.QImage(size, size, QtGui.QImage.Format_ARGB32)
    img.fill(QtGui.QColor(0, 0, 0, 0))
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.Antialiasing, True)
    s = size / 256.0

    # rounded dark tile background with a subtle vertical gradient
    bg = QtGui.QLinearGradient(0, 0, 0, size)
    bg.setColorAt(0.0, QtGui.QColor("#33414f"))
    bg.setColorAt(1.0, QtGui.QColor("#1e242b"))
    p.setBrush(bg)
    p.setPen(QtCore.Qt.NoPen)
    p.drawRoundedRect(QtCore.QRectF(0, 0, size, size), 48 * s, 48 * s)

    cx = 128 * s
    w = 70 * s          # half width of the box
    th = 38 * s         # top rhombus half height
    bh = 78 * s         # body height
    top_y = 52 * s

    top = (cx, top_y)
    right = (cx + w, top_y + th)
    front = (cx, top_y + 2 * th)
    left = (cx - w, top_y + th)
    leftB = (cx - w, top_y + th + bh)
    frontB = (cx, top_y + 2 * th + bh)
    rightB = (cx + w, top_y + th + bh)

    pen = QtGui.QPen(QtGui.QColor(0, 0, 0, 60))
    pen.setWidthF(2 * s)
    p.setPen(pen)

    # top face (lightest)
    p.setBrush(QtGui.QColor("#6aa6e6"))
    p.drawPolygon(_poly([top, right, front, left]))
    # left face (mid)
    p.setBrush(QtGui.QColor("#2f6fb0"))
    p.drawPolygon(_poly([left, front, frontB, leftB]))
    # right face (dark)
    p.setBrush(QtGui.QColor("#24527f"))
    p.drawPolygon(_poly([right, front, frontB, rightB]))

    # tape seam down the front edge
    seam = QtGui.QPen(QtGui.QColor("#cfe2f5"))
    seam.setWidthF(4 * s)
    p.setPen(seam)
    p.drawLine(QtCore.QPointF(*front), QtCore.QPointF(*frontB))
    # seam across the top
    p.drawLine(QtCore.QPointF(cx, top_y + th), QtCore.QPointF(*front))

    p.end()
    return img


def main() -> None:
    app = QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
    img = render(SIZE)
    img.save(PNG, "PNG")
    print("wrote", PNG)

    try:
        from PIL import Image  # optional, for a Windows .ico
    except ImportError:
        print("Pillow not installed — skipped .ico (PNG is enough for the window icon)")
        return

    base = Image.open(PNG)
    base.save(ICO, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("wrote", ICO)


if __name__ == "__main__":
    main()
