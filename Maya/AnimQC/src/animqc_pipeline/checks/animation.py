"""
animation.py — Animation sanity checks against a USD geometry cache.

These checks operate on the opened USD stage and detect common animation
problems: frozen characters, underground geometry, NaN transforms, and
velocity spikes (pops/snaps).
"""

from __future__ import annotations
import math

from .base import BaseCheck, CheckResult, Category, Severity, RunContext

# Threshold for velocity spike detection (units per frame).
# Default 500 units covers most human-scale characters in cm.
_VELOCITY_THRESHOLD = 500.0


class StaticMeshes(BaseCheck):
    id          = "static_meshes"
    label       = "No Frozen (Static) Characters"
    category    = Category.ANIMATION
    severity    = Severity.WARNING
    fixable     = False
    description = (
        "Top-level Xform prims should have animated xformOps. "
        "A completely static character likely means the cache was exported "
        "without baking animation, or the wrong node was exported."
    )
    profiles    = ["shot", "cache"]

    def run(self, ctx: RunContext) -> CheckResult:
        if ctx.stage is None:
            return self._err("No stage available.")
        try:
            from pxr import UsdGeom
            issues = []
            # Check only immediate children of the pseudo-root (top-level prims)
            for prim in ctx.stage.GetPseudoRoot().GetChildren():
                if not prim.IsA(UsdGeom.Xform):
                    continue
                xform = UsdGeom.Xform(prim)
                has_animation = False
                for op in xform.GetOrderedXformOps():
                    samples = op.GetAttr().GetTimeSamples()
                    if len(samples) > 1:
                        has_animation = True
                        break
                if not has_animation:
                    issues.append(
                        f"{prim.GetPath()}: no xformOp time samples found "
                        f"(character appears static)"
                    )
            return self._result(issues) if issues else self._ok()
        except Exception as e:
            return self._err(str(e))


class BoundingBoxSanity(BaseCheck):
    id          = "bounding_box_sanity"
    label       = "Bounding Box Sanity"
    category    = Category.ANIMATION
    severity    = Severity.WARNING
    fixable     = False
    description = (
        "Character world-space bounding box at the shot start frame must not be "
        "at the scene origin (within 1 unit) and must not be entirely underground "
        "(max Y <= 0). Both conditions indicate a failed cache or wrong asset."
    )
    profiles    = ["shot", "cache"]

    def run(self, ctx: RunContext) -> CheckResult:
        if ctx.stage is None:
            return self._err("No stage available.")
        try:
            from pxr import UsdGeom, Gf
            cache = UsdGeom.BBoxCache(
                ctx.shot_start,
                [UsdGeom.Tokens.default_, UsdGeom.Tokens.render],
                useExtentsHint=True,
            )
            issues = []
            for prim in ctx.stage.GetPseudoRoot().GetChildren():
                bbox  = cache.ComputeWorldBound(prim)
                rng   = bbox.GetRange()
                if rng.IsEmpty():
                    issues.append(f"{prim.GetPath()}: empty bounding box at frame {ctx.shot_start}")
                    continue
                ctr = rng.GetMidpoint()
                # At-origin check (all axes within 1 unit)
                if abs(ctr[0]) < 1 and abs(ctr[1]) < 1 and abs(ctr[2]) < 1:
                    issues.append(
                        f"{prim.GetPath()}: centred at origin "
                        f"({ctr[0]:.2f}, {ctr[1]:.2f}, {ctr[2]:.2f}) — "
                        "possible export failure"
                    )
                # Underground check (entire bbox below Y=0)
                if rng.GetMax()[1] <= 0:
                    issues.append(
                        f"{prim.GetPath()}: entirely underground "
                        f"(max Y = {rng.GetMax()[1]:.2f})"
                    )
            return self._result(issues) if issues else self._ok()
        except Exception as e:
            return self._err(str(e))


class NoNaNTransforms(BaseCheck):
    id          = "no_nan_transforms"
    label       = "No NaN / Inf Transform Values"
    category    = Category.ANIMATION
    severity    = Severity.ERROR
    fixable     = False
    description = (
        "xformOp translate and rotate values must not contain NaN or Infinity "
        "at any time sample. These cause render failures and simulation explosions."
    )
    profiles    = ["shot", "cache"]

    def run(self, ctx: RunContext) -> CheckResult:
        if ctx.stage is None:
            return self._err("No stage available.")
        try:
            from pxr import UsdGeom
            issues = []
            for prim in ctx.stage.Traverse():
                if not prim.IsA(UsdGeom.Xformable):
                    continue
                xformable = UsdGeom.Xformable(prim)
                for op in xformable.GetOrderedXformOps():
                    op_type = op.GetOpType()
                    # Only check translate and rotate ops
                    if op_type not in (
                        UsdGeom.XformOp.TypeTranslate,
                        UsdGeom.XformOp.TypeRotateXYZ,
                        UsdGeom.XformOp.TypeRotateX,
                        UsdGeom.XformOp.TypeRotateY,
                        UsdGeom.XformOp.TypeRotateZ,
                    ):
                        continue
                    attr = op.GetAttr()
                    for t in attr.GetTimeSamples():
                        val = attr.Get(t)
                        if val is None:
                            continue
                        # val may be a scalar or a GfVec3
                        try:
                            components = list(val)
                        except TypeError:
                            components = [val]
                        for v in components:
                            if math.isnan(float(v)) or math.isinf(float(v)):
                                issues.append(
                                    f"{prim.GetPath()}.{op.GetOpName()} "
                                    f"at frame {t}: {val}"
                                )
                                break  # one report per attr+frame is enough
                        if issues and issues[-1].startswith(str(prim.GetPath())):
                            break  # move on to next op
            return self._result(issues) if issues else self._ok()
        except Exception as e:
            return self._err(str(e))


class VelocitySpike(BaseCheck):
    id          = "velocity_spike"
    label       = "Velocity Spike Detection"
    category    = Category.ANIMATION
    severity    = Severity.WARNING
    fixable     = False
    description = (
        f"Root translate delta between consecutive frames must not exceed "
        f"{_VELOCITY_THRESHOLD} units. Larger jumps indicate pops or snaps "
        "from constraint baking errors or missing frames."
    )
    profiles    = ["shot", "cache"]

    def run(self, ctx: RunContext) -> CheckResult:
        if ctx.stage is None:
            return self._err("No stage available.")
        try:
            from pxr import UsdGeom, Gf
            issues = []
            for prim in ctx.stage.GetPseudoRoot().GetChildren():
                if not prim.IsA(UsdGeom.Xformable):
                    continue
                xformable = UsdGeom.Xformable(prim)
                for op in xformable.GetOrderedXformOps():
                    if op.GetOpType() != UsdGeom.XformOp.TypeTranslate:
                        continue
                    attr    = op.GetAttr()
                    samples = sorted(attr.GetTimeSamples())
                    if len(samples) < 2:
                        continue
                    prev_val = attr.Get(samples[0])
                    for t in samples[1:]:
                        curr_val = attr.Get(t)
                        if prev_val is None or curr_val is None:
                            prev_val = curr_val
                            continue
                        delta = Gf.Vec3d(curr_val) - Gf.Vec3d(prev_val)
                        dist  = delta.GetLength()
                        if dist > _VELOCITY_THRESHOLD:
                            issues.append(
                                f"{prim.GetPath()}: {dist:.1f} unit jump "
                                f"between frame {t-1:.0f} and {t:.0f}"
                            )
                        prev_val = curr_val
                    break  # only check first translate op per prim
            return self._result(issues) if issues else self._ok()
        except Exception as e:
            return self._err(str(e))


class FrameRangeTrimmed(BaseCheck):
    id          = "frame_range_trimmed"
    label       = "Frame Range Matches Shot"
    category    = Category.ANIMATION
    severity    = Severity.INFO
    fixable     = False
    description = (
        "Cache startTimeCode and endTimeCode should match the shot start/end "
        "exactly. Extra handles or short caches are flagged as advisory."
    )
    profiles    = ["shot", "cache"]

    def run(self, ctx: RunContext) -> CheckResult:
        if ctx.stage is None:
            return self._err("No stage available.")
        try:
            start_tc = ctx.stage.GetStartTimeCode()
            end_tc   = ctx.stage.GetEndTimeCode()
            issues   = []
            if int(start_tc) != ctx.shot_start:
                issues.append(
                    f"Cache startTimeCode={start_tc:.0f}, shot start={ctx.shot_start}"
                )
            if int(end_tc) != ctx.shot_end:
                issues.append(
                    f"Cache endTimeCode={end_tc:.0f}, shot end={ctx.shot_end}"
                )
            return self._result(issues) if issues else self._ok()
        except Exception as e:
            return self._err(str(e))


ALL_CHECKS = [
    StaticMeshes(),
    BoundingBoxSanity(),
    NoNaNTransforms(),
    VelocitySpike(),
    FrameRangeTrimmed(),
]
