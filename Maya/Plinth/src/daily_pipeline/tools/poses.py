"""Poses: camera angles keyed on the Plinth rig, each held for a while.

A pose is a stepped key on Plinth_TT_cam's translate/rotate (and the lens on
Plinth_TT_GRP) at one frame; the daily holds it for the rig's Pose Hold frames.
The camera's first key is its rest pose, made when the rig is built, so on a
turntable it holds through the whole orbit and poses after the turn never
disturb it. The artist frames a pose with Maya's own camera tools, then keys it.
"""

from __future__ import annotations

from typing import List, Optional, Set, Tuple

from ..core import frames as _frames
from . import camera as cam
from . import turntable


def camera_node() -> Optional[str]:
    """The rig's camera transform, or None when there is no rig."""
    import maya.cmds as cmds

    path = f"|{turntable.ROOT}|{turntable.SPIN}|{turntable.CAMERA}"
    return path if cmds.objExists(path) else None


def _require_camera() -> str:
    camera = camera_node()
    if camera is None:
        raise ValueError("No Plinth camera. Build a turntable or pose camera first.")
    return camera


def _shape(camera: str) -> str:
    shape = cam.shape(camera)
    if shape is None:
        raise ValueError(f"{camera} has lost its camera shape. Rebuild the rig.")
    return shape


def pose_keys() -> List[float]:
    """Frames the rig camera's transform is keyed on, sorted -- its rest pose first."""
    import maya.cmds as cmds

    camera = camera_node()
    if camera is None:
        return []
    times: Set[float] = set()
    for attr in turntable.CAMERA_CHANNELS:
        times.update(cmds.keyframe(f"{camera}.{attr}", q=True, timeChange=True) or [])
    return sorted(round(float(t), 4) for t in times)


def spin_span() -> Optional[Tuple[int, int]]:
    """The turn's (first, last) frame, or None for a pose camera."""
    import maya.cmds as cmds

    spin = f"|{turntable.ROOT}|{turntable.SPIN}"
    return turntable.controller_range(spin) if cmds.objExists(spin) else None


def rig_span() -> Optional[Tuple[int, int]]:
    """(first, last) frames the rig shoots -- the turn and every pose's hold -- or None."""
    if camera_node() is None:
        return None
    return _frames.rig_span(spin_span(), pose_keys(), turntable.pose_hold())


def own_pose_frames() -> List[int]:
    """The poses the artist keyed, as whole frames -- a turntable's rest key is the turn's."""
    keys = pose_keys()
    keys = keys[1:] if spin_span() else keys
    return [int(round(k)) for k in keys]


def pose_count() -> int:
    """Poses the artist keyed. A turntable's rest pose is part of the turn, not
    a pose; a pose camera's rest pose is its first pose."""
    keys = pose_keys()
    return max(len(keys) - 1, 0) if spin_span() else len(keys)


def rig_keys() -> List[float]:
    """Every key on the rig -- the turn's and the poses' -- for focus keying."""
    import maya.cmds as cmds

    spin = f"|{turntable.ROOT}|{turntable.SPIN}"
    keys = set(turntable.controller_keys(spin)) if cmds.objExists(spin) else set()
    return sorted(keys | set(pose_keys()))


_LENS = (cam.FOCAL, cam.FSTOP, cam.FOCUS)


def _unkeyed_lens(shape: str) -> List[str]:
    """Lens attributes that are still static -- a pose key would change them everywhere."""
    return [attr for attr in _LENS if not cam.is_keyed(shape, attr)]


def ensure_rest_key() -> bool:
    """Key the rest pose -- camera transform and any static lens attribute --
    so a pose keyed later changes only its own frames. Returns True when it
    keyed something. Call it before the camera or lens is changed for a new
    pose, so what it keys really is the rest pose."""
    import maya.cmds as cmds

    camera = camera_node()
    if camera is None:
        return False
    frame = pose_keys()[0] if pose_keys() else _rest_frame()
    keyed = False
    if not pose_keys():  # a rig built before poses existed
        turntable.key_camera_pose(camera, frame)
        keyed = True
    shape = _shape(camera)
    for attr in _unkeyed_lens(shape):
        try:
            cam.check_editable(shape, attr)
        except ValueError:
            continue  # locked or driven: key_pose refuses it with the reason
        cmds.setKeyframe(cam.lens_plug(shape, attr), time=frame, inTangentType="linear",
                         outTangentType="step")
        keyed = True
    return keyed


def next_pose_frame() -> int:
    """The frame after the turn and after the last pose's hold."""
    _require_camera()
    ensure_rest_key()
    return _frames.next_pose_frame(spin_span(), pose_keys(), turntable.pose_hold())


def go_to_next_pose() -> int:
    """Move the timeline to the next pose slot and stretch it to show the
    pose's hold. The camera is untouched until the pose is keyed."""
    frame = next_pose_frame()
    _show_frames(frame + turntable.pose_hold() - 1)
    _set_current_frame(frame)
    return frame


def key_pose(frame: Optional[float] = None) -> float:
    """Key the camera as framed now -- transform and lens, stepped -- at
    ``frame`` (the current frame by default). Returns the frame."""
    import maya.cmds as cmds

    camera = _require_camera()
    frame = _current_frame() if frame is None else frame
    shape = _shape(camera)
    for attr in _LENS:
        cam.check_editable(shape, attr)
    keys = pose_keys()
    rest = keys[0] if keys else _rest_frame()
    if abs(frame - rest) > 1e-3 and (not keys or _unkeyed_lens(shape)):
        raise ValueError("Click Next Pose first: it keeps the rest camera and lens "
                         "before you frame a new angle.")
    turntable.key_camera_pose(camera, frame)
    for attr in _LENS:
        cmds.setKeyframe(cam.lens_plug(shape, attr), time=frame, inTangentType="linear",
                         outTangentType="step")
    cmds.setAttr(f"{shape}.depthOfField", True)
    span = rig_span()
    if span:
        _show_frames(span[1])
    return frame


def remove_pose(frame: Optional[float] = None) -> float:
    """Delete the pose keyed at ``frame`` (the current frame by default). The
    rest pose stays: without it the turn would lose its camera."""
    import maya.cmds as cmds

    camera = _require_camera()
    frame = _current_frame() if frame is None else frame
    keys = pose_keys()
    if not any(abs(k - frame) < 1e-3 for k in keys):
        raise ValueError(f"No pose keyed at frame {frame:g}.")
    if abs(keys[0] - frame) < 1e-3:
        raise ValueError("That is the camera's rest pose. Rebuild the rig to change it.")
    window = (frame, frame)
    for attr in turntable.CAMERA_CHANNELS:
        cmds.cutKey(camera, attribute=attr, time=window, clear=True)
    shape = _shape(camera)
    for attr in _LENS:
        cmds.cutKey(cam.lens_plug(shape, attr), time=window, clear=True)
    return frame


def _rest_frame() -> float:
    span = spin_span()
    return span[0] if span else _current_frame()


def _current_frame() -> float:
    import maya.cmds as cmds

    return float(cmds.currentTime(q=True))


def _set_current_frame(frame: float) -> None:
    import maya.cmds as cmds

    cmds.currentTime(frame, edit=True)


def _show_frames(last: float) -> None:
    """Stretch the timeline to ``last`` when it stops short; never shrink it."""
    import maya.cmds as cmds

    if cmds.playbackOptions(q=True, maxTime=True) < last:
        cmds.playbackOptions(maxTime=last)
    if cmds.playbackOptions(q=True, animationEndTime=True) < last:
        cmds.playbackOptions(animationEndTime=last)
