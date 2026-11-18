"""
crowd_cleanup.py
Organizes the Maya outliner into the standard crowd hierarchy and runs scene cleanup.

Hierarchy built:
    <asset_name>          (top group — asset name from JOB_PATH, same as AssetChecker)
    ├── rig               (crowd skeleton roots parented here)
    └── model             (transferred mesh transforms parented here)

Scene cleanup:
    - Unknown nodes       (unlock + delete)
    - Unused nodes        (MLdeleteUnused)
    - References          (remove all non-default references)
    - Display layers      (delete all except defaultLayer)
"""

import os
import maya.cmds as cmds
import maya.mel as mel


# ── Asset name ────────────────────────────────────────────────────────────────

def get_asset_name():
    """
    Derive asset name from JOB_PATH environment variable, identical to
    the AssetChecker validator logic (asset = path parts[-2]).
    Falls back to the scene's single non-camera root transform, then 'crowd_asset'.
    """
    job_env = os.environ.get("JOB_PATH", "").strip()
    if job_env:
        parts = job_env.replace("\\", "/").rstrip("/").split("/")
        if len(parts) >= 2:
            candidate = parts[-2].strip()
            if candidate:
                return candidate

    # Fallback: single non-camera root transform
    default_cameras = {"persp", "top", "front", "side"}
    roots = []
    for node in (cmds.ls(assemblies=True) or []):
        if node in default_cameras:
            continue
        shapes = cmds.listRelatives(node, shapes=True) or []
        if any(cmds.nodeType(s) == "camera" for s in shapes):
            continue
        roots.append(node.split("|")[-1].split(":")[-1])

    if len(roots) == 1:
        return roots[0]

    return "crowd_asset"


# ── Outliner structure ────────────────────────────────────────────────────────

def _non_camera_roots():
    """Return root-level (assembly) transform names, excluding default cameras."""
    default_cameras = {"persp", "top", "front", "side"}
    result = []
    for node in (cmds.ls(assemblies=True) or []):
        if node in default_cameras:
            continue
        shapes = cmds.listRelatives(node, shapes=True) or []
        if any(cmds.nodeType(s) == "camera" for s in shapes):
            continue
        result.append(node)
    return result


def _ensure_child_group(name, parent):
    """Return `parent|name`, creating the group if it does not exist."""
    full = f"{parent}|{name}"
    if not cmds.objExists(full):
        grp = cmds.group(empty=True, name=name)
        cmds.parent(grp, parent)
    return full


def _get_transform(node):
    """Given a shape or transform name, return the transform."""
    if cmds.objectType(node, isType="transform"):
        return node
    parents = cmds.listRelatives(node, parent=True, fullPath=False) or []
    return parents[0] if parents else node


def setup_outliner_structure(asset_name, crowd_namespace, mesh_names):
    """
    Build / enforce the crowd outliner hierarchy and parent assets into it.

    Parameters
    ----------
    asset_name      : str  - top group name (from JOB_PATH or fallback)
    crowd_namespace : str  - Maya namespace used during skeleton snap
    mesh_names      : list - mesh shape names that received skin transfer

    Returns list of log strings.
    """
    log = []

    # ── 1. Ensure top group exists with correct name ──────────────────────
    roots = _non_camera_roots()
    top_grp = None

    for r in roots:
        short = r.split("|")[-1].split(":")[-1]
        if short.lower() == asset_name.lower():
            top_grp = r
            if short != asset_name:
                top_grp = cmds.rename(r, asset_name)
                log.append(f"Renamed top group to: {asset_name}")
            else:
                log.append(f"Top group exists: {asset_name}")
            break

    if top_grp is None:
        top_grp = cmds.group(empty=True, name=asset_name)
        log.append(f"Created top group: {asset_name}")

    # ── 2. Create rig / model sub-groups ─────────────────────────────────
    rig_full   = _ensure_child_group("rig",   top_grp)
    model_full = _ensure_child_group("model", top_grp)
    log.append(f"Sub-groups ready: {top_grp}|rig  /  {top_grp}|model")

    # ── 3. Parent crowd skeleton root JOINT(s) under rig ─────────────────
    if crowd_namespace:
        # Only joints — skip any non-joint nodes (locators, transforms, curves)
        ns_joints = cmds.ls(f"{crowd_namespace}:*", type="joint") or []
        # Root joints = joints whose immediate parent is NOT a joint
        sk_roots = [
            j for j in ns_joints
            if not (cmds.listRelatives(j, parent=True, type="joint") or [])
        ]

        for root in sk_roots:
            try:
                cur_par = cmds.listRelatives(root, parent=True, fullPath=False)
                cur_par_short = (cur_par[0] if cur_par else "").split("|")[-1].split(":")[-1]
                if cur_par_short != "rig":
                    cmds.parent(root, rig_full)
                    log.append(f"Parented skeleton root '{root.split('|')[-1]}' under rig")
                else:
                    log.append(f"Skeleton root already under rig")
            except Exception as e:
                log.append(f"  Warning — could not parent {root}: {e}")

        # Delete any non-joint nodes from the namespace still at root level
        ns_non_joints = [
            n for n in (cmds.ls(f"{crowd_namespace}:*") or [])
            if cmds.nodeType(n) != "joint" and not cmds.listRelatives(n, parent=True)
        ]
        for node in ns_non_joints:
            try:
                cmds.delete(node)
                log.append(f"  Deleted non-joint namespace node: {node.split(':')[-1]}")
            except Exception as e:
                log.append(f"  Warning — could not delete '{node}': {e}")

        # Purge any non-joint direct children of rig (should be joints only)
        for child in (cmds.listRelatives(rig_full, children=True, fullPath=False) or []):
            if cmds.nodeType(child) != "joint":
                try:
                    cmds.delete(child)
                    log.append(f"  Deleted non-joint from rig: {child}")
                except Exception as e:
                    log.append(f"  Warning — could not delete '{child}': {e}")
    else:
        log.append("  No crowd namespace set — skipping skeleton parenting")

    # ── 4. Parent transferred mesh transforms under model ─────────────────
    for mesh in mesh_names:
        if not cmds.objExists(mesh):
            log.append(f"  Skipping '{mesh}' — not found in scene")
            continue
        xform = _get_transform(mesh)
        try:
            cur_par = cmds.listRelatives(xform, parent=True, fullPath=False)
            cur_par_short = (cur_par[0] if cur_par else "").split("|")[-1].split(":")[-1]
            if cur_par_short != "model":
                cmds.parent(xform, model_full)
                log.append(f"Parented '{xform}' under model")
            else:
                log.append(f"'{xform}' already under model")
        except Exception as e:
            log.append(f"  Warning — could not parent {xform}: {e}")

    # ── 5. Delete everything else at root level ───────────────────────────
    for node in _non_camera_roots():
        short = node.split("|")[-1].split(":")[-1]
        if short.lower() == asset_name.lower():
            continue
        try:
            cmds.delete(node)
            log.append(f"Deleted root node: {short}")
        except Exception as e:
            log.append(f"  Warning — could not delete '{short}': {e}")

    # ── 6. Delete any children of the top group that are NOT rig / model ──
    keep = {"rig", "model"}
    top_children = cmds.listRelatives(top_grp, children=True, fullPath=False) or []
    for child in top_children:
        child_short = child.split("|")[-1].split(":")[-1]
        if child_short in keep:
            continue
        try:
            cmds.delete(child)
            log.append(f"Deleted extra child: {child_short}")
        except Exception as e:
            log.append(f"  Warning — could not delete '{child_short}': {e}")

    return log


# ── Namespace removal ────────────────────────────────────────────────────────

def remove_namespace(crowd_namespace):
    """
    Merge the crowd skeleton namespace into the root namespace, stripping the
    prefix from all joints (e.g. biped_default:Hips -> Hips).
    Must be called AFTER the skeleton has been parented into the rig group.
    Returns a log list.
    """
    log = []
    if not crowd_namespace:
        log.append("No namespace to remove")
        return log

    if not cmds.namespace(exists=crowd_namespace):
        log.append(f"  Namespace '{crowd_namespace}' not found (already removed?)")
        return log

    try:
        cmds.namespace(set=":")
        cmds.namespace(
            removeNamespace=crowd_namespace,
            mergeNamespaceWithRoot=True,
        )
        log.append(f"  Removed namespace '{crowd_namespace}' — joints renamed to root")
    except Exception as e:
        log.append(f"  Warning — could not remove namespace '{crowd_namespace}': {e}")

    return log


# ── Standard cleanup passes ───────────────────────────────────────────────────

def clean_unknown_nodes():
    """Unlock and delete all unknown node types. Returns log list."""
    log = []
    unknowns = cmds.ls(type="unknown") or []
    if not unknowns:
        log.append("None found")
        return log
    for node in list(unknowns):
        try:
            if cmds.objExists(node):
                cmds.lockNode(node, lock=False)
                cmds.delete(node)
                log.append(f"  Deleted: {node}")
        except Exception as e:
            log.append(f"  Warning — {node}: {e}")
    return log


def clean_unused_nodes():
    """Run Maya's MLdeleteUnused to remove unused shading nodes. Returns log list."""
    log = []
    try:
        mel.eval("MLdeleteUnused;")
        log.append("MLdeleteUnused completed")
    except Exception as e:
        log.append(f"  Warning — MLdeleteUnused failed: {e}")
    return log


def clean_references():
    """Remove all non-default references from the scene. Returns log list."""
    log = []
    ref_nodes = cmds.ls(type="reference") or []
    default_refs = {"sharedReferenceNode"}
    custom_refs = [r for r in ref_nodes if r not in default_refs]
    if not custom_refs:
        log.append("None found")
        return log
    for ref in list(custom_refs):
        try:
            ref_file = cmds.referenceQuery(ref, filename=True, withoutCopyNumber=True)
            cmds.file(removeReference=True, referenceNode=ref)
            log.append(f"  Removed: {os.path.basename(ref_file)}")
        except Exception as e:
            log.append(f"  Warning — {ref}: {e}")
    return log


def clean_display_layers():
    """Delete all display layers except defaultLayer. Returns log list."""
    log = []
    layers = cmds.ls(type="displayLayer") or []
    extra = [l for l in layers if l != "defaultLayer"]
    if not extra:
        log.append("None found")
        return log
    for layer in extra:
        try:
            members = cmds.editDisplayLayerMembers(layer, query=True, fullNames=True) or []
            if members:
                cmds.editDisplayLayerMembers("defaultLayer", members)
            cmds.delete(layer)
            log.append(f"  Deleted: {layer}")
        except Exception as e:
            log.append(f"  Warning — {layer}: {e}")
    return log


# ── Main entry point ──────────────────────────────────────────────────────────

def run_crowd_cleanup(crowd_namespace, mesh_names):
    """
    Full crowd cleanup sequence. Returns a list of log strings.

    Steps
    -----
    1. Resolve asset name (JOB_PATH → scene root → fallback)
    2. Build outliner: top group → rig (skeleton) + model (meshes)
    3. Move stray root nodes under top group
    4. Delete unknown nodes
    5. Delete unused shading nodes  (MLdeleteUnused)
    6. Remove references
    7. Delete display layers
    """
    log = []

    asset_name = get_asset_name()
    log.append(f"Asset : {asset_name}")

    log.append("\n[ Outliner ]")
    log.extend(setup_outliner_structure(asset_name, crowd_namespace, mesh_names))

    log.append("\n[ Namespace ]")
    log.extend(remove_namespace(crowd_namespace))

    log.append("\n[ Unknown Nodes ]")
    log.extend(clean_unknown_nodes())

    log.append("\n[ Unused Nodes ]")
    log.extend(clean_unused_nodes())

    log.append("\n[ References ]")
    log.extend(clean_references())

    log.append("\n[ Display Layers ]")
    log.extend(clean_display_layers())

    return log
