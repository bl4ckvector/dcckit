"""
scene.py — Scene-level settings checks for LayoutQC.

Validates FPS, linear units, up axis, playback/render frame range,
and render settings relevant to a layout shot hand-off.
"""

from __future__ import annotations

import maya.cmds as cmds

from .base import BaseCheck, CheckResult, Category, Severity, RunContext


# ---------------------------------------------------------------------------
# Expected defaults (can be extended to read from project config later)
# ---------------------------------------------------------------------------

_EXPECTED_FPS   = "film"         # 24 fps — cmds.currentUnit(time=True) token
_EXPECTED_UNIT  = "cm"
_EXPECTED_UP    = "y"


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

class SceneFPSCheck(BaseCheck):
    id          = "scene_fps"
    label       = "Frame Rate (24 fps)"
    category    = Category.SCENE
    severity    = Severity.ERROR
    fixable     = True
    description = (
        "Scene should be set to 24 fps (film). Incorrect frame rate will "
        "cause timing mismatches when shots are assembled in editorial."
    )
    profiles    = ["shot", "delivery", "previs", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            current = cmds.currentUnit(query=True, time=True)
            if current != _EXPECTED_FPS:
                return self._result([f"Current: {current}  (expected: {_EXPECTED_FPS} / 24fps)"])
            return self._ok()
        except Exception as e:
            return self._err(str(e))

    def fix(self, result: CheckResult) -> int:
        cmds.currentUnit(time=_EXPECTED_FPS)
        return 1


class SceneUnitsCheck(BaseCheck):
    id          = "scene_units"
    label       = "Linear Units (cm)"
    category    = Category.SCENE
    severity    = Severity.ERROR
    fixable     = True
    description = (
        "Scene linear units must be centimetres (cm) to match the pipeline "
        "scale convention. Incorrect units cause asset scale mismatches."
    )
    profiles    = ["shot", "delivery", "previs", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            current = cmds.currentUnit(query=True, linear=True)
            if current != _EXPECTED_UNIT:
                return self._result([f"Current: {current}  (expected: cm)"])
            return self._ok()
        except Exception as e:
            return self._err(str(e))

    def fix(self, result: CheckResult) -> int:
        cmds.currentUnit(linear=_EXPECTED_UNIT)
        return 1


class SceneUpAxisCheck(BaseCheck):
    id          = "scene_up_axis"
    label       = "Up Axis (Y)"
    category    = Category.SCENE
    severity    = Severity.ERROR
    fixable     = True
    description = "Scene up axis must be Y. Z-up scenes will not align with other pipeline assets."
    profiles    = ["shot", "delivery", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            current = cmds.upAxis(query=True, axis=True)
            if current.lower() != _EXPECTED_UP:
                return self._result([f"Current: {current}  (expected: y)"])
            return self._ok()
        except Exception as e:
            return self._err(str(e))

    def fix(self, result: CheckResult) -> int:
        cmds.upAxis(axis="y", rotateView=False)
        return 1


class SceneFrameRangeCheck(BaseCheck):
    id          = "scene_frame_range"
    label       = "Playback Frame Range"
    category    = Category.SCENE
    severity    = Severity.WARNING
    fixable     = True
    description = (
        "Maya's playback range (Min/Max) should match the shot's expected "
        "start and end frames entered in the Shot Range fields."
    )
    profiles    = ["shot", "delivery", "previs", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            p_min = int(cmds.playbackOptions(query=True, min=True))
            p_max = int(cmds.playbackOptions(query=True, max=True))
            issues = []
            if p_min != ctx.shot_start:
                issues.append(f"Start: {p_min}  (expected: {ctx.shot_start})")
            if p_max != ctx.shot_end:
                issues.append(f"End: {p_max}  (expected: {ctx.shot_end})")
            return self._result(issues) if issues else self._ok()
        except Exception as e:
            return self._err(str(e))

    def fix(self, result: CheckResult) -> int:
        # Re-read ctx values from Maya playback to infer what we should set.
        # We use the shot range stored in result description — safer to just
        # parse from items strings.
        fixed = 0
        for item in result.items:
            if item.startswith("Start:"):
                expected = int(item.split("expected:")[1].strip().rstrip(")"))
                cmds.playbackOptions(min=expected, animationStartTime=expected)
                fixed += 1
            elif item.startswith("End:"):
                expected = int(item.split("expected:")[1].strip().rstrip(")"))
                cmds.playbackOptions(max=expected, animationEndTime=expected)
                fixed += 1
        return fixed


class SceneRenderFrameRangeCheck(BaseCheck):
    id          = "scene_render_range"
    label       = "Render Frame Range"
    category    = Category.SCENE
    severity    = Severity.WARNING
    fixable     = True
    description = (
        "The render globals start/end frame should match the shot frame range. "
        "Mismatched render range means incomplete or wasted renders."
    )
    profiles    = ["shot", "delivery", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            r_start = int(cmds.getAttr("defaultRenderGlobals.startFrame"))
            r_end   = int(cmds.getAttr("defaultRenderGlobals.endFrame"))
            issues  = []
            if r_start != ctx.shot_start:
                issues.append(f"Render Start: {r_start}  (expected: {ctx.shot_start})")
            if r_end != ctx.shot_end:
                issues.append(f"Render End: {r_end}  (expected: {ctx.shot_end})")
            return self._result(issues) if issues else self._ok()
        except Exception as e:
            return self._err(str(e))

    def fix(self, result: CheckResult) -> int:
        fixed = 0
        for item in result.items:
            if "Render Start:" in item:
                expected = int(item.split("expected:")[1].strip().rstrip(")"))
                cmds.setAttr("defaultRenderGlobals.startFrame", expected)
                fixed += 1
            elif "Render End:" in item:
                expected = int(item.split("expected:")[1].strip().rstrip(")"))
                cmds.setAttr("defaultRenderGlobals.endFrame", expected)
                fixed += 1
        return fixed


class SceneUnsavedCheck(BaseCheck):
    id          = "scene_unsaved"
    label       = "Scene Not Saved"
    category    = Category.SCENE
    severity    = Severity.WARNING
    fixable     = False
    description = "Warns when the scene has not been saved to disk (unsaved new scene)."
    profiles    = ["shot", "delivery", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            path = cmds.file(query=True, sceneName=True) or ""
            if not path:
                return self._result(["Scene has never been saved"])
            return self._ok()
        except Exception as e:
            return self._err(str(e))


ALL_CHECKS = [
    SceneFPSCheck(),
    SceneUnitsCheck(),
    SceneUpAxisCheck(),
    SceneFrameRangeCheck(),
    SceneRenderFrameRangeCheck(),
    SceneUnsavedCheck(),
]
