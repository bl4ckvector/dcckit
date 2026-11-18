#!/usr/bin/env python3
"""
Copy the validator icon to Maya's prefs/icons folder.
This ensures Maya can find the icon when loading the shelf.
"""

import os
import shutil
from pathlib import Path

def copy_validator_icon():
    """Copy validator icon to Maya prefs/icons folder."""
    # Get the script directory and find the icon
    script_dir = Path(__file__).parent
    qubex_root = script_dir.parent
    icon_source = qubex_root / "config" / "icons" / "qubeX_icon_validator.png"
    
    if not icon_source.exists():
        print(f"Error: Icon not found at {icon_source}")
        return False
    
    # Find Maya versions in user's Documents
    maya_docs = Path.home() / "Documents" / "maya"
    if not maya_docs.exists():
        print(f"Error: Maya documents folder not found at {maya_docs}")
        return False
    
    # Get all Maya versions
    maya_versions = [d for d in maya_docs.iterdir() if d.is_dir() and d.name.isdigit()]
    
    if not maya_versions:
        print("No Maya versions found in Documents/maya")
        return False
    
    copied_count = 0
    for maya_version in maya_versions:
        icons_dir = maya_version / "prefs" / "icons"
        icons_dir.mkdir(parents=True, exist_ok=True)
        
        icon_dest = icons_dir / "qubeX_icon_validator.png"
        try:
            shutil.copy2(icon_source, icon_dest)
            print(f"Copied icon to: {icon_dest}")
            copied_count += 1
        except Exception as e:
            print(f"Error copying to {icon_dest}: {e}")
    
    if copied_count > 0:
        print(f"\nSuccessfully copied validator icon to {copied_count} Maya version(s)")
        print("Please reload the shelf in Maya to see the icon.")
        return True
    else:
        print("Failed to copy icon to any Maya version")
        return False

if __name__ == "__main__":
    print("Copying QubeX Validator Icon to Maya...")
    print("=" * 50)
    copy_validator_icon()
