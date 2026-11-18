"""manifest.py — build, write and read ``seqr_manifest.json``.

The manifest is the one contract between SEQR and Houdini. METAL-side data
(shot list, frame ranges, lighting master paths, master status) is resolved
here, so the Houdini HDAs read only JSON and never need ``metal_api``.

``build_manifest`` is pure: rows in, dict out. Only ``write_manifest`` touches
disk, and it writes atomically so Houdini never reads a half-written file.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable

from . import paths
from .status import MasterStatus, master_status

SCHEMA = 1
DEFAULT_RENDERER = "karma"
DEFAULT_PASSES = ("beauty",)

_RES_RE = re.compile(r"^\s*(\d+)\s*[xX*, ]\s*(\d+)\s*$")


class ManifestError(ValueError):
    """The manifest file is missing, unreadable, or from an unknown schema."""


def parse_resolution(value: object) -> tuple[int, int] | None:
    """``"2048x858"``, ``"2048 858"`` or ``[2048, 858]`` -> ``(2048, 858)``; else None."""
    if isinstance(value, (list, tuple)) and len(value) == 2:
        try:
            w, h = int(value[0]), int(value[1])
        except (TypeError, ValueError):
            return None
    elif isinstance(value, str):
        match = _RES_RE.match(value)
        if not match:
            return None
        w, h = int(match.group(1)), int(match.group(2))
    else:
        return None
    return (w, h) if w > 0 and h > 0 else None


def _frame_range(row: dict) -> list[int] | None:
    try:
        first, last = int(row["cut_in"]), int(row["cut_out"])
    except (KeyError, TypeError, ValueError):
        return None
    return [first, last] if last >= first else None


def build_shot_entry(
    row: dict,
    shot_path: Path,
    cut_order: int,
    *,
    default_resolution: tuple[int, int] | None,
    status_fn: Callable[[Path], MasterStatus],
    previous: dict | None,
) -> dict:
    """One shot's manifest entry. ``previous`` carries the artist's ``enabled`` toggle."""
    frame_range = _frame_range(row)
    status = status_fn(shot_path)
    resolution = parse_resolution(row.get("resolution")) or default_resolution

    # problems block the render; warnings only inform. A missing resolution is a
    # warning: the hip's Render Settings carry one, the manifest value only overrides.
    problems = []
    if frame_range is None:
        problems.append("no frame range (cut_in/cut_out)")
    if not status.renderable:
        problems.append("no lighting master")
    warnings = [] if resolution is not None else ["no resolution (hip Render Settings decide)"]

    wanted = True if previous is None else bool(previous.get("enabled", True))
    return {
        "cut_order": cut_order,
        "frame_range": frame_range,
        "resolution": list(resolution) if resolution else None,
        "shot_path": paths.usd_path_str(shot_path),
        "lighting_master": paths.usd_path_str(paths.lighting_master_path(shot_path)),
        "master_status": status.value,
        "enabled": wanted and not problems,
        "problems": problems,
        "warnings": warnings,
    }


def build_manifest(
    show: str,
    sequence: str,
    shot_rows: Iterable[dict],
    *,
    root: Path | str | None = None,
    passes: Iterable[str] = DEFAULT_PASSES,
    renderer: str = DEFAULT_RENDERER,
    default_resolution: tuple[int, int] | None = None,
    status_fn: Callable[[Path], MasterStatus] = master_status,
    previous: dict | None = None,
    now: datetime | None = None,
) -> dict:
    """Build the manifest dict for one sequence.

    ``shot_rows`` are ``metal_api.get_shots(show, sequence)`` rows. Cut order is
    shot-name order: the project DB has no cut-order field, and shot names are
    ``SEQ_####``, which sorts in cut order.
    """
    pass_list = [paths.folder_name(p, "pass") for p in passes]
    if not pass_list:
        raise ValueError("at least one render pass is required")
    if len(set(pass_list)) != len(pass_list):
        raise ValueError(f"duplicate render passes: {pass_list}")

    prev_shots = (previous or {}).get("shots", {})
    rows = sorted(
        (r for r in shot_rows if paths.is_shot_folder(str(r.get("name") or ""))),
        key=lambda r: str(r["name"]).lower(),
    )
    shots = {}
    for order, row in enumerate(rows):
        name = str(row["name"])
        shot_path = paths.shot_root(show, sequence, name, root)
        shots[name] = build_shot_entry(
            row, shot_path, order,
            default_resolution=default_resolution,
            status_fn=status_fn,
            previous=prev_shots.get(name),
        )
    return {
        "schema": SCHEMA,
        "show": show,
        "sequence": sequence,
        "built_at": (now or datetime.now()).isoformat(timespec="seconds"),
        "renderer": renderer,
        "passes": pass_list,
        "shots": shots,
    }


def write_manifest(manifest: dict, path: Path | str) -> Path:
    """Write atomically: temp file in the same folder, then ``os.replace``."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".seqr_", suffix=".json", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(manifest, handle, indent=2, ensure_ascii=True)
            handle.write("\n")
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return target


def load_manifest(path: Path | str) -> dict:
    target = Path(path)
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ManifestError(f"No SEQR manifest at {target}") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise ManifestError(f"Unreadable SEQR manifest {target}: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ManifestError(
            f"SEQR manifest {target} has schema {data.get('schema') if isinstance(data, dict) else None!r}, "
            f"expected {SCHEMA}"
        )
    return data


def enabled_shots(manifest: dict) -> list[str]:
    """Shot names that will render, in cut order."""
    shots = manifest.get("shots", {})
    return sorted((n for n, s in shots.items() if s.get("enabled")), key=lambda n: shots[n]["cut_order"])
