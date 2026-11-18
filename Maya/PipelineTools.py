"""DCCKIT's Maya loader -- the entry point TARS calls at Maya launch.

The TARS launcher puts ``{DCCKIT_ROOT}/Maya`` on PYTHONPATH and then
``tars.dccui.maya.bootstrap.initialize()`` calls ``PipelineTools.Initialize(dept)``
(dept = the job-in department it exported as ``TARS_DEPARTMENT``). This loads every
Maya tool the manifest lists, shows only the shelves that department should see, and
removes the ones Maya restored from a previous, different session.

Data-driven: the tool list and each tool's shelf/reload come from
``version_manifest.json`` (``maya_load`` block), so adding a tool is a manifest entry
plus a tool folder -- no change here. ``maya`` is imported lazily inside the
functions that touch it, so this module imports cleanly under CI with no Maya.
"""
from __future__ import annotations

import os
import sys
import traceback
from importlib import reload
from typing import Dict


def _bootstrap_sys_path() -> None:
    """Ensure ``{DCCKIT_ROOT}/Maya`` is importable so ``common_utils`` resolves.
    Uses only this file's own location, before any common_utils import."""
    maya_root = os.path.dirname(os.path.abspath(__file__))
    if maya_root not in sys.path:
        sys.path.insert(0, maya_root)


_bootstrap_sys_path()

from common_utils import manifest, path_resolver, shelf_policy  # noqa: E402


def _add_icons(icons_path: str) -> None:
    """Add ``icons_path`` to XBMLANGPATH so the tool's shelf icons resolve."""
    if not os.path.isdir(icons_path):
        return
    sep = ";" if os.name == "nt" else ":"
    existing = os.environ.get("XBMLANGPATH", "")
    if icons_path not in existing:
        os.environ["XBMLANGPATH"] = icons_path + sep + existing


def _load_tool(name: str, spec: Dict, with_shelf: bool) -> None:
    """Load one Maya tool: make its ``src`` importable, register icons, and -- when
    its department is active -- source its shelf and run its hot-reload.

    ``spec['maya_load']`` (all optional): ``shelf`` (rel path to the .mel),
    ``reload`` (``module:function`` run after sourcing), ``icons`` (rel path,
    default ``config/icons``). A tool with no ``shelf`` is only made importable --
    EnvX/Plinth are launched from a menu, and LayX's shelf imports AnimX.
    """
    base = path_resolver.tool_path(name, "maya")
    if not base:
        print("[DCCKIT] %s not found under %s, skipping" % (name, path_resolver.dcc_root("maya")))
        return

    load = spec.get("maya_load") or {}
    src = os.path.join(base, "src")
    if os.path.isdir(src) and src not in sys.path:
        sys.path.insert(0, src)
    _add_icons(os.path.join(base, *load.get("icons", "config/icons").split("/")))

    shelf_rel = load.get("shelf")
    if not (with_shelf and shelf_rel):
        return

    import maya.mel as mel  # type: ignore

    shelf_file = os.path.join(base, *shelf_rel.split("/"))
    if os.path.isfile(shelf_file):
        mel.eval('source "%s";' % shelf_file.replace("\\", "/"))

    reload_fn = load.get("reload")
    if reload_fn and ":" in reload_fn:
        module_name, fn_name = reload_fn.rsplit(":", 1)
        try:
            mod = __import__(module_name, fromlist=[fn_name])
            reload(mod)
            getattr(mod, fn_name)()
        except Exception as exc:  # noqa: BLE001 -- one tool's reload must not stop the rest
            print("[DCCKIT] %s reload skipped: %s" % (name, exc))


def Initialize(department=None) -> None:  # noqa: N802 -- public name TARS/METAL call
    """Load every DCCKIT Maya tool, scoping shelves to ``department``.

    Each tool is isolated: one failing loader must not skip the tools after it.
    Returns the names that failed (also warned in the Script Editor), or ``[]``.
    """
    print("[DCCKIT] initializing Maya tools (department=%s)" % (department or "all"))
    allowed = set(shelf_policy.shelf_tools_for(department))
    failed = []
    for name, spec in manifest.tools_for_dcc("Maya").items():
        try:
            _load_tool(name, spec, with_shelf=name in allowed)
        except Exception:  # noqa: BLE001
            failed.append(name)
            print("[DCCKIT] %s failed to load:" % name)
            traceback.print_exc()

    _remove_disallowed(department)

    if failed:
        print("[DCCKIT] initialized with failures: %s" % ", ".join(failed))
    else:
        print("[DCCKIT] Maya tools initialized")
    return failed


def _remove_disallowed(department) -> None:
    """Drop shelves this department should not see. Deferred in a real Maya session
    (after Maya restores saved shelves); immediate when Maya defers nothing."""
    def _run():
        shelf_policy.remove_disallowed_shelves(department)

    try:
        import maya.utils  # type: ignore
        maya.utils.executeDeferred(_run)
    except Exception:  # noqa: BLE001 -- no maya.utils (or batch): just run it now
        _run()
