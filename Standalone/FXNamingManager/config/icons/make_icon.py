"""
make_icon.py
------------
Generates the FXNamingManager icon: ``fx_naming.png`` (256px) and a multi-size
``fx_naming.ico``.

    python config/icons/make_icon.py

Design: a name tag on a rounded dark tile. The tag is the app accent (#ff8c42,
the FX orange from style.qss); on its face are the tokens of a name, separated by
gaps, with a bold underscore beneath - the ``_`` is what the whole convention
turns on, so it is the one detail that survives to the smallest size.

A tag silhouette was chosen over a bar/row motif because every other standalone
tool's icon is already bars on a dark tile (FrameRangeManager, StorageManager);
at 16px in a taskbar those are indistinguishable from each other, and from a
generic list glyph.

Every size is drawn independently rather than downscaled from 256, and detail is
dropped as the canvas shrinks (``_detail_for``): at 16px the token marks would be
sub-pixel, so only the tag and its hole are drawn.

Colours match ``fx_naming/ui/style.qss``; keep them in sync.
"""
from __future__ import annotations

import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
PNG = os.path.join(HERE, "fx_naming.png")
ICO = os.path.join(HERE, "fx_naming.ico")

#: Windows shell / Qt want these; 256 is also the PNG we ship.
SIZES = [16, 24, 32, 48, 64, 128, 256]

BG = (26, 26, 26, 255)          # #1a1a1a - style.qss header
ACCENT = (255, 140, 66, 255)    # #ff8c42 - FX accent
ACCENT_DEEP = (224, 122, 52, 255)   # #e07a34 - the pressed-button shade
INK = (26, 26, 26, 255)         # cut-outs on the tag read as the tile behind it


def _detail_for(size: int) -> str:
    """How much fits: 'full' (tokens + underscore) or 'plain' (tag + hole).

    There is no middle tier. An underscore on its own reads as a stray dash
    floating on the tag rather than as the rule under an inscription, so either
    both marks are drawn or neither is.
    """
    return "full" if size >= 32 else "plain"


def _draw_icon(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 256.0

    def px(v: float) -> int:
        """Unit-space (0..1) -> pixels, rounded."""
        return int(round(v * size))

    pad = max(1, size // 12)
    radius = max(2, size // 7)
    d.rounded_rectangle(
        [pad, pad, size - pad - 1, size - pad - 1], radius=radius, fill=BG
    )

    # ---- tag ---------------------------------------------------------------
    # Body is a rounded rect; the left point is a triangle overlapping it, so the
    # right-hand corners round while the point stays sharp. Kept clear of the
    # tile's rounded corners so the tile still reads as a tile at 16px.
    top, bottom = px(0.265), px(0.735)
    apex_x = px(0.165)
    body_x = px(0.390)
    right_x = size - px(0.165)
    tag_radius = max(2, int(round(size * 0.065)))
    cy = (top + bottom) // 2

    d.rounded_rectangle([body_x, top, right_x, bottom], radius=tag_radius, fill=ACCENT)
    # +1 overlap so no seam shows between the triangle and the rounded body
    d.polygon([(apex_x, cy), (body_x + 1, top), (body_x + 1, bottom)], fill=ACCENT)

    # Punch hole. Pillow draws a PLUS, not a disc, when the ellipse bounding box
    # is 3px or less - so below that, use a square. A 2px square hole reads
    # correctly; a 3px plus does not.
    hole_r = max(1, int(round(size * 0.045)))
    # Offset by the radius plus a margin, not a flat fraction: at 16px a flat
    # offset put the hole's left edge exactly on body_x, so it merged with the
    # triangle and read as a notch bitten out of the tag rather than a hole.
    hole_cx = body_x + hole_r + max(1, int(round(size * 0.020)))
    box = [hole_cx - hole_r, cy - hole_r, hole_cx + hole_r, cy + hole_r]
    if hole_r * 2 + 1 >= 5:
        d.ellipse(box, fill=INK)
    else:
        d.rectangle(box, fill=INK)

    if _detail_for(size) == "plain":
        return img

    face_left = hole_cx + hole_r + max(1, int(round(size * 0.050)))
    face_right = right_x - max(1, int(round(size * 0.050)))
    face_w = face_right - face_left

    # ---- underscore: the separator the whole convention turns on ------------
    # INK, like the token marks: together they read as one dark inscription on
    # the tag. In a lighter shade of the accent it read as a smudge instead.
    rule_h = max(1, int(round(size * 0.045)))
    rule_y = cy + max(1, int(round(size * 0.095)))
    d.rectangle([face_left, rule_y, face_right, rule_y + rule_h - 1], fill=INK)

    # ---- token marks above the underscore ----------------------------------
    # Uneven widths on purpose: equal blocks read as a barcode, uneven ones read
    # as words of different lengths.
    tokens = (0.30, 0.20, 0.38)  # uneven: reads as words, not a barcode
    gap = max(1, int(round(size * 0.045)))
    mark_h = max(1, int(round(size * 0.075)))
    mark_y = rule_y - max(1, int(round(size * 0.045))) - mark_h
    x = face_left
    total_gap = gap * (len(tokens) - 1)
    for fraction in tokens:
        w = max(1, int(round((face_w - total_gap) * fraction)))
        d.rectangle([x, mark_y, x + w - 1, mark_y + mark_h - 1], fill=INK)
        x += w + gap

    return img


def main() -> None:
    frames = [_draw_icon(s) for s in SIZES]

    frames[-1].save(PNG, format="PNG")
    print(f"PNG written: {PNG} ({SIZES[-1]}px)")

    # PIL ICO: save the largest as the base and embed the rest explicitly, so
    # each size is the independently drawn render rather than a downscale.
    frames[-1].save(
        ICO,
        format="ICO",
        sizes=[(s, s) for s in SIZES],
        append_images=frames[:-1],
    )
    verify = Image.open(ICO)
    print(f"ICO written: {ICO} - sizes: {sorted(verify.info.get('sizes', []))}")


if __name__ == "__main__":
    main()
