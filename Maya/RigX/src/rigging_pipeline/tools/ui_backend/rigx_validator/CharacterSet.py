"""
CharacterSet Validation Module
Validates and manages character sets in Maya scenes
"""

import json
import maya.cmds as cmds
import os
from pathlib import Path
from rigging_pipeline.utils.utils_job import get_character_name, rename_set_if_exists

DESCRIPTION = "Validate and manage character sets for proper rigging workflow"


def _get_geometry_member_short_names_from_metadata(metadata_path):
    """
    Extract geometry set member short names from published model metadata.json.
    Uses same structure as rig model audit: DepartmentMetadata.geometrySet.members
    or top-level key containing 'GeometrySet'.

    Args:
        metadata_path: Path to metadata.json file (Path or str).

    Returns:
        list: Short names of geometry members, or empty list if not found/invalid.
    """
    path = Path(metadata_path) if not isinstance(metadata_path, Path) else metadata_path
    if not path.is_file():
        return []
    try:
        with open(path, "r") as f:
            json_data = json.load(f)
    except Exception:
        return []
    if not isinstance(json_data, dict):
        return []
    json_geos = []
    dept_metadata = json_data.get("DepartmentMetadata", {})
    if isinstance(dept_metadata, dict):
        geometry_set_data = dept_metadata.get("geometrySet", {})
        if isinstance(geometry_set_data, dict):
            json_geos = geometry_set_data.get("members", [])
    if not json_geos:
        geometry_set_keys = [k for k in json_data.keys() if "GeometrySet" in k]
        if geometry_set_keys:
            raw = json_data[geometry_set_keys[0]]
            if isinstance(raw, list):
                json_geos = raw
            elif isinstance(raw, dict):
                json_geos = []
                for v in raw.values():
                    if isinstance(v, list):
                        json_geos.extend(v)
    if not isinstance(json_geos, list):
        return []
    short_names = []
    for geo in json_geos:
        if isinstance(geo, str):
            short_name = geo.split("|")[-1].split("/")[-1]
            short_names.append(short_name)
    return short_names

# Default container set when no character name (e.g. charHumanSets)
DEFAULT_CONTAINER_SET = "charHumanSets"

def create_character_sets(include_face_control=False, create_face_control_callback=None):
    """
    Core function to create character sets structure (main set, AnimSet, DeformSet, GeometrySet).
    This is the shared implementation used by both the utility tool and validation fix mode.
    
    Args:
        include_face_control (bool): Whether to create FaceControlSet (for char assets)
        create_face_control_callback (callable): Optional callback function that returns True/False
            to ask user if they want to create FaceControlSet. If None, will create automatically.
    
    Returns:
        dict: {
            'created_sets': list of set names that were created,
            'renamed_sets': list of rename messages,
            'issues': list of issue dicts (for validation mode),
            'face_control_skipped': bool (True if user skipped FaceControlSet)
        }
    """
    character_name = get_character_name()
    main_set_name = f"{character_name}Sets" if character_name else DEFAULT_CONTAINER_SET
    anim_set_name = f"{character_name}AnimSet" if character_name else "AnimSet"
    deform_set_name = f"{character_name}DeformSet" if character_name else "DeformSet"
    geometry_set_name = f"{character_name}GeometrySet" if character_name else "GeometrySet"
    face_control_set_name = f"{character_name}FaceControlSet" if character_name else "FaceControlSet"
    
    created_sets = []
    renamed_sets = []
    issues = []
    face_control_skipped = False
    
    if character_name and cmds.objExists(f"{character_name}Set"):
        try:
            singular = f"{character_name}Set"
            if cmds.objExists(main_set_name):
                try:
                    cmds.sets(singular, remove=main_set_name)
                except Exception:
                    pass
            cmds.delete(singular)
            issues.append({
                'object': singular,
                'message': f"Deleted duplicate set '{singular}' (using '{main_set_name}')",
                'fixed': True
            })
        except Exception as e:
            cmds.warning(f"Failed to delete '{character_name}Set': {e}")

    old_main_variations = ["Sets", "Set", "topset", "TopSet", "TOPSET"]
    main_renamed = False
    if cmds.objExists(main_set_name):
        main_renamed = True
    else:
        for old_name in old_main_variations:
            if cmds.objExists(main_set_name):
                main_renamed = True
                break
            if cmds.objExists(old_name):
                try:
                    cmds.rename(old_name, main_set_name)
                    renamed_sets.append(f"Renamed '{old_name}' to '{main_set_name}'")
                    issues.append({
                        'object': main_set_name,
                        'message': f"Renamed existing '{old_name}' to '{main_set_name}'",
                        'fixed': True
                    })
                    main_renamed = True
                    break
                except Exception as e:
                    error_msg = f"Failed to rename '{old_name}' to '{main_set_name}': {e}"
                    cmds.warning(error_msg)
                    issues.append({
                        'object': "Scene",
                        'message': error_msg,
                        'fixed': False
                    })
    
    if not main_renamed and not cmds.objExists(main_set_name):
        try:
            cmds.sets(name=main_set_name, empty=True)
            created_sets.append(main_set_name)
            issues.append({
                'object': main_set_name,
                'message': f"Created missing '{main_set_name}' set",
                'fixed': True
            })
        except Exception as e:
            error_msg = f"Failed to create '{main_set_name}' set: {str(e)}"
            cmds.warning(error_msg)
            issues.append({
                'object': "Scene",
                'message': error_msg,
                'fixed': False
            })
            return {
                'created_sets': created_sets,
                'renamed_sets': renamed_sets,
                'issues': issues,
                'face_control_skipped': face_control_skipped
            }
    
    legacy_sets_to_delete = ["Sets", "AllSet", "ControlSet"]
    for set_name in legacy_sets_to_delete:
        if cmds.objExists(set_name):
            try:
                if cmds.objExists(main_set_name):
                    try:
                        if cmds.sets(set_name, isMember=main_set_name):
                            cmds.sets(set_name, remove=main_set_name)
                    except Exception:
                        pass
                cmds.delete(set_name)
                issues.append({
                    'object': set_name,
                    'message': f"Deleted legacy set '{set_name}'",
                    'fixed': True
                })
            except Exception as e:
                cmds.warning(f"Failed to delete '{set_name}': {e}")
                issues.append({
                    'object': set_name,
                    'message': f"Failed to delete legacy set '{set_name}': {e}",
                    'fixed': False
                })
    
    old_anim_variations = ["AnimSet", "animSet", "ANIMSET", "animset"]
    anim_renamed = False
    if cmds.objExists(anim_set_name):
        anim_renamed = True
    else:
        for old_name in old_anim_variations:
            if cmds.objExists(anim_set_name):
                anim_renamed = True
                break
            if cmds.objExists(old_name):
                try:
                    cmds.rename(old_name, anim_set_name)
                    renamed_sets.append(f"Renamed '{old_name}' to '{anim_set_name}'")
                    issues.append({
                        'object': anim_set_name,
                        'message': f"Renamed existing '{old_name}' to '{anim_set_name}'",
                        'fixed': True
                    })
                    anim_renamed = True
                    break
                except Exception as e:
                    error_msg = f"Failed to rename '{old_name}' to '{anim_set_name}': {e}"
                    cmds.warning(error_msg)
                    issues.append({
                        'object': "Scene",
                        'message': error_msg,
                        'fixed': False
                    })
    
    if not anim_renamed and not cmds.objExists(anim_set_name):
        # Try to create from MotionSystem controls
        anim_set = create_anim_set_from_controls()
        if not anim_set:
            # Fallback to empty set
            try:
                cmds.sets(name=anim_set_name, empty=True)
                issues.append({
                    'object': anim_set_name,
                    'message': f"Created missing '{anim_set_name}' as empty set (no controls found)",
                    'fixed': True
                })
            except Exception as e:
                error_msg = f"Failed to create '{anim_set_name}': {str(e)}"
                cmds.warning(error_msg)
                issues.append({
                    'object': "Scene",
                    'message': error_msg,
                    'fixed': False
                })
        else:
            issues.append({
                'object': anim_set_name,
                'message': f"Created missing '{anim_set_name}' from MotionSystem controls",
                'fixed': True
            })
        created_sets.append(anim_set_name)
    
    # Parent AnimSet to main set
    if cmds.objExists(anim_set_name) and cmds.objExists(main_set_name):
        try:
            sets_members = cmds.sets(main_set_name, query=True) or []
            if anim_set_name not in sets_members:
                cmds.sets(anim_set_name, include=main_set_name)
                issues.append({
                    'object': anim_set_name,
                    'message': f"Parented '{anim_set_name}' to '{main_set_name}' set",
                    'fixed': True
                })
        except Exception as e:
            error_msg = f"Failed to parent '{anim_set_name}' to '{main_set_name}': {e}"
            cmds.warning(error_msg)
            issues.append({
                'object': anim_set_name,
                'message': error_msg,
                'fixed': False
            })
    
    old_deform_variations = ["DeformSet", "deformSet", "DEFORMSET", "deformset"]
    deform_renamed = False
    if cmds.objExists(deform_set_name):
        deform_renamed = True
    else:
        for old_name in old_deform_variations:
            if cmds.objExists(deform_set_name):
                deform_renamed = True
                break
            if cmds.objExists(old_name):
                try:
                    cmds.rename(old_name, deform_set_name)
                    renamed_sets.append(f"Renamed '{old_name}' to '{deform_set_name}'")
                    issues.append({
                        'object': deform_set_name,
                        'message': f"Renamed existing '{old_name}' to '{deform_set_name}'",
                        'fixed': True
                    })
                    deform_renamed = True
                    break
                except Exception as e:
                    error_msg = f"Failed to rename '{old_name}' to '{deform_set_name}': {e}"
                    cmds.warning(error_msg)
                    issues.append({
                        'object': "Scene",
                        'message': error_msg,
                        'fixed': False
                    })
    
    if not deform_renamed and not cmds.objExists(deform_set_name):
        try:
            cmds.sets(name=deform_set_name, empty=True)
            created_sets.append(deform_set_name)
            issues.append({
                'object': deform_set_name,
                'message': f"Created missing '{deform_set_name}'",
                'fixed': True
            })
        except Exception as e:
            error_msg = f"Failed to create '{deform_set_name}': {str(e)}"
            cmds.warning(error_msg)
            issues.append({
                'object': "Scene",
                'message': error_msg,
                'fixed': False
            })
    
    # Parent DeformSet to main set
    if cmds.objExists(deform_set_name) and cmds.objExists(main_set_name):
        try:
            sets_members = cmds.sets(main_set_name, query=True) or []
            if deform_set_name not in sets_members:
                cmds.sets(deform_set_name, include=main_set_name)
                issues.append({
                    'object': deform_set_name,
                    'message': f"Parented '{deform_set_name}' to '{main_set_name}' set",
                    'fixed': True
                })
        except Exception as e:
            error_msg = f"Failed to parent '{deform_set_name}' to '{main_set_name}': {e}"
            cmds.warning(error_msg)
            issues.append({
                'object': deform_set_name,
                'message': error_msg,
                'fixed': False
            })
    
    # Add all joints from DeformationSystem group to DeformSet
    if cmds.objExists(deform_set_name):
        deformation_system_group = "DeformationSystem"
        if cmds.objExists(deformation_system_group):
            try:
                # Get all joints recursively under DeformationSystem group
                all_descendants = cmds.listRelatives(deformation_system_group, allDescendents=True, type="joint", fullPath=True) or []
                # Also check if the group itself contains direct joint children
                direct_children = cmds.listRelatives(deformation_system_group, children=True, type="joint", fullPath=True) or []
                # Combine and deduplicate
                all_joints = list(set(all_descendants + direct_children))
                
                if all_joints:
                    # Get current members of DeformSet
                    current_members = cmds.sets(deform_set_name, query=True) or []
                    # Add only joints that aren't already in the set
                    joints_to_add = [j for j in all_joints if j not in current_members]
                    if joints_to_add:
                        cmds.sets(joints_to_add, add=deform_set_name)
                        issues.append({
                            'object': deform_set_name,
                            'message': f"Added {len(joints_to_add)} joint(s) from '{deformation_system_group}' to '{deform_set_name}'",
                            'fixed': True
                        })
            except Exception as e:
                error_msg = f"Failed to add joints from '{deformation_system_group}' to '{deform_set_name}': {e}"
                cmds.warning(error_msg)
                issues.append({
                    'object': "Scene",
                    'message': error_msg,
                    'fixed': False
                })
    
    old_geometry_variations = ["GeometrySet", "geometrySet", "GEOMETRYSET", "geometryset"]
    geometry_renamed = False
    if cmds.objExists(geometry_set_name):
        geometry_renamed = True
    else:
        for old_name in old_geometry_variations:
            if cmds.objExists(geometry_set_name):
                geometry_renamed = True
                break
            if cmds.objExists(old_name):
                try:
                    cmds.rename(old_name, geometry_set_name)
                    renamed_sets.append(f"Renamed '{old_name}' to '{geometry_set_name}'")
                    issues.append({
                        'object': geometry_set_name,
                        'message': f"Renamed existing '{old_name}' to '{geometry_set_name}'",
                        'fixed': True
                    })
                    geometry_renamed = True
                    break
                except Exception as e:
                    error_msg = f"Failed to rename '{old_name}' to '{geometry_set_name}': {e}"
                    cmds.warning(error_msg)
                    issues.append({
                        'object': "Scene",
                        'message': error_msg,
                        'fixed': False
                    })
    
    if not geometry_renamed and not cmds.objExists(geometry_set_name):
        try:
            cmds.sets(name=geometry_set_name, empty=True)
            created_sets.append(geometry_set_name)
            issues.append({
                'object': geometry_set_name,
                'message': f"Created missing '{geometry_set_name}'",
                'fixed': True
            })
        except Exception as e:
            error_msg = f"Failed to create '{geometry_set_name}': {str(e)}"
            cmds.warning(error_msg)
            issues.append({
                'object': "Scene",
                'message': error_msg,
                'fixed': False
            })
    
    # Parent GeometrySet to main set
    if cmds.objExists(geometry_set_name) and cmds.objExists(main_set_name):
        try:
            sets_members = cmds.sets(main_set_name, query=True) or []
            if geometry_set_name not in sets_members:
                cmds.sets(geometry_set_name, include=main_set_name)
                issues.append({
                    'object': geometry_set_name,
                    'message': f"Parented '{geometry_set_name}' to '{main_set_name}' set",
                    'fixed': True
                })
        except Exception as e:
            error_msg = f"Failed to parent '{geometry_set_name}' to '{main_set_name}': {e}"
            cmds.warning(error_msg)
            issues.append({
                'object': geometry_set_name,
                'message': error_msg,
                'fixed': False
            })
    
    # If GeometrySet has no members, populate from latest published model metadata.json (same as rig model audit)
    if cmds.objExists(geometry_set_name):
        try:
            current_members = cmds.sets(geometry_set_name, query=True) or []
            if not current_members:
                asset_name = get_character_name()
                if asset_name:
                    try:
                        from rigging_pipeline.tools.ui_core.rigx_finalize import get_latest_published_model_metadata_json_path
                        _version_str, metadata_json_path = get_latest_published_model_metadata_json_path(asset_name)
                        if metadata_json_path and metadata_json_path.is_file():
                            meta_short_names = _get_geometry_member_short_names_from_metadata(metadata_json_path)
                            if meta_short_names:
                                # Find scene transforms whose short name matches metadata (mesh or transform under character)
                                to_add = []
                                for short_name in meta_short_names:
                                    found = cmds.ls(short_name, type="transform", long=True)
                                    if not found:
                                        found = cmds.ls("*" + short_name, type="transform", long=True)
                                    for node in (found or []):
                                        if node not in to_add:
                                            to_add.append(node)
                                if to_add:
                                    cmds.sets(to_add, add=geometry_set_name)
                                    issues.append({
                                        'object': geometry_set_name,
                                        'message': f"Added {len(to_add)} geometry/transform(s) to '{geometry_set_name}' from latest published model metadata ({metadata_json_path.parent.name})",
                                        'fixed': True
                                    })
                    except Exception as e_meta:
                        cmds.warning(f"Could not populate GeometrySet from metadata: {e_meta}")
        except Exception as e:
            cmds.warning(f"Could not check/populate GeometrySet members: {e}")
    
    # Handle FaceControlSet if requested
    if include_face_control:
        if not cmds.objExists(face_control_set_name):
            should_create = True
            if create_face_control_callback:
                should_create = create_face_control_callback()
            
            if should_create:
                try:
                    cmds.sets(name=face_control_set_name, empty=True)
                    created_sets.append(face_control_set_name)
                    issues.append({
                        'object': face_control_set_name,
                        'message': f"Created missing '{face_control_set_name}'",
                        'fixed': True
                    })
                except Exception as e:
                    error_msg = f"Failed to create '{face_control_set_name}': {str(e)}"
                    cmds.warning(error_msg)
                    issues.append({
                        'object': "Scene",
                        'message': error_msg,
                        'fixed': False
                    })
            else:
                face_control_skipped = True
                issues.append({
                    'object': face_control_set_name,
                    'message': f"User chose to skip creating '{face_control_set_name}' (intentionally omitted)",
                    'fixed': True
                })
        
        # Parent FaceControlSet to main set if it exists
        if cmds.objExists(face_control_set_name) and cmds.objExists(main_set_name):
            try:
                sets_members = cmds.sets(main_set_name, query=True) or []
                if face_control_set_name not in sets_members:
                    cmds.sets(face_control_set_name, include=main_set_name)
                    issues.append({
                        'object': face_control_set_name,
                        'message': f"Parented '{face_control_set_name}' to '{main_set_name}' set",
                        'fixed': True
                    })
            except Exception as e:
                error_msg = f"Failed to parent '{face_control_set_name}' to '{main_set_name}': {e}"
                cmds.warning(error_msg)
                issues.append({
                    'object': face_control_set_name,
                    'message': error_msg,
                    'fixed': False
                })
    
    # Add any other existing sets into the container so all sets live inside main_set_name
    rest_sets_to_include = ["AllSet", "FaceAllSet", "ControlSet"]
    if character_name:
        rest_sets_to_include.append(f"{character_name}Set")
    for set_name in rest_sets_to_include:
        if set_name == main_set_name:
            continue
        if not cmds.objExists(set_name):
            continue
        try:
            if not cmds.sets(set_name, isMember=main_set_name):
                cmds.sets(set_name, include=main_set_name)
                issues.append({
                    'object': set_name,
                    'message': f"Added '{set_name}' into container '{main_set_name}'",
                    'fixed': True
                })
        except Exception as e:
            cmds.warning(f"Could not add '{set_name}' to '{main_set_name}': {e}")
    
    return {
        'created_sets': created_sets,
        'renamed_sets': renamed_sets,
        'issues': issues,
        'face_control_skipped': face_control_skipped
    }

def create_anim_set_from_controls(motion_group="MotionSystem", parent_set=None, new_set_name=None):
    """
    Create AnimSet from NURBS curve controls under MotionSystem group.
    This is the shared implementation used by multiple tools.
    
    Args:
        motion_group (str): Name of the group containing controls (default: "MotionSystem")
        parent_set (str): Name of parent set to add AnimSet to (default: None, will auto-detect)
        new_set_name (str): Name for the AnimSet (default: None, will auto-generate with character prefix)
    
    Returns:
        str: Name of the created AnimSet, or None if creation failed
    """
    # Get character name for set naming
    character_name = get_character_name()
    if parent_set is None:
        parent_set = f"{character_name}Sets" if character_name else DEFAULT_CONTAINER_SET
    if new_set_name is None:
        new_set_name = f"{character_name}AnimSet" if character_name else "AnimSet"
    
    if not cmds.objExists(motion_group):
        cmds.warning(f"Group '{motion_group}' does not exist.")
        return None

    # Find all child transforms under MotionSystem
    all_children = cmds.listRelatives(motion_group, allDescendents=True, type="transform") or []
    
    # Filter for those with nurbsCurve shapes and not under IKCurve
    control_transforms = []
    for node in all_children:
        # Get the full path of the node
        node_path = cmds.ls(node, long=True)[0] if cmds.ls(node, long=True) else node
        
        # Skip if node is under IKCurve group
        if "|IKCurve|" in node_path:
            continue
            
        shapes = cmds.listRelatives(node, shapes=True, fullPath=True) or []
        for shape in shapes:
            if cmds.nodeType(shape) == "nurbsCurve":
                control_transforms.append(node)
                break  # Stop after first valid shape

    if not control_transforms:
        cmds.warning("No NURBS curve controls found under MotionSystem.")
        return None

    # Try to rename existing "AnimSet" if it exists
    old_anim_set_name = "AnimSet"
    actual_anim_set_name = rename_set_if_exists(old_anim_set_name, new_set_name)
    
    # Also try to rename parent set if needed (e.g. "Sets" or legacy name -> charHumanSets)
    old_parent_set_name = "Sets"
    actual_parent_set_name = rename_set_if_exists(old_parent_set_name, parent_set)
    
    # Create new set if it doesn't exist
    if not cmds.objExists(actual_anim_set_name):
        anim_set = cmds.sets(control_transforms, name=actual_anim_set_name)
    else:
        anim_set = actual_anim_set_name
        cmds.sets(control_transforms, edit=True, forceElement=anim_set)

    # Parent new set under the main set
    if cmds.objExists(actual_parent_set_name):
        cmds.sets(anim_set, include=actual_parent_set_name)
    else:
        cmds.warning(f"Parent set '{actual_parent_set_name}' does not exist. '{actual_anim_set_name}' created standalone.")

    print(f"Created '{actual_anim_set_name}' with {len(control_transforms)} controls.")
    return anim_set

# Global variable to track intentionally skipped sets across function calls
_intentionally_skipped_sets = []

def get_asset_prefix():
    """Get asset prefix from JOB_PATH to determine if FaceControlSet is required"""
    job_path_env = os.environ.get("JOB_PATH")
    if not job_path_env:
        return "unknown"
    
    try:
        JOB_PATH = Path(job_path_env)
        data = str(JOB_PATH).split(os.sep)
        if len(data) >= 4:
            asset_name = data[-2] if len(data) > 1 else "unknown"
            # Extract prefix (first 4 characters)
            prefix = asset_name[:4].lower()
            return prefix
    except Exception:
        pass
    
    return "unknown"

def run_validation(mode="check", objList=None):
    """Run the validation module"""
    global _intentionally_skipped_sets
    issues = []
    
    # Get character name for set naming
    character_name = get_character_name()
    main_set_name = f"{character_name}Sets" if character_name else DEFAULT_CONTAINER_SET
    anim_set_name = f"{character_name}AnimSet" if character_name else "AnimSet"
    deform_set_name = f"{character_name}DeformSet" if character_name else "DeformSet"
    geometry_set_name = f"{character_name}GeometrySet" if character_name else "GeometrySet"
    
    try:
        # Check if scene is empty (no transform nodes except default Maya nodes)
        all_transforms = cmds.ls(type='transform', long=True) or []
        default_nodes = ['persp', 'top', 'front', 'side', 'bottom', 'back', 'left']
        custom_nodes = [node for node in all_transforms if cmds.ls(node, long=False)[0] not in default_nodes]
        
        # If scene is empty (no custom transform nodes), pass validation
        if not custom_nodes:
            issues.append({
                'object': "Scene",
                'message': "All validations passed",
                'fixed': True
            })
            return {"status": "success", "issues": issues, "total_checked": 1, "total_issues": len(issues)}
        
        if mode == "check":
            # First check: Look for main set
            try:
                sets_node = cmds.ls(main_set_name, type='objectSet')
            except Exception as e:
                sets_node = []
            
            if not sets_node:
                # Main set not found - this is an error
                if not character_name:
                    # Provide helpful message when character name is not found
                    issues.append({
                        'object': "Scene",
                        'message': f"Missing '{main_set_name}' set - required for character set validation. Character name not detected (JOB_PATH not set or top group not found). Please set JOB_PATH or ensure scene has a top group matching the character name.",
                        'fixed': False
                    })
                else:
                    issues.append({
                        'object': "Scene",
                        'message': f"Missing '{main_set_name}' set - required for character set validation",
                        'fixed': False
                    })
            else:
                # Main set found, now check for required sets
                # FaceControlSet is only required for 'char' prefixed assets
                asset_prefix = get_asset_prefix()
                required_sets = [anim_set_name, deform_set_name, geometry_set_name]
                
                # Only add FaceControlSet for character assets
                face_control_set_name = f"{character_name}FaceControlSet" if character_name else "FaceControlSet"
                if asset_prefix == "char":
                    required_sets.append(face_control_set_name)
                    print(f"Asset prefix '{asset_prefix}' detected - {face_control_set_name} is required")
                else:
                    print(f"Asset prefix '{asset_prefix}' detected - {face_control_set_name} is optional (skipping)")
                
                optional_sets = []  # No optional sets anymore
                missing_sets = []
                properly_parented_sets = []
                
                # Check required sets first
                for set_name in required_sets:
                    try:
                        current_set = cmds.ls(set_name, type='objectSet')
                        
                        if not current_set:
                            # Set not found - this is an error for required sets
                            missing_sets.append(set_name)
                        else:
                            # Set exists, check if it's parented to main set
                            try:
                                # Get all members of the main set
                                sets_members = cmds.sets(main_set_name, query=True) or []
                                
                                # Check if current set is in the members list
                                is_member = set_name in sets_members
                                
                                if not is_member:
                                    # Set is not parented to main set - this is an error
                                    issues.append({
                                        'object': set_name,
                                        'message': f"'{set_name}' is not parented to '{main_set_name}' set",
                                        'fixed': False
                                    })
                                else:
                                    properly_parented_sets.append(set_name)
                            except Exception as e:
                                # If there's an error checking membership, assume it's not parented
                                issues.append({
                                    'object': set_name,
                                    'message': f"'{set_name}' is not properly parented to '{main_set_name}' set: {str(e)}",
                                    'fixed': False
                                })
                    except Exception as e:
                        missing_sets.append(set_name)
                
                # All sets are now required, so they will be checked in the required sets loop above
                
                # Report missing required sets only (excluding intentionally skipped ones)
                for missing_set in missing_sets:
                    if missing_set not in _intentionally_skipped_sets:
                        # GeometrySet is critical - throw error
                        if missing_set == geometry_set_name:
                            issues.append({
                                'object': "Scene",
                                'message': f"ERROR: Missing '{missing_set}' - REQUIRED for character set validation",
                                'fixed': False
                            })
                        else:
                            issues.append({
                                'object': "Scene",
                                'message': f"Missing '{missing_set}' - required for character set validation",
                                'fixed': False
                            })
                    else:
                        # This set was intentionally skipped, mark as fixed
                        issues.append({
                            'object': "Scene",
                            'message': f"'{missing_set}' was intentionally skipped by user",
                            'fixed': True
                        })
                
                # ───── Integrated Control Values check (AnimSet + optional FaceControlSet) ─────
                try:
                    sets_members_for_ctrl = cmds.sets(main_set_name, query=True) or []
                except Exception:
                    sets_members_for_ctrl = []
                include_face = face_control_set_name in sets_members_for_ctrl

                if anim_set_name in sets_members_for_ctrl:
                    controls = []
                    try:
                        controls.extend(cmds.sets(anim_set_name, q=True) or [])
                    except Exception:
                        controls = controls
                    if include_face:
                        try:
                            controls.extend(cmds.sets(face_control_set_name, q=True) or [])
                        except Exception:
                            controls = controls
                    
                    def _attr_exists_and_unlocked(attribute_name):
                        if not cmds.objExists(attribute_name):
                            return False
                        try:
                            return not cmds.getAttr(attribute_name, lock=True)
                        except Exception:
                            return True
                    
                    for ctrl in controls:
                        if not cmds.objExists(ctrl):
                            issues.append({
                                'object': ctrl,
                                'message': f"{ctrl} (missing in scene)",
                                'fixed': False
                            })
                            continue
                        bad_attrs = []
                        # Translate
                        for axis in ["X", "Y", "Z"]:
                            attr = f"{ctrl}.translate{axis}"
                            if _attr_exists_and_unlocked(attr):
                                try:
                                    if cmds.getAttr(attr) != 0:
                                        bad_attrs.append(attr)
                                except Exception:
                                    pass
                        # Rotate
                        for axis in ["X", "Y", "Z"]:
                            attr = f"{ctrl}.rotate{axis}"
                            if _attr_exists_and_unlocked(attr):
                                try:
                                    if cmds.getAttr(attr) != 0:
                                        bad_attrs.append(attr)
                                except Exception:
                                    pass
                        # Scale
                        for axis in ["X", "Y", "Z"]:
                            attr = f"{ctrl}.scale{axis}"
                            if _attr_exists_and_unlocked(attr):
                                try:
                                    if cmds.getAttr(attr) != 1:
                                        bad_attrs.append(attr)
                                except Exception:
                                    pass
                        if bad_attrs:
                            issues.append({
                                'object': ctrl,
                                'message': f"Offending attrs: {', '.join(bad_attrs)}",
                                'fixed': False
                            })
                else:
                    # If AnimSet itself is not under main set, control values cannot be validated here
                    pass
                
                # If all required sets exist and are properly parented (or were intentionally skipped), report success
                total_valid_sets = len(properly_parented_sets) + len(_intentionally_skipped_sets)
                if total_valid_sets >= len(required_sets):
                    # Only show success if there are no unfixed issues
                    unfixed_issues = [issue for issue in issues if not issue['fixed']]
                    if len(unfixed_issues) == 0:
                        # Clear all detailed issues and just show simple success message
                        issues = []
                        issues.append({
                            'object': "Scene",
                            'message': "All validations passed",
                            'fixed': True
                        })
                        # Clear the intentionally skipped list since we're showing success
                        _intentionally_skipped_sets.clear()
                    # If there are unfixed issues, don't show success message
        
        elif mode == "fix":
            # Use the shared function to create/rename all character sets
            asset_prefix = get_asset_prefix()
            face_control_set_name = f"{character_name}FaceControlSet" if character_name else "FaceControlSet"
            
            # Only include FaceControlSet for character assets
            include_face_control = (asset_prefix == "char")
            if include_face_control:
                print(f"Fix mode - Asset prefix '{asset_prefix}' detected - {face_control_set_name} is required")
            else:
                print(f"Fix mode - Asset prefix '{asset_prefix}' detected - {face_control_set_name} is optional (skipping)")
            
            # Callback function to ask user about FaceControlSet creation
            def ask_create_face_control():
                """Callback to ask user if they want to create FaceControlSet"""
                result = cmds.confirmDialog(
                    title="FaceControlSet Missing",
                    message="FaceControlSet is missing. Would you like me to create it?",
                    button=["Create FaceControlSet", "Skip for now"],
                    defaultButton="Create FaceControlSet",
                    cancelButton="Skip for now",
                    dismissString="Skip for now"
                )
                if result == "Create FaceControlSet":
                    return True
                else:
                    # User chose to skip - track it
                    _intentionally_skipped_sets.append(face_control_set_name)
                    return False
            
            # Call the shared function to create all sets
            result = create_character_sets(
                include_face_control=include_face_control,
                create_face_control_callback=ask_create_face_control if include_face_control else None
            )
            
            # Merge issues from the shared function
            issues.extend(result['issues'])
            
            # Track intentionally skipped FaceControlSet
            if result.get('face_control_skipped', False):
                # Already handled in the callback, but ensure it's tracked
                pass
            
            # Get the list of required sets for parenting check
            required_sets = [anim_set_name, deform_set_name, geometry_set_name]
            if include_face_control and face_control_set_name not in _intentionally_skipped_sets:
                required_sets.append(face_control_set_name)
            
            # Check if all existing sets are parented to main set and fix if needed
            all_sets_to_check = required_sets
            
            for set_name in all_sets_to_check:
                try:
                    current_set = cmds.ls(set_name, type='objectSet')
                    if current_set:  # Only check sets that actually exist
                        # Get all members of the main set
                        sets_members = cmds.sets(main_set_name, query=True) or []
                        
                        # Check if current set is in the members list
                        is_member = set_name in sets_members
                        
                        if not is_member:
                            # Parent current set to main set
                            try:
                                cmds.sets(set_name, add=main_set_name)
                                issues.append({
                                    'object': set_name,
                                    'message': f"Parented '{set_name}' to '{main_set_name}' set",
                                    'fixed': True
                                })
                            except Exception as e:
                                issues.append({
                                    'object': set_name,
                                    'message': f"Failed to parent '{set_name}' to '{main_set_name}': {str(e)}",
                                    'fixed': False
                                })
                except Exception as e:
                    # If there's an error checking membership, try to add it anyway
                    try:
                        cmds.sets(set_name, add=main_set_name)
                        issues.append({
                            'object': set_name,
                            'message': f"Parented '{set_name}' to '{main_set_name}' set",
                            'fixed': True
                        })
                    except Exception as add_error:
                        issues.append({
                            'object': set_name,
                            'message': f"Failed to parent '{set_name}' to '{main_set_name}': {str(add_error)}",
                            'fixed': False
                        })
            
            # If all fixes were successful, report final success
            all_fixed = all(issue['fixed'] for issue in issues) if issues else True

            # ───── Integrated Control Values fix (AnimSet + optional FaceControlSet) ─────
            try:
                sets_members_for_ctrl = cmds.sets(main_set_name, query=True) or []
            except Exception:
                sets_members_for_ctrl = []
            include_face = face_control_set_name in sets_members_for_ctrl
            if anim_set_name in sets_members_for_ctrl:
                controls = []
                try:
                    controls.extend(cmds.sets(anim_set_name, q=True) or [])
                except Exception:
                    controls = controls
                if include_face:
                    try:
                        controls.extend(cmds.sets(face_control_set_name, q=True) or [])
                    except Exception:
                        controls = controls
                
                def _attr_exists_and_unlocked(attribute_name):
                    if not cmds.objExists(attribute_name):
                        return False
                    try:
                        return not cmds.getAttr(attribute_name, lock=True)
                    except Exception:
                        return True
                
                for ctrl in controls:
                    bad_attrs = []
                    for axis in ["X", "Y", "Z"]:
                        t_attr = f"{ctrl}.translate{axis}"
                        r_attr = f"{ctrl}.rotate{axis}"
                        s_attr = f"{ctrl}.scale{axis}"
                        if _attr_exists_and_unlocked(t_attr):
                            try:
                                if cmds.getAttr(t_attr) != 0:
                                    bad_attrs.append(t_attr)
                                    cmds.setAttr(t_attr, 0)
                            except Exception:
                                pass
                        if _attr_exists_and_unlocked(r_attr):
                            try:
                                if cmds.getAttr(r_attr) != 0:
                                    bad_attrs.append(r_attr)
                                    cmds.setAttr(r_attr, 0)
                            except Exception:
                                pass
                        if _attr_exists_and_unlocked(s_attr):
                            try:
                                if cmds.getAttr(s_attr) != 1:
                                    bad_attrs.append(s_attr)
                                    cmds.setAttr(s_attr, 1)
                            except Exception:
                                pass
                    if bad_attrs:
                        issues.append({
                            'object': ctrl,
                            'message': f"Reset: {', '.join(bad_attrs)}",
                            'fixed': True
                        })
            
            # Recompute all_fixed after resets
            all_fixed = all(issue['fixed'] for issue in issues) if issues else True

            if all_fixed:
                # Clear all detailed issues and just show simple success message
                issues = []
                issues.append({
                    'object': "Scene",
                    'message': "All validations passed",
                    'fixed': True
                })
                # Clear the intentionally skipped list since we're showing success
                _intentionally_skipped_sets.clear()
    
    except Exception as e:
        issues.append({
            'object': "Scene",
            'message': f"Error during character set validation: {str(e)}",
            'fixed': False
        })
    
    # Return the correct format expected by the validation system
    return {"status": "success", "issues": issues, "total_checked": 1, "total_issues": len(issues)}
