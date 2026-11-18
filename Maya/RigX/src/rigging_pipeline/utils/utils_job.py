# src/rigging_pipeline/utils/utils_job.py

import maya.cmds as cmds
import os
from pathlib import Path

# Get JOB_PATH safely - handle None case
_job_path_env = os.environ.get("JOB_PATH")
JOB_PATH = Path(_job_path_env) if _job_path_env else None

def get_job_info():
    """Get job information from JOB_PATH environment variable."""
    if JOB_PATH is None:
        return {
            "asset": "unknown",
            "shot": "unknown",
            "department": "unknown",
            "path": None
        }
    
    try:
        data = str(JOB_PATH).split(os.sep)
        if len(data) >= 2:
            return {
                "asset": data[-2] if len(data) > 1 else "unknown",
                "shot": data[-2] if len(data) > 1 else "unknown",
                "department": data[-1] if len(data) > 0 else "unknown",
                "path": JOB_PATH
            }
        else:
            return {
                "asset": "unknown",
                "shot": "unknown",
                "department": "unknown",
                "path": JOB_PATH
            }
    except Exception:
        return {
            "asset": "unknown",
            "shot": "unknown",
            "department": "unknown",
            "path": JOB_PATH if JOB_PATH else None
        }

def get_character_name():
    """Get character name from JOB_PATH (top group name/asset name) for set naming.
    Falls back to scene's top group name if JOB_PATH is not set."""
    character_name = ""
    
    # First try: Get from JOB_PATH
    try:
        job_info = get_job_info()
        character_name = job_info.get("asset", "")
        if character_name and character_name != "unknown":
            print(f"DEBUG get_character_name: Found from JOB_PATH: '{character_name}'")
            return character_name
    except Exception as e:
        print(f"DEBUG get_character_name: Error getting from JOB_PATH: {e}")
    
    # Fallback: Try to get from scene's top group
    try:
        import maya.cmds as cmds
        # Get top-level assemblies (excluding default cameras)
        top_nodes = cmds.ls(assemblies=True) or []
        excluded = {"persp", "top", "front", "side"}
        for node in top_nodes:
            short_name = cmds.ls(node, shortNames=True)[0] if node else ""
            if short_name not in excluded:
                # Check if it's not a camera
                shapes = cmds.listRelatives(node, shapes=True) or []
                if not any(cmds.nodeType(s) == "camera" for s in shapes):
                    print(f"DEBUG get_character_name: Found from scene top group: '{short_name}'")
                    return short_name
    except Exception as e:
        print(f"DEBUG get_character_name: Error getting from scene: {e}")
    
    print(f"DEBUG get_character_name: No character name found, returning empty string")
    return ""

def rename_set_if_exists(old_name, new_name):
    """Rename an existing set if it exists and new name doesn't exist.
    Returns the actual set name to use (either renamed or existing new_name).
    """
    if not new_name or new_name == old_name:
        return new_name if new_name else old_name
    
    # If new name already exists, use it
    if cmds.objExists(new_name):
        return new_name
    
    # If old name exists, rename it
    if cmds.objExists(old_name):
        # Do not rename any set containing "Top" (case-insensitive)
        if "top" in old_name.lower():
            print(f"Skipping rename of '{old_name}' - contains 'Top'")
            return old_name
        try:
            # Get all members of the old set before renaming
            members = cmds.sets(old_name, query=True) or []
            
            # Rename the set
            renamed = cmds.rename(old_name, new_name)
            print(f"✅ Renamed set '{old_name}' to '{new_name}'")
            
            # Return the new name
            return renamed
        except Exception as e:
            print(f"⚠️ Failed to rename set '{old_name}' to '{new_name}': {e}")
            # Fall back to old name if rename fails
            return old_name
    
    # Neither exists, return new name (will be created)
    return new_name