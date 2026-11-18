"""
bootstrap.py — Hot-reload support for development inside Maya.

Usage (in Maya Script Editor):
    import animqc_pipeline.bootstrap as bs
    bs.reload_all()
"""

import sys
import importlib


_PACKAGE = "animqc_pipeline"

_MODULE_ORDER = [
    "animqc_pipeline.checks.base",
    "animqc_pipeline.checks.cache",
    "animqc_pipeline.checks.naming",
    "animqc_pipeline.checks.animation",
    "animqc_pipeline.checks.scene",
    "animqc_pipeline.checks",
    "animqc_pipeline.core.registry",
    "animqc_pipeline.core.runner",
    "animqc_pipeline.core.report",
    "animqc_pipeline.core",
    "animqc_pipeline.ui.main_window",
    "animqc_pipeline.ui",
    "animqc_pipeline",
]


def purge():
    """Remove all animqc_pipeline.* modules from sys.modules."""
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
            print(f"[AnimQC bootstrap] Failed to reload {mod_name}: {e}")
    print("[AnimQC bootstrap] Reload complete.")
