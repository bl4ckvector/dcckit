"""ui/shared/theme3.py

The 3.0 palette -- VOLCANIC ASH, orange and blue -- as the flat dict every
painter in the 3.0 look takes.

PORTED FROM `design/ztheme.volcanic_ash()`. The hexes below are TYPED OFF THE
REFERENCE SHEETS' OWN PRINTED LABELS, not read by a colour quantiser: on this
project a quantiser once returned an "accent" that turned out to be the
Pinterest chrome's own *Discover more* button, a colour not in the palette at
all. Do not "clean these up" against a picker.

    VOLCANIC ASH (@pixelaphic)   #FB5607 orange   #212529 charcoal
    CLUSTR STUDIO                #36ECDE neon mint   #00203F core navy

WHY THIS EXISTS BESIDE `DESIGN_TOKENS`. `ui/shared/widgets.py` still owns the
2.0 ocean/aqua theme, and the whole app is still styled from it. The 3.0
overhaul lands screen by screen, so for a while both palettes are live: 3.0
surfaces read from here, everything else keeps reading DESIGN_TOKENS. When the
last screen lands, DESIGN_TOKENS goes and this becomes the only theme.

A DICT AND NOT A MODULE OF CONSTANTS, kept from the harness on purpose: a
painter takes the palette as an argument, so a screen can be rendered in a
different one without patching an import. That is how these rounds were
iterated and it is how the next re-skin will be.

ASCII-only source. hou / pxr are never imported here.
"""

import os

from PySide6.QtGui import QFont, QFontDatabase

#: The two ends of every mix. Not palette choices -- blend endpoints.
#:
#: `text` and `white` are DELIBERATELY DIFFERENT and must stay that way:
#:   text   #FFFFFF  what letterforms are painted in. Pure, on Harshal's call:
#:                   *"Keep pure white color to the texts wherever we have
#:                   white text make them pure white."*
#:   white  #F5EFE9  the LIGHT colour -- the endpoint every glow, bevel, rim and
#:                   specular blends toward. Warm on purpose: a glow ramping to
#:                   pure white on an orange palette goes chalky at its core and
#:                   stops looking like light.
WHITE = "#F5EFE9"
INK_DARK = "#060607"

UI_FAMILY = "Montserrat"

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
FONT_DIR = os.path.join(_ROOT, "res", "fonts")


def load_fonts():
    """Register the bundled face with Qt. Safe to call more than once.

    Returns True when UI_FAMILY is actually available afterwards. CALLERS CHECK
    THAT RETURN VALUE rather than assuming: a font that failed to load is
    invisible until somebody looks at a screenshot, and offscreen a missing face
    renders as tofu boxes rather than raising.

    In the app the font normally arrives through `res_rc.py` (app.py loads
    `:/fonts/...`), so this is the fallback path for a source run or a test.
    """
    if UI_FAMILY in QFontDatabase.families():
        return True
    fid = QFontDatabase.addApplicationFont(":/fonts/Montserrat-Variable.ttf")
    if fid == -1 and os.path.isdir(FONT_DIR):
        for name in sorted(os.listdir(FONT_DIR)):
            if name.lower().endswith((".ttf", ".otf")):
                QFontDatabase.addApplicationFont(os.path.join(FONT_DIR, name))
    return UI_FAMILY in QFontDatabase.families()


def font(px, weight=QFont.Weight.Medium, spacing=0.0):
    """A Montserrat face at an exact PIXEL size.

    PIXELS AND NOT POINTS, deliberately. A point size is resolved against the
    device DPI, so the same number lands at a different size on a 4K screen than
    in the offscreen render the design was approved from -- and a screen whose
    type does not match the approved picture is a screen nobody approved.
    """
    f = QFont(UI_FAMILY)
    f.setPixelSize(int(px))
    f.setWeight(weight)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


# --- surface behaviour -------------------------------------------------------
# The numbers Harshal approved on the sibling tool, carried across unchanged so
# this is a port of a look he has already signed off, not a fresh guess wearing
# its clothes.
_SURFACE = {
    "radius": 18,        # corner radius of a card
    "card_alpha": 0.72,  # cards are see-through, so the window's glow shows
    "sheen_top": 0.075,  # the white gradient across a card, at its top edge
    "sheen_bottom": 0.018,
    "bevel": 0.20,       # the 1px lit line just inside the top edge
    # FILM GRAIN, APP-WIDE. 0 = off, and 0 is what ships (Harshal, 2026-09-02:
    # the background "feels grainy grainy... very noisy"). It was 8. Measured
    # afterwards: with grain off the biggest single-pixel step in a clean strip
    # is already 1 level with ZERO steps of >=2, so the grain was not breaking
    # any band -- it was the noise. See the note in `controls3.drop_card`.
    # The splash keeps its own grain (`splash_v3.grain`), a separate surface he
    # has not objected to.
    "grain": 0,
    "rim_gain": 1.00,    # how bright an interactive element's edge glow is
    "spill": 0.72,       # how much of it lands OUTSIDE the element
    "prism": 0.30,       # the diagonal light shafts
    "grad_top": 0.38,
    "grad_mid": 0.06,
    "grad_bot": 0.35,
    "row_stripe": 0.10,
    # THE DROP AREA GETS ITS OWN THREE NUMBERS, because it is not a card -- it
    # is a card the size of the window. At the normal 0.72/0.38/0.35 one panel
    # covering ~85% of the screen SWALLOWS the aurora and the palette survives
    # only as a coloured rim, which is the exact "framed" look the aurora exists
    # to avoid. Rendered and looked at, not reasoned about.
    "drop_alpha": 0.34,
    "drop_grad_top": 0.30,
    "drop_grad_bot": 0.14,
}


def volcanic_ash():
    """THE APPROVED 3.0 PALETTE. Orange leads, blue answers, no purple.

    Harshal, 2026-08-29: *"lets go wiht this palette but i want to have a very
    subtle pinch or tint from this too"*, then *"just like this but dont add
    purple, just orange and blue."*

    THE GROUND IS NOT THE SHEET'S #212529, and that is a measurement not a
    preference. As a CARD tone that charcoal is right and it is used as one
    below. As the WINDOW it is three times too bright -- relative luminance
    0.0172 against 0.0057 for the ground he approved -- and every additive glow
    is laid over the window. Lift the floor and the blooms clip toward white
    instead of building, which is the flat look this treatment exists to avoid.

    THE BLUE IS CORE NAVY, LIFTED. #00203F is the palette's only true blue and
    its value is 0.25 -- too dark to glow at all; dropped in as-is it adds
    nothing and the right side stays black. #1C7FDB is that same hue at a value
    a bloom can actually carry. The cyan is Neon Mint untouched, and it does the
    bright outer edges where the blue would go muddy.
    """
    orange = "#FB5607"      # Volcanic Ash, off the label
    amber = "#FF8A2B"       # the orange lifted, for the warm side's outer edge
    ember = "#C24405"       # ... and deepened, for its far corner
    cyan = "#36ECDE"        # Clustr Neon Mint, off the label
    blue = "#1C7FDB"        # Clustr Core Navy at the value a glow needs

    tok = {
        "name": "volcanic_ash",
        "label": "VOLCANIC ASH  -  orange and blue",
        "bg": "#0D1014",
        "surface": "#0D0C0E",
        "panel": "#12151A",
        "card": "#15181D",
        "card_hover": "#1D2128",
        "card_off": "#0C0B0D",
        "field": "#100E11",
        "line": "#212630",
        "track": "#181B21",
        "pill_bg": "#15181D",
        # text: one ramp from the ground toward the paper
        "text": "#FFFFFF",
        "text_dim": "#A09D99",
        "text_faint": "#787674",
        "text_off": "#504F4E",
        # meaning
        "accent": orange,
        "blue": blue,
        "cyan": cyan,
        "ok": "#00E6A0",
        "white": WHITE,
        "ink_dark": INK_DARK,
        "font": UI_FAMILY,
        # ORANGE ON THE LEFT, BLUE ON THE RIGHT, AND A GAP DOWN THE MIDDLE.
        # These two are opposites on the wheel, so what sits between them is
        # GREY -- the hue-ordered ring that served a purple palette would put a
        # band of dishwater through the box. They meet across the dark ground.
        #
        # THE RADII MATTER MORE THAN THE GAINS, and an earlier round got that
        # wrong: it kept the wide numbers a ring wants (0.95, 1.15), which at
        # this card size are wider than the card itself, so every warm spot
        # reached the far right and orange over blue produced exactly the grey
        # band this layout exists to avoid. The warm spots are tight now and
        # stay on their own side.
        "mesh": ((0.140, 0.220, 0.72, orange, 0.1650),  # warm, upper left
                 (0.100, 0.720, 0.72, orange, 0.1650),  # warm, lower left
                 (0.040, 0.460, 0.66, amber, 0.1050),   # its bright outer edge
                 (0.280, 0.940, 0.68, ember, 0.1000),   # its deep bottom corner
                 (0.395, 0.480, 0.42, orange, 0.1500),  # tight, behind the mark
                 (0.200, 0.450, 0.78, orange, 0.0600),  # the binding wash, warm

                 (0.900, 0.190, 0.76, cyan, 0.1200),    # cool, upper right
                 (0.960, 0.580, 0.82, blue, 0.1650),    # cool, right
                 (0.800, 0.900, 0.72, blue, 0.1150),    # cool, lower right
                 (0.995, 0.860, 0.70, cyan, 0.0900)),   # its bright outer edge
    }
    tok.update(_SURFACE)
    return tok


#: The one palette the app ships. Built once -- the dict is read on every
#: paintEvent and rebuilding it per frame is pure waste.
TOKENS = volcanic_ash()
