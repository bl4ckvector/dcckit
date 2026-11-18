"""
runner.py — Execution engine. Builds the Maya node lists and SL mesh,
then dispatches checks. Fully decoupled from the UI.
"""

from __future__ import annotations
from typing import Callable, Dict, List, Optional

import maya.cmds as cmds
import maya.api.OpenMaya as om

from ..checks.base import BaseCheck, CheckResult
from ..checks.naming import reset_cache
from .registry import REGISTRY


# ---------------------------------------------------------------------------
# Node collection
# ---------------------------------------------------------------------------

_SKIP_ROOTS = frozenset(["|front", "|persp", "|top", "|side"])


def get_scene_nodes() -> List[str]:
    """All transform UUIDs in scene excluding default cameras."""
    uuids = []
    for node in cmds.ls(transforms=True, long=True) or []:
        if node not in _SKIP_ROOTS:
            uid = cmds.ls(node, uuid=True)
            if uid:
                uuids.append(uid[0])
    return uuids


def get_selected_nodes() -> List[str]:
    """Transform UUIDs for the current selection and their full hierarchies."""
    sel = cmds.ls(selection=True, uuid=True, type="transform") or []
    if not sel:
        return []
    hierarchy: set = set()
    for uid in sel:
        name = cmds.ls(uid, uuid=True, long=True)
        if name:
            children = cmds.listRelatives(name[0], type="transform",
                                          allDescendents=True, fullPath=True) or []
            for c in children:
                child_uid = cmds.ls(c, uuid=True)
                if child_uid:
                    hierarchy.add(child_uid[0])
        hierarchy.add(uid)
    return list(hierarchy)


def _build_sl_mesh(nodes: List[str]) -> om.MSelectionList:
    """Build an MSelectionList of mesh shapes for the given transform UUIDs."""
    sl = om.MSelectionList()
    for uid in nodes:
        names = cmds.ls(uid, uuid=True)
        if not names:
            continue
        shapes = cmds.listRelatives(names[0], shapes=True, type="mesh") or []
        for sh in shapes:
            try:
                sl.add(sh)
            except Exception:
                pass
    return sl


# ---------------------------------------------------------------------------
# Main runner
# ---------------------------------------------------------------------------

def run_checks(
    check_ids: List[str],
    scope: str = "scene",               # "scene" | "selection"
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
) -> Dict[str, CheckResult]:
    """
    Execute the requested checks and return {check_id: CheckResult}.

    Args:
        check_ids:   IDs of checks to run (from registry).
        scope:       "scene" gathers all nodes; "selection" uses current selection.
        progress_cb: Optional callback(current, total, label) for UI progress.
    """
    reset_cache()   # invalidate UUID→name cache from previous run

    nodes   = get_scene_nodes() if scope == "scene" else get_selected_nodes()
    sl_mesh = _build_sl_mesh(nodes)

    checks  = [REGISTRY[cid] for cid in check_ids if cid in REGISTRY]
    total   = len(checks)
    results: Dict[str, CheckResult] = {}

    for i, check in enumerate(checks):
        if progress_cb:
            progress_cb(i, total, check.label)
        try:
            results[check.id] = check.run(nodes, sl_mesh)
        except Exception as exc:
            r = CheckResult(check_id=check.id, comp_type="nodes", items=[])
            r.error_msg = str(exc)
            results[check.id] = r

    sl_mesh.clear()
    if progress_cb:
        progress_cb(total, total, "Done")
    return results


# ---------------------------------------------------------------------------
# Selection helper (shared with UI "Select" buttons)
# ---------------------------------------------------------------------------

_COMP_FMT = {
    "uv":      ".map[{}]",
    "vertex":  ".vtx[{}]",
    "edge":    ".e[{}]",
    "polygon": ".f[{}]",
}


def select_result(result: CheckResult) -> None:
    """Select the problematic nodes / components in the Maya viewport."""
    if not result.items:
        cmds.select(clear=True)
        return

    if result.comp_type == "nodes":
        names = []
        for uid in result.items:
            n = cmds.ls(uid) or []
            if n:
                names.append(n[0])
        if names:
            cmds.select(names, replace=True)
        return

    fmt = _COMP_FMT.get(result.comp_type)
    if not fmt:
        return

    components = []
    for uid, indices in result.items.items():
        n = cmds.ls(uid)
        if n:
            components.extend(n[0] + fmt.format(idx) for idx in indices)
    if components:
        cmds.select(components, replace=True)
