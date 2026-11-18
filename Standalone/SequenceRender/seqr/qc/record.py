"""record.py — render the QC stage with Hydra Storm (usdrecord).

usdrecord comes from METAL's own USD build (env.json USD_PATH, normally
C:/METAL/TOOLS/USD), the same one METAL's asset turntables use (usdRender.py).
It runs in a **clean environment**: any other pxr on PYTHONPATH (usd-core in the
calling Python, Houdini's) shadows the build's UsdAppUtils and Storm plugins, so
PYTHONPATH, PATH and PXR_PLUGINPATH_NAME are rebuilt from the USD root alone.

Storm needs an OpenGL context: a desktop session with a GPU. That is today's QC
host (the publishing artist's machine). A farm worker run as a service has none
(docs/PLAN.md 8.6).
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Callable

DEFAULT_USD_ROOT = Path("C:/METAL/TOOLS/USD")
DEFAULT_WIDTH = 1280
_STRIP = ("PYTHONPATH", "PYTHONHOME")
_USD_CORE_DIR = r"site-packages\pxr"


class RecordError(RuntimeError):
    """usdrecord failed, or wrote fewer frames than asked."""


def usd_env(usd_root: Path, base_env: dict) -> dict:
    """``base_env`` with only this USD build's paths for Python, DLLs and plugins.

    Importing usd-core (which METAL does before calling the QC) sets
    PXR_USD_WINDOWS_DLL_PATH and prepends ``site-packages/pxr`` to PATH. A child
    inheriting either loads usd-core's DLLs under this build's _tf.pyd and dies
    with "DLL load failed ... procedure could not be found" (measured 2026-10-01).
    So every PXR_* variable and every ``site-packages\pxr`` PATH entry goes, and the
    DLL path is pointed at this build explicitly.
    """
    root = Path(usd_root)
    env = {k: v for k, v in base_env.items()
           if k.upper() not in _STRIP and not k.upper().startswith("PXR_")}
    kept = [e for e in base_env.get("PATH", "").split(os.pathsep)
            if e and not e.replace("/", "\\").rstrip("\\").lower().endswith(_USD_CORE_DIR)]
    dll_dirs = [str(root / "bin"), str(root / "lib")]
    env["PYTHONPATH"] = str(root / "lib" / "python")
    env["PXR_PLUGINPATH_NAME"] = str(root / "plugin" / "usd")
    env["PXR_USD_WINDOWS_DLL_PATH"] = os.pathsep.join(dll_dirs)
    env["PATH"] = os.pathsep.join(dll_dirs + kept)
    return env


def usdrecord_command(usd_root: Path, stage: Path, camera: str, frame_range: tuple[int, int],
                      out_pattern: Path, width: int = DEFAULT_WIDTH) -> list[str]:
    """argv for usdrecord. ``out_pattern`` uses #### for the frame number."""
    first, last = frame_range
    script = Path(usd_root) / "bin" / "usdrecord.cmd"
    return ["cmd", "/c", str(script),
            "--frames", f"{first}:{last}",
            "--camera", camera,
            "--imageWidth", str(width),
            str(stage), str(out_pattern)]          # Storm is usdrecord's default renderer


def expected_frames(out_pattern: Path, frame_range: tuple[int, int]) -> list[Path]:
    first, last = frame_range
    text = str(out_pattern)
    return [Path(text.replace("####", f"{f:04d}")) for f in range(first, last + 1)]


def record(stage: Path, camera: str, frame_range: tuple[int, int], out_pattern: Path,
           usd_root: Path = DEFAULT_USD_ROOT, width: int = DEFAULT_WIDTH,
           run: Callable = subprocess.run, base_env: dict | None = None, log=None) -> list[Path]:
    """Render every frame. Raises RecordError if usdrecord fails or any frame is missing."""
    argv = usdrecord_command(usd_root, stage, camera, frame_range, out_pattern, width)
    env = usd_env(usd_root, dict(os.environ) if base_env is None else base_env)
    Path(out_pattern).parent.mkdir(parents=True, exist_ok=True)
    result = run(argv, env=env, capture_output=True, text=True)
    if log is not None:
        log.write(f"$ {' '.join(argv)}\n{result.stdout or ''}{result.stderr or ''}\n")
    if result.returncode != 0:
        raise RecordError(f"usdrecord exited {result.returncode}: {(result.stderr or '').strip()[-800:]}")
    frames = expected_frames(out_pattern, frame_range)
    missing = [f.name for f in frames if not f.is_file()]
    if missing:
        raise RecordError(f"usdrecord wrote {len(frames) - len(missing)}/{len(frames)} frames; missing e.g. {missing[:3]}")
    return frames
