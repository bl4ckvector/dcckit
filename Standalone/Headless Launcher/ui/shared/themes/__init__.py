"""Palette -> theme engine (pure Python, no Qt import).

A palette reduces to 4 PRIMITIVE roles; everything else is derived:
  ROLE_BG        global background          (darkest / most neutral)
  ROLE_TEXT      foreground text            (lightest)
  ROLE_SELECTED  active / selected accent   (most vivid: selected tab/row/toggle)
  ROLE_UNSELECTED inactive / non-selected   (mid brand: unselected tab/row/toggle)

build_tokens(bg, text, selected, unselected) -> the full DESIGN_TOKENS dict
(same 40 keys the app already uses). build_qss(tokens) -> an application-wide
Qt stylesheet string. assign_roles()/extract_palette() turn a palette image into
the 4 primitives automatically. Used by the preview harness AND the main app.
"""

import colorsys


# ----------------------------------------------------------------------------
# color helpers
# ----------------------------------------------------------------------------
def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex(r, g, b):
    f = lambda v: max(0, min(255, int(round(v))))
    return "#%02x%02x%02x" % (f(r), f(g), f(b))


def relative_luminance(h):
    """WCAG relative luminance (0..1)."""
    def lin(c):
        c /= 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = _rgb(h)
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _saturation(h):
    r, g, b = [c / 255.0 for c in _rgb(h)]
    return colorsys.rgb_to_hls(r, g, b)[2]


def adjust_l(h, delta):
    """Lighten (delta>0) / darken (delta<0) via HLS lightness."""
    r, g, b = [c / 255.0 for c in _rgb(h)]
    hh, l, s = colorsys.rgb_to_hls(r, g, b)
    l = max(0.0, min(1.0, l + delta))
    r, g, b = colorsys.hls_to_rgb(hh, l, s)
    return _hex(r * 255, g * 255, b * 255)


def mix(h1, h2, t):
    """Linear blend h1->h2 by t (0..1)."""
    a, b = _rgb(h1), _rgb(h2)
    return _hex(*[a[i] + (b[i] - a[i]) * t for i in range(3)])


def rgba(h, a):
    r, g, b = _rgb(h)
    return "rgba(%d, %d, %d, %s)" % (r, g, b, a)


def text_on(h):
    """Readable text color (black/white) on background h."""
    return "#0d0d0d" if relative_luminance(h) >= 0.34 else "#fafafa"


# palette-independent tokens
_FIXED = {
    "accent_success": "#34d399", "accent_error": "#ff5c66", "accent_warning": "#ffc24b",
    # Sizes are ~0.85x a prior scale (global 15% UI reduction).
    "spacing_xs": "3px", "spacing_sm": "7px", "spacing_md": "10px",
    "spacing_lg": "14px", "spacing_xl": "20px",
    "radius_sm": "7px", "radius_md": "9px", "radius_lg": "12px", "radius_xl": "17px",
    "font_family": "'Montserrat', 'Segoe UI Variable', 'Segoe UI', sans-serif",
    "font_size_base": "11px", "font_size_sm": "9px", "font_size_md": "10px",
    "font_size_lg": "14px", "font_size_xl": "18px",
}


def build_tokens(bg, text, selected, unselected):
    """4 primitive role colors -> full DESIGN_TOKENS dict (41 keys)."""
    dark = relative_luminance(bg) < 0.5   # dark theme?
    lift = (lambda d: adjust_l(bg, +d)) if dark else (lambda d: adjust_l(bg, -d))
    t = {
        # backgrounds (global bg + small lifts for surfaces)
        "bg_sidebar": adjust_l(bg, -0.02 if dark else +0.02),
        "bg_content": bg,
        "bg_card": rgba(lift(0.05), "0.96"),
        "bg_input": rgba(lift(0.03), "0.98"),
        "bg_input_hover": rgba(lift(0.07), "1.0"),
        "bg_table": lift(0.02),
        "bg_table_alt": lift(0.045),
        "bg_button": rgba(unselected, "0.95"),                 # secondary / unselected
        "bg_button_hover": rgba(adjust_l(unselected, +0.08), "1.0"),
        # accents (selected / active)
        "accent_primary": selected,
        "accent_primary_hover": adjust_l(selected, +0.10),
        "accent_primary_pressed": adjust_l(selected, -0.12),
        "accent_glow": rgba(selected, "0.30"),
        "accent_secondary": unselected,                        # ocean-blue (unselected role)
        # text hierarchy
        "text_primary": text,
        "text_secondary": adjust_l(text, -0.16 if dark else +0.16),
        "text_muted": adjust_l(text, -0.38 if dark else +0.38),
        "text_on_accent": text_on(selected),
        "text_disabled": adjust_l(text, -0.52 if dark else +0.52),
        # borders (low-alpha text)
        "border_soft": rgba(text, "0.08"),
        "border_light": rgba(text, "0.12"),
        "border_medium": rgba(text, "0.18"),
        "border_strong": rgba(text, "0.28"),
        "border_focus": selected,
        "border_accent": selected,
    }
    t.update(_FIXED)
    return t


def assign_roles(hex_list):
    """Map an ordered list of palette hexes -> (bg, text, selected, unselected)."""
    colors = [h if h.startswith("#") else "#" + h for h in hex_list]
    colors = sorted(set(colors), key=relative_luminance)
    if len(colors) < 2:
        c = colors[0] if colors else "#1f1e19"
        return (c, "#fafafa", "#68cfeb", "#1f4b5d")
    bg = colors[0]
    text = colors[-1]
    middle = colors[1:-1] or [colors[0], colors[-1]]
    selected = max(middle, key=lambda h: _saturation(h) * (0.4 + 0.6 * relative_luminance(h)))
    rest = [c for c in middle if c != selected]
    unselected = max(rest, key=relative_luminance) if rest else adjust_l(selected, -0.25)
    return (bg, text, selected, unselected)


def extract_palette(image_path, n=12):
    """Dominant hex colors from an image (most-frequent first)."""
    from PIL import Image
    img = Image.open(image_path).convert("RGB")
    q = img.quantize(colors=n, method=Image.Quantize.FASTOCTREE)
    pal = q.getpalette()
    out = []
    for cnt, idx in sorted(q.getcolors() or [], reverse=True):
        r, g, b = pal[idx * 3:idx * 3 + 3]
        out.append(_hex(r, g, b))
    return out


def load_theme(module):
    """Given a theme module (with ROLE_* attrs + ROLE_OVERRIDES), return tokens."""
    bg = getattr(module, "ROLE_BG")
    text = getattr(module, "ROLE_TEXT")
    selected = getattr(module, "ROLE_SELECTED")
    unselected = getattr(module, "ROLE_UNSELECTED")
    ov = getattr(module, "ROLE_OVERRIDES", {}) or {}
    bg = ov.get("ROLE_BG", bg); text = ov.get("ROLE_TEXT", text)
    selected = ov.get("ROLE_SELECTED", selected); unselected = ov.get("ROLE_UNSELECTED", unselected)
    return build_tokens(bg, text, selected, unselected)


def build_qss(t):
    """Application-wide Qt stylesheet from a tokens dict. Token-driven so it
    reflects ANY palette accurately (selected vs unselected states)."""
    return f"""
    QWidget {{ background-color: {t['bg_content']}; color: {t['text_primary']};
        font-family: {t['font_family']}; font-size: {t['font_size_base']}; }}
    /* Frameless main window: the rounded #windowFrame card paints the background,
       so the QMainWindow itself stays transparent (rounded corners show). */
    QMainWindow {{ background: transparent; }}
    QToolTip {{ background-color: {t['bg_sidebar']}; color: {t['text_primary']};
        border: 1px solid {t['border_medium']}; border-radius: {t['radius_sm']}; padding: 4px 8px; }}

    QTabWidget::pane {{ border: none; background: transparent; top: 0px; }}
    QTabBar {{ background-color: transparent; border: none; padding: 0px; }}
    QTabBar::tab {{ background-color: transparent; color: {t['text_secondary']};
        border: 1px solid {t['border_medium']}; border-radius: {t['radius_lg']};
        padding: 5px 20px; font-weight: 600; font-size: 8px; min-width: 80px; margin-right: 6px; }}
    QTabBar::tab:hover {{ color: {t['text_primary']}; border-color: {t['accent_primary']}; background-color: transparent; }}
    QTabBar::tab:selected {{ background-color: {t['accent_primary']}; color: {t['text_on_accent']}; border: none; font-weight: 700; }}
    QTabBar::tab:last {{ margin-right: 0px; }}

    QPushButton {{ background-color: {t['bg_button']}; color: {t['text_primary']};
        border: 1px solid {t['border_medium']}; border-radius: {t['radius_sm']};
        padding: 7px 16px; font-weight: 600; }}
    QPushButton:hover {{ background-color: {t['bg_button_hover']}; border-color: {t['border_strong']}; }}
    QPushButton:pressed {{ background-color: {t['accent_primary_pressed']}; }}
    QPushButton:disabled {{ background-color: {t['bg_input']}; color: {t['text_disabled']};
        border-color: {t['border_soft']}; }}
    QPushButton#primary {{ background-color: {t['accent_primary']}; color: {t['text_on_accent']};
        border: none; }}
    QPushButton#primary:hover {{ background-color: {t['accent_primary_hover']}; }}

    QLineEdit, QComboBox, QSpinBox {{ background-color: {t['bg_input']};
        color: {t['text_primary']}; border: 1px solid {t['border_medium']};
        border-radius: {t['radius_sm']}; padding: 6px 10px; selection-background-color: {t['accent_primary']};
        selection-color: {t['text_on_accent']}; }}
    QLineEdit:focus, QComboBox:focus {{ border: 1px solid {t['border_focus']}; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox QAbstractItemView {{ background-color: {t['bg_sidebar']}; color: {t['text_primary']};
        border: 1px solid {t['border_medium']}; selection-background-color: {t['accent_primary']};
        selection-color: {t['text_on_accent']}; outline: none; }}

    QGroupBox {{ background-color: {t['bg_card']}; border: 1px solid {t['border_light']};
        border-radius: {t['radius_lg']}; margin-top: 14px; padding: 14px; font-weight: 700; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 6px;
        color: {t['accent_primary']}; }}

    QTableWidget, QTableView {{ background-color: {t['bg_table']}; alternate-background-color: {t['bg_table_alt']};
        color: {t['text_primary']}; gridline-color: {t['border_soft']};
        border: 1px solid {t['border_light']}; border-radius: {t['radius_md']};
        selection-background-color: {t['accent_primary']}; selection-color: {t['text_on_accent']}; }}
    QTableWidget::item {{ padding: 6px; }}
    QTableWidget::item:selected {{ background-color: {t['accent_primary']}; color: {t['text_on_accent']}; }}
    QHeaderView::section {{ background-color: {t['bg_sidebar']}; color: {t['text_secondary']};
        padding: 7px 8px; border: none; border-bottom: 2px solid {t['border_accent']};
        font-weight: 700; font-size: {t['font_size_sm']}; }}

    QCheckBox {{ color: {t['text_primary']}; spacing: 8px; }}
    QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px;
        border: 1px solid {t['border_strong']}; background: {t['bg_button']}; }}
    QCheckBox::indicator:checked {{ background: {t['accent_primary']}; border-color: {t['accent_primary']}; }}

    QProgressBar {{ background-color: {t['bg_input']}; border: 1px solid {t['border_light']};
        border-radius: {t['radius_sm']}; text-align: center; color: {t['text_primary']}; height: 14px; }}
    QProgressBar::chunk {{ background-color: {t['accent_primary']}; border-radius: {t['radius_sm']}; }}

    QScrollBar:vertical {{ background: {t['bg_content']}; width: 12px; margin: 0; }}
    QScrollBar:horizontal {{ background: {t['bg_content']}; height: 12px; margin: 0; }}
    QScrollBar::handle {{ background: {t['bg_button']}; border-radius: 6px; min-height: 28px; min-width: 28px; }}
    QScrollBar::handle:hover {{ background: {t['accent_primary']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QLabel {{ background: transparent; }}
    """
