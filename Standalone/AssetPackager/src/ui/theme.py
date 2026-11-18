"""
theme.py
--------
Dark Fusion stylesheet for the standalone Asset Delivery Packager window.

Applied only by the standalone launcher (`launch_standalone`); when the widget
is embedded inside METAL it inherits the host application's palette instead, so
nothing here is forced on an embedding parent.
"""

from __future__ import annotations

DARK_STYLE = """
QWidget {
    background-color: #2b2b2b;
    color: #e6e6e6;
    font-size: 12px;
}
QGroupBox {
    border: 1px solid #3c3f41;
    border-radius: 6px;
    margin-top: 10px;
    padding: 8px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: #9aa7b0;
}
QLineEdit, QComboBox, QPlainTextEdit {
    background-color: #1e1e1e;
    border: 1px solid #3c3f41;
    border-radius: 4px;
    padding: 4px;
    selection-background-color: #4a6987;
}
QLineEdit:focus, QComboBox:focus {
    border: 1px solid #5a8fbf;
}
QPlainTextEdit {
    font-family: "Consolas", "Courier New", monospace;
    font-size: 11px;
}
QPushButton {
    background-color: #3c3f41;
    border: 1px solid #4a4d4f;
    border-radius: 4px;
    padding: 6px 14px;
}
QPushButton:hover { background-color: #46494b; }
QPushButton:pressed { background-color: #2f6fb0; }
QPushButton:disabled { color: #777; background-color: #333; }
QPushButton#runButton {
    background-color: #2f6fb0;
    border: 1px solid #3a82cc;
    font-weight: bold;
}
QPushButton#runButton:hover { background-color: #3a82cc; }
QPushButton#runButton:disabled { background-color: #34495e; }
QRadioButton, QCheckBox { spacing: 6px; }
QListWidget {
    background-color: #1e1e1e;
    border: 1px solid #3c3f41;
    border-radius: 4px;
}
QListWidget::item:selected { background-color: #2f6fb0; }
QProgressBar {
    background-color: #1e1e1e;
    border: 1px solid #3c3f41;
    border-radius: 4px;
    min-height: 20px;
    text-align: center;
}
QProgressBar::chunk { background-color: #2f6fb0; border-radius: 3px; }
QTabWidget::pane { border: 1px solid #3c3f41; border-radius: 4px; }
QTabBar::tab {
    background-color: #2b2b2b;
    border: 1px solid #3c3f41;
    padding: 6px 14px;
}
QTabBar::tab:selected { background-color: #3c3f41; }
QLabel#statusLabel { color: #9aa7b0; }
"""
