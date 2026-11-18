"""manifest_reader.py — read ``seqr_manifest.json`` from inside Houdini.

A deliberate, small duplicate of the read half of ``seqr.core.manifest``:
Houdini-side code must not import ``seqr.core``. Parms evaluate this on every
cook, so reads are cached by (path, mtime, size). A changed file is re-read and
a missing one is never cached.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

SCHEMA = 1

#: The Houdini context option that plays the part of Katana's ``shot`` GSV.
CONTEXT_OPTION = "shot"

#: Where the sequence hip sits relative to the manifest:
#:   _seq/lighting/work/houdini/{seq}_lighting_v###.hip
#:   _seq/lighting/publish/seqr/seqr_manifest.json
HIP_TO_MANIFEST = Path("..") / ".." / "publish" / "seqr" / "seqr_manifest.json"

_cache: dict = {}


class ManifestUnavailable(RuntimeError):
    """No readable manifest of the expected schema."""


def manifest_path(hip_path: str | None, override: str = "", environ: dict | None = None) -> Path | None:
    """Resolve the manifest: node override, then ``SEQR_MANIFEST``, then hip-relative."""
    env = os.environ if environ is None else environ
    for candidate in (override, env.get("SEQR_MANIFEST", "")):
        if candidate and str(candidate).strip():
            return Path(str(candidate).strip())
    if hip_path:
        return (Path(hip_path).parent / HIP_TO_MANIFEST).resolve()
    return None


def load(path: Path | str) -> dict:
    target = Path(path)
    try:
        stat = target.stat()
    except OSError as exc:
        _cache.pop(str(target), None)
        raise ManifestUnavailable(f"No SEQR manifest at {target}") from exc
    key = (stat.st_mtime_ns, stat.st_size)
    cached = _cache.get(str(target))
    if cached and cached[0] == key:
        return cached[1]
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ManifestUnavailable(f"Unreadable SEQR manifest {target}: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ManifestUnavailable(f"SEQR manifest {target} is not schema {SCHEMA}")
    _cache[str(target)] = (key, data)
    return data


def shot_names(data: dict) -> list[str]:
    shots = data.get("shots", {})
    return sorted(shots, key=lambda n: shots[n].get("cut_order", 0))


def shot_entry(data: dict, shot: str) -> dict:
    try:
        return data["shots"][shot]
    except KeyError:
        raise ManifestUnavailable(
            f"Shot {shot!r} is not in the SEQR manifest for {data.get('sequence')}") from None
