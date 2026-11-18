# -*- coding: utf-8 -*-
"""
Quick reload - Close and reopen Utility Tools
Run in Maya Script Editor (Python tab)
"""

import maya.cmds as cmds
import sys

# Close existing
if cmds.window("RigXUtilityTools", exists=True):
    cmds.deleteUI("RigXUtilityTools")
    print("Closed existing window")

# Clear Python cache
if 'rigging_pipeline.tools.rigx_utilityTools' in sys.modules:
    del sys.modules['rigging_pipeline.tools.rigx_utilityTools']
if 'rigging_pipeline.tools.ui.rigx_utilityTools_ui' in sys.modules:
    del sys.modules['rigging_pipeline.tools.ui.rigx_utilityTools_ui']

# Add path - calculate dynamically
import os
def get_rigx_src_path():
    """Get rigX src path dynamically"""
    try:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        rigx_src = os.path.normpath(os.path.join(script_dir, "..", "src"))
        if os.path.exists(rigx_src):
            return rigx_src
    except:
        pass
    rigx_env = os.environ.get("RIGX_PATH")
    if rigx_env:
        if not rigx_env.endswith("src"):
            rigx_env = os.path.join(rigx_env, "src")
        if os.path.exists(rigx_env):
            return rigx_env
    return None

rigx_src = get_rigx_src_path()
if rigx_src and rigx_src not in sys.path:
    sys.path.insert(0, rigx_src)

# Launch
from rigging_pipeline.tools.rigx_utilityTools import launch_utilityTools
launch_utilityTools()
print("Utility Tools reloaded! Check 'Others' tab - Character Sets should be at the TOP")
