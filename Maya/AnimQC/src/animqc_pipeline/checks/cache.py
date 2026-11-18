"""
cache.py — USD cache integrity and coverage checks.

All checks here operate on the USD stage opened from the user-supplied cache
path. They do NOT require Maya to be running.
"""

from __future__ import annotations
import os
import math

from .base import BaseCheck, CheckResult, Category, Severity, RunContext


class CacheFileExists(BaseCheck):
    id          = "cache_file_exists"
    label       = "Cache File Exists"
    category    = Category.CACHE
    severity    = Severity.ERROR
    fixable     = False
    description = "The USD cache file must exist on disk before any other checks can run."
    profiles    = ["shot", "cache"]

    def run(self, ctx: RunContext) -> CheckResult:
        if not ctx.cache_path:
            return self._err("No cache path specified.")
        if os.path.isfile(ctx.cache_path):
            return self._ok()
        return self._result([ctx.cache_path])


class CacheOpens(BaseCheck):
    id          = "cache_opens"
    label       = "Cache Opens Without Error"
    category    = Category.CACHE
    severity    = Severity.ERROR
    fixable     = False
    description = "The USD stage must open cleanly with no critical errors."
    profiles    = ["shot", "cache"]

    def run(self, ctx: RunContext) -> CheckResult:
        if ctx.stage is None:
            return self._err("Stage could not be opened. Check that the file is a valid USD.")
        return self._ok()


class CacheHasGeometry(BaseCheck):
    id          = "cache_has_geometry"
    label       = "Cache Contains Geometry"
    category    = Category.CACHE
    severity    = Severity.ERROR
    fixable     = False
    description = "The USD stage must contain at least one UsdGeom.Mesh prim."
    profiles    = ["shot", "cache"]

    def run(self, ctx: RunContext) -> CheckResult:
        if ctx.stage is None:
            return self._err("No stage available.")
        try:
            from pxr import UsdGeom
            meshes = [p for p in ctx.stage.Traverse()
                      if p.IsA(UsdGeom.Mesh)]
            if meshes:
                return self._ok()
            return self._result(["No UsdGeom.Mesh prims found in stage."])
        except Exception as e:
            return self._err(str(e))


class FrameRangeCoverage(BaseCheck):
    id          = "frame_range_coverage"
    label       = "Frame Range Coverage"
    category    = Category.CACHE
    severity    = Severity.ERROR
    fixable     = False
    description = (
        "The cache's startTimeCode/endTimeCode must cover the full shot frame range. "
        "A cache shorter than the shot will cause missing frames at render time."
    )
    profiles    = ["shot", "cache"]

    def run(self, ctx: RunContext) -> CheckResult:
        if ctx.stage is None:
            return self._err("No stage available.")
        try:
            start_tc = ctx.stage.GetStartTimeCode()
            end_tc   = ctx.stage.GetEndTimeCode()
            issues = []
            if start_tc > ctx.shot_start:
                issues.append(
                    f"Cache starts at frame {start_tc}, shot requires {ctx.shot_start}.")
            if end_tc < ctx.shot_end:
                issues.append(
                    f"Cache ends at frame {end_tc}, shot requires {ctx.shot_end}.")
            return self._result(issues) if issues else self._ok()
        except Exception as e:
            return self._err(str(e))


class NoMissingFrames(BaseCheck):
    id          = "no_missing_frames"
    label       = "No Missing Frames"
    category    = Category.CACHE
    severity    = Severity.WARNING
    fixable     = False
    description = (
        "Checks for gaps in time samples on the first animated Xform prim. "
        "Gaps produce frozen or popping frames at render time."
    )
    profiles    = ["shot", "cache"]

    def run(self, ctx: RunContext) -> CheckResult:
        if ctx.stage is None:
            return self._err("No stage available.")
        try:
            from pxr import UsdGeom, Gf
            # Find first animated Xform
            animated_prim = None
            for prim in ctx.stage.Traverse():
                if not prim.IsA(UsdGeom.Xform):
                    continue
                xform = UsdGeom.Xform(prim)
                ops = xform.GetOrderedXformOps()
                for op in ops:
                    attr = op.GetAttr()
                    samples = attr.GetTimeSamples()
                    if len(samples) > 1:
                        animated_prim = (prim, attr, samples)
                        break
                if animated_prim:
                    break

            if not animated_prim:
                return self._ok()  # no animation to check

            _prim, _attr, samples = animated_prim
            sorted_samples = sorted(samples)
            gaps = []
            for i in range(1, len(sorted_samples)):
                delta = sorted_samples[i] - sorted_samples[i - 1]
                if delta > 1.5:  # allow for sub-frame samples, flag >1.5 gap
                    gaps.append(
                        f"Gap between frame {sorted_samples[i-1]:.1f} "
                        f"and {sorted_samples[i]:.1f} on {_prim.GetPath()}"
                    )
            return self._result(gaps) if gaps else self._ok()
        except Exception as e:
            return self._err(str(e))


class TopologyConsistency(BaseCheck):
    id          = "topology_consistency"
    label       = "Topology Consistency"
    category    = Category.CACHE
    severity    = Severity.ERROR
    fixable     = False
    description = (
        "Mesh point count must be identical at the first and last frame. "
        "Topology changes mid-cache break deformers and render subdivision."
    )
    profiles    = ["shot", "cache"]

    def run(self, ctx: RunContext) -> CheckResult:
        if ctx.stage is None:
            return self._err("No stage available.")
        try:
            from pxr import UsdGeom
            issues = []
            for prim in ctx.stage.Traverse():
                if not prim.IsA(UsdGeom.Mesh):
                    continue
                mesh = UsdGeom.Mesh(prim)
                pts_attr = mesh.GetPointsAttr()
                samples = pts_attr.GetTimeSamples()
                if len(samples) < 2:
                    continue
                start_pts = pts_attr.Get(samples[0])
                end_pts   = pts_attr.Get(samples[-1])
                if start_pts is None or end_pts is None:
                    continue
                if len(start_pts) != len(end_pts):
                    issues.append(
                        f"{prim.GetPath()}: "
                        f"{len(start_pts)} pts at frame {samples[0]:.0f}, "
                        f"{len(end_pts)} pts at frame {samples[-1]:.0f}"
                    )
            return self._result(issues) if issues else self._ok()
        except Exception as e:
            return self._err(str(e))


ALL_CHECKS = [
    CacheFileExists(),
    CacheOpens(),
    CacheHasGeometry(),
    FrameRangeCoverage(),
    NoMissingFrames(),
    TopologyConsistency(),
]
