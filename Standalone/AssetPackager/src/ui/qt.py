"""
qt.py
-----
Qt compatibility shim for the Asset Delivery Packager UI.

Standalone and METAL run PySide6; if the tool is ever loaded inside a DCC
(Houdini/hython bundles PySide2) we transparently fall back. In both bindings
``Signal``/``Slot`` live on ``QtCore``, so downstream code is binding-agnostic.
"""

from __future__ import annotations

try:
    from PySide6 import QtCore, QtGui, QtWidgets  # standalone / METAL
    BINDING = "PySide6"
except ImportError:  # pragma: no cover - DCC contexts bundle PySide2
    from PySide2 import QtCore, QtGui, QtWidgets
    BINDING = "PySide2"

__all__ = ["QtCore", "QtGui", "QtWidgets", "BINDING"]
