"""Key the camera's focus onto a target -- the head, the teeth -- frame by frame.

The target is re-measured at every frame, so an animated creature or an
orbiting camera stays in focus. Depth is measured along the view axis, which
is what focusDistance means, not the straight-line distance.
"""

from __future__ import annotations

from typing import List, Sequence, Tuple

from . import camera as cam


def key_focus(camera_shape: str, targets: Sequence[str],
              frames: Sequence[float]) -> Tuple[List[Tuple[float, float]], List[float]]:
    """Key focusDistance (and the current f-stop, and DOF on) at ``frames``.

    Raises ValueError when focusDistance is locked or driven. Returns
    (keyed (frame, distance) pairs, frames skipped because the target
    was behind the camera or had no bounding box). The current frame is restored.
    """
    import maya.cmds as cmds

    if not targets:
        raise ValueError("No focus target. Select the head / teeth and store it first.")
    if not frames:
        raise ValueError("No frames to key.")

    cam.check_editable(camera_shape, cam.FOCUS)
    original = cmds.currentTime(q=True)
    fstop = cmds.getAttr(cam.lens_plug(camera_shape, cam.FSTOP))
    # an f-stop the artist already animated is theirs; a static one is pinned per key
    key_fstop = not cam.is_keyed(camera_shape, cam.FSTOP) and _editable(camera_shape, cam.FSTOP)
    keyed, skipped = [], []
    try:
        for frame in frames:
            cmds.currentTime(frame, edit=True)
            target = cam.selection_center(targets)
            distance = cam.depth_to(camera_shape, target) if target else -1.0
            if distance <= 0:
                skipped.append(frame)
                continue
            # linear: spline tangents overshoot between sparse keys, and focus
            # can swing past the target or behind the camera
            cmds.setKeyframe(cam.lens_plug(camera_shape, cam.FOCUS), time=frame, value=distance,
                             inTangentType="linear", outTangentType="linear")
            if key_fstop:
                cmds.setKeyframe(cam.lens_plug(camera_shape, cam.FSTOP), time=frame, value=fstop)
            keyed.append((frame, distance))
        if keyed:
            cmds.setAttr(f"{camera_shape}.depthOfField", True)
    finally:
        cmds.currentTime(original, edit=True)
    return keyed, skipped


def _editable(camera_shape: str, attr: str) -> bool:
    try:
        cam.check_editable(camera_shape, attr)
    except ValueError:
        return False
    return True


def focus_on(camera_shape: str, targets: Sequence[str]) -> float:
    """Set focus to the targets at the current frame (keyed if focus is animated)."""
    target = cam.selection_center(targets)
    if target is None:
        raise ValueError("Could not measure the selection's bounding box.")
    distance = cam.depth_to(camera_shape, target)
    if distance <= 0:
        raise ValueError("The target is behind the camera.")
    cam.set_lens_value(camera_shape, cam.FOCUS, distance)
    return distance
