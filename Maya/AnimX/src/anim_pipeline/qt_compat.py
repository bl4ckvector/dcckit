"""Qt binding shim for the AnimX tool windows.

Maya 2025+ ships PySide6 / shiboken6 (Qt 6); Maya 2024 ships PySide2 / shiboken2
(Qt 5). Import Qt through this module so each AnimX window loads in either host.
PySide6 is preferred; PySide2 is the fallback. Same contract as TARS
``tars.dccui.qt`` (DIV-007), kept local so AnimX does not depend on TARS.
"""

try:  # Maya 2025+
    from PySide6 import QtCore, QtGui, QtWidgets  # type: ignore  # noqa: F401
    from shiboken6 import wrapInstance  # type: ignore  # noqa: F401

    IS_PYSIDE6 = True
except ImportError:  # Maya 2024
    from PySide2 import QtCore, QtGui, QtWidgets  # type: ignore  # noqa: F401
    from shiboken2 import wrapInstance  # type: ignore  # noqa: F401

    IS_PYSIDE6 = False

__all__ = ["QtCore", "QtGui", "QtWidgets", "wrapInstance", "IS_PYSIDE6",
           "event_global_pos"]


def event_global_pos(event):
    """The screen position of a mouse `event` as a QPoint, on Qt 5 or Qt 6."""
    if IS_PYSIDE6:
        return event.globalPosition().toPoint()
    return event.globalPos()
