"""
bootstrap.py — Hot-reload support for development inside Maya.

Usage (in Maya Script Editor):
    import layoutqc_pipeline.bootstrap as bs
    bs.reload_all()
"""

import sys
import importlib


_PACKAGE = "layoutqc_pipeline"

_MODULE_ORDER = [
    "layoutqc_pipeline.checks.base",
    "layoutqc_pipeline.checks.camera",
    "layoutqc_pipeline.checks.naming",
    "layoutqc_pipeline.checks.scene",
    "layoutqc_pipeline.checks.hierarchy",
    "layoutqc_pipeline.checks.assets",
    "layoutqc_pipeline.checks",
    "layoutqc_pipeline.core.registry",
    "layoutqc_pipeline.core.runner",
    "layoutqc_pipeline.core.report",
    "layoutqc_pipeline.core",
    "layoutqc_pipeline.ui.main_window",
    "layoutqc_pipeline.ui",
    "layoutqc_pipeline",
]


def purge():
    """Remove all layoutqc_pipeline.* modules from sys.modules."""
    to_remove = [k for k in sys.modules if k.startswith(_PACKAGE)]
    for k in to_remove:
        del sys.modules[k]


def reload_all():
    """Purge then re-import the package in dependency order."""
    purge()
    for mod_name in _MODULE_ORDER:
        try:
            importlib.import_module(mod_name)
        except Exception as e:
            print(f"[LayoutQC bootstrap] Failed to reload {mod_name}: {e}")
    print("[LayoutQC bootstrap] Reload complete.")
