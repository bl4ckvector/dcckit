"""
runner.py — Execution engine for LayoutQC.

Dispatches checks with a shared RunContext. All checks operate directly
on the Maya scene — no USD stage or mesh selection list required.
"""

from __future__ import annotations
from typing import Callable, Dict, List, Optional

from ..checks.base import BaseCheck, CheckResult, RunContext
from .registry import REGISTRY


def run_checks(
    check_ids:   List[str],
    shot_start:  int = 1001,
    shot_end:    int = 1100,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
) -> Dict[str, CheckResult]:
    """
    Execute the requested checks and return {check_id: CheckResult}.

    Args:
        check_ids:   IDs of checks to run (from registry).
        shot_start:  Expected first frame of the shot.
        shot_end:    Expected last frame of the shot.
        progress_cb: Optional callback(current, total, label) for UI progress bar.
    """
    checks = [REGISTRY[cid] for cid in check_ids if cid in REGISTRY]
    total  = len(checks)

    ctx = RunContext(shot_start=shot_start, shot_end=shot_end)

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
