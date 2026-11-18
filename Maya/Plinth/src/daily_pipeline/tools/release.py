"""Release the daily's camera (baked USD) and turntable template (Maya, no model)
to {asset}/daily/, for automation to reuse. See core.release for the layout.
"""

from __future__ import annotations

import datetime
import getpass
import os
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from ..core import release
from . import camera as cam
from . import poses, turntable


def target_root(job) -> Optional[str]:
    """{asset}/daily for an asset job; None for a shot job or no job."""
    if job is None or getattr(job, "flow", None) != "asset":
        return None
    return release.daily_root(str(job.entity_root))


def _base_info(job, version: int, frames: Sequence[int], fps: float) -> dict:
    import maya.cmds as cmds

    return {
        "asset": job.asset, "show": job.show, "department": job.department,
        "version": f"v{version:03d}", "frames": [frames[0], frames[-1]], "fps": fps,
        "source_scene": cmds.file(q=True, sceneName=True) or None,
        "artist": getpass.getuser(),
        "date": datetime.datetime.now().isoformat(timespec="seconds"),
        "tool": "Plinth",
    }


def sample_camera(camera_shape: str, frames: Sequence[int]) -> List[release.CameraSample]:
    """The camera's world matrix and lens on every frame. Restores the current frame."""
    import maya.cmds as cmds

    xform = cam.transform(camera_shape)
    original = cmds.currentTime(q=True)
    samples = []
    try:
        for frame in frames:
            cmds.currentTime(frame, edit=True)

            def get(attr):
                return float(cmds.getAttr(f"{camera_shape}.{attr}"))

            samples.append(release.CameraSample(
                frame=frame, matrix=cmds.xform(xform, q=True, ws=True, matrix=True),
                focal_mm=get(cam.FOCAL), fstop=get(cam.FSTOP), focus_distance=get(cam.FOCUS),
                h_aperture_in=get("horizontalFilmAperture"), v_aperture_in=get("verticalFilmAperture"),
                near=get("nearClipPlane"), far=get("farClipPlane")))
    finally:
        cmds.currentTime(original, edit=True)
    return samples


def _ensure_pxr() -> None:
    """Maya's pxr comes with the mayaUsd plugin; load it if this session has not."""
    import maya.cmds as cmds

    if not cmds.pluginInfo("mayaUsdPlugin", q=True, loaded=True):
        cmds.loadPlugin("mayaUsdPlugin", quiet=True)
    import pxr  # noqa: F401 -- fail here, before any folder is made


def release_camera(job, camera_shape: str, frames: Sequence[int], fps: float,
                   aspect: float) -> str:
    """Bake ``camera_shape`` over ``frames`` to the next camera version. Returns the .usd."""
    daily = target_root(job)
    if daily is None:
        raise ValueError("Releasing needs an asset job: launch Maya from METAL into the asset.")
    version = release.next_version_in(f"{daily}/camera")
    folder, name = release.camera_target(daily, job.asset, version)
    _ensure_pxr()
    os.makedirs(folder, exist_ok=True)
    path = f"{folder}/{name}"
    release.write_usd_camera(path, sample_camera(camera_shape, frames), fps,
                             name="dailyCam", aspect=aspect)
    info = _base_info(job, version, frames, fps)
    info.update(camera=cam.short_name(cam.transform(camera_shape)), usd_prim="/dailyCam",
                aspect=aspect)
    release.write_sidecar(release.sidecar_path(path), info)
    return path


def release_template(job, frames: Sequence[int], fps: float) -> str:
    """Export Plinth_TT_GRP -- camera, orbit, lens keys, ground; no model, no
    focus plane -- to the next Maya template version. Returns the .ma."""
    import maya.cmds as cmds

    daily = target_root(job)
    if daily is None:
        raise ValueError("Releasing needs an asset job: launch Maya from METAL into the asset.")
    if not turntable.exists():
        raise ValueError("Release Template needs a Plinth camera. Build one first.")
    version = release.next_version_in(f"{daily}/template/maya")
    folder, name = release.template_target(daily, job.asset, version)
    os.makedirs(folder, exist_ok=True)
    path = f"{folder}/{name}"

    selection = cmds.ls(sl=True, long=True) or []
    try:
        cmds.select(turntable.ROOT, replace=True)
        # exportSelected takes the rig and what drives it (its anim curves),
        # not what it drives -- so the focus plane network stays behind
        cmds.file(path, force=True, exportSelected=True, type="mayaAscii",
                  preserveReferences=False, constructionHistory=True, channels=True,
                  constraints=True, expressions=True, shader=True)
    finally:
        cmds.select([n for n in selection if cmds.objExists(n)], replace=True)
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(release.strip_plugin_requires(text))

    info = _base_info(job, version, frames, fps)
    pose_frames = poses.pose_keys()
    info.update(root=turntable.ROOT, camera=turntable.CAMERA,
                turn=list(poses.spin_span() or []) or None,
                poses=pose_frames[1:] if poses.spin_span() else pose_frames,
                pose_hold=turntable.pose_hold(),
                lens_controls=[f"{turntable.ROOT}.{a}" for a in (cam.FOCAL, cam.FSTOP, cam.FOCUS)],
                ground=f"{turntable.ROOT}|{turntable.GROUND}")
    release.write_sidecar(release.sidecar_path(path), info)
    return path


# ---- loading a release back -----------------------------------------------------------
# The model already in the scene gets a daily from a released turntable rig or
# camera: load one, then Make Daily as usual.

CAMERA = "camera"
TEMPLATE = "template"
LOADED_CAMERA = "Plinth_release_cam"
_RELEASE_TAG = "plinthRelease"
_LEGACY_RELEASE_TAG = "dailyxRelease"
_KIND_FOLDER = {CAMERA: "camera", TEMPLATE: "template/maya"}
_KIND_EXT = {CAMERA: ".usd", TEMPLATE: ".ma"}


@dataclass(frozen=True)
class Released:
    kind: str
    version: str
    path: str
    info: dict

    @property
    def frames(self) -> Optional[Tuple[int, int]]:
        frames = self.info.get("frames") or []
        return (int(frames[0]), int(frames[-1])) if len(frames) >= 2 else None

    def label(self) -> str:
        """'v002  1001-1010  arjun.a  03-10-2026' for a picker."""
        span = "%d-%d" % self.frames if self.frames else ""
        date = release.display_date(self.info.get("date", ""))
        return "  ".join(p for p in (self.version, span, self.info.get("artist", ""), date) if p)


def list_released(job, kind: str) -> List[Released]:
    """Releases of ``kind`` (CAMERA or TEMPLATE) for the job's asset, newest first."""
    daily = target_root(job)
    if daily is None:
        return []
    folder = f"{daily}/{_KIND_FOLDER[kind]}"
    found = []
    for version in release.versions(os.listdir(folder) if os.path.isdir(folder) else []):
        files = [f for f in os.listdir(f"{folder}/{version}") if f.endswith(_KIND_EXT[kind])]
        if files:
            path = f"{folder}/{version}/{sorted(files)[0]}"
            found.append(Released(kind, version, path, release.read_sidecar(release.sidecar_path(path))))
    return found


def _set_timeline(first: int, last: int) -> None:
    import maya.cmds as cmds

    cmds.playbackOptions(minTime=first, maxTime=last, animationStartTime=first, animationEndTime=last)


def load_template(item: Released) -> str:
    """Import a released turntable rig (replacing any in the scene). Returns its camera."""
    import maya.cmds as cmds

    turntable.remove()
    cmds.file(item.path, i=True, type="mayaAscii", ignoreVersion=True, namespace=":",
              preserveReferences=False)
    turntable.adopt_legacy()  # a template released before the rename
    if not turntable.exists():
        raise ValueError(f"{os.path.basename(item.path)} holds no {turntable.ROOT}.")
    poses.ensure_rest_key()  # a template released before poses existed
    span = poses.rig_span() or item.frames
    if span:
        _set_timeline(*span)
    return turntable.CAMERA


def load_camera(item: Released) -> str:
    """Import a released baked camera (replacing one loaded before). Returns its transform."""
    import maya.cmds as cmds

    _ensure_pxr()
    for tag in (_RELEASE_TAG, _LEGACY_RELEASE_TAG):
        for old in cmds.ls(f"*.{tag}", objectsOnly=True) or []:
            cmds.delete(old)
    imported = cmds.mayaUSDImport(file=item.path, readAnimData=True) or []
    cameras = [n for n in imported if cmds.listRelatives(n, shapes=True, type="camera")]
    if not cameras:
        raise ValueError(f"{os.path.basename(item.path)} holds no camera.")
    camera = cmds.rename(cameras[0], LOADED_CAMERA)
    cmds.addAttr(camera, longName=_RELEASE_TAG, dataType="string")
    cmds.setAttr(f"{camera}.{_RELEASE_TAG}", item.path, type="string")
    if item.frames:
        _set_timeline(*item.frames)
    return cam.short_name(camera)
