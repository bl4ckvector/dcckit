"""
paths.py — resolve the centralized per-show database location.

The FX naming database lives in the show's Data folder:

    {ROOT_PATH}/projects/{SHOW}/Data/fx_naming.db

Production root is resolved in this order:

1. ``FX_NAMING_ROOT`` environment variable (explicit override / tests)
2. ``metal_api.root_path()`` — METAL's own ROOT_PATH -> B_ROOT_PATH fallback
3. ``ROOT_PATH`` environment variable
4. ``Q:/METAL`` (canonical share path)

A full-path override is also honored: ``FX_NAMING_DB`` points straight at a
.db file and bypasses show resolution entirely.

metal_api is optional. It is the authority when importable (it reads the same
env.json METAL itself runs on), but this tool must still launch on a machine
without a METAL checkout — hence the fallback chain.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

#: Filename of the show database. Downstream tools hardcode this name, so
#: changing it is a breaking change for every consumer.
DB_FILENAME = "fx_naming.db"

#: Show-level folder holding centralized pipeline data.
DATA_DIR_NAME = "Data"

#: Studio-wide fallback vocabulary, used by any show that has no sheet yet.
#: Lives beside project_data.db in the studio data folder, and REPLACES the
#: hand-maintained naming_convention.json (see LEGACY_JSON_NAME).
DEFAULTS_FILENAME = "fx_naming_defaults.db"
STUDIO_DATA_DIR_NAME = "data"

#: Deprecated. The JSON the eFX publish HDA read before this tool existed; kept
#: only as an import source for ``defaults.migrate_legacy_json()``. Nothing reads
#: it at runtime any more.
LEGACY_JSON_NAME = "naming_convention.json"

CANONICAL_ROOT = Path("Q:/METAL")

_METAL_API_ROOTS = (
    os.environ.get("METAL_API_PATH"),
    r"Q:\METAL\tools\python",
    r"D:\ZBU_DEV\METAL",
)


# ---------------------------------------------------------------------------
# metal_api (optional)
# ---------------------------------------------------------------------------

def import_metal_api():
    """Return the metal_api module, or None when it is not installed.

    Never raises: a missing metal_api degrades the tool to manual show entry
    rather than blocking launch.
    """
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


# ---------------------------------------------------------------------------
# Root / show paths
# ---------------------------------------------------------------------------

def production_root() -> Path:
    """Production root containing the ``projects/`` tree."""
    override = os.environ.get("FX_NAMING_ROOT")
    if override:
        return Path(str(override).replace("\\", "/"))

    api = import_metal_api()
    if api is not None:
        try:
            return api.root_path()
        except (OSError, KeyError, FileNotFoundError):
            # No env.json on this machine, or a transient SMB error while
            # probing ROOT_PATH. Fall through rather than fail the launch.
            pass

    env_root = os.environ.get("ROOT_PATH")
    if env_root:
        return Path(str(env_root).replace("\\", "/"))
    return CANONICAL_ROOT


def show_data_dir(show: str, root: Path | str | None = None) -> Path:
    """``{root}/projects/{show}/Data`` — the centralized show data folder."""
    if not show or not str(show).strip():
        raise ValueError("show name is required to resolve the show Data folder")
    base = Path(str(root).replace("\\", "/")) if root else production_root()
    return base / "projects" / str(show).strip() / DATA_DIR_NAME


def database_path(show: str, root: Path | str | None = None) -> Path:
    """Full path to the show's FX naming database.

    ``FX_NAMING_DB`` overrides this completely (used by tests and by anyone
    pointing the tool at a local copy).
    """
    override = os.environ.get("FX_NAMING_DB")
    if override:
        return Path(str(override).replace("\\", "/"))
    return show_data_dir(show, root) / DB_FILENAME


def studio_data_dir(root: Path | str | None = None) -> Path:
    """``{root}/data`` — the studio-wide data folder (holds project_data.db)."""
    base = Path(str(root).replace("\\", "/")) if root else production_root()
    return base / STUDIO_DATA_DIR_NAME


def defaults_database_path(root: Path | str | None = None) -> Path:
    """Full path to the studio defaults database.

    ``FX_NAMING_DEFAULTS_DB`` overrides it completely (tests, or pointing at a
    local copy).
    """
    override = os.environ.get("FX_NAMING_DEFAULTS_DB")
    if override:
        return Path(str(override).replace("\\", "/"))
    return studio_data_dir(root) / DEFAULTS_FILENAME


def legacy_json_path(root: Path | str | None = None) -> Path:
    """Path to the deprecated naming_convention.json, for one-time import.

    ``FX_NAMING_LEGACY_JSON`` overrides it.
    """
    override = os.environ.get("FX_NAMING_LEGACY_JSON")
    if override:
        return Path(str(override).replace("\\", "/"))
    return studio_data_dir(root) / LEGACY_JSON_NAME


def list_shows() -> list[str]:
    """Show names for the picker.

    Prefers the METAL project database (the same list METAL's own UI shows);
    falls back to scanning ``{root}/projects`` when metal_api is unavailable.
    Returns an empty list rather than raising — the UI lets the supe type a
    show name manually in that case.
    """
    api = import_metal_api()
    if api is not None:
        try:
            names = [str(p["name"]) for p in api.get_projects() if p.get("name")]
            if names:
                return sorted(names, key=str.lower)
        except Exception:
            # Any projectdb failure (missing DB, schema mismatch, SMB drop)
            # falls back to the filesystem below.
            pass
    try:
        projects = production_root() / "projects"
        return sorted(
            (p.name for p in projects.iterdir() if p.is_dir() and not p.name.startswith(".")),
            key=str.lower,
        )
    except OSError:
        return []


def current_show() -> str | None:
    """Show of the current METAL job context, when there is one."""
    api = import_metal_api()
    if api is None:
        return None
    try:
        job = api.current_job()
    except Exception:
        return None
    show = getattr(job, "show", None)
    return str(show) if show else None
