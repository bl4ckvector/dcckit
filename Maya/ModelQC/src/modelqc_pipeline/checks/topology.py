"""
topology.py — Mesh topology checks using the OpenMaya API for performance.
"""

from __future__ import annotations
from collections import defaultdict

import maya.cmds as cmds
import maya.api.OpenMaya as om

from .base import (BaseCheck, CheckResult, Category, Severity,
                   COMP_NODES, COMP_POLYGON, COMP_EDGE, COMP_VERTEX)


class Triangles(BaseCheck):
    id          = "triangles"
    label       = "Triangles"
    category    = Category.TOPOLOGY
    severity    = Severity.WARNING
    fixable     = False
    description = "Triangle faces (3 edges). Acceptable in hard-surface, avoid in deforming geo."
    profiles    = ["all", "char", "prop", "env"]

    def run(self, _nodes, sl_mesh) -> CheckResult:
        result = defaultdict(list)
        selIt  = om.MItSelectionList(sl_mesh)
        while not selIt.isDone():
            faceIt = om.MItMeshPolygon(selIt.getDagPath())
            uuid   = om.MFnDependencyNode(selIt.getDagPath().node()).uuid().asString()
            while not faceIt.isDone():
                if len(faceIt.getEdges()) == 3:
                    result[uuid].append(faceIt.index())
                faceIt.next()
            selIt.next()
        return self._result(COMP_POLYGON, result)


class Ngons(BaseCheck):
    id          = "ngons"
    label       = "N-Gons"
    category    = Category.TOPOLOGY
    severity    = Severity.ERROR
    fixable     = False
    description = "Faces with more than 4 edges. Must be quaded for subdivision and deformation."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, _nodes, sl_mesh) -> CheckResult:
        result = defaultdict(list)
        selIt  = om.MItSelectionList(sl_mesh)
        while not selIt.isDone():
            faceIt = om.MItMeshPolygon(selIt.getDagPath())
            uuid   = om.MFnDependencyNode(selIt.getDagPath().node()).uuid().asString()
            while not faceIt.isDone():
                if len(faceIt.getEdges()) > 4:
                    result[uuid].append(faceIt.index())
                faceIt.next()
            selIt.next()
        return self._result(COMP_POLYGON, result)


class OpenEdges(BaseCheck):
    id          = "open_edges"
    label       = "Open Edges"
    category    = Category.TOPOLOGY
    severity    = Severity.ERROR
    fixable     = False
    description = "Boundary edges (border edges) not connected to 2 faces — indicates open mesh."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, _nodes, sl_mesh) -> CheckResult:
        result = defaultdict(list)
        selIt  = om.MItSelectionList(sl_mesh)
        while not selIt.isDone():
            edgeIt = om.MItMeshEdge(selIt.getDagPath())
            uuid   = om.MFnDependencyNode(selIt.getDagPath().node()).uuid().asString()
            while not edgeIt.isDone():
                if edgeIt.numConnectedFaces() < 2:
                    result[uuid].append(edgeIt.index())
                edgeIt.next()
            selIt.next()
        return self._result(COMP_EDGE, result)


class NonManifoldEdges(BaseCheck):
    id          = "non_manifold_edges"
    label       = "Non-Manifold Edges"
    category    = Category.TOPOLOGY
    severity    = Severity.ERROR
    fixable     = False
    description = "Edges shared by more than 2 faces — breaks boolean ops, UV unfold, and simulation."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, _nodes, sl_mesh) -> CheckResult:
        result = defaultdict(list)
        selIt  = om.MItSelectionList(sl_mesh)
        while not selIt.isDone():
            edgeIt = om.MItMeshEdge(selIt.getDagPath())
            uuid   = om.MFnDependencyNode(selIt.getDagPath().node()).uuid().asString()
            while not edgeIt.isDone():
                if edgeIt.numConnectedFaces() > 2:
                    result[uuid].append(edgeIt.index())
                edgeIt.next()
            selIt.next()
        return self._result(COMP_EDGE, result)


class NonManifoldVerts(BaseCheck):
    id          = "non_manifold_verts"
    label       = "Non-Manifold Vertices"
    category    = Category.TOPOLOGY
    severity    = Severity.ERROR
    fixable     = False
    description = "Vertices connecting two separate surface fans — topology ambiguity."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, _nodes, sl_mesh) -> CheckResult:
        result = defaultdict(list)
        selIt  = om.MItSelectionList(sl_mesh)
        while not selIt.isDone():
            dag  = selIt.getDagPath()
            uuid = om.MFnDependencyNode(dag.node()).uuid().asString()
            nm   = cmds.polyInfo(dag.fullPathName(), nonManifoldVertices=True) or []
            for entry in nm:
                # "NONMANIFOLD VERTEX      42:" -> index 42
                try:
                    idx = int(entry.split()[-1].rstrip(":"))
                    result[uuid].append(idx)
                except (ValueError, IndexError):
                    pass
            selIt.next()
        return self._result(COMP_VERTEX, result)


class LaminaFaces(BaseCheck):
    id          = "lamina_faces"
    label       = "Lamina Faces"
    category    = Category.TOPOLOGY
    severity    = Severity.ERROR
    fixable     = True
    description = "Faces completely overlapping another face (stacked geometry)."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, _nodes, sl_mesh) -> CheckResult:
        result = defaultdict(list)
        selIt  = om.MItSelectionList(sl_mesh)
        while not selIt.isDone():
            faceIt = om.MItMeshPolygon(selIt.getDagPath())
            uuid   = om.MFnDependencyNode(selIt.getDagPath().node()).uuid().asString()
            while not faceIt.isDone():
                if faceIt.isLamina():
                    result[uuid].append(faceIt.index())
                faceIt.next()
            selIt.next()
        return self._result(COMP_POLYGON, result)

    def fix(self, result: CheckResult) -> int:
        fixed = 0
        for uuid, indices in result.items.items():
            name = cmds.ls(uuid) or []
            if not name:
                continue
            faces = [f"{name[0]}.f[{i}]" for i in indices]
            try:
                cmds.delete(faces)
                fixed += len(indices)
            except Exception:
                pass
        return fixed


class ZeroAreaFaces(BaseCheck):
    id          = "zero_area_faces"
    label       = "Zero-Area Faces"
    category    = Category.TOPOLOGY
    severity    = Severity.ERROR
    fixable     = False
    description = "Faces with zero surface area — degenerate geometry."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, _nodes, sl_mesh) -> CheckResult:
        result = defaultdict(list)
        selIt  = om.MItSelectionList(sl_mesh)
        while not selIt.isDone():
            faceIt = om.MItMeshPolygon(selIt.getDagPath())
            uuid   = om.MFnDependencyNode(selIt.getDagPath().node()).uuid().asString()
            while not faceIt.isDone():
                if faceIt.getArea() <= 1e-8:
                    result[uuid].append(faceIt.index())
                faceIt.next()
            selIt.next()
        return self._result(COMP_POLYGON, result)


class ZeroLengthEdges(BaseCheck):
    id          = "zero_length_edges"
    label       = "Zero-Length Edges"
    category    = Category.TOPOLOGY
    severity    = Severity.ERROR
    fixable     = False
    description = "Edges with zero length — collapsed geometry."
    profiles    = ["all", "char", "prop", "env", "delivery"]

    def run(self, _nodes, sl_mesh) -> CheckResult:
        result = defaultdict(list)
        selIt  = om.MItSelectionList(sl_mesh)
        while not selIt.isDone():
            edgeIt = om.MItMeshEdge(selIt.getDagPath())
            uuid   = om.MFnDependencyNode(selIt.getDagPath().node()).uuid().asString()
            while not edgeIt.isDone():
                if edgeIt.length() <= 1e-8:
                    result[uuid].append(edgeIt.index())
                edgeIt.next()
            selIt.next()
        return self._result(COMP_EDGE, result)


class Poles(BaseCheck):
    id          = "poles"
    label       = "Poles (High Valence)"
    category    = Category.TOPOLOGY
    severity    = Severity.WARNING
    fixable     = False
    description = "Vertices connected to more than 5 edges — causes shading artifacts when subdivided."
    profiles    = ["all", "char"]

    def run(self, _nodes, sl_mesh) -> CheckResult:
        result = defaultdict(list)
        selIt  = om.MItSelectionList(sl_mesh)
        while not selIt.isDone():
            vertIt = om.MItMeshVertex(selIt.getDagPath())
            uuid   = om.MFnDependencyNode(selIt.getDagPath().node()).uuid().asString()
            while not vertIt.isDone():
                if vertIt.numConnectedEdges() > 5:
                    result[uuid].append(vertIt.index())
                vertIt.next()
            selIt.next()
        return self._result(COMP_VERTEX, result)


class HardEdges(BaseCheck):
    id          = "hard_edges"
    label       = "Hard Edges"
    category    = Category.TOPOLOGY
    severity    = Severity.INFO
    fixable     = True
    description = "Non-boundary edges with hard normals. Expected on hard-surface; flag for organic geo."
    profiles    = ["all", "char"]

    def run(self, _nodes, sl_mesh) -> CheckResult:
        result = defaultdict(list)
        selIt  = om.MItSelectionList(sl_mesh)
        while not selIt.isDone():
            edgeIt = om.MItMeshEdge(selIt.getDagPath())
            uuid   = om.MFnDependencyNode(selIt.getDagPath().node()).uuid().asString()
            while not edgeIt.isDone():
                if not edgeIt.isSmooth and not edgeIt.onBoundary():
                    result[uuid].append(edgeIt.index())
                edgeIt.next()
            selIt.next()
        return self._result(COMP_EDGE, result)

    def fix(self, result: CheckResult) -> int:
        fixed = 0
        for uuid, indices in result.items.items():
            name = cmds.ls(uuid) or []
            if not name:
                continue
            edges = [f"{name[0]}.e[{i}]" for i in indices]
            try:
                cmds.polySoftEdge(edges, angle=180, constructionHistory=False)
                fixed += len(indices)
            except Exception:
                pass
        return fixed


class StarlikeFaces(BaseCheck):
    id          = "starlike_faces"
    label       = "Non-Starlike Faces"
    category    = Category.TOPOLOGY
    severity    = Severity.WARNING
    fixable     = False
    description = "Concave faces whose center-of-mass falls outside the polygon."
    profiles    = ["all", "char", "prop"]

    def run(self, _nodes, sl_mesh) -> CheckResult:
        result = defaultdict(list)
        selIt  = om.MItSelectionList(sl_mesh)
        while not selIt.isDone():
            polyIt = om.MItMeshPolygon(selIt.getDagPath())
            uuid   = om.MFnDependencyNode(selIt.getDagPath().node()).uuid().asString()
            while not polyIt.isDone():
                if not polyIt.isStarlike():
                    result[uuid].append(polyIt.index())
                polyIt.next()
            selIt.next()
        return self._result(COMP_POLYGON, result)


ALL_CHECKS = [
    Triangles(),
    Ngons(),
    OpenEdges(),
    NonManifoldEdges(),
    NonManifoldVerts(),
    LaminaFaces(),
    ZeroAreaFaces(),
    ZeroLengthEdges(),
    Poles(),
    HardEdges(),
    StarlikeFaces(),
]
