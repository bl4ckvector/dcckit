import json
import os
from pathlib import Path
import sys



# In standalone context METAL_ROOT must point to the metal/ package dir
# (production default Q:\METAL\metal; set METAL_ROOT for dev machines)
root_path = Path(os.environ.get("METAL_ROOT", r"Q:\METAL\metal"))
def get_env(key):
    # Env path
    env_path = root_path /"env.json"
    with open(env_path, "r") as file:
        env_data = json.load(file)
    # Get the value from the env.json file
    value = env_data.get(key)
    if value is None:
        raise KeyError(f"Key '{key}' not found in env.json")
    return value


# Define the USD installation path
USD_ROOT = get_env("USD_PATH")
if not Path(USD_ROOT).exists():
    USD_ROOT = get_env("B_USD_PATH")

def setup_usd_environment(verbose=False):
    # IF PRMAN_ENABLED
    prman_enabled = False#get_env("PRMAN_ENABLED")

    if prman_enabled:
        print("Setting up environment for Houdini with USD and PRMan...")
        # Set your Houdini install directory (HFS)
        HFS = r"C:\Program Files\Side Effects Software\Houdini 20.5.522"
        HB = os.path.join(HFS, "bin")

        # Handy shortcuts
        H = HFS
        HH = os.path.join(H, "houdini")
        HHC = os.path.join(HH, "config")
        HHP = os.path.join(HH, "python311")
        HT = os.path.join(H, "toolkit")

        # Update environment variables
        os.environ["HFS"] = HFS
        os.environ["HB"] = HB
        os.environ["H"] = H
        os.environ["HH"] = HH
        os.environ["HHC"] = HHC
        os.environ["HHP"] = HHP
        os.environ["HT"] = HT

        # Append Houdini bin to PATH
        os.environ["PATH"] = HB + os.pathsep + os.environ.get("PATH", "") + os.pathsep + os.path.join(HFS, "dso") + os.pathsep + os.path.join(HFS, "python311") + os.pathsep + os.path.join(HFS, "python311","lib", "site-packages") + os.pathsep + os.path.join(HFS, "toolkit", "include")
        os.environ["PYTHONPATH"] = os.path.join(HFS, "python311") + os.pathsep + os.path.join(HFS, "python311","lib", "site-packages") + os.pathsep + os.environ.get("PYTHONPATH", "")
        sys.path.insert(0, os.path.join(USD_ROOT, "lib", "python"))
        sys.path.insert(0, os.path.join(HFS, "python311", "lib", "site-packages"))
        # Houdini version info
        os.environ["HOUDINI_MAJOR_RELEASE"] = "20"
        os.environ["HOUDINI_MINOR_RELEASE"] = "5"
        os.environ["HOUDINI_BUILD_VERSION"] = "522"
        os.environ["HOUDINI_VERSION"] = f"{os.environ['HOUDINI_MAJOR_RELEASE']}.{os.environ['HOUDINI_MINOR_RELEASE']}.{os.environ['HOUDINI_BUILD_VERSION']}"

        # Build info (optional, for plugins/tools depending on these)
        os.environ["HOUDINI_BUILD_KERNEL"] = "10.0.19045"
        os.environ["HOUDINI_BUILD_PLATFORM"] = "Windows"
        os.environ["HOUDINI_BUILD_COMPILER"] = "19.35.32217.1"

        # HIH path (user-specific Houdini config folder)
        USER_HOME = os.environ.get("USERPROFILE", os.path.expanduser("~"))
        os.environ["HIH"] = os.path.join(USER_HOME, f"houdini{os.environ['HOUDINI_MAJOR_RELEASE']}.{os.environ['HOUDINI_MINOR_RELEASE']}")
        os.environ["HIS"] = HH
        os.environ["PXR_PLUGINPATH_NAME"] = os.path.join(HB, "usd_plugins") + os.pathsep + os.environ.get("PXR_PLUGINPATH_NAME", "")

    else:
        # Set USD environment variables
        usd_bin = os.path.join(USD_ROOT, "bin")
        usd_lib = os.path.join(USD_ROOT, "lib")
        usd_libs = os.path.join(USD_ROOT, "libraries")
        
        os.environ["PATH"] = usd_bin + os.pathsep + usd_lib + os.pathsep + usd_libs + os.pathsep + os.environ.get("PATH", "")
        os.environ["PYTHONPATH"] = os.path.join(USD_ROOT, "lib", "python") + os.pathsep + os.environ.get("PYTHONPATH", "")
        # os.environ["PYTHONHOME"] = "C:/METAL/TOOLS/METAL/_internal"
        os.environ["PXR_PLUGINPATH_NAME"] = os.path.join(USD_ROOT, "plugin")
        # Restrict WindowsImportWrapper (pxr/Tf/__init__.py) to only USD dirs.
        # Without this it scans all of PATH, picking up old vcruntime from apps like ImageMagick.
        os.environ["PXR_USD_WINDOWS_DLL_PATH"] = usd_bin + os.pathsep + usd_lib + os.pathsep + usd_libs

        # FIX for Python 3.8+ DLL loading on Windows
        if hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(usd_bin)
                os.add_dll_directory(usd_lib)
            except Exception as e:
                print(f"Warning: Failed to add DLL directories: {e}")

        # Add to sys.path (optional, if PYTHONPATH doesn't take effect)
        sys.path.insert(0, os.path.join(USD_ROOT, "lib", "python"))