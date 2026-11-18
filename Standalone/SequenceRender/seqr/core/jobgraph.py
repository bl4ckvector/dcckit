"""jobgraph.py — the Deadline job graph for one shot, as plain data.

Pure: no Deadline, no subprocess, no filesystem writes. ``seqr.farm.deadline``
submits what this returns.

    export (hython, 1 task)  ->  render/{pass} (husk, 1 frame per task)  x passes

Comp, daily and publish jobs join in phase 4 and hang off the render jobs.

Every job runs ``cmd.exe /c seqr/farm/houdini_run.bat <tool> <build> ...``,
the same CommandLine + cmd.exe pattern the studio's lighting jobs already use.
The wrapper picks the Houdini build **on the worker**: workers are artist
workstations with mixed 20.5 builds, so the submitter's absolute hython path
cannot be trusted.

Karma renders one frame per task. Frames are long, and single-frame tasks
survive the interruptions of an opportunistic farm and let frame-dependent
comp start frame by frame.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath

from . import paths

SUPPORTED_HOUDINI = "20.5"
KARMA_DELEGATE = "BRAY_HdKarma"
CMD_EXE = r"C:\Windows\System32\cmd.exe"
#: Where farm nodes find SEQR. Never the submitting machine's checkout, unless the
#: job is whitelisted to that machine (dev). SEQR_FARM_ROOT overrides it.
DEPLOYED_TOOL_ROOT = Path("Q:/METAL/tools/PIPELINETOOLS/Standalone/SequenceRender")
EXPORT_SCRIPT_REL = Path("seqr") / "houdini" / "export.py"
WRAPPER_REL = Path("seqr") / "farm" / "houdini_run.bat"
#: hython on this studio's licence server: the default request and "hescape" are
#: refused even with a Core licence free; "houdinicore" takes one (2026-10-01).
EXPORT_LICENSE_ENV = (("HOUDINI_SCRIPT_LICENSE", "houdinicore"),)

_HOUDINI_VERSION_RE = re.compile(r"Houdini\s+(\d+\.\d+)((?:\.\d+)?)", re.IGNORECASE)


def farm_tool_root(override: Path | str | None = None) -> Path:
    if override:
        return Path(override)
    root = os.environ.get("SEQR_FARM_ROOT")
    return Path(root) if root else DEPLOYED_TOOL_ROOT


def farm_export_script(tool_root: Path | str | None = None) -> Path:
    return farm_tool_root(tool_root) / EXPORT_SCRIPT_REL


class JobGraphError(ValueError):
    """The shot cannot be turned into farm jobs."""


@dataclass(frozen=True)
class HoudiniInstall:
    root: Path

    @property
    def build(self) -> str:
        """``20.5.522`` from ``.../Houdini 20.5.522``: the build the wrapper looks for first."""
        match = _HOUDINI_VERSION_RE.search(self.root.name)
        return match.group(1) + match.group(2) if match else SUPPORTED_HOUDINI

    @property
    def hython(self) -> Path:
        return self.root / "bin" / "hython.exe"

    @property
    def husk(self) -> Path:
        return self.root / "bin" / "husk.exe"


def houdini_install(houdini_path: Path | str) -> HoudiniInstall:
    """Validate an ``env.json`` HOUDINI_PATH as a Houdini 20.5 install folder."""
    root = Path(str(houdini_path))
    match = _HOUDINI_VERSION_RE.search(root.name)
    if not match or match.group(1) != SUPPORTED_HOUDINI:
        raise JobGraphError(
            f"SEQR supports Houdini {SUPPORTED_HOUDINI} only; HOUDINI_PATH is {root}"
        )
    return HoudiniInstall(root)


@dataclass(frozen=True)
class FarmSettings:
    """Where and how the jobs run.

    Defaults use the pools that exist today (2026-10-01): lighting renders go to
    ``lgt_houdini`` with group ``none``, and there are no limit groups yet. The
    designed routing (dept pools, capability groups, ``houdini_core`` / ``karma``
    limits) is the Deadline-integration plan that follows the first render.
    """
    pool: str = "lgt_houdini"
    export_group: str = "none"
    render_group: str = "none"
    priority: int = 50
    export_limits: tuple[str, ...] = ()
    render_limits: tuple[str, ...] = ()
    department: str = "lighting"
    #: Restrict every job to these workers (Deadline Whitelist). Empty = any.
    whitelist: tuple[str, ...] = ()
    #: Extra job environment, as (key, value) pairs; applied to every job.
    environment: tuple[tuple[str, str], ...] = ()
    #: Deadline frame list for the render jobs ("1001,1121,1241"); None = full range.
    render_frames: str | None = None
    #: SEQR root as the WORKER sees it; None = SEQR_FARM_ROOT or the Q: deploy.
    tool_root: str | None = None
    #: OCIO config handed to the wrapper, which uses it only where readable.
    ocio: str | None = "Q:/METAL/softwares/Frameworks/OCIO/aces_1.2/config.ocio"


@dataclass(frozen=True)
class Job:
    """One Deadline job. ``depends_on`` names other jobs' ``key`` in the same graph."""
    key: str
    job_info: dict
    plugin_info: dict
    depends_on: tuple[str, ...] = ()
    frame_dependent: bool = False
    outputs: tuple[str, ...] = field(default=())


def key_frames(frame_range: list[int], count: int = 3) -> str:
    """Evenly spaced test frames including first and last: [1001, 1241], 3 -> "1001,1121,1241"."""
    first, last = frame_range
    if count <= 1 or last == first:
        return str(first)
    step = (last - first) / (count - 1)
    frames = sorted({round(first + i * step) for i in range(count)})
    return ",".join(str(f) for f in frames)


def _job_info(name: str, batch: str, frames: str, group: str, limits: tuple[str, ...],
              farm: FarmSettings, extra: dict, environment: tuple) -> dict:
    info = {
        "Plugin": "CommandLine",
        "Name": name,
        "BatchName": batch,
        "Frames": frames,
        "ChunkSize": "1",
        "Pool": farm.pool,
        "Group": group,
        "Priority": str(farm.priority),
        "Department": farm.department,
        "LimitGroups": ",".join(limits),
    }
    if farm.whitelist:
        info["Whitelist"] = ",".join(farm.whitelist)
    for index, (key, value) in enumerate(sorted(extra.items())):
        info[f"ExtraInfoKeyValue{index}"] = f"{key}={value}"
    for index, (key, value) in enumerate(environment):
        info[f"EnvironmentKeyValue{index}"] = f"{key}={value}"
    return info


def _quote(arg: str) -> str:
    return f'"{arg}"' if " " in arg else arg


def _command(wrapper: Path, tool: str, build: str, args: list[str]) -> dict:
    """cmd.exe /c <wrapper> <tool> <build> args... (the lighting jobs' proven shape)."""
    parts = ["/c", _quote(str(PureWindowsPath(wrapper))), tool, build] + [_quote(a) for a in args]
    return {"Executable": CMD_EXE, "Arguments": " ".join(parts), "StartupDirectory": "C:\\", "Shell": "True"}


def build_shot_jobs(
    manifest: dict,
    shot: str,
    version: int,
    hip_path: Path | str,
    manifest_file: Path | str,
    houdini: HoudiniInstall,
    batch_id: str,
    farm: FarmSettings = FarmSettings(),
) -> list[Job]:
    """Export + one husk job per pass for ``shot`` at render ``version``."""
    entry = manifest.get("shots", {}).get(shot)
    if entry is None:
        raise JobGraphError(f"{shot} is not in the manifest for {manifest.get('sequence')}")
    if not entry.get("enabled"):
        reasons = ", ".join(entry.get("problems") or ["disabled by the artist"])
        raise JobGraphError(f"{shot} is not renderable: {reasons}")
    if manifest.get("renderer") != "karma":
        raise JobGraphError(f"renderer {manifest.get('renderer')!r} is not supported yet (Karma only)")

    root = farm_tool_root(farm.tool_root)
    wrapper = root / WRAPPER_REL
    shot_path = Path(entry["shot_path"])
    render_usd = paths.render_usd_path(shot_path, version)
    v = paths.format_version(version)
    passes = list(manifest["passes"])
    first = entry["frame_range"][0]
    extra = {"seqr_shot": shot, "seqr_version": v, "seqr_batch": batch_id}
    base_env = tuple(farm.environment) + ((("SEQR_OCIO", farm.ocio),) if farm.ocio else ())

    export = Job(
        key="export",
        job_info=_job_info(f"{shot} {v} export", batch_id, str(first),
                           farm.export_group, farm.export_limits, farm, extra,
                           base_env + EXPORT_LICENSE_ENV),
        plugin_info=_command(wrapper, "hython", houdini.build, [
            paths.usd_path_str(root / EXPORT_SCRIPT_REL),
            "--manifest", paths.usd_path_str(manifest_file),
            "--shot", shot,
            "--hip", paths.usd_path_str(hip_path),
            "--out", paths.usd_path_str(render_usd),
            "--passes", ",".join(passes),
        ]),
        outputs=(paths.usd_path_str(render_usd),),
    )

    frames = farm.render_frames or f"{entry['frame_range'][0]}-{entry['frame_range'][1]}"
    jobs = [export]
    for render_pass in passes:
        pattern = paths.usd_path_str(paths.pass_output_pattern(shot_path, version, render_pass))
        jobs.append(Job(
            key=f"render/{render_pass}",
            job_info=_job_info(f"{shot} {v} {render_pass}", batch_id, frames,
                               farm.render_group, farm.render_limits, farm,
                               {**extra, "seqr_pass": render_pass}, base_env),
            plugin_info=_command(wrapper, "husk", houdini.build, [
                "--renderer", KARMA_DELEGATE,
                "--settings", f"/Render/{render_pass}",
                "--frame", "<STARTFRAME>",
                "--frame-count", "1",
                "--output", pattern,
                paths.usd_path_str(render_usd),
            ]),
            depends_on=("export",),
            outputs=(pattern,),
        ))
    return jobs
