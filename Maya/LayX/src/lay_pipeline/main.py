"""
main.py

LayX Main Entry Point
Provides convenient access to all LayX tools.
"""

from importlib import reload


def reload_all():
    """Reload all LayX packages and modules."""
    from bootstrap import reload_all as reload_all_bootstrap
    reload_all_bootstrap()


# ---------------------------------------------------------------------------
# Internal helper — route calls into a sibling Maya tool package
# ---------------------------------------------------------------------------

def _get_tool_src(tool_name):
    """
    Return the src/ path for a sibling Maya tool (e.g. 'AnimX', 'LayoutQC').
    Inserts it into sys.path if not already present.
    Returns the path string, or None if not found.
    """
    import os
    import sys
    from common_utils.path_resolver import get_maya_tool_path
    base = get_maya_tool_path(tool_name)
    if not base:
        return None
    src = os.path.join(base, "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    return src


# ---------------------------------------------------------------------------
# TOOLS
# ---------------------------------------------------------------------------


def layout_qc_tool():
    """Launch LayoutQC — Layout Quality Checker."""
    src = _get_tool_src("LayoutQC")
    if not src:
        import maya.cmds as cmds
        cmds.warning("LayX: Could not locate LayoutQC package. Check installation.")
        return
    import layoutqc_pipeline
    layoutqc_pipeline.show()


def anim_library_tool():
    """Launch the AnimX Animation Library (Curve Hub)."""
    src = _get_tool_src("AnimX")
    if not src:
        import maya.cmds as cmds
        cmds.warning("LayX: Could not locate AnimX package. Check installation.")
        return
    from anim_pipeline.tools.ui.animx_curve_hub import show_animation_curve_loader_hub_window
    show_animation_curve_loader_hub_window()


def rig_model_validator_tool():
    """Launch the AnimX Rig vs Published Model Validator."""
    src = _get_tool_src("AnimX")
    if not src:
        import maya.cmds as cmds
        cmds.warning("LayX: Could not locate AnimX package. Check installation.")
        return
    from anim_pipeline.tools.ui.animx_rig_model_validation_ui import run_rig_model_validation
    run_rig_model_validation()


def transfer_anim_to_rig_tool():
    """Launch the AnimX Transfer Animation to Rig tool."""
    src = _get_tool_src("AnimX")
    if not src:
        import maya.cmds as cmds
        cmds.warning("LayX: Could not locate AnimX package. Check installation.")
        return
    from anim_pipeline.tools.ui.animx_transfer_anim_to_rig_ui import launch_transfer_ui
    launch_transfer_ui()


def create_usd_camera_tool():
    """Create a USD camera prim inside the selected 'Cameras' scope on the stage."""
    from lay_pipeline.tools.usd_camera_creator import create_usd_camera_from_selection
    create_usd_camera_from_selection()
