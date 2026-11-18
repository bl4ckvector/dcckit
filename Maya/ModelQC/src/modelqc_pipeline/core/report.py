"""
report.py — Generate a structured JSON report from a QC run.

The report can be saved to disk or handed off to a pipeline integration
(e.g. ShotGrid note, Slack message, CI artefact).
"""

from __future__ import annotations
import json
import datetime
from typing import Dict

import maya.cmds as cmds

from ..checks.base import CheckResult
from .registry import REGISTRY


def build_report(results: Dict[str, CheckResult], profile: str = "all") -> dict:
    """
    Build a serialisable report dict from a completed QC run.

    Args:
        results: {check_id: CheckResult} from runner.run_checks()
        profile: The profile string used for this run.

    Returns:
        dict suitable for json.dumps()
    """
    scene_path = cmds.file(q=True, sceneName=True) or "<unsaved>"
    now        = datetime.datetime.now().isoformat(timespec="seconds")

    checks_out = []
    error_count   = 0
    warning_count = 0
    info_count    = 0
    pass_count    = 0

    for cid, result in results.items():
        check = REGISTRY.get(cid)
        if not check:
            continue

        issues = []
        if result.comp_type == "nodes":
            for uid in (result.items or []):
                name = cmds.ls(uid) or [uid]
                issues.append({"node": name[0], "component": ""})
        else:
            fmt = {"polygon": "f[{}]", "edge": "e[{}]",
                   "vertex": "vtx[{}]", "uv": "map[{}]"}
            f = fmt.get(result.comp_type, "{}")
            for uid, indices in (result.items or {}).items():
                name = cmds.ls(uid) or [uid]
                for idx in indices:
                    issues.append({"node": name[0],
                                   "component": f.format(idx)})

        checks_out.append({
            "id":          cid,
            "label":       check.label,
            "category":    check.category.value,
            "severity":    check.severity.value,
            "passed":      result.passed,
            "issue_count": result.issue_count,
            "error":       result.error_msg or None,
            "issues":      issues[:200],  # cap at 200 per check in report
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
        "tool":         "ModelQC",
        "version":      "1.0",
        "timestamp":    now,
        "scene":        scene_path,
        "profile":      profile,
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
    lines = [
        f"ModelQC Report — {report['timestamp']}",
        f"Scene   : {report['scene']}",
        f"Profile : {report['profile']}",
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
            node = iss["node"]
            comp = f".{iss['component']}" if iss["component"] else ""
            lines.append(f"        {node}{comp}")
        if c["issue_count"] > 10:
            lines.append(f"        ... and {c['issue_count'] - 10} more")
    return "\n".join(lines)
