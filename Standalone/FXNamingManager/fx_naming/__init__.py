"""
FXNamingManager — author the FX discipline naming convention for a show.

The FX supervisor pre-decides which elements FX will use, as five-token names.
Four tokens run together in camelCase; the variation follows one underscore:

    <assetType><Element><Lod><CacheType>_<variation>
    charSmokeFgVolume_010

The authored sheet is saved as a SQLite database on the centralized show path:

    {ROOT_PATH}/projects/{SHOW}/Data/fx_naming.db

Layers:

* ``fx_naming.core`` — schema, path resolution, validation, SQLite storage (Qt-free)
* ``fx_naming.api``  — read-only surface for Houdini/Maya publish checks (Qt-free)
* ``fx_naming.ui``   — PySide6 authoring app (imported by ``app.py`` only)

Importing this package does not import Qt.
"""
from .version import __version__

__all__ = ["__version__"]
