"""
transforms.py — Transform, pivot, and history checks.
"""

from __future__ import annotations

import maya.cmds as cmds

from .base import BaseCheck, CheckResult, Category, Severity, COMP_NODES
from .naming import _batch_names


class FrozenTransforms(BaseCheck):
    id          = "frozen_transforms"
    label       = "Frozen Transforms"
    category    = Category.TRANSFORMS
    severity    = Severity.ERROR
    fixable     = True
    description = "Transforms with non-zero translate/rotate or non-unit scale. Must be frozen for pipeline."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = []
        for uuid, name in zip(nodes, names):
            if not name:
                continue
            try:
                t = cmds.xform(name, q=True, worldSpace=True, translation=True)
                r = cmds.xform(name, q=True, worldSpace=True, rotation=True)
                s = cmds.xform(name, q=True, worldSpace=True, scale=True)
                if t != [0.0, 0.0, 0.0] or r != [0.0, 0.0, 0.0] or s != [1.0, 1.0, 1.0]:
                    bad.append(uuid)
            except Exception:
                pass
        return self._result(COMP_NODES, bad)

    def fix(self, result: CheckResult) -> int:
        fixed = 0
        for uuid in result.items:
            name = cmds.ls(uuid) or []
            if name:
                try:
                    cmds.makeIdentity(name[0], apply=True, t=True, r=True, s=True, n=False)
                    fixed += 1
                except Exception:
                    pass
        return fixed


class NegativeScale(BaseCheck):
    id          = "negative_scale"
    label       = "Negative Scale"
    category    = Category.TRANSFORMS
    severity    = Severity.ERROR
    fixable     = True
    description = "Nodes with a negative scale axis — inverts normals and breaks simulations."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = []
        for uuid, name in zip(nodes, names):
            if not name:
                continue
            try:
                s = cmds.xform(name, q=True, worldSpace=True, scale=True)
                if any(v < 0 for v in s):
                    bad.append(uuid)
            except Exception:
                pass
        return self._result(COMP_NODES, bad)

    def fix(self, result: CheckResult) -> int:
        fixed = 0
        for uuid in result.items:
            name = cmds.ls(uuid) or []
            if name:
                try:
                    cmds.makeIdentity(name[0], apply=True, s=True, n=False)
                    fixed += 1
                except Exception:
                    pass
        return fixed


class ConstructionHistory(BaseCheck):
    id          = "construction_history"
    label       = "Construction History"
    category    = Category.TRANSFORMS
    severity    = Severity.WARNING
    fixable     = True
    description = "Mesh nodes with construction history nodes upstream. Adds overhead; strip before publish."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = []
        for uuid, name in zip(nodes, names):
            if not name:
                continue
            try:
                shapes = cmds.listRelatives(name, shapes=True, fullPath=True) or []
                for sh in shapes:
                    if cmds.nodeType(sh) != "mesh":
                        continue
                    hist = cmds.listHistory(sh) or []
                    if len(hist) > 1:
                        bad.append(uuid)
                        break
            except Exception:
                pass
        return self._result(COMP_NODES, bad)

    def fix(self, result: CheckResult) -> int:
        fixed = 0
        for uuid in result.items:
            name = cmds.ls(uuid) or []
            if name:
                try:
                    cmds.delete(name[0], constructionHistory=True)
                    fixed += 1
                except Exception:
                    pass
        return fixed


class UncenteredPivots(BaseCheck):
    id          = "uncentered_pivots"
    label       = "Pivots Not at Origin"
    category    = Category.TRANSFORMS
    severity    = Severity.ERROR
    fixable     = True
    description = "Pivots (rotate and scale) must be at world origin (0, 0, 0) for pipeline compliance."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    _TOL = 1e-4

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = []
        for uuid, name in zip(nodes, names):
            if not name:
                continue
            try:
                rp = cmds.xform(name, q=True, worldSpace=True, rotatePivot=True)
                sp = cmds.xform(name, q=True, worldSpace=True, scalePivot=True)
                if (abs(rp[0]) > self._TOL or abs(rp[1]) > self._TOL or abs(rp[2]) > self._TOL or
                        abs(sp[0]) > self._TOL or abs(sp[1]) > self._TOL or abs(sp[2]) > self._TOL):
                    bad.append(uuid)
            except Exception:
                pass
        return self._result(COMP_NODES, bad)

    def fix(self, result: CheckResult) -> int:
        fixed = 0
        for uuid in result.items:
            name = cmds.ls(uuid) or []
            if name:
                try:
                    cmds.xform(name[0], worldSpace=True, rotatePivot=(0, 0, 0))
                    cmds.xform(name[0], worldSpace=True, scalePivot=(0, 0, 0))
                    fixed += 1
                except Exception:
                    pass
        return fixed


class LockedChannels(BaseCheck):
    id          = "locked_channels"
    label       = "Locked Channels"
    category    = Category.TRANSFORMS
    severity    = Severity.INFO
    fixable     = True
    description = "Transform or scale channels that are locked — may interfere with downstream rigging."
    profiles    = ["all", "prop", "env"]

    _ATTRS = ["tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz"]

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = []
        for uuid, name in zip(nodes, names):
            if not name:
                continue
            try:
                for attr in self._ATTRS:
                    if cmds.getAttr(f"{name}.{attr}", lock=True):
                        bad.append(uuid)
                        break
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
                for attr in self._ATTRS:
                    cmds.setAttr(f"{name[0]}.{attr}", lock=False)
                fixed += 1
            except Exception:
                pass
        return fixed


ALL_CHECKS = [
    FrozenTransforms(),
    NegativeScale(),
    ConstructionHistory(),
    UncenteredPivots(),
    LockedChannels(),
]
