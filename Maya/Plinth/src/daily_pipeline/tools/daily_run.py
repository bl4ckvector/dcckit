"""One daily, start to finish on the Maya side: the frames, the playblast, the movie.

Submission to METAL is separate (tools.submit) because it runs on a worker
thread and reports back to the window.
"""

from __future__ import annotations

import shutil
import tempfile
from typing import List, Optional, Tuple

from ..core import frames as _frames
from ..core import recipe as _recipe
from . import playblast, poses, turntable


def turntable_frames(controller: str = "") -> List[int]:
    """The frames of the Plinth rig, or of an existing turntable controller.

    The Plinth rig is shot over its turn and every pose's hold; an existing
    controller over its whole key range. Both ends included -- the frames
    Maya's timeline shows for it.
    """
    if not controller:
        if not turntable.exists():
            raise ValueError("No Plinth camera. Build one, or pick an existing controller.")
        span = poses.rig_span()
        if span is None:
            raise ValueError("The Plinth camera has lost its keys. Rebuild it.")
        return list(range(span[0], span[1] + 1))
    span = turntable.controller_range(controller)
    if span is None:
        raise ValueError(f"'{controller}' has fewer than two keys -- it is not a turntable.")
    return list(range(span[0], span[1] + 1))


def recipe_frames(recipe: _recipe.Recipe) -> Optional[List[int]]:
    """The daily frames ``recipe`` applies to; None for every frame."""
    if recipe.apply_to == _recipe.APPLY_POSES:
        frames = poses.own_pose_frames()
        if not frames:
            raise ValueError("The recipe applies to poses, but no pose is keyed.")
        return frames
    if recipe.apply_to == _recipe.APPLY_FRAMES:
        return _frames.parse_frame_spec(recipe.frames)
    return None


def scene_lights() -> List[str]:
    import maya.cmds as cmds

    return cmds.ls(type="light") or []


def recipe_shots(recipe: _recipe.Recipe, frames: List[int]) -> Tuple[List[int], List[str]]:
    """(scene frame, viewport mode) of every movie frame, as two lists for make_movie."""
    modes = recipe.ticked
    if _recipe.LIT in modes and not scene_lights():
        raise ValueError("The recipe's Lit mode uses the scene's lights, and the scene has "
                         "none -- it would shoot black. Add a light, or untick Lit.")
    shots = _recipe.shot_list(frames, modes, recipe_frames(recipe), recipe.hold)
    return [frame for frame, _ in shots], [mode for _, mode in shots]


def time_unit_fps() -> float:
    import maya.cmds as cmds

    return _frames.fps_from_time_unit(cmds.currentUnit(q=True, time=True))


def make_movie(camera: str, frames: List[int], output: str, width: int, height: int,
               modes: Optional[List[str]] = None) -> str:
    """Playblast ``frames`` through ``camera`` -- each in its viewport mode from
    ``modes`` when given -- and encode ``output``. Returns ``output``."""
    import maya.cmds as cmds

    playblast.check_ffmpeg()  # before minutes of playblasting, not after
    scratch = tempfile.mkdtemp(prefix="plinth_")
    undo_was_on = cmds.undoInfo(q=True, state=True)
    cmds.undoInfo(stateWithoutFlush=False)
    try:
        playblast.playblast(camera, frames, scratch, width, height, modes)
        return playblast.encode(scratch, output, time_unit_fps())
    finally:
        cmds.undoInfo(stateWithoutFlush=undo_was_on)
        shutil.rmtree(scratch, ignore_errors=True)
