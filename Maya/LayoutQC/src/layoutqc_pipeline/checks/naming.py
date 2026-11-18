"""
naming.py — Naming convention checks for LayoutQC.

Validates top-level group names, reference namespace naming,
and general node naming conventions for layout scenes.
"""

from __future__ import annotations
import re

import maya.cmds as cmds

from common_utils.jobs_utils import get_current_job
from .base import BaseCheck, CheckResult, Category, Severity, RunContext


# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

# Groups: UPPER_SNAKE_CASE or PascalCase allowed at top level
_GROUP_RE     = re.compile(r"^[A-Z][A-Z0-9a-z_]*$")
# Namespaces: alphanumeric with optional underscores, no trailing numbers added by Maya
_NS_TRAILING  = re.compile(r"_\d+$")
# Default camera names to skip
_DEFAULT_NODES = frozenset(["persp", "top", "front", "side",
                             "perspShape", "topShape", "frontShape", "sideShape",
                             "groundPlane_transform", "defaultLayer",
                             "defaultObjectSet", "initialShadingGroup",
                             "initialParticleSE", "lambert1", "particleCloud1"])


def _world_nodes() -> list[str]:
    """Return short names of all top-level transforms (excluding default nodes)."""
    roots = cmds.ls(assemblies=True) or []
    return [r for r in roots if r not in _DEFAULT_NODES]


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

class StageNamingCheck(BaseCheck):
    id          = "naming_stage"
    label       = "USD Stage Naming"
    category    = Category.NAMING
    severity    = Severity.WARNING
    fixable     = False
    description = (
        "The USD stage transform should follow the pipeline convention "
        "<job_in_shot>_layout_stage (e.g. ABCD_1280_layout_stage). "
        "This is derived from the current Metal job."
    )
    profiles    = ["shot", "delivery", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            # Find the primary mayaUsd proxy shape for the layout stage
            proxies = cmds.ls(type="mayaUsdProxyShapeBase", long=False) or []
            if not proxies:
                return self._ok()  # nothing to validate in non-USD scenes

            proxy = proxies[0]
            parents = cmds.listRelatives(proxy, parent=True, path=False) or []
            if not parents:
                return self._ok()

            stage_xform = parents[0]

            # Build expected name from Metal job context
            job = get_current_job()
            job_in_shot = job.shot or job.job_path.name
            expected = f"{job_in_shot}_layout_stage"

            if stage_xform != expected:
                return self._result([f"{stage_xform}  (expected: {expected})"])
            return self._ok()
        except Exception as e:
            return self._err(str(e))


class ReferenceNamespaceCheck(BaseCheck):
    id          = "naming_ref_namespace"
    label       = "Reference Namespace Trailing Numbers"
    category    = Category.NAMING
    severity    = Severity.WARNING
    fixable     = False
    description = (
        "Maya appends trailing numbers (e.g. charA_1, charA_2) to namespaces "
        "when the same asset is referenced multiple times without explicit namespaces. "
        "Each reference should have a unique, descriptive namespace."
    )
    profiles    = ["shot", "delivery", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            bad = []
            refs = cmds.ls(references=True) or []
            for ref in refs:
                try:
                    ns = cmds.referenceQuery(ref, namespace=True)
                    if ns and _NS_TRAILING.search(ns.lstrip(":")):
                        bad.append(f"{ref}  (ns={ns})")
                except Exception:
                    pass
            return self._result(bad) if bad else self._ok()
        except Exception as e:
            return self._err(str(e))


class NodeTrailingNumberCheck(BaseCheck):
    id          = "naming_trailing_numbers"
    label       = "Nodes with Trailing Numbers"
    category    = Category.NAMING
    severity    = Severity.INFO
    fixable     = False
    description = (
        "Transforms with names like 'group1', 'pCube2', 'locator3' suggest "
        "default Maya naming. These should be renamed to meaningful names."
    )
    profiles    = ["shot", "all"]

    _RE = re.compile(r"(group|pCube|pSphere|pCylinder|pPlane|locator|null|transform)\d+$",
                     re.IGNORECASE)

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            bad = []
            for node in cmds.ls(transforms=True) or []:
                short = node.rsplit("|", 1)[-1]
                if short in _DEFAULT_NODES:
                    continue
                if self._RE.match(short):
                    bad.append(short)
            return self._result(bad) if bad else self._ok()
        except Exception as e:
            return self._err(str(e))


ALL_CHECKS = [
    StageNamingCheck(),
    ReferenceNamespaceCheck(),
    NodeTrailingNumberCheck(),
]
