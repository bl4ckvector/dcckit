"""
install_utils.py — shared Maya package installer for QubeX and AnimX.

Usage in a tool's install_maya.py:
    from common_utils.install_utils import run_package_install
    run_package_install(
        toolkit_name="QubeX Model Toolkit",
        package_name="model_pipeline",
        icon_prefix="qubeX_",
        src_subdir="model_pipeline",
        usage_msg="from model_pipeline import show_model_toolkit_window\nshow_model_toolkit_window()",
    )
"""

import sys
import shutil
from pathlib import Path


def get_maya_versions():
    """Return sorted (newest-first) list of Maya version strings found in ~/Documents/maya."""
    maya_dir = Path.home() / "Documents" / "maya"
    if not maya_dir.exists():
        return []
    return sorted(
        [item.name for item in maya_dir.iterdir() if item.is_dir() and item.name.isdigit()],
        reverse=True,
    )


def install_package_to_maya(version, toolkit_path, package_name, icon_prefix):
    """Copy a pipeline package into a specific Maya version's scripts folder.

    Args:
        version (str): Maya version string, e.g. '2024'.
        toolkit_path (Path): Path to the src/<package_name> directory.
        package_name (str): Python package name (e.g. 'model_pipeline').
        icon_prefix (str): Glob prefix for icons (e.g. 'qubeX_').

    Returns:
        bool: True on success.
    """
    maya_dir = Path.home() / "Documents" / "maya" / version
    scripts_dir = maya_dir / "scripts"
    icons_dir = maya_dir / "prefs" / "icons"

    scripts_dir.mkdir(parents=True, exist_ok=True)
    icons_dir.mkdir(parents=True, exist_ok=True)

    # Copy icons
    shelf_icons_dir = toolkit_path.parent.parent / "config" / "icons"
    if shelf_icons_dir.exists():
        for icon_file in shelf_icons_dir.glob(f"{icon_prefix}*.png"):
            shutil.copy2(icon_file, icons_dir)
            print(f"  ✓ Copied icon: {icon_file.name}")

    # Copy package
    toolkit_dest = scripts_dir / package_name
    if toolkit_dest.exists():
        shutil.rmtree(toolkit_dest)
    shutil.copytree(toolkit_path, toolkit_dest)

    # Update userSetup.py
    user_setup = scripts_dir / "userSetup.py"
    env_var = package_name.upper().replace('_', '') + '_PATH'
    icons_env_var = icon_prefix.rstrip('_').upper() + '_ICONS_PATH'
    setup_block = f"""
# {package_name} — auto-setup (written by install_utils)
import sys, os
os.environ.setdefault('{env_var}', r'{scripts_dir}')
os.environ.setdefault('{icons_env_var}', r'{icons_dir}')
_toolkit_path = r'{scripts_dir}'
if _toolkit_path not in sys.path:
    sys.path.insert(0, _toolkit_path)
_xbm = os.environ.get('XBMLANGPATH', '')
if r'{icons_dir}' not in _xbm:
    os.environ['XBMLANGPATH'] = (_xbm + ';' if _xbm else '') + r'{icons_dir}'
try:
    import {package_name}
    print('{package_name} loaded successfully')
except ImportError as e:
    print(f'Failed to load {package_name}: {{e}}')
"""
    if user_setup.exists():
        existing = user_setup.read_text()
        if package_name not in existing:
            with open(user_setup, "a") as f:
                f.write(setup_block)
    else:
        user_setup.write_text(setup_block)

    print(f"  ✓ Installed to Maya {version}")
    return True


def write_inplace_path_setup(version, tool_root, package_name):
    """Point a Maya version at a tool package in place, without copying it.

    Unlike install_package_to_maya(), the package stays where it is (repo
    checkout or Q: deployment) and userSetup.py just puts <tool_root>/src and
    the Maya/ root on sys.path. Use this for tools that must stay
    hot-reloadable from their source location.

    Args:
        version (str): Maya version string, e.g. '2024'.
        tool_root (Path | str): Tool root, e.g. .../Maya/CrowdX.
        package_name (str): Python package name (e.g. 'crowd_pipeline').

    Returns:
        bool: True on success.
    """
    tool_root = Path(tool_root)
    src_dir = tool_root / "src"
    maya_root = tool_root.parent  # Maya/ - holds common_utils
    icons_dir = tool_root / "config" / "icons"

    if not (src_dir / package_name).is_dir():
        print(f"  Package not found at {src_dir / package_name}")
        return False

    scripts_dir = Path.home() / "Documents" / "maya" / version / "scripts"
    scripts_dir.mkdir(parents=True, exist_ok=True)
    user_setup = scripts_dir / "userSetup.py"

    env_var = f"{tool_root.name.upper()}_PATH"
    icons_env_var = f"{tool_root.name.upper()}_ICONS_PATH"
    start = f"# >>> {package_name} in-place path setup (install_utils) >>>"
    end = f"# <<< {package_name} in-place path setup (install_utils) <<<"

    block = f"""{start}
import sys as _sys, os as _os
_os.environ.setdefault('{env_var}', r'{tool_root}')
_os.environ.setdefault('{icons_env_var}', r'{icons_dir}')
for _p in (r'{src_dir}', r'{maya_root}'):
    if _os.path.isdir(_p) and _p not in _sys.path:
        _sys.path.insert(0, _p)
_xbm = _os.environ.get('XBMLANGPATH', '')
if r'{icons_dir}' not in _xbm:
    _os.environ['XBMLANGPATH'] = (_xbm + ';' if _xbm else '') + r'{icons_dir}'
{end}
"""

    existing = user_setup.read_text(encoding="utf-8") if user_setup.exists() else ""
    if start in existing and end in existing:
        # Drop the previous block so a moved checkout leaves no stale path behind
        existing = existing.split(start)[0] + existing.split(end, 1)[1]
    existing = existing.rstrip()
    user_setup.write_text(
        (existing + "\n\n" if existing else "") + block, encoding="utf-8"
    )

    print(f"  Path setup: {user_setup} -> {src_dir}")
    return True


def run_package_install(toolkit_name, package_name, icon_prefix, src_subdir, usage_msg):
    """Interactive installer entry point shared by QubeX and AnimX.

    Args:
        toolkit_name (str): Display name (e.g. 'QubeX Model Toolkit').
        package_name (str): Python package name (e.g. 'model_pipeline').
        icon_prefix (str): Icon glob prefix (e.g. 'qubeX_').
        src_subdir (str): Subdirectory inside src/ containing the package.
        usage_msg (str): Post-install usage instructions to print.
    """
    print(f"{toolkit_name} - Maya Installation")
    print("=" * 40)

    # Resolve toolkit path: install script is at <tool>/scripts/install_maya.py
    import os
    script_dir = Path(os.path.abspath(sys.argv[0] if __name__ == "__main__" else __file__))
    # Allow callers to override via INSTALL_SCRIPT_DIR env (set by each tool's install_maya.py)
    caller_dir = Path(os.environ.get("_INSTALL_CALLER_DIR", str(script_dir.parent)))
    tool_root = caller_dir.parent
    toolkit_path = tool_root / "src" / src_subdir

    if not toolkit_path.exists():
        print(f"Error: Package not found at {toolkit_path}")
        return False

    maya_versions = get_maya_versions()
    if not maya_versions:
        print("No Maya installations found in ~/Documents/maya/")
        return False

    print(f"Found Maya versions: {', '.join(maya_versions)}")
    install_all = input("Install to all versions? (y/n): ").lower().startswith("y")

    if install_all:
        for version in maya_versions:
            install_package_to_maya(version, toolkit_path, package_name, icon_prefix)
    else:
        print("Available versions:")
        for i, version in enumerate(maya_versions, 1):
            print(f"  {i}. Maya {version}")
        try:
            choice = int(input("Select version (number): ")) - 1
            if 0 <= choice < len(maya_versions):
                install_package_to_maya(maya_versions[choice], toolkit_path, package_name, icon_prefix)
            else:
                print("Invalid selection")
                return False
        except ValueError:
            print("Invalid input")
            return False

    print("\nInstallation complete!")
    print(f"Restart Maya to use {toolkit_name}.")
    print(f"\nTo launch the toolkit, run:\n  {usage_msg}")
    return True
