"""
usd_camera_creator.py
=====================
Creates a UsdGeom.Camera prim inside a selected 'Cameras' scope on the active
USD stage, named <Sequence>_cam from the current Metal job context.

Workflow
--------
1. Artist selects the 'Cameras' Scope prim in the Maya USD stage outliner.
2. Artist clicks the "Create USD Camera" shelf button.
3. Script resolves the sequence code from JOB_PATH via jobs_utils.
4. Script creates a UsdGeom.Camera prim at <scope_path>/<Seq>_cam.
5. Saves the edit-target layer to disk.
"""

from __future__ import annotations

from typing import Optional, Tuple

try:
    from pxr import Usd, UsdGeom  # type: ignore
except Exception:
    Usd = None       # type: ignore[assignment]
    UsdGeom = None   # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def create_usd_camera_from_selection() -> None:
    """
    Main entry point called from the LayX shelf button.

    Reads the active UFE selection, validates the selected prim is the
    'Cameras' scope, then creates a UsdGeom.Camera child named <Seq>_cam.
    """
    _check_pxr_available()

    # --- Resolve selected prim ------------------------------------------------
    try:
        stage, scope_prim = _get_selected_usd_prim()
    except RuntimeError as exc:
        _warn(str(exc))
        return

    # --- Validate: must be 'Cameras' scope ------------------------------------
    prim_name = scope_prim.GetName()
    if prim_name != "Cameras":
        _warn(
            f"USD Camera Creator: Selected prim is '{prim_name}' — "
            "please select the 'Cameras' scope prim on the stage."
        )
        return

    # --- Resolve sequence from Metal job context ------------------------------
    sequence = _resolve_shot()
    if sequence is None:
        return  # error already reported

    camera_name = f"{sequence}_cam"
    camera_path = scope_prim.GetPath().AppendChild(camera_name)

    # Guard against duplicates
    if stage.GetPrimAtPath(camera_path).IsValid():
        _warn(
            f"USD Camera Creator: Prim '{camera_path}' already exists. "
            "Remove it first or rename."
        )
        return

    # --- Create UsdGeom.Camera ------------------------------------------------
    try:
        UsdGeom.Camera.Define(stage, camera_path)
    except Exception as exc:
        _warn(f"USD Camera Creator: Failed to define camera prim — {exc}")
        return

    # --- Save edit-target layer -----------------------------------------------
    try:
        edit_layer = stage.GetEditTarget().GetLayer()
        edit_layer.Save()
    except Exception as exc:
        _warn(f"USD Camera Creator: Camera created but layer save failed — {exc}")
        return

    _info(
        f"USD Camera Creator: Created '{camera_path}' in '{edit_layer.identifier}'"
    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _check_pxr_available() -> None:
    if Usd is None or UsdGeom is None:
        raise RuntimeError("USD Camera Creator: pxr (UsdGeom) not available in this session.")


def _get_selected_usd_prim() -> Tuple[Usd.Stage, Usd.Prim]:  # type: ignore[name-defined]
    """
    Return (stage, Usd.Prim) for the first selected USD prim in Maya.

    UFE paths use a comma to separate the Maya DAG segment from the USD prim
    path: e.g. ``|world|stageShape1,/Scene/Cameras``.  We split on that comma,
    match the proxy shape by its short name, obtain the stage via
    ``mayaUsd.ufe.getStage()``, then look up the prim directly — avoiding any
    reliance on ``ufePathToPrim`` whose signature varies across mayaUsd versions.

    Raises RuntimeError with a user-readable message on any failure.
    """
    try:
        import ufe               # type: ignore
        import mayaUsd.ufe as mayaUsd_ufe  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            f"USD Camera Creator: mayaUsd / UFE not available in this Maya session — {exc}"
        )

    import maya.cmds as cmds  # type: ignore

    sel = ufe.GlobalSelection.get()
    if not sel:
        raise RuntimeError(
            "USD Camera Creator: Nothing selected. "
            "Select the 'Cameras' scope prim on the USD stage first."
        )

    for item in sel:
        ufe_path_str = str(item.path())
        maya_dag, usd_prim_path = _parse_ufe_path(ufe_path_str)
        if maya_dag is None:
            continue

        stage = _stage_from_dag_path(maya_dag, mayaUsd_ufe, cmds)
        if stage is None:
            continue

        prim = stage.GetPrimAtPath(usd_prim_path)
        if prim.IsValid():
            return stage, prim

    raise RuntimeError(
        "USD Camera Creator: No valid USD prim found in the current selection. "
        "Select the 'Cameras' scope prim on the USD stage."
    )


def _parse_ufe_path(ufe_path_str: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Split a UFE path string into (maya_dag, usd_prim_path).

    Two formats exist across mayaUsd versions:

    * Comma-separated (older):  ``|world|shapeNode,/usd/path``
    * Slash-appended  (newer):  ``|world|parent|shapeNode/usd/path``

    In the slash-appended format the USD prim path begins at the first ``/``
    that follows the last ``|``-delimited segment (the shape node name itself
    cannot contain ``/``, so this split is unambiguous).

    Returns ``(None, None)`` for plain Maya nodes that carry no USD path.
    """
    # Format 1: comma separator
    if "," in ufe_path_str:
        maya_dag, usd_prim_path = ufe_path_str.split(",", 1)
        return maya_dag, usd_prim_path

    # Format 2: slash-appended  e.g. |world|group|stageShape/Shot/Cameras
    last_pipe = ufe_path_str.rfind("|")
    if last_pipe < 0:
        return None, None

    after_pipe = ufe_path_str[last_pipe + 1:]   # e.g. "stageShape/Shot/Cameras"
    first_slash = after_pipe.find("/")
    if first_slash < 0:
        return None, None                        # plain Maya node, no USD segment

    maya_dag = ufe_path_str[: last_pipe + 1 + first_slash]   # up to (not incl.) the slash
    usd_prim_path = after_pipe[first_slash:]                  # "/Shot/Cameras"
    return maya_dag, usd_prim_path


def _stage_from_dag_path(maya_dag: str, mayaUsd_ufe, cmds) -> Optional[object]:
    """
    Return the USD stage for the proxy shape referenced by *maya_dag*, or None.

    *maya_dag* is the Maya segment of a UFE path, e.g. ``|world|stageShape1``.
    We match it against all ``mayaUsdProxyShapeBase`` nodes in the scene using
    both exact long-path and short-name comparisons, then fall back to the
    first available proxy when neither matches.
    """
    proxy_shapes = cmds.ls(type="mayaUsdProxyShapeBase", long=True) or []
    if not proxy_shapes:
        return None

    short_name = maya_dag.split("|")[-1]

    # Exact long-path match
    if maya_dag in proxy_shapes:
        return mayaUsd_ufe.getStage(maya_dag)

    # Short-name match (handles |world| prefix differences)
    for shape in proxy_shapes:
        if shape.split("|")[-1] == short_name:
            return mayaUsd_ufe.getStage(shape)

    # Single-proxy scene — unambiguous fallback
    if len(proxy_shapes) == 1:
        return mayaUsd_ufe.getStage(proxy_shapes[0])

    return None


def _resolve_shot() -> Optional[str]:
    """
    Return the shot code from the current Metal job context, or None.

    Reports a warning and returns None when the shot cannot be resolved
    (e.g. not a shot context, or JOB_PATH not set).
    """
    try:
        from common_utils.jobs_utils import get_current_job
        job = get_current_job()
    except RuntimeError as exc:
        _warn(f"USD Camera Creator: Cannot read Metal job — {exc}")
        return None

    if not job.shot:
        _warn(
            "USD Camera Creator: No shot found in JOB_PATH. "
            "This tool requires a shot context (Shots/<Seq>/<Shot>/...)."
        )
        return None

    return job.shot


def _warn(msg: str) -> None:
    import maya.cmds as cmds  # type: ignore
    cmds.warning(msg)


def _info(msg: str) -> None:
    from common_utils.notifications import show_notification  # type: ignore
    print(f"[LayX] {msg}")
    show_notification(msg, success=True, color=[0.59, 0.82, 1.0])
