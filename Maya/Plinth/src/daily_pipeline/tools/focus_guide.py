"""The focus plane: a pink, world-upright plane at the camera's focus distance.

Everything is driven by a node network wired to the camera -- no scriptJobs and
no rebuild-on-click. Moving the camera, changing focal length, aperture or focus
distance (keyed or not) moves and resizes the guide live, in the viewport and
on playback.

    camera.worldMatrix --decomposeMatrix--> camera position --+
    focusDistance * -1 -> pointMatrixMult(camera.worldMatrix) -> focus point
    focus point -> frame.translate
    (camera x, focus y, camera z) -> aim target; frame aims +Z at it, world up Y
        => the plane faces the camera but only ever turns about world Y
    distance * aperture * 25.4 / focal -> size.scale (the frustum at focus)
    curve CVs <- camera position, focus point  (the distance line)

The guide is display only: reference display (never selected instead of the
asset), not renderable, and hidden for the duration of every Plinth playblast.

Scene units: the network carries focusDistance in Maya's internal unit (cm).
In a scene set to another linear unit Maya inserts unit conversions; the guide
still lands on the focus point, which is all that is checked here.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator, Optional

from ..core.lens import MM_PER_INCH
from . import camera as cam

ROOT = "Plinth_Focus_GRP"
FRAME = "Plinth_Focus_frame"
SIZE = "Plinth_Focus_size"
PLANE = "Plinth_Focus_plane"
BORDER = "Plinth_Focus_border"
CROSS = "Plinth_Focus_cross"
AIM = "Plinth_Focus_aim"
LINE = "Plinth_Focus_line"
MATERIAL = "Plinth_Focus_MAT"
CAMERA_LINK = "plinthCamera"

PINK = (1.0, 0.02, 0.30)
LINE_PINK = (1.0, 0.0, 0.8)
WHITE = (1.0, 1.0, 1.0)
PLANE_TRANSPARENCY = 0.78
# crosshair arm length as a fraction of the plane height
CROSS_FRACTION = 0.05


def exists() -> bool:
    import maya.cmds as cmds

    return cmds.objExists(ROOT)


def guide_camera() -> Optional[str]:
    """The camera shape the guide is wired to, or None."""
    import maya.cmds as cmds

    if not exists() or not cmds.attributeQuery(CAMERA_LINK, node=ROOT, exists=True):
        return None
    sources = cmds.listConnections(f"{ROOT}.{CAMERA_LINK}", source=True, shapes=True) or []
    return cam.shape(sources[0]) if sources else None


@contextmanager
def _one_undo_step() -> Iterator[None]:
    """One undo step that also leaves the artist's selection as it was."""
    import maya.cmds as cmds

    selection = cmds.ls(sl=True, long=True) or []
    cmds.undoInfo(openChunk=True, chunkName="Plinth focus plane")
    try:
        yield
    finally:
        cmds.select([n for n in selection if cmds.objExists(n)], replace=True)
        cmds.undoInfo(closeChunk=True)


def remove() -> None:
    """Delete the guide and the utility nodes that drove it."""
    with _one_undo_step():
        _remove()


def _remove() -> None:
    import maya.cmds as cmds

    for root in (ROOT, _LEGACY_ROOT):
        if cmds.objExists(root):
            cmds.delete(root)
    # every utility node is named with the guide's prefix; the guide's DAG nodes
    # went with the root, so what is left matching it is network
    for prefix, material in ((_PREFIX, MATERIAL), (_LEGACY_PREFIX, f"{_LEGACY_PREFIX}MAT")):
        utilities = cmds.ls(f"{prefix}*", type=list(_UTILITY_TYPES)) or []
        if utilities:
            cmds.delete(utilities)
        if cmds.objExists(material):
            engines = cmds.listConnections(f"{material}.outColor", type="shadingEngine") or []
            cmds.delete([material] + engines)


_PREFIX = "Plinth_Focus_"
# a focus plane saved in a scene from before the rename (DailyX)
_LEGACY_PREFIX = "DailyX_Focus_"
_LEGACY_ROOT = f"{_LEGACY_PREFIX}GRP"
_UTILITY_TYPES = ("decomposeMatrix", "pointMatrixMult", "multDoubleLinear", "multiplyDivide")


def build(camera_shape: str) -> str:
    """(Re)build the guide wired to ``camera_shape``. Returns the root group."""
    with _one_undo_step():
        return _build(camera_shape)


def _build(camera_shape: str) -> str:
    import maya.cmds as cmds

    _remove()
    root = cmds.group(empty=True, name=ROOT)
    cmds.addAttr(root, longName=CAMERA_LINK, attributeType="message")
    cmds.connectAttr(f"{camera_shape}.message", f"{root}.{CAMERA_LINK}")

    cam_pos, focus_point = _wire_points(camera_shape)
    frame = cmds.group(empty=True, name=FRAME, parent=root)
    cmds.connectAttr(f"{focus_point}.output", f"{frame}.translate")
    _wire_upright_aim(root, frame, cam_pos, focus_point)

    size = cmds.group(empty=True, name=SIZE, parent=frame)
    cross = cmds.group(empty=True, name=CROSS, parent=frame)
    _wire_size(camera_shape, size, cross)

    _make_plane(size)
    _make_curve(BORDER, [(-0.5, -0.5, 0), (0.5, -0.5, 0), (0.5, 0.5, 0),
                         (-0.5, 0.5, 0), (-0.5, -0.5, 0)], size, PINK, 4.0)
    _make_curve(f"{CROSS}_h", [(-0.5, 0, 0), (0.5, 0, 0)], cross, WHITE, 3.0)
    _make_curve(f"{CROSS}_v", [(0, -0.5, 0), (0, 0.5, 0)], cross, WHITE, 3.0)
    _make_distance_line(root, cam_pos, focus_point)

    for attr in ("translate", "rotate", "scale"):
        cmds.setAttr(f"{root}.{attr}", lock=True)
    return root


# ---- network ------------------------------------------------------------------

def _wire_points(camera_shape: str):
    """(decomposeMatrix of the camera, pointMatrixMult at the focus point)."""
    import maya.cmds as cmds

    world = f"{cam.transform(camera_shape)}.worldMatrix[0]"
    cam_pos = cmds.createNode("decomposeMatrix", name="Plinth_Focus_camPos")
    cmds.connectAttr(world, f"{cam_pos}.inputMatrix")

    negate = cmds.createNode("multDoubleLinear", name="Plinth_Focus_depth")
    cmds.connectAttr(f"{camera_shape}.{cam.FOCUS}", f"{negate}.input1")
    cmds.setAttr(f"{negate}.input2", -1.0)
    focus_point = cmds.createNode("pointMatrixMult", name="Plinth_Focus_point")
    cmds.connectAttr(f"{negate}.output", f"{focus_point}.inPointZ")
    cmds.connectAttr(world, f"{focus_point}.inMatrix")
    return cam_pos, focus_point


def _wire_upright_aim(root: str, frame: str, cam_pos: str, focus_point: str) -> None:
    """Aim the frame at the camera levelled to the focus height: a yaw-only rotation."""
    import maya.cmds as cmds

    aim = cmds.spaceLocator(name=AIM)[0]
    cmds.parent(aim, root)
    cmds.connectAttr(f"{cam_pos}.outputTranslateX", f"{aim}.translateX")
    cmds.connectAttr(f"{focus_point}.outputY", f"{aim}.translateY")
    cmds.connectAttr(f"{cam_pos}.outputTranslateZ", f"{aim}.translateZ")
    cmds.setAttr(f"{aim}.visibility", False)
    cmds.aimConstraint(aim, frame, aimVector=(0, 0, 1), upVector=(0, 1, 0),
                       worldUpType="vector", worldUpVector=(0, 1, 0))


def _wire_size(camera_shape: str, size: str, cross: str) -> None:
    """size.scale = focus distance * aperture * 25.4 / focal; cross scales with height."""
    import maya.cmds as cmds

    per_focal = cmds.createNode("multiplyDivide", name="Plinth_Focus_perFocal")
    cmds.setAttr(f"{per_focal}.operation", 2)  # divide
    cmds.connectAttr(f"{camera_shape}.horizontalFilmAperture", f"{per_focal}.input1X")
    cmds.connectAttr(f"{camera_shape}.verticalFilmAperture", f"{per_focal}.input1Y")
    cmds.connectAttr(f"{camera_shape}.{cam.FOCAL}", f"{per_focal}.input2X")
    cmds.connectAttr(f"{camera_shape}.{cam.FOCAL}", f"{per_focal}.input2Y")

    distance_mm = cmds.createNode("multDoubleLinear", name="Plinth_Focus_distMM")
    cmds.connectAttr(f"{camera_shape}.{cam.FOCUS}", f"{distance_mm}.input1")
    cmds.setAttr(f"{distance_mm}.input2", MM_PER_INCH)

    extent = cmds.createNode("multiplyDivide", name="Plinth_Focus_extent")
    cmds.connectAttr(f"{per_focal}.outputX", f"{extent}.input1X")
    cmds.connectAttr(f"{per_focal}.outputY", f"{extent}.input1Y")
    cmds.connectAttr(f"{distance_mm}.output", f"{extent}.input2X")
    cmds.connectAttr(f"{distance_mm}.output", f"{extent}.input2Y")
    cmds.connectAttr(f"{extent}.outputX", f"{size}.scaleX")
    cmds.connectAttr(f"{extent}.outputY", f"{size}.scaleY")

    arm = cmds.createNode("multDoubleLinear", name="Plinth_Focus_crossSize")
    cmds.connectAttr(f"{extent}.outputY", f"{arm}.input1")
    cmds.setAttr(f"{arm}.input2", CROSS_FRACTION)
    for axis in "XYZ":
        cmds.connectAttr(f"{arm}.output", f"{cross}.scale{axis}")


# ---- display objects ----------------------------------------------------------

def _display_only(node_shape: str, color, line_width: Optional[float] = None) -> None:
    import maya.cmds as cmds

    cmds.setAttr(f"{node_shape}.overrideEnabled", True)
    cmds.setAttr(f"{node_shape}.overrideDisplayType", 2)  # reference: not selectable
    cmds.setAttr(f"{node_shape}.overrideRGBColors", True)
    cmds.setAttr(f"{node_shape}.overrideColorRGB", *color)
    if line_width is not None:
        cmds.setAttr(f"{node_shape}.lineWidth", line_width)


def _material() -> str:
    import maya.cmds as cmds

    shader = cmds.shadingNode("lambert", asShader=True, name=MATERIAL)
    cmds.setAttr(f"{shader}.color", *PINK, type="double3")
    cmds.setAttr(f"{shader}.transparency", *(PLANE_TRANSPARENCY,) * 3, type="double3")
    engine = cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name=f"{MATERIAL}SG")
    cmds.connectAttr(f"{shader}.outColor", f"{engine}.surfaceShader")
    return engine


def _make_plane(parent: str) -> str:
    import maya.cmds as cmds

    plane = cmds.polyPlane(name=PLANE, width=1.0, height=1.0, subdivisionsX=1,
                           subdivisionsY=1, axis=(0, 0, 1), constructionHistory=False)[0]
    plane = cmds.parent(plane, parent, relative=True)[0]
    plane_shape = cmds.listRelatives(plane, shapes=True, fullPath=True)[0]
    cmds.sets(plane_shape, edit=True, forceElement=_material())
    _display_only(plane_shape, PINK)
    for attr in ("primaryVisibility", "castsShadows", "receiveShadows"):
        cmds.setAttr(f"{plane_shape}.{attr}", False)
    return plane


def _make_curve(name: str, points, parent: str, color, width: float) -> str:
    import maya.cmds as cmds

    curve = cmds.curve(degree=1, point=points, name=name)
    curve = cmds.parent(curve, parent, relative=True)[0]
    _display_only(cmds.listRelatives(curve, shapes=True, fullPath=True)[0], color, width)
    return curve


def _make_distance_line(root: str, cam_pos: str, focus_point: str) -> None:
    """A two-CV curve whose CVs are wired to the camera and the focus point."""
    import maya.cmds as cmds

    line = _make_curve(LINE, [(0, 0, 0), (0, 0, -1)], root, LINE_PINK, 2.0)
    line_shape = cmds.listRelatives(line, shapes=True, fullPath=True)[0]
    cmds.connectAttr(f"{cam_pos}.outputTranslate", f"{line_shape}.controlPoints[0]")
    cmds.connectAttr(f"{focus_point}.output", f"{line_shape}.controlPoints[1]")
