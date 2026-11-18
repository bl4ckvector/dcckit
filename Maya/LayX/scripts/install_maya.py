#!/usr/bin/env python3
"""LayX — Layout Pipeline — Maya Installation Script (standalone, no Maya required)."""

import os
import sys
import shutil
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

_SCRIPT_DIR  = Path(os.path.abspath(__file__)).parent          # LayX/scripts/
_TOOL_ROOT   = _SCRIPT_DIR.parent                              # LayX/
_SRC_DIR     = _TOOL_ROOT / "src" / "lay_pipeline"            # LayX/src/lay_pipeline/
_ICONS_DIR   = _TOOL_ROOT / "config" / "icons"                # LayX/config/icons/
_SHELF_MEL   = _TOOL_ROOT / "config" / "shelves" / "shelf_LayX.mel"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_maya_versions():
    maya_dir = Path.home() / "Documents" / "maya"
    if not maya_dir.exists():
        return []
    return sorted(
        [d.name for d in maya_dir.iterdir() if d.is_dir() and d.name.isdigit()],
        reverse=True,
    )


def install_to_version(version: str) -> bool:
    maya_dir    = Path.home() / "Documents" / "maya" / version
    scripts_dir = maya_dir / "scripts"
    icons_dir   = maya_dir / "prefs" / "icons"

    scripts_dir.mkdir(parents=True, exist_ok=True)
    icons_dir.mkdir(parents=True, exist_ok=True)

    # ── Copy package ──────────────────────────────────────────────────
    dest_pkg = scripts_dir / "lay_pipeline"
    if dest_pkg.exists():
        shutil.rmtree(dest_pkg)
    shutil.copytree(_SRC_DIR, dest_pkg)
    print(f"  ✓ Copied lay_pipeline → {dest_pkg}")

    # ── Copy icons ────────────────────────────────────────────────────
    if _ICONS_DIR.exists():
        for icon in _ICONS_DIR.glob("layX_*.png"):
            shutil.copy2(icon, icons_dir)
            print(f"  ✓ Copied icon: {icon.name}")

    # ── Update userSetup.py ───────────────────────────────────────────
    user_setup = scripts_dir / "userSetup.py"
    block = f"""
# lay_pipeline — auto-setup (written by LayX install_maya.py)
import sys, os
_layx_scripts = r'{scripts_dir}'
if _layx_scripts not in sys.path:
    sys.path.insert(0, _layx_scripts)
_layx_icons = r'{icons_dir}'
_xbm = os.environ.get('XBMLANGPATH', '')
if _layx_icons not in _xbm:
    os.environ['XBMLANGPATH'] = (_xbm + ';' if _xbm else '') + _layx_icons
try:
    import lay_pipeline
    print('lay_pipeline loaded successfully')
except ImportError as e:
    print(f'Failed to load lay_pipeline: {{e}}')
"""
    existing = user_setup.read_text(encoding="utf-8") if user_setup.exists() else ""
    if "lay_pipeline" not in existing:
        with open(user_setup, "a", encoding="utf-8") as f:
            f.write(block)
        print(f"  ✓ Updated userSetup.py")
    else:
        print(f"  ℹ  userSetup.py already contains lay_pipeline entry")

    print(f"  ✓ Installed to Maya {version}")
    return True


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("LayX — Layout Pipeline — Maya Installation")
    print("=" * 42)

    if not _SRC_DIR.exists():
        print(f"ERROR: Package source not found at {_SRC_DIR}")
        sys.exit(1)

    versions = get_maya_versions()
    if not versions:
        print("ERROR: No Maya installations found in ~/Documents/maya/")
        sys.exit(1)

    print(f"Found Maya versions: {', '.join(versions)}\n")
    answer = input("Install to all versions? (y/n): ").strip().lower()

    if answer.startswith("y"):
        for v in versions:
            install_to_version(v)
    else:
        for i, v in enumerate(versions, 1):
            print(f"  {i}. Maya {v}")
        try:
            choice = int(input("Select version (number): ")) - 1
            if 0 <= choice < len(versions):
                install_to_version(versions[choice])
            else:
                print("Invalid selection.")
                sys.exit(1)
        except ValueError:
            print("Invalid input.")
            sys.exit(1)

    print("\nInstallation complete!")
    print("Restart Maya, then source the shelf in the Script Editor (MEL tab):")
    print(f'\n  source "{_SHELF_MEL}";\n')
