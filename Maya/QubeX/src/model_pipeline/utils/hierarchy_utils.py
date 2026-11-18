# src/qubex_model_toolkit/utils/hierarchy_utils.py

"""
Hierarchy presets for your pipeline. Each key is a group name, and its value
is either None (no children) or another dict describing its children.
You may use the placeholder '<assetName>' which will be replaced at runtime.
"""

# Character hierarchy preset (existing structure)
CHAR_HIERARCHY_PRESET = {
    "geo": {
        "<assetName>": {
            "proxy": {
                "boneGeometry_GRP": None,
            },
            "hiRes": {
                "muscleGeometry_GRP": None,
            },
            "allModel": {
                "nails_GRP": None,
                "teeth_GRP": None,
                "eyes_GRP": None,
            },
        }
    }
}

# Prop hierarchy preset
PROP_HIERARCHY_PRESET = {
    "geo": {
        "<assetName>": {
            "hiRes": None,
            "proxy": None,
            "allModel": None,
        }
    }
}

# Vehicle hierarchy preset
VHCL_HIERARCHY_PRESET = {
    "geo": {
        "<assetName>": {
            "deformModel": None,
            "transformModel": None,
        }
    }
}


import getpass
import datetime
import maya.cmds as cmds

from common_utils.jobs_utils import get_current_job


def _add_metadata_attributes(node_path, asset_name, root_name, verbose=False):
    """
    Add metadata attributes to the specified node for asset tracking.
    Gets job information from the Metal environment via common_utils.

    Args:
        node_path (str): Path to the node to add attributes to
        asset_name (str): The asset name (variant)
        root_name (str): The root group name (actual asset name with prefix)
        verbose (bool): Enable verbose output
    """
    try:
        try:
            job = get_current_job()
            show        = job.show       or "unknown"
            department  = job.department or "unknown"
            job_path_str = str(job.job_path)
        except Exception:
            show        = "unknown"
            department  = "unknown"
            job_path_str = "unknown"

        def _set(attr, value):
            if not cmds.attributeQuery(attr, node=node_path, exists=True):
                cmds.addAttr(node_path, longName=attr, dataType="string")
            cmds.setAttr(f"{node_path}.{attr}", value, type="string")

        _set("assetName",   root_name)
        _set("variant",     asset_name)
        _set("show",        show)
        _set("department",  department)
        _set("jobPath",     job_path_str)
        _set("createdBy",   getpass.getuser())
        _set("createdDate", datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

        if verbose:
            print(f"[_add_metadata_attributes] Added metadata to {node_path}")
            print(f"  - assetName:  {root_name}")
            print(f"  - variant:    {asset_name}")
            print(f"  - show:       {show}")
            print(f"  - department: {department}")
            print(f"  - jobPath:    {job_path_str}")
            print(f"  - createdBy:  {getpass.getuser()}")

    except Exception as e:
        if verbose:
            print(f"[_add_metadata_attributes] Error adding metadata to {node_path}: {e}")


class HierarchyCreator:

    def __init__(self, preset):
        self.preset = preset

    def create(self, asset_name, parent=None, verbose=False):

        created_top = None

        def _recurse(level_dict, parent_node):
            nonlocal created_top
            for key, children in level_dict.items():
                grp_basename = key.replace("<assetName>", asset_name)
                full_name = grp_basename if not parent_node else f"{parent_node}|{grp_basename}"

                if cmds.objExists(full_name):
                    node = full_name
                    if verbose:
                        print(f"[Hierarchy] Re-using: {node}")
                else:
                    node = cmds.group(empty=True, name=grp_basename, parent=parent_node) \
                           if parent_node else cmds.group(empty=True, name=grp_basename)
                    if verbose:
                        print(f"[Hierarchy] Created: {node}")

                if key == "<assetName>":
                    created_top = node

                if isinstance(children, dict):
                    _recurse(children, node)

        _recurse(self.preset, parent)

        if not created_top:
            raise RuntimeError(f"Failed to create top-level '<assetName>' under {parent!r}")
        return created_top


def create_model_hierarchy(asset_name, root="geo", verbose=False):
    """
    Convenience wrapper. Ensures `root` exists, then builds the appropriate preset under it
    based on asset name prefix (char, prop, vhcl).
    Returns the path to root|asset_name.
    """
    if not cmds.objExists(root):
        cmds.group(empty=True, name=root)
        if verbose:
            print(f"[create_model_hierarchy] Created root: {root}")
    else:
        if verbose:
            print(f"[create_model_hierarchy] Root already exists: {root}")

    root_lower = root.lower()
    print(f"[create_model_hierarchy] Debug - Root: '{root}', Lower: '{root_lower}'")
    print(f"[create_model_hierarchy] Debug - Asset name (variant): '{asset_name}'")

    if root_lower.startswith('char'):
        preset = CHAR_HIERARCHY_PRESET
        asset_type = "character"
        print(f"[create_model_hierarchy] Selected CHARACTER preset for root: {root}")
    elif root_lower.startswith('prop'):
        preset = PROP_HIERARCHY_PRESET
        asset_type = "prop"
        print(f"[create_model_hierarchy] Selected PROP preset for root: {root}")
    elif root_lower.startswith('vhcl'):
        preset = VHCL_HIERARCHY_PRESET
        asset_type = "vehicle"
        print(f"[create_model_hierarchy] Selected VEHICLE preset for root: {root}")
    else:
        preset = CHAR_HIERARCHY_PRESET
        asset_type = "character (default)"
        print(f"[create_model_hierarchy] Unknown root prefix, using CHARACTER (default) preset for: {root}")

    if verbose:
        print(f"[create_model_hierarchy] Using {asset_type} hierarchy for asset: {asset_name}")

    creator = HierarchyCreator(preset)
    top = creator.create(asset_name, parent=root, verbose=verbose)

    _add_metadata_attributes(root, asset_name, root, verbose)

    if verbose:
        print(f"[create_model_hierarchy] Finished creating {asset_type} hierarchy: {top}")
    return top
