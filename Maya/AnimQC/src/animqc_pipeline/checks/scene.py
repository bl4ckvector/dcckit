"""
scene.py — Maya scene pre-export checks.

These checks run against the live Maya scene before the USD cache is exported.
They validate that Maya is set up correctly for a clean animation export.
"""

from __future__ import annotations

from .base import BaseCheck, CheckResult, Category, Severity, RunContext

# Expected pipeline FPS.  Adjust here if your pipeline uses a different rate.
_EXPECTED_FPS = 24.0

# Maya FPS string → float mapping for cmds.currentUnit(q=True, time=True)
_MAYA_FPS_MAP = {
    "game":   15.0,
    "film":   24.0,
    "pal":    25.0,
    "ntsc":   30.0,
    "show":   48.0,
    "palf":   50.0,
    "ntscf":  60.0,
    "2fps":    2.0,
    "3fps":    3.0,
    "4fps":    4.0,
    "5fps":    5.0,
    "6fps":    6.0,
    "8fps":    8.0,
    "10fps":  10.0,
    "12fps":  12.0,
    "16fps":  16.0,
    "20fps":  20.0,
    "40fps":  40.0,
    "75fps":  75.0,
    "80fps":  80.0,
    "100fps": 100.0,
    "120fps": 120.0,
    "125fps": 125.0,
    "150fps": 150.0,
    "200fps": 200.0,
    "240fps": 240.0,
    "250fps": 250.0,
    "300fps": 300.0,
    "375fps": 375.0,
    "400fps": 400.0,
    "500fps": 500.0,
    "600fps": 600.0,
    "750fps": 750.0,
    "1200fps":1200.0,
    "1500fps":1500.0,
    "2000fps":2000.0,
    "3000fps":3000.0,
    "6000fps":6000.0,
    "23.976fps": 23.976,
    "29.97fps":  29.97,
    "29.97df":   29.97,
    "47.952fps": 47.952,
    "59.94fps":  59.94,
    "44100fps":  44100.0,
    "48000fps":  48000.0,
}


class PlaybackRangeSet(BaseCheck):
    id          = "playback_range_set"
    label       = "Playback Range Matches Shot"
    category    = Category.SCENE
    severity    = Severity.ERROR
    fixable     = False
    description = (
        "Maya's playback range (min/max) must match the shot start/end frames "
        "entered in AnimQC. A mismatch means the wrong frame range will be exported."
    )
    profiles    = ["shot", "pre_export"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            import maya.cmds as cmds
            maya_min = int(cmds.playbackOptions(q=True, min=True))
            maya_max = int(cmds.playbackOptions(q=True, max=True))
            issues = []
            if maya_min != ctx.shot_start:
                issues.append(
                    f"Maya playback start = {maya_min}, expected {ctx.shot_start}"
                )
            if maya_max != ctx.shot_end:
                issues.append(
                    f"Maya playback end = {maya_max}, expected {ctx.shot_end}"
                )
            return self._result(issues) if issues else self._ok()
        except Exception as e:
            return self._err(str(e))


class NoAnimLayers(BaseCheck):
    id          = "no_anim_layers"
    label       = "No Extra Animation Layers"
    category    = Category.SCENE
    severity    = Severity.WARNING
    fixable     = True
    description = (
        "Only the BaseAnimation layer should be present. Extra animation layers "
        "can cause unexpected blending in the exported cache if not baked first."
    )
    profiles    = ["shot", "pre_export"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            import maya.cmds as cmds
            layers = cmds.ls(type="animLayer") or []
            extra = [l for l in layers if l != "BaseAnimation"]
            return self._result(extra) if extra else self._ok()
        except Exception as e:
            return self._err(str(e))

    def fix(self, result: CheckResult) -> int:
        import maya.cmds as cmds
        removed = 0
        for layer_name in result.items:
            try:
                cmds.delete(layer_name)
                removed += 1
            except Exception:
                pass
        return removed


class FPSMatch(BaseCheck):
    id          = "fps_match"
    label       = "Scene FPS Matches Pipeline"
    category    = Category.SCENE
    severity    = Severity.ERROR
    fixable     = False
    description = (
        f"Maya's time unit must be set to {_EXPECTED_FPS:.0f} fps (film). "
        "A wrong FPS causes time-shifted caches that play at the wrong speed."
    )
    profiles    = ["shot", "pre_export"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            import maya.cmds as cmds
            unit_str = cmds.currentUnit(q=True, time=True)
            fps = _MAYA_FPS_MAP.get(unit_str, 0.0)
            if abs(fps - _EXPECTED_FPS) < 0.01:
                return self._ok()
            return self._result([
                f"Maya FPS = {fps} ({unit_str!r}), pipeline requires {_EXPECTED_FPS:.0f} fps"
            ])
        except Exception as e:
            return self._err(str(e))


class NoUnresolvedReferences(BaseCheck):
    id          = "no_unresolved_references"
    label       = "No Unresolved Maya References"
    category    = Category.SCENE
    severity    = Severity.ERROR
    fixable     = False
    description = (
        "All Maya file references must be resolved (loaded). Unresolved references "
        "produce incomplete geometry in the USD export."
    )
    profiles    = ["shot", "pre_export"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            import maya.cmds as cmds
            refs = cmds.ls(references=True) or []
            unresolved = []
            for ref in refs:
                try:
                    if not cmds.referenceQuery(ref, isLoaded=True):
                        unresolved.append(ref)
                except Exception:
                    # referenceQuery can raise for non-reference nodes
                    pass
            return self._result(unresolved) if unresolved else self._ok()
        except Exception as e:
            return self._err(str(e))


class CurrentUnitsCM(BaseCheck):
    id          = "current_units_cm"
    label       = "Scene Units Are Centimetres"
    category    = Category.SCENE
    severity    = Severity.WARNING
    fixable     = False
    description = (
        "Maya linear units should be centimetres to match USD's default metersPerUnit "
        "convention. Wrong units cause scale mismatches when the cache is assembled "
        "into the shot stage."
    )
    profiles    = ["shot", "pre_export"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            import maya.cmds as cmds
            unit = cmds.currentUnit(q=True, linear=True)
            if unit == "cm":
                return self._ok()
            return self._result([
                f"Maya linear unit = '{unit}', expected 'cm' (centimetres)"
            ])
        except Exception as e:
            return self._err(str(e))


ALL_CHECKS = [
    PlaybackRangeSet(),
    NoAnimLayers(),
    FPSMatch(),
    NoUnresolvedReferences(),
    CurrentUnitsCM(),
]
