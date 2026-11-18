"""Releasing a daily's camera and template for automation.

    {asset}/daily/camera/v###/{asset}_dailyCam_v###.usd         baked USD camera
    {asset}/daily/template/maya/v###/{asset}_dailyTemplate_v###.ma   turntable rig, no model

Each release gets a .json sidecar beside it with what automation needs to
reuse it (frames, fps, source scene). Qt-free and Maya-free; pxr is imported
only when a camera is written.
"""

from __future__ import annotations

import datetime
import json
import os
import re
from dataclasses import dataclass
from typing import Iterable, List, Sequence, Tuple

from .lens import MM_PER_INCH

_VERSION = re.compile(r"^v(\d{3})$")


def daily_root(entity_root: str) -> str:
    """{asset folder}/daily -- beside model/, rig/, lookdev/."""
    return f"{str(entity_root).replace(chr(92), '/').rstrip('/')}/daily"


def next_version(names: Iterable[str]) -> int:
    """One past the highest v### folder name; 1 when there is none."""
    found = [int(m.group(1)) for m in (_VERSION.match(n) for n in names) if m]
    return max(found, default=0) + 1


def versions(names: Iterable[str]) -> List[str]:
    """The v### names among ``names``, newest first."""
    return sorted((n for n in names if _VERSION.match(n)), reverse=True)


def read_sidecar(path: str) -> dict:
    """A release's sidecar, or {} when it is missing or unreadable."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def display_date(iso: str) -> str:
    """A sidecar's ISO date ('2026-10-03T14:05:09') as DD-MM-YYYY for a picker.
    Anything not ISO is returned as written."""
    try:
        return datetime.date.fromisoformat(str(iso)[:10]).strftime("%d-%m-%Y")
    except ValueError:
        return str(iso)


def next_version_in(folder: str) -> int:
    return next_version(os.listdir(folder) if os.path.isdir(folder) else [])


def camera_target(daily: str, asset: str, version: int) -> Tuple[str, str]:
    """(folder, file name) of camera release ``version``."""
    tag = f"v{version:03d}"
    return f"{daily}/camera/{tag}", f"{asset}_dailyCam_{tag}.usd"


def template_target(daily: str, asset: str, version: int) -> Tuple[str, str]:
    """(folder, file name) of Maya template release ``version``."""
    tag = f"v{version:03d}"
    return f"{daily}/template/maya/{tag}", f"{asset}_dailyTemplate_{tag}.ma"


def strip_plugin_requires(ma_text: str) -> str:
    """Drop every top-level ``requires`` statement but Maya's own from a .ma.

    exportSelected writes the plugins the *source scene* needed (a creature's
    Ziva, a renderer), not what the turntable rig uses -- core nodes only. Left
    in, loading the template on another machine or headless raises missing
    plugin errors. A statement runs to its closing ';', possibly over lines.
    """
    kept, skipping = [], False
    for line in ma_text.splitlines(keepends=True):
        if not skipping and line.startswith("requires ") and not line.startswith("requires maya "):
            skipping = True
        if skipping:
            skipping = not line.rstrip().endswith(";")
            continue
        kept.append(line)
    return "".join(kept)


def sidecar_path(path: str) -> str:
    return os.path.splitext(path)[0].replace("\\", "/") + ".json"


def write_sidecar(path: str, data: dict) -> str:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")
    return path


@dataclass(frozen=True)
class CameraSample:
    """The camera on one frame, as Maya reports it.

    ``matrix`` is the world matrix as 16 row-major floats (Maya's xform order,
    which is also USD's). Apertures in inches, as Maya stores them; distances
    in scene units.
    """
    frame: float
    matrix: Sequence[float]
    focal_mm: float
    fstop: float
    focus_distance: float
    h_aperture_in: float
    v_aperture_in: float
    near: float
    far: float


def write_usd_camera(path: str, samples: List[CameraSample], fps: float,
                     name: str, aspect: float) -> str:
    """Write ``samples`` as one baked UsdGeom.Camera at /``name``.

    Stage units follow the pipeline: centimetres (metersPerUnit 0.01), Y up.
    USD keeps apertures in tenths of a scene unit -- millimetres here -- and the
    vertical aperture is shaped to ``aspect`` (the daily's frame) so a renderer
    reading the camera frames what the playblast framed. Focal length, f-stop
    and focus distance are animated; aperture and clipping are not.
    """
    from pxr import Gf, Sdf, Usd, UsdGeom

    if not samples:
        raise ValueError("No frames to bake the camera over.")
    stage = Usd.Stage.CreateNew(path)
    UsdGeom.SetStageMetersPerUnit(stage, 0.01)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    stage.SetStartTimeCode(samples[0].frame)
    stage.SetEndTimeCode(samples[-1].frame)
    stage.SetTimeCodesPerSecond(fps)
    stage.SetFramesPerSecond(fps)

    camera = UsdGeom.Camera.Define(stage, Sdf.Path(f"/{name}"))
    stage.SetDefaultPrim(camera.GetPrim())
    first = samples[0]
    h_aperture_mm = first.h_aperture_in * MM_PER_INCH
    camera.CreateProjectionAttr(UsdGeom.Tokens.perspective)
    camera.CreateHorizontalApertureAttr(h_aperture_mm)
    camera.CreateVerticalApertureAttr(h_aperture_mm / aspect)
    camera.CreateClippingRangeAttr(Gf.Vec2f(first.near, first.far))

    transform = UsdGeom.Xformable(camera).AddTransformOp()
    focal = camera.CreateFocalLengthAttr()
    fstop = camera.CreateFStopAttr()
    focus = camera.CreateFocusDistanceAttr()
    for sample in samples:
        time = Usd.TimeCode(sample.frame)
        transform.Set(Gf.Matrix4d(*sample.matrix), time)
        focal.Set(sample.focal_mm, time)
        fstop.Set(sample.fstop, time)
        focus.Set(sample.focus_distance, time)
    stage.GetRootLayer().Save()
    return path
