"""Generate framerange.ico — run once before build.bat."""
from PIL import Image, ImageDraw


def _draw_icon(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    bg       = (22, 22, 22, 255)
    blue     = (47, 152, 249, 255)
    blue_dim = (30, 90, 160, 255)
    white    = (220, 220, 220, 255)

    pad = max(1, size // 12)
    r   = max(2, size // 7)
    d.rounded_rectangle([pad, pad, size - pad - 1, size - pad - 1],
                        radius=r, fill=bg)

    cy     = size // 2
    lx     = size // 5
    rx     = size - size // 5
    th     = max(1, size // 20)
    d.rectangle([lx, cy - th, rx, cy + th], fill=blue_dim)

    bar_w  = max(1, size // 14)
    bar_h  = size // 3
    tick_w = max(1, size // 9)
    tick_h = max(1, size // 18)

    for x in (lx, rx):
        d.rectangle([x - bar_w // 2, cy - bar_h // 2,
                     x + bar_w // 2, cy + bar_h // 2], fill=blue)
        d.rectangle([x - tick_w // 2, cy - bar_h // 2,
                     x + tick_w // 2, cy - bar_h // 2 + tick_h], fill=blue)
        d.rectangle([x - tick_w // 2, cy + bar_h // 2 - tick_h,
                     x + tick_w // 2, cy + bar_h // 2], fill=blue)

    dot = max(1, size // 20)
    cx  = size // 2
    d.ellipse([cx - dot, cy - dot, cx + dot, cy + dot], fill=white)

    return img


# Draw each size independently for crisp rendering at every resolution
sizes  = [16, 24, 32, 48, 64, 128, 256]
frames = [_draw_icon(s) for s in sizes]

# PIL ICO: save the largest as base, embed all sizes explicitly
out_path = "D:/ZBU_DEV/PIPELINETOOLS/Standalone/FrameRangeManager/framerange.ico"
frames[-1].save(
    out_path,
    format="ICO",
    sizes=[(s, s) for s in sizes],
    append_images=frames[:-1],
)

# Verify
verify = Image.open(out_path)
print(f"ICO written — sizes: {sorted(verify.info.get('sizes', []))}")
