# animx_curve_handler.py

import maya.cmds as cmds  # type: ignore
import json
import datetime
import hashlib
import getpass
import os
from collections import OrderedDict
from anim_pipeline.utils.animx_pipeline_utils import (
    _extract_asset_and_namespace_from_selection,
    _find_anim_set_for_asset,
)

# ------------------------------------------------------------
# Utilities
# ------------------------------------------------------------

def _now_iso():
    return datetime.datetime.utcnow().isoformat() + "Z"

def _hash_string(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

# ------------------------------------------------------------
# Context Collectors
# ------------------------------------------------------------

def collect_time_context():
    # Get FPS using playbackOptions which returns a numeric value
    # This handles cases where currentUnit returns "film", "pal", "ntsc", etc.
    fps_value = cmds.playbackOptions(query=True, fps=True)
    time_unit_str = cmds.currentUnit(query=True, time=True)

    return {
        "fps": int(fps_value) if fps_value else 24,  # Default to 24 if not available
        "startFrame": int(cmds.playbackOptions(q=True, min=True)),
        "endFrame": int(cmds.playbackOptions(q=True, max=True)),
        "timeUnit": "frames",
        "timeUnitString": time_unit_str  # Keep original string for reference
    }

def collect_scene_context():
    return {
        "sourceMayaFile": cmds.file(q=True, sceneName=True),
        "exportedAt": _now_iso(),
        "user": getpass.getuser(),
        "mayaVersion": cmds.about(version=True)
    }

# ------------------------------------------------------------
# Control Registry
# ------------------------------------------------------------

def build_control_registry(controls):
    """
    Returns:
        registry: {CTRL_0001: {...}}
        ctrl_to_id: {nodeName: CTRL_0001}
    """
    registry = OrderedDict()
    ctrl_to_id = {}

    for i, ctrl in enumerate(sorted(controls)):
        ctrl_id = f"CTRL_{i+1:04d}"
        ctrl_to_id[ctrl] = ctrl_id

        registry[ctrl_id] = {
            "name": ctrl.split("|")[-1],
            "path": ctrl,
            "type": cmds.nodeType(ctrl),
            "role": "anim",
            "space": "local"
        }

    return registry, ctrl_to_id

# ------------------------------------------------------------
# Animation Curve Extraction
# ------------------------------------------------------------

def get_anim_curves(node):
    """
    Returns dict:
        { "translateX": animCurveNode, ... }
    For transform: translate, rotate, scale.
    For camera shape: focalLength, film aperture, fStop, focusDistance, etc.
    """
    anim_curves = {}

    # Get keyable attributes
    keyable_attrs = cmds.listAttr(node, keyable=True) or []

    node_type = cmds.nodeType(node)
    transform_attrs = []
    if node_type == "transform":
        transform_attrs = [
            "translateX", "translateY", "translateZ",
            "rotateX", "rotateY", "rotateZ",
            "scaleX", "scaleY", "scaleZ"
        ]

    # Camera shape attributes (focal length, aperture, etc.) often animated.
    # At release the camera is Edit-as-Maya, so the shape has nodeType "camera".
    camera_attrs = []
    if node_type == "camera":
        camera_attrs = [
            "focalLength",
            "lensSqueezeRatio",
            "horizontalFilmAperture",
            "verticalFilmAperture",
            "fStop",
            "filmFit",
            "focusDistance",
        ]

    # Combine keyable with type-specific attrs (avoid duplicates)
    all_attrs = list(set(keyable_attrs + transform_attrs + camera_attrs))

    for attr in all_attrs:
        try:
            # Check if attribute exists
            if not cmds.attributeQuery(attr, node=node, exists=True):
                continue
        except Exception:
            # Skip if attribute query fails
            continue

        plug = f"{node}.{attr}"
        try:
            conns = cmds.listConnections(
                plug,
                source=True,
                destination=False,
                type="animCurve",
                skipConversionNodes=True,
            ) or []

            if conns:
                anim_curves[attr] = conns[0]
        except Exception:
            # Skip if connection check fails
            continue

    return anim_curves

def extract_curve_data(anim_curve):
    """
    Extracts full curve data including tangents.
    """
    frames = cmds.keyframe(anim_curve, q=True, timeChange=True) or []
    values = cmds.keyframe(anim_curve, q=True, valueChange=True) or []

    keys = []
    for i, frame in enumerate(frames):
        key = {
            "frame": int(frame),
            "value": float(values[i]),
            "inTangent": cmds.keyTangent(anim_curve, q=True, index=(i,i), inTangentType=True)[0],
            "outTangent": cmds.keyTangent(anim_curve, q=True, index=(i,i), outTangentType=True)[0],
            "inAngle": cmds.keyTangent(anim_curve, q=True, index=(i,i), inAngle=True)[0],
            "outAngle": cmds.keyTangent(anim_curve, q=True, index=(i,i), outAngle=True)[0],
            "inWeight": cmds.keyTangent(anim_curve, q=True, index=(i,i), inWeight=True)[0],
            "outWeight": cmds.keyTangent(anim_curve, q=True, index=(i,i), outWeight=True)[0]
        }
        keys.append(key)

    return {
        "preInfinity": cmds.getAttr(anim_curve + ".preInfinity"),
        "postInfinity": cmds.getAttr(anim_curve + ".postInfinity"),
        "weightedTangents": cmds.getAttr(anim_curve + ".weightedTangents"),
        "keys": keys
    }


# ------------------------------------------------------------
# Main Extractor
# ------------------------------------------------------------

def extract_animation_package(
    controls,
    project_info,
    shot_info,
    asset_info,
    rig_info,
    output_path
):
    """
    Extract animation from the given controls and write an AnimCurvePackage JSON.
    """

    time_ctx = collect_time_context()
    scene_ctx = collect_scene_context()

    # Control registry
    registry, ctrl_to_id = build_control_registry(controls)

    curves_data = OrderedDict()

    for ctrl in controls:
        ctrl_id = ctrl_to_id[ctrl]
        anim_curves = get_anim_curves(ctrl)

        for attr, curve in anim_curves.items():
            curve_key = f"{ctrl_id}.{attr}"
            curve_payload = extract_curve_data(curve)

            curves_data[curve_key] = {
                "control": ctrl_id,
                "attribute": attr,
                "unit": "angular" if "rotate" in attr.lower() else "linear",
                **curve_payload
            }

    package = OrderedDict({
        "schema": "AnimCurvePackage",
        "schemaVersion": "1.0",
        "project": project_info,
        "shot": shot_info,
        "asset": asset_info,
        "rig": rig_info,
        "time": time_ctx,
        "controls": registry,
        "curves": curves_data,
        "metadata": scene_ctx
    })

    json_str = json.dumps(package, indent=2)
    package["metadata"]["checksum"] = _hash_string(json_str)

    with open(output_path, "w") as f:
        f.write(json.dumps(package, indent=2))

    return output_path


# ------------------------------------------------------------
# Application Helpers
# ------------------------------------------------------------

def _get_short_name(node):
    """Return node name without path or namespace."""
    if not node:
        return None
    # Strip DAG path
    leaf = node.split("|")[-1]
    # Strip namespace
    if ":" in leaf:
        leaf = leaf.split(":", 1)[-1]
    return leaf


def _is_camera_selection():
    """Return True if the current selection is a camera (transform or shape)."""
    sel = cmds.ls(sl=True) or []
    if not sel:
        return False
    obj = sel[0]
    if cmds.nodeType(obj) == "camera":
        return True
    if cmds.listRelatives(obj, shapes=True, type="camera"):
        return True
    return False


def _get_camera_controls_from_selection():
    """
    From the current selection, return the camera transform and shape as controls.
    Used when applying AnimCurvePackage to a camera; cameras do not use AnimSet.
    """
    sel = cmds.ls(sl=True) or []
    if not sel:
        raise RuntimeError("No selection found – cannot determine camera.")
    obj = sel[0]
    if cmds.nodeType(obj) == "camera":
        shape = cmds.ls(obj, long=True)[0]
        transform = cmds.listRelatives(obj, parent=True, fullPath=True)[0]
    else:
        transform = cmds.ls(obj, long=True)[0]
        shapes = cmds.listRelatives(obj, shapes=True, type="camera", fullPath=True) or []
        shape = shapes[0] if shapes else None
    return [transform, shape] if shape else [transform]


def _get_anim_set_controls_from_selection():
    """
    From the current selection, resolve the AnimSet and return its member controls.

    First tries to find AnimSet using standardized naming convention:
    - asset_name + "AnimSet" (e.g., "charHumanAnimSet")

    If that doesn't exist, falls back to using animx_pipeline_utils to robustly
    locate the AnimSet (handles USD / namespace cases).
    """
    selection = cmds.ls(sl=True) or []
    if not selection:
        raise RuntimeError("No selection found – cannot determine AnimSet.")

    # Use the first selected object as context
    selection_for_anim_set = selection[0]

    # First attempt: Extract asset_name directly from selection
    node_name = selection_for_anim_set.split("|")[-1]
    asset_name = None
    namespace = None

    # Check if node has namespace (format: "namespace:nodeName")
    if ":" in node_name:
        namespace = node_name.split(":")[0]
        asset_name = namespace  # In standardized naming, namespace typically equals asset name
    else:
        asset_name = node_name

    # Try standardized naming: asset_name + "AnimSet"
    if asset_name:
        standardized_anim_set = asset_name + "AnimSet"

        # Try with namespace prefix if namespace exists
        if namespace:
            namespaced_anim_set = f"{namespace}:{standardized_anim_set}"
            if cmds.objExists(namespaced_anim_set):
                print(f"[INFO] Found AnimSet using standardized naming (with namespace): {namespaced_anim_set}")
                anim_set_members = cmds.sets(namespaced_anim_set, query=True) or []
                if anim_set_members:
                    return anim_set_members

        # Try without namespace
        if cmds.objExists(standardized_anim_set):
            print(f"[INFO] Found AnimSet using standardized naming: {standardized_anim_set}")
            anim_set_members = cmds.sets(standardized_anim_set, query=True) or []
            if anim_set_members:
                return anim_set_members

    # Fallback to helper method
    print(f"[INFO] Standardized AnimSet not found, using fallback method...")

    asset_name, _ = _extract_asset_and_namespace_from_selection(selection_for_anim_set)
    if not asset_name:
        raise RuntimeError("Could not resolve asset name from selection for AnimSet lookup.")

    anim_set = _find_anim_set_for_asset(asset_name, selection=selection_for_anim_set)
    if not anim_set or not cmds.objExists(anim_set):
        raise RuntimeError(f"AnimSet not found for asset '{asset_name}'.")

    anim_set_members = cmds.sets(anim_set, query=True) or []
    if not anim_set_members:
        raise RuntimeError(f"AnimSet '{anim_set}' has no members.")

    return anim_set_members


def _build_control_id_to_scene_node_map(package_data, candidate_nodes):
    """
    Build mapping from CTRL_0001 style IDs to actual scene nodes under the rig root.
    Matching is done by short name and node type.

    If the target rig has no namespace but the package data has namespaced control names,
    the namespace will be stripped from package control names for matching.
    """
    controls_def = package_data.get("controls", {}) or {}

    # Use provided candidate nodes (typically AnimSet members / controls)
    all_nodes = []
    for node in candidate_nodes or []:
        if not cmds.objExists(node):
            continue
        # Ensure we work with full DAG path where possible
        full = cmds.ls(node, long=True) or [node]
        all_nodes.append(full[0])

    # Check if target rig has namespace by examining candidate nodes
    target_has_namespace = False
    if all_nodes:
        first_node_short = _get_short_name(all_nodes[0])
        if first_node_short and ":" in first_node_short:
            target_has_namespace = True

    # Index by short name (without namespace for matching)
    by_short = {}
    for node in all_nodes:
        short = _get_short_name(node)
        if not short:
            continue
        # Store both with and without namespace for flexible matching
        by_short.setdefault(short, []).append(node)
        # Also index without namespace if node has namespace
        if ":" in short:
            short_no_ns = short.split(":", 1)[-1]
            by_short.setdefault(short_no_ns, []).append(node)

    ctrl_id_to_node = {}

    for ctrl_id, ctrl_info in controls_def.items():
        ctrl_name = ctrl_info.get("name")
        ctrl_type = ctrl_info.get("type")

        # If target rig has no namespace but package control name has namespace, strip it
        ctrl_name_for_matching = ctrl_name
        if not target_has_namespace and ctrl_name and ":" in ctrl_name:
            ctrl_name_for_matching = ctrl_name.split(":", 1)[-1]

        candidates = by_short.get(ctrl_name_for_matching, [])

        # Filter by type if possible
        matched = None
        for node in candidates:
            try:
                if not ctrl_type or cmds.nodeType(node) == ctrl_type:
                    matched = node
                    break
            except Exception:
                continue

        if matched:
            ctrl_id_to_node[ctrl_id] = matched
        else:
            # Fallback: try global search by name
            if not target_has_namespace and ctrl_name and ":" in ctrl_name:
                ctrl_name_no_ns = ctrl_name.split(":", 1)[-1]
                found = cmds.ls(ctrl_name_no_ns, type=ctrl_type) or []
            else:
                found = cmds.ls(f"*:{ctrl_name}", type=ctrl_type) or cmds.ls(ctrl_name, type=ctrl_type) or []
            if found:
                ctrl_id_to_node[ctrl_id] = found[0]

    return ctrl_id_to_node


def _apply_curve_to_attribute(node, attribute, curve_data):
    """
    Recreate keys and tangents on node.attribute from curve_data.
    """
    plug = f"{node}.{attribute}"
    if not cmds.objExists(plug):
        return

    keys = curve_data.get("keys", []) or []

    # Remove existing keys on attribute
    try:
        cmds.cutKey(plug, time=(), option="keys")
    except Exception:
        pass

    # Create keys
    for key in keys:
        frame = key.get("frame")
        value = key.get("value")
        if frame is None or value is None:
            continue
        cmds.setKeyframe(plug, time=frame, value=value)

    # Find the created animCurve node
    anim_nodes = cmds.listConnections(plug, source=True, destination=False, type="animCurve") or []
    if not anim_nodes:
        return

    anim_node = anim_nodes[0]

    # Apply curve-level settings
    try:
        if "preInfinity" in curve_data:
            cmds.setAttr(anim_node + ".preInfinity", curve_data["preInfinity"])
        if "postInfinity" in curve_data:
            cmds.setAttr(anim_node + ".postInfinity", curve_data["postInfinity"])
        if "weightedTangents" in curve_data:
            cmds.setAttr(anim_node + ".weightedTangents", curve_data["weightedTangents"])
    except Exception:
        pass

    # Apply tangents per key
    for i, key in enumerate(keys):
        try:
            cmds.keyTangent(
                anim_node,
                index=(i, i),
                edit=True,
                inTangentType=key.get("inTangent"),
                outTangentType=key.get("outTangent"),
                inAngle=key.get("inAngle"),
                outAngle=key.get("outAngle"),
                inWeight=key.get("inWeight"),
                outWeight=key.get("outWeight"),
            )
        except Exception:
            # If any specific tangent edit fails, continue with others
            continue


# ------------------------------------------------------------
# Main Applier
# ------------------------------------------------------------

def apply_animation_package_to_selected_rig(package_path):
    """
    Apply an AnimCurvePackage JSON file to the controls of the rig in the current selection.

    The function:
      - Loads the package from disk
      - Locates the rig root from the current Maya selection
      - Matches package controls to scene controls by short name (and type) under that rig
      - Rebuilds animation curves (keys + tangents) on the matched controls

    Args:
        package_path (str): Path to the AnimCurvePackage JSON file.
    """
    if not package_path or not isinstance(package_path, str):
        raise ValueError("package_path must be a valid JSON file path.")

    if not os.path.exists(package_path):
        raise IOError(f"AnimCurvePackage file not found: {package_path}")

    with open(package_path, "r") as f:
        package_data = json.load(f)

    curves = package_data.get("curves", {}) or {}

    if not curves:
        print("[INFO] AnimCurvePackage contains no curves to apply.")
        return False

    # Cameras do not use AnimSet; use camera transform and shape as controls
    if _is_camera_selection():
        controls = _get_camera_controls_from_selection()
    else:
        controls = _get_anim_set_controls_from_selection()

    # Map CTRL_0001 IDs to actual scene nodes using the controls as candidates
    ctrl_id_to_node = _build_control_id_to_scene_node_map(package_data, controls)

    missing_controls = set()

    # Apply each curve
    for curve_key, curve_data in curves.items():
        ctrl_id = curve_data.get("control")
        attr = curve_data.get("attribute")
        if not ctrl_id or not attr:
            continue

        node = ctrl_id_to_node.get(ctrl_id)
        if not node or not cmds.objExists(node):
            missing_controls.add(ctrl_id)
            continue

        _apply_curve_to_attribute(node, attr, curve_data)

    if missing_controls:
        print(f"[WARNING] Could not find scene controls for IDs: {sorted(missing_controls)}")

    print("[✓] AnimCurvePackage applied to selection.")
    return True
