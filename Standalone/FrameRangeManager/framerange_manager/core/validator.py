from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from framerange_manager.core.schema import ShotFrameRange

VALID_FPS = {23.976, 24.0, 25.0, 29.97, 30.0, 48.0, 60.0}


def validate(data: "ShotFrameRange") -> list[str]:
    """Return a list of validation error strings. Empty list means valid."""
    errors: list[str] = []

    if data.end_frame <= data.start_frame:
        errors.append(
            f"end_frame ({data.end_frame}) must be greater than start_frame ({data.start_frame})"
        )

    if data.handle_in < 0:
        errors.append(f"handle_in ({data.handle_in}) must be >= 0")

    if data.handle_out < 0:
        errors.append(f"handle_out ({data.handle_out}) must be >= 0")

    if not any(abs(data.fps - v) < 0.001 for v in VALID_FPS):
        errors.append(
            f"fps ({data.fps}) must be one of {sorted(VALID_FPS)}"
        )

    expected_cut_in = data.start_frame + data.handle_in
    if data.cut_in != expected_cut_in:
        errors.append(
            f"cut_in ({data.cut_in}) does not equal start_frame + handle_in ({expected_cut_in})"
        )

    expected_cut_out = data.end_frame - data.handle_out
    if data.cut_out != expected_cut_out:
        errors.append(
            f"cut_out ({data.cut_out}) does not equal end_frame - handle_out ({expected_cut_out})"
        )

    if not errors and data.cut_in > data.cut_out:
        errors.append(
            f"cut_in ({data.cut_in}) must be <= cut_out ({data.cut_out}); "
            "reduce handles or extend frame range"
        )

    # Allow handles of 0: start <= cut_in <= cut_out <= end (strict only on start < end)
    if not errors and not (data.start_frame <= data.cut_in <= data.cut_out <= data.end_frame):
        errors.append(
            f"Frame ordering violated: start ({data.start_frame}) <= "
            f"cut_in ({data.cut_in}) <= cut_out ({data.cut_out}) <= end ({data.end_frame})"
        )

    return errors


def validate_sequence_fps(shots: list["ShotFrameRange"]) -> list[str]:
    """All shots in a sequence must share the same fps."""
    if not shots:
        return []
    fps_values = {s.fps for s in shots}
    if len(fps_values) > 1:
        return [
            f"Sequence '{shots[0].sequence}' has mixed fps values: "
            f"{sorted(fps_values)} — all shots must share the same fps"
        ]
    return []
