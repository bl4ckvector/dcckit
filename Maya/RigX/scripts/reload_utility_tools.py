"""
Reload RigX Utility Tools UI
Run this script in Maya's Script Editor to reload the Utility Tools with latest changes.
"""

import maya.cmds as cmds
import sys
import os

# Close existing window if open
if cmds.window("RigXUtilityTools", exists=True):
    cmds.deleteUI("RigXUtilityTools")

# Clear Python cache - CRITICAL for seeing UI changes
modules_to_clear = [
    'rigging_pipeline.tools.rigx_utilityTools',
    'rigging_pipeline.tools.ui.rigx_utilityTools_ui',
    'rigging_pipeline.utils.utils_job',
    'rigging_pipeline.utils.rigx_validator.CharacterSet'
]

for module_name in modules_to_clear:
    if module_name in sys.modules:
        del sys.modules[module_name]
        print(f"Cleared module: {module_name}")

# Add path - calculate dynamically
def get_rigx_src_path():
    """Get rigX src path dynamically"""
    # Try from script location
    try:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        rigx_src = os.path.join(script_dir, "..", "src")
        rigx_src = os.path.normpath(rigx_src)
        if os.path.exists(rigx_src):
            return rigx_src
    except:
        pass
    
    # Try environment variable
    rigx_env = os.environ.get("RIGX_PATH")
    if rigx_env:
        if not rigx_env.endswith("src"):
            rigx_env = os.path.join(rigx_env, "src")
        if os.path.exists(rigx_env):
            return rigx_env
    
    # Fallback to common location
    fallback = os.path.join(os.path.expanduser("~"), "Documents", "GitHub", "PIPELINE-TOOLS", "Maya", "RigX", "src")
    if os.path.exists(fallback):
        return fallback
    
    return None

rigx_src = get_rigx_src_path()
if rigx_src and rigx_src not in sys.path:
    sys.path.insert(0, rigx_src)
    print(f"Added to path: {rigx_src}")
elif not rigx_src:
    print("Warning: Could not find rigX src path. Please set RIGX_PATH environment variable or ensure script is in correct location.")

# Launch fresh
try:
    from rigging_pipeline.tools.rigx_utilityTools import launch_utilityTools
    launch_utilityTools()
    print("RigX Utility Tools reloaded successfully!")
except Exception as e:
    cmds.error(f"Failed to reload Utility Tools: {e}")
    import traceback
    traceback.print_exc()
