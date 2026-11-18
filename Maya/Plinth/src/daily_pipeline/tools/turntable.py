"""Turntables and pose cameras: build one, or read an existing controller.

A built turntable frames the selected asset's bounding box, pivots at the
grid origin -- the world Y axis -- the way an asset is published, and orbits a camera rather than spinning the asset, so the asset
(often a reference or a USD proxy) is never reparented or keyed. With viewport
default lighting the playblast looks the same either way.

    Plinth_TT_GRP     at the world origin
      Plinth_TT_spin  rotateY 0 -> 360, linear, over the frame count
        Plinth_TT_cam held back just far enough that the asset stays in frame
                      all the way round; front fit aims at the asset's
                      centre (frame one is a centred front shot), whole-turn
                      fit aims at the axis at the asset's mid height

A pose camera is the same rig with the spin left unkeyed: the artist keys
camera angles on Plinth_TT_cam instead (tools.poses). Either rig can carry
poses -- a turntable keeps turning, then holds each pose after it.
"""

from __future__ import annotations

import math
from typing import List, Optional, Sequence, Tuple

from ..core import frames as _frames
from ..core import lens
from . import camera as cam

ROOT = "Plinth_TT_GRP"
SPIN = "Plinth_TT_spin"
CAMERA = "Plinth_TT_cam"

DAILY_ASPECT = 16.0 / 9.0
FILM_FIT_HORIZONTAL = 1

# How many frames each pose holds in the daily; lives on Plinth_TT_GRP
POSE_HOLD = "poseHold"
DEFAULT_POSE_HOLD = 24


def exists() -> bool:
    import maya.cmds as cmds

    return cmds.objExists(ROOT)


# Plinth was called DailyX: rigs saved in scenes and released templates made
# before the rename carry these names. adopt_legacy() renames them in place.
_LEGACY = {"root": "DailyX_TT_GRP", "spin": "DailyX_TT_spin", "camera": "DailyX_TT_cam",
           "ground": "DailyX_TT_ground"}


def remove() -> None:
    import maya.cmds as cmds

    for root in (ROOT, _LEGACY["root"]):
        if cmds.objExists(root):
            cmds.delete(root)
    if cmds.objExists(GROUND_MATERIAL):
        engines = cmds.listConnections(f"{GROUND_MATERIAL}.outColor", type="shadingEngine") or []
        cmds.delete([GROUND_MATERIAL] + engines)


def adopt_legacy() -> bool:
    """Rename a DailyX-era turntable to Plinth's names so every tool sees it.
    Returns True when one was adopted. Leaves a scene with a Plinth rig alone."""
    import maya.cmds as cmds

    old_root = _LEGACY["root"]
    if exists() or not cmds.objExists(old_root):
        return False
    old_spin = f"|{old_root}|{_LEGACY['spin']}"
    # deepest first, so the long paths above each node stay valid
    for path, name in ((f"{old_spin}|{_LEGACY['camera']}", CAMERA), (old_spin, SPIN),
                       (f"|{old_root}|{_LEGACY['ground']}", GROUND), (f"|{old_root}", ROOT)):
        if cmds.objExists(path):
            cmds.rename(path, name)
    # its anim curves were named after the old nodes
    for curve in cmds.ls("DailyX_TT_*", type="animCurve") or []:
        cmds.rename(curve, curve.replace("DailyX_", "Plinth_", 1))
    if not cmds.attributeQuery(cam.LENS_CONTROLS, node=ROOT, exists=True):
        cmds.addAttr(ROOT, longName=cam.LENS_CONTROLS, attributeType="bool", hidden=True)
    print(f"[Plinth] adopted the DailyX turntable as {ROOT}")
    return True


FRAMING_FRONT = "front"
FRAMING_FIT = "fit"

GROUND = "Plinth_TT_ground"
GROUND_MATERIAL = "Plinth_ground_MAT"
# the ground disc reaches this far past the circle the asset sweeps
GROUND_SCALE = 1.5
_GROUND_SIDES = 64
_GROUND_THICKNESS = 0.002  # of the radius: a disc on screen, a cylinder underneath

# lens attributes on Plinth_TT_GRP that drive the turntable camera:
# (attribute, nice name, attribute type, minimum)
_LENS_CONTROLS = (
    (cam.FOCAL, "Focal Length", "double", 2.5),
    (cam.FSTOP, "F Stop", "double", 0.5),
    (cam.FOCUS, "Focus Distance", "doubleLinear", 0.01),
)


def build(nodes: Sequence[str], start: int, count: int, elevation: float = 0.0,
          margin: float = 1.1, focal_mm: float = 50.0, fstop: float = 8.0,
          framing: str = FRAMING_FRONT, ground: bool = False, orbit: bool = True,
          pose_hold: int = DEFAULT_POSE_HOLD) -> str:
    """Build the orbit around the bounding box of ``nodes``. Returns the camera.

    ``orbit=False`` builds a pose camera: the same framing and lens rig, no
    spin keys, and the timeline set to the first pose's ``pose_hold`` frames.
    Either way the camera's transform is keyed (stepped) at ``start`` -- its
    rest pose, which later poses step away from.

    Both framings hold the whole box in frame for the entire turn, pulling back
    only as far as that needs. FRAMING_FRONT aims at the box centre, so frame
    one is a centred front shot. FRAMING_FIT aims at the turntable axis at the
    box's mid height. ``margin`` pads either (1.0 = edge to edge). Focus starts
    on the box centre.

    The lens is keyed on Plinth_TT_GRP, not the camera shape: Focal Length,
    F Stop and Focus Distance there drive the camera, and the group's own
    transform channels are hidden so the channel box shows only the lens.
    A ground disc is always built under the asset; ``ground`` sets whether it
    is visible (and so in the playblast).
    """
    import maya.cmds as cmds

    if not nodes:
        raise ValueError("Select the asset to frame the turntable on.")
    # refuse bad numbers before touching the scene
    if orbit:
        _frames.turntable_keys(start, count)
    _frames.rig_span(None, [start], pose_hold)
    box = cmds.exactWorldBoundingBox(*nodes)
    remove()

    root = cmds.group(empty=True, name=ROOT)  # at the origin: the turntable axis is world Y
    spin = cmds.group(empty=True, name=SPIN, parent=root)
    if orbit:
        _key_orbit(spin, start, count)
    else:
        last = start + pose_hold - 1
        cmds.playbackOptions(minTime=start, maxTime=last, animationStartTime=start,
                             animationEndTime=last)

    # cmds.camera(name=...) appends a digit; rename so the camera is findable by name
    camera = cmds.rename(cmds.camera()[0], CAMERA)
    camera = cmds.parent(camera, spin, relative=True)[0]
    camera_shape = cam.shape(camera)
    cmds.setAttr(f"{camera_shape}.{cam.FOCAL}", focal_mm)
    cmds.setAttr(f"{camera_shape}.filmFit", FILM_FIT_HORIZONTAL)
    h_aperture_mm = cmds.getAttr(f"{camera_shape}.horizontalFilmAperture") * lens.MM_PER_INCH

    fit = (focal_mm, h_aperture_mm, DAILY_ASPECT, elevation, margin)
    if framing == FRAMING_FRONT:
        aim = lens.front_aim(box)
        distance = lens.front_distance(box, *fit)
    else:
        aim = (0.0, (box[1] + box[4]) * 0.5)
        distance = lens.orbit_distance(box, *fit)

    # raised by the elevation, looking down at the aim point on the z = 0 plane
    y, z = lens.orbit_position(distance, elevation)
    position = (aim[0], aim[1] + y, z)
    cmds.setAttr(f"{camera}.translate", *position)
    cmds.setAttr(f"{camera}.rotate", -elevation, 0.0, 0.0)
    _fit_clipping(camera_shape, distance, math.hypot(lens.orbit_radius(box), (box[4] - box[1]) * 0.5))

    e = math.radians(elevation)
    focus = lens.focus_depth(position, (0.0, -math.sin(e), -math.cos(e)), lens.bbox_center([box]))
    cmds.setAttr(f"{camera_shape}.depthOfField", True)
    _add_lens_controls(root, camera_shape, (focal_mm, fstop, max(focus, 0.01)))
    _add_ground(root, box, ground)
    _hide_transform_channels(root)
    _add_pose_hold(root, pose_hold)
    key_camera_pose(camera, start)
    cmds.select(clear=True)
    return cam.short_name(camera)


def _add_lens_controls(root: str, camera_shape: str, values) -> None:
    """Keyable lens attributes on ``root`` that drive the camera shape."""
    import maya.cmds as cmds

    cmds.addAttr(root, longName=cam.LENS_CONTROLS, attributeType="bool", hidden=True)
    for (attr, nice, kind, minimum), value in zip(_LENS_CONTROLS, values):
        cmds.addAttr(root, longName=attr, niceName=nice, attributeType=kind,
                     minValue=minimum, keyable=True)
        cmds.setAttr(f"{root}.{attr}", value)
        cmds.connectAttr(f"{root}.{attr}", f"{camera_shape}.{attr}", force=True)


CAMERA_CHANNELS = tuple(f"{attr}{axis}" for attr in ("translate", "rotate") for axis in "XYZ")


def key_camera_pose(camera: str, frame: float) -> None:
    """Key the camera's transform at ``frame`` as it is, stepped: a pose holds
    until the next one, it never drifts toward it."""
    import maya.cmds as cmds

    for attr in CAMERA_CHANNELS:
        cmds.setKeyframe(camera, attribute=attr, time=frame, inTangentType="linear",
                         outTangentType="step")


def _add_pose_hold(root: str, hold: int) -> None:
    import maya.cmds as cmds

    if not cmds.attributeQuery(POSE_HOLD, node=root, exists=True):
        cmds.addAttr(root, longName=POSE_HOLD, niceName="Pose Hold", attributeType="long",
                     minValue=1, defaultValue=DEFAULT_POSE_HOLD)
        cmds.setAttr(f"{root}.{POSE_HOLD}", channelBox=True)
    cmds.setAttr(f"{root}.{POSE_HOLD}", hold)


def pose_hold() -> int:
    """Frames each pose holds: the rig's own setting, else the default."""
    import maya.cmds as cmds

    if exists() and cmds.attributeQuery(POSE_HOLD, node=ROOT, exists=True):
        return int(cmds.getAttr(f"{ROOT}.{POSE_HOLD}"))
    return DEFAULT_POSE_HOLD


def set_pose_hold(hold: int) -> bool:
    """Store ``hold`` on the rig (adding the attribute to an older rig). False without one."""
    _frames.rig_span(None, [0], hold)
    if not exists():
        return False
    _add_pose_hold(ROOT, hold)
    return True


def _hide_transform_channels(root: str) -> None:
    """The turntable pivots at the origin: its transform is not for animating."""
    import maya.cmds as cmds

    for attr in ("translate", "rotate", "scale"):
        for axis in "XYZ":
            cmds.setAttr(f"{root}.{attr}{axis}", lock=True, keyable=False, channelBox=False)
    cmds.setAttr(f"{root}.visibility", keyable=False, channelBox=False)


def _add_ground(root: str, box, visible: bool) -> None:
    """A flat disc at the asset's base, centred on the turntable axis."""
    import maya.cmds as cmds

    radius = lens.orbit_radius(box) * GROUND_SCALE
    height = radius * _GROUND_THICKNESS
    disc = cmds.polyCylinder(name=GROUND, radius=radius, height=height,
                             subdivisionsAxis=_GROUND_SIDES, subdivisionsHeight=1,
                             subdivisionsCaps=1, axis=(0, 1, 0), constructionHistory=False)[0]
    disc = cmds.parent(disc, root)[0]
    # top face exactly at the asset's lowest point
    cmds.setAttr(f"{disc}.translateY", box[1] - height * 0.5)
    cmds.setAttr(f"{disc}.visibility", visible)
    _assign_ground_material(disc)


def _assign_ground_material(disc: str) -> None:
    """The ground's own lambert. On the default initialShadingGroup, a template
    export would drag in whatever else the artist's scene hung off that group."""
    import maya.cmds as cmds

    shader = cmds.shadingNode("lambert", asShader=True, name=GROUND_MATERIAL)
    cmds.setAttr(f"{shader}.color", 0.5, 0.5, 0.5, type="double3")
    engine = cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name=f"{shader}SG")
    cmds.connectAttr(f"{shader}.outColor", f"{engine}.surfaceShader")
    cmds.sets(disc, edit=True, forceElement=engine)


def set_ground_visible(visible: bool) -> bool:
    """Show or hide the ground disc. False when there is no turntable to change."""
    import maya.cmds as cmds

    disc = f"{ROOT}|{GROUND}"
    if not cmds.objExists(disc):
        return False
    cmds.setAttr(f"{disc}.visibility", visible)
    return True


def ground_visible() -> Optional[bool]:
    """Whether the ground disc shows, or None when there is no turntable."""
    import maya.cmds as cmds

    disc = f"{ROOT}|{GROUND}"
    return bool(cmds.getAttr(f"{disc}.visibility")) if cmds.objExists(disc) else None


def lens_controls() -> str:
    """The node the turntable's lens is keyed on."""
    return ROOT


def _key_orbit(spin: str, start: int, count: int) -> None:
    """0 degrees on the first frame, 360 on the last, and the timeline set to match,
    so what Maya plays is exactly what the daily shoots."""
    import maya.cmds as cmds

    first, last = _frames.turntable_keys(start, count)
    cmds.setKeyframe(spin, attribute="rotateY", time=first, value=0.0)
    cmds.setKeyframe(spin, attribute="rotateY", time=last, value=360.0)
    cmds.keyTangent(spin, attribute="rotateY", inTangentType="linear", outTangentType="linear")
    cmds.playbackOptions(minTime=first, maxTime=last, animationStartTime=first,
                         animationEndTime=last)


def _fit_clipping(camera_shape: str, distance: float, radius: float) -> None:
    """Keep everything within ``radius`` of the aim point between the clip planes."""
    import maya.cmds as cmds

    cmds.setAttr(f"{camera_shape}.nearClipPlane", max(0.1, (distance - radius) * 0.1))
    cmds.setAttr(f"{camera_shape}.farClipPlane", (distance + radius) * 10.0)


# ---- an existing turntable controller --------------------------------------------

def controller_keys(controller: str) -> List[float]:
    """Unique key times on ``controller``, sorted. Empty when it is not animated."""
    import maya.cmds as cmds

    times = cmds.keyframe(controller, q=True, timeChange=True) or []
    return sorted({round(float(t), 4) for t in times})


def controller_range(controller: str) -> Optional[Tuple[int, int]]:
    """(first, last) whole frames the controller is keyed over, or None."""
    keys = controller_keys(controller)
    if len(keys) < 2:
        return None
    return int(math.floor(keys[0])), int(math.ceil(keys[-1]))
