"""Create res/icons/*.png if missing (Headless Launcher port).

The app looks for these files in <app_path>/icons at runtime (and in :/icons
once res_rc is imported):
  - Houdini--Streamline-Simple-Icons.png  (window/app icon, Deadline job icon)
  - icons8-settings-100.png               (settings gear button)

Houdini--Streamline-Simple-Icons.png is derived from houdini_badge_flat.png
(official badge) when present; otherwise a themed placeholder is drawn.

Ported from DeadlineLauncher/scripts/ensure_runtime_icons.py. The only change is
that icons live under res/icons here (the qrc + build copy from there).
ASCII-only output.
"""
from __future__ import annotations

import math
import os
import sys

try:
    from PIL import Image, ImageDraw
except ImportError:
    print("[ERROR] Pillow is required: pip install pillow", file=sys.stderr)
    sys.exit(1)


def _root() -> str:
    # scripts/ -> package root
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _icons_dir() -> str:
    return os.path.join(_root(), "res", "icons")


def _draw_houdini_like(draw, size: int, accent, dark) -> None:
    pad = int(size * 0.1)
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=int(size * 0.15),
        fill=(40, 40, 48, 255),
        outline=accent,
        width=max(2, size // 80),
    )
    w = size // 6
    x0 = size // 4
    y0 = size // 4
    y1 = size - y0
    for x in (x0, x0 + w * 2):
        draw.rounded_rectangle([x, y0, x + w, y1], radius=w // 4, fill=accent)
    draw.rounded_rectangle(
        [x0 + w, y0 + size // 3, x0 + w * 2, y0 + size // 3 + w],
        radius=w // 4, fill=accent,
    )


def _draw_gear_like(draw, size: int, accent, dark) -> None:
    cx, cy = size // 2, size // 2
    r = int(size * 0.28)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=accent, width=max(3, size // 64))
    for i in range(8):
        a = (i / 8) * 2 * math.pi
        x1 = cx + (r + 4) * math.cos(a)
        y1 = cy + (r + 4) * math.sin(a)
        x2 = cx + (r + int(size * 0.12)) * math.cos(a)
        y2 = cy + (r + int(size * 0.12)) * math.sin(a)
        draw.line([(x1, y1), (x2, y2)], fill=accent, width=max(4, size // 48))


def _ensure_png(path: str, draw_fn) -> None:
    if os.path.isfile(path):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    size = 256
    dark = (26, 26, 31, 255)
    accent = (252, 163, 17, 255)
    img = Image.new("RGBA", (size, size), dark)
    draw_fn(ImageDraw.Draw(img), size, accent, dark)
    img.save(path, format="PNG")
    print(f"[OK] Wrote placeholder {path}")


def _ensure_houdini_icon(icons: str) -> None:
    target = os.path.join(icons, "Houdini--Streamline-Simple-Icons.png")
    if os.path.isfile(target):
        return
    badge = os.path.join(icons, "houdini_badge_flat.png")
    if os.path.isfile(badge):
        img = Image.open(badge).convert("RGBA")
        img.thumbnail((256, 256), Image.LANCZOS)
        canvas = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        canvas.paste(img, ((256 - img.width) // 2, (256 - img.height) // 2))
        canvas.save(target, format="PNG")
        print(f"[OK] Wrote {target} (from houdini_badge_flat.png)")
    else:
        _ensure_png(target, _draw_houdini_like)


def _ensure_settings_icon(icons: str) -> None:
    target = os.path.join(icons, "icons8-settings-100.png")
    if os.path.isfile(target):
        return
    src = os.path.join(icons, "icons8-settings-50.png")
    if os.path.isfile(src):
        import shutil
        shutil.copyfile(src, target)
        print(f"[OK] Wrote {target} (from icons8-settings-50.png)")
    else:
        _ensure_png(target, _draw_gear_like)


def main() -> None:
    icons = _icons_dir()
    os.makedirs(icons, exist_ok=True)
    _ensure_houdini_icon(icons)
    _ensure_settings_icon(icons)
    print("[OK] Runtime icons ensured in", icons)


if __name__ == "__main__":
    main()
