"""Camera lookups and lens edits that respect animation."""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from ..core import lens

# Lens attributes the window edits and the burn-in reads
FOCAL = "focalLength"
FSTOP = "fStop"
FOCUS = "focusDistance"

_DEFAULT_CAMERAS = {"persp", "top", "front", "side"}

# Marks a node whose attributes drive a camera's lens -- Plinth_TT_GRP. The
# artist keys the lens there, in the channel box, instead of under the camera shape.
LENS_CONTROLS = "plinthLensControls"
# the same marker from before the tool was renamed (DailyX)
_LEGACY_LENS_CONTROLS = "dailyxLensControls"


def shape(camera: str) -> Optional[str]:
    """The camera shape for a camera transform or shape name, or None."""
    import maya.cmds as cmds

    if not camera or not cmds.objExists(camera):
        return None
    if cmds.nodeType(camera) == "camera":
        return cmds.ls(camera, long=True)[0]
    shapes = cmds.listRelatives(camera, shapes=True, fullPath=True, type="camera")
    return shapes[0] if shapes else None


def transform(camera_shape: str) -> str:
    import maya.cmds as cmds

    return cmds.listRelatives(camera_shape, parent=True, fullPath=True)[0]


def short_name(node: str) -> str:
    return node.split("|")[-1]


def list_cameras() -> List[str]:
    """Camera transforms as long paths (short names can clash), scene cameras
    first and Maya's ortho defaults last."""
    import maya.cmds as cmds

    paths = [transform(s) for s in cmds.ls(type="camera", long=True)]
    return sorted(paths, key=lambda p: (short_name(p) in _DEFAULT_CAMERAS, short_name(p).lower()))


def active_view() -> Optional[str]:
    """The model panel the artist is working in: the focused one, else the first visible."""
    import maya.cmds as cmds

    panel = cmds.getPanel(withFocus=True)
    if panel and cmds.getPanel(typeOf=panel) == "modelPanel":
        return panel
    visible = set(cmds.getPanel(visiblePanels=True) or [])
    panels = cmds.getPanel(type="modelPanel") or []
    return next((p for p in panels if p in visible), panels[0] if panels else None)


def look_through(camera: str) -> Optional[str]:
    """Show ``camera`` in the active viewport. Returns the panel, or None without a UI."""
    import maya.cmds as cmds

    panel = active_view()
    if panel:
        cmds.lookThru(panel, camera)
    return panel


def active_view_camera() -> Optional[str]:
    """The camera transform (long path) of the focused (or first) model panel."""
    import maya.cmds as cmds

    panel = active_view()
    if not panel:
        return None
    camera_shape = shape(cmds.modelEditor(panel, q=True, camera=True))
    return transform(camera_shape) if camera_shape else None


def position(camera_shape: str) -> Tuple[float, float, float]:
    import maya.cmds as cmds

    return tuple(cmds.xform(transform(camera_shape), q=True, ws=True, t=True))


def forward(camera_shape: str) -> Tuple[float, float, float]:
    """World view direction: the camera looks down its local -Z."""
    import maya.cmds as cmds

    m = cmds.xform(transform(camera_shape), q=True, ws=True, matrix=True)
    vec = (-m[8], -m[9], -m[10])
    length = math.sqrt(sum(v * v for v in vec))
    if length < 1e-6:
        return 0.0, 0.0, -1.0
    return tuple(v / length for v in vec)


def depth_to(camera_shape: str, target) -> float:
    return lens.focus_depth(position(camera_shape), forward(camera_shape), target)


def lens_values(camera_shape: str) -> Tuple[float, float, float]:
    """(focal length mm, f-stop, focus distance) at the current frame."""
    import maya.cmds as cmds

    return tuple(float(cmds.getAttr(f"{camera_shape}.{attr}")) for attr in (FOCAL, FSTOP, FOCUS))


def lens_plug(camera_shape: str, attr: str) -> str:
    """Where the artist edits and keys a lens attribute: the Plinth_TT_GRP
    control driving it when there is one, else the camera's own attribute."""
    import maya.cmds as cmds

    plug = f"{camera_shape}.{attr}"
    sources = cmds.listConnections(plug, source=True, destination=False, plugs=True,
                                   skipConversionNodes=True) or []
    for source in sources:
        node = source.split(".")[0]
        if any(cmds.attributeQuery(marker, node=node, exists=True)
               for marker in (LENS_CONTROLS, _LEGACY_LENS_CONTROLS)):
            return source
    return plug


def check_editable(camera_shape: str, attr: str) -> None:
    """Raise ValueError when ``attr`` is locked or driven by anything but keys
    (a constraint, an expression, a rig) -- setAttr/setKeyframe would fail there."""
    import maya.cmds as cmds

    plug = lens_plug(camera_shape, attr)
    if cmds.getAttr(plug, lock=True):
        raise ValueError(f"{short_name(plug)} is locked.")
    drivers = cmds.listConnections(plug, source=True, destination=False, skipConversionNodes=True) or []
    driven = [d for d in drivers if not cmds.nodeType(d).startswith("animCurve")]
    if driven:
        raise ValueError(f"{short_name(plug)} is driven by {driven[0]}; edit the driver instead.")


def set_lens_value(camera_shape: str, attr: str, value: float) -> None:
    """Set a lens attribute; if it is animated, key it at the current frame instead,
    because a plain setAttr on an animated attribute is lost on the next frame change."""
    import maya.cmds as cmds

    check_editable(camera_shape, attr)
    plug = lens_plug(camera_shape, attr)
    if is_keyed(camera_shape, attr):
        # linear like Plinth's focus keys: no overshoot between keys
        cmds.setKeyframe(plug, value=value, inTangentType="linear", outTangentType="linear")
    else:
        cmds.setAttr(plug, value)
    if attr in (FOCUS, FSTOP):
        cmds.setAttr(f"{camera_shape}.depthOfField", True)


def linear_unit() -> str:
    import maya.cmds as cmds

    return cmds.currentUnit(q=True, linear=True)


def is_keyed(camera_shape: str, attr: str) -> bool:
    import maya.cmds as cmds

    return bool(cmds.keyframe(lens_plug(camera_shape, attr), q=True, keyframeCount=True))


def key_lens(camera_shape: str) -> None:
    """Key focal length, f-stop and focus distance at the current frame, as they are."""
    import maya.cmds as cmds

    for attr in (FOCAL, FSTOP, FOCUS):
        check_editable(camera_shape, attr)
    for attr in (FOCAL, FSTOP, FOCUS):
        cmds.setKeyframe(lens_plug(camera_shape, attr), inTangentType="linear",
                         outTangentType="linear")
    cmds.setAttr(f"{camera_shape}.depthOfField", True)


def info(camera_shape: str) -> str:
    """The lens burn-in line for ``camera_shape`` at the current frame."""
    focal, fstop, focus = lens_values(camera_shape)
    focus = None if is_keyed(camera_shape, FOCUS) else focus
    return lens.camera_info(short_name(transform(camera_shape)), focal, fstop, focus, linear_unit())


def selection_center(nodes) -> Optional[Tuple[float, float, float]]:
    """World bounding-box centre of ``nodes`` at the current frame, or None."""
    import maya.cmds as cmds

    boxes = [cmds.exactWorldBoundingBox(n) for n in nodes if cmds.objExists(n)]
    return lens.bbox_center(b for b in boxes if b)
