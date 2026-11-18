from __future__ import annotations

"""
jobs_utils.py — helpers for working with Metal jobs.

This module exposes a small, typed API to access the current job and common
paths. ``metal_api`` is the authority when it is importable: it is METAL's own
read-only SDK and resolves the job the same way METAL does (JOB_PATH env var,
then JOB_INFO in env.json), so a tool never has to re-implement the layout
parsing. METAL puts metal_api on PYTHONPATH when it launches a DCC.

When metal_api is not importable — a Maya started outside METAL, a machine with
no METAL checkout — resolution falls back to parsing the environment variables
below directly, so every existing caller keeps working.

Expected env vars (examples shown in comments):

    JOB_PATH        = Q:/METAL/projects/A-Lib/Production/Shots/TEST/TAFR_1280/animation
    PRODUCTION_PATH = Q:/METAL/projects/A-Lib/Production

Derived:

    ASSETS_PATH     = {PRODUCTION_PATH}/Assets
    SHOTS_PATH      = {PRODUCTION_PATH}/Shots

JOB_PATH variants
-----------------
Shots:  .../Production/Shots/<sequence>/<shot>/<department>
            -> sequence='TEST', shot='TAFR_1280', asset=None,        department='animation'

Assets: .../Production/Assets/<asset>/<department>
            -> sequence=None,   shot=None,         asset='charHero', department='modelling'
"""

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

#: Import roots probed for the metal_api package when a plain ``import
#: metal_api`` fails. METAL exports METAL_API_PATH on PYTHONPATH at DCC launch,
#: so these only matter for a DCC or script started outside METAL. Mirrors
#: env.json's METAL_API_PATH / DEV_METAL_API_PATH.
_METAL_API_ROOTS = (
    "Q:/METAL/api",
    "D:/ZBU_DEV/METAL",
)


@dataclass(frozen=True)
class MetalJob:
    """Container for resolved Metal job paths and identifiers."""

    production_path: Path
    job_path: Path
    assets_path: Path
    shots_path: Path

    # Parsed identifiers (best-effort from JOB_PATH)
    show:       Optional[str] = None
    sequence:   Optional[str] = None  # Shots only: sequence code  (e.g. TEST)
    shot:       Optional[str] = None  # Shots only: shot code       (e.g. TAFR_1280)
    asset:      Optional[str] = None  # Assets only: asset name     (e.g. charHero)
    department: Optional[str] = None  # Both: leaf department folder (e.g. animation / modelling)


def _require_env(name: str) -> str:
    """Return environment variable or raise a clear error."""
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Metal environment variable '{name}' is not set or empty.")
    return value


def import_metal_api():
    """Return the ``metal_api`` module, or None when it is not importable.

    Never raises: a missing metal_api degrades a tool to the environment-
    variable fallback below rather than blocking it.
    """
    try:
        import metal_api  # noqa: PLC0415
        return metal_api
    except ImportError:
        pass
    # METAL_API_PATH is read here rather than at import time so a DCC that sets
    # it after this module loads is still honoured.
    roots = (os.environ.get("METAL_API_PATH"),) + _METAL_API_ROOTS
    for root in roots:
        if root and (Path(root) / "metal_api" / "__init__.py").exists():
            if str(root) not in sys.path:
                sys.path.insert(0, str(root))
            try:
                import metal_api  # noqa: PLC0415
                return metal_api
            except ImportError:
                continue
    return None


def _resolved(path) -> Path:
    """Path.resolve() that tolerates an offline share or a missing folder."""
    path = Path(str(path))
    try:
        return path.resolve()
    except OSError:
        return path


def _parse_job_identifiers(
    job_path: Path, production_path: Path
) -> tuple[Optional[str], Optional[str], Optional[str], Optional[str], Optional[str]]:
    """
    Best-effort parsing of show / sequence / shot / asset / department from JOB_PATH.

    Shots example:
        PRODUCTION_PATH = Q:/METAL/projects/A-Lib/Production
        JOB_PATH        = .../Production/Shots/TEST/TAFR_1280/animation
        -> show='A-Lib', sequence='TEST', shot='TAFR_1280', asset=None, department='animation'

    Assets example:
        JOB_PATH        = .../Production/Assets/charHero/modelling
        -> show='A-Lib', sequence=None, shot=None, asset='charHero', department='modelling'

    Returns:
        (show, sequence, shot, asset, department)
    """
    # --- show from PRODUCTION_PATH: .../projects/<show>/Production ---------------
    show: Optional[str] = None
    prod_parts = production_path.parts
    if "projects" in prod_parts:
        idx = prod_parts.index("projects")
        if idx + 1 < len(prod_parts):
            show = prod_parts[idx + 1]

    # --- relative path from production root --------------------------------------
    try:
        rel = job_path.relative_to(production_path)
    except ValueError:
        # JOB_PATH is not under PRODUCTION_PATH — best-effort fallback
        parts = job_path.parts
        if not show and "projects" in parts:
            show = parts[parts.index("projects") + 1]
        return show, None, None, None, parts[-1] if parts else None

    rel_parts = rel.parts  # e.g. ("Shots", "TEST", "TAFR_1280", "animation")
                           #   or ("Assets", "charHero", "modelling")
    if not rel_parts:
        return show, None, None, None, None

    context = rel_parts[0]  # "Shots" or "Assets" (or anything else)

    if context == "Assets":
        # Assets/<asset>/<department>
        asset      = rel_parts[1] if len(rel_parts) >= 2 else None
        department = rel_parts[2] if len(rel_parts) >= 3 else None
        return show, None, None, asset, department

    if context == "Shots":
        # Shots/<sequence>/<shot>/<department>
        sequence   = rel_parts[1] if len(rel_parts) >= 2 else None
        shot       = rel_parts[2] if len(rel_parts) >= 3 else None
        department = rel_parts[3] if len(rel_parts) >= 4 else None
        return show, sequence, shot, None, department

    # Unknown top-level folder — surface what we can
    department = rel_parts[-1] if len(rel_parts) >= 2 else None
    return show, None, None, None, department


def _job_from_metal_api() -> Optional[MetalJob]:
    """Resolve the job through METAL's own SDK, or None when it cannot.

    metal_api resolves JOB_PATH first and JOB_INFO in env.json second, so this
    also finds the job for a Maya that was started outside METAL on a machine
    where a job is selected — something the env-var path cannot do.
    """
    api = import_metal_api()
    if api is None:
        return None
    try:
        ctx = api.current_job()
    except Exception:
        # No job selected, or a job path that does not match the production
        # layout. Either way, fall through to the env-var reading below.
        return None

    job_path = _resolved(ctx.job_path)
    production_path = _resolved(
        ctx.production_path if ctx.production_path else job_path.parent
    )

    return MetalJob(
        production_path=production_path,
        job_path=job_path,
        assets_path=production_path / "Assets",
        shots_path=production_path / "Shots",
        show=ctx.show,
        sequence=ctx.sequence,
        shot=ctx.shot,
        asset=ctx.asset,
        department=ctx.department,
    )


def _job_from_env() -> MetalJob:
    """Resolve the job by parsing PRODUCTION_PATH / JOB_PATH directly."""
    production_path = Path(_require_env("PRODUCTION_PATH")).resolve()
    job_path        = Path(_require_env("JOB_PATH")).resolve()

    assets_path = production_path / "Assets"
    shots_path  = production_path / "Shots"

    show, sequence, shot, asset, department = _parse_job_identifiers(job_path, production_path)

    return MetalJob(
        production_path=production_path,
        job_path=job_path,
        assets_path=assets_path,
        shots_path=shots_path,
        show=show,
        sequence=sequence,
        shot=shot,
        asset=asset,
        department=department,
    )


def get_current_job() -> MetalJob:
    """
    Resolve the current Metal job.

    metal_api is asked first and is authoritative; parsing PRODUCTION_PATH /
    JOB_PATH is the fallback for a machine where metal_api is not importable.

    Returns a `MetalJob` dataclass with:
        - production_path, job_path, assets_path, shots_path
        - show / department          (both Shots and Assets contexts)
        - sequence / shot            (Shots context only; None for Assets)
        - asset                      (Assets context only; None for Shots)

    Raises:
        RuntimeError: no job could be resolved from either source.
    """
    job = _job_from_metal_api()
    if job is not None:
        return job
    return _job_from_env()


def get_job_paths() -> dict[str, str]:
    """
    Convenience wrapper that returns the key Metal paths as strings.

    Useful for UI code or callers that don't need the full dataclass.
    """
    job = get_current_job()
    return {
        "PRODUCTION_PATH": str(job.production_path),
        "JOB_PATH":        str(job.job_path),
        "ASSETS_PATH":     str(job.assets_path),
        "SHOTS_PATH":      str(job.shots_path),
    }
