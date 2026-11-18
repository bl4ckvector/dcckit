"""
SyncEngine Logic - Checks for existing asset versions in the scene and compares
with latest published versions.

Migrated from MayaMetalTools/utils/rig_notifier.py
"""

import os
import re
import warnings
from pathlib import Path

import maya.cmds as cmds


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_namespace_from_ref_node(ref_node):
    """Return the namespace for a reference node, stripping the leading colon."""
    try:
        return cmds.referenceQuery(ref_node, namespace=True).lstrip(":")
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# Scene inspection
# ---------------------------------------------------------------------------

def list_usd_stages_in_scene():
    """
    Step 1: List out all USD stage files in the scene.

    Returns a list of dicts:
        {"transform": <full-path>, "proxy_shape": <full-path>, "file_path": <str>}
    """
    stages = []
    proxy_shapes = cmds.ls(type="mayaUsdProxyShape", long=True) or []

    for proxy_shape in proxy_shapes:
        parents = cmds.listRelatives(proxy_shape, parent=True, fullPath=True) or []
        if parents:
            stage_transform = parents[0]
            try:
                file_path = cmds.getAttr(f"{proxy_shape}.filePath")
                stages.append({
                    "transform": stage_transform,
                    "proxy_shape": proxy_shape,
                    "file_path": file_path,
                })
            except Exception:
                pass

    return stages


def get_assets_from_reference_nodes():
    """
    Walk all transform nodes, locate those with Pull_UfePath, determine their
    scope (Characters / Props / Environment) and find the associated Maya
    reference file.

    Returns:
        dict  {"Characters": [...], "Props": [...], "Environment": [...]}
    """
    assets_by_scope = {
        "Characters": [],
        "Props": [],
        "Environment": [],
    }

    try:
        all_transforms = cmds.ls(type="transform") or []

        for transform_node in all_transforms:
            try:
                if not cmds.attributeQuery("Pull_UfePath", node=transform_node, exists=True):
                    continue

                try:
                    ufe_path_attr = cmds.getAttr(f"{transform_node}.Pull_UfePath")
                    if not ufe_path_attr:
                        continue
                except Exception:
                    continue

                ufe_path_str = str(ufe_path_attr)

                if "," not in ufe_path_str:
                    continue

                prim_path_str = ufe_path_str.split(",")[-1]

                scope_name = None
                if "/Characters/" in prim_path_str:
                    scope_name = "Characters"
                elif "/Props/" in prim_path_str:
                    scope_name = "Props"
                elif "/Environment/" in prim_path_str:
                    scope_name = "Environment"

                if not scope_name:
                    continue

                # --- Resolve the Maya reference file path ---
                ref_file_path = None
                ref_node = None

                # Method 1: transform itself is referenced
                try:
                    if cmds.referenceQuery(transform_node, isNodeReferenced=True):
                        ref_node = cmds.referenceQuery(transform_node, referenceNode=True)
                        ref_file_path = cmds.referenceQuery(ref_node, filename=True)
                except Exception:
                    pass

                # Method 2: outgoing connections to reference nodes
                if not ref_file_path:
                    try:
                        connected = cmds.listConnections(
                            transform_node, source=False, destination=True
                        ) or []
                        for node in connected:
                            try:
                                if cmds.nodeType(node) == "reference":
                                    ref_node = node
                                    ref_file_path = cmds.referenceQuery(node, filename=True)
                                    if ref_file_path:
                                        break
                            except Exception:
                                continue
                    except Exception:
                        pass

                # Method 3: direct children
                if not ref_file_path:
                    try:
                        children = cmds.listRelatives(
                            transform_node, children=True, fullPath=True
                        ) or []
                        for child in children:
                            try:
                                if cmds.referenceQuery(child, isNodeReferenced=True):
                                    ref_node = cmds.referenceQuery(child, referenceNode=True)
                                    ref_file_path = cmds.referenceQuery(ref_node, filename=True)
                                    if ref_file_path:
                                        break
                            except Exception:
                                continue
                    except Exception:
                        pass

                # Method 4: all descendants
                if not ref_file_path:
                    try:
                        descendants = cmds.listRelatives(
                            transform_node, allDescendents=True, fullPath=True
                        ) or []
                        for desc in descendants:
                            try:
                                if cmds.referenceQuery(desc, isNodeReferenced=True):
                                    ref_node = cmds.referenceQuery(desc, referenceNode=True)
                                    ref_file_path = cmds.referenceQuery(ref_node, filename=True)
                                    if ref_file_path:
                                        break
                            except Exception:
                                continue
                    except Exception:
                        pass

                if ref_file_path:
                    asset_name = extract_asset_name_from_path(ref_file_path)
                    if not asset_name:
                        asset_name = transform_node.split("|")[-1].split(":")[-1]

                    namespace = _get_namespace_from_ref_node(ref_node)

                    assets_by_scope[scope_name].append({
                        "maya_node": transform_node,
                        "reference_node": ref_node,
                        "namespace": namespace,
                        "asset_name": asset_name,
                        "reference_path": ref_file_path,
                        "current_version": extract_version_from_path(ref_file_path),
                        "prim_path": prim_path_str,
                    })

            except Exception:
                pass

    except Exception as e:
        print(f"[SyncEngine] Error getting assets from reference nodes: {e}")

    return assets_by_scope


# ---------------------------------------------------------------------------
# Path utilities
# ---------------------------------------------------------------------------

def extract_version_from_path(file_path):
    """
    Return the version folder name from a publish path.
    Example: /path/to/asset/v001/file.usd  ->  "v001"
    """
    if not file_path:
        return None
    parts = file_path.replace("\\", "/").split("/")
    return parts[-2] if len(parts) >= 2 else None


def extract_asset_name_from_path(file_path):
    """
    Return the asset name from a publish path.
    Example: q:/…/Assets/vhclMIG21Ahuja/publish/rig/AvA/v009/…  ->  "vhclMIG21Ahuja"
    """
    if not file_path:
        return None

    parts = file_path.replace("\\", "/").split("/")

    # Primary: folder immediately after "Assets"
    try:
        idx = parts.index("Assets")
        candidate = parts[idx + 1] if idx + 1 < len(parts) else None
        if candidate and candidate != "publish":
            return candidate
    except ValueError:
        pass

    # Fallback: folder immediately before "publish"
    try:
        idx = parts.index("publish")
        candidate = parts[idx - 1] if idx > 0 else None
        if candidate and candidate != "Assets":
            return candidate
    except ValueError:
        pass

    # Last resort: strip extension and common suffixes from filename
    if parts:
        name = os.path.splitext(parts[-1])[0]
        name = re.sub(r"_(rig|model|lookdev|groom|master)$", "", name)
        return name

    return None


# ---------------------------------------------------------------------------
# Version checking
# ---------------------------------------------------------------------------

def get_latest_published_version(asset_name, scope_name):
    """
    Scan the rig publish folder for the highest version number.

    Returns:
        (latest_version_str, publish_path_str)  or  (None, None/path_str)
    """
    try:
        production_path = Path(os.environ.get("PRODUCTION_PATH", ""))
        if not production_path or not str(production_path).strip():
            return None, None

        base_asset = asset_name[:-4] if asset_name.endswith("_rig") else asset_name
        if not asset_name.endswith("_rig"):
            warnings.warn(
                f"[SyncEngine] Asset '{asset_name}' does not end with '_rig'. Using as-is."
            )

        publish_path = production_path / "Assets" / base_asset / "publish" / "rig" / "AvA"

        if not publish_path.exists() or not publish_path.is_dir():
            return None, str(publish_path)

        version_folders = [
            item
            for item in os.listdir(publish_path)
            if (publish_path / item).is_dir() and re.match(r"v\d{3}", item)
        ]

        if not version_folders:
            return None, str(publish_path)

        version_folders.sort()
        return version_folders[-1], str(publish_path)

    except Exception:
        return None, None


def check_latest_versions(asset_info_list):
    """
    Annotate each asset dict with 'latest_version', 'publish_path', and
    'update_available'.
    """
    for asset in asset_info_list:
        latest, pub_path = get_latest_published_version(
            asset.get("asset_name"), asset.get("scope")
        )
        asset["latest_version"] = latest
        asset["publish_path"] = pub_path
        asset["update_available"] = False

        current = asset.get("current_version")
        if latest and current:
            try:
                cur_num = int(current[1:]) if current.startswith("v") else 0
                lat_num = int(latest[1:]) if latest.startswith("v") else 0
                asset["update_available"] = lat_num > cur_num
            except (ValueError, IndexError):
                pass

    return asset_info_list


def check_asset_versions():
    """
    Main entry point — returns a flat list of asset dicts with version info.
    Each dict has keys:
        stage, scope, asset_name, maya_node, reference_node,
        reference_path, current_version, prim_path,
        latest_version, publish_path, update_available
    """
    stages = list_usd_stages_in_scene()
    if not stages:
        return []

    assets_by_scope = get_assets_from_reference_nodes()
    stage_transforms = {s["transform"] for s in stages}

    asset_info_list = []
    for scope_name, assets in assets_by_scope.items():
        for asset in assets:
            maya_node = asset["maya_node"]
            stage_transform = next(
                (st for st in stage_transforms if st in maya_node), "Unknown"
            )
            asset_info_list.append({
                "stage": stage_transform,
                "scope": scope_name,
                "asset_name": asset["asset_name"],
                "maya_node": maya_node,
                "reference_node": asset["reference_node"],
                "reference_path": asset["reference_path"],
                "current_version": asset["current_version"],
                "prim_path": asset["prim_path"],
            })

    return check_latest_versions(asset_info_list)


# ---------------------------------------------------------------------------
# Reference update
# ---------------------------------------------------------------------------

def find_reference_file_in_version(version_path):
    """Return the first .ma or .mb file found in *version_path*, or None."""
    version_path = Path(version_path)
    if not version_path.exists() or not version_path.is_dir():
        return None
    for ext in (".ma", ".mb"):
        files = list(version_path.glob(f"*{ext}"))
        if files:
            return files[0]
    return None


def update_asset_to_latest_version(asset_info):
    """
    Reload the Maya reference for *asset_info* to its latest published version.

    Returns:
        (success: bool, message: str)
    """
    try:
        asset_name = asset_info.get("asset_name")
        latest_version = asset_info.get("latest_version")
        publish_path = asset_info.get("publish_path")
        reference_node = asset_info.get("reference_node")

        if not all([asset_name, latest_version, publish_path, reference_node]):
            return False, "Missing required asset information"

        if not cmds.objExists(reference_node):
            return False, f"Reference node '{reference_node}' does not exist in scene"

        version_path = Path(publish_path) / latest_version
        new_ref_file = find_reference_file_in_version(version_path)
        if not new_ref_file:
            return False, f"No .ma/.mb file found in {version_path}"

        new_ref_path = str(new_ref_file).replace("\\", "/")
        cmds.file(new_ref_path, loadReference=reference_node)
        return True, f"Updated {asset_name} to {latest_version}"

    except Exception as e:
        return False, f"Error updating asset: {e}"


def update_outdated_assets(asset_info_list=None):
    """
    Update all outdated assets to their latest versions.

    Returns:
        {"updated": [...], "failed": [...], "skipped": [...]}
    """
    results = {"updated": [], "failed": [], "skipped": []}

    if asset_info_list is None:
        asset_info_list = check_asset_versions()

    outdated = [a for a in asset_info_list if a.get("update_available")]

    if not outdated:
        results["skipped"] = asset_info_list
        return results

    for asset in outdated:
        asset_name = asset.get("asset_name", "Unknown")
        current_version = asset.get("current_version", "Unknown")
        latest_version = asset.get("latest_version", "Unknown")

        success, message = update_asset_to_latest_version(asset)

        if success:
            results["updated"].append({
                "asset_name": asset_name,
                "old_version": current_version,
                "new_version": latest_version,
                "message": message,
            })
        else:
            results["failed"].append({
                "asset_name": asset_name,
                "current_version": current_version,
                "latest_version": latest_version,
                "error": message,
            })

    results["skipped"] = [a for a in asset_info_list if not a.get("update_available")]
    return results
