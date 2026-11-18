"""slate.py — the QC details, written onto the daily's slate.

The burn-in stays minimal (item + camera name). Everything a reviewer needs to
judge the QC goes on the slate, in the three free-text rows of makeDaily's slate
(DAILY/metal_daily/slate_pillow.py):

    Shot Description    what was published and which master was rendered
    VFX Scope Of Work   the camera: name, source (layout / anim publish), lens, motion
    Submission Note     QC findings (empty frames, parked camera) and the frame range

Each slate row is 72 px tall with 28 px lines, so a value shows two lines (about
100 characters at 1920 wide). A third line runs into the next row, so every value
is clipped to ``ROW_CHARS``. makeDaily's --job mode fills show, department,
sequence, shot, version and frames itself.
"""
from __future__ import annotations

ROW_CHARS = 100
COLOR = "sRGB grey QC (Hydra Storm, no lookdev)"


def clip(text: str, limit: int = ROW_CHARS) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def camera_summary(camera: str, source: str, samples: list[dict]) -> str:
    """``bpa_1500_lyt_cam (layout) | 16.15-16.25 mm | moving``."""
    leaf = camera.rsplit("/", 1)[-1]
    if source.startswith(f"anim {leaf} "):            # the variant is usually the camera's own name
        source = "anim " + source[len(f"anim {leaf} "):]
    parts = [f"{leaf} ({source})"]
    focals = [s["focal"] for s in samples if "focal" in s]
    if focals:
        lo, hi = min(focals), max(focals)
        parts.append(f"{lo:g} mm" if lo == hi else f"{lo:g}-{hi:g} mm")
    positions = [tuple(s["translate"]) for s in samples if "translate" in s]
    if positions:
        parts.append("moving" if len(set(positions)) > 1 else "static")
    return " | ".join(parts)


def build_slate(qc_name: str, department: str, item: str, publish_version: int, master_dept: str,
                camera: str, camera_source: str, camera_samples: list[dict],
                frame_range: tuple[int, int], warnings: list[str], empty_ranges: str = "") -> dict:
    """Slate fields for one QC daily (only the ones SEQR owns)."""
    published = f"{item} v{publish_version:03d}" if item else f"v{publish_version:03d}"
    first, last = frame_range
    findings = " | ".join(warnings) if warnings else "No issues found"
    if empty_ranges and warnings:
        findings += f" (empty: {empty_ranges})"
    return {
        "des": clip(f"{qc_name}: {department} publish {published}, grey Storm render of the "
                    f"{master_dept} master"),
        "scope": clip(f"Camera {camera_summary(camera, camera_source, camera_samples)}"),
        "note": clip(f"{findings} | frames {first}-{last} ({last - first + 1})"),
        "submitting_for": "internal",
        "color": COLOR,
    }
