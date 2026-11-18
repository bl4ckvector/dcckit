"""Generate res/icons/app_icon.ico for Nuitka from the Houdini badge icon.

Ported from DeadlineLauncher/scripts/build_app_icon.py (icons live under
res/icons here). ASCII-only output.
"""
from __future__ import annotations

import os
import sys

try:
    from PIL import Image
except ImportError:
    print("[ERROR] Pillow is required: pip install pillow", file=sys.stderr)
    sys.exit(1)


def main() -> None:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    icons = os.path.join(root, "res", "icons")
    os.makedirs(icons, exist_ok=True)
    out = os.path.join(icons, "app_icon.ico")
    # network.png first -- same source the launcher exe icon is built from, so
    # both launchers get the identical icon. Badge files are fallbacks only.
    for name in ("network.png", "Houdini--Streamline-Simple-Icons.png", "houdini_badge_flat.png"):
        src = os.path.join(icons, name)
        if os.path.exists(src):
            break
    else:
        raise FileNotFoundError(f"No icon source image found in {icons}")

    img = Image.open(src).convert("RGBA")
    img.save(out, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"[OK] Wrote {out} (from {os.path.basename(src)})")


if __name__ == "__main__":
    main()
