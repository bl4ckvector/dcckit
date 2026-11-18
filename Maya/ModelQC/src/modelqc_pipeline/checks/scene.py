"""
scene.py — Scene hygiene checks (layers, shaders, groups, etc.)
"""

from __future__ import annotations

import maya.cmds as cmds

from .base import BaseCheck, CheckResult, Category, Severity, COMP_NODES
from .naming import _batch_names

_DEFAULT_CAMERAS = frozenset(["persp", "top", "front", "side", "bottom", "back", "left"])


class EmptyGroups(BaseCheck):
    id          = "empty_groups"
    label       = "Empty Groups"
    category    = Category.SCENE
    severity    = Severity.WARNING
    fixable     = True
    description = "Transform nodes with no children or shapes — unused organisational nodes."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = []
        for uuid, name in zip(nodes, names):
            if not name:
                continue
            short = name.rsplit("|", 1)[-1].split(":", 1)[-1]
            if short in _DEFAULT_CAMERAS:
                continue
            try:
                if cmds.nodeType(name) != "transform":
                    continue
                children = cmds.listRelatives(name, children=True, fullPath=True)
                shapes   = cmds.listRelatives(name, shapes=True, fullPath=True)
                if not children and not shapes:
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
                    cmds.delete(name[0])
                    fixed += 1
                except Exception:
                    pass
        return fixed


class ParentedGeometry(BaseCheck):
    id          = "parented_geometry"
    label       = "Geometry Parented to Geometry"
    category    = Category.SCENE
    severity    = Severity.ERROR
    fixable     = False
    description = "Mesh transforms parented directly under another mesh transform — breaks hierarchy conventions."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = []
        for uuid, name in zip(nodes, names):
            if not name:
                continue
            try:
                parents = cmds.listRelatives(name, parent=True, fullPath=True) or []
                for parent in parents:
                    if any(cmds.nodeType(c) == "mesh"
                           for c in (cmds.listRelatives(parent, fullPath=True) or [])):
                        bad.append(uuid)
                        break
            except Exception:
                pass
        return self._result(COMP_NODES, bad)


class DisplayLayers(BaseCheck):
    id          = "display_layers"
    label       = "Display Layers"
    category    = Category.SCENE
    severity    = Severity.WARNING
    fixable     = True
    description = "Non-default display layers present. Should be removed before publish."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, _nodes, _sl) -> CheckResult:
        bad = []
        for layer in cmds.ls(type="displayLayer") or []:
            if layer not in ("defaultLayer", "default"):
                uuid = cmds.ls(layer, uuid=True)
                if uuid:
                    bad.append(uuid[0])
        return self._result(COMP_NODES, bad)

    def fix(self, result: CheckResult) -> int:
        fixed = 0
        for uuid in result.items:
            name = cmds.ls(uuid) or []
            if name:
                try:
                    # Remove objects from layer first
                    members = cmds.editDisplayLayerMembers(name[0], q=True) or []
                    if members:
                        cmds.editDisplayLayerMembers("defaultLayer", members)
                    cmds.delete(name[0])
                    fixed += 1
                except Exception:
                    pass
        return fixed


class AnimationLayers(BaseCheck):
    id          = "animation_layers"
    label       = "Animation Layers"
    category    = Category.SCENE
    severity    = Severity.WARNING
    fixable     = False
    description = "Non-default animation layers present in a model scene."
    profiles    = ["all", "char", "prop", "env"]

    def run(self, _nodes, _sl) -> CheckResult:
        bad = []
        for layer in cmds.ls(type="animLayer") or []:
            if layer != "BaseAnimation":
                uuid = cmds.ls(layer, uuid=True)
                if uuid:
                    bad.append(uuid[0])
        return self._result(COMP_NODES, bad)


class CustomShaders(BaseCheck):
    id          = "custom_shaders"
    label       = "Custom Shaders"
    category    = Category.SCENE
    severity    = Severity.WARNING
    fixable     = True
    description = "Meshes assigned a shader other than the default Lambert. Models should ship clean."
    profiles    = ["all", "prop", "char", "env"]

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
                    sgs = cmds.listConnections(sh, type="shadingEngine") or []
                    if sgs and sgs[0] != "initialShadingGroup":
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
                shapes = cmds.listRelatives(name[0], shapes=True, fullPath=True) or []
                for sh in shapes:
                    if cmds.nodeType(sh) == "mesh":
                        cmds.sets(sh, edit=True, forceElement="initialShadingGroup")
                fixed += 1
            except Exception:
                pass
        return fixed


class UnusedMaterials(BaseCheck):
    id          = "unused_materials"
    label       = "Unused Materials"
    category    = Category.SCENE
    severity    = Severity.INFO
    fixable     = True
    description = "Material nodes not connected to any geometry — leftover clutter."
    profiles    = ["all", "char", "prop", "env"]

    _DEFAULT_MATS = frozenset(["lambert1", "standardSurface1", "particleCloud1"])

    def run(self, _nodes, _sl) -> CheckResult:
        bad = []
        all_mats = [m for m in (cmds.ls(materials=True) or [])
                    if m not in self._DEFAULT_MATS]
        for mat in all_mats:
            sgs = cmds.listConnections(mat, type="shadingEngine") or []
            used = False
            for sg in sgs:
                members = cmds.sets(sg, q=True) or []
                if any(cmds.objectType(m) in ("mesh", "nurbsSurface", "nurbsCurve")
                       for m in members):
                    used = True
                    break
            if not used:
                uuid = cmds.ls(mat, uuid=True)
                if uuid:
                    bad.append(uuid[0])
        return self._result(COMP_NODES, bad)

    def fix(self, result: CheckResult) -> int:
        fixed = 0
        for uuid in result.items:
            name = cmds.ls(uuid) or []
            if name:
                try:
                    cmds.delete(name[0])
                    fixed += 1
                except Exception:
                    pass
        return fixed


class SmoothMeshPreview(BaseCheck):
    id          = "smooth_mesh_preview"
    label       = "Smooth Mesh Preview On"
    category    = Category.SCENE
    severity    = Severity.INFO
    fixable     = True
    description = "Meshes with displaySmoothMesh enabled — not the actual subdivided mesh."
    profiles    = ["all", "char", "prop", "env"]

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = []
        for uuid, name in zip(nodes, names):
            if not name:
                continue
            try:
                shapes = cmds.listRelatives(name, shapes=True, fullPath=True) or []
                for sh in shapes:
                    if cmds.nodeType(sh) == "mesh":
                        if cmds.getAttr(f"{sh}.displaySmoothMesh") != 0:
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
                shapes = cmds.listRelatives(name[0], shapes=True, fullPath=True) or []
                for sh in shapes:
                    if cmds.nodeType(sh) == "mesh":
                        cmds.setAttr(f"{sh}.displaySmoothMesh", 0)
                fixed += 1
            except Exception:
                pass
        return fixed


class Keyframes(BaseCheck):
    id          = "keyframes"
    label       = "Keyframes on Geo"
    category    = Category.SCENE
    severity    = Severity.WARNING
    fixable     = True
    description = "Geometry transforms with animation curves attached — unexpected in a model scene."
    profiles    = ["all", "prop", "env"]

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = []
        for uuid, name in zip(nodes, names):
            if not name:
                continue
            try:
                anim = cmds.listConnections(name, type="animCurve") or []
                if anim:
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
                    cmds.cutKey(name[0], clear=True)
                    fixed += 1
                except Exception:
                    pass
        return fixed


ALL_CHECKS = [
    EmptyGroups(),
    ParentedGeometry(),
    DisplayLayers(),
    AnimationLayers(),
    CustomShaders(),
    UnusedMaterials(),
    SmoothMeshPreview(),
    Keyframes(),
]
