"""
assets.py — Asset reference checks for LayoutQC.

In USD-based layout scenes every direct child of /Shot/Characters,
/Shot/Props, and /Shot/Environment must carry a USD reference arc
(not an inline payload or sublayer opinion).  These checks validate
that contract and catch common authoring mistakes.

For non-USD scenes all checks fall back to querying Maya reference nodes.
"""

from __future__ import annotations
import os
from typing import Any

import maya.cmds as cmds

from common_utils.usd_utils import Usd, get_usd_stage  # type: ignore
from .base import BaseCheck, CheckResult, Category, Severity, RunContext


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# USD scope paths whose direct children must each carry a reference arc.
_ASSET_SCOPES = ("/Shot/Characters", "/Shot/Props", "/Shot/Environment")

_EDIT_THRESHOLD = 50


# ---------------------------------------------------------------------------
# Helpers — USD
# ---------------------------------------------------------------------------

def _asset_prims(stage: Any) -> list[Any]:
    """Return direct children of the three asset scopes on the stage."""
    prims: list[Any] = []
    for scope_path in _ASSET_SCOPES:
        scope = stage.GetPrimAtPath(scope_path)
        if scope and scope.IsValid():
            prims.extend(scope.GetChildren())
    return prims


def _prim_ref_paths(prim: Any) -> list[str]:
    """
    Return resolved file paths for every reference arc authored on *prim*.

    Walks the prim stack and collects SdfReference entries from each spec's
    referenceList, resolving each assetPath relative to its introducing layer.
    """
    paths: list[str] = []
    try:
        for spec in prim.GetPrimStack():
            ref_list_op = spec.referenceList
            items = (
                list(ref_list_op.prependedItems)
                + list(ref_list_op.addedItems)
                + list(ref_list_op.explicitItems)
                + list(ref_list_op.appendedItems)
            )
            for ref in items:
                if ref.assetPath:
                    paths.append(spec.layer.ComputeAbsolutePath(ref.assetPath))
    except Exception:
        pass
    return paths


def _prim_has_ref(prim: Any) -> bool:
    """True if *prim* has at least one reference arc."""
    return bool(_prim_ref_paths(prim))


# ---------------------------------------------------------------------------
# Helpers — Maya fallback
# ---------------------------------------------------------------------------

def _all_maya_refs() -> list[str]:
    """Maya reference nodes, excluding internal / shared references."""
    return [r for r in (cmds.ls(references=True) or []) if not r.startswith("_")]


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

class BrokenReferencesCheck(BaseCheck):
    id          = "assets_broken_refs"
    label       = "Broken / Missing References"
    category    = Category.ASSETS
    severity    = Severity.ERROR
    fixable     = False
    description = (
        "Every USD asset prim under Characters / Props / Environment must "
        "reference a file that exists on disk. Missing files will produce "
        "empty geometry in renders."
    )
    profiles    = ["shot", "delivery", "previs", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            stage = get_usd_stage()
            if stage is not None and Usd is not None:
                broken: list[str] = []
                for prim in _asset_prims(stage):
                    for path in _prim_ref_paths(prim):
                        if not os.path.exists(path):
                            broken.append(f"{prim.GetPath()}  →  {path}")
                return self._result(broken) if broken else self._ok()

            # Maya fallback ------------------------------------------------
            broken = []
            for ref in _all_maya_refs():
                try:
                    path = cmds.referenceQuery(ref, filename=True, withoutCopyNumber=True)
                    if not os.path.exists(path):
                        broken.append(f"{ref}  →  {path}")
                except Exception:
                    broken.append(f"{ref}  (cannot query path)")
            return self._result(broken) if broken else self._ok()
        except Exception as e:
            return self._err(str(e))


class UnloadedReferencesCheck(BaseCheck):
    id          = "assets_unloaded_refs"
    label       = "Unloaded References"
    category    = Category.ASSETS
    severity    = Severity.WARNING
    fixable     = True
    description = (
        "Asset prims that are deactivated on the USD stage (or whose Maya "
        "reference is unloaded) will not appear in renders. "
        "All references must be active before delivery."
    )
    profiles    = ["shot", "delivery", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            stage = get_usd_stage()
            if stage is not None and Usd is not None:
                unloaded = [
                    str(prim.GetPath())
                    for prim in _asset_prims(stage)
                    if not prim.IsActive()
                ]
                return self._result(unloaded) if unloaded else self._ok()

            # Maya fallback ------------------------------------------------
            unloaded = []
            for ref in _all_maya_refs():
                try:
                    if not cmds.referenceQuery(ref, isLoaded=True):
                        unloaded.append(ref)
                except Exception:
                    pass
            return self._result(unloaded) if unloaded else self._ok()
        except Exception as e:
            return self._err(str(e))

    def fix(self, result: CheckResult) -> int:
        fixed = 0
        stage = get_usd_stage()
        if stage is not None and Usd is not None:
            for path_str in result.items:
                try:
                    prim = stage.GetPrimAtPath(path_str)
                    if prim and prim.IsValid():
                        prim.SetActive(True)
                        fixed += 1
                except Exception:
                    pass
            return fixed

        # Maya fallback ----------------------------------------------------
        for ref in result.items:
            try:
                cmds.file(loadReference=ref)
                fixed += 1
            except Exception:
                pass
        return fixed


class MissingReferenceArcCheck(BaseCheck):
    id          = "assets_no_ref_arc"
    label       = "Asset Prims Without a Reference Arc"
    category    = Category.ASSETS
    severity    = Severity.ERROR
    fixable     = False
    description = (
        "Every direct child of /Shot/Characters, /Shot/Props, and "
        "/Shot/Environment must carry a USD reference arc. "
        "Prims with only inline opinions or payload arcs violate the "
        "pipeline contract and will break downstream assembly."
    )
    profiles    = ["shot", "delivery", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            stage = get_usd_stage()
            if stage is None or Usd is None:
                return self._ok()  # Non-USD scene — nothing to validate.

            bad = [
                str(prim.GetPath())
                for prim in _asset_prims(stage)
                if not _prim_has_ref(prim)
            ]
            return self._result(bad) if bad else self._ok()
        except Exception as e:
            return self._err(str(e))


class DuplicateReferencePathsCheck(BaseCheck):
    id          = "assets_duplicate_refs"
    label       = "Duplicate Reference Paths"
    category    = Category.ASSETS
    severity    = Severity.INFO
    fixable     = False
    description = (
        "Informs when the same file is referenced more than once across "
        "Characters / Props / Environment. This can be intentional (multiple "
        "hero instances) but should be confirmed."
    )
    profiles    = ["shot", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            stage = get_usd_stage()
            if stage is not None and Usd is not None:
                path_to_prims: dict[str, list[str]] = {}
                for prim in _asset_prims(stage):
                    for ref_path in _prim_ref_paths(prim):
                        path_to_prims.setdefault(ref_path, []).append(str(prim.GetPath()))
                duplicates = [
                    f"{os.path.basename(p)}  ({len(prims)}×)  {', '.join(prims)}"
                    for p, prims in path_to_prims.items()
                    if len(prims) > 1
                ]
                return self._result(duplicates) if duplicates else self._ok()

            # Maya fallback ------------------------------------------------
            paths: dict[str, list[str]] = {}
            for ref in _all_maya_refs():
                try:
                    path = cmds.referenceQuery(ref, filename=True, withoutCopyNumber=True)
                    paths.setdefault(path, []).append(ref)
                except Exception:
                    pass
            duplicates = [
                f"{os.path.basename(p)}  ({len(refs)}×)"
                for p, refs in paths.items()
                if len(refs) > 1
            ]
            return self._result(duplicates) if duplicates else self._ok()
        except Exception as e:
            return self._err(str(e))


class ReferenceEditCountCheck(BaseCheck):
    id          = "assets_ref_edits"
    label       = "Asset Prims with Many Session Overrides"
    category    = Category.ASSETS
    severity    = Severity.INFO
    fixable     = False
    description = (
        f"Asset prims with more than {_EDIT_THRESHOLD} properties overridden "
        "in the session layer may indicate accidental edits to referenced nodes. "
        "Review and remove unintended overrides before delivery."
    )
    profiles    = ["shot", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            stage = get_usd_stage()
            if stage is not None and Usd is not None:
                session_layer = stage.GetSessionLayer()
                heavy: list[str] = []
                for prim in _asset_prims(stage):
                    try:
                        spec = session_layer.GetPrimAtPath(prim.GetPath())
                        if spec is None:
                            continue
                        count = len(spec.properties)
                        if count > _EDIT_THRESHOLD:
                            heavy.append(f"{prim.GetPath()}  ({count} overrides)")
                    except Exception:
                        pass
                return self._result(heavy) if heavy else self._ok()

            # Maya fallback ------------------------------------------------
            heavy = []
            for ref in _all_maya_refs():
                try:
                    edits = cmds.referenceQuery(ref, editStrings=True) or []
                    if len(edits) > _EDIT_THRESHOLD:
                        heavy.append(f"{ref}  ({len(edits)} edits)")
                except Exception:
                    pass
            return self._result(heavy) if heavy else self._ok()
        except Exception as e:
            return self._err(str(e))


ALL_CHECKS = [
    BrokenReferencesCheck(),
    UnloadedReferencesCheck(),
    MissingReferenceArcCheck(),
    DuplicateReferencePathsCheck(),
    ReferenceEditCountCheck(),
]
