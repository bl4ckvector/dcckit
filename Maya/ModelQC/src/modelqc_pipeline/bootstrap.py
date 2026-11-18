"""
bootstrap.py — Hot-reload support for development inside Maya.

Usage (in Maya Script Editor):
    import modelqc_pipeline.bootstrap as bs
    bs.reload_all()
"""

import sys
import os
from pathlib import Path
import importlib


_PACKAGE = "modelqc_pipeline"


def _setup_path():
    """Setup Python path for ModelQC. Called automatically on import."""
    if hasattr(_setup_path, '_done'):
        return
    _setup_path._done = True

    # 1. Prefer env var written by install_utils (PIPELINETOOLS_ROOT points to scripts dir)
    root_path = os.environ.get('PIPELINETOOLS_ROOT', '')
    if root_path:
        modelqc_src = os.path.join(root_path, 'Maya/ModelQC/src')
        if os.path.isdir(modelqc_src) and modelqc_src not in sys.path:
            sys.path.insert(0, modelqc_src)
        # Add Maya/ root for common_utils
        maya_root = os.path.join(root_path, 'Maya')
        if os.path.isdir(maya_root) and maya_root not in sys.path:
            sys.path.insert(0, maya_root)
        return

    # 2. Derive from this file's location (works when installed to Maya scripts or run from repo)
    #    This file lives at <root>/src/modelqc_pipeline/bootstrap.py
    #    so src = <root>/src
    src = str(Path(__file__).parent.parent)
    if os.path.isdir(src) and src not in sys.path:
        sys.path.insert(0, src)
    # Add Maya/ root for common_utils
    maya_root = str(Path(src).parent.parent)
    if os.path.isdir(maya_root) and maya_root not in sys.path:
        sys.path.insert(0, maya_root)
        return

    # 3. Production fallback
    prod_src = 'Q:/METAL/tools/PIPELINETOOLS/MAYA/ModelQC/src'
    if os.path.isdir(prod_src) and prod_src not in sys.path:
        sys.path.insert(0, prod_src)
    # Add Maya/ root for common_utils
    maya_root = 'Q:/METAL/tools/PIPELINETOOLS/MAYA'
    if os.path.isdir(maya_root) and maya_root not in sys.path:
        sys.path.insert(0, maya_root)


# Auto-setup on import
_setup_path()




_MODULE_ORDER = [
    "modelqc_pipeline.checks.base",
    "modelqc_pipeline.checks.naming",
    "modelqc_pipeline.checks.topology",
    "modelqc_pipeline.checks.uvs",
    "modelqc_pipeline.checks.transforms",
    "modelqc_pipeline.checks.scene",
    "modelqc_pipeline.checks.pipeline",
    "modelqc_pipeline.checks",
    "modelqc_pipeline.core.registry",
    "modelqc_pipeline.core.runner",
    "modelqc_pipeline.core.report",
    "modelqc_pipeline.core",
    "modelqc_pipeline.ui.main_window",
    "modelqc_pipeline.ui",
    "modelqc_pipeline",
]


def purge():
    """Remove all modelqc_pipeline.* modules from sys.modules."""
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
            print(f"[ModelQC bootstrap] Failed to reload {mod_name}: {e}")
    print("[ModelQC bootstrap] Reload complete.")


def launch_modelqc():
    """Launch the ModelQC window."""
    reload_all()
    import modelqc_pipeline
    modelqc_pipeline.show()
