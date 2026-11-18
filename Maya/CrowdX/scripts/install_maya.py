#!/usr/bin/env python3
"""Install CrowdX shelf and icons into Maya preferences."""

import os
import shutil
import sys
from pathlib import Path

# common_utils lives at Maya/common_utils; this script is at Maya/CrowdX/scripts/.
# Imported flat rather than as common_utils.install_utils so the installer still
# runs under plain Python (the package __init__ pulls in maya.cmds).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "common_utils"))
from install_utils import write_inplace_path_setup  # noqa: E402


def get_maya_prefs_path():
    if sys.platform == "win32":
        return Path(os.path.expanduser("~/Documents/maya"))
    if sys.platform == "darwin":
        return Path(os.path.expanduser("~/Library/Preferences/Autodesk/maya"))
    return Path(os.path.expanduser("~/maya"))


def install_to_maya(crowdx_root: Path, maya_version=None) -> bool:
    maya_prefs = get_maya_prefs_path()
    if not maya_prefs.exists():
        print(f"Maya preferences folder not found: {maya_prefs}")
        return False

    maya_versions = [d for d in maya_prefs.iterdir() if d.is_dir() and d.name.isdigit()]
    if not maya_versions:
        print(f"No Maya version folders found in: {maya_prefs}")
        return False

    if maya_version:
        target = maya_prefs / maya_version
        if not target.exists():
            print(f"Maya version {maya_version} not found")
            return False
        maya_versions = [target]

    shelf_src = crowdx_root / "config" / "shelves" / "shelf_CrowdX.mel"
    icons_src = crowdx_root / "config" / "icons"

    for maya_ver_path in maya_versions:
        print(f"Installing to Maya {maya_ver_path.name}...")

        if shelf_src.exists():
            shelf_dst = maya_ver_path / "prefs" / "shelves" / "shelf_CrowdX.mel"
            shelf_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(shelf_src, shelf_dst)
            print(f"  Shelf: {shelf_dst}")
        else:
            print(f"  Shelf not found: {shelf_src}")
            return False

        if icons_src.exists():
            icons_dst = maya_ver_path / "prefs" / "icons"
            icons_dst.mkdir(parents=True, exist_ok=True)
            for icon_file in icons_src.glob("crowdX_*.png"):
                shutil.copy2(icon_file, icons_dst)
                print(f"  Icon: {icon_file.name}")
        else:
            print(f"  Icons folder not found: {icons_src}")

        # Make `import crowd_pipeline` work at Maya startup so the shelf button
        # stays a one-liner. The package is left in place, not copied.
        write_inplace_path_setup(maya_ver_path.name, crowdx_root, "crowd_pipeline")

    return True


def main():
    print("CrowdX Maya Installation")
    print("=" * 40)

    crowdx_root = Path(__file__).parent.parent
    if not (crowdx_root / "src" / "crowd_pipeline").exists():
        print("Error: CrowdX source not found.")
        return 1

    icon_script = crowdx_root / "scripts" / "generate_crowdx_icon.py"
    if icon_script.exists():
        import subprocess

        subprocess.run([sys.executable, str(icon_script)], check=False)

    if install_to_maya(crowdx_root):
        print("\nCrowdX installation completed.")
        print("Restart Maya or reload the CrowdX shelf to see the new icon.")
        return 0

    print("\nInstallation failed.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
