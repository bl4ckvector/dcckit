"""checks.py — what a QC daily should say about itself.

QC is daily-only (docs/PLAN.md 8.6): nothing here fails a publish. These checks
turn a silent problem into a burn-in warning and a report entry, so a black daily
explains itself. SPG_8260's layoutQC rendered 102 empty frames from a grid-parked
camera and reported success.

    empty frames      Storm drew nothing (alpha empty, or black without alpha)
    camera at origin  every sampled frame at (0,0,0): METAL's grid-parked layout
                      framing camera, not a placed shot camera
"""
from __future__ import annotations

from pathlib import Path

ORIGIN_TOLERANCE = 1e-4


def is_empty_frame(path: Path) -> bool:
    """True when the frame has no drawn pixels, or cannot be read as an image.

    An unreadable frame counts as empty: it is a defect worth a warning, and a
    check must never be the thing that fails the QC.
    """
    from PIL import Image  # noqa: PLC0415 - Pillow ships with METAL's Python

    try:
        with Image.open(path) as image:
            if "A" in image.getbands():
                return image.getchannel("A").getbbox() is None
            return image.convert("L").getbbox() is None
    except (OSError, ValueError):
        return True


def empty_frames(frames: list[Path], frame_numbers: list[int]) -> list[int]:
    """Frame numbers whose image is empty. ``frames`` and ``frame_numbers`` align."""
    return [n for path, n in zip(frames, frame_numbers) if is_empty_frame(path)]


def frame_ranges(numbers: list[int]) -> str:
    """[1001, 1002, 1003, 1010] -> "1001-1003,1010"."""
    if not numbers:
        return ""
    numbers = sorted(numbers)
    spans, start, prev = [], numbers[0], numbers[0]
    for n in numbers[1:]:
        if n != prev + 1:
            spans.append((start, prev))
            start = n
        prev = n
    spans.append((start, prev))
    return ",".join(f"{a}" if a == b else f"{a}-{b}" for a, b in spans)


def camera_at_origin(samples: list[dict]) -> bool:
    """Every sampled camera position is (0,0,0)."""
    return bool(samples) and all(
        all(abs(v) < ORIGIN_TOLERANCE for v in s.get("translate", (1, 1, 1))) for s in samples)


def warnings_for(empty: list[int], total: int, samples: list[dict]) -> list[str]:
    """Short, upper-case burn-in warnings, most severe first."""
    out = []
    if empty:
        out.append(f"EMPTY {len(empty)}/{total}")
    if camera_at_origin(samples):
        out.append("CAM AT ORIGIN")
    return out
