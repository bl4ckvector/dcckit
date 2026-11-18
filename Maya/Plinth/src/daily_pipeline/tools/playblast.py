"""Playblast a daily's frames through a private viewport, then encode an mp4.

The viewport is Plinth's own model panel, never the artist's: it looks through
the daily camera, shows geometry only (no grid, HUD, curves, cameras or
locators), previews depth of field, and is deleted afterwards. The focus guide
is hidden for the duration, so it can never reach review.

Every frame is blasted on its own and numbered 1..N, so a custom daily with
gaps (1001, 1050, 1100) still encodes as one clip -- and a recipe can shoot
one scene frame several times, switching the viewport mode between shots.
"""

from __future__ import annotations

import os
import subprocess
from contextlib import contextmanager
from typing import Iterator, List, Optional, Sequence

from ..core import recipe
from . import camera as cam
from . import focus_guide

FFMPEG_BIN = r"Q:\METAL\softwares\Frameworks\FFmpeg\bin\ffmpeg.exe"
IMAGE_PATTERN = "pb.%04d.jpg"
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def playblast(camera: str, frames: Sequence[int], folder: str,
              width: int, height: int, modes: Optional[Sequence[str]] = None) -> List[str]:
    """Blast ``frames`` through ``camera`` to ``folder``/pb.0001.jpg... Returns the images.

    ``modes``, one per frame, sets the viewport mode of each shot (core.recipe);
    without it every frame gets the default look.
    """
    import maya.cmds as cmds

    camera_shape = cam.shape(camera)
    if camera_shape is None:
        raise ValueError(f"Camera '{camera}' does not exist.")
    modes = list(modes) if modes else [recipe.DEFAULT_MODE] * len(frames)
    if len(modes) != len(frames):
        raise ValueError("Every playblast frame needs a viewport mode.")
    os.makedirs(folder, exist_ok=True)
    images = []
    original = cmds.currentTime(q=True)
    with _guide_hidden(), _antialiased(), _no_overscan(camera_shape), \
            _private_panel(camera_shape, width, height) as panel:
        try:
            current = None
            for index, (frame, mode) in enumerate(zip(frames, modes), start=1):
                if mode != current:
                    cmds.modelEditor(panel, edit=True, **recipe.viewport_settings(mode))
                    current = mode
                path = os.path.join(folder, IMAGE_PATTERN % index).replace("\\", "/")
                cmds.playblast(
                    frame=[frame], editorPanelName=panel, format="image",
                    compression="jpg", quality=95, completeFilename=path,
                    widthHeight=(width, height), percent=100, offScreen=True,
                    viewer=False, showOrnaments=False, forceOverwrite=True,
                    clearCache=True)
                images.append(path)
        finally:
            cmds.currentTime(original, edit=True)
    return images


def check_ffmpeg() -> None:
    if not os.path.isfile(FFMPEG_BIN):
        raise RuntimeError(f"FFmpeg not found at {FFMPEG_BIN}")


def encode(folder: str, output: str, fps: float) -> str:
    """Encode ``folder``/pb.%04d.jpg to an H.264 mp4 at ``output``."""
    check_ffmpeg()
    os.makedirs(os.path.dirname(output), exist_ok=True)
    command = [
        FFMPEG_BIN, "-y",
        "-framerate", f"{fps:g}",
        "-start_number", "1",
        "-i", os.path.join(folder, IMAGE_PATTERN).replace("\\", "/"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16",
        # already display-referred: tag it so RV does not apply a second transform
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        # yuv420p needs even dimensions
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        output,
    ]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, creationflags=_CREATE_NO_WINDOW)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg failed:\n{result.stderr[-2000:]}")
    return output


# ---- scene state, always restored -------------------------------------------------

@contextmanager
def _guide_hidden() -> Iterator[None]:
    import maya.cmds as cmds

    if not focus_guide.exists():
        yield
        return
    plug = f"{focus_guide.ROOT}.visibility"
    was = cmds.getAttr(plug)
    cmds.setAttr(plug, False)
    try:
        yield
    finally:
        if cmds.objExists(focus_guide.ROOT):
            cmds.setAttr(plug, was)


@contextmanager
def _antialiased() -> Iterator[None]:
    import maya.cmds as cmds

    plug = "hardwareRenderingGlobals.multiSampleEnable"
    was = cmds.getAttr(plug)
    cmds.setAttr(plug, True)
    try:
        yield
    finally:
        cmds.setAttr(plug, was)


@contextmanager
def _no_overscan(camera_shape: str) -> Iterator[None]:
    """The artist's viewport overscan must not leak into the daily's framing."""
    import maya.cmds as cmds

    plug = f"{camera_shape}.overscan"
    was = cmds.getAttr(plug)
    locked = cmds.getAttr(plug, lock=True) or cmds.listConnections(plug, source=True)
    if not locked:
        cmds.setAttr(plug, 1.0)
    try:
        yield
    finally:
        if not locked:
            cmds.setAttr(plug, was)


@contextmanager
def _private_panel(camera_shape: str, width: int, height: int) -> Iterator[str]:
    """A throwaway window + model panel set up for a clean, DOF-previewing daily."""
    import maya.cmds as cmds

    window = cmds.window(title="Plinth Playblast", widthHeight=(width // 4, height // 4))
    cmds.paneLayout()
    panel = cmds.modelPanel(camera=cam.transform(camera_shape), menuBarVisible=False)
    cmds.showWindow(window)
    try:
        cmds.modelEditor(panel, edit=True, rendererName="vp2Renderer", grid=False,
                         headsUpDisplay=False, selectionHiliteDisplay=False,
                         allObjects=False, **recipe.viewport_settings(recipe.DEFAULT_MODE))
        cmds.modelEditor(panel, edit=True, polymeshes=True, nurbsSurfaces=True,
                         subdivSurfaces=True, pluginShapes=True,
                         depthOfFieldPreview=True)
        yield panel
    finally:
        if cmds.window(window, exists=True):
            cmds.deleteUI(window)
