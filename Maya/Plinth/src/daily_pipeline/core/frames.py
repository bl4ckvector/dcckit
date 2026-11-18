"""Which frames a daily shows.

A turntable daily is a contiguous orbit; a custom daily is whatever the artist
types: "1001-1010, 1050, 1100-1200x10". Both end up as a sorted list of ints.
"""

from __future__ import annotations

import math
import re
from typing import Iterable, List, Optional, Sequence, Tuple

# "1001", "1001-1010", "1001-1100x8"; frames may be negative
_TOKEN = re.compile(r"^(-?\d+)(?:-(-?\d+)(?:x(\d+))?)?$")

# Maya's named time units; "<n>fps" units are parsed
_NAMED_FPS = {
    "game": 15.0,
    "film": 24.0,
    "pal": 25.0,
    "ntsc": 30.0,
    "show": 48.0,
    "palf": 50.0,
    "ntscf": 60.0,
}
DEFAULT_FPS = 24.0


def parse_frame_spec(spec: str) -> List[int]:
    """Frames named by ``spec``, sorted and unique. Raises ValueError naming the bad token."""
    tokens = [t for t in re.split(r"[,\s]+", spec or "") if t]
    if not tokens:
        raise ValueError("No frames given. Example: 1001-1010, 1050, 1100-1200x10")
    result = set()
    for token in tokens:
        match = _TOKEN.match(token)
        if not match:
            raise ValueError(f"Cannot read frame '{token}'. Use 1001, 1001-1010 or 1001-1100x8.")
        start = int(match.group(1))
        if match.group(2) is None:
            result.add(start)
            continue
        end = int(match.group(2))
        step = int(match.group(3) or 1)
        result.update(interval_frames(start, end, step))
    return sorted(result)


def interval_frames(start: int, end: int, step: int) -> List[int]:
    """Every ``step`` frames from ``start``, always ending on ``end``."""
    if step <= 0:
        raise ValueError(f"Step must be greater than zero, got {step}.")
    if end < start:
        raise ValueError(f"End frame {end} is before start frame {start}.")
    result = list(range(start, end + 1, step))
    if result[-1] != end:
        result.append(end)
    return result


def turntable_keys(start: int, count: int) -> Tuple[int, int]:
    """(0 degree frame, 360 degree frame) of a ``count``-frame turn.

    Both ends are shot, so the timeline, the keys and the daily all span the
    same ``count`` frames -- what the artist typed. The last frame repeats the
    first pose.
    """
    if count < 2:
        raise ValueError(f"A turntable needs at least two frames, got {count}.")
    return start, start + count - 1


def turntable_frames(start: int, count: int) -> List[int]:
    """Every frame of a ``count``-frame turn starting at ``start``, both ends included."""
    first, last = turntable_keys(start, count)
    return list(range(first, last + 1))


# ---- poses -----------------------------------------------------------------------
# A pose is a camera angle keyed (stepped) on the Plinth rig and held for
# ``hold`` frames. The camera's first key is its rest pose: on a turntable it
# sits on the first turn frame and holds through the orbit.

def _check_hold(hold: int) -> None:
    if hold < 1:
        raise ValueError(f"A pose must hold for at least one frame, got {hold}.")


def rig_span(spin_span: Optional[Tuple[int, int]], pose_keys: Sequence[float],
             hold: int) -> Optional[Tuple[int, int]]:
    """(first, last) whole frames the rig shoots: the turn, and every pose
    through the end of its hold. With a turn, the first key is the camera's
    rest pose -- part of the turn, so it gets no hold. None when nothing is keyed."""
    _check_hold(hold)
    ends = []
    keys = sorted(pose_keys)
    if spin_span:
        ends += [spin_span[0], spin_span[1]]
        if keys:
            ends.append(math.floor(keys[0]))
        keys = keys[1:]
    if keys:
        ends += [math.floor(keys[0]), math.ceil(keys[-1]) + hold - 1]
    return (int(min(ends)), int(max(ends))) if ends else None


def next_pose_frame(spin_span: Optional[Tuple[int, int]], pose_keys: Sequence[float],
                    hold: int) -> int:
    """Where the next pose goes: after the turn and after the last pose's hold."""
    span = rig_span(spin_span, pose_keys, hold)
    if span is None:
        raise ValueError("Build a Plinth camera first.")
    return span[1] + 1


def range_label(frames: Iterable[int]) -> str:
    """'first-last', the form makeDaily puts in the daily's filename and slate."""
    ordered = sorted(frames)
    return f"{ordered[0]}-{ordered[-1]}"


def compact_label(frames: Iterable[int]) -> str:
    """Runs collapsed for humans: [1, 2, 3, 5] -> '1-3, 5'."""
    ordered = sorted(set(frames))
    runs = []
    for frame in ordered:
        if runs and frame == runs[-1][1] + 1:
            runs[-1][1] = frame
        else:
            runs.append([frame, frame])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in runs)


def fps_from_time_unit(unit: str) -> float:
    """Frames per second for a Maya time unit name (cmds.currentUnit(q=True, time=True))."""
    if unit in _NAMED_FPS:
        return _NAMED_FPS[unit]
    match = re.match(r"^(\d+(?:\.\d+)?)fps$", unit or "")
    return float(match.group(1)) if match else DEFAULT_FPS
