"""
launch_toolkit.py — Called by shelf buttons or userSetup.py.

Can also be run standalone to test the path resolver.
"""

import os
import sys


def _resolve_src():
    """Locate layoutqc_pipeline/src and add to sys.path."""
    try:
        from common_utils.path_resolver import get_maya_tool_path
        base = get_maya_tool_path("LayoutQC")
        if base:
            src = os.path.join(base, "src")
            if src not in sys.path:
                sys.path.insert(0, src)
            return True
    except ImportError:
        pass

    # Fallback: relative to this file  (<tool>/scripts/launch_toolkit.py)
    script_dir = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(script_dir, "..", "src")
    src = os.path.normpath(src)
    if os.path.isdir(src) and src not in sys.path:
        sys.path.insert(0, src)
        return True

    return False


def launch():
    if not _resolve_src():
        import maya.cmds as cmds
        cmds.warning("LayoutQC: Could not locate package source. Check installation.")
        return

    import layoutqc_pipeline.bootstrap as _bs
    _bs.reload_all()

    import layoutqc_pipeline
    layoutqc_pipeline.show()


if __name__ == "__main__":
    launch()
