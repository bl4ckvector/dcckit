#!/usr/bin/env python3
"""Generate CrowdX shelf icons matching the RigX green gradient theme.

Outputs:
  - CrowdX/config/icons/crowdX_icon_main.png
  - RigX/config/icons/rigX_icon_crowdx.png
"""

from __future__ import annotations

import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw
except Exception as import_error:  # pragma: no cover
    raise SystemExit(
        "Pillow (PIL) is required. Install with: python -m pip install pillow\n"
        f"Original import error: {import_error}"
    )

RIGX_TOP = (27, 67, 50, 255)
RIGX_BOTTOM = (64, 145, 108, 255)
WHITE = (255, 255, 255, 255)


def _draw_vertical_gradient(bg_img: Image.Image, top_color, bottom_color) -> None:
    width, height = bg_img.size
    draw_bg = ImageDraw.Draw(bg_img)
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(
            int(top_color[i] * (1 - t) + bottom_color[i] * t) for i in range(4)
        )
        draw_bg.line([(0, y), (width, y)], fill=color)


def _rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [1, 1, size - 2, size - 2], radius=max(2, radius), fill=255
    )
    return mask


def _draw_person(
    draw: ImageDraw.ImageDraw,
    size: int,
    cx: int,
    head_y: int,
    scale: float,
    alpha: int = 255,
) -> None:
    """Draw a simple stick-figure silhouette."""
    color = (255, 255, 255, alpha)
    head_r = max(3, int(round(size * 0.055 * scale)))
    body_len = int(round(size * 0.16 * scale))
    leg_len = int(round(size * 0.11 * scale))
    arm_len = int(round(size * 0.10 * scale))
    stroke = max(2, int(round(size * 0.045 * scale)))

    neck_y = head_y + head_r
    hip_y = neck_y + body_len
    foot_y = hip_y + leg_len

    draw.ellipse(
        [cx - head_r, head_y - head_r, cx + head_r, head_y + head_r],
        fill=color,
    )
    draw.line([(cx, neck_y), (cx, hip_y)], fill=color, width=stroke)
    draw.line([(cx, neck_y + int(body_len * 0.35)), (cx - arm_len, neck_y + int(body_len * 0.55))], fill=color, width=stroke)
    draw.line([(cx, neck_y + int(body_len * 0.35)), (cx + arm_len, neck_y + int(body_len * 0.55))], fill=color, width=stroke)
    draw.line([(cx, hip_y), (cx - int(arm_len * 0.75), foot_y)], fill=color, width=stroke)
    draw.line([(cx, hip_y), (cx + int(arm_len * 0.75), foot_y)], fill=color, width=stroke)


def _draw_crowd_glyph(draw: ImageDraw.ImageDraw, size: int) -> None:
    """Three figures suggesting a crowd / group."""
    _draw_person(draw, size, int(size * 0.24), int(size * 0.30), scale=0.88, alpha=210)
    _draw_person(draw, size, int(size * 0.50), int(size * 0.24), scale=1.05, alpha=255)
    _draw_person(draw, size, int(size * 0.76), int(size * 0.32), scale=0.90, alpha=210)


def build_icon(size: int = 64) -> Image.Image:
    bg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gradient = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    _draw_vertical_gradient(gradient, RIGX_TOP, RIGX_BOTTOM)
    bg.paste(gradient, (0, 0), _rounded_mask(size, 8))
    _draw_crowd_glyph(ImageDraw.Draw(bg), size)
    return bg


def main() -> int:
    script_dir = Path(__file__).parent
    crowdx_root = script_dir.parent
    rigx_icons = crowdx_root.parent / "RigX" / "config" / "icons"

    icon = build_icon(64)
    outputs = [
        crowdx_root / "config" / "icons" / "crowdX_icon_main.png",
        rigx_icons / "rigX_icon_crowdx.png",
    ]

    for out_path in outputs:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        icon.save(out_path, "PNG")
        print(f"Saved: {out_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
