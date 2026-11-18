# themes.py — shared Qt stylesheet for all Maya pipeline tools
# Single source of truth. Individual tool theme files re-export from here.

THEME_STYLESHEET = r"""
    QDialog { background-color: #2d2d2d; color: #ffffff; }
    QGroupBox { border: 1px solid #555555; border-radius: 6px; margin-top: 10px; }
    QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; padding: 0 5px; }
    QLabel, QRadioButton, QCheckBox { color: #dddddd; }
    QPushButton { background-color: #4a4a4a; color: #ffffff; border: none; padding: 6px; border-radius: 4px; }
    QPushButton:hover { background-color: #6a6a6a; }
    QPushButton:pressed { background-color: #3a3a3a; }
    QListWidget, QLineEdit, QSpinBox, QComboBox { background-color: #3a3a3a; color: #ffffff; border: 1px solid #555555; border-radius: 4px; }
    QScrollBar:vertical { background: #3a3a3a; width:12px; margin: 0; }
    QScrollBar::handle:vertical { background: #5a5a5a; min-height:20px; border-radius:4px; }
    QScrollBar::handle:vertical:hover { background: #7a7a7a; }
    QTextEdit { background-color: #3a3a3a; color: #ffffff; border: 1px solid #555555; border-radius: 4px; }
    QCheckBox::indicator { width: 16px; height: 16px; }
    QCheckBox::indicator:unchecked { background-color: #3a3a3a; border: 1px solid #555555; border-radius: 3px; }
    QCheckBox::indicator:checked { background-color: #48bb78; border: 1px solid #48bb78; border-radius: 3px; }
"""


# The QubeX / ModelQC panel look: flat dark buttons, blue accents, rounded
# groups. Moved here verbatim from QubeX's Model Utility so QubeX and Plinth
# share one copy. Pair with ui_banner.PaintedBanner.
PANEL_STYLESHEET = """
QWidget                     { background-color:#2d2d2d; color:#e0e0e0; font-size:12px; }
QGroupBox                   { border:1px solid #404040; border-radius:5px;
                               margin-top:8px; padding-top:6px; }
QGroupBox::title            { subcontrol-origin:margin; padding:0 6px; color:#b0b0b0; }
QPushButton                 { background:#3e3e3e; border:none; padding:5px 10px;
                               border-radius:4px; color:#e0e0e0; }
QPushButton:hover           { background:#525252; }
QPushButton:pressed         { background:#272727; }
QPushButton:disabled        { background:#2a2a2a; color:#606060; }
QLineEdit                   { background:#3a3a3a; border:1px solid #555; border-radius:4px;
                               padding:3px 8px; color:#e0e0e0; }
QLineEdit:focus             { border:1px solid #4a90d9; }
QComboBox                   { background:#3e3e3e; border:1px solid #555; border-radius:4px;
                               padding:3px 8px; }
QComboBox::drop-down        { border:none; width:20px;
                               subcontrol-origin:padding; subcontrol-position:top right; }
QComboBox::down-arrow       { width:10px; height:10px; }
QComboBox QAbstractItemView { background:#3e3e3e; selection-background-color:#525252; }
QSpinBox                    { background:#3a3a3a; border:1px solid #555; border-radius:4px;
                               padding:3px 8px; color:#e0e0e0; }
QListWidget                 { background:#2a2a2a; border:1px solid #404040; border-radius:4px; }
QListWidget::item:selected  { background:#3a5a7a; color:#fff; }
QScrollArea                 { border:none; }
QScrollBar:vertical         { background:#2a2a2a; width:10px; margin:0; }
QScrollBar::handle:vertical { background:#555; min-height:20px; border-radius:4px; }
QScrollBar::handle:vertical:hover { background:#777; }
QRadioButton::indicator           { width:14px; height:14px; }
QRadioButton::indicator:unchecked { background:#3a3a3a; border:1px solid #555; border-radius:7px; }
QRadioButton::indicator:checked   { background:#4a90d9; border:1px solid #4a90d9; border-radius:7px; }
"""

PANEL_SUCCESS = "#48bb78"
PANEL_ERROR = "#e05252"
PANEL_INFO = "#6ab0e0"
