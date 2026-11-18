import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import resources  # noqa: F401
from ui.main_window import MetalStorageManager
from PySide6 import QtWidgets, QtGui, QtCore

if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    app.setStyle("Fusion")

    palette = QtGui.QPalette()
    palette.setColor(QtGui.QPalette.ColorRole.Window,     QtGui.QColor(26, 26, 26))
    palette.setColor(QtGui.QPalette.ColorRole.WindowText, QtCore.Qt.GlobalColor.white)
    app.setPalette(palette)

    window = MetalStorageManager()
    icon_path = ":/super_icon.png" if window._is_supe else ":/icon1.png"
    app.setWindowIcon(QtGui.QIcon(icon_path))
    window.setWindowIcon(QtGui.QIcon(icon_path))
    window.show()
    sys.exit(app.exec())
