"""
camera.py — Camera checks for LayoutQC.

Validates render camera naming, transform state, lens settings,
clipping planes, and film back configuration.
"""

from __future__ import annotations
import re

import maya.cmds as cmds

from common_utils.usd_utils import Usd, UsdGeom, get_usd_stage  # type: ignore
from .base import BaseCheck, CheckResult, Category, Severity, RunContext


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_DEFAULT_CAMS = frozenset(["persp", "top", "front", "side",
                            "perspShape", "topShape", "frontShape", "sideShape"])

_CAM_NAME_RE = re.compile(
    r".*_cam$"  # must end with _cam
)


def _short_cam_name(identifier: str) -> str:
    """
    Return a display-friendly camera name from either a Maya DAG path
    (e.g. '|grp|ABCD_1050_cam') or a USD prim path (e.g. '/Camera/ABCD_1050_cam').
    """
    if identifier.startswith("/"):
        return identifier.rsplit("/", 1)[-1]
    return identifier.rsplit("|", 1)[-1]


def _get_render_cameras() -> list[str]:
    """
    Return identifiers for all non-default shot cameras.

    Layout files may use USD cameras authored under a top-level `/Camera` scope
    on a USD stage. In that case, we return the USD camera prim names. For
    regular Maya scenes we return transform names for non-default Maya cameras.
    """
    # ------------------------------------------------------------------
    # 1) USD layout cameras: look for Camera prims on the stage
    # ------------------------------------------------------------------
    usd_cameras: list[str] = []
    if Usd is not None:
        stage = get_usd_stage()
        if stage is not None:
            for prim in stage.Traverse():
                if prim.GetTypeName() != "Camera":
                    continue
                # Store full prim path so callers can distinguish USD cameras
                usd_cameras.append(str(prim.GetPath()))

    if usd_cameras:
        seen = set()
        result: list[str] = []
        for name in usd_cameras:
            short = _short_cam_name(name)
            if name not in seen and short not in _DEFAULT_CAMS:
                seen.add(name)
                result.append(name)
        return result

    # ------------------------------------------------------------------
    # 2) Fallback: native Maya camera shapes in non-layout scenes.
    # ------------------------------------------------------------------
    cameras: list[str] = []
    shapes: list[str] = cmds.ls(type="camera") or []
    for shape in shapes:
        if shape in _DEFAULT_CAMS:
            continue
        parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
        if parents:
            cameras.append(parents[0])
    return cameras


def _get_camera_shape(transform: str) -> str | None:
    shapes = cmds.listRelatives(transform, shapes=True, type="camera") or []
    return shapes[0] if shapes else None


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

class CameraNamingCheck(BaseCheck):
    id          = "cam_naming"
    label       = "Camera Naming Convention"
    category    = Category.CAMERA
    severity    = Severity.WARNING
    fixable     = False
    description = (
        "All shot cameras on the stage must end with the suffix '_cam' "
        "(e.g. ABCD_1050_cam). Default persp/top/front/side are excluded."
    )
    profiles    = ["shot", "delivery", "previs", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            bad = []
            for cam in _get_render_cameras():
                short = _short_cam_name(cam)
                if not _CAM_NAME_RE.match(short):
                    bad.append(short)
            return self._result(bad) if bad else self._ok()
        except Exception as e:
            return self._err(str(e))


class CameraMultipleCheck(BaseCheck):
    id          = "cam_multiple"
    label       = "Multiple Shot Cameras"
    category    = Category.CAMERA
    severity    = Severity.WARNING
    fixable     = False
    description = (
        "Warns when more than one non-default camera exists in the scene. "
        "Confirm only the intended render camera is present."
    )
    profiles    = ["shot", "delivery", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            render_cams = _get_render_cameras()
            if len(render_cams) > 1:
                return self._result([_short_cam_name(c) for c in render_cams])
            return self._ok()
        except Exception as e:
            return self._err(str(e))


class CameraFocalLengthCheck(BaseCheck):
    id          = "cam_focal_length"
    label       = "Focal Length Out of Range"
    category    = Category.CAMERA
    severity    = Severity.WARNING
    fixable     = False
    description = (
        "Flags cameras with a focal length outside the typical 14–500 mm range. "
        "Extreme values often indicate an accidental edit."
    )
    profiles    = ["shot", "delivery", "all"]

    _MIN_FL = 14.0
    _MAX_FL = 500.0

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            bad = []
            for cam in _get_render_cameras():
                # USD-native camera on the stage
                if cam.startswith("/") and UsdGeom is not None:
                    stage = get_usd_stage()
                    if stage is None:
                        continue
                    prim = stage.GetPrimAtPath(cam)
                    if not prim or not prim.IsValid():
                        continue
                    usd_cam = UsdGeom.Camera(prim)
                    if not usd_cam:
                        continue
                    fl = usd_cam.GetFocalLengthAttr().Get()
                    if fl is None:
                        continue
                else:
                    # Fallback to native Maya camera attribute
                    shape = _get_camera_shape(cam)
                    if not shape:
                        continue
                    fl = cmds.getAttr(f"{shape}.focalLength")
                if not (self._MIN_FL <= fl <= self._MAX_FL):
                    short = _short_cam_name(cam)
                    bad.append(f"{short}  (fl={fl:.1f}mm)")
            return self._result(bad) if bad else self._ok()
        except Exception as e:
            return self._err(str(e))


class CameraClippingCheck(BaseCheck):
    id          = "cam_clipping"
    label       = "Clipping Planes"
    category    = Category.CAMERA
    severity    = Severity.WARNING
    fixable     = False
    description = (
        "Near clip should be > 0.1 and far clip should be > 1000. "
        "Clipping planes that are too tight cause z-fighting; too large causes precision loss."
    )
    profiles    = ["shot", "all"]

    _NEAR_MIN = 0.1
    _FAR_MIN  = 1000.0

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            bad = []
            for cam in _get_render_cameras():
                # USD-native camera on the stage
                if cam.startswith("/") and UsdGeom is not None:
                    stage = get_usd_stage()
                    if stage is None:
                        continue
                    prim = stage.GetPrimAtPath(cam)
                    if not prim or not prim.IsValid():
                        continue
                    usd_cam = UsdGeom.Camera(prim)
                    if not usd_cam:
                        continue
                    clipping = usd_cam.GetClippingRangeAttr().Get()
                    if not clipping or len(clipping) < 2:
                        continue
                    near, far = float(clipping[0]), float(clipping[1])
                else:
                    # Fallback to native Maya camera attributes
                    shape = _get_camera_shape(cam)
                    if not shape:
                        continue
                    near = cmds.getAttr(f"{shape}.nearClipPlane")
                    far  = cmds.getAttr(f"{shape}.farClipPlane")
                short = _short_cam_name(cam)
                if near < self._NEAR_MIN:
                    bad.append(f"{short}  (near={near})")
                if far < self._FAR_MIN:
                    bad.append(f"{short}  (far={far})")
            return self._result(bad) if bad else self._ok()
        except Exception as e:
            return self._err(str(e))


class CameraTransformCheck(BaseCheck):
    id          = "cam_transform_keys"
    label       = "Camera Has No Animation"
    category    = Category.CAMERA
    severity    = Severity.INFO
    fixable     = False
    description = (
        "Informs when a shot camera has no keyframes on its transform. "
        "This may be intentional for a locked-off shot."
    )
    profiles    = ["shot", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            static = []
            for cam in _get_render_cameras():
                keys = cmds.keyframe(cam, query=True, keyframeCount=True) or 0
                if keys == 0:
                    shape = _get_camera_shape(cam)
                    shape_keys = cmds.keyframe(shape, query=True, keyframeCount=True) if shape else 0
                    if not shape_keys:
                        static.append(_short_cam_name(cam))
            return self._result(static) if static else self._ok()
        except Exception as e:
            return self._err(str(e))


class CameraFilmGateCheck(BaseCheck):
    id          = "cam_film_gate"
    label       = "Film Gate / Fit Resolution Gate"
    category    = Category.CAMERA
    severity    = Severity.WARNING
    fixable     = True
    description = (
        "Render cameras should have 'Fit Resolution Gate' set to 'Horizontal' (1) "
        "for correct framing. Other modes can produce unexpected render crops."
    )
    profiles    = ["shot", "delivery", "all"]

    def run(self, ctx: RunContext) -> CheckResult:
        try:
            bad = []
            for cam in _get_render_cameras():
                shape = _get_camera_shape(cam)
                if not shape:
                    continue
                fit = cmds.getAttr(f"{shape}.filmFit")
                if fit != 1:
                    short = _short_cam_name(cam)
                    bad.append(short)
            return self._result(bad) if bad else self._ok()
        except Exception as e:
            return self._err(str(e))

    def fix(self, result: CheckResult) -> int:
        fixed = 0
        for name in result.items:
            matches = cmds.ls(name, type="transform") or []
            for cam in matches:
                shape = _get_camera_shape(cam)
                if shape:
                    cmds.setAttr(f"{shape}.filmFit", 1)
                    fixed += 1
        return fixed


ALL_CHECKS = [
    CameraNamingCheck(),
    CameraMultipleCheck(),
    CameraFocalLengthCheck(),
    CameraClippingCheck(),
    CameraTransformCheck(),
    CameraFilmGateCheck(),
]
