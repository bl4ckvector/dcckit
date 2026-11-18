"""
Reload All RigX Shelf Tools
This script clears Python module cache and reloads the entire RigX shelf.
Run this in Maya's Script Editor to reload all RigX tools after making code changes.
"""

import maya.cmds as cmds
import maya.mel as mel
import sys
import os
import shutil

def reload_all_rigx_tools(rigx_path=None):
    """Reload all RigX tools and shelf
    
    Args:
        rigx_path: Optional path to RigX root directory. If not provided, will try to auto-detect.
    """
    try:
        # If path provided, set it as environment variable for path detection
        if rigx_path:
            os.environ['RIGX_PATH'] = rigx_path
        print("=" * 60)
        print("Reloading All RigX Tools...")
        print("=" * 60)
        
        # Close any open RigX tool windows
        windows_to_close = [
            "RigXUtilityTools",
            "rigX_animRig_window",
            "rigX_riggingValidator_window",
            "rigX_finalize_window"
        ]
        
        for window_name in windows_to_close:
            if cmds.window(window_name, exists=True):
                try:
                    cmds.deleteUI(window_name)
                    print(f"Closed: {window_name}")
                except Exception:
                    pass
        
        # Clear Python module cache for all RigX modules
        rigx_modules = [
            # Core modules
            'rigging_pipeline',
            'rigging_pipeline.tools',
            'rigging_pipeline.tools.ui_core.rigx_utilityTools',
            'rigging_pipeline.tools.ui.rigx_utilityTools_ui',
            'rigging_pipeline.tools.ui_core.rigx_animRig',
            'rigging_pipeline.tools.ui.rigx_animRig_ui',
            'rigging_pipeline.tools.ui_core.rigx_riggingValidator',
            'rigging_pipeline.tools.ui.rigx_riggingValidator_ui',
            'rigging_pipeline.tools.ui_core.rigx_finalize',
            
            # Utils
            'rigging_pipeline.utils',
            'rigging_pipeline.utils.utils_job',
            'rigging_pipeline.utils.rig',
            'rigging_pipeline.utils.rig.utils_rig',
            
            # Validators
            'rigging_pipeline.utils.rigx_validator',
            'rigging_pipeline.utils.rigx_validator.CharacterSet',
            'rigging_pipeline.utils.rigx_validator.ControlValues',
            
            # IO
            'rigging_pipeline.io',
            'rigging_pipeline.io.rigx_theme',
            'rigging_pipeline.io.rigx_ui_banner',
        ]
        
        cleared_count = 0
        for module_name in rigx_modules:
            # Remove module and all its submodules
            modules_to_remove = [m for m in sys.modules.keys() if m == module_name or m.startswith(module_name + '.')]
            for mod in modules_to_remove:
                try:
                    del sys.modules[mod]
                    cleared_count += 1
                except Exception:
                    pass
        
        print(f"Cleared {cleared_count} module(s) from cache")
        
        # Ensure RigX source path is in sys.path - calculate dynamically
        def get_rigx_paths():
            """Get rigX paths dynamically"""
            # Method 1: Try __file__ if available (normal execution)
            try:
                if '__file__' in globals():
                    script_dir = os.path.dirname(os.path.abspath(__file__))
                    rigx_root = os.path.normpath(os.path.join(script_dir, ".."))
                    rigx_src = os.path.join(rigx_root, "src")
                    shelf_file = os.path.join(rigx_root, "config", "shelves", "shelf_RigX.mel")
                    if os.path.exists(rigx_src) and os.path.exists(shelf_file):
                        return rigx_src, shelf_file
            except NameError:
                # __file__ not available when exec'd
                pass
            except Exception:
                pass
            
            # Method 2: Try environment variable
            rigx_env = os.environ.get("RIGX_PATH")
            if rigx_env:
                rigx_root = rigx_env if not rigx_env.endswith("src") else os.path.dirname(rigx_env)
                rigx_src = os.path.join(rigx_root, "src") if not rigx_env.endswith("src") else rigx_env
                shelf_file = os.path.join(rigx_root, "config", "shelves", "shelf_RigX.mel")
                if os.path.exists(rigx_src) and os.path.exists(shelf_file):
                    return rigx_src, shelf_file
            
            # Method 3: Try common locations relative to user's Documents
            common_paths = [
                os.path.join(os.path.expanduser("~"), "Documents", "GitHub", "PIPELINE-TOOLS", "Maya", "RigX"),
                os.path.join(os.path.expanduser("~"), "Documents", "maya", "scripts", "rigX"),
            ]
            
            for rigx_root in common_paths:
                rigx_src = os.path.join(rigx_root, "src")
                shelf_file = os.path.join(rigx_root, "config", "shelves", "shelf_RigX.mel")
                if os.path.exists(rigx_src) and os.path.exists(shelf_file):
                    return rigx_src, shelf_file
            
            # Method 4: Try to find from sys.path if rigging_pipeline is already imported
            try:
                import rigging_pipeline
                if hasattr(rigging_pipeline, '__file__'):
                    pipeline_dir = os.path.dirname(os.path.abspath(rigging_pipeline.__file__))
                    rigx_src = pipeline_dir
                    rigx_root = os.path.dirname(rigx_src)
                    shelf_file = os.path.join(rigx_root, "config", "shelves", "shelf_RigX.mel")
                    if os.path.exists(shelf_file):
                        return rigx_src, shelf_file
            except:
                pass
            
            # Method 5: Try Maya prefs location (where install_maya.py installs shelf)
            try:
                maya_prefs = cmds.internalVar(userPrefDir=True)
                shelf_file = os.path.join(maya_prefs, "shelves", "shelf_RigX.mel")
                if os.path.exists(shelf_file):
                    # If shelf is in prefs, try to find src from common locations
                    for rigx_root in common_paths:
                        rigx_src = os.path.join(rigx_root, "src")
                        if os.path.exists(rigx_src):
                            return rigx_src, shelf_file
            except:
                pass
            
            return None, None
        
        rigx_src, shelf_file = get_rigx_paths()
        if rigx_src and rigx_src not in sys.path:
            sys.path.insert(0, rigx_src)
            print(f"✓ Added to path: {rigx_src}")
        elif not rigx_src:
            print("⚠ Warning: Could not find rigX paths")
            print("   Try setting RIGX_PATH environment variable or ensure script is in correct location")
            print("   Example: os.environ['RIGX_PATH'] = r'C:/path/to/RigX'")
        
        # Copy icons to Maya prefs/icons folder (so shelf can find them)
        if rigx_src:
            try:
                rigx_root = os.path.dirname(rigx_src)
                icons_src = os.path.join(rigx_root, "config", "icons")
                if os.path.exists(icons_src):
                    # Get Maya prefs icons folder
                    maya_prefs = cmds.internalVar(userPrefDir=True)
                    icons_dst = os.path.join(maya_prefs, "icons")
                    os.makedirs(icons_dst, exist_ok=True)
                    
                    # Copy all PNG icons
                    icon_count = 0
                    for icon_file in os.listdir(icons_src):
                        if icon_file.lower().endswith('.png'):
                            src_path = os.path.join(icons_src, icon_file)
                            dst_path = os.path.join(icons_dst, icon_file)
                            shutil.copy2(src_path, dst_path)
                            icon_count += 1
                    if icon_count > 0:
                        print(f"✓ Copied {icon_count} icon(s) to Maya prefs/icons")
            except Exception as e:
                print(f"⚠ Warning: Could not copy icons: {e}")
        
        # Reload the shelf
        print("\nReloading RigX shelf...")
        
        # Delete existing shelf if it exists
        if cmds.shelfLayout("rigX", exists=True):
            cmds.deleteUI("rigX")
            print("Deleted existing rigX shelf")
        
        # Force refresh
        cmds.refresh()
        
        # Source the shelf file using MEL
        # MEL requires forward slashes, so convert Windows paths
        if shelf_file and os.path.exists(shelf_file):
            # Convert to forward slashes for MEL (MEL doesn't handle Windows backslashes well)
            mel_path = shelf_file.replace('\\', '/')
            mel.eval('source "{}";'.format(mel_path))
            print(f"✓ Sourced shelf file: {shelf_file}")
        else:
            print(f"⚠ Warning: Shelf file not found")
            if shelf_file:
                print(f"   Expected at: {shelf_file}")
            print("   Try running: python scripts/install_maya.py")
        
        # Wait for deferred execution, then verify the shelf was created
        def verify_shelf():
            try:
                if cmds.shelfLayout("rigX", exists=True):
                    print("\n" + "=" * 60)
                    print("✓ RigX shelf reloaded successfully!")
                    print("=" * 60)
                else:
                    print("\n" + "=" * 60)
                    print("⚠ Warning: rigX shelf not found after reload.")
                    print("Try refreshing Maya or check shelf file path.")
                    print("=" * 60)
                cmds.refresh()
            except Exception as e:
                print(f"Warning: {e}")
        
        # Use evalDeferred without delay parameter (delay is not supported)
        cmds.evalDeferred(verify_shelf)
        print("Shelf reload initiated (will complete in a moment)...")
        
    except Exception as e:
        print("\n" + "=" * 60)
        print(f"✗ Error reloading RigX tools: {e}")
        print("=" * 60)
        import traceback
        traceback.print_exc()

# Run the reload
# You can also call with a specific path: reload_all_rigx_tools(rigx_path=r"C:/path/to/RigX")
if __name__ == "__main__" or __name__ == "<module>":
    reload_all_rigx_tools()
