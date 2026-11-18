"""Which pipeline shelf a department sees, and removing the ones it should not.

A shelf is a department's toolbox: an animator has no use for RigX, and four shelves
in every session bury the one that matters. The tools' *code* is never gated (the
LayX shelf calls into AnimX, and EnvX/Plinth are imported directly) -- only the
shelf and the tool's reload follow the department.

The tool<->department mapping is **data**, not a code branch: a tool serves many
departments (LayX+AnimX cover both layout and matchmove; QubeX covers model, env and
ingest), so the mapping lives here and can be overridden by a studio config file
(``DCCKIT_SHELF_POLICY`` -> JSON) without touching code -- the TARS-era improvement
over METAL's hardcoded table.

Maya persists shelves: every open shelf is written to prefs on exit and restored next
launch, so not sourcing a shelf is not enough -- a rig session would leave RigX in the
next animation session. ``remove_shelf`` undoes that the way Maya's own deleteShelfTab
does, without its confirm dialog. Maya is imported lazily (and injectable) so the
policy is testable without a Maya session.
"""
from __future__ import annotations

import json
import os
from typing import Dict, Tuple

#: Tool folder -> the shelfLayout name its shelf_*.mel creates. The built-in default;
#: a config file may replace it.
_DEFAULT_SHELVES: Dict[str, str] = {
    "RigX": "rigX",
    "QubeX": "qubeX",
    "LayX": "layX",
    "AnimX": "animX",
    "CrowdX": "crowdX",
}

#: Department (ShotGrid Step code, lowercased) -> tools whose shelf it gets. A
#: department absent here gets no pipeline shelf. The built-in default; a config file
#: may replace it. matchmove rides layout's tools; env/ingest ride modelling's.
_DEFAULT_DEPARTMENTS: Dict[str, Tuple[str, ...]] = {
    "model": ("QubeX",),
    "env": ("QubeX",),
    "ingest": ("QubeX",),
    "rig": ("RigX",),
    "layout": ("LayX", "AnimX"),
    "matchmove": ("LayX", "AnimX"),
    "animation": ("AnimX",),
    "crowd": ("CrowdX",),
    "cfx": ("CrowdX",),
}

# optionVars Maya keeps per shelf slot, 1-based: shelfName1, shelfFile1, ...
_SLOT_VARS = ("shelfLoad", "shelfName", "shelfAlign", "shelfFile", "shelfVersion")


def _load_config() -> Tuple[Dict[str, str], Dict[str, Tuple[str, ...]]]:
    """(shelves, departments), overridden by the ``DCCKIT_SHELF_POLICY`` JSON file
    when set and readable, else the built-in defaults. A bad config falls back to the
    defaults rather than leaving a session with no shelves."""
    path = os.environ.get("DCCKIT_SHELF_POLICY", "").strip()
    if path and os.path.isfile(path):
        try:
            data = json.loads(open(path, encoding="utf-8").read())
            shelves = dict(data.get("shelves") or _DEFAULT_SHELVES)
            departments = {k: tuple(v) for k, v in (data.get("departments") or {}).items()} \
                or dict(_DEFAULT_DEPARTMENTS)
            return shelves, departments
        except (OSError, ValueError, TypeError):
            pass
    return dict(_DEFAULT_SHELVES), dict(_DEFAULT_DEPARTMENTS)


def pipeline_shelves() -> Dict[str, str]:
    """Tool -> shelf name, from config or the default."""
    return _load_config()[0]


def shelf_tools_for(department) -> Tuple[str, ...]:
    """Tools whose shelf should show for ``department``.

    No department (None/blank) means Maya was not launched into a job -- a manual
    session -- and there is nothing to scope by, so every shelf loads. Matching is
    case-insensitive (shot Step codes are mixed case, e.g. ``matchMove``).
    """
    shelves, departments = _load_config()
    if department is None or not str(department).strip():
        return tuple(shelves)
    return departments.get(str(department).strip().lower(), ())


def shelves_to_remove(department) -> Tuple[str, ...]:
    """Shelf names that must not be present for ``department``."""
    shelves = pipeline_shelves()
    allowed = set(shelf_tools_for(department))
    return tuple(shelf for tool, shelf in shelves.items() if tool not in allowed)


def _drop_slot(cmds, shelf_name, num_tabs):
    """Remove ``shelf_name`` from Maya's saved-shelf optionVars, shifting later slots
    down one. Mirrors deleteShelfTab.mel. Returns True if found."""
    slot = next(
        (i for i in range(1, num_tabs + 1) if cmds.optionVar(q="shelfName%d" % i) == shelf_name),
        None,
    )
    if slot is None:
        return False
    for i in range(slot, num_tabs):
        for var in _SLOT_VARS:
            src, dst = "%s%d" % (var, i + 1), "%s%d" % (var, i)
            if not cmds.optionVar(exists=src):
                cmds.optionVar(remove=dst)
                continue
            value = cmds.optionVar(q=src)
            cmds.optionVar(**{"iv" if isinstance(value, int) else "sv": (dst, value)})
    for var in _SLOT_VARS:
        cmds.optionVar(remove="%s%d" % (var, num_tabs))
    if cmds.optionVar(exists="numShelves"):
        cmds.optionVar(iv=("numShelves", max(int(cmds.optionVar(q="numShelves")) - 1, 0)))
    return True


def _retire_saved_file(cmds, shelf_name):
    """Rename prefs/shelves/shelf_<name>.mel to .deleted so it is not picked up again."""
    retired = False
    for shelf_dir in (cmds.internalVar(userShelfDir=True) or "").split(os.pathsep):
        if not shelf_dir:
            continue
        path = os.path.join(shelf_dir, "shelf_%s.mel" % shelf_name)
        if os.path.isfile(path):
            os.replace(path, path + ".deleted")
            retired = True
    return retired


def remove_shelf(shelf_name, cmds=None, mel=None):
    """Delete a shelf tab and its saved copy. Returns True if anything was removed.
    Never raises: a leftover shelf is untidy, a failed launch is not an acceptable
    price for tidying it."""
    try:
        if cmds is None:
            from maya import cmds  # type: ignore
        if mel is None:
            from maya import mel  # type: ignore
        if cmds.about(batch=True):
            return False
        removed = False
        try:
            top = mel.eval("global string $gShelfTopLevel; $__dcckit_tmp = $gShelfTopLevel;") or ""
        except Exception:
            top = ""
        if top and cmds.shelfTabLayout(top, exists=True):
            num_tabs = cmds.shelfTabLayout(top, q=True, numberOfChildren=True) or 0
            removed = _drop_slot(cmds, shelf_name, num_tabs)
            full_name = "%s|%s" % (top, shelf_name)
            if cmds.shelfLayout(full_name, exists=True):
                cmds.deleteUI(full_name, layout=True)
                removed = True
                mel.eval("shelfTabChange()")
        return _retire_saved_file(cmds, shelf_name) or removed
    except Exception as exc:
        print("[DCCKIT] could not remove shelf %s: %s" % (shelf_name, exc))
        return False


def remove_disallowed_shelves(department, cmds=None, mel=None):
    """Remove every pipeline shelf ``department`` should not see. Returns the names
    removed."""
    return [name for name in shelves_to_remove(department) if remove_shelf(name, cmds, mel)]
