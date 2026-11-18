"""
Asset Delivery Packager — UI package.

Public entry points
--------------------
launch_standalone()  Create/own a QApplication, show the window, block. Used by
                     the .bat launcher (`launch_ui.py`).
launch(parent=None)  Non-blocking: build + show the tabbed window against an
                     existing QApplication. Used by METAL to embed/pop the tool.
PackagerTabs         Both modes as tabs: Vendor Delivery + Relocatable Package.
AssetPackagerWidget  The bare vendor-delivery QWidget (drop into a tab or dock).
RelocateWidget       The bare relocatable-package QWidget.
"""

from __future__ import annotations

import sys

from .qt import QtWidgets
from .relocate_widget import RelocateWidget
from .widget import AssetPackagerWidget, app_icon

__all__ = ["AssetPackagerWidget", "PackagerTabs", "RelocateWidget", "app_icon",
           "launch", "launch_standalone"]


class PackagerTabs(QtWidgets.QTabWidget):
    """Vendor Delivery and Relocatable Package side by side."""

    def __init__(self, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self.setWindowIcon(app_icon())
        self.delivery = AssetPackagerWidget()
        self.relocate = RelocateWidget()
        self.addTab(self.delivery, "Vendor Delivery")
        self.addTab(self.relocate, "Relocatable Package")

    def closeEvent(self, event) -> None:
        if not self.relocate.close():  # refuses while a package is being built
            self.setCurrentWidget(self.relocate)
            event.ignore()
            return
        self.delivery.close()
        super().closeEvent(event)


def launch(parent: QtWidgets.QWidget | None = None) -> PackagerTabs:
    """Show the packager against the running QApplication (for METAL)."""
    widget = PackagerTabs(parent)
    widget.setWindowTitle("Asset Packager")
    if parent is None:
        widget.resize(780, 720)
    widget.show()
    widget.raise_()
    return widget


def _set_taskbar_identity() -> None:
    """On Windows, give the process its own AppUserModelID so the taskbar shows
    the window icon instead of grouping under the host python.exe."""
    if sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "ZebuFX.AssetDeliveryPackager"
            )
        except Exception:  # noqa: BLE001 - cosmetic only
            pass


def launch_standalone(argv: list[str] | None = None) -> int:
    """Own the event loop: build a themed window and run it to completion."""
    from .theme import DARK_STYLE

    app = QtWidgets.QApplication.instance()
    owns_app = app is None
    if owns_app:
        _set_taskbar_identity()
        app = QtWidgets.QApplication(argv if argv is not None else sys.argv)
        app.setStyle("Fusion")
        app.setStyleSheet(DARK_STYLE)
        app.setWindowIcon(app_icon())

    widget = PackagerTabs()
    widget.setWindowTitle("ZebuFX — Asset Packager")
    widget.resize(780, 720)
    widget.show()

    return app.exec() if owns_app else 0
