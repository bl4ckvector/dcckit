"""Preflight for build.bat - refuse to build an exe that will crash on convert.

Nuitka bundles the MSVC runtime it finds next to shiboken6, not the system copy.
PySide6 < 6.9 ships MSVCP140.dll 14.29, and OpenImageIO 3.1 built against a newer
STL faults on the first ImageBuf read when bound to it. Inside the frozen exe the
application directory wins DLL resolution, so import order cannot rescue it and
nothing fails at build time - you get a converter that opens fine and dies the
moment someone hits Convert.

14.39 (PySide6 6.9.1, which the studio python runs) is verified good.
"""

import ctypes
import os
import sys

MIN_VERSION = (14, 39)


def file_version(path):
    """Return the DLL's file version as an (major, minor) tuple, or None."""
    size = ctypes.windll.version.GetFileVersionInfoSizeW(path, None)
    if not size:
        return None
    buf = ctypes.create_string_buffer(size)
    ctypes.windll.version.GetFileVersionInfoW(path, 0, size, buf)
    ptr = ctypes.c_void_p()
    length = ctypes.c_uint()
    ctypes.windll.version.VerQueryValueW(buf, "\\", ctypes.byref(ptr), ctypes.byref(length))
    fixed = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint * 4)).contents
    ms = fixed[2]
    return (ms >> 16, ms & 0xFFFF)


def main():
    try:
        import shiboken6
    except ImportError:
        print("[build] ERROR: PySide6/shiboken6 not installed in this interpreter.")
        return 1

    dll = os.path.join(os.path.dirname(shiboken6.__file__), "msvcp140.dll")
    if not os.path.exists(dll):
        print(f"[build] WARNING: no bundled msvcp140.dll at {dll}; skipping check.")
        return 0

    version = file_version(dll)
    if version is None:
        print(f"[build] WARNING: could not read version of {dll}; skipping check.")
        return 0

    shown = ".".join(str(p) for p in version)
    if version < MIN_VERSION:
        need = ".".join(str(p) for p in MIN_VERSION)
        print(f"[build] ERROR: shiboken6 ships MSVCP140.dll {shown}, need >= {need}.")
        print(f"  {dll}")
        print("  Nuitka would bundle that DLL next to OpenImageIO, and the exe would")
        print("  segfault on the first conversion - with no error message at all.")
        print("  Fix: pip install --upgrade \"PySide6>=6.9.1\"  (matches the studio python)")
        return 1

    print(f"[build] OK: shiboken6 MSVCP140.dll {shown} (>= {'.'.join(str(p) for p in MIN_VERSION)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
