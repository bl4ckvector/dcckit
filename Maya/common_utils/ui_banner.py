"""
ui_banner.py — shared gradient banner widget for all Maya pipeline tools.

Tool-specific files (rigx_ui_banner.py, animx_ui_banner.py) subclass Banner
with their own gradient colors and icon search paths.
"""

import os
from PySide2 import QtWidgets, QtCore, QtGui

_MAYA_ICON_VERSIONS = ["2026", "2025", "2024", "2023", "2022"]


def _default_icon_paths(icon_filename, caller_file):
    """Build the standard icon search path list relative to a caller module file."""
    repo_root = os.path.abspath(os.path.join(os.path.dirname(caller_file), os.pardir, os.pardir, os.pardir))
    pkg_root = os.path.dirname(os.path.dirname(caller_file))
    paths = [
        os.path.join(repo_root, "config", "icons", icon_filename),
        os.path.join(pkg_root, "icons", icon_filename),
        os.path.join(pkg_root, "tools", "icons", icon_filename),
    ]
    for ver in _MAYA_ICON_VERSIONS:
        paths.append(
            os.path.join(os.path.expanduser("~"), "Documents", "maya", ver, "prefs", "icons", icon_filename)
        )
    return paths


class Banner(QtWidgets.QFrame):
    """Gradient banner widget.

    Args:
        title (str): Text displayed in the banner.
        icon_filename (str | None): Icon filename to search for and display.
        gradient_colors (tuple[str, str, str]): Three hex stop colors for the
            left-to-right gradient (stop:0, stop:0.5, stop:1).
        icon_search_paths (list[str] | None): Explicit list of icon search paths.
            When None the banner displays no icon.
        parent: Qt parent widget.
    """

    _DEFAULT_GRADIENT = ("#1b4332", "#2d6a4f", "#40916c")

    def __init__(self, title, icon_filename=None, gradient_colors=None,
                 icon_search_paths=None, parent=None):
        super().__init__(parent)
        g = gradient_colors or self._DEFAULT_GRADIENT
        self.setFixedHeight(60)
        self.setStyleSheet(f"""
            QFrame {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 {g[0]}, stop:0.5 {g[1]}, stop:1 {g[2]});
                border-radius: 8px;
            }}
            QLabel {{
                /* Without this each label repaints the QFrame's gradient across
                   its own width, so the banner shows a brighter block that ends
                   where the text does instead of one sweep across the header. */
                background: transparent;
                color: white;
                font-size: 18pt;
                font-weight: bold;
                font-family: 'Segoe UI', Arial, sans-serif;
            }}
            QLabel#icon {{
                padding-left: 15px;
                padding-top: 5px;
                background: transparent;
            }}
            QLabel#title {{
                padding-left: 10px;
            }}
        """)

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        if icon_filename and icon_search_paths:
            icon_found = False
            for icon_path in icon_search_paths:
                if os.path.exists(icon_path):
                    icon_label = QtWidgets.QLabel()
                    icon_label.setObjectName("icon")
                    pixmap = QtGui.QPixmap(icon_path).scaled(
                        40, 40, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation
                    )
                    icon_label.setPixmap(pixmap)
                    layout.addWidget(icon_label)
                    icon_found = True
                    break
            if not icon_found:
                print(f"Warning: Icon '{icon_filename}' not found in search paths.")
                layout.addSpacing(15)
        else:
            layout.addSpacing(15)

        title_label = QtWidgets.QLabel(title)
        title_label.setObjectName("title")
        layout.addWidget(title_label)
        layout.addStretch()


class PaintedBanner(QtWidgets.QWidget):
    """The QubeX / ModelQC banner: a painted gradient, a bold title on the left
    and a small subtitle on the right. Pair with themes.PANEL_STYLESHEET."""

    _BLUE = ("#1a2a4a", "#2a4a7a", "#1a3a6a")

    def __init__(self, title, subtitle="", gradient_colors=None, parent=None):
        super().__init__(parent)
        self._title = title
        self._subtitle = subtitle
        self._colors = gradient_colors or self._BLUE
        self.setFixedHeight(54)

    def set_subtitle(self, subtitle):
        self._subtitle = subtitle
        self.update()

    def paintEvent(self, _event):
        p = QtGui.QPainter(self)
        grad = QtGui.QLinearGradient(0, 0, self.width(), 0)
        for stop, color in zip((0, 0.5, 1), self._colors):
            grad.setColorAt(stop, QtGui.QColor(color))
        p.fillRect(self.rect(), grad)

        p.setPen(QtGui.QColor("#e8f4ff"))
        font = p.font()
        font.setPointSize(15)
        font.setBold(True)
        p.setFont(font)
        p.drawText(self.rect().adjusted(14, 0, 0, 0), QtCore.Qt.AlignVCenter, f"  {self._title}")

        p.setPen(QtGui.QColor("#8ab4d4"))
        font.setPointSize(9)
        font.setBold(False)
        p.setFont(font)
        p.drawText(self.rect().adjusted(14, 20, -14, 0),
                   QtCore.Qt.AlignVCenter | QtCore.Qt.AlignRight, self._subtitle)
