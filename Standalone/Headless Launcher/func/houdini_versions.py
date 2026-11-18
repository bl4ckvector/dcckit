"""Houdini version detection + install resolution (GUI-process safe -- NO hou/pxr/Qt imports).

DIVERGES FROM MONOLITH (Harshal-directed, 2026-06-27): the monolith assumes a single
hardcoded Houdini (20.5.445). Artists submit a mix of 20.x and 21.x scenes; a scene must be
analyzed/rendered with a MATCHING Houdini, else its LOP/Karma HDAs do not cook (USD stage
None, rop.render -> hou.OperationFailed). This module:
  - reads the Houdini version straight from a .hip header (no hython needed), and
  - resolves the matching installed Houdini (scan C:\\Program Files\\Side Effects Software).

ASCII-only. Pure stdlib (os/re/glob). Safe to import from any GUI-process module.
"""
import os
import re
import glob

# Standard Windows install root for SideFX Houdini.
DEFAULT_SES_ROOT = r"C:\Program Files\Side Effects Software"

# .hip header carries a line like: set -g HoudiniVersion = "21.0.440"
_HIP_VER_RE = re.compile(rb'HoudiniVersion[^"\n]{0,8}"?([0-9]+)\.([0-9]+)\.([0-9]+)')
# Fallback: a bare 2X.Y.ZZZ token in the header.
_HIP_VER_FALLBACK_RE = re.compile(rb'\b(2[0-9])\.([0-9])\.([0-9]{2,4})\b')
# Install dir basename like: "Houdini 21.0.440"
_DIR_RE = re.compile(r"Houdini\s+([0-9]+)\.([0-9]+)\.([0-9]+)", re.IGNORECASE)


def read_hip_version(hip_path, head_bytes=200000):
    """Return (major, minor, build) ints parsed from the .hip header, or None.

    Reads only the first ~200 KB in binary -- fast and works on any drive, no hython."""
    try:
        with open(hip_path, "rb") as f:
            head = f.read(head_bytes)
    except Exception:
        return None
    m = _HIP_VER_RE.search(head)
    if not m:
        m = _HIP_VER_FALLBACK_RE.search(head)
    if not m:
        return None
    try:
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except (ValueError, TypeError):
        return None


def major_minor_for_hip(hip_path):
    """Return 'major.minor' (e.g. '21.0') for a .hip, or None if undetectable."""
    v = read_hip_version(hip_path)
    return ("%d.%d" % (v[0], v[1])) if v else None


def scan_installed_houdini(root=DEFAULT_SES_ROOT):
    """Return [(major, minor, build, install_dir), ...] for installs that have bin\\hython.exe."""
    out = []
    try:
        for d in glob.glob(os.path.join(root, "Houdini *")):
            base = os.path.basename(d)
            m = _DIR_RE.match(base)
            if not m:
                continue
            if os.path.isfile(os.path.join(d, "bin", "hython.exe")):
                out.append((int(m.group(1)), int(m.group(2)), int(m.group(3)), d))
    except Exception:
        pass
    return out


def resolve_install_dir(major, minor, build=None, root=DEFAULT_SES_ROOT):
    """Best install dir for major.minor: prefer the exact build, else the highest build of
    that major.minor. Returns the install dir or None."""
    same = [i for i in scan_installed_houdini(root) if i[0] == major and i[1] == minor]
    if not same:
        return None
    if build is not None:
        for i in same:
            if i[2] == build:
                return i[3]
    same.sort(key=lambda i: i[2], reverse=True)  # highest build wins
    return same[0][3]


def houdini_dir_for_hip(hip_path, fallback_dir=None, root=DEFAULT_SES_ROOT):
    """Resolve the install dir matching the .hip's version.

    Returns (install_dir, info_msg). install_dir is fallback_dir when the version can't be
    detected or no matching install exists. info_msg is an ASCII one-liner for logging."""
    v = read_hip_version(hip_path)
    if not v:
        return fallback_dir, "[WARN] could not detect Houdini version from .hip; using fallback=%s" % (fallback_dir,)
    d = resolve_install_dir(v[0], v[1], v[2], root)
    if d:
        return d, "[OK] scene Houdini %d.%d.%d -> %s" % (v[0], v[1], v[2], d)
    return fallback_dir, "[WARN] scene Houdini %d.%d.%d not installed here; using fallback=%s" % (v[0], v[1], v[2], fallback_dir)


def hython_for_hip(hip_path, fallback_dir=None, root=DEFAULT_SES_ROOT):
    """Resolve the hython.exe matching the .hip's version.

    Returns (hython_exe_or_None, install_dir_or_None, info_msg)."""
    d, info = houdini_dir_for_hip(hip_path, fallback_dir, root)
    if d:
        exe = os.path.join(d, "bin", "hython.exe")
        if os.path.isfile(exe):
            return exe, d, info
        return None, d, info + " [WARN] no bin\\hython.exe under that dir"
    return None, None, info


def newest_installed_dir(root=DEFAULT_SES_ROOT):
    """Highest-version installed Houdini dir (for a sensible default), or None."""
    installs = scan_installed_houdini(root)
    if not installs:
        return None
    installs.sort(key=lambda i: (i[0], i[1], i[2]), reverse=True)
    return installs[0][3]
