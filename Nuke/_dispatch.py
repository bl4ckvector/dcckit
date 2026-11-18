"""Fan DCCKIT's Nuke tools onto Nuke's plugin path.

Nuke auto-runs ``init.py``/``menu.py`` for every NUKE_PATH entry but does **not**
recurse into subfolders. DCCKIT lays its Nuke tools out as ``{root}/Nuke/<tool>/``,
so this one NUKE_PATH entry (``{root}/Nuke``) dispatches: it adds each tool subdir to
Nuke's plugin path, and Nuke then sources that subdir's ``init.py`` (init phase) or
``menu.py`` (menu phase) itself.

``nuke`` is injected by the caller so this is unit-testable with a fake.
"""
from __future__ import annotations

import os
from typing import List, Optional


def tool_dirs(nuke_root: str) -> List[str]:
    """Immediate tool subdirs of ``nuke_root`` (posix, sorted). Hidden/private names
    (``.`` / ``_`` prefix) and non-dirs are skipped."""
    if not os.path.isdir(nuke_root):
        return []
    out = []
    for name in sorted(os.listdir(nuke_root)):
        if name.startswith((".", "_")):
            continue
        full = os.path.join(nuke_root, name)
        if os.path.isdir(full):
            out.append(full.replace("\\", "/"))
    return out


def register(nuke, nuke_root: Optional[str] = None) -> List[str]:
    """Add every DCCKIT Nuke tool subdir to Nuke's plugin path. Returns the dirs
    added. Idempotent (``pluginAddPath`` de-dupes) so it is safe to call in both the
    init and menu phases. Never raises: one bad tool must not abort Nuke startup.
    """
    root = nuke_root or os.path.dirname(os.path.abspath(__file__))
    added = []
    for tool in tool_dirs(root):
        try:
            nuke.pluginAddPath(tool)
            added.append(tool)
        except Exception as exc:  # noqa: BLE001
            import sys
            sys.stderr.write("DCCKIT Nuke: could not add %s: %s\n" % (tool, exc))
    return added
