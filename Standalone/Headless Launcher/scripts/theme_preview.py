"""Theme preview harness -- render a kitchen-sink of UI elements with a candidate
palette to a PNG, OFFSCREEN (no desktop / no exe rebuild needed).

Usage (from the package root):
  set QT_QPA_PLATFORM=offscreen
  python scripts/theme_preview.py <palette_image>            # extract + auto-assign roles
  python scripts/theme_preview.py ui.shared.themes.ocean_clustr   # a theme module
  python scripts/theme_preview.py "#1F1E19,#FAFAFA,#68CFEB,#1F4B5D"  # bg,text,selected,unselected
  python scripts/theme_preview.py <input> --name my_label    # output name override

Output: scratch/theme_previews/<name>.png   (printed as an absolute path)
ASCII output only.
"""
import importlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QGridLayout, QTabWidget, QTableWidget, QTableWidgetItem, QCheckBox,
    QLineEdit, QComboBox, QGroupBox, QProgressBar, QFrame, QAbstractItemView,
)
from PySide6.QtCore import Qt

from ui.shared.themes import (
    build_tokens, build_qss, load_theme, extract_palette, assign_roles,
)


def _load_preview_font(app):
    """Offscreen Qt has no usable system font DB -> text renders as tofu boxes.
    Load a real Windows TTF explicitly so the preview screenshot is readable.
    (Preview-only; the real app loads its own fonts.)"""
    from PySide6.QtGui import QFontDatabase, QFont
    _mv = os.path.join(ROOT, "res", "fonts", "Montserrat-Variable.ttf")
    if os.path.exists(_mv):
        _i = QFontDatabase.addApplicationFont(_mv)
        _f = QFontDatabase.applicationFontFamilies(_i)
        if _f:
            app.setFont(QFont(_f[0], 9))
            return _f[0]
    win = os.environ.get("WINDIR", r"C:\Windows")
    for ttf in ("segoeui.ttf", "arial.ttf", "tahoma.ttf"):
        p = os.path.join(win, "Fonts", ttf)
        if os.path.exists(p):
            fid = QFontDatabase.addApplicationFont(p)
            fams = QFontDatabase.applicationFontFamilies(fid)
            if fams:
                app.setFont(QFont(fams[0], 10))
                return fams[0]
    return None


def _resolve(arg):
    """Return (tokens, roles(bg,text,sel,unsel), name)."""
    if "," in arg and arg.strip().startswith("#"):
        parts = [p.strip() for p in arg.split(",")]
        bg, text, sel, unsel = (parts + parts[-1:] * 4)[:4]
        return build_tokens(bg, text, sel, unsel), (bg, text, sel, unsel), "custom"
    if os.path.exists(arg):
        pal = extract_palette(arg)
        roles = assign_roles(pal)
        name = os.path.splitext(os.path.basename(arg))[0]
        return build_tokens(*roles), roles, name
    # else: a theme module
    mod = importlib.import_module(arg)
    roles = (mod.ROLE_BG, mod.ROLE_TEXT, mod.ROLE_SELECTED, mod.ROLE_UNSELECTED)
    return load_theme(mod), roles, getattr(mod, "THEME_NAME", arg.split(".")[-1])


def _swatch(hexcol, label):
    f = QFrame()
    f.setFixedSize(150, 54)
    f.setStyleSheet("background-color: %s; border-radius: 8px;" % hexcol)
    lab = QLabel("%s\n%s" % (label, hexcol.upper()), f)
    lab.setGeometry(8, 6, 140, 42)
    # readable label text over the swatch
    from ui.shared.themes import text_on
    lab.setStyleSheet("background: transparent; color: %s; font-weight: 700; font-size: 10px;" % text_on(hexcol))
    return f


def build_kitchen_sink(tokens, roles, name):
    bg, text, sel, unsel = roles
    root = QWidget()
    root.setFixedSize(1180, 860)
    outer = QVBoxLayout(root)
    outer.setContentsMargins(26, 22, 26, 22)
    outer.setSpacing(16)

    # Header + role swatches
    title = QLabel("Theme preview:  %s" % name)
    title.setStyleSheet("font-size: 22px; font-weight: 800; color: %s; background: transparent;" % tokens["accent_primary"])
    outer.addWidget(title)
    sw = QHBoxLayout(); sw.setSpacing(12)
    for col, lab in ((bg, "BG (global)"), (unsel, "UNSELECTED"), (sel, "SELECTED"), (text, "TEXT")):
        sw.addWidget(_swatch(col, lab))
    sw.addStretch(1)
    outer.addLayout(sw)

    # Tabs
    tabs = QTabWidget()
    for i, n in enumerate(("Selected Tab", "Local Render", "Deadline")):
        p = QWidget(); pl = QVBoxLayout(p)
        pl.addWidget(QLabel("Tab content for '%s'. Selected tab uses the SELECTED color;\nthe others use the unselected surface." % n))
        pl.addStretch(1)
        tabs.addTab(p, n)
    tabs.setCurrentIndex(0)
    outer.addWidget(tabs)

    mid = QHBoxLayout(); mid.setSpacing(16)

    # Table (row 0 selected)
    table = QTableWidget(5, 4)
    table.setHorizontalHeaderLabels(["Pass", "Status", "Output", "Pri"])
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    rows = [
        ("beauty", "Analyzing", "/render/beauty.$F4.exr", "50"),
        ("diffuse", "Done", "/render/diff.$F4.exr", "50"),
        ("specular", "Failed", "/render/spec.$F4.exr", "60"),
        ("shadow", "Waiting", "/render/shad.$F4.exr", "50"),
        ("ao", "Waiting", "/render/ao.$F4.exr", "40"),
    ]
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            table.setItem(r, c, QTableWidgetItem(v))
    table.selectRow(0)
    table.setFixedHeight(220)
    mid.addWidget(table, 2)

    # Controls
    ctl = QGroupBox("Controls")
    g = QGridLayout(ctl)
    cb1 = QCheckBox("Checked toggle"); cb1.setChecked(True)
    cb2 = QCheckBox("Unchecked toggle")
    primary = QPushButton("Primary / Render"); primary.setObjectName("primary")
    secondary = QPushButton("Secondary")
    disabled = QPushButton("Disabled"); disabled.setEnabled(False)
    le = QLineEdit(); le.setPlaceholderText("Frame range e.g. 1-100")
    combo = QComboBox(); combo.addItems(["Karma", "RenderMan", "Mantra"])
    g.addWidget(cb1, 0, 0); g.addWidget(cb2, 0, 1)
    g.addWidget(primary, 1, 0); g.addWidget(secondary, 1, 1)
    g.addWidget(disabled, 2, 0)
    g.addWidget(QLabel("Renderer:"), 3, 0); g.addWidget(combo, 3, 1)
    g.addWidget(QLabel("Range:"), 4, 0); g.addWidget(le, 4, 1)
    mid.addWidget(ctl, 1)
    outer.addLayout(mid)

    # Status pills + progress
    bottom = QHBoxLayout(); bottom.setSpacing(10)
    pills = [("Analyzing", tokens["accent_primary"]), ("Done", tokens["accent_success"]),
             ("Failed", tokens["accent_error"]), ("Waiting", tokens["text_muted"])]
    for lab, col in pills:
        from ui.shared.themes import rgba, text_on
        p = QLabel("  %s  " % lab)
        p.setStyleSheet("background-color: %s; color: %s; border-radius: 11px; padding: 5px 14px; font-weight: 700;"
                        % (rgba(col, "0.20"), col))
        bottom.addWidget(p)
    bottom.addStretch(1)
    outer.addLayout(bottom)

    prog = QProgressBar(); prog.setValue(62)
    outer.addWidget(prog)

    return root


def main():
    args = sys.argv[1:]
    if not args:
        print("[FAIL] usage: python scripts/theme_preview.py <image|module|hexes> [--name X]")
        return 2
    name_override = None
    if "--name" in args:
        i = args.index("--name"); name_override = args[i + 1]; args = args[:i] + args[i + 2:]
    src = args[0]

    app = QApplication.instance() or QApplication(["preview", "-platform", "offscreen"])
    _load_preview_font(app)
    try:
        tokens, roles, name = _resolve(src)
    except Exception as e:
        print("[FAIL] could not resolve palette '%s': %s" % (src, e)); return 1
    name = name_override or name

    w = build_kitchen_sink(tokens, roles, name)
    w.setStyleSheet(build_qss(tokens))
    w.show()
    app.processEvents()
    app.processEvents()
    pm = w.grab()

    out_dir = os.path.join(ROOT, "scratch", "theme_previews")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "%s.png" % name)
    ok = pm.save(out, "PNG")
    if ok and os.path.getsize(out) > 0:
        print("[OK] roles bg=%s text=%s selected=%s unselected=%s" % roles)
        print("[OK] preview saved: %s" % os.path.abspath(out))
        return 0
    print("[FAIL] could not save preview PNG"); return 1


if __name__ == "__main__":
    sys.exit(main())
