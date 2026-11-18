"""
runner.py — Dual-context execution engine for AnimQC.

Dispatches checks to two execution contexts:
  1. USD context  — opens the cache file with pxr.Usd and passes the stage
  2. Maya context — passes None stage; checks use maya.cmds directly

Both contexts share the same RunContext dataclass and CheckResult format.
"""

from __future__ import annotations
from typing import Callable, Dict, List, Optional

from ..checks.base import BaseCheck, CheckResult, RunContext
from .registry import REGISTRY

# Checks in these categories need a live USD stage
_USD_CATEGORIES = {"Cache", "Naming", "Animation"}


def _open_stage(cache_path: str):
    """Open a USD stage. Returns the stage or None on failure."""
    if not cache_path:
        return None
    try:
        from pxr import Usd
        stage = Usd.Stage.Open(cache_path)
        return stage
    except Exception:
        return None


def run_checks(
    check_ids:   List[str],
    cache_path:  str = "",
    shot_start:  int = 1001,
    shot_end:    int = 1100,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
) -> Dict[str, CheckResult]:
    """
    Execute the requested checks and return {check_id: CheckResult}.

    Args:
        check_ids:   IDs of checks to run (from registry).
        cache_path:  Absolute path to the USD cache file. Required for USD checks.
        shot_start:  Expected first frame of the shot.
        shot_end:    Expected last frame of the shot.
        progress_cb: Optional callback(current, total, label) for UI progress bar.
    """
    checks = [REGISTRY[cid] for cid in check_ids if cid in REGISTRY]
    total  = len(checks)

    # Open the USD stage once — reused across all USD checks
    stage = _open_stage(cache_path) if cache_path else None

    ctx = RunContext(
        stage          = stage,
        cache_path     = cache_path,
        shot_start     = shot_start,
        shot_end       = shot_end,
        maya_available = True,
    )

    results: Dict[str, CheckResult] = {}

    for i, check in enumerate(checks):
        if progress_cb:
            progress_cb(i, total, check.label)
        try:
            results[check.id] = check.run(ctx)
        except Exception as exc:
            r = CheckResult(check_id=check.id, items=[])
            r.error_msg = str(exc)
            results[check.id] = r

    if progress_cb:
        progress_cb(total, total, "Done")

    return results
