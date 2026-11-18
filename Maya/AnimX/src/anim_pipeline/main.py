"""
main.py

AnimX Main Entry Point
Provides convenient access to all AnimX tools and utilities.
"""

from importlib import reload


def reload_all():
    """
    Reload all AnimX packages and modules.
    Use this during development to see changes immediately.
    """
    from bootstrap import reload_all as reload_all_bootstrap
    reload_all_bootstrap()


# ————— TOOLS —————


def transfer_anim_tool():
    """Launch the Animation Transfer Tool UI."""
    from anim_pipeline.tools.ui.animx_transfer_anim_to_rig_ui import launch_transfer_ui
    launch_transfer_ui()


def transfer_attributes_tool():
    """Launch the Transfer Attributes Tool UI."""
    from anim_pipeline.tools.ui.animx_transfer_attributes_ui import launch_transfer_attributes_ui
    launch_transfer_attributes_ui()


# ————— UTILITIES —————


def camera_utils():
    """Access camera utility functions."""
    from anim_pipeline.utils import animx_camera_utils
    return animx_camera_utils


def cleanup_utils():
    """Access cleanup utility functions."""
    from anim_pipeline.utils import animx_cleanup_utils
    return animx_cleanup_utils


def curve_hub_tool():
    """Launch the AnimX Library — browse and load published animation curves."""
    from anim_pipeline.tools.ui.animx_curve_hub import show_animation_curve_loader_hub_window
    return show_animation_curve_loader_hub_window()


def studio_library_tool():
    """Launch Studio Library pointed at the project's released animation curves."""
    from anim_pipeline.tools.animx_studio_library import show_studio_library
    return show_studio_library()


def cache_gather_tool():
    """Launch the Cache Gather tool — stage shot master USD with transform caches."""
    from anim_pipeline.utils.animx_cache_gather import show_cache_gather_window
    return show_cache_gather_window()


def rig_model_validator_tool():
    """Launch AnimX Rig vs Published Model Validator."""
    from anim_pipeline.tools.ui.animx_rig_model_validation_ui import run_rig_model_validation
    run_rig_model_validation()


def anim_qc_tool():
    """Launch AnimQC — Animation Quality Checker."""
    import os
    import sys
    from common_utils.path_resolver import get_maya_tool_path
    base = get_maya_tool_path("AnimQC")
    if not base:
        import maya.cmds as cmds
        cmds.warning("AnimQC: Could not locate package. Check installation.")
        return
    src = os.path.join(base, "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    import animqc_pipeline
    animqc_pipeline.show()
