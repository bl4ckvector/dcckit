"""
hierarchy.py — Scene hierarchy / structure checks for LayoutQC.

Validates that required top-level groups exist, cameras are properly
grouped, and that no stray geometry is floating at world root level.
"""

from __future__ import annotations

import maya.cmds as cmds

from common_utils.usd_utils import Usd, get_usd_stage  # type: ignore
from .base import BaseCheck, CheckResult, Category, Severity, RunContext


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

# Required USD scopes under the Shot scope on the stage
_REQUIRED_SCOPES = ["Characters", "Environment", "Props", "Cameras"]

# Default nodes that are always present — excluded from stray-node check
_DEFAULT_NODES = frozenset([
    "persp", "top", "front", "side",
    "perspShape", "topShape", "frontShape", "sideShape",
    "groundPlane_transform", "defaultLayer",
    "defaultObjectSet", "initialShadingGroup", "initialParticleSE",
    "lambert1", "particleCloud1",
])


def _world_nodes() -> list[str]:
    return [n for n in (cmds.ls(assemblies=True) or []) if n not in _DEFAULT_NODES]


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

class RequiredScopeCheck(BaseCheck):
    id          = "hierarchy_required_scopes"
    label       = "Required USD Scopes on Stage"
    category    = Category.HIERARCHY
    severity    = Severity.ERROR
    fixable     = False
    description = (
        "The USD stage must contain a 'Shot' scope with child scopes "
        "'Characters', 'Environment', 'Props', and 'Cameras'."
    )
    profiles    = ["shot", "delivery", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            stage = get_usd_stage()
            if stage is None:
                # Non-USD scene: nothing to validate here.
                return self._ok()

            missing: list[str] = []

            shot_prim = stage.GetPrimAtPath("/Shot")
            if not shot_prim or not shot_prim.IsValid():
                missing.append("Shot (scope)")
                # If Shot itself is missing, all child scopes are implicitly missing.
                missing.extend(_REQUIRED_SCOPES)
                return self._result(missing)

            for scope_name in _REQUIRED_SCOPES:
                child_path = f"/Shot/{scope_name}"
                prim = stage.GetPrimAtPath(child_path)
                if not prim or not prim.IsValid():
                    missing.append(scope_name)

            return self._result(missing) if missing else self._ok()
        except Exception as e:
            return self._err(str(e))


class CamerasInGroupCheck(BaseCheck):
    id          = "hierarchy_cameras_grouped"
    label       = "USD Cameras Not Under /Shot/Cameras"
    category    = Category.HIERARCHY
    severity    = Severity.WARNING
    fixable     = False
    description = (
        "USD Camera prims on the stage should live under the /Shot/Cameras scope. "
        "Cameras outside this scope can cause issues during USD export and assembly."
    )
    profiles    = ["shot", "delivery", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            stage = get_usd_stage()
            if stage is None or Usd is None:
                # Non-USD scene: nothing to validate here.
                return self._ok()

            stray: list[str] = []
            for prim in stage.Traverse():
                if prim.GetTypeName() != "Camera":
                    continue
                path_str = str(prim.GetPath())
                # Expected: /Shot/Cameras/<camera_prim>
                if not path_str.startswith("/Shot/Cameras/"):
                    stray.append(path_str)

            return self._result(stray) if stray else self._ok()
        except Exception as e:
            return self._err(str(e))


class StrayWorldNodesCheck(BaseCheck):
    id          = "hierarchy_stray_nodes"
    label       = "Stray Nodes at World Root"
    category    = Category.HIERARCHY
    severity    = Severity.WARNING
    fixable     = False
    description = (
        "When a USD stage is present, the only node allowed at Maya world root "
        "is the USD proxy stage transform. Every other transform is considered "
        "stray and must be moved inside the stage or removed."
    )
    profiles    = ["shot", "delivery", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            # ------------------------------------------------------------------
            # USD scene: the proxy stage transform is the sole permitted root node.
            # ------------------------------------------------------------------
            proxy_shapes = cmds.ls(type="mayaUsdProxyShapeBase", long=False) or []
            if proxy_shapes:
                # Collect the parent transform of every proxy shape — there is
                # normally exactly one, but handle multiple gracefully.
                stage_transforms: set[str] = set()
                for shape in proxy_shapes:
                    parents = cmds.listRelatives(shape, parent=True, path=False) or []
                    stage_transforms.update(parents)

                stray = [
                    node for node in _world_nodes()
                    if node not in stage_transforms
                ]
                return self._result(stray) if stray else self._ok()

            # ------------------------------------------------------------------
            # Non-USD scene: nothing to validate — layout always uses a USD stage.
            # ------------------------------------------------------------------
            return self._ok()
        except Exception as e:
            return self._err(str(e))


class HierarchyDepthCheck(BaseCheck):
    id          = "hierarchy_depth"
    label       = "Excessive Hierarchy Depth"
    category    = Category.HIERARCHY
    severity    = Severity.INFO
    fixable     = False
    description = (
        "Groups nested more than 8 levels deep can slow down USD export and "
        "make the outliner difficult to navigate. Flatten or reorganise where possible."
    )
    profiles    = ["all"]

    _MAX_DEPTH = 8

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            deep = []
            for node in cmds.ls(transforms=True, long=True) or []:
                depth = node.count("|")
                if depth > self._MAX_DEPTH:
                    short = node.rsplit("|", 1)[-1]
                    if short not in _DEFAULT_NODES:
                        deep.append(f"{short}  (depth={depth})")
            return self._result(deep) if deep else self._ok()
        except Exception as e:
            return self._err(str(e))


ALL_CHECKS = [
    RequiredScopeCheck(),
    CamerasInGroupCheck(),
    StrayWorldNodesCheck(),
    HierarchyDepthCheck(),
]
