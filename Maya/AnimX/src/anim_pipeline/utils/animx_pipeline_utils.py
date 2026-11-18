# animx_pipeline_utils.py
# ---------------------------------
# Shared pipeline utilities for AnimX tools.
# Extracted from MayaMetalTools.utils.functions to decouple AnimX from the METAL repo.
# ---------------------------------

import os
import re
from pathlib import Path

import maya.cmds as cmds  # type: ignore


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_SET_SUFFIXES = {
    "anim": "AnimSet",
    "deform": "DeformSet",
    "face": "FaceControlSet",
    "geo": "GeometrySet",
}


# ---------------------------------------------------------------------------
# Maya UI Utilities
# ---------------------------------------------------------------------------

def get_maya_window():
    """Return the main Maya QWidget window (for parenting dialogs)."""
    from maya import OpenMayaUI as omui
    try:
        from shiboken6 import wrapInstance
        from PySide6 import QtWidgets
    except ImportError:
        from shiboken2 import wrapInstance
        from PySide2 import QtWidgets
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QWidget)


def get_style_sheet():
    """
    Return a stylesheet string for AnimX tool dialogs.
    Tries the shared AnimX theme first; falls back to an empty string so
    each tool's own inline stylesheet is used instead.
    """
    try:
        from anim_pipeline.io.animx_theme import THEME_STYLESHEET
        return THEME_STYLESHEET
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# Job / Environment
# ---------------------------------------------------------------------------

def get_job_info():
    """
    Build a job-info dict from the JOB_PATH environment variable.
    Expected path structure: .../<project>/.../<asset_or_shot>/<department>
    """
    job_path = Path(os.environ.get("JOB_PATH", ""))
    data = str(job_path).split(os.sep)
    return {
        "asset": data[-2] if len(data) >= 2 else "",
        "shot": data[-2] if len(data) >= 2 else "",
        "department": data[-1] if len(data) >= 1 else "",
        "project": data[3] if len(data) > 3 else "",
        "path": job_path,
    }


# ---------------------------------------------------------------------------
# USD Stage
# ---------------------------------------------------------------------------

def stage_usd_file_in_maya(usd_file_path, stage_name=None):
    """
    Load a USD file into Maya as a mayaUsdProxyShape stage.

    Args:
        usd_file_path (str): Absolute path to the USD file.
        stage_name (str | None): If None, derives a name from the file; otherwise
            the existing transform node to attach a reference to (advanced use).
    """
    from pxr import Usd  # type: ignore

    if not os.path.isfile(usd_file_path):
        cmds.warning("Invalid USD file path.")
        return

    if not cmds.pluginInfo("mayaUsdPlugin", query=True, loaded=True):
        try:
            cmds.loadPlugin("mayaUsdPlugin")
        except Exception as e:
            cmds.error("Could not load mayaUsdPlugin: {}".format(e))
            return

    if stage_name is None:
        base_name = os.path.splitext(os.path.basename(usd_file_path))[0]
        transform_name = base_name + "_stage"

        transform_node = cmds.createNode("transform", name=transform_name)
        proxy_shape = cmds.createNode(
            "mayaUsdProxyShape",
            name=base_name + "_proxyShape",
            parent=transform_node,
        )
        cmds.setAttr(proxy_shape + ".filePath", usd_file_path, type="string")

        try:
            import mayaUsd.lib as mayaUsdLib  # type: ignore
            stage_prim = mayaUsdLib.GetPrim(proxy_shape)
            usd_stage = stage_prim.GetStage()
            start = usd_stage.GetStartTimeCode()
            end = usd_stage.GetEndTimeCode()
            if start == end:
                usd_layout_path = usd_file_path.replace("_data.usd", ".usda")
                fallback_stage = Usd.Stage.Open(usd_layout_path)
                root_layer = fallback_stage.GetRootLayer()
                start = root_layer.startTimeCode
                end = root_layer.endTimeCode
            cmds.playbackOptions(min=start, max=end)
            cmds.playbackOptions(animationStartTime=start, animationEndTime=end)
        except Exception as e:
            print(f"[animx_pipeline_utils] Could not read frame range from USD stage: {e}")
    else:
        transform_node = stage_name
        raise NotImplementedError(
            "stage_usd_file_in_maya with an explicit stage_name is not supported in AnimX. "
            "Pass stage_name=None to create a new stage."
        )

    cmds.select(transform_node)
    cmds.viewFit()


# ---------------------------------------------------------------------------
# AnimSet / Subset Lookup (extracted from MayaMetalTools.utils.functions)
# ---------------------------------------------------------------------------

def _find_all_subsets_for_asset(asset, selection=None):
    """
    Find all rig subsets (AnimSet, DeformSet, FaceControlSet, GeometrySet)
    for a given asset name.

    Args:
        asset (str): Asset name (may include _rig / _matchmove suffix).
        selection: Optional Maya node name used to resolve the namespace
                   from the USD Pull_UfePath / reference node.

    Returns:
        dict: Keys are 'anim', 'deform', 'face', 'geo'; values are set names or None.
    """
    asset_name = asset
    if asset.endswith("_rig"):
        asset_name = asset[:-4]
    elif asset.endswith("_matchmove"):
        asset_name = asset[:-10]

    result = {}
    all_sets = cmds.ls(type="objectSet")

    namespace = None
    if selection:
        try:
            selection_str = selection[0] if isinstance(selection, list) else selection
            nodes_to_check = [selection_str]
            try:
                children = cmds.listRelatives(selection_str, children=True, fullPath=True) or []
                nodes_to_check.extend(children)
            except Exception:
                pass

            ref_node = None
            for node in nodes_to_check:
                try:
                    if cmds.referenceQuery(node, isNodeReferenced=True):
                        ref_node = cmds.referenceQuery(node, referenceNode=True)
                        if ref_node:
                            break
                except Exception:
                    continue

            if ref_node:
                try:
                    namespace = cmds.referenceQuery(ref_node, namespace=True)
                    if namespace and namespace.startswith(":"):
                        namespace = namespace[1:]
                except Exception as e:
                    print(f"[WARNING] Could not get namespace from reference node: {e}")
        except Exception as e:
            print(f"[WARNING] Error processing selection: {e}")

    for key, suffix in _SET_SUFFIXES.items():
        subset_name_base = f"{asset_name}{suffix}"
        found_set = None

        if namespace:
            expected_set_name = f"{namespace}:{subset_name_base}"
            if expected_set_name in all_sets:
                found_set = expected_set_name
            else:
                for set_name in all_sets:
                    if set_name.startswith(f"{namespace}:") and set_name.endswith(subset_name_base):
                        found_set = set_name
                        break

        result[key] = found_set

    return result


def _find_anim_set_for_asset(asset, selection=None):
    """
    Return the AnimSet node name for the given asset, or None if not found.

    Args:
        asset (str): Asset name (may include _rig suffix).
        selection: Optional Maya node used to resolve namespace.

    Returns:
        str | None: AnimSet name.
    """
    subsets = _find_all_subsets_for_asset(asset, selection=selection)
    return subsets.get("anim")


def _extract_asset_and_namespace_from_selection(selection):
    """
    Extract asset name and namespace from the Maya selection via its reference node.

    Args:
        selection (str | list): The selected Maya node(s).

    Returns:
        tuple[str, str]: (asset_name, namespace). Both may be empty strings if not found.
    """
    asset = ""
    namespace = ""

    if isinstance(selection, str):
        selection_list = [selection]
    else:
        selection_list = list(selection) if selection else []

    if selection_list:
        out_connections = cmds.listConnections(selection_list[0], source=False, destination=True) or []

        ref_node = None
        try:
            if cmds.referenceQuery(selection_list[0], isNodeReferenced=True):
                ref_node = cmds.referenceQuery(selection_list[0], referenceNode=True)
        except RuntimeError:
            pass

        if not ref_node:
            for conn_node in out_connections:
                if cmds.nodeType(conn_node) == "reference":
                    ref_node = conn_node
                    break

        if ref_node:
            try:
                ref_file_path = cmds.referenceQuery(ref_node, filename=True)
                if ref_file_path:
                    asset_name = os.path.basename(ref_file_path)
                    asset = os.path.splitext(asset_name)[0] if asset_name else ""
                    asset = re.sub(r"_rig\d*$", "", asset)

                try:
                    namespace = cmds.referenceQuery(ref_node, namespace=True)
                    if namespace and namespace.startswith(":"):
                        namespace = namespace[1:]
                except Exception as e:
                    print(f"[WARNING] Could not get namespace from reference node: {e}")
            except Exception as e:
                print(f"[WARNING] Could not get reference file path: {e}")

    if not asset:
        if ":" in str(selection):
            asset = str(selection).split(":")[0]
        else:
            asset = str(selection).split("|")[-1]
        asset = re.sub(r"_rig\d*$", "", asset)

    if not namespace:
        if ":" in str(selection):
            namespace = str(selection).split(":")[0]

    return asset, namespace
