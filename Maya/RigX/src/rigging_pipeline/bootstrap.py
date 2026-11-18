"""
RigX Bootstrap Module
Handles path setup and provides simple launch functions for shelf buttons.
All shelf code can now be super simple!
"""

import sys
import os
from pathlib import Path


def _setup_path():
    """Setup Python path for rigX. Called automatically on import."""
    # Check if already set up
    if hasattr(_setup_path, '_done'):
        return
    _setup_path._done = True
    
    # Try to get RIGX_PATH from environment
    rigx_path = os.environ.get('RIGX_PATH', '')
    
    # Construct src path
    if rigx_path:
        if not rigx_path.endswith('src'):
            rigx_src = os.path.join(rigx_path, 'src')
        else:
            rigx_src = rigx_path
    else:
        rigx_src = None
    
    # Check if path exists
    if not rigx_src or not os.path.exists(rigx_src):
        # Fallback to default location
        default_path = os.path.join(
            os.path.expanduser('~'),
            'Documents',
            'GitHub',
            'PIPELINE-TOOLS',
            'Maya',
            'RigX',
            'src'
        )
        if os.path.exists(default_path):
            rigx_src = default_path
        else:
            rigx_src = None
    
    # Add to sys.path if valid and not already there
    if rigx_src and rigx_src not in sys.path:
        sys.path.insert(0, rigx_src)

    # Add Maya/ root so common_utils is importable
    if rigx_src:
        maya_root = str(Path(rigx_src).parent.parent.parent)  # src -> RigX -> Maya
        if os.path.isdir(maya_root) and maya_root not in sys.path:
            sys.path.insert(0, maya_root)


# Auto-setup on import
_setup_path()


def launch(module_path, function_name, *args, **kwargs):
    """
    Generic launcher function for any tool.
    
    Args:
        module_path: Dot-separated module path (e.g., 'rigging_pipeline.tools.ui_core.rigx_skinTools')
        function_name: Function name to call (e.g., 'launch_skinTools')
        *args, **kwargs: Arguments to pass to the function
    
    Example:
        launch('rigging_pipeline.tools.ui_core.rigx_skinTools', 'launch_skinTools')
    """
    try:
        module = __import__(module_path, fromlist=[function_name])
        func = getattr(module, function_name)
        return func(*args, **kwargs)
    except Exception as e:
        print(f"❌ Error launching {module_path}.{function_name}: {e}")
        import traceback
        traceback.print_exc()
        return None


# Convenience launchers for each tool (super simple shelf code!)
def launch_skinTools():
    """Launch Skin Tools - Simple shelf call: from rigging_pipeline.bootstrap import launch_skinTools; launch_skinTools()"""
    return launch('rigging_pipeline.tools.ui_core.rigx_skinTools', 'launch_skinTools')


def launch_utilityTools():
    """Launch Utility Tools - Simple shelf call: from rigging_pipeline.bootstrap import launch_utilityTools; launch_utilityTools()"""
    return launch('rigging_pipeline.tools.ui_core.rigx_utilityTools', 'launch_utilityTools')


def launch_riggingValidator():
    """Launch Rigging Validator - Simple shelf call: from rigging_pipeline.bootstrap import launch_riggingValidator; launch_riggingValidator()"""
    return launch('rigging_pipeline.tools.ui_core.rigx_riggingValidator', 'launch_riggingValidator')


def launch_modules():
    """Launch Modules - Simple shelf call: from rigging_pipeline.bootstrap import launch_modules; launch_modules()"""
    return launch('rigging_pipeline.tools.ui_core.rigx_modules', 'launch_modules')


def launch_splineTool():
    """Launch Spline Tool - Simple shelf call: from rigging_pipeline.bootstrap import launch_splineTool; launch_splineTool()"""
    return launch('rigging_pipeline.tools.ui.rigx_splineTool_ui', 'launch_splineTool')


def launch_animRig():
    """Launch Animation Rigging - Simple shelf call: from rigging_pipeline.bootstrap import launch_animRig; launch_animRig()"""
    return launch('rigging_pipeline.tools.ui_core.rigx_animRig', 'launch_AnimRig')


def launch_finalize():
    """Launch Finalize - Simple shelf call: from rigging_pipeline.bootstrap import launch_finalize; launch_finalize()"""
    return launch('rigging_pipeline.tools.ui_core.rigx_finalize', 'launch_finalize')


def launch_playblastTurntable():
    """Launch Playblast Turntable - Simple shelf call: from rigging_pipeline.bootstrap import launch_playblastTurntable; launch_playblastTurntable()"""
    return launch('rigging_pipeline.tools.ui_core.rigx_playblastTurntable', 'launch_playblastTurntable')


def launch_crowdx():
    """Launch CrowdX - Simple shelf call: from rigging_pipeline.bootstrap import launch_crowdx; launch_crowdx()

    CrowdX is a separate tool package, so its src/ has to be on sys.path first.
    """
    from common_utils.path_resolver import get_maya_tool_path

    crowdx_root = get_maya_tool_path('CrowdX')
    if not crowdx_root:
        print("❌ CrowdX not found. Set CROWDX_PATH, or install to "
              "Q:/METAL/tools/PIPELINETOOLS/MAYA/CrowdX")
        return None

    crowdx_src = os.path.join(crowdx_root, 'src')
    if crowdx_src not in sys.path:
        sys.path.insert(0, crowdx_src)

    launch('crowd_pipeline.bootstrap', 'reload_all')
    return launch('crowd_pipeline', 'show_crowdx_window')


def launch_show_script(show_name, script_name):
    """
    Launch a show-specific script from src/shows/{show_name}/{script_name}.
    
    Dynamically imports/reloads the script module and runs its explicit entry point
    (`run()` preferred, fallback `main()`), if available. Useful for character-specific
    finalizers and show tools stored outside the core pipeline.
    
    Args:
        show_name: Show folder name (e.g., 'A6', 'Kantara')
        script_name: Script filename without .py extension (e.g., 'charMonster')
    
    Example:
        launch_show_script('A6', 'charMonster')
    """
    try:
        import importlib
        
        # Get the src directory by going up one level from rigging_pipeline
        import rigging_pipeline
        rig_pkg_dir = os.path.dirname(rigging_pipeline.__file__)
        src_dir = os.path.dirname(rig_pkg_dir)
        shows_dir = os.path.join(src_dir, "shows")
        
        # Add shows directory to sys.path if not already there
        if shows_dir not in sys.path:
            sys.path.insert(0, shows_dir)
        
        # Build the module path
        module_path = f"{show_name}.{script_name}"
        
        # Import and reload the module (to get latest changes)
        module = importlib.import_module(module_path)
        importlib.reload(module)

        # Run explicit entry points only when requested via launcher
        if hasattr(module, "run") and callable(module.run):
            return module.run()
        if hasattr(module, "main") and callable(module.main):
            return module.main()

        print(
            f"⚠️ Loaded {module_path}, but no callable entry point found. "
            "Define run() (or main()) to execute from Script Runner."
        )
        return module
    
    except ImportError as e:
        print(f"❌ Error importing {show_name}.{script_name}: {e}")
        import traceback
        traceback.print_exc()
        return None
    except Exception as e:
        print(f"❌ Error executing {show_name}.{script_name}: {e}")
        import traceback
        traceback.print_exc()
        return None


def reload_all():
    """Reload all rigX tools."""
    from common_utils.bootstrap_utils import reload_package, purge_modules
    from common_utils.notifications import show_notification

    # Display version information
    try:
        from version import get_detailed_version, get_version_string
        print(get_detailed_version())
        message = f"✅ {get_version_string()} - All Loaded Successfully!"
    except ImportError:
        print("⚠️ Version information not available")
        message = "✅ RigX: All Loaded Successfully!"

    has_errors = False

    show_notification(message, success=True)

    # Purge all existing rigging_pipeline modules
    try:
        purge_modules("rigging_pipeline")
    except Exception as e:
        print(f"❌ Error purging modules: {e}")
        has_errors = True

    # Reload core pipeline
    try:
        import rigging_pipeline
        reload_package(rigging_pipeline)
        print("✅ Core pipeline Loaded")
    except Exception as e:
        print(f"❌ Failed to reload core pipeline: {e}")
        has_errors = True

    # Auto-detect and reload ALL shows
    try:
        base_dir = os.path.dirname(__file__)
        repo_root = os.path.abspath(os.path.join(base_dir, "..", ".."))

        shows_dir = os.path.join(repo_root, "src", "shows")
        if not os.path.exists(shows_dir):
            shows_dir = os.path.join(repo_root, "shows")

        if os.path.exists(shows_dir):
            if shows_dir not in sys.path:
                sys.path.insert(0, shows_dir)
            for show_name in os.listdir(shows_dir):
                if not os.path.isdir(os.path.join(shows_dir, show_name)) or show_name.startswith('.'):
                    continue
                try:
                    if os.path.exists(os.path.join(shows_dir, show_name, "__init__.py")):
                        show_pkg = __import__(show_name)
                        reload_package(show_pkg)
                        print(f"✅ Show '{show_name}' loaded")
                except Exception as e:
                    print(f"⚠️ Failed to load show '{show_name}': {e}")
                    has_errors = True
    except Exception as e:
        print(f"❌ Error in show reload logic: {e}")
        has_errors = True

    if has_errors:
        show_notification("❌ RigX: Failed to Load Scripts", success=False)
