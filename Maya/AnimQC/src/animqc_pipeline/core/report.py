"""
report.py — Generate a structured JSON report from an AnimQC run.

The report can be saved to disk or handed off to a pipeline integration
(ShotGrid note, Slack message, CI artefact, etc.).
"""

from __future__ import annotations
import json
import datetime
from typing import Dict

from ..checks.base import CheckResult
from .registry import REGISTRY


def build_report(
    results:    Dict[str, CheckResult],
    profile:    str = "shot",
    cache_path: str = "",
    shot_start: int = 1001,
    shot_end:   int = 1100,
) -> dict:
    """
    Build a serialisable report dict from a completed AnimQC run.

    Args:
        results:    {check_id: CheckResult} from runner.run_checks()
        profile:    The profile string used for this run.
        cache_path: USD cache file that was inspected.
        shot_start: Shot start frame used during the run.
        shot_end:   Shot end frame used during the run.

    Returns:
        dict suitable for json.dumps()
    """
    # Try to get the Maya scene path; gracefully fail outside Maya
    try:
        import maya.cmds as cmds
        scene_path = cmds.file(q=True, sceneName=True) or "<unsaved>"
    except Exception:
        scene_path = "<unknown>"

    now = datetime.datetime.now().isoformat(timespec="seconds")

    checks_out    = []
    error_count   = 0
    warning_count = 0
    info_count    = 0
    pass_count    = 0

    for cid, result in results.items():
        check = REGISTRY.get(cid)
        if not check:
            continue

        checks_out.append({
            "id":          cid,
            "label":       check.label,
            "category":    check.category.value,
            "severity":    check.severity.value,
            "passed":      result.passed,
            "issue_count": result.issue_count,
            "error":       result.error_msg or None,
            "issues":      result.items[:200],   # cap at 200 per check
        })

        if result.passed:
            pass_count += 1
        elif check.severity.value == "error":
            error_count += 1
        elif check.severity.value == "warning":
            warning_count += 1
        else:
            info_count += 1

    return {
        "tool":        "AnimQC",
        "version":     "1.0",
        "timestamp":   now,
        "scene":       scene_path,
        "cache":       cache_path or "<none>",
        "shot_range":  [shot_start, shot_end],
        "profile":     profile,
        "summary": {
            "total":    len(results),
            "passed":   pass_count,
            "errors":   error_count,
            "warnings": warning_count,
            "info":     info_count,
        },
        "checks": checks_out,
    }


def save_report(report: dict, path: str) -> None:
    """Write report dict as indented JSON to the given file path."""
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)


def report_to_text(report: dict) -> str:
    """Human-readable plain-text summary (for clipboard / console)."""
    rng = report.get("shot_range", ["-", "-"])
    lines = [
        f"AnimQC Report — {report['timestamp']}",
        f"Scene      : {report['scene']}",
        f"Cache      : {report['cache']}",
        f"Shot Range : {rng[0]} – {rng[1]}",
        f"Profile    : {report['profile']}",
        "",
        f"Passed  : {report['summary']['passed']}",
        f"Errors  : {report['summary']['errors']}",
        f"Warnings: {report['summary']['warnings']}",
        f"Info    : {report['summary']['info']}",
        "",
        "=" * 60,
    ]
    for c in report["checks"]:
        if c["passed"]:
            continue
        status = c["severity"].upper()
        lines.append(f"[{status}] {c['label']}  ({c['issue_count']} issues)")
        for iss in c["issues"][:10]:
            lines.append(f"        {iss}")
        if c["issue_count"] > 10:
            lines.append(f"        ... and {c['issue_count'] - 10} more")
    return "\n".join(lines)
