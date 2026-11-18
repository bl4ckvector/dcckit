"""Passes-table redesign PREVIEW -- renders the modern Render Passes table
offscreen to a PNG so the design can be iterated without touching the real app.

Run from the package root:
  set QT_QPA_PLATFORM=offscreen
  python scripts/passes_preview.py [--name passes_table_v1]

Prototypes the modern look (muted uppercase headers, airy rows, hairline
dividers, aqua selected row, modern checkbox, Enabled/Disabled status pill).
Once approved, the delegate + QSS port into ui/shared/widgets.py + func/app_core.py.
ASCII output only.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QLabel, QTableWidget,
    QTableWidgetItem, QHeaderView, QStyledItemDelegate, QStyleOptionViewItem, QStyle,
    QAbstractItemView,
)
from PySide6.QtCore import Qt, QRect
from PySide6.QtGui import QColor, QPainter, QFontDatabase, QFont

from ui.shared.widgets import DESIGN_TOKENS as T, PassStatusDelegate
from ui.shared.themes import rgba


def _load_font(app):
    _mv = os.path.join(ROOT, "res", "fonts", "Montserrat-Variable.ttf")
    if os.path.exists(_mv):
        _i = QFontDatabase.addApplicationFont(_mv)
        _f = QFontDatabase.applicationFontFamilies(_i)
        if _f:
            app.setFont(QFont(_f[0], 9))
            return
    win = os.environ.get("WINDIR", r"C:\Windows")
    for ttf in ("segoeui.ttf", "arial.ttf"):
        p = os.path.join(win, "Fonts", ttf)
        if os.path.exists(p):
            fid = QFontDatabase.addApplicationFont(p)
            fams = QFontDatabase.applicationFontFamilies(fid)
            if fams:
                app.setFont(QFont(fams[0], 10))
                return


# PassStatusDelegate is now imported from ui.shared.widgets (the real one) so this
# preview validates the actual shipped delegate.


def _qss():
    return f"""
    QWidget {{ background-color: {T['bg_content']}; color: {T['text_primary']}; }}
    QTableWidget {{
        background-color: {T['bg_card']};
        border: 1px solid {T['border_light']};
        border-radius: {T['radius_md']};
        gridline-color: transparent;
        outline: none;
        font-size: {T['font_size_base']};
        selection-background-color: {rgba(T['accent_primary'], '0.14')};
        selection-color: {T['text_primary']};
    }}
    QTableWidget::item {{
        border-bottom: 1px solid {T['border_soft']};
        padding: 0px 14px;
        color: {T['text_secondary']};
    }}
    QTableWidget::item:hover {{ background-color: {rgba(T['accent_primary'], '0.06')}; }}
    QTableWidget::item:selected {{
        background-color: {rgba(T['accent_primary'], '0.14')};
        color: {T['text_primary']};
    }}
    QHeaderView::section {{
        background-color: {T['bg_sidebar']};
        color: {T['text_muted']};
        padding: 12px 14px;
        border: none;
        border-bottom: 1px solid {T['border_medium']};
        font-size: {T['font_size_sm']};
        font-weight: 600;
    }}
    QTableCornerButton::section {{ background: {T['bg_sidebar']}; border: none; }}
    QTableWidget::indicator {{ width: 16px; height: 16px; }}
    QTableWidget::indicator:unchecked {{
        border: 1.5px solid {T['border_strong']};
        border-radius: 4px; background: {T['bg_input']};
    }}
    QTableWidget::indicator:unchecked:hover {{ border-color: {rgba(T['accent_primary'], '0.7')}; }}
    QTableWidget::indicator:checked {{
        border: 1.5px solid {T['accent_primary']};
        border-radius: 4px; background: rgba(104, 207, 235, 0.15);
        image: url(:/icons/check_aqua.png);
    }}
    QScrollBar:vertical {{ background: transparent; width: 10px; }}
    QScrollBar::handle:vertical {{ background: {T['bg_button']}; border-radius: 5px; min-height: 24px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
    """


SAMPLE = [
    ("beauty_rgba", "/render/$HIP/beauty/beauty.$F4.exr", True),
    ("diffuse_direct", "/render/$HIP/diffuse/diffuse.$F4.exr", True),
    ("specular_direct", "/render/$HIP/spec/spec.$F4.exr", False),
    ("shadow_matte", "/render/$HIP/shadow/shadow.$F4.exr", True),
    ("cryptomatte_obj", "/render/$HIP/crypto/crypto.$F4.exr", False),
    ("ambient_occlusion", "/render/$HIP/ao/ao.$F4.exr", True),
]


def build_widget():
    root = QWidget(); root.setFixedSize(1040, 520)
    lay = QVBoxLayout(root); lay.setContentsMargins(28, 24, 28, 24); lay.setSpacing(12)

    title = QLabel("Render Passes")
    title.setStyleSheet(f"font-size: 18px; font-weight: 800; color: {T['text_primary']}; background: transparent;")
    lay.addWidget(title)

    tbl = QTableWidget(len(SAMPLE), 4)
    tbl.setHorizontalHeaderLabels(["PASS NAME", "OUTPUT PATH", "RESOLUTION", "STATUS"])
    tbl.verticalHeader().hide()
    tbl.verticalHeader().setDefaultSectionSize(32)   # matches the app's reduced row height
    tbl.setShowGrid(False)
    tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
    tbl.setSelectionMode(QAbstractItemView.ExtendedSelection)
    tbl.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    hdr = tbl.horizontalHeader()
    hdr.setSectionResizeMode(0, QHeaderView.Interactive)
    hdr.setSectionResizeMode(1, QHeaderView.Stretch)
    hdr.setSectionResizeMode(2, QHeaderView.Fixed)
    hdr.setSectionResizeMode(3, QHeaderView.Fixed)
    tbl.setColumnWidth(0, 230); tbl.setColumnWidth(2, 150); tbl.setColumnWidth(3, 130)

    # the #1F4B5D ocean resolution boxes (mirrors _pres_ss_default in app_core)
    _ocean = T['accent_secondary']
    _res_ss = (
        "QLineEdit { background: " + _ocean + "; color: #f0f4f6;"
        " border: 1px solid rgba(120,120,145,0.40); border-radius: 3px;"
        " padding: 2px 3px; font-size: 11px; }"
    )

    for r, (name, path, on) in enumerate(SAMPLE):
        it = QTableWidgetItem(name)
        it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
        it.setCheckState(Qt.Checked if on else Qt.Unchecked)
        tbl.setItem(r, 0, it)
        tbl.setItem(r, 1, QTableWidgetItem(path))
        res_w = QWidget(); res_w.setStyleSheet("background: transparent;")
        rl = QHBoxLayout(res_w); rl.setContentsMargins(3, 3, 3, 3); rl.setSpacing(3)
        wbox = QLineEdit("4448"); wbox.setAlignment(Qt.AlignCenter); wbox.setStyleSheet(_res_ss)
        hbox = QLineEdit("3096"); hbox.setAlignment(Qt.AlignCenter); hbox.setStyleSheet(_res_ss)
        rl.addWidget(wbox); rl.addWidget(hbox)
        tbl.setCellWidget(r, 2, res_w)
        tbl.setItem(r, 3, QTableWidgetItem("Enabled" if on else "Disabled"))
    tbl.setItemDelegateForColumn(3, PassStatusDelegate(tbl))
    tbl.selectRow(0)
    lay.addWidget(tbl)

    cnt = QLabel("%d passes" % len(SAMPLE))
    cnt.setStyleSheet(f"font-size: 11px; color: {T['text_muted']}; background: transparent;")
    lay.addWidget(cnt)

    root.setStyleSheet(_qss())
    return root


def main():
    name = "passes_table_v1"
    if "--name" in sys.argv:
        name = sys.argv[sys.argv.index("--name") + 1]
    app = QApplication.instance() or QApplication(["passes", "-platform", "offscreen"])
    try:
        import res_rc  # register :/icons (the checkmark image) for the preview
    except ImportError:
        print("[WARN] res_rc absent - checkmark image will not load in preview")
    _load_font(app)
    w = build_widget()
    w.show(); app.processEvents(); app.processEvents()
    out_dir = os.path.join(ROOT, "scratch", "theme_previews")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, name + ".png")
    if w.grab().save(out, "PNG") and os.path.getsize(out) > 0:
        print("[OK] preview saved: %s" % os.path.abspath(out)); return 0
    print("[FAIL] save failed"); return 1


if __name__ == "__main__":
    sys.exit(main())
