"""bridge.py — everything the SEQR HDAs do, called from their thin PythonModules.

    zebu.SeqrShotInput   sublayers manifest[@shot].lighting_master
    zebu.SeqrShotSwitch  picks an input by matching @shot against per-input patterns

The ``shot`` context option is the single source of truth, just as the ``shot``
GSV was in Katana. Nodes only read it, and the Shot menu, the step buttons,
``SEQR_SHOT`` at launch, and the farm export are the only things that set it.

Parm expressions call into here on every cook. Anything that cannot resolve
**raises**, so the node errors with a sentence instead of cooking an empty stage.
"""
from __future__ import annotations

import os

from . import manifest_reader as mr
from . import rules

_env_shot_applied = False


# ---- context option ---------------------------------------------------------

def current_shot() -> str:
    import hou
    value = hou.contextOption(mr.CONTEXT_OPTION)
    return "" if value is None else str(value).strip()


def set_shot(shot: str) -> None:
    import hou
    hou.setContextOption(mr.CONTEXT_OPTION, shot)


# ---- manifest ---------------------------------------------------------------

def _override(node) -> str:
    parm = node.parm("manifest_override") if node is not None else None
    return parm.evalAsString() if parm is not None else ""


def manifest_for(node) -> dict:
    import hou
    path = mr.manifest_path(hou.hipFile.path(), _override(node))
    if path is None:
        raise mr.ManifestUnavailable("Save the hip under _seq/lighting/work/houdini/ or set a manifest")
    return mr.load(path)


# ---- zebu.SeqrShotInput -----------------------------------------------------

def resolved_master(node) -> str:
    """The lighting master for the current shot. Raises with the reason when there is none."""
    shot = current_shot()
    if not shot:
        raise mr.ManifestUnavailable(
            "No shot set. Pick one from the Shot menu (it sets the 'shot' context option).")
    data = manifest_for(node)
    entry = mr.shot_entry(data, shot)
    if entry.get("master_status") == "missing" or not os.path.isfile(entry["lighting_master"]):
        raise mr.ManifestUnavailable(f"{shot} has no lighting master yet: {entry['lighting_master']}")
    return entry["lighting_master"]


CAMERA_SCOPE = "/Shot/Cameras"
#: METAL scope_rules.RETIMED_SUFFIX: the retime tool's camera duplicate.
RETIMED_SUFFIX = "_retimed"


def pick_camera(camera_paths: list[str], shot: str) -> str:
    """The shot camera among the cameras under /Shot/Cameras.

    Camera names are not a convention (SPG_4541_cam, bpa_1500_lyt_cam), so this
    picks the only camera, else the one whose name contains the shot. Raises
    rather than guessing between several.
    """
    if not camera_paths:
        raise mr.ManifestUnavailable(f"No camera under {CAMERA_SCOPE} in {shot}'s lighting master")
    # A retimed shot: the retimed camera always wins (decided 2026-10-01). METAL
    # authors it over the original's prim, but a release that kept the _retimed
    # name still sits beside the original, so prefer it here too.
    retimed = [p for p in camera_paths if p.rsplit("/", 1)[-1].endswith(RETIMED_SUFFIX)]
    camera_paths = retimed or camera_paths
    if len(camera_paths) == 1:
        return camera_paths[0]
    named = [p for p in camera_paths if shot and shot in p.rsplit("/", 1)[-1]]
    if len(named) == 1:
        return named[0]
    raise mr.ManifestUnavailable(
        f"{len(camera_paths)} cameras under {CAMERA_SCOPE} and none uniquely names {shot}: {camera_paths}")


def shot_camera(node) -> str:
    """Path of the current shot's camera, read from the composed lighting master.

    Note: a Python-expression parm that raises evaluates to "" in Houdini, not an
    error, so a failure here leaves Render Settings with no camera. The farm
    export's camera check is what catches that.
    """
    from pxr import Usd  # noqa: PLC0415 - Houdini's USD; Prim has no GetAllDescendants here

    stage = node.node("load_master").stage()
    scope = stage.GetPrimAtPath(CAMERA_SCOPE) if stage is not None else None
    paths = []
    if scope:
        paths = sorted(str(p.GetPath()) for p in Usd.PrimRange(scope) if p.GetTypeName() == "Camera")
    return pick_camera(paths, current_shot())


def shot_menu(node) -> list[str]:
    """Flat [token, label, ...] for a Houdini menu script."""
    try:
        data = manifest_for(node)
    except mr.ManifestUnavailable as exc:
        return ["", f"(no manifest: {exc})"]
    items = []
    for name in mr.shot_names(data):
        entry = data["shots"][name]
        flag = "" if entry.get("enabled") else "  [off]"
        items += [name, f"{name}   {entry.get('master_status', '?')}{flag}"]
    return items


def on_shot_picked(node) -> None:
    shot = node.evalParm("shot_menu")
    if shot:
        set_shot(shot)
        apply_playbar(node)


def step_shot(node, delta: int) -> None:
    names = mr.shot_names(manifest_for(node))
    if not names:
        return
    shot = current_shot()
    index = names.index(shot) + delta if shot in names else 0
    set_shot(names[index % len(names)])
    apply_playbar(node)


def apply_playbar(node) -> None:
    """GUI only: match the playbar to the shot's frame range."""
    import hou
    if not hou.isUIAvailable():
        return
    parm = node.parm("apply_playbar")
    if parm is not None and not parm.eval():
        return
    try:
        entry = mr.shot_entry(manifest_for(node), current_shot())
    except mr.ManifestUnavailable:
        return
    frame_range = entry.get("frame_range")
    if frame_range:
        first, last = frame_range
        hou.playbar.setFrameRange(first, last)
        hou.playbar.setPlaybackRange(first, last)
        hou.setFrame(first)


def info_text(node) -> str:
    shot = current_shot() or "(none)"
    try:
        entry = mr.shot_entry(manifest_for(node), current_shot())
    except mr.ManifestUnavailable as exc:
        return f"Shot: {shot}\n{exc}"
    lines = [
        f"Shot: {shot}    master: {entry.get('master_status')}    "
        f"{'enabled' if entry.get('enabled') else 'DISABLED in SEQR'}",
        f"Frames: {entry.get('frame_range')}    Resolution: {entry.get('resolution') or 'from Render Settings'}",
    ]
    lines += [f"Problem: {p}" for p in entry.get("problems", [])]
    return "\n".join(lines)


def on_loaded(node) -> None:
    """Hip load: adopt SEQR_SHOT (set by SEQR's Open in Houdini) once per session."""
    global _env_shot_applied
    shot = os.environ.get("SEQR_SHOT", "").strip()
    if shot and not _env_shot_applied:
        _env_shot_applied = True
        set_shot(shot)
        apply_playbar(node)


def reload(node) -> None:
    mr._cache.clear()
    node.cook(force=True)


# ---- zebu.SeqrShotSwitch ----------------------------------------------------

def switch_rules(node) -> list[str]:
    count = node.evalParm("rules")
    return [node.evalParm(f"pattern{i}") for i in range(1, count + 1)]


def active_index(node) -> int:
    """The input to pass through. A rule pointing at an unconnected input raises."""
    index = rules.active_input(current_shot(), switch_rules(node))
    if index and (index >= len(node.inputs()) or node.inputs()[index] is None):
        raise ValueError(
            f"Shot {current_shot()!r} matches rule {index}, but input {index} is not connected")
    return index


def switch_info(node) -> str:
    shot = current_shot()
    rule_list = switch_rules(node)
    index = rules.active_input(shot, rule_list)
    lines = [f"Shot {shot or '(none)'} -> input {index}" + (" (default)" if index == 0 else "")]
    try:
        names = mr.shot_names(manifest_for(node))
    except mr.ManifestUnavailable:
        return "\n".join(lines)
    for name, inputs in rules.overlapping(names, rule_list).items():
        lines.append(f"Overlap: {name} matches inputs {inputs}; input {inputs[0]} wins")
    claimed = len(names) - len(rules.unmatched_shots(names, rule_list))
    lines.append(f"{claimed} of {len(names)} shots take a rule; the rest use input 0")
    return "\n".join(lines)
