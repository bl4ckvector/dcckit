"""
QubeX Model Pipeline Bootstrap Module

Handles path setup and provides simple launch functions for shelf buttons.
All shelf code can be a clean one-liner:
    from model_pipeline.bootstrap import launch_model_toolkit; launch_model_toolkit()
"""

import sys
import os
from pathlib import Path


def _setup_path():
    """Setup Python path for QubeX. Called automatically on import."""
    if hasattr(_setup_path, '_done'):
        return
    _setup_path._done = True

    # 1. Prefer env var written by install_utils (MODELPIPELINE_PATH points to scripts dir)
    installed_path = os.environ.get('MODELPIPELINEPATH', '')
    if installed_path and os.path.isdir(installed_path):
        if installed_path not in sys.path:
            sys.path.insert(0, installed_path)
        _add_maya_root(installed_path)
        return

    # 2. Derive from this file's location (works when installed to Maya scripts or run from repo)
    #    This file lives at <root>/src/model_pipeline/bootstrap.py
    #    so src = <root>/src
    src = str(Path(__file__).parent.parent)
    if os.path.isdir(src):
        if src not in sys.path:
            sys.path.insert(0, src)
        _add_maya_root(src)
        return

    # 3. Production fallback
    prod_src = 'Q:/METAL/tools/PIPELINETOOLS/MAYA/QubeX/src'
    if os.path.isdir(prod_src):
        if prod_src not in sys.path:
            sys.path.insert(0, prod_src)
        _add_maya_root(prod_src)


def _add_maya_root(src):
    """Add Maya/ root to sys.path so common_utils is importable."""
    maya_root = str(Path(src).parent.parent.parent)  # src -> QubeX -> Maya
    if os.path.isdir(maya_root) and maya_root not in sys.path:
        sys.path.insert(0, maya_root)


# Auto-setup on import
_setup_path()


def launch_model_toolkit():
    """Launch the QubeX Model Toolkit window."""
    from model_pipeline.ui.qubeX_modelUtility_ui import show_model_toolkit_window
    return show_model_toolkit_window()


def launch_qubex_utils():
    """Launch the QubeX Utils window."""
    from model_pipeline.ui.qubeX_utils_ui import show_qubex_utils_window
    return show_qubex_utils_window()


def launch_rename_tool():
    """Launch the QubeX Rename Tool window (rename + material ID naming)."""
    from model_pipeline.ui.qubeX_modelUtility_ui import launch_renameTool
    return launch_renameTool()


def reload_all():
    """Reload all QubeX model pipeline modules."""
    from common_utils.bootstrap_utils import purge_modules
    purge_modules('model_pipeline')
    import model_pipeline
    from common_utils.bootstrap_utils import reload_package
    reload_package(model_pipeline)
    print('model_pipeline reloaded successfully')


def get_version():
    """Get the version of QubeX model pipeline."""
    try:
        version_file = Path(__file__).parent / 'version.py'
        if version_file.exists():
            for line in version_file.read_text().splitlines():
                if line.startswith('__version__'):
                    return line.split('=')[1].strip().strip("\"'")
    except Exception:
        pass
    return '1.0.0'
