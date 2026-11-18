"""
data_service.py
---------------
Qt wrapper that runs pipeline-DB reads off the UI thread.

The DB lives on an SMB share, where simply opening the file can exceed the 50 ms
UI-budget, so reads happen on a dedicated ``QThread`` for the widget's lifetime.
The widget triggers reads via the ``request_*`` signals (queued across the thread
boundary) and receives results via the ``*_ready`` signals.
"""

from __future__ import annotations

from .qt import QtCore
from ..data import PipelineData


class DataService(QtCore.QObject):
    """Project/asset reads on a worker thread.

    Signals
    -------
    request_projects()                    -> triggers a projects read
    request_assets(int, bool)             -> triggers an assets read for a project id;
                                              bool is include_unsynced (disk-only assets
                                              with no matching ShotGrid entity)
    projects_ready(list)                  -> list of {id, name}
    assets_ready(int, list)               -> project_id, list of {name, asset_type, status}
    error(str)                            -> a read failed
    """

    request_projects = QtCore.Signal()
    request_assets = QtCore.Signal(int, bool)

    projects_ready = QtCore.Signal(list)
    assets_ready = QtCore.Signal(int, list)
    error = QtCore.Signal(str)

    def __init__(self, db_path=None):
        super().__init__()
        self._data = PipelineData(db_path)
        # Self-connect so external callers just emit request_* (queued onto our thread).
        self.request_projects.connect(self._load_projects)
        self.request_assets.connect(self._load_assets)

    @property
    def db_path(self):
        return self._data.db_path

    def is_available(self) -> bool:
        return self._data.is_available()

    @QtCore.Slot()
    def _load_projects(self) -> None:
        try:
            self.projects_ready.emit(self._data.get_projects())
        except Exception as exc:  # noqa: BLE001 - report to UI, never crash the thread
            self.error.emit(f"Failed to read projects: {exc}")

    @QtCore.Slot(int, bool)
    def _load_assets(self, project_id: int, include_unsynced: bool = False) -> None:
        try:
            assets = self._data.get_assets(project_id, include_unsynced=include_unsynced)
            self.assets_ready.emit(project_id, assets)
        except Exception as exc:  # noqa: BLE001
            self.error.emit(f"Failed to read assets: {exc}")
