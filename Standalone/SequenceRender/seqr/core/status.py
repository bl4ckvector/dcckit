"""status.py — a file-only verdict on a shot's lighting master.

This is an APPROXIMATION of METAL's ``utils/dept_status.py``, which SEQR cannot
import. It sees only what is on disk:

* ``missing``  — no lighting master. The shot cannot render.
* ``unknown``  — a master with no contract (built before contracts existed).
  It cannot be judged, so it must not alarm. Grey, not red — same rule as METAL.
* ``behind``   — the master is older than the stage layout. This is the
  mtime-to-mtime comparison METAL uses, not ``built_at``, which truncates to
  seconds.
* ``current``  — none of the above.

What it cannot see: newer anim or cfx publishes waiting in the shot manifest, and
cache pins. USD Super's Department masters panel is the authority, and rebuilds
happen there.
"""
from __future__ import annotations

from enum import Enum
from pathlib import Path

from . import paths


class MasterStatus(str, Enum):
    MISSING = "missing"
    UNKNOWN = "unknown"
    BEHIND = "behind"
    CURRENT = "current"

    @property
    def renderable(self) -> bool:
        return self is not MasterStatus.MISSING


def _mtime(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def master_status(shot_path: Path | str) -> MasterStatus:
    """Judge ``{shot}_lighting.usda`` against its contract and the stage layout."""
    master_mtime = _mtime(paths.lighting_master_path(shot_path))
    if master_mtime is None:
        return MasterStatus.MISSING
    if _mtime(paths.lighting_contract_path(shot_path)) is None:
        return MasterStatus.UNKNOWN
    layout_mtime = _mtime(paths.stage_layout_path(shot_path))
    if layout_mtime is not None and layout_mtime > master_mtime:
        return MasterStatus.BEHIND
    return MasterStatus.CURRENT
