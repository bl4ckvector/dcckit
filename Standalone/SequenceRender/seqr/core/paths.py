"""paths.py — every path SEQR reads or writes, resolved in one place.

Two kinds of path live here:

* **Mirrors of METAL.** ``lighting_master_path``, ``lighting_contract_path`` and
  ``stage_layout_path`` repeat ``usdManager.dept_master_path`` /
  ``dept_contract_path`` / ``stage_layout_path``. A standalone tool cannot import
  ``metal``, so they are copies; ``tests/test_metal_contract.py`` fails if they
  drift from a METAL checkout.
* **SEQR's own files**, under ``Shots/{seq}/_seq/lighting/`` and each shot's
  ``lighting/publish/seqr/``.

Production root resolution order:

1. ``SEQR_ROOT`` environment variable (explicit override / tests)
2. ``metal_api.root_path()`` — METAL's ROOT_PATH -> B_ROOT_PATH fallback
3. ``ROOT_PATH`` environment variable
4. ``Q:/METAL`` (canonical share)
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

CANONICAL_ROOT = Path("Q:/METAL")

#: Sequence-level folder under ``Shots/{seq}/``. A leading underscore marks it as
#: "not a shot" for any folder scan.
SEQ_DIR_NAME = "_seq"
LIGHTING_DEPT = "lighting"

_METAL_API_ROOTS = (
    os.environ.get("METAL_API_PATH"),
    os.environ.get("DEV_METAL_API_PATH"),
    r"Q:\METAL\api",
    r"D:\ZBU_DEV\metal-ops\sdk",
)

_VERSION_RE = re.compile(r"v(\d{3,})")


# ---------------------------------------------------------------------------
# metal_api (optional)
# ---------------------------------------------------------------------------

def import_metal_api():
    """Return the metal_api module, or None when it cannot be found. Never raises."""
    try:
        import metal_api  # noqa: PLC0415
        return metal_api
    except ImportError:
        pass
    for root in _METAL_API_ROOTS:
        if root and (Path(root) / "metal_api" / "__init__.py").exists():
            if root not in sys.path:
                sys.path.insert(0, str(root))
            try:
                import metal_api  # noqa: PLC0415
                return metal_api
            except ImportError:
                continue
    return None


def metal_api_root() -> str | None:
    """The folder holding the ``metal_api`` package (for a child's PYTHONPATH)."""
    api = import_metal_api()
    if api is None or not getattr(api, "__file__", None):
        return None
    return usd_path_str(Path(api.__file__).resolve().parent.parent)


def production_root() -> Path:
    """Root folder holding ``projects/``."""
    override = os.environ.get("SEQR_ROOT")
    if override:
        return Path(override)
    api = import_metal_api()
    if api is not None:
        try:
            return Path(api.root_path())
        except (OSError, KeyError):
            pass
    env_root = os.environ.get("ROOT_PATH")
    return Path(env_root) if env_root else CANONICAL_ROOT


def folder_name(value: str, field: str) -> str:
    text = str(value or "").strip()
    if not text or any(sep in text for sep in "/\\") or text in (".", ".."):
        raise ValueError(f"{field} {value!r} is not a valid folder name")
    return text


# ---------------------------------------------------------------------------
# Production layout
# ---------------------------------------------------------------------------

def sequence_root(show: str, sequence: str, root: Path | str | None = None) -> Path:
    """``{root}/projects/{show}/Production/Shots/{seq}``."""
    base = Path(root) if root else production_root()
    return base / "projects" / folder_name(show, "show") / "Production" / "Shots" / folder_name(sequence, "sequence")


def shot_root(show: str, sequence: str, shot: str, root: Path | str | None = None) -> Path:
    """The shot entity folder — what METAL's usdManager calls ``shot_path``."""
    return sequence_root(show, sequence, root) / folder_name(shot, "shot")


def is_shot_folder(name: str) -> bool:
    """A folder under ``Shots/{seq}/`` is a shot unless it starts with ``_``."""
    return bool(name) and not name.startswith("_")


# ---- mirrors of metal/utils/usdManager.py ---------------------------------

def stage_layout_path(shot_path: Path | str) -> Path:
    shot = Path(shot_path)
    return shot / "publish" / "master" / "stage" / f"{shot.name}_stage_layout.usda"


def dept_master_path(shot_path: Path | str, dept: str) -> Path:
    """publish/master/{dept}/{shot}_{dept}.usda — usdManager.dept_master_path."""
    shot = Path(shot_path)
    return shot / "publish" / "master" / dept / f"{shot.name}_{dept}.usda"


def lighting_master_path(shot_path: Path | str) -> Path:
    return dept_master_path(shot_path, LIGHTING_DEPT)


def lighting_contract_path(shot_path: Path | str) -> Path:
    shot = Path(shot_path)
    return shot / "publish" / "master" / LIGHTING_DEPT / f"{shot.name}_{LIGHTING_DEPT}_contract.json"


# ---- SEQR's own files -----------------------------------------------------

def seq_lighting_dir(show: str, sequence: str, root: Path | str | None = None) -> Path:
    return sequence_root(show, sequence, root) / SEQ_DIR_NAME / LIGHTING_DEPT


def manifest_path(show: str, sequence: str, root: Path | str | None = None) -> Path:
    return seq_lighting_dir(show, sequence, root) / "publish" / "seqr" / "seqr_manifest.json"


def manifest_archive_dir(show: str, sequence: str, root: Path | str | None = None) -> Path:
    return manifest_path(show, sequence, root).parent / "manifests"


def seq_hip_dir(show: str, sequence: str, root: Path | str | None = None) -> Path:
    return seq_lighting_dir(show, sequence, root) / "work" / "houdini"


def seq_hip_versions(show: str, sequence: str, root: Path | str | None = None) -> dict[int, Path]:
    """``{seq}_lighting_v###.hip`` files in the sequence hip folder, keyed by version."""
    folder = seq_hip_dir(show, sequence, root)
    pattern = re.compile(rf"{re.escape(folder_name(sequence, 'sequence'))}_lighting_v(\d{{3,}})\.hip", re.IGNORECASE)
    try:
        entries = list(folder.iterdir())
    except OSError:
        return {}
    found = {}
    for entry in entries:
        match = pattern.fullmatch(entry.name)
        if match and entry.is_file():
            found[int(match.group(1))] = entry
    return found


def latest_seq_hip(show: str, sequence: str, root: Path | str | None = None) -> Path | None:
    versions = seq_hip_versions(show, sequence, root)
    return versions[max(versions)] if versions else None


def shot_render_root(shot_path: Path | str) -> Path:
    """``{shot}/lighting/publish/seqr`` — holds one ``v###`` folder per render."""
    return Path(shot_path) / LIGHTING_DEPT / "publish" / "seqr"


def render_version_dir(shot_path: Path | str, version: int) -> Path:
    return shot_render_root(shot_path) / format_version(version)


def render_usd_path(shot_path: Path | str, version: int) -> Path:
    shot = Path(shot_path)
    return render_version_dir(shot, version) / f"{shot.name}_render_{format_version(version)}.usd"


def pass_output_pattern(shot_path: Path | str, version: int, render_pass: str) -> Path:
    """EXR pattern for one pass, with husk's ``$F4`` frame token."""
    shot = Path(shot_path)
    v = format_version(version)
    name = folder_name(render_pass, "pass")
    return render_version_dir(shot, version) / name / f"{shot.name}_{name}_{v}.$F4.exr"


# ---------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------

def next_file_version(folder: Path | str, prefix: str, suffix: str) -> int:
    """Next N for files named ``{prefix}v{N:03d}{suffix}`` in ``folder``. Missing folder -> 1."""
    pattern = re.compile(rf"{re.escape(prefix)}v(\d{{3,}}){re.escape(suffix)}")
    try:
        names = [e.name for e in Path(folder).iterdir() if e.is_file()]
    except OSError:
        return 1
    found = [int(m.group(1)) for m in (pattern.fullmatch(n) for n in names) if m]
    return max(found) + 1 if found else 1


def format_version(version: int) -> str:
    if version < 1:
        raise ValueError(f"version must be >= 1, got {version}")
    return f"v{version:03d}"


def existing_versions(folder: Path | str) -> list[int]:
    """Numeric ``v###`` subfolders of ``folder``, sorted. Missing folder -> []."""
    try:
        entries = list(Path(folder).iterdir())
    except OSError:
        return []
    found = []
    for entry in entries:
        match = _VERSION_RE.fullmatch(entry.name)
        if match and entry.is_dir():
            found.append(int(match.group(1)))
    return sorted(found)


def next_version(folder: Path | str) -> int:
    versions = existing_versions(folder)
    return versions[-1] + 1 if versions else 1


def usd_path_str(path: Path | str) -> str:
    """Forward-slash form, for USD and for files Houdini reads."""
    return str(path).replace("\\", "/")
