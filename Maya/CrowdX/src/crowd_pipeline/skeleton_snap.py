"""
Skeleton Snap Module
Handles importing and snapping skeletal hierarchies using namespace isolation.
"""

import os
import re
from pathlib import Path
import maya.cmds as cmds
from . import mapping_loader


def namespace_from_skeleton_path(maya_file_path):
    """Derive a stable Maya namespace from a skeleton filename."""
    stem = Path(maya_file_path).stem
    namespace = re.sub(r"[^a-zA-Z0-9_]", "_", stem)
    if namespace and namespace[0].isdigit():
        namespace = f"_{namespace}"
    return namespace or "crowd"


def parse_mapping_file(file_path):
    """
    Parses mapping file (JSON or text format).
    Returns a dictionary where: Key = Imported Joint, Value = Scene Target Joint.
    """
    if not os.path.exists(file_path):
        cmds.error(f"Mapping file not found at: {file_path}")
        return None

    loader = mapping_loader.MappingLoader(os.path.dirname(file_path))
    mapping = loader.load_for_snap(file_path)

    if not mapping:
        cmds.warning(f"Could not parse mapping file: {file_path}")
        return None

    return mapping


def _detect_scene_joint_prefix(target_joint_names):
    """
    Detect a common name prefix applied to scene joints that are expected
    by the mapping (e.g. mapping says 'pelvis' but scene has 'chr_pelvis').

    Samples up to 8 target joints, wildcards-searches the scene, collects
    candidate prefixes per joint, then returns the one prefix that is
    consistent across ALL sampled joints.  Returns '' if none is found.
    """
    candidates_per_joint = []

    for name in list(target_joint_names)[:8]:
        if cmds.objExists(name):
            continue  # this joint exists as-is — skip it, don't abort prefix detection

        scene_matches = cmds.ls(f"*{name}", type="joint") or []
        found_prefixes = set()
        for m in scene_matches:
            # strip DAG path and namespace, leaving only the node short name
            short = m.split("|")[-1].split(":")[-1]
            if short == name:
                continue  # namespace-only match, no name prefix — skip
            if short.endswith(name):
                prefix = short[: -len(name)]
                found_prefixes.add(prefix)

        if found_prefixes:
            candidates_per_joint.append(found_prefixes)

    if not candidates_per_joint:
        return ""

    # Intersection: keep only prefixes that appeared for every sampled joint
    common = candidates_per_joint[0]
    for s in candidates_per_joint[1:]:
        common = common & s

    if len(common) == 1:
        return common.pop()

    # Ambiguous (multiple prefixes or no consensus) — no safe assumption
    return ""


def import_and_snap_skeleton_with_namespace(file_path, maya_file_to_import):
    """
    Imports a skeleton into a dedicated namespace, snaps joints to scene targets,
    and keeps the skeleton in that namespace for skin transfer.
    """
    joint_map = parse_mapping_file(file_path)
    if not joint_map:
        return [], [], None

    if not os.path.exists(maya_file_to_import):
        cmds.error(f"Maya file not found at: {maya_file_to_import}")
        return [], [], None

    crowd_ns = namespace_from_skeleton_path(maya_file_to_import)

    print("\n--- STARTING ISOLATED IMPORT AND SNAP PROCESS ---")
    print(f"Using namespace: {crowd_ns}")

    if cmds.namespace(exists=crowd_ns):
        print(f"Removing existing namespace '{crowd_ns}' before import...")
        cmds.namespace(set=":")
        cmds.namespace(removeNamespace=crowd_ns, deleteNamespaceContent=True)

    imported_nodes = cmds.file(
        maya_file_to_import,
        i=True,
        returnNewNodes=True,
        namespace=crowd_ns,
        type="mayaAscii" if maya_file_to_import.endswith(".ma") else "mayaBinary",
    )

    imported_joints = cmds.ls(imported_nodes, type="joint")

    # Detect optional name prefix on scene joints (e.g. 'chr_pelvis' → prefix 'chr_')
    scene_prefix = _detect_scene_joint_prefix(list(joint_map.values()))
    if scene_prefix:
        print(f"Detected scene joint prefix: '{scene_prefix}'")

    success_log = []
    skipped_log = []

    for imp_joint_rule, target_joint in joint_map.items():
        # Resolve target joint name — try plain name first, then with detected prefix
        resolved_target = None
        if cmds.objExists(target_joint):
            resolved_target = target_joint
        elif scene_prefix:
            prefixed = f"{scene_prefix}{target_joint}"
            if cmds.objExists(prefixed):
                resolved_target = prefixed

        if resolved_target is None:
            tried = target_joint if not scene_prefix else f"{target_joint}  /  {scene_prefix}{target_joint}"
            skipped_log.append(f"SKIPPED: Scene target joint not found — tried: {tried}")
            continue

        expected_name_with_ns = f"{crowd_ns}:{imp_joint_rule}"

        if not cmds.objExists(expected_name_with_ns):
            skipped_log.append(f"SKIPPED: Could not find imported joint '{expected_name_with_ns}'")
            continue

        attrs_to_unlock = [
            "tx", "ty", "tz", "rx", "ry", "rz",
            "jointOrientX", "jointOrientY", "jointOrientZ",
        ]
        for attr in attrs_to_unlock:
            attr_path = f"{expected_name_with_ns}.{attr}"
            if cmds.getAttr(attr_path, lock=True):
                cmds.setAttr(attr_path, lock=False)

        cmds.setAttr(f"{expected_name_with_ns}.jointOrientX", 0)
        cmds.setAttr(f"{expected_name_with_ns}.jointOrientY", 0)
        cmds.setAttr(f"{expected_name_with_ns}.jointOrientZ", 0)

        target_matrix = cmds.xform(resolved_target, q=True, ws=True, matrix=True)
        cmds.xform(expected_name_with_ns, ws=True, matrix=target_matrix)

        success_log.append(f"SNAPPED:  {expected_name_with_ns}  ===>  {resolved_target}")

    print(f"\nSkeleton kept in namespace '{crowd_ns}' for skin transfer.")

    # --- PRINT SUMMARY LIST ---
    print("\n=============================================")
    print("        JOINT SNAPPING REPORT SUMMARY        ")
    print("=============================================")
    
    if success_log:
        print("\nSUCCESSFULLY SNAPPED JOINTS:")
        for log in success_log:
            print(f"  {log}")
            
    if skipped_log:
        print("\nSKIPPED / FAILED JOINTS:")
        for log in skipped_log:
            print(f"  {log}")
            
    print("\n=============================================\n")

    return success_log, skipped_log, crowd_ns
