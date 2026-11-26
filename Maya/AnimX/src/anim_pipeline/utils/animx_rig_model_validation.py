"""
animx_rig_model_validation.py

Rig vs published model geometry validation.

Compares geometry under the selected rig top node with the geometry recorded
in the latest published model metadata. Uses PRODUCTION_PATH / JOB_PATH
to resolve the asset's model publish location, e.g.:

  Asset top node:  propDhaliHelmetMM105Seq
  Model publish:   {PRODUCTION_PATH}/Assets/propDhaliHelmetMM105Seq/publish/model/AvA/<latest_version>/metadata.json
"""

import json
import os
import re
from pathlib import Path

try:
    import maya.cmds as cmds  # type: ignore
except ImportError:
    cmds = None


# ---------------------------------------------------------------------------
# Metadata helpers  (inlined from METAL model_metadata_extractor — no cross-repo dep)
# ---------------------------------------------------------------------------

def _load_metadata(metadata_path):
    """Load metadata.json from a version folder path (or direct .json path)."""
    path = Path(metadata_path)
    if path.suffix.lower() != ".json":
        path = path / "metadata.json"
    if not path.exists():
        return {}
    try:
        with open(path, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


#: Keys that mark an old flat modelling block (METAL get_modelling_section).
_FLAT_MODEL_MARKERS = ("geometryNames", "hierarchy", "meshDetails", "totalVertexCount",
                       "geometrySet", "renderGroup")


def _get_modelling_section(metadata_path_or_dict):
    """The modelling block of a record, nested or flat (METAL
    model_metadata_extractor.get_modelling_section, MAYA-452).

    Modelling now nests its keys under DepartmentMetadata["model"], as METAL and
    TARS write them. Records written before that are flat, so both shapes are
    read. A flat block is claimed only when it looks like modelling data.
    """
    if isinstance(metadata_path_or_dict, dict):
        data = metadata_path_or_dict
    else:
        data = _load_metadata(metadata_path_or_dict)
    section = data.get("DepartmentMetadata")
    if section is None:
        section = data
    if not isinstance(section, dict):
        return {}
    nested = section.get("model")
    if isinstance(nested, dict):
        return nested
    if any(k in section for k in _FLAT_MODEL_MARKERS):
        return section
    return {}


def _get_geometry_names(metadata_path_or_dict):
    """Return geometry short names from the modelling block of a metadata.json."""
    return _get_modelling_section(metadata_path_or_dict).get("geometryNames") or []


# ---------------------------------------------------------------------------
# Production path resolution
# ---------------------------------------------------------------------------

def get_production_path():
    """
    Return the Production root path (e.g. Q:\\METAL\\projects\\OSS\\Production).

    Uses PRODUCTION_PATH from the environment first. If not set or invalid,
    derives from JOB_PATH by finding the "Production" segment.
    """
    production_path = os.environ.get("PRODUCTION_PATH")
    if production_path:
        p = Path(production_path)
        if p.exists():
            return p
    job_path = os.environ.get("JOB_PATH")
    if not job_path:
        return None
    parts = Path(job_path).parts
    try:
        idx = parts.index("Production")
        return Path(*parts[: idx + 1])
    except ValueError:
        return None


def get_asset_model_publish_root(asset_name):
    """
    Return the model publish root for an asset (publish/model/AvA), without version.

    Path: {PRODUCTION_PATH}/Assets/{asset_name}/publish/model/AvA
    """
    production_path = get_production_path()
    if not production_path or not (asset_name or "").strip():
        return None
    return production_path / "Assets" / asset_name.strip() / "publish" / "model" / "AvA"


def get_latest_model_version_folder(asset_name):
    """
    Find the latest version folder (v001, v002, …) under the asset's model AvA publish.

    Returns:
        tuple: (latest_version_string, version_folder_path) e.g. ("v003", Path(...)),
               or (None, None) if not found.
    """
    root = get_asset_model_publish_root(asset_name)
    if not root or not root.exists():
        return None, None
    version_folders = [
        item for item in os.listdir(root)
        if (root / item).is_dir() and re.match(r"v\d{3}", item)
    ]
    if not version_folders:
        return None, None
    version_folders.sort()
    latest = version_folders[-1]
    return latest, root / latest


def get_published_model_metadata_path(asset_name):
    """
    Return the path to the latest published model version folder (contains metadata.json).

    Returns:
        Path to the version folder, or None if not found.
    """
    _, version_folder = get_latest_model_version_folder(asset_name)
    return version_folder


# ---------------------------------------------------------------------------
# Maya scene helpers
# ---------------------------------------------------------------------------

def get_rig_top_node_from_selection():
    """
    Get the rig top node from the current Maya selection.

    Returns:
        tuple: (full_dag_path, short_name), or (None, None) if nothing valid is selected.
    """
    if cmds is None:
        return None, None
    sel = cmds.ls(selection=True, long=True) or []
    if not sel:
        return None, None
    node = sel[0]
    if not cmds.objExists(node):
        return None, None
    if cmds.nodeType(node) == "mesh":
        parents = cmds.listRelatives(node, parent=True, fullPath=True)
        node = parents[0] if parents else node
    short_name = node.split("|")[-1].split(":")[-1].strip()
    return node, short_name


def _short_name(full_path):
    """Return the short name (no namespace, last DAG component) of a full path."""
    return (full_path.split("|")[-1].split(":")[-1]).strip()


def find_geo_group_under_node(top_node):
    """
    Find the 'geo' group under the given rig top node (short name "geo", any namespace).

    Returns:
        Full DAG path of the geo group, or None if not found.
    """
    if cmds is None or not top_node or not cmds.objExists(top_node):
        return None
    try:
        descendants = cmds.listRelatives(
            top_node, allDescendents=True, fullPath=True, type="transform"
        ) or []
        for node in descendants:
            if _short_name(node) == "geo":
                return node
        return None
    except Exception:
        return None


def get_geometry_short_names_under_node(top_node):
    """
    Collect all mesh transform short names under the 'geo' group of the rig.

    Returns:
        list[str]: Sorted list of unique short names, or [] if geo group not found.
    """
    if cmds is None or not top_node or not cmds.objExists(top_node):
        return []
    geo_group = find_geo_group_under_node(top_node)
    if not geo_group:
        return []
    try:
        descendants = cmds.listRelatives(
            geo_group, allDescendents=True, fullPath=True, type="transform"
        ) or []
        self_shape = cmds.listRelatives(
            geo_group, children=True, fullPath=True, type="mesh"
        )
        if self_shape:
            descendants = [geo_group] + list(descendants)
        transforms_with_mesh = [
            t for t in descendants
            if cmds.listRelatives(t, children=True, fullPath=True, type="mesh")
        ]
        return sorted({_short_name(t) for t in transforms_with_mesh})
    except Exception:
        return []


def get_published_geometry_names(asset_name):
    """
    Get geometry short names from the latest published model metadata.json.

    Returns:
        list[str]: Geometry names, or [] if metadata is missing or invalid.
    """
    version_folder = get_published_model_metadata_path(asset_name)
    if not version_folder:
        return []
    return _get_geometry_names(version_folder)


# ---------------------------------------------------------------------------
# Core comparison
# ---------------------------------------------------------------------------

def compare_rig_to_published_geometry(rig_top_node=None, asset_name=None):
    """
    Compare geometry on the published asset with geometry under the rig hierarchy.

    The rig top node's short name is used as the asset name to locate the latest
    published model under:
        {PRODUCTION_PATH}/Assets/{asset_name}/publish/model/AvA/<latest_version>/

    Args:
        rig_top_node: Optional. If None, uses the current Maya selection.
        asset_name:   Optional. If None, derived from the rig top node's short name.

    Returns:
        dict with keys:
            published_names, rig_names, only_in_published, only_in_rig,
            in_both, match, rig_top_node, asset_name,
            published_metadata_path, geo_group, error
    """
    result = {
        "published_names":       [],
        "rig_names":             [],
        "only_in_published":     [],
        "only_in_rig":           [],
        "in_both":               [],
        "match":                 False,
        "rig_top_node":          None,
        "asset_name":            None,
        "published_metadata_path": None,
        "geo_group":             None,
        "error":                 None,
    }

    if cmds is None:
        result["error"] = "Maya (cmds) not available."
        return result

    if rig_top_node is None and asset_name is None:
        rig_top_node, asset_name = get_rig_top_node_from_selection()
        if rig_top_node is None:
            result["error"] = "No valid selection. Select the top node of the rig."
            return result
    elif rig_top_node is not None and asset_name is None:
        asset_name = _short_name(rig_top_node)
    elif asset_name and rig_top_node is None:
        pass  # asset_name provided, rig comparison skipped
    else:
        asset_name = asset_name or _short_name(rig_top_node)

    result["asset_name"]  = asset_name
    result["rig_top_node"] = rig_top_node

    published     = get_published_geometry_names(asset_name)
    result["published_names"] = published
    version_folder = get_published_model_metadata_path(asset_name)
    result["published_metadata_path"] = str(version_folder) if version_folder else None

    if not version_folder:
        result["error"] = (
            f"No published model found for asset '{asset_name}'. "
            f"Expected: .../Assets/{asset_name}/publish/model/AvA/<version>"
        )
        return result

    if rig_top_node:
        geo_group = find_geo_group_under_node(rig_top_node)
        result["geo_group"] = str(geo_group) if geo_group else None
        if not geo_group:
            result["error"] = (
                "No 'geo' group found under the rig top node. "
                "Rig geometry is read from meshes under the 'geo' group."
            )
        rig_names = get_geometry_short_names_under_node(rig_top_node)
        result["rig_names"] = rig_names
        set_pub = set(published)
        set_rig = set(rig_names)
        result["only_in_published"] = sorted(set_pub - set_rig)
        result["only_in_rig"]       = sorted(set_rig - set_pub)
        result["in_both"]           = sorted(set_pub & set_rig)
        result["match"]             = set_pub == set_rig
    else:
        result["match"]             = True
        result["only_in_published"] = list(published)
        result["only_in_rig"]       = []
        result["in_both"]           = []

    return result
