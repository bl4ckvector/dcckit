"""widgets.py — small Qt and Maya helpers shared by the Plinth window and its tabs."""

from __future__ import annotations

from typing import List, Optional

from PySide2 import QtWidgets  # type: ignore

# the theme sizes fields to their text; this keeps numbers unclipped
FIELD_WIDTH = 120


def maya_main_window() -> Optional[QtWidgets.QWidget]:
    try:
        import maya.OpenMayaUI as omui  # type: ignore
        from shiboken2 import wrapInstance  # type: ignore

        pointer = omui.MQtUtil.mainWindow()
        return wrapInstance(int(pointer), QtWidgets.QWidget) if pointer else None
    except Exception:
        return None


def selection() -> List[str]:
    import maya.cmds as cmds

    return cmds.ls(sl=True, long=True) or []


def spin(minimum, maximum, value, decimals=2, suffix="", step=1.0):
    box = QtWidgets.QDoubleSpinBox()
    box.setRange(minimum, maximum)
    box.setDecimals(decimals)
    box.setSingleStep(step)
    box.setValue(value)
    box.setSuffix(suffix)
    box.setKeyboardTracking(False)
    box.setMinimumWidth(FIELD_WIDTH)
    return box


def int_spin(minimum, maximum, value):
    box = QtWidgets.QSpinBox()
    box.setRange(minimum, maximum)
    box.setValue(value)
    box.setMinimumWidth(FIELD_WIDTH)
    return box


class UndoChunk:
    """One undo step for a multi-command edit (building a turntable, keying focus)."""

    def __enter__(self):
        import maya.cmds as cmds

        cmds.undoInfo(openChunk=True)

    def __exit__(self, *exc):
        import maya.cmds as cmds

        cmds.undoInfo(closeChunk=True)
        return False
