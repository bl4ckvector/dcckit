"""
data.py
-------
Thin adapter over ``metal_api`` -- the official read-only SDK for METAL
pipeline data (job context + project database).

This module used to carry its own copy of the SQLite read patterns for
``Q:/METAL/data/project_data.db``. That duplication is gone: all connection
handling (SMB-safe read-only URIs, busy_timeout, schema-version guard) and
the unsynced-asset filter now live in ``metal_api.ProjectDB``. Only the
Qt-facing surface AssetPackager already uses is kept here.

metal_api is located in this order (the same roots SequenceRender uses):
1. already importable (PYTHONPATH)
2. ``METAL_API_PATH`` / ``DEV_METAL_API_PATH`` (parent dir of ``metal_api/``)
3. ``Q:/METAL/api`` (deployed)
4. ``D:/ZBU_DEV/metal-ops/sdk`` (dev checkout — metal_api moved out of METAL)

DB override: ``METAL_DATA_DB`` (this tool's historical env var) is honored
and takes precedence; otherwise metal_api resolves the path itself
(``METAL_PROJECT_DB`` env var, then env.json ROOT_PATH, then the canonical
``Q:/METAL/data/project_data.db``).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_METAL_API_ROOTS = (
    os.environ.get("METAL_API_PATH"),
    os.environ.get("DEV_METAL_API_PATH"),
    r"Q:\METAL\api",
    r"D:\ZBU_DEV\metal-ops\sdk",
)


def _import_metal_api():
    try:
        import metal_api
        return metal_api
    except ImportError:
        pass
    for root in _METAL_API_ROOTS:
        if root and (Path(root) / "metal_api" / "__init__.py").exists():
            sys.path.insert(0, str(root))
            import metal_api
            return metal_api
    raise ImportError(
        "AssetPackager: metal_api not found. Expected it on PYTHONPATH, in "
        "Q:\\METAL\\api, or set METAL_API_PATH to its parent directory."
    )


metal_api = _import_metal_api()


class PipelineData:
    """AssetPackager's read surface, backed by ``metal_api.ProjectDB``."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        db_path = db_path or os.getenv("METAL_DATA_DB")
        self._db = metal_api.ProjectDB(db_path)

    @property
    def db_path(self) -> Path:
        return self._db.db_path

    def is_available(self) -> bool:
        return self._db.is_available()

    def get_projects(self) -> list[dict]:
        """All projects, alphabetical (case-insensitive)."""
        return self._db.get_projects()

    def get_assets(self, project_id: int, include_unsynced: bool = False) -> list[dict]:
        """Assets for a project, alphabetical.

        By default only ShotGrid-backed assets are returned; disk-only
        folders with no matching ShotGrid entity (NULL id in the DB) are
        excluded unless ``include_unsynced`` is set.
        """
        return self._db.get_assets(project_id, include_unsynced=include_unsynced)
