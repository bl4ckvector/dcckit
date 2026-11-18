"""
naming.py — Naming convention checks.
"""

from __future__ import annotations
import re
from collections import defaultdict

import maya.cmds as cmds

from .base import BaseCheck, CheckResult, Category, Severity, COMP_NODES

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

_BATCH_CACHE: dict = {}

def _batch_names(uuids: list) -> list:
    """Resolve UUIDs -> short names. Uses a module-level cache reset per run."""
    miss = [u for u in uuids if u not in _BATCH_CACHE]
    if miss:
        names = cmds.ls(miss, uuid=True) or []
        for i, u in enumerate(miss):
            _BATCH_CACHE[u] = names[i] if i < len(names) else None
    return [_BATCH_CACHE.get(u) for u in uuids]

def reset_cache():
    _BATCH_CACHE.clear()

_DEFAULT_NODES = frozenset(["persp", "top", "front", "side", "bottom", "back", "left"])

# Regex for generic Maya default names like pCube1, nurbsPlane2, polySurface3 etc.
_DEFAULT_NAME_RE = re.compile(
    r"^(pCube|pSphere|pCylinder|pCone|pPlane|pTorus|pPipe|pPyramid|"
    r"nurbsCurve|nurbsSurface|nurbsPlane|nurbsCircle|nurbsSquare|"
    r"polySurface|transform|group|mesh|curve|surface|locator|joint|"
    r"camera|light|pointLight|spotLight|directionalLight|areaLight|"
    r"volume|fluid|particle|nParticle|cloth|hair|"
    r"deformableShape|lattice|cluster|blendShape)\d+$",
    re.IGNORECASE
)


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------

class TrailingNumbers(BaseCheck):
    id          = "trailing_numbers"
    label       = "Trailing Numbers"
    category    = Category.NAMING
    severity    = Severity.WARNING
    fixable     = False
    description = "Nodes whose short name ends with a digit (e.g. arm1, leg_02)."
    profiles    = ["all", "char", "prop", "env"]

    def run(self, nodes, _sl) -> CheckResult:
        names  = _batch_names(nodes)
        bad    = [n for n, name in zip(nodes, names)
                  if name and name.rsplit("|", 1)[-1].rsplit(":", 1)[-1][-1:].isdigit()]
        return self._result(COMP_NODES, bad)


class DuplicateNames(BaseCheck):
    id          = "duplicate_names"
    label       = "Duplicate Names"
    category    = Category.NAMING
    severity    = Severity.ERROR
    fixable     = False
    description = "Multiple nodes sharing the same short name — causes ambiguous selection in pipelines."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, nodes, _sl) -> CheckResult:
        names   = _batch_names(nodes)
        by_name = defaultdict(list)
        skip    = frozenset(["persp", "top", "front", "side", "defaultLightSet", "defaultObjectSet"])
        for uuid, name in zip(nodes, names):
            if not name:
                continue
            short = name.rsplit("|", 1)[-1].split(":", 1)[-1]
            if short not in skip:
                by_name[short].append(uuid)
        bad = [u for group in by_name.values() if len(group) > 1 for u in group]
        return self._result(COMP_NODES, bad)


class Namespaces(BaseCheck):
    id          = "namespaces"
    label       = "Namespaces"
    category    = Category.NAMING
    severity    = Severity.ERROR
    fixable     = True
    description = "Nodes inside a non-root namespace. Namespaces must be stripped before delivery."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = [u for u, n in zip(nodes, names) if n and ":" in n]
        return self._result(COMP_NODES, bad)

    def fix(self, result: CheckResult) -> int:
        fixed = 0
        for uuid in result.items:
            name = cmds.ls(uuid) or []
            if name:
                try:
                    cmds.namespace(mergeNamespaceWithRoot=True,
                                   removeNamespace=name[0].rsplit("|", 1)[-1].split(":")[0])
                    fixed += 1
                except Exception:
                    pass
        return fixed


class PastedNames(BaseCheck):
    id          = "pasted_names"
    label       = "Pasted Names"
    category    = Category.NAMING
    severity    = Severity.ERROR
    fixable     = False
    description = "Nodes with 'pasted__' prefix — indicates copy-paste from another scene."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = [u for u, n in zip(nodes, names)
                 if n and "pasted__" in n.rsplit("|", 1)[-1]]
        return self._result(COMP_NODES, bad)


class ShapeNames(BaseCheck):
    id          = "shape_names"
    label       = "Shape Names"
    category    = Category.NAMING
    severity    = Severity.WARNING
    fixable     = True
    description = "Shape nodes not following the {transform}Shape convention."
    profiles    = ["all", "char", "prop", "env"]

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = []
        for uuid, name in zip(nodes, names):
            if not name:
                continue
            try:
                shapes = cmds.listRelatives(name, shapes=True, fullPath=False)
                if shapes:
                    short = name.rsplit("|", 1)[-1].split(":", 1)[-1]
                    if shapes[0] != short + "Shape":
                        bad.append(uuid)
            except Exception:
                pass
        return self._result(COMP_NODES, bad)

    def fix(self, result: CheckResult) -> int:
        fixed = 0
        for uuid in result.items:
            name = cmds.ls(uuid) or []
            if not name:
                continue
            try:
                short  = name[0].rsplit("|", 1)[-1].split(":", 1)[-1]
                shapes = cmds.listRelatives(name[0], shapes=True, fullPath=False)
                if shapes:
                    cmds.rename(shapes[0], short + "Shape")
                    fixed += 1
            except Exception:
                pass
        return fixed


class DefaultNames(BaseCheck):
    id          = "default_names"
    label       = "Default Maya Names"
    category    = Category.NAMING
    severity    = Severity.WARNING
    fixable     = False
    description = "Nodes still using default Maya names (pCube1, nurbsPlane2, etc.)."
    profiles    = ["all", "char", "prop", "env"]

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = []
        for uuid, name in zip(nodes, names):
            if not name:
                continue
            short = name.rsplit("|", 1)[-1].split(":", 1)[-1]
            if short not in _DEFAULT_NODES and _DEFAULT_NAME_RE.match(short):
                bad.append(uuid)
        return self._result(COMP_NODES, bad)


class NonAsciiNames(BaseCheck):
    id          = "non_ascii_names"
    label       = "Non-ASCII Names"
    category    = Category.NAMING
    severity    = Severity.ERROR
    fixable     = False
    description = "Node names containing non-ASCII characters — breaks cross-platform pipelines."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = []
        for uuid, name in zip(nodes, names):
            if not name:
                continue
            short = name.rsplit("|", 1)[-1]
            try:
                short.encode("ascii")
            except UnicodeEncodeError:
                bad.append(uuid)
        return self._result(COMP_NODES, bad)


ALL_CHECKS = [
    TrailingNumbers(),
    DuplicateNames(),
    Namespaces(),
    PastedNames(),
    ShapeNames(),
    DefaultNames(),
    NonAsciiNames(),
]
