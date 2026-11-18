"""Resolve DCCKIT tool paths, DCCKIT_ROOT-first.

DCCKIT ships to the workstation under one root (``DCCKIT_ROOT``, set by the TARS
launcher or the deploy step) laid out per DCC::

    {DCCKIT_ROOT}/Maya/<tool>
    {DCCKIT_ROOT}/Houdini/<tool>
    {DCCKIT_ROOT}/Nuke/<tool>

Resolution order for a tool:
  1. ``{TOOL}_PATH`` environment variable (a dev working copy wins, as in METAL).
  2. ``{DCCKIT_ROOT}/{Dcc}/{tool}``.

``DCCKIT_ROOT`` itself is read from the env, or inferred from this file's location
(``.../Maya/common_utils/path_resolver.py`` -> the repo root) so a dev running out
of a checkout needs no env at all.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

#: dcc key -> the per-DCC subdir DCCKIT lays its tools out under. Matches the TARS
#: launch seam (tars.services.jobs.bootstrap._DCCKIT_SUBDIR).
_SUBDIR = {"maya": "Maya", "houdini": "Houdini", "nuke": "Nuke"}


def _norm(path: str) -> str:
    return path.strip().replace("\\", "/").rstrip("/")


def dcckit_root() -> str:
    """The DCCKIT install root (posix). ``DCCKIT_ROOT`` if set, else inferred from
    this file's location so a checkout runs with no configuration."""
    env = os.environ.get("DCCKIT_ROOT", "").strip()
    if env:
        return _norm(env)
    # .../Maya/common_utils/path_resolver.py -> parents[2] is the repo root.
    return Path(__file__).resolve().parents[2].as_posix()


def dcc_root(dcc: str = "maya") -> str:
    """The per-DCC discovery root, e.g. ``{DCCKIT_ROOT}/Maya``."""
    return "%s/%s" % (dcckit_root(), _SUBDIR[dcc])


def tool_path(tool_name: str, dcc: str = "maya") -> Optional[str]:
    """Absolute path to a named tool, or ``None`` if it is not on disk.

    A ``{TOOL}_PATH`` env var (e.g. ``RIGX_PATH``) overrides the deployed copy, for
    a TD running a tool straight from a working copy.
    """
    override = os.environ.get("%s_PATH" % tool_name.upper(), "").strip()
    if override:
        base = _norm(override)
        # A dev working copy or a rez package root points straight AT the tool (it has
        # a src/, or is named for the tool) -- use it as-is. rez sets {TOOL}_PATH to the
        # package {root}, which is exactly this case, so one env hook serves both models.
        if os.path.isdir(os.path.join(base, "src")) or base.lower().endswith(tool_name.lower()):
            if os.path.isdir(base):
                return base
        # Otherwise the override is a parent holding {Dcc}/{tool}.
        nested = "%s/%s/%s" % (base, _SUBDIR[dcc], tool_name)
        if os.path.isdir(nested):
            return nested

    candidate = "%s/%s" % (dcc_root(dcc), tool_name)
    return candidate if os.path.isdir(candidate) else None


# -- back-compat with the pre-DCCKIT common_utils API ---------------------------
# The migrated tools call these names (33+ call sites); keep them as thin aliases
# over the DCCKIT-root resolution so no tool code has to change.
def get_maya_tool_path(tool_name: str) -> Optional[str]:
    """Deprecated alias for ``tool_path(tool_name, "maya")``."""
    return tool_path(tool_name, "maya")


def get_maya_root(tool_name: str = "RigX") -> Optional[str]:
    """Deprecated alias: the Maya/ discovery root. ``tool_name`` is ignored (the old
    signature resolved the root *via* a tool; DCCKIT knows it directly)."""
    return dcc_root("maya")
