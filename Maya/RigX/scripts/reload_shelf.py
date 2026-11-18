# -*- coding: utf-8 -*-
"""
Reload rigX shelf in Maya - Python version
Run this in Maya's Script Editor:
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
exec(open(__file__, encoding='utf-8').read())
"""

import maya.cmds as cmds
import maya.mel as mel
import os

def get_shelf_file():
    """Get shelf file path dynamically"""
    try:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        shelf_file = os.path.normpath(os.path.join(script_dir, "..", "config", "shelves", "shelf_RigX.mel"))
        if os.path.exists(shelf_file):
            return shelf_file
    except:
        pass
    # Try environment variable
    rigx_env = os.environ.get("RIGX_PATH")
    if rigx_env:
        rigx_root = rigx_env if not rigx_env.endswith("src") else os.path.dirname(rigx_env)
        shelf_file = os.path.join(rigx_root, "config", "shelves", "shelf_RigX.mel")
        if os.path.exists(shelf_file):
            return shelf_file
    return None

def reload_rigx_shelf():
    """Reload the rigX shelf in Maya"""
    try:
        print("Reloading rigX shelf...")
        
        # Delete existing shelf if it exists
        if cmds.shelfLayout("rigX", exists=True):
            cmds.deleteUI("rigX")
            print("Deleted existing rigX shelf")
        
        # Force refresh
        cmds.refresh()
        
        # Source the shelf file using MEL
        shelf_file = get_shelf_file()
        if shelf_file and os.path.exists(shelf_file):
            mel.eval('source "{}";'.format(shelf_file))
            print(f"Sourced shelf file: {shelf_file}")
        else:
            print("Error: Could not find shelf file. Please ensure rigX is properly installed.")
            return
        
        # Wait for deferred execution, then select the tab
        def select_shelf_tab():
            try:
                if cmds.shelfLayout("rigX", exists=True):
                    cmds.shelfTabLayout(edit=True, selectTab="rigX")
                    print("rigX shelf reloaded and selected!")
                else:
                    print("Warning: rigX shelf not found after reload. Try refreshing Maya.")
                cmds.refresh()
            except Exception as e:
                print("Warning: {}".format(e))
        
        cmds.evalDeferred(select_shelf_tab, delay=100)
        print("Shelf reload initiated (will complete in a moment)...")
        
    except Exception as e:
        print("Error reloading shelf: {}".format(e))

# Run the reload
if __name__ == "__main__" or __name__ == "<module>":
    reload_rigx_shelf()
