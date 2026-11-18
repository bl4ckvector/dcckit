"""
pipeline.py — Pipeline / delivery readiness checks.
"""

from __future__ import annotations
import re

import maya.cmds as cmds

from .base import BaseCheck, CheckResult, Category, Severity, COMP_NODES
from .naming import _batch_names

# Studio naming convention (purpose stored as attribute, not in the name):
#
# render:  <name>[_<side>]_<materialId>_GEO   e.g. heroBody_L_IDskin_GEO
# proxy:   <name>[_<side>]_GEO                e.g. heroBody_L_GEO
# lodC:    <name>_lodC_GEO                    e.g. spineBase_lodC_GEO
#
# name       — camelCase (starts lowercase, alphanumeric only)
# side       — L or R (optional for center geometry)
# materialId — starts with "ID", may contain underscores (e.g. IDmetal_steel)
# lodC geometry lives inside the "lodC" group for rigging/skinning work;
# it is exempt from the purpose attribute requirement.
_RENDER_NAME_RE = re.compile(
    r"^[a-z][a-zA-Z0-9]*(?:_(L|R))?_ID[a-zA-Z0-9]+(?:_[a-zA-Z0-9]+)*_GEO$"
)
_PROXY_NAME_RE = re.compile(
    r"^[a-z][a-zA-Z0-9]*(?:_(L|R))?_GEO$"
)
_LODC_NAME_RE = re.compile(
    r"^[a-z][a-zA-Z0-9]*_lodC_GEO$"
)

# Poly-count thresholds (per mesh, warn above these)
WARN_FACE_COUNT  = 500_000
ERROR_FACE_COUNT = 2_000_000


class TopGroupStructure(BaseCheck):
    id          = "top_group_structure"
    label       = "Top-Level Group"
    category    = Category.PIPELINE
    severity    = Severity.ERROR
    fixable     = False
    description = (
        "Scene must have exactly one root transform that is the asset's top group. "
        "Default cameras are excluded from this check."
    )
    profiles    = ["all", "char", "prop", "env", "delivery"]

    _SKIP = frozenset(["persp", "top", "front", "side"])

    def run(self, _nodes, _sl) -> CheckResult:
        roots = [
            n for n in (cmds.ls(assemblies=True) or [])
            if n not in self._SKIP
        ]
        if len(roots) == 1:
            return self._ok()
        # Flag all non-camera roots as the issue
        uuids = []
        for r in roots:
            uid = cmds.ls(r, uuid=True)
            if uid:
                uuids.append(uid[0])
        return self._result(COMP_NODES, uuids)


class NamingConvention(BaseCheck):
    id          = "naming_convention"
    label       = "Naming Convention"
    category    = Category.PIPELINE
    severity    = Severity.WARNING
    fixable     = False
    description = (
        "Mesh transforms must follow the studio naming pattern.  "
        "render: <camelCaseName>[_<side>]_<materialId>_GEO  (e.g. heroBody_L_IDskin_GEO) — requires 'purpose=render' attribute.  "
        "proxy:  <camelCaseName>[_<side>]_GEO               (e.g. heroBody_L_GEO)         — requires 'purpose=proxy' attribute.  "
        "lodC:   <camelCaseName>_lodC_GEO                   (e.g. spineBase_lodC_GEO)     — no purpose attribute required.  "
        "side = L or R (omit for center).  materialId starts with 'ID'."
    )
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = []
        for uuid, name in zip(nodes, names):
            if not name:
                continue
            try:
                shapes = cmds.listRelatives(name, shapes=True, type="mesh") or []
                if not shapes:
                    continue
                short = name.rsplit("|", 1)[-1].split(":", 1)[-1]
                # lodC geometry is exempt from the purpose attribute requirement
                if _LODC_NAME_RE.match(short):
                    continue
                if not cmds.attributeQuery("purpose", node=name, exists=True):
                    bad.append(uuid)
                    continue
                purpose = cmds.getAttr(f"{name}.purpose")
                if purpose == "render":
                    if not _RENDER_NAME_RE.match(short):
                        bad.append(uuid)
                elif purpose == "proxy":
                    if not _PROXY_NAME_RE.match(short):
                        bad.append(uuid)
                else:
                    bad.append(uuid)
            except Exception:
                pass
        return self._result(COMP_NODES, bad)


class PolyCount(BaseCheck):
    id          = "poly_count"
    label       = "High Poly Count"
    category    = Category.PIPELINE
    severity    = Severity.WARNING
    fixable     = False
    description = (
        f"Meshes exceeding {WARN_FACE_COUNT:,} faces (warning) or "
        f"{ERROR_FACE_COUNT:,} faces (error). Review poly budget."
    )
    profiles    = ["all", "char", "prop", "env"]

    def run(self, nodes, _sl) -> CheckResult:
        names = _batch_names(nodes)
        bad   = []
        for uuid, name in zip(nodes, names):
            if not name:
                continue
            try:
                shapes = cmds.listRelatives(name, shapes=True,
                                            type="mesh", noIntermediate=True) or []
                for sh in shapes:
                    info = cmds.polyEvaluate(sh, face=True)
                    if isinstance(info, int) and info >= WARN_FACE_COUNT:
                        bad.append(uuid)
                        break
            except Exception:
                pass
        return self._result(COMP_NODES, bad)


class IntermediateObjects(BaseCheck):
    id          = "intermediate_objects"
    label       = "Intermediate Objects"
    category    = Category.PIPELINE
    severity    = Severity.WARNING
    fixable     = True
    description = "Hidden intermediate shape nodes left from operations like wrap deformers."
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
                    if cmds.getAttr(f"{sh}.intermediateObject"):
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
                to_delete = [sh for sh in shapes
                             if cmds.getAttr(f"{sh}.intermediateObject")]
                if to_delete:
                    cmds.delete(to_delete)
                    fixed += 1
            except Exception:
                pass
        return fixed


class UnknownNodes(BaseCheck):
    id          = "unknown_nodes"
    label       = "Unknown Nodes"
    category    = Category.PIPELINE
    severity    = Severity.ERROR
    fixable     = True
    description = "Nodes of type 'unknown' — usually from missing plugins. Must be removed."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, _nodes, _sl) -> CheckResult:
        bad = []
        for node in cmds.ls(type="unknown") or []:
            uid = cmds.ls(node, uuid=True)
            if uid:
                bad.append(uid[0])
        return self._result(COMP_NODES, bad)

    def fix(self, result: CheckResult) -> int:
        fixed = 0
        for uuid in result.items:
            name = cmds.ls(uuid) or []
            if name:
                try:
                    cmds.lockNode(name[0], lock=False)
                    cmds.delete(name[0])
                    fixed += 1
                except Exception:
                    pass
        return fixed


class RenderStats(BaseCheck):
    id          = "render_stats"
    label       = "Non-Default Render Stats"
    category    = Category.PIPELINE
    severity    = Severity.INFO
    fixable     = True
    description = "Meshes with non-default render stats (castsShadows, receiveShadows, etc.)."
    profiles    = ["all", "char", "prop", "env"]

    _STATS = {
        "castsShadows":        True,
        "receiveShadows":      True,
        "holdOut":             False,
        "motionBlur":          True,
        "primaryVisibility":   True,
        "smoothShading":       True,
        "visibleInReflections": True,
        "visibleInRefractions": True,
        "doubleSided":         True,
    }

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
                    for attr, default in self._STATS.items():
                        if cmds.attributeQuery(attr, node=sh, exists=True):
                            val = cmds.getAttr(f"{sh}.{attr}")
                            if val != default:
                                bad.append(uuid)
                                break
                    else:
                        continue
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
                    if cmds.nodeType(sh) != "mesh":
                        continue
                    for attr, default in self._STATS.items():
                        if cmds.attributeQuery(attr, node=sh, exists=True):
                            cmds.setAttr(f"{sh}.{attr}", default)
                fixed += 1
            except Exception:
                pass
        return fixed


# Default Maya scene nodes that appear as world assemblies but are not asset roots
_SET_SKIP = frozenset([
    "persp", "top", "front", "side",
    "perspShape", "topShape", "frontShape", "sideShape",
    "groundPlane_transform", "defaultLayer", "defaultObjectSet",
    "initialShadingGroup", "initialParticleSE", "lambert1",
])


class GeometrySetCheck(BaseCheck):
    id          = "geometry_set"
    label       = "Geometry Set Structure"
    category    = Category.PIPELINE
    severity    = Severity.ERROR
    fixable     = True
    description = (
        "Scene must have a set named <assetName>Sets containing a subset "
        "<assetName>GeometrySet. The GeometrySet must include all mesh transforms "
        "whose 'purpose' attribute is 'render'. "
        "Asset name is derived from the single root group in the scene."
    )
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def _asset_name(self) -> str:
        roots = [
            n for n in (cmds.ls(assemblies=True) or [])
            if n.split(":")[-1] not in _SET_SKIP
        ]
        if len(roots) == 1:
            return roots[0].split(":")[-1]
        return ""

    def _render_geo_nodes(self) -> list[str]:
        """Return short names for all render-purpose mesh transforms."""
        nodes = []
        for node in cmds.ls(transforms=True, long=True) or []:
            if not cmds.listRelatives(node, shapes=True, type="mesh", noIntermediate=True):
                continue
            try:
                if (cmds.attributeQuery("purpose", node=node, exists=True) and
                        cmds.getAttr(f"{node}.purpose") == "render"):
                    short = node.rsplit("|", 1)[-1].split(":")[-1]
                    nodes.append(short)
            except Exception:
                pass
        return nodes

    def run(self, _nodes, _sl) -> CheckResult:
        try:
            asset_name = self._asset_name()
            if not asset_name:
                return self._result(COMP_NODES,
                    ["Cannot determine asset name — scene must have exactly one root group"])

            sets_name    = f"{asset_name}Sets"
            geo_set_name = f"{asset_name}GeometrySet"
            issues       = []

            # --- top-level set ---
            sets_exists = cmds.objExists(sets_name) and cmds.nodeType(sets_name) == "objectSet"
            if not sets_exists:
                issues.append(f"Missing set: {sets_name}")

            # --- geometry subset ---
            geo_set_exists = cmds.objExists(geo_set_name) and cmds.nodeType(geo_set_name) == "objectSet"
            if not geo_set_exists:
                issues.append(f"Missing set: {geo_set_name}")
            elif sets_exists:
                top_members = cmds.sets(sets_name, query=True) or []
                # Strip namespaces when comparing set member names
                top_member_shorts = {m.split(":")[-1] for m in top_members}
                if geo_set_name not in top_member_shorts:
                    issues.append(f"{geo_set_name} is not a member of {sets_name}")

            # --- render_GEO membership ---
            if geo_set_exists:
                # Use direct query (no flatten) to avoid shape-node expansion
                set_members = {
                    m.rsplit("|", 1)[-1].split(":")[-1]
                    for m in (cmds.sets(geo_set_name, query=True) or [])
                }
                for short in self._render_geo_nodes():
                    if short not in set_members:
                        issues.append(f"Not in {geo_set_name}: {short}")

            return self._result(COMP_NODES, issues) if issues else self._ok()
        except Exception as e:
            return self._err(str(e))

    def fix(self, _result: CheckResult) -> int:
        asset_name = self._asset_name()
        if not asset_name:
            return 0

        sets_name    = f"{asset_name}Sets"
        geo_set_name = f"{asset_name}GeometrySet"
        fixed        = 0

        if not cmds.objExists(geo_set_name):
            cmds.sets(empty=True, name=geo_set_name)
            fixed += 1

        if not cmds.objExists(sets_name):
            cmds.sets(empty=True, name=sets_name)
            fixed += 1

        top_members = cmds.sets(sets_name, query=True) or []
        if geo_set_name not in top_members:
            cmds.sets(geo_set_name, addElement=sets_name)
            fixed += 1

        flat_members = {
            m.rsplit("|", 1)[-1].split(":", 1)[-1]
            for m in (cmds.sets(geo_set_name, query=True, flatten=True) or [])
        }
        for node in self._render_geo_nodes():
            short = node.rsplit("|", 1)[-1].split(":", 1)[-1]
            if short not in flat_members:
                cmds.sets(node, addElement=geo_set_name)
                fixed += 1

        return fixed


ALL_CHECKS = [
    TopGroupStructure(),
    NamingConvention(),
    GeometrySetCheck(),
    PolyCount(),
    IntermediateObjects(),
    UnknownNodes(),
    RenderStats(),
]
