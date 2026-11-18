"""
uvs.py — UV layout and quality checks.
"""

from __future__ import annotations
from collections import defaultdict

import maya.cmds as cmds
import maya.api.OpenMaya as om

from .base import (BaseCheck, CheckResult, Category, Severity,
                   COMP_NODES, COMP_POLYGON, COMP_UV)


class MissingUVs(BaseCheck):
    id          = "missing_uvs"
    label       = "Missing UVs"
    category    = Category.UVS
    severity    = Severity.ERROR
    fixable     = False
    description = "Faces with no UV assignment. Required for texturing and rendering."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, _nodes, sl_mesh) -> CheckResult:
        result = defaultdict(list)
        selIt  = om.MItSelectionList(sl_mesh)
        while not selIt.isDone():
            faceIt = om.MItMeshPolygon(selIt.getDagPath())
            uuid   = om.MFnDependencyNode(selIt.getDagPath().node()).uuid().asString()
            while not faceIt.isDone():
                if not faceIt.hasUVs():
                    result[uuid].append(faceIt.index())
                faceIt.next()
            selIt.next()
        return self._result(COMP_POLYGON, result)


class OverlappingUVs(BaseCheck):
    id          = "overlapping_uvs"
    label       = "Overlapping UVs"
    category    = Category.UVS
    severity    = Severity.WARNING
    fixable     = False
    description = "UV faces that overlap each other within the same tile. Causes baking artefacts."
    profiles    = ["all", "char", "prop", "env"]

    def run(self, nodes, _sl) -> CheckResult:
        result = defaultdict(list)
        try:
            names = cmds.ls(nodes, uuid=True) or []
        except Exception:
            names = []
        for uuid in names:
            node_name = cmds.ls(uuid) or []
            if not node_name:
                continue
            shapes = cmds.listRelatives(node_name[0], shapes=True,
                                        type="mesh", noIntermediate=True) or []
            if not shapes:
                continue
            overlapping = cmds.polyUVOverlap(f"{shapes[0]}.f[*]", oc=True) or []
            for o in overlapping:
                try:
                    idx = int(o.split(".f[")[1].rstrip("]"))
                    result[uuid].append(idx)
                except (IndexError, ValueError):
                    pass
        return self._result(COMP_POLYGON, result)


class UVRange(BaseCheck):
    id          = "uv_range"
    label       = "UVs Out of Range"
    category    = Category.UVS
    severity    = Severity.WARNING
    fixable     = False
    description = "UV coordinates outside the 0-10 (U) and 0+ (V) range. Unusual for VFX assets."
    profiles    = ["all", "char", "prop", "env"]

    def run(self, _nodes, sl_mesh) -> CheckResult:
        result = defaultdict(list)
        selIt  = om.MItSelectionList(sl_mesh)
        while not selIt.isDone():
            mesh = om.MFnMesh(selIt.getDagPath())
            uuid = om.MFnDependencyNode(selIt.getDagPath().node()).uuid().asString()
            Us, Vs = mesh.getUVs()
            for i, (u, v) in enumerate(zip(Us, Vs)):
                if u < 0 or u > 10 or v < 0:
                    result[uuid].append(i)
            selIt.next()
        return self._result(COMP_UV, result)


class UVOnBorder(BaseCheck):
    id          = "uv_on_border"
    label       = "UVs on Tile Border"
    category    = Category.UVS
    severity    = Severity.INFO
    fixable     = False
    description = "UV points sitting exactly on a UDIM tile boundary — can cause filtering seams."
    profiles    = ["all", "char", "prop"]

    def run(self, _nodes, sl_mesh) -> CheckResult:
        result = defaultdict(list)
        selIt  = om.MItSelectionList(sl_mesh)
        while not selIt.isDone():
            mesh = om.MFnMesh(selIt.getDagPath())
            uuid = om.MFnDependencyNode(selIt.getDagPath().node()).uuid().asString()
            Us, Vs = mesh.getUVs()
            for i, (u, v) in enumerate(zip(Us, Vs)):
                if abs(round(u) - u) < 1e-5 or abs(round(v) - v) < 1e-5:
                    result[uuid].append(i)
            selIt.next()
        return self._result(COMP_UV, result)


class UVCrossBorder(BaseCheck):
    id          = "uv_cross_border"
    label       = "UV Cross-Tile Faces"
    category    = Category.UVS
    severity    = Severity.WARNING
    fixable     = False
    description = "Faces whose vertices span more than one UDIM tile."
    profiles    = ["all", "char", "prop", "env"]

    def run(self, _nodes, sl_mesh) -> CheckResult:
        result = defaultdict(list)
        selIt  = om.MItSelectionList(sl_mesh)
        while not selIt.isDone():
            faceIt = om.MItMeshPolygon(selIt.getDagPath())
            uuid   = om.MFnDependencyNode(selIt.getDagPath().node()).uuid().asString()
            while not faceIt.isDone():
                try:
                    uvs = faceIt.getUVs()
                    U_tiles = {int(u) if u >= 0 else int(u) - 1 for u in uvs[0]}
                    V_tiles = {int(v) if v >= 0 else int(v) - 1 for v in uvs[1]}
                    if len(U_tiles) > 1 or len(V_tiles) > 1:
                        result[uuid].append(faceIt.index())
                except Exception:
                    pass
                faceIt.next()
            selIt.next()
        return self._result(COMP_POLYGON, result)


class MultipleUVSets(BaseCheck):
    id          = "multiple_uv_sets"
    label       = "Multiple UV Sets"
    category    = Category.UVS
    severity    = Severity.INFO
    fixable     = False
    description = "Meshes with more than one UV set. Extra sets should be intentional (lightmap, etc.)."
    profiles    = ["all", "char", "prop", "env"]

    def run(self, nodes, _sl) -> CheckResult:
        bad   = []
        names = cmds.ls(nodes, uuid=True) or []
        for uuid in names:
            node_name = cmds.ls(uuid) or []
            if not node_name:
                continue
            shapes = cmds.listRelatives(node_name[0], shapes=True,
                                        type="mesh", noIntermediate=True) or []
            for sh in shapes:
                sets = cmds.polyUVSet(sh, q=True, allUVSets=True) or []
                if len(sets) > 1:
                    bad.append(uuid)
                    break
        return self._result(COMP_NODES, bad)


ALL_CHECKS = [
    MissingUVs(),
    OverlappingUVs(),
    UVRange(),
    UVOnBorder(),
    UVCrossBorder(),
    MultipleUVSets(),
]
