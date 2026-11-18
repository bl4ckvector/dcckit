"""Where a daily's playblast is written and what its slate says."""

from __future__ import annotations

from typing import Sequence

from . import frames as _frames

MODE_TURNTABLE = "turntable"
MODE_FRAMES = "frames"
MODE_POSES = "poses"
MODE_TURNTABLE_POSES = "turntablePoses"

_MODE_LABELS = {MODE_TURNTABLE: "Turntable", MODE_FRAMES: "Frames", MODE_POSES: "Poses",
                MODE_TURNTABLE_POSES: "Turntable + Poses"}
# shot as one contiguous range, not a list of frames
_RANGE_MODES = {MODE_TURNTABLE, MODE_POSES, MODE_TURNTABLE_POSES}


def rig_mode(has_turn: bool, poses: int) -> str:
    """What a Plinth rig daily is: a turn, held poses, or a turn then poses."""
    if not has_turn:
        return MODE_POSES
    return MODE_TURNTABLE_POSES if poses else MODE_TURNTABLE


def playblast_path(folder: str, scene_name: str, task: str, mode: str) -> str:
    """{folder}/{scene}_{task}_{mode}_playblast.mp4 -- METAL Playblast's naming plus the mode."""
    scene = scene_name or "untitled"
    return f"{folder.rstrip('/')}/{scene}_{task}_{mode}_playblast.mp4"


def daily_description(text: str, mode: str, frames: Sequence[int], cam_info: str,
                      poses: int = 0) -> str:
    """The slate description: the artist's note, what was shot, and the lens."""
    label = _MODE_LABELS.get(mode, mode)
    span = _frames.range_label(frames) if mode in _RANGE_MODES else _frames.compact_label(frames)
    counts = f"{len(frames)}f"
    if mode in (MODE_POSES, MODE_TURNTABLE_POSES):
        counts += f", {poses} pose" + ("" if poses == 1 else "s")
    shot = f"{label} {span} ({counts})"
    parts = [text.strip(), shot, cam_info.strip()]
    return " | ".join(part for part in parts if part)
