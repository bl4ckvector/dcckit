"""launch.py — open the sequence hip in Houdini 20.5 on a given shot.

METAL's own launcher (``metal_actions._build_houdini_env``) cannot be imported
from a standalone tool. This builds the **job variables** METAL's Houdini tools
read (JOB_PATH, SHOW, SEQUENCE, SHOT, DEPARTMENT, JOB, PRODUCTION_PATH, ...) and
relies on the ``Metal.json`` package METAL installs into the user's
``houdini20.5/packages`` for the rest of the bootstrap (456.py, ZHDA, shelves).
METALTOOLS is read back from that package file, so it always matches what
METAL installed.

Drift risk: if METAL adds a job variable its Houdini tools require, add it
here too. ``test_launch.py`` pins the current set.

SEQR adds two variables of its own:
    SEQR_SHOT      the shot ``seqr_shot_input`` starts on (sets the ``shot`` context option)
    SEQR_MANIFEST  the manifest the HDAs read
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Callable

from .core import jobgraph, paths

OCIO_CONFIG_20_5 = "Q:/METAL/softwares/Frameworks/OCIO/aces_1.2/config.ocio"
HOUDINI_PREFS_DIR = "houdini" + jobgraph.SUPPORTED_HOUDINI


def metal_package_path(home: Path | None = None) -> Path:
    base = home or Path(os.environ.get("USERPROFILE", Path.home()))
    return base / "Documents" / HOUDINI_PREFS_DIR / "packages" / "Metal.json"


def metal_tools_path(package_file: Path) -> str | None:
    """The ``path`` METAL wrote into Metal.json, or None when METAL never ran here."""
    try:
        return json.loads(package_file.read_text(encoding="utf-8")).get("path")
    except (OSError, ValueError, AttributeError):
        return None


def houdini_env(
    show: str,
    sequence: str,
    shot: str,
    manifest_file: Path,
    root: Path,
    base_env: dict,
    metal_tools: str | None,
    metal_api_root: str | None,
    extra: dict | None = None,
) -> dict:
    """The environment for a Houdini launched on ``shot``'s lighting job."""
    job = paths.shot_root(show, sequence, shot, root) / paths.LIGHTING_DEPT
    production = paths.sequence_root(show, sequence, root).parent.parent
    env = {k: v for k, v in base_env.items() if k not in ("PATH", "PYTHONPATH", "PXR_PLUGINPATH_NAME")}
    env.update({
        "JOB_PATH": paths.usd_path_str(job),
        "JOB": paths.usd_path_str(job),
        "PRODUCTION_PATH": str(production),
        "ROOT_PATH": str(root),
        "SHOW": show,
        "SEQUENCE": sequence,
        "SHOT": shot,
        "DEPARTMENT": paths.LIGHTING_DEPT,
        "OCIO": OCIO_CONFIG_20_5,
        "SEQR_SHOT": shot,
        "SEQR_MANIFEST": paths.usd_path_str(manifest_file),
    })
    if metal_tools:
        env["METALTOOLS"] = metal_tools
        env["PYTHONPATH"] = os.pathsep.join(
            p for p in (f"{metal_tools}/python3.10libs", metal_api_root) if p)
    elif metal_api_root:
        env["PYTHONPATH"] = metal_api_root
    env.update(extra or {})
    return env


def pipeline_vars(get_env) -> dict:
    """PIPELINETOOLS / ZHDA locations, resolved the way METAL's launcher does.

    ENVIRONMENT=dev switches to the DEV_ paths (metal_actions._resolve_pipelinetools_path).
    The SEQR HDAs find ``seqr.houdini.bridge`` through PIPELINETOOLS_PATH, and
    456.py reads ENVIRONMENT / DEV_ZHDA_PATH to pick the HDA release.
    """
    mode = str(get_env("ENVIRONMENT") or "rel").strip().lower()
    key = "DEV_PIPELINETOOLS_PATH" if mode == "dev" else "PIPELINETOOLS_PATH"
    values = {
        "ENVIRONMENT": mode,
        "PIPELINETOOLS_PATH": str(get_env(key) or "").replace("\\", "/"),
        "DEV_ZHDA_PATH": str(get_env("DEV_ZHDA_PATH") or "").replace("\\", "/"),
    }
    return {k: v for k, v in values.items() if v}


def houdini_executable(install: jobgraph.HoudiniInstall) -> Path:
    for name in ("houdinifx.exe", "houdini.exe"):
        candidate = install.root / "bin" / name
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"No houdinifx.exe or houdini.exe under {install.root / 'bin'}")


def launch_houdini(
    hip: Path,
    env: dict,
    install: jobgraph.HoudiniInstall,
    popen: Callable = subprocess.Popen,
) -> None:
    exe = houdini_executable(install)
    popen([str(exe), str(hip)], env=env, cwd=str(exe.parent))
