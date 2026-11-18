"""stage.py — the grey QC stage over a department master. Pure pxr, no Houdini.

    {name}.usda               subLayers = [{name}_overrides.usda, <master>]   strongest first
    {name}_overrides.usda     grey UsdPreviewSurface bound strongerThanDescendants on /Shot,
                              plus the fixed show-wide QC light rig under /SEQR_QC

Grey everywhere on purpose. QC judges silhouettes, motion, popping and missing
assets, not lookdev, and RenderMan shaders would not draw in Storm anyway. One
binding on /Shot with strongerThanDescendants overrides every asset's material
without walking the stage. That matters on masters with thousands of prims.

Written with whichever pxr runs this (usd-core in METAL's Python). The layers
are plain .usda, so the separate usdrecord process reads them with its own USD.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

ROOT_PRIM = "/Shot"
CAMERA_SCOPE = "/Shot/Cameras"
#: METAL scope_rules.RETIMED_SUFFIX: the retime tool's camera duplicate.
RETIMED_SUFFIX = "_retimed"
GREY = (0.5, 0.5, 0.5)
ROUGHNESS = 0.5
#: Fixed rig, identical for every QC so dailies compare across shots and versions.
DOME_INTENSITY = 0.4
KEY_INTENSITY = 2.5
KEY_ROTATE = (-45.0, 35.0, 0.0)


def _f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def _next_f32_up(value: float) -> float:
    bits = struct.unpack("<I", struct.pack("<f", value))[0]
    return struct.unpack("<f", struct.pack("<I", bits + 1))[0]     # positive floats only


def storm_height(width: int, h_aperture: float, v_aperture: float) -> int:
    """The image height usdrecord gives ``width``: UsdAppUtils' FrameRecorder takes
    GfCamera's float aspect (h / v) and truncates float(width) / aspect to an int.
    bpa_1580 (33.1978 x 18.669 mm) at 1920 wide is 1079, not 1080 (2026-10-05)."""
    aspect = _f32(_f32(h_aperture) / _f32(v_aperture))
    return max(1, int(_f32(_f32(width) / aspect)))


def conform_vertical_aperture(h_aperture: float, width: int, height: int) -> float:
    """The vertical aperture (float, as USD stores it) at which ``storm_height`` is
    exactly ``height``. Starts at h * height / width and steps up by one float ulp
    until the truncation lands; the framing moves by far less than a pixel."""
    v = _f32(h_aperture * height / width)
    for _ in range(64):
        if storm_height(width, h_aperture, v) >= height:
            return v
        v = _next_f32_up(v)
    raise QCStageError(f"Cannot conform aperture {h_aperture} to {width}x{height}")


class QCStageError(RuntimeError):
    """The master cannot be turned into a QC stage."""


@dataclass(frozen=True)
class QCStage:
    path: Path
    camera: str
    master: str
    camera_source: str = "unknown"       # "anim <variant> v###" | "layout" | layer name
    camera_samples: tuple = ()           # ({frame, focal, translate}, ...) at key frames


def camera_source(layer_identifiers: list[str]) -> str:
    """Where the camera's strongest opinion comes from, for the daily's burn-in.

    ``layer_identifiers`` are the camera prim stack's layers, strongest first.
    The caller leaves out the QC's own override layer (it may conform the
    camera's aperture), so the first layer under ``/publish/animation/`` or
    ``/publish/layout/`` decides.
    """
    import re  # noqa: PLC0415

    for ident in layer_identifiers:
        path = ident.replace("\\", "/")
        anim = (re.search(r"/publish/animation/([^/]+)/(v\d{3,})/", path)
                or re.search(r"/animation/release/([^/]+)/(v\d{3,})/", path))
        if anim:
            return f"anim {anim.group(1)} {anim.group(2)}"
        if "/publish/layout/" in path:
            return "layout"
    return Path(layer_identifiers[0]).name if layer_identifiers else "unknown"


def pick_camera(camera_paths: list[str], shot: str) -> str:
    """The only camera, else the one whose name contains the shot. Never guesses.

    Same rule as seqr.houdini.bridge.pick_camera (that one runs inside Houdini,
    this one in METAL's Python). Camera names are not a convention:
    SPG_4541_cam, bpa_1500_lyt_cam.
    """
    if not camera_paths:
        raise QCStageError(f"No camera under {CAMERA_SCOPE} in {shot}'s master")
    # A retimed shot: the retimed camera always wins (decided 2026-10-01). METAL
    # authors it over the original's prim, but a release that kept the _retimed
    # name still sits beside the original, so prefer it here too.
    retimed = [p for p in camera_paths if p.rsplit("/", 1)[-1].endswith(RETIMED_SUFFIX)]
    camera_paths = retimed or camera_paths
    if len(camera_paths) == 1:
        return camera_paths[0]
    named = [p for p in camera_paths if shot and shot in p.rsplit("/", 1)[-1]]
    if len(named) == 1:
        return named[0]
    raise QCStageError(f"{len(camera_paths)} cameras under {CAMERA_SCOPE}, none uniquely names {shot}: {camera_paths}")


def build_qc_stage(master: Path | str, out_dir: Path | str, name: str, shot: str,
                   frame_range: tuple[int, int] | None = None,
                   resolution: tuple[int, int] | None = None) -> QCStage:
    """Write {name}.usda + {name}_overrides.usda in ``out_dir``; return the camera to render.

    With ``resolution`` (width, height) the overrides layer also conforms the
    camera's vertical aperture, because usdrecord takes only a width and derives
    the height from the camera (``conform_camera``).
    """
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, UsdShade  # noqa: PLC0415

    master = str(master).replace("\\", "/")
    if not Path(master).is_file():
        raise QCStageError(f"Master does not exist: {master}")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    root_path = out / f"{name}.usda"
    ovr_path = out / f"{name}_overrides.usda"
    for stale in (root_path, ovr_path):
        if stale.exists():
            stale.unlink()

    overrides = Sdf.Layer.CreateNew(str(ovr_path))
    stage = Usd.Stage.CreateNew(str(root_path))
    stage.GetRootLayer().subLayerPaths.append(ovr_path.name)
    stage.GetRootLayer().subLayerPaths.append(master)
    if not stage.GetPrimAtPath(ROOT_PRIM):
        raise QCStageError(f"{master} has no {ROOT_PRIM}")

    stage.SetEditTarget(overrides)
    material = UsdShade.Material.Define(stage, "/SEQR_QC/Grey")
    shader = UsdShade.Shader.Define(stage, "/SEQR_QC/Grey/surface")
    shader.CreateIdAttr("UsdPreviewSurface")
    shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*GREY))
    shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(ROUGHNESS)
    material.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    UsdShade.MaterialBindingAPI.Apply(stage.OverridePrim(ROOT_PRIM)).Bind(
        material, UsdShade.Tokens.strongerThanDescendants)

    UsdLux.DomeLight.Define(stage, "/SEQR_QC/lights/dome").CreateIntensityAttr(DOME_INTENSITY)
    key = UsdLux.DistantLight.Define(stage, "/SEQR_QC/lights/key")
    key.CreateIntensityAttr(KEY_INTENSITY)
    UsdGeom.Xformable(key).AddRotateXYZOp().Set(Gf.Vec3f(*KEY_ROTATE))

    scope = stage.GetPrimAtPath(CAMERA_SCOPE)
    cameras = sorted(str(p.GetPath()) for p in Usd.PrimRange(scope) if p.GetTypeName() == "Camera") if scope else []
    camera = pick_camera(cameras, shot)
    if resolution:
        conform_camera(stage, camera, resolution, frame_range)

    overrides.Save()
    stage.GetRootLayer().Save()
    return QCStage(root_path, camera, master, *_describe_camera(stage, camera, frame_range))


def conform_camera(stage, camera: str, resolution: tuple[int, int],
                   frame_range: tuple[int, int] | None) -> None:
    """Author verticalAperture on the stage's edit target (the QC overrides layer)
    so usdrecord renders exactly ``resolution``. A stronger layer's opinion wins
    over the master's, default or time samples. An animated horizontal aperture
    gets a vertical sample per frame; the master is never written."""
    from pxr import Usd, UsdGeom  # noqa: PLC0415

    width, height = resolution
    cam = UsdGeom.Camera(stage.GetPrimAtPath(camera))
    h_attr, v_attr = cam.GetHorizontalApertureAttr(), cam.CreateVerticalApertureAttr()
    if h_attr.ValueMightBeTimeVarying():
        frames = range(frame_range[0], frame_range[1] + 1) if frame_range else h_attr.GetTimeSamples()
        for frame in frames:
            v_attr.Set(conform_vertical_aperture(h_attr.Get(frame), width, height), Usd.TimeCode(frame))
    else:
        v_attr.Set(conform_vertical_aperture(h_attr.Get(), width, height))


def _describe_camera(stage, camera: str, frame_range: tuple[int, int] | None) -> tuple[str, tuple]:
    """(source, samples): which publish the camera comes from, and its lens and
    position at first / middle / last frame, so two dailies can be compared by
    numbers rather than by eye (the bpa_1500 retime mismatch, 2026-10-01)."""
    from pxr import Usd, UsdGeom  # noqa: PLC0415

    prim = stage.GetPrimAtPath(camera)
    own = stage.GetEditTarget().GetLayer()      # the QC overrides: a conform is not a camera source
    specs = list(prim.GetPrimStack())
    # Release > Camera can author Xform /Shot/Cameras/{cam} with the Camera as a child.
    if str(prim.GetParent().GetPath()) != CAMERA_SCOPE:
        specs += list(prim.GetParent().GetPrimStack())
    layers = [spec.layer.identifier for spec in specs if spec.layer != own]
    samples = []
    if frame_range:
        first, last = frame_range
        for frame in sorted({first, (first + last) // 2, last}):
            lens = UsdGeom.Camera(prim).GetCamera(Usd.TimeCode(frame))
            t = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(Usd.TimeCode(frame)).ExtractTranslation()
            samples.append({"frame": frame, "focal": round(lens.focalLength, 3),
                            "translate": [round(v, 3) for v in t]})
    return camera_source(layers), tuple(samples)
