"""
paths.py — path resolution for env assembly publishing.

Qt-free and Maya-free: importable from a DCC, a test, or a headless script.

Layout this module encodes (see PIPELINETOOLS/CLAUDE.md and the pipeline rules):

    {ASSETS_PATH}/{prop}/publish/master/{prop}_master.usda      <- what an assembly references
    {ASSETS_PATH}/{env}/env/release/{variant}/v###/{env}_env.usda   <- what an assembly publishes to
    {ASSETS_PATH}/{env}/env/release/{variant}/v###/{env}_env.json   <- sidecar manifest

The published assembly matches the format authored by METAL's EnvX plugin so the
two tools read and write one interchangeable format.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import List, Optional

# Department folder env assemblies are released under, and the filename stem
# suffix. Both are fixed by the EnvX format — do not parameterise them without
# updating EnvX in step.
ASSEMBLY_DEPARTMENT = "env"
ASSEMBLY_SUFFIX = "_env"

# The pipeline's first variant. Mirrors MetalReleaseWindow's behaviour when a
# release folder has no variants yet.
FIRST_VARIANT = "AvA"

_VERSION_RE = re.compile(r"^v(\d{3})$")


def master_usda_for(assets_path, asset: str) -> Path:
    """Return the master USD path for an asset (may not exist)."""
    return Path(assets_path) / asset / "publish" / "master" / f"{asset}_master.usda"


def assembly_release_root(assets_path, asset: str) -> Path:
    """Return {assets_path}/{asset}/env/release — the variant container."""
    return Path(assets_path) / asset / ASSEMBLY_DEPARTMENT / "release"


def assembly_release_dir(assets_path, asset: str, variant: str) -> Path:
    """Return {assets_path}/{asset}/env/release/{variant}."""
    return assembly_release_root(assets_path, asset) / variant


def assembly_file_name(asset: str) -> str:
    """Return the assembly USD filename for an asset, e.g. envColosseum_env.usda."""
    return f"{asset}{ASSEMBLY_SUFFIX}.usda"


def assembly_json_name(asset: str) -> str:
    """Return the sidecar manifest filename, e.g. envColosseum_env.json."""
    return f"{asset}{ASSEMBLY_SUFFIX}.json"


def list_variants(assets_path, asset: str) -> List[str]:
    """Return released assembly variant names, sorted.

    'master' is excluded — it is a publish-side folder, not an artist variant.
    Returns an empty list when nothing has been released yet; callers should
    fall back to FIRST_VARIANT.
    """
    root = assembly_release_root(assets_path, asset)
    if not root.is_dir():
        return []
    return sorted(
        d.name for d in root.iterdir()
        if d.is_dir() and d.name.lower() != "master"
    )


def _version_number(name: str) -> Optional[int]:
    match = _VERSION_RE.match(name)
    return int(match.group(1)) if match else None


def latest_version_dir(variant_dir) -> Optional[Path]:
    """Return the highest-numbered v### folder under variant_dir, or None."""
    variant_dir = Path(variant_dir)
    if not variant_dir.is_dir():
        return None
    versions = []
    for child in variant_dir.iterdir():
        if not child.is_dir():
            continue
        num = _version_number(child.name)
        if num is not None:
            versions.append((num, child))
    if not versions:
        return None
    return max(versions, key=lambda pair: pair[0])[1]


def next_version_dir(variant_dir, create: bool = True) -> Path:
    """Return the next v### folder under variant_dir.

    Deliberately max+1 rather than METAL's first-free scan: if a version folder
    is ever deleted, first-free would hand back a number that sorts *below*
    already-published work and make version ordering lie. max+1 never reuses.
    """
    variant_dir = Path(variant_dir)
    latest = latest_version_dir(variant_dir)
    next_num = (_version_number(latest.name) + 1) if latest else 1
    version_dir = variant_dir / f"v{next_num:03d}"
    if create:
        version_dir.mkdir(parents=True, exist_ok=True)
    return version_dir


def rebase_onto_assets(path, assets_path) -> Path:
    """Re-root a path under the canonical Assets directory.

    A path read back off a live Maya stage can arrive in a different *spelling*
    of the same location than the one resolved from PRODUCTION_PATH: a Windows
    mapped drive (``Q:\\METAL\\...``) and its UNC target
    (``\\\\server\\share\\METAL\\...``) name one directory but Windows treats
    them as different mounts, so os.path.relpath refuses to relate them.

    Rebasing on the shared ``Assets/<asset>/...`` tail puts both spellings on one
    root so a relative reference can be computed. Returns the path unchanged when
    no Assets segment is found — callers must not assume this always rewrites.
    """
    path = Path(path)
    assets_path = Path(assets_path)
    anchor = assets_path.name.lower()

    parts = path.parts
    # Search from the right: the master path ends .../Assets/<asset>/publish/...
    # and a show root could itself contain a folder named "Assets".
    for index in range(len(parts) - 1, -1, -1):
        if parts[index].lower() == anchor:
            tail = parts[index + 1:]
            if tail:
                return assets_path.joinpath(*tail)
            break
    return path


def usd_relpath(target, start_dir) -> str:
    """Return target relative to start_dir with forward slashes, for USD.

    USD requires forward slashes in asset paths even on Windows, and relative
    asset paths resolve against the layer that contains them — which is why the
    assembly stores relative references to sibling assets rather than absolute
    Q: paths that break the moment a show is moved or mirrored locally.

    Falls back to the absolute path when the two cannot be related at all
    (genuinely different volumes). An absolute reference still composes, so a
    publish is never blocked by this — but callers that can normalise the inputs
    first (see rebase_onto_assets) should, because absolute Q: paths are exactly
    what the relative form exists to avoid.
    """
    try:
        rel = os.path.relpath(str(target), str(start_dir))
    except ValueError:
        return str(target).replace("\\", "/")
    return rel.replace("\\", "/")


def resolve_usd_relpath(asset_path: str, layer_dir) -> Path:
    """Resolve a USD asset path found in a layer back to an absolute path."""
    if os.path.isabs(asset_path):
        return Path(os.path.normpath(asset_path))
    return Path(os.path.normpath(os.path.join(str(layer_dir), asset_path)))
