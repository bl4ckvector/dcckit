# -*- coding: utf-8 -*-
"""
Force reload Utility Tools - This will definitely show the Character Set button
Run this in Maya's Script Editor (Python tab)
"""

import sys
import os
import importlib

# Add RigX src to path - calculate dynamically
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
    print(f"Added RigX src to path: {rigx_src}")
elif not rigx_src:
    print("Warning: Could not find rigX src path")

try:
    import maya.cmds as cmds
    
    # Step 1: Close ALL existing windows
    print("Step 1: Closing existing windows...")
    windows_to_close = [
        "RigXUtilityTools",
        "rigXUtilityTools",
        "RigX Utility Tools"
    ]
    
    for win_name in windows_to_close:
        if cmds.window(win_name, exists=True):
            try:
                cmds.deleteUI(win_name)
                print("  Closed: {}".format(win_name))
            except:
                pass
    
    # Step 2: Clear all Python module caches
    print("\nStep 2: Clearing module caches...")
    modules_to_clear = [
        'rigging_pipeline',
        'rigging_pipeline.tools',
        'rigging_pipeline.tools.rigx_utilityTools',
        'rigging_pipeline.tools.ui',
        'rigging_pipeline.tools.ui.rigx_utilityTools_ui'
    ]
    
    for mod_name in modules_to_clear:
        if mod_name in sys.modules:
            del sys.modules[mod_name]
            print("  Cleared: {}".format(mod_name))
    
    # Step 3: Force reload
    print("\nStep 3: Reloading modules...")
    import rigging_pipeline.tools.rigx_utilityTools
    import rigging_pipeline.tools.ui.rigx_utilityTools_ui
    
    importlib.reload(rigging_pipeline.tools.rigx_utilityTools)
    importlib.reload(rigging_pipeline.tools.ui.rigx_utilityTools_ui)
    print("  Modules reloaded")
    
    # Step 4: Verify the button code exists
    print("\nStep 4: Verifying button code...")
    if rigx_src:
        ui_file = os.path.join(rigx_src, "rigging_pipeline", "tools", "ui", "rigx_utilityTools_ui.py")
    else:
        ui_file = None
    if ui_file and os.path.exists(ui_file):
        with open(ui_file, 'r', encoding='utf-8') as f:
            content = f.read()
            if 'Create Character Sets' in content:
                print("  SUCCESS: 'Create Character Sets' button code found!")
            else:
                print("  WARNING: 'Create Character Sets' not found in file")
            if 'group_character_sets' in content:
                print("  SUCCESS: Character Sets group box code found!")
            else:
                print("  WARNING: Character Sets group box not found")
    
    # Step 5: Launch the tool
    print("\nStep 5: Launching Utility Tools...")
    from rigging_pipeline.tools.rigx_utilityTools import launch_utilityTools
    tools = launch_utilityTools()
    
    if tools:
        print("\n" + "="*60)
        print("SUCCESS! Utility Tools launched!")
        print("="*60)
        print("\nINSTRUCTIONS:")
        print("1. Look at the 'Others' tab")
        print("2. At the TOP, you should see a GREEN group box")
        print("3. It's labeled 'Character Sets' with a green border")
        print("4. Inside is a large green button: 'Create Character Sets'")
        print("\nIf you don't see it:")
        print("- Make sure you're on the 'Others' tab")
        print("- Scroll to the top of the tab")
        print("- The button should be the FIRST thing you see")
        print("="*60)
    else:
        print("ERROR: Failed to launch Utility Tools")
        
except Exception as e:
    print("ERROR: {}".format(e))
    import traceback
    traceback.print_exc()
