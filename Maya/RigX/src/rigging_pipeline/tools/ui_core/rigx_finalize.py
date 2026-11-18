#!/usr/bin/env python3
"""
rigX Finalize Tool – logic and launcher.

UI lives in rigging_pipeline.tools.ui.rigx_finalize_main_ui (RigXFinalizeUI, AssetRenameDialog).
This module provides launch_finalize(), finalize/rename logic, and helpers.
"""

import maya.cmds as cmds
import os
import re
import sys
import json
from pathlib import Path

from rigging_pipeline.utils.utils_job import get_character_name
from rigging_pipeline.utils.rig_utils.utils_sets import get_sets_containing_object

WINDOW_NAME = "rigX_finalize_window"


# ----- Published model path resolution (for Rig & Model Audit) -----


def get_production_path():
    """
    Return the Production root path (e.g. Q:\\METAL\\projects\\OSS\\Production).

    Uses PRODUCTION_PATH from environment first. If not set or invalid, derives
    from JOB_PATH by finding the "Production" segment and taking the path up to
    and including it (works for both asset and shot-level job paths).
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

    Path format: {PRODUCTION_PATH}/Assets/{asset_name}/publish/model/AvA
    """
    production_path = get_production_path()
    if not production_path or not (asset_name or "").strip():
        return None
    return production_path / "Assets" / asset_name.strip() / "publish" / "model" / "AvA"


def get_latest_model_version_folder(asset_name):
    """
    Find the latest version folder (v001, v002, ...) under the asset's model AvA publish.

    Returns:
        tuple: (latest_version_string, version_folder_path) e.g. ("v003", Path(...)),
               or (None, None) if not found.
    """
    root = get_asset_model_publish_root(asset_name)
    if not root or not root.exists():
        return None, None
    version_folders = []
    for item in os.listdir(root):
        item_path = root / item
        if item_path.is_dir() and re.match(r"v\d{3}", item):
            version_folders.append(item)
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


def get_latest_published_model_metadata_json_path(asset_name):
    """
    Return the path to the latest published model metadata.json for rig model audit.

    Returns:
        tuple: (version_string, metadata_json_path) e.g. ("v003", Path(...)),
               or (None, None) if not found. metadata_json_path points to metadata.json.
    """
    version_str, version_folder = get_latest_model_version_folder(asset_name)
    if not version_folder:
        return None, None
    metadata_json = version_folder / "metadata.json"
    if not metadata_json.is_file():
        return version_str, None
    return version_str, metadata_json


def launch_finalize():
    """Launch the rigX finalize tool (UI is in ui.rigx_finalize_main_ui)."""
    try:
        if cmds.window(WINDOW_NAME, exists=True):
            cmds.deleteUI(WINDOW_NAME)

        from rigging_pipeline.tools.ui.rigx_finalize_ui import RigXFinalizeUI
        ui = RigXFinalizeUI()
        ui.show()
        ui.raise_()
        ui.activateWindow()
    except Exception as e:
        cmds.warning(f"Error launching finalize window: {str(e)}")
        import traceback
        traceback.print_exc()


def _apply_case_pattern(text, pattern_text):
    """Apply the case pattern from pattern_text to text.
    
    This function is kept for backward compatibility but now returns text as-is
    to respect the user's explicit case choice in the replacement text.
    
    Examples (new behavior - user's replacement case is respected):
        _apply_case_pattern("NEWNAME", "oldname") -> "NEWNAME" (user typed uppercase)
        _apply_case_pattern("newname", "OLDNAME") -> "newname" (user typed lowercase)
        _apply_case_pattern("NewName", "oldname") -> "NewName" (user typed title case)
    """
    # Return text as-is to respect user's explicit case choice
    return text


def _preserve_case_replace(original_text, search_text, replace_text):
    """Replace search_text with replace_text in original_text, preserving case pattern."""
    import re
    
    # Find all occurrences of search_text (case-insensitive)
    pattern = re.compile(re.escape(search_text), re.IGNORECASE)
    matches = list(pattern.finditer(original_text))
    
    if not matches:
        return original_text
    
    # Build new string by replacing each match
    result = []
    last_end = 0
    
    for match in matches:
        # Add text before match
        result.append(original_text[last_end:match.start()])
        
        # Get the matched text (with original case)
        matched_text = match.group()
        
        # Apply case pattern from matched text to replace_text
        case_preserved_replace = _apply_case_pattern(replace_text, matched_text)
        
        # Add the case-preserved replacement
        result.append(case_preserved_replace)
        
        last_end = match.end()
    
    # Add remaining text
    result.append(original_text[last_end:])
    
    return ''.join(result)


def _rename_all_in_scene(search_text, replace_text):
    """Rename all nodes, groups, sets, and attributes in the scene."""
    try:
        cmds.undoInfo(openChunk=True, chunkName="Asset Rename")
        
        renamed_count = 0
        failed_count = 0
        
        # Excluded default Maya nodes
        excluded_short_names = {"persp", "top", "front", "side", "defaultLightSet", "defaultObjectSet"}
        
        # Get all nodes in scene (DAG and non-DAG)
        all_nodes = cmds.ls(long=True) or []
        
        # Filter nodes that contain the search text (case-insensitive)
        nodes_to_rename = []
        search_lower = search_text.lower()
        for node in all_nodes:
            try:
                short_name = node.split('|')[-1]
                if short_name not in excluded_short_names and search_lower in short_name.lower():
                    nodes_to_rename.append(node)
            except Exception:
                continue
        
        # Sort by hierarchy depth (rename deepest nodes first to avoid path issues)
        nodes_to_rename.sort(key=lambda x: x.count('|'), reverse=True)
        
        # Rename nodes
        for node in nodes_to_rename:
            try:
                # Get current short name
                short_name = node.split('|')[-1]
                
                # Use case-preserving replace
                new_name = _preserve_case_replace(short_name, search_text, replace_text)
                
                if new_name != short_name and new_name not in excluded_short_names:
                    # Check if node still exists (might have been renamed as part of hierarchy)
                    if not cmds.objExists(node):
                        # Node was already renamed as part of parent hierarchy
                        continue
                    
                    # Check if new name already exists (avoid conflicts)
                    if cmds.objExists(new_name):
                        # Check if it's the same node (already renamed)
                        existing_node = cmds.ls(new_name, long=True)
                        if existing_node and existing_node[0] == node:
                            continue
                        print(f"Warning: '{new_name}' already exists, skipping rename of '{short_name}'")
                        failed_count += 1
                        continue
                    
                    # Perform rename
                    try:
                        cmds.rename(node, new_name)
                        renamed_count += 1
                    except Exception as rename_error:
                        # Try with short name if long name fails
                        try:
                            cmds.rename(short_name, new_name)
                            renamed_count += 1
                        except Exception:
                            print(f"Warning: Could not rename {short_name} to {new_name}: {rename_error}")
                            failed_count += 1
            except Exception as e:
                print(f"Warning: Error processing {node}: {e}")
                failed_count += 1
        
        # Print summary
        if renamed_count > 0:
            print(f"✅ Renamed {renamed_count} object(s) from '{search_text}' to '{replace_text}'")
        if failed_count > 0:
            print(f"⚠️ Failed to rename {failed_count} object(s)")
        
    except Exception as e:
        cmds.warning(f"Error during asset rename: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        cmds.undoInfo(closeChunk=True)


def _get_asset_name():
    """Get asset name from selection or scene."""
    # 1) Try from selection
    try:
        sel = cmds.ls(selection=True, type="transform") or []
        if sel:
            node = sel[0]
            parent = cmds.listRelatives(node, parent=True)
            while parent:
                node = parent[0]
                parent = cmds.listRelatives(node, parent=True)
            short = cmds.ls(node, shortNames=True)[0]
            if short not in ("persp", "top", "front", "side"):
                return short
    except Exception:
        pass
    
    # 2) Try from character name (JOB_PATH or top group)
    try:
        character_name = get_character_name()
        if character_name:
            return character_name
    except Exception:
        pass
    
    # 3) Try from scene assemblies
    try:
        assemblies = [a for a in (cmds.ls(assemblies=True) or []) if cmds.nodeType(a) == "transform"]
        assemblies = [a for a in assemblies if cmds.ls(a, shortNames=True)[0] not in ("persp", "top", "front", "side")]
        if len(assemblies) == 1:
            return cmds.ls(assemblies[0], shortNames=True)[0]
        if len(assemblies) > 1:
            # Prefer an assembly that actually contains meshes (likely the model)
            for a in assemblies:
                if cmds.listRelatives(a, allDescendents=True, type="mesh"):
                    return cmds.ls(a, shortNames=True)[0]
    except Exception:
        pass
    
    # 4) Try from scene filename
    try:
        scene_name = cmds.file(query=True, sceneName=True, shortName=True)
        if scene_name and scene_name != "untitled":
            clean_name = os.path.splitext(scene_name)[0]
            clean_name = clean_name.replace(" ", "_").replace("-", "_")
            if clean_name:
                return clean_name
    except Exception:
        pass
    
    return None


def _run_finalize(asset_name):
    """Run the finalize process."""
    try:
        # Group entire operation in a single undo step
        cmds.undoInfo(openChunk=True, chunkName="Finalize Rig")
        
        # Try to use the publish finalize module
        try:
            from rigging_pipeline.utils.rigx_publishFinalize import rigx_publish
            rigx_publish(asset_name)
            print(f"✅ Rig '{asset_name}' finalized successfully using publish module!")
        except ImportError:
            # Fallback to basic finalize
            _basic_finalize(asset_name)
        except Exception as e:
            cmds.warning(f"Publish finalize failed: {str(e)}. Running basic finalize...")
            _basic_finalize(asset_name)
        
        # Print success message
        print(f"✅ Rig '{asset_name}' finalized successfully!")
        
    except Exception as e:
        cmds.warning(f"Error finalizing rig: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        # Close the undo chunk regardless of success or failure
        cmds.undoInfo(closeChunk=True)


def _basic_finalize(asset_name):
    """Basic finalize operations when publish module is not available."""
    try:
        # Hide joints
        joints = cmds.ls(type="joint")
        for joint in joints:
            try:
                cmds.setAttr(f"{joint}.visibility", 0)
            except Exception:
                pass
        
        # Ensure sets are properly organized
        from rigging_pipeline.utils.utils_job import get_character_name
        character_name = get_character_name()
        
        if character_name:
            main_set_name = f"{character_name}Set"
            anim_set_name = f"{character_name}AnimSet"
            deform_set_name = f"{character_name}DeformSet"
            geometry_set_name = f"{character_name}GeometrySet"
        else:
            main_set_name = "Sets"
            anim_set_name = "AnimSet"
            deform_set_name = "DeformSet"
            geometry_set_name = "GeometrySet"
        
        # Use shared function to create character sets structure
        from rigging_pipeline.tools.ui_backend.rigx_validator.CharacterSet import create_character_sets
        
        # Create all character sets (main set, AnimSet, DeformSet, GeometrySet)
        result = create_character_sets(include_face_control=False)
        
        # Verify sets exist (create_character_sets handles creation and parenting)
        main_set_exists = cmds.objExists(main_set_name)
        if not main_set_exists:
            from rigging_pipeline.utils.rig_utils.utils_sets import create_set_with_objects
            create_set_with_objects(main_set_name, objects=[])
        
        # Ensure child sets are parented to main set
        for set_name in [anim_set_name, deform_set_name, geometry_set_name]:
            if cmds.objExists(set_name) and cmds.objExists(main_set_name):
                try:
                    sets_members = cmds.sets(main_set_name, query=True) or []
                    if set_name not in sets_members:
                        cmds.sets(set_name, include=main_set_name)
                except Exception:
                    pass
        
        print(f"✅ Basic finalize completed for {asset_name}")
        
    except Exception as e:
        cmds.warning(f"Basic finalize failed: {str(e)}")


def _setup_asset_finalize_attributes():
    """
    Setup asset finalize attributes on root_CTRL:
    - Model Vis (lowRes:hiRes) - controls proxy and hiRes visibility
    - Display Mode (Normal:Template:Reference) - controls geo displayType
    - Facial Vis (off:on) - controls FaceGroup visibility (if exists)
    """
    # Find root_CTRL
    root_ctrl = "root_CTRL"
    if not cmds.objExists(root_ctrl):
        cmds.warning(f"'{root_ctrl}' not found in scene. Cannot setup asset finalize attributes.")
        return
    
    cmds.undoInfo(openChunk=True, chunkName="Asset Finalize")
    
    try:
        # Find required groups
        proxy_group = "proxy"
        hi_res_group = "hiRes"
        geo_group = "geo"
        face_group = "FaceGroup"
        
        # Check if groups exist
        if not cmds.objExists(proxy_group):
            cmds.warning(f"'{proxy_group}' group not found. Model Vis will not work correctly.")
        if not cmds.objExists(hi_res_group):
            cmds.warning(f"'{hi_res_group}' group not found. Model Vis will not work correctly.")
        if not cmds.objExists(geo_group):
            cmds.warning(f"'{geo_group}' group not found. Display Mode will not work correctly.")
        
        face_group_exists = cmds.objExists(face_group)
        
        # 1. Create "Model Vis" enum attribute (lowRes:hiRes)
        model_vis_attr = "Model Vis"
        model_vis_long = "modelVis"
        model_vis_attr_full = f"{root_ctrl}.{model_vis_long}"
        if not cmds.attributeQuery(model_vis_long, node=root_ctrl, exists=True):
            cmds.addAttr(root_ctrl, longName=model_vis_long, attributeType="enum",
                        enumName="lowRes:hiRes", keyable=False)
            # Make it appear in channel box
            cmds.setAttr(model_vis_attr_full, channelBox=True)
            print(f"Added '{model_vis_attr}' enum to {root_ctrl}")
        else:
            # Ensure it appears in channel box even if it already exists
            try:
                cmds.setAttr(model_vis_attr_full, channelBox=True)
            except Exception:
                pass
            print(f"'{model_vis_attr}' attribute already exists on {root_ctrl}")
        
        # Connect Model Vis to proxy and hiRes visibility using condition nodes
        if cmds.objExists(proxy_group) and cmds.objExists(hi_res_group):
            # Create condition nodes for visibility
            cond_low_name = f"{root_ctrl}_modelVisLowCond"
            cond_hi_name = f"{root_ctrl}_modelVisHiCond"
            
            if not cmds.objExists(cond_low_name):
                cond_low = cmds.createNode("condition", name=cond_low_name)
            else:
                cond_low = cond_low_name
            
            if not cmds.objExists(cond_hi_name):
                cond_hi = cmds.createNode("condition", name=cond_hi_name)
            else:
                cond_hi = cond_hi_name
            
            # Configure condition nodes
            cmds.setAttr(f"{cond_low}.secondTerm", 0)  # lowRes = 0
            cmds.setAttr(f"{cond_hi}.secondTerm", 1)   # hiRes = 1
            cmds.setAttr(f"{cond_low}.colorIfTrueR", 1)   # visible when 0
            cmds.setAttr(f"{cond_low}.colorIfFalseR", 0)  # hidden when not 0
            cmds.setAttr(f"{cond_hi}.colorIfTrueR", 1)    # visible when 1
            cmds.setAttr(f"{cond_hi}.colorIfFalseR", 0)   # hidden when not 1
            
            # Set default to lowRes (0) before connecting
            try:
                cmds.setAttr(model_vis_attr_full, 0)
            except Exception:
                pass  # Might be connected already, that's okay
            
            # Connect root_CTRL.modelVis to condition nodes
            if not cmds.isConnected(model_vis_attr_full, f"{cond_low}.firstTerm"):
                cmds.connectAttr(model_vis_attr_full, f"{cond_low}.firstTerm", force=True)
            if not cmds.isConnected(model_vis_attr_full, f"{cond_hi}.firstTerm"):
                cmds.connectAttr(model_vis_attr_full, f"{cond_hi}.firstTerm", force=True)
            
            # Connect condition nodes to visibility
            if not cmds.isConnected(f"{cond_low}.outColorR", f"{proxy_group}.visibility"):
                cmds.connectAttr(f"{cond_low}.outColorR", f"{proxy_group}.visibility", force=True)
            if not cmds.isConnected(f"{cond_hi}.outColorR", f"{hi_res_group}.visibility"):
                cmds.connectAttr(f"{cond_hi}.outColorR", f"{hi_res_group}.visibility", force=True)
            print(f"Connected '{model_vis_attr}' to {proxy_group} and {hi_res_group} visibility")
        
        # 2. Create "Display Mode" enum attribute (Normal:Template:Reference)
        display_mode_attr = "Display Mode"
        display_mode_long = "displayMode"
        display_mode_attr_full = f"{root_ctrl}.{display_mode_long}"
        if not cmds.attributeQuery(display_mode_long, node=root_ctrl, exists=True):
            cmds.addAttr(root_ctrl, longName=display_mode_long, attributeType="enum",
                        enumName="Normal:Template:Reference", keyable=False)
            # Make it appear in channel box
            cmds.setAttr(display_mode_attr_full, channelBox=True)
            print(f"Added '{display_mode_attr}' enum to {root_ctrl}")
        else:
            # Ensure it appears in channel box even if it already exists
            try:
                cmds.setAttr(display_mode_attr_full, channelBox=True)
            except Exception:
                pass
            print(f"'{display_mode_attr}' attribute already exists on {root_ctrl}")
        
        # Connect Display Mode to geo displayType
        if cmds.objExists(geo_group):
            # Set default to Reference (2) before connecting
            try:
                cmds.setAttr(display_mode_attr_full, 2)
            except Exception:
                pass  # Might be connected already, that's okay
            
            # Enable display overrides on geo group
            try:
                cmds.setAttr(f"{geo_group}.overrideEnabled", 1)
            except Exception:
                pass
            
            # Connect directly to displayType (enum: 0=Normal, 1=Template, 2=Reference)
            if not cmds.isConnected(display_mode_attr_full, f"{geo_group}.overrideDisplayType"):
                cmds.connectAttr(display_mode_attr_full, f"{geo_group}.overrideDisplayType", force=True)
            print(f"Connected '{display_mode_attr}' to {geo_group} displayType")
        
        # 3. Create "Facial Vis" enum attribute (off:on) if FaceGroup exists
        if face_group_exists:
            facial_vis_attr = "Facial Vis"
            facial_vis_long = "facialVis"
            facial_vis_attr_full = f"{root_ctrl}.{facial_vis_long}"
            if not cmds.attributeQuery(facial_vis_long, node=root_ctrl, exists=True):
                cmds.addAttr(root_ctrl, longName=facial_vis_long, attributeType="enum",
                            enumName="off:on", keyable=False)
                # Make it appear in channel box
                cmds.setAttr(facial_vis_attr_full, channelBox=True)
                print(f"Added '{facial_vis_attr}' enum to {root_ctrl}")
            else:
                # Ensure it appears in channel box even if it already exists
                try:
                    cmds.setAttr(facial_vis_attr_full, channelBox=True)
                except Exception:
                    pass
                print(f"'{facial_vis_attr}' attribute already exists on {root_ctrl}")
            
            # Connect Facial Vis to FaceGroup visibility using condition node
            cond_facial_name = f"{root_ctrl}_facialVisCond"
            if not cmds.objExists(cond_facial_name):
                cond_facial = cmds.createNode("condition", name=cond_facial_name)
            else:
                cond_facial = cond_facial_name
            
            # Configure condition node (0=off/hidden, 1=on/visible)
            cmds.setAttr(f"{cond_facial}.secondTerm", 1)  # on = 1
            cmds.setAttr(f"{cond_facial}.colorIfTrueR", 1)   # visible when 1
            cmds.setAttr(f"{cond_facial}.colorIfFalseR", 0)  # hidden when 0
            
            # Set default to Off (0) before connecting
            try:
                cmds.setAttr(facial_vis_attr_full, 0)
            except Exception:
                pass  # Might be connected already, that's okay
            
            # Connect root_CTRL.facialVis to condition node
            if not cmds.isConnected(facial_vis_attr_full, f"{cond_facial}.firstTerm"):
                cmds.connectAttr(facial_vis_attr_full, f"{cond_facial}.firstTerm", force=True)
            
            # Connect condition node to FaceGroup visibility
            if not cmds.isConnected(f"{cond_facial}.outColorR", f"{face_group}.visibility"):
                cmds.connectAttr(f"{cond_facial}.outColorR", f"{face_group}.visibility", force=True)
            print(f"Connected '{facial_vis_attr}' to {face_group} visibility")
        
        print("✅ Asset finalize attributes setup complete!")
        
    except Exception as e:
        cmds.warning(f"Error setting up asset finalize attributes: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        cmds.undoInfo(closeChunk=True)


def _resolve_parent_targets(primary, fallback):
    """Resolve parent targets: use primary list, substitute with fallback if not found."""
    result = []
    for p, f in zip(primary, fallback):
        if cmds.objExists(p):
            result.append(p)
        elif cmds.objExists(f):
            result.append(f)
        else:
            result.append(p)  # keep primary name; setup_dynamic_parent will validate
    return result


def _ensure_control_has_parent_group(control, offset_name):
    """
    If control has no parent, create offset group and parent control under it.
    Preserves control's world position. Returns True if setup is valid for dynamic parent.
    """
    if cmds.listRelatives(control, parent=True):
        return True
    if cmds.objExists(offset_name):
        cmds.warning(f"'{offset_name}' exists but is not parent of '{control}'. Fix hierarchy manually.")
        return False
    world_mat = cmds.xform(control, query=True, matrix=True, worldSpace=True)
    grp = cmds.group(empty=True, name=offset_name)
    cmds.parent(control, grp)
    cmds.xform(grp, matrix=world_mat, worldSpace=True)
    cmds.setAttr(f"{control}.translate", 0, 0, 0)
    cmds.setAttr(f"{control}.rotate", 0, 0, 0)
    cmds.setAttr(f"{control}.scale", 1, 1, 1)
    return True


def _hide_and_zero_follow_attributes(control):
    """Hide and set to 0 any followMain, followRoot, followChest attributes if they exist."""
    follow_attrs = ["followMain", "followRoot", "followChest"]
    for attr in follow_attrs:
        attr_full = f"{control}.{attr}"
        if cmds.objExists(attr_full):
            try:
                cmds.setAttr(attr_full, 0)
                cmds.setAttr(attr_full, keyable=False, channelBox=False)
                cmds.setAttr(attr_full, lock=False)
            except Exception:
                pass


def _cleanup_existing_dynamic_parent(control, enum_labels):
    """Remove existing parentConstraint and condition nodes for re-run safety."""
    parents = cmds.listRelatives(control, parent=True, fullPath=False)
    if not parents:
        return
    parent = parents[0]
    cnx = cmds.listConnections(parent, type="parentConstraint", source=True, destination=False) or []
    for node in cnx:
        cmds.delete(node)
        break
    for label in enum_labels:
        cond_name = f"{control}_Par_{label}"
        if cmds.objExists(cond_name):
            cmds.delete(cond_name)


def bipedIkFollow():
    """
    Setup biped IK dynamic parent for both _R and _L arms.

    Creates on IKArm_R and IKArm_L:
    - parentTo enum (Chest, Root, World) – switch which parent the IK arm follows

    Hierarchy: IKExtraArm_R/L (constrained to parents) > IKArm_R/L (control with enum)
    If IKArm_R/L has no parent, creates IKExtraArm_R/L and parents under it.

    Parents: FKChest_M, RootX_M, root_CTRL (or main_CTRL, root_CTRL, global_CTRL fallback)
    """
    try:
        cmds.undoInfo(openChunk=True, chunkName="Biped IK Follow")

        # Parent targets: (primary from image, fallback from pipeline)
        primary_parents = ["FKChest_M", "RootX_M", "root_CTRL"]
        fallback_parents = ["main_CTRL", "root_CTRL", "global_CTRL"]
        enum_names = ["Chest", "Root", "Main"]

        parents = _resolve_parent_targets(primary_parents, fallback_parents)

        # Validate all parent targets exist
        missing = [p for p in parents if not cmds.objExists(p)]
        if missing:
            cmds.warning(f"Biped IK Follow: Missing parent targets: {missing}. Skipping.")
            return

        from rigging_pipeline.tools.ui_backend.rigx_dynamicParent import setup_dynamic_parent

        sides = ["_R", "_L"]
        for side in sides:
            ctrl = f"IKArm{side}"
            offset = f"IKExtraArm{side}"
            if not cmds.objExists(ctrl):
                print(f"ℹ️ Control '{ctrl}' not found, skipping {side} side")
                continue

            if not _ensure_control_has_parent_group(ctrl, offset):
                continue

            _cleanup_existing_dynamic_parent(ctrl, enum_names)
            setup_dynamic_parent(ctrl, parents, enum_names=enum_names)
            # Set default to "Main" (index 2: Chest=0, Root=1, Main=2)
            if cmds.attributeQuery("parentTo", node=ctrl, exists=True):
                try:
                    cmds.setAttr(f"{ctrl}.parentTo", 2)  # Main is index 2
                except Exception:
                    pass
            _hide_and_zero_follow_attributes(ctrl)
            if cmds.attributeQuery("parentTo", node=ctrl, exists=True):
                print(f"✅ Dynamic parent set for {ctrl} – parentTo enum (Chest/Root/Main) added, default: Main")
            else:
                cmds.warning(f"parentTo enum was not created on {ctrl}. Check Script Editor for errors.")

        print("✅ bipedIkFollow completed.")
    except Exception as e:
        cmds.warning(f"Error in bipedIkFollow: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        cmds.undoInfo(closeChunk=True)


def bipedIkFollowLegs():
    """
    Setup biped IK dynamic parent for both _R and _L legs.

    Creates on IKLeg_R and IKLeg_L:
    - parentTo enum (Root, Main) – switch which parent the IK leg follows

    Hierarchy: IKExtraLeg_R/L (constrained to parents) > IKLeg_R/L (control with enum)
    If IKLeg_R/L has no parent, creates IKExtraLeg_R/L and parents under it.

    Parents: RootX_M, root_CTRL (or root_CTRL, global_CTRL fallback)
    """
    try:
        cmds.undoInfo(openChunk=True, chunkName="Biped IK Follow Legs")

        # Parent targets: Root and Main only
        primary_parents = ["RootX_M", "root_CTRL"]
        fallback_parents = ["root_CTRL", "global_CTRL"]
        enum_names = ["Root", "Main"]

        parents = _resolve_parent_targets(primary_parents, fallback_parents)

        # Validate all parent targets exist
        missing = [p for p in parents if not cmds.objExists(p)]
        if missing:
            cmds.warning(f"Biped IK Follow Legs: Missing parent targets: {missing}. Skipping.")
            return

        from rigging_pipeline.tools.ui_backend.rigx_dynamicParent import setup_dynamic_parent

        sides = ["_R", "_L"]
        for side in sides:
            ctrl = f"IKLeg{side}"
            offset = f"IKExtraLeg{side}"
            if not cmds.objExists(ctrl):
                print(f"ℹ️ Control '{ctrl}' not found, skipping {side} side")
                continue

            if not _ensure_control_has_parent_group(ctrl, offset):
                continue

            _cleanup_existing_dynamic_parent(ctrl, enum_names)
            setup_dynamic_parent(ctrl, parents, enum_names=enum_names)
            # Set default to "Main" (index 1: Root=0, Main=1)
            if cmds.attributeQuery("parentTo", node=ctrl, exists=True):
                try:
                    cmds.setAttr(f"{ctrl}.parentTo", 1)  # Main is index 1
                except Exception:
                    pass
            _hide_and_zero_follow_attributes(ctrl)
            if cmds.attributeQuery("parentTo", node=ctrl, exists=True):
                print(f"✅ Dynamic parent set for {ctrl} – parentTo enum (Root/Main) added, default: Main")
            else:
                cmds.warning(f"parentTo enum was not created on {ctrl}. Check Script Editor for errors.")

        print("✅ bipedIkFollowLegs completed.")
    except Exception as e:
        cmds.warning(f"Error in bipedIkFollowLegs: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        cmds.undoInfo(closeChunk=True)


IMPORT_NAMESPACE = "controlShapesSrc"


def _strip_namespace(name):
    """Return short name (strip leading namespace)."""
    if ":" in name:
        return name.split(":")[-1]
    return name


def _base_name_for_match(short_name):
    """Return match key: strip _EXTRACTED suffix if present, else return name as-is."""
    suffix = "_EXTRACTED"
    if short_name.upper().endswith(suffix.upper()):
        return short_name[:-len(suffix)]
    return short_name


def _copy_curve_shape(source_transform, target_transform):
    """
    Copy the first nurbsCurve shape from source_transform to target_transform.
    Replaces target's existing curve shape(s). Preserves and reconnects input
    connections (e.g. visibility).
    """
    src_shapes = cmds.listRelatives(source_transform, shapes=True, noIntermediate=True, type="nurbsCurve") or []
    if not src_shapes:
        return False
    tgt_shapes = cmds.listRelatives(target_transform, shapes=True, noIntermediate=True) or []
    saved_conns = []
    # Query all sets that any target shape belongs to so we can restore them (nothing removed)
    sets_to_restore = set()
    for s in tgt_shapes:
        sets_to_restore.update(get_sets_containing_object(s))
        conns = cmds.listConnections(s, plugs=True, connections=True, source=True, destination=True) or []
        for i in range(0, len(conns), 2):
            if i + 1 >= len(conns):
                break
            plug1, plug2 = conns[i], conns[i + 1]
            if s in plug2:
                src_plug, dst_plug = plug1, plug2
            elif s in plug1:
                src_plug, dst_plug = plug2, plug1
            else:
                continue
            if "." in dst_plug:
                attr_name = dst_plug.split(".")[-1]
                saved_conns.append((src_plug, attr_name))
    for s in tgt_shapes:
        cmds.delete(s)
    dup = cmds.duplicate(source_transform, returnRootsOnly=True, renameChildren=True)[0]
    dup_shapes = cmds.listRelatives(dup, shapes=True, noIntermediate=True, type="nurbsCurve") or []
    if not dup_shapes:
        cmds.delete(dup)
        return False
    cmds.parent(dup_shapes[0], target_transform, shape=True, add=True)
    cmds.delete(dup)
    new_shapes = cmds.listRelatives(target_transform, shapes=True, noIntermediate=True, type="nurbsCurve") or []
    for shp in new_shapes:
        short = shp.split("|")[-1] if "|" in shp else shp
        if "EXTRACTED" in short.upper():
            clean = short.replace("_EXTRACTED", "").replace("EXTRACTED", "")
            if clean != short:
                try:
                    shp = cmds.rename(shp, clean)
                except Exception:
                    pass
    new_shapes = cmds.listRelatives(target_transform, shapes=True, noIntermediate=True, type="nurbsCurve") or []
    for shp in new_shapes:
        for src_plug, attr_name in saved_conns:
            dst = None
            try:
                dst = f"{shp}.{attr_name}"
                if not cmds.objExists(dst):
                    continue
                # Check if source plug still exists
                if not src_plug or "." not in src_plug:
                    continue
                src_node = src_plug.split(".")[0]
                if not cmds.objExists(src_node):
                    continue
                # Check if this specific connection already exists
                if cmds.isConnected(src_plug, dst):
                    continue
                # Check if destination already has incoming connections from other sources
                # If Advanced Skeleton or other systems have connected visibility, preserve those connections
                existing_incoming = cmds.listConnections(dst, source=True, destination=False, plugs=True) or []
                if existing_incoming:
                    # Skip reconnecting to preserve existing connections (e.g., from Advanced Skeleton)
                    continue
                cmds.connectAttr(src_plug, dst, force=True)
            except Exception as e:
                pass
        # Restore all set memberships so nothing is removed from any set
        for set_name in sets_to_restore:
            try:
                if cmds.objExists(set_name):
                    cmds.sets(shp, addElement=set_name)
            except Exception:
                pass
    return True


def apply_control_shapes_from_file(file_path):
    """
    Reference a Maya file, find controls, match to our scene by name (ignoring namespace;
    strips _EXTRACTED suffix from source names if present), copy curve shapes over,
    then remove the reference.

    Args:
        file_path (str): Path to Maya file containing control curves.

    Returns:
        dict: {'swapped': int, 'skipped': int, 'errors': list}
    """
    if not file_path or not os.path.isfile(file_path):
        cmds.warning("Invalid file path for control shapes.")
        return {"swapped": 0, "skipped": 0, "errors": ["Invalid file path"]}

    result = {"swapped": 0, "skipped": 0, "errors": []}
    ref_node = None

    try:
        cmds.undoInfo(openChunk=True, chunkName="Control Shapes Apply")

        cmds.file(
            file_path,
            reference=True,
            ignoreVersion=True,
            mergeNamespacesOnClash=False,
            namespace=IMPORT_NAMESPACE,
        )
        ns_nodes = cmds.ls(IMPORT_NAMESPACE + ":*", recursive=True) or []
        if ns_nodes:
            ref_node = cmds.referenceQuery(ns_nodes[0], referenceNode=True)
        else:
            refs = cmds.file(query=True, reference=True) or []
            file_abs = os.path.abspath(file_path)
            for r in refs:
                try:
                    fn = cmds.referenceQuery(r, filename=True, withoutCopyNumber=True) or ""
                    if fn and os.path.normpath(os.path.abspath(fn)) == file_abs:
                        ref_node = r
                        break
                except Exception:
                    pass

        all_transforms = cmds.ls(type="transform") or []
        source_by_base = {}
        for node in all_transforms:
            if not node.startswith(IMPORT_NAMESPACE + ":"):
                continue
            short = _strip_namespace(node)
            base = _base_name_for_match(short)
            shapes = cmds.listRelatives(node, shapes=True, noIntermediate=True, type="nurbsCurve") or []
            if shapes:
                source_by_base[base] = node

        if not source_by_base:
            cmds.warning("No controls with nurbsCurve shapes found in the referenced file.")
            result["errors"].append("No curve controls in file")
        else:
            for base_name, src_node in source_by_base.items():
                tgt = None
                for n in (cmds.ls(type="transform") or []):
                    if n.startswith(IMPORT_NAMESPACE + ":"):
                        continue
                    if _strip_namespace(n) == base_name:
                        tgt = n
                        break
                if not tgt:
                    result["skipped"] += 1
                    continue
                if not cmds.objExists(tgt):
                    result["skipped"] += 1
                    continue
                try:
                    if _copy_curve_shape(src_node, tgt):
                        result["swapped"] += 1
                        print(f"✅ Swapped shape: {tgt} <- {src_node}")
                    else:
                        result["skipped"] += 1
                except Exception as e:
                    result["errors"].append(f"{src_node} -> {tgt}: {e}")
                    result["skipped"] += 1

        print(f"✅ Control shapes: swapped {result['swapped']}, skipped {result['skipped']}")
    except Exception as e:
        result["errors"].append(str(e))
        cmds.warning(f"Control shapes apply failed: {e}")
        import traceback
        traceback.print_exc()
    finally:
        if ref_node and cmds.objExists(ref_node):
            try:
                cmds.file(removeReference=True, referenceNode=ref_node, force=True)
            except Exception as e:
                result["errors"].append(f"Remove reference: {e}")
                cmds.warning(f"Could not remove reference '{ref_node}': {e}")
        cmds.undoInfo(closeChunk=True)

    return result


def extract_control_shapes_to_file(export_path):
    """
    Extract all control shapes under AnimSet and save to a Maya file.
    The file path is adjusted to add _EXTRACTED before the extension (e.g. rig.ma -> rig_EXTRACTED.ma).

    Args:
        export_path (str): User-chosen path to save (e.g. C:/out/rig.ma).

    Returns:
        dict: {'success': bool, 'path': str, 'error': str or None}
    """
    if not export_path or not export_path.strip():
        return {"success": False, "path": "", "error": "No path given."}
    export_path = os.path.normpath(export_path.strip())
    character_name = get_character_name()
    anim_set_name = f"{character_name}AnimSet" if character_name else "AnimSet"
    if not cmds.objExists(anim_set_name):
        return {
            "success": False,
            "path": "",
            "error": f"AnimSet '{anim_set_name}' not found. Create character sets first.",
        }
    root, ext = os.path.splitext(export_path)
    path_with_suffix = root + "_EXTRACTED" + (ext or ".ma")
    try:
        from rigging_pipeline.utils.rig_utils import utils_rig
        utils_rig.export_control_shapes(anim_set_name, path_with_suffix)
        return {"success": True, "path": path_with_suffix, "error": None}
    except Exception as e:
        return {"success": False, "path": path_with_suffix, "error": str(e)}


def rig_model_audit(json_path):
    """
    Compare geometry set from JSON file with geometry set in Maya scene.
    
    Args:
        json_path (str): Path to JSON file containing geometry set data
    
    Returns:
        dict: Audit results with comparisons for mesh count and hierarchy
    """
    results = {
        "success": False,
        "json_path": json_path,
        "json_set_name": None,
        "maya_set_name": None,
        "json_geos": [],
        "maya_geos": [],
        "json_vertex_count": 0,
        "maya_vertex_count": 0,
        "vertex_count_match": False,
        "hierarchy_match": False,
        "missing_in_maya": [],
        "extra_in_maya": [],
        "vertex_count_differences": [],
        "hierarchy_differences": [],
        "error": None
    }
    
    try:
        # Read JSON file
        if not os.path.exists(json_path):
            results["error"] = f"JSON file not found: {json_path}"
            return results
        
        with open(json_path, 'r') as f:
            json_data = json.load(f)
        
        # Extract geometry set name and geometries from JSON
        # Expected formats:
        # 1. Nested: {"DepartmentMetadata": {"geometrySet": {"setName": "...", "members": [...]}}}
        # 2. Top-level: {"<setName>GeometrySet": ["geo1", "geo2", ...]}
        json_set_name = None
        json_geos = []
        
        if isinstance(json_data, dict):
            # First, try nested structure: DepartmentMetadata.geometrySet
            dept_metadata = json_data.get("DepartmentMetadata", {})
            if isinstance(dept_metadata, dict):
                geometry_set_data = dept_metadata.get("geometrySet", {})
                if isinstance(geometry_set_data, dict):
                    json_set_name = geometry_set_data.get("setName")
                    json_geos = geometry_set_data.get("members", [])
            
            # If nested structure not found, try top-level format (backward compatibility)
            if not json_set_name:
                geometry_set_keys = [k for k in json_data.keys() if "GeometrySet" in k]
                
                if geometry_set_keys:
                    # Use the first matching key as the set name
                    json_set_name = geometry_set_keys[0]
                    json_geos = json_data[json_set_name]
                    
                    # Handle different data types
                    if isinstance(json_geos, dict):
                        # If it's a dict, flatten values (list of lists)
                        json_geos = []
                        for v in json_data[json_set_name].values():
                            if isinstance(v, list):
                                json_geos.extend(v)
                    elif not isinstance(json_geos, list):
                        json_geos = []
            
            if not json_set_name:
                results["error"] = "No geometry set found in JSON. Expected either DepartmentMetadata.geometrySet.setName or top-level key containing 'GeometrySet'"
                return results
        else:
            results["error"] = "JSON file must contain a dictionary with geometry set data"
            return results
        
        if not json_set_name:
            results["error"] = "Could not find geometry set name in JSON"
            return results
        
        if not isinstance(json_geos, list):
            results["error"] = f"Geometry set members must be a list, got {type(json_geos).__name__}"
            return results
        
        results["json_set_name"] = json_set_name
        
        # Normalize JSON geo names first (for membership and vertex sum)
        # Handle full paths like "|charZebuHuman|geo|zebuHumanMaleA|hiRes|eyelashes_render_GEO"
        json_geos_normalized = []
        for geo in json_geos:
            if isinstance(geo, str):
                # Extract short name (last part after | or /)
                # Handle Maya full paths: |path|to|object -> object
                # Handle regular paths: path/to/object -> object
                short_name = geo.split('|')[-1].split('/')[-1]
                json_geos_normalized.append(short_name)
        
        results["json_geos"] = json_geos_normalized
        
        # Sum vertex counts only for geos that are in the geometry set (from JSON meshDetails)
        # Also build per-geo map for difference reporting
        json_geo_short_names = set(json_geos_normalized)
        json_vertex_count = 0
        json_vertex_by_geo = {}
        dept_metadata = json_data.get("DepartmentMetadata", {}) if isinstance(json_data, dict) else {}
        if isinstance(dept_metadata, dict):
            mesh_details = dept_metadata.get("meshDetails", [])
            if isinstance(mesh_details, list):
                for mesh_detail in mesh_details:
                    if isinstance(mesh_detail, dict):
                        mesh_path = mesh_detail.get("path", "")
                        short_name = mesh_path.split('|')[-1].split('/')[-1] if mesh_path else ""
                        if short_name in json_geo_short_names:
                            vc = mesh_detail.get("vertexCount", 0)
                            json_vertex_count += vc
                            json_vertex_by_geo[short_name] = json_vertex_by_geo.get(short_name, 0) + vc
        results["json_vertex_count"] = json_vertex_count
        
        # Find the same geometry set name in Maya scene
        maya_set_name = json_set_name  # Use exact name from JSON
        
        if not cmds.objExists(maya_set_name):
            results["error"] = f"Geometry set '{maya_set_name}' not found in Maya scene"
            results["maya_set_name"] = maya_set_name
            return results
        
        results["maya_set_name"] = maya_set_name
        
        # Query geometry set members from Maya scene
        maya_set_members = cmds.sets(maya_set_name, query=True) or []
        
        # First, normalize all members to unique transform nodes (deduplicate)
        unique_transforms = set()
        for member in maya_set_members:
            if cmds.nodeType(member) == "mesh":
                parent = cmds.listRelatives(member, parent=True, fullPath=True)
                if parent:
                    unique_transforms.add(parent[0])
            elif cmds.nodeType(member) == "transform":
                unique_transforms.add(cmds.ls(member, long=True)[0] if cmds.objExists(member) else member)
        
        # Filter to only mesh transforms and calculate vertex count (total and per-geo)
        maya_geos = []
        maya_vertex_count = 0
        maya_vertex_by_geo = {}
        
        for transform_node_full in unique_transforms:
            if not cmds.objExists(transform_node_full):
                continue
            
            # Get short name
            short_name = transform_node_full.split('|')[-1]
            
            # Get mesh shapes from this transform
            shapes = cmds.listRelatives(transform_node_full, shapes=True, noIntermediate=True, type="mesh", fullPath=True) or []
            if shapes:
                maya_geos.append(short_name)
                geo_vertex_count = 0
                for shape in shapes:
                    try:
                        vertex_count = cmds.polyEvaluate(shape, vertex=True)
                        if isinstance(vertex_count, (int, float)):
                            maya_vertex_count += vertex_count
                            geo_vertex_count += vertex_count
                    except Exception:
                        pass
                maya_vertex_by_geo[short_name] = maya_vertex_by_geo.get(short_name, 0) + geo_vertex_count
        
        results["maya_geos"] = maya_geos
        results["maya_vertex_count"] = maya_vertex_count
        
        # Compare vertex count
        results["vertex_count_match"] = (json_vertex_count == maya_vertex_count)
        
        # Compare geometry names and find differences
        json_set = set(json_geos_normalized)
        maya_set = set(maya_geos)
        
        missing_in_maya = sorted(list(json_set - maya_set))
        extra_in_maya = sorted(list(maya_set - json_set))
        
        results["missing_in_maya"] = missing_in_maya
        results["extra_in_maya"] = extra_in_maya
        
        # Per-geometry vertex count differences (for geos that exist in both)
        common_geos = json_set & maya_set
        vertex_count_differences = []
        for geo_name in sorted(common_geos):
            jvc = json_vertex_by_geo.get(geo_name, 0)
            mvc = maya_vertex_by_geo.get(geo_name, 0)
            if jvc != mvc:
                vertex_count_differences.append({
                    "name": geo_name,
                    "json_count": jvc,
                    "maya_count": mvc
                })
        results["vertex_count_differences"] = vertex_count_differences
        
        # Name match: True if all geometry names match (same naming, same count)
        results["hierarchy_match"] = (json_set == maya_set)
        
        # Get full hierarchy paths for comparison
        hierarchy_differences = []
        if not results["hierarchy_match"]:
            # Get full paths for items that exist in both
            common_geos = json_set & maya_set
            for geo_name in common_geos:
                # Find in Maya scene
                maya_nodes = cmds.ls(geo_name, long=True) or []
                if maya_nodes:
                    maya_path = maya_nodes[0]
                    # Get parent hierarchy (full path)
                    hierarchy_parts = maya_path.split('|')
                    if len(hierarchy_parts) > 1:
                        hierarchy_differences.append({
                            "geo": geo_name,
                            "maya_path": maya_path,
                            "maya_hierarchy": "|".join(hierarchy_parts[:-1]) if len(hierarchy_parts) > 1 else "root"
                        })
        
        results["hierarchy_differences"] = hierarchy_differences
        results["success"] = True
        
    except Exception as e:
        results["error"] = str(e)
        import traceback
        results["traceback"] = traceback.format_exc()
    
    return results


# ----- Meta-Maya config: rename LOD geos and parent per metadata.json -----

def get_meta_maya_config_path():
    """
    Return the path to meta_maya_geo_mapping.json in RigX config folder.

    Returns:
        str: Absolute path to the config file, or None if RigX root cannot be resolved.
    """
    this_dir = os.path.dirname(os.path.abspath(__file__))
    # ui_core -> tools -> rigging_pipeline -> src -> RigX root (4 levels up from ui_core)
    rigx_root = os.path.abspath(os.path.join(this_dir, "..", "..", "..", ".."))
    return os.path.join(rigx_root, "config", "meta_maya_geo_mapping.json")


def _load_meta_maya_geo_mapping(config_path):
    """
    Load source -> target geo name mapping from config file.

    Supports JSON as either a dict {"source": "target"} or a list of pairs [["source", "target"], ...].

    Returns:
        dict: source_name -> target_name. On failure returns None and error message in second element.
    """
    if not config_path or not os.path.isfile(config_path):
        return None, "Config file not found: {}".format(config_path or "None")
    try:
        with open(config_path, "r") as f:
            data = json.load(f)
    except Exception as e:
        return None, "Invalid config JSON: {}".format(e)
    if isinstance(data, dict):
        return data, None
    if isinstance(data, list):
        mapping = {}
        for item in data:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                mapping[str(item[0])] = str(item[1])
        return mapping, None
    return None, "Config must be a dict or list of pairs"


def _trim_meta_hierarchy_path(parent_path):
    """
    Trim metadata hierarchy so we do not create charZebuHuman or geo.
    E.g. |charZebuHuman|geo|zebuHumanMaleA|hiRes -> |zebuHumanMaleA|hiRes.
    Hierarchy is built only from zebuHumanMaleA onward.
    """
    if not parent_path or not isinstance(parent_path, str):
        return parent_path or ""
    parts = [p for p in parent_path.split("|") if p]
    skip = ("charzebuhuman", "geo")
    while parts and parts[0].lower() in skip:
        parts.pop(0)
    return "|" + "|".join(parts) if parts else ""


def _normalize_path_to_maya_dag(path_str):
    """
    Normalize a path string to Maya DAG format and return (short_name, parent_path).
    Accepts either Maya-style (|a|b|c) or file-style (a/b/c) separators.
    Returns full parent hierarchy, not just the last segment.
    """
    if not path_str or not isinstance(path_str, str):
        return None, None
    path_str = path_str.strip().replace("\\", "/")
    if "|" in path_str:
        parts = [p for p in path_str.split("|") if p]
    elif "/" in path_str:
        parts = [p for p in path_str.split("/") if p]
    else:
        return path_str, ""
    if not parts:
        return None, None
    short_name = parts[-1]
    parent_path = "|" + "|".join(parts[:-1]) if len(parts) > 1 else ""
    return short_name, parent_path


def _add_paths_to_hierarchy(result, items):
    """Helper: add (short_name -> parent_path) for each path string in items (list or flat list from dict values)."""
    if not items:
        return
    for m in items:
        if isinstance(m, str) and ("|" in m or "/" in m):
            short_name, parent_path = _normalize_path_to_maya_dag(m)
            if short_name:
                result[short_name] = parent_path


def _add_path_string_to_hierarchy(result, path_str):
    """Add one path string (e.g. from path/fullPath/dagPath) to result if it looks like a DAG path."""
    if isinstance(path_str, str) and ("|" in path_str or "/" in path_str):
        short_name, parent_path = _normalize_path_to_maya_dag(path_str)
        if short_name:
            result[short_name] = parent_path


def _collect_paths_from_dict(result, obj, path_keys=None):
    """Recursively scan a dict (or list of dicts) for path-like keys and add to result. In-place."""
    if path_keys is None:
        path_keys = ("path", "fullPath", "dagPath")
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in path_keys and isinstance(v, str):
                _add_path_string_to_hierarchy(result, v)
            else:
                _collect_paths_from_dict(result, v, path_keys)
    elif isinstance(obj, list):
        for item in obj:
            _collect_paths_from_dict(result, item, path_keys)


def _parse_metadata_hierarchy(metadata_json_path):
    """
    Build a map of geo short name -> parent full path from metadata.json.

    Reads ALL hierarchy from the file so Maya hierarchy matches metadata exactly (hiRes, proxy, lodC, etc.):
    - DepartmentMetadata.geometrySet.members
    - DepartmentMetadata.meshDetails[].path
    - Top-level Meshes[].fullPath (rig publish style)
    - Top-level GeometrySets (plural) and any key containing "GeometrySet"
    - Recursive scan for any dict with key "path", "fullPath", or "dagPath" anywhere in the JSON
    No inference: only paths that appear in the file are used.

    Returns:
        dict: target_short_name -> parent_path (full hierarchy).
              Second value is error string or None.
    """
    if not metadata_json_path or not os.path.isfile(metadata_json_path):
        return {}, "Metadata file not found"
    try:
        with open(metadata_json_path, "r") as f:
            json_data = json.load(f)
    except Exception as e:
        return {}, "Invalid metadata JSON: {}".format(e)
    result = {}
    if not isinstance(json_data, dict):
        return result, None
    dept = json_data.get("DepartmentMetadata", {}) or {}
    # 1) DepartmentMetadata.geometrySet.members
    if isinstance(dept, dict):
        geo_set = dept.get("geometrySet", {})
        if isinstance(geo_set, dict):
            members = geo_set.get("members", [])
            if isinstance(members, list):
                _add_paths_to_hierarchy(result, members)
        # 2) DepartmentMetadata.meshDetails[].path
        mesh_details = dept.get("meshDetails", [])
        if isinstance(mesh_details, list):
            for md in mesh_details:
                if isinstance(md, dict):
                    path = md.get("path", "") or md.get("fullPath", "")
                    _add_path_string_to_hierarchy(result, path)
    # 3) Top-level Meshes[].fullPath (rig publish)
    for key in ("Meshes", "meshes", "meshDetails"):
        meshes_list = json_data.get(key)
        if isinstance(meshes_list, list):
            for m in meshes_list:
                if isinstance(m, dict):
                    path = m.get("fullPath", "") or m.get("path", "")
                    _add_path_string_to_hierarchy(result, path)
    # 4) Top-level GeometrySets (plural) and any key containing "GeometrySet"
    geometry_sets = json_data.get("GeometrySets", {})
    if isinstance(geometry_sets, dict):
        for _set_name, members in geometry_sets.items():
            if isinstance(members, list):
                _add_paths_to_hierarchy(result, members)
    for key in json_data:
        if "GeometrySet" in key and key != "GeometrySets":
            val = json_data[key]
            if isinstance(val, list):
                _add_paths_to_hierarchy(result, val)
            elif isinstance(val, dict):
                for v in val.values():
                    if isinstance(v, list):
                        _add_paths_to_hierarchy(result, v)
    # 5) Recursive scan: any dict anywhere with path/fullPath/dagPath (catch nested or custom structures)
    _collect_paths_from_dict(result, json_data)
    return result, None


def apply_meta_maya_config(metadata_json_path=None):
    """
    Rename scene geos per meta_maya_geo_mapping.json and parent under metadata.json hierarchy.

    Uses latest published model metadata.json when metadata_json_path is None (same as Rig&Model Audit).
    Otherwise uses the provided path (e.g. from file dialog).

    Returns:
        dict: success (bool), error (str or None), renamed (list), not_found (list),
              multiple_found (list), parented (list).
    """
    result = {
        "success": False,
        "error": None,
        "renamed": [],
        "not_found": [],
        "multiple_found": [],
        "parented": [],
        "report_lines": [],
        "config_path": None,
        "metadata_path": None,
        "metadata_version": None,
    }
    report = []

    def _log(msg):
        report.append(msg)
        print("[meta-Maya config] {}".format(msg))

    try:
        config_path = get_meta_maya_config_path()
        result["config_path"] = config_path
        mapping, err = _load_meta_maya_geo_mapping(config_path)
        if err:
            result["error"] = err
            return result
        if not mapping:
            result["error"] = "Config mapping is empty"
            return result
        _log("Step 1 – Config loaded: {} entries from {}".format(len(mapping), config_path))
        # Resolve metadata path
        meta_path = metadata_json_path
        version_str = None
        if not meta_path:
            asset_name = _get_asset_name()
            if not asset_name:
                result["error"] = "Could not resolve asset name and no metadata path provided"
                return result
            version_str, meta_path = get_latest_published_model_metadata_json_path(asset_name)
            meta_path = str(meta_path) if meta_path else None
        else:
            meta_path = str(meta_path)
            # Derive version from path (e.g. .../v015/metadata.json -> v015)
            try:
                parent_dir = os.path.dirname(meta_path)
                version_str = os.path.basename(parent_dir) if parent_dir else None
            except Exception:
                version_str = None
        if not meta_path:
            result["error"] = "No published model metadata.json found and no path provided"
            return result
        result["metadata_path"] = meta_path
        result["metadata_version"] = version_str or "N/A"
        _log("Step 2 – Found metadata: {}  version: {}".format(meta_path, result["metadata_version"]))
        hierarchy_map, hier_err = _parse_metadata_hierarchy(meta_path)
        if hier_err:
            result["error"] = hier_err
            return result
        # Fallback: when metadata has no path for a target (e.g. lodC/proxy not in file), infer parent
        # from naming so we still create hiRes/proxy/lodC groups and parent geos there.
        def _infer_parent_for_segment(segment_name):
            for _geo, path in hierarchy_map.items():
                if path and "|" in path:
                    parts = [p for p in path.split("|") if p]
                    if parts:
                        parts[-1] = segment_name
                        return "|" + "|".join(parts)
            return None
        for _src, target_name in mapping.items():
            if target_name in hierarchy_map:
                continue
            if target_name.endswith("_lodC_GEO"):
                inferred = _infer_parent_for_segment("lodC")
                if inferred:
                    hierarchy_map[target_name] = inferred
                    _log("  (inferred) {} -> {}".format(target_name, inferred))
            elif target_name.endswith("_proxy_GEO"):
                inferred = _infer_parent_for_segment("proxy")
                if inferred:
                    hierarchy_map[target_name] = inferred
                    _log("  (inferred) {} -> {}".format(target_name, inferred))
            elif target_name.endswith("_render_GEO"):
                inferred = _infer_parent_for_segment("hiRes")
                if inferred:
                    hierarchy_map[target_name] = inferred
                    _log("  (inferred) {} -> {}".format(target_name, inferred))
        for k in list(hierarchy_map.keys()):
            hierarchy_map[k] = _trim_meta_hierarchy_path(hierarchy_map[k] or "")
        _log("Step 3 – Hierarchy from metadata (geo -> parent path, charZebuHuman/geo trimmed):")
        for geo_name, parent_path in sorted(hierarchy_map.items()):
            _log("  {} -> {}".format(geo_name, parent_path or "(world)"))
        if not hierarchy_map:
            _log("  (no full paths in metadata; parenting will be skipped)")
        cmds.undoInfo(openChunk=True)
        try:
            for source_name, target_name in mapping.items():
                nodes = cmds.ls(source_name, type="transform", long=True) or []
                if not nodes:
                    result["not_found"].append(source_name)
                    continue
                if len(nodes) > 1:
                    result["multiple_found"].append(source_name)
                    continue
                node = nodes[0]
                try:
                    cmds.rename(node, target_name)
                    result["renamed"].append((source_name, target_name))
                except Exception as e:
                    result["error"] = "Rename failed for {}: {}".format(source_name, e)
                    return result
            _log("Step 4 – Renamed: {}".format(result["renamed"]))
            if result["not_found"]:
                _log("  Not found in scene: {}".format(result["not_found"]))
            if result["multiple_found"]:
                _log("  Multiple matches (skipped): {}".format(result["multiple_found"]))
            for _src, target_name in result["renamed"]:
                parent_path = hierarchy_map.get(target_name)
                if parent_path is None:
                    continue
                nodes = cmds.ls(target_name, type="transform", long=True) or []
                if not nodes:
                    continue
                geo_transform = nodes[0]
                if not parent_path:
                    try:
                        cmds.parent(geo_transform, world=True)
                        result["parented"].append((target_name, "world"))
                    except Exception:
                        pass
                    continue
                parts = [p for p in parent_path.split("|") if p]
                if not parts:
                    continue
                parent_node = None
                for i in range(len(parts)):
                    path_so_far = "|" + "|".join(parts[: i + 1])
                    if cmds.objExists(path_so_far):
                        parent_node = path_so_far
                    else:
                        create_name = parts[i]
                        if parent_node:
                            new_node = cmds.createNode("transform", name=create_name, parent=parent_node)
                        else:
                            new_node = cmds.createNode("transform", name=create_name)
                        long_list = cmds.ls(new_node, long=True)
                        parent_node = long_list[0] if long_list else new_node
                if parent_node:
                    try:
                        cmds.parent(geo_transform, parent_node)
                        result["parented"].append((target_name, parent_node))
                    except Exception:
                        pass
            _log("Step 5 – Parented: {}".format(result["parented"]))
            # Query metadata top group (trimmed hierarchy root, e.g. zebuHumanMaleA) and parent under Geometry if it exists
            geometry_candidates = cmds.ls("Geometry", "Geomtery", type="transform", long=True) or []
            geometry_grp = geometry_candidates[0] if geometry_candidates else None
            if geometry_grp:
                meta_top = _get_meta_maya_top_group()
                if meta_top:
                    try:
                        cmds.parent(meta_top, geometry_grp)
                        short = (cmds.ls(meta_top, shortNames=True) or [meta_top])[0]
                        _log("Step 5b – Parented metadata top group (trimmed, {}) under Geometry".format(short))
                        result["parented"].append(("metadata top group", "Geometry"))
                    except Exception:
                        pass
        finally:
            cmds.undoInfo(closeChunk=True)
        result["report_lines"] = report
        result["success"] = True
    except Exception as e:
        result["error"] = str(e)
        import traceback
        result["traceback"] = traceback.format_exc()
    return result


def _get_meta_maya_top_group():
    """
    Find the metadata top-level group after trim: root of trimmed hierarchy (e.g. zebuHumanMaleA).
    We trim paths so charZebuHuman and geo are not created; hierarchy starts at zebuHumanMaleA.
    So the top group is the world-level transform that has hiRes, proxy, or lodC as direct child.
    Returns full path of that transform or None.
    """
    assemblies = cmds.ls(assemblies=True, long=True) or []
    exclude = {"persp", "top", "front", "side", "group", "motionsystem"}
    meta_children = ("hiRes", "proxy", "lodC")
    for node in assemblies:
        short = (cmds.ls(node, shortNames=True) or [""])[0]
        if short.lower() in exclude:
            continue
        children = cmds.listRelatives(node, children=True, type="transform", path=False) or []
        for c in children:
            if c in meta_children:
                return node
    return None


def clean_display_layers():
    """
    Remove all display layers except defaultLayer.
    Used by metaCleanUp and by DisplayLayers validation fix.

    Returns:
        str: Description message for logging (e.g. "Display layers cleaned: N removed"), or None if nothing done.
    """
    try:
        all_layers = cmds.ls(type="displayLayer") or []
        extra = [ly for ly in all_layers if ly != "defaultLayer"]
        deleted = 0
        for layer in extra:
            if cmds.objExists(layer):
                cmds.delete(layer)
                deleted += 1
        if deleted:
            return "Display layers cleaned: {} removed".format(deleted)
        return None
    except Exception:
        return None


def meta_cleanup():
    """
    Rename and reparent Meta/Human rig groups:
    - joints_grp → MetaHumanSystem, parent under Group
    - headRig_grp → FacialSystem, parent under MotionSystem
    - Parent metadata top group (trimmed hierarchy root, e.g. zebuHumanMaleA) under Geometry if Geometry exists
    - Then delete 'Lights' and 'rig' groups if they exist

    Returns:
        dict: success (bool), error (str or None), done (list of description strings).
    """
    result = {"success": False, "error": None, "done": []}
    try:
        cmds.undoInfo(openChunk=True, chunkName="metaCleanUp")
        # joints_grp → MetaHumanSystem under Group
        joints_nodes = cmds.ls("joints_grp", type="transform", long=True) or []
        group_parents = cmds.ls("Group", type="transform", long=True) or []
        if joints_nodes:
            node = joints_nodes[0]
            if not group_parents:
                result["error"] = "Parent 'Group' not found in scene."
                return result
            new_name = cmds.rename(node, "MetaHumanSystem")
            cmds.parent(new_name, group_parents[0])
            result["done"].append("joints_grp → MetaHumanSystem (parent: Group)")
        else:
            result["done"].append("joints_grp not found (skipped)")
        # headRig_grp → FacialSystem under MotionSystem
        head_rig_nodes = cmds.ls("headRig_grp", type="transform", long=True) or []
        motion_parents = cmds.ls("MotionSystem", type="transform", long=True) or []
        if head_rig_nodes:
            node = head_rig_nodes[0]
            if not motion_parents:
                result["error"] = "Parent 'MotionSystem' not found in scene."
                return result
            new_name = cmds.rename(node, "FacialSystem")
            cmds.parent(new_name, motion_parents[0])
            result["done"].append("headRig_grp → FacialSystem (parent: MotionSystem)")
        else:
            result["done"].append("headRig_grp not found (skipped)")
        # Parent metadata top group (trimmed root, e.g. zebuHumanMaleA) under Geometry if it exists
        geometry_candidates = cmds.ls("Geometry", "Geomtery", type="transform", long=True) or []
        geometry_grp = geometry_candidates[0] if geometry_candidates else None
        if geometry_grp:
            meta_top = _get_meta_maya_top_group()
            if meta_top:
                try:
                    cmds.parent(meta_top, geometry_grp)
                    short = (cmds.ls(meta_top, shortNames=True) or [meta_top])[0]
                    result["done"].append("Parented metadata top group (trimmed, {}) under Geometry".format(short))
                except Exception:
                    pass
            else:
                result["done"].append("No metadata top group found (skipped)")
        # Delete Lights and rig groups if they exist (after parenting above)
        for name in ("Lights", "rig"):
            nodes = cmds.ls(name, type="transform", long=True) or []
            for node in nodes:
                cmds.delete(node)
                result["done"].append("Deleted group: {}".format(name))
        # Clean display layers (all except defaultLayer)
        _done_msg = clean_display_layers()
        if _done_msg:
            result["done"].append(_done_msg)
        result["success"] = True
    except Exception as e:
        result["error"] = str(e)
        import traceback
        result["traceback"] = traceback.format_exc()
    finally:
        try:
            cmds.undoInfo(closeChunk=True)
        except Exception:
            pass
    return result


# Maya default sets to ignore when listing/cleaning custom sets
MAYA_DEFAULT_SETS = [
    "defaultLightSet",
    "defaultObjectSet",
    "initialParticleSE",
    "initialShadingGroup",
]


def _get_filtered_custom_sets():
    """
    Get all objectSets in the scene, excluding Maya defaults and renderable sets (e.g. shading groups).
    Returns list of set names.
    """
    all_sets = cmds.ls(type="objectSet") or []
    filtered = []
    for s in all_sets:
        if s in MAYA_DEFAULT_SETS:
            continue
        try:
            if cmds.sets(s, query=True, renderable=True):
                continue
        except Exception:
            pass
        filtered.append(s)
    return filtered


def run_character_finalize(manual_asset_name=None):
    """
    Run the full character finalization process (same steps as Character Finalize button).
    Args:
        manual_asset_name (str, optional): Manually specified asset name. If provided, uses this instead of asset checker output.
    Returns dict: success (bool), error (str or None), messages (list).
    """
    messages = []

    def _m(msg):
        messages.append(msg)
        print(msg)

    try:
        cmds.undoInfo(openChunk=True, chunkName="Character Finalize")
        try:
            _m("Step 1: Renaming top group...")
            if manual_asset_name and manual_asset_name.strip():
                # Use manual asset name provided by user
                asset_name = manual_asset_name.strip()
                _m("Using manual asset name: '{}'".format(asset_name))
                
                # Find and rename the top group to the manual name
                top_nodes = cmds.ls(assemblies=True) or []
                excluded = {"persp", "top", "front", "side"}
                filtered_top_nodes = []
                for node in top_nodes:
                    if node in excluded:
                        continue
                    shapes = cmds.listRelatives(node, shapes=True) or []
                    if any(cmds.nodeType(s) == "camera" for s in shapes):
                        continue
                    filtered_top_nodes.append(node)
                
                if filtered_top_nodes:
                    source_node = filtered_top_nodes[0]  # Use first valid top node
                    # Avoid conflicting name
                    if cmds.objExists(asset_name) and source_node != asset_name:
                        _m("Warning: Node named '{}' already exists, proceeding with caution...".format(asset_name))
                    try:
                        new_name = cmds.rename(source_node, asset_name)
                        _m("Top group renamed to: {}".format(new_name))
                    except Exception as e:
                        _m("Could not rename top group: {}".format(e))
                else:
                    _m("Warning: No valid top-level nodes found to rename")
            else:
                # Use asset checker (original behavior)
                _m("Using asset checker to determine asset name...")
                from rigging_pipeline.tools.ui_backend.rigx_validator.AssetChecker import run_validation as asset_checker_fix
                result = asset_checker_fix(mode="fix")
                if result.get("status") == "success":
                    _m("Top group renamed: " + result.get("message", "Success"))
                elif result.get("status") == "error":
                    _m("Top group rename failed: " + result.get("message", ""))
                else:
                    _m("Top group: " + result.get("message", "Already correct"))

            top_group = _get_asset_name()
            if not top_group:
                assemblies = [a for a in (cmds.ls(assemblies=True) or []) if cmds.nodeType(a) == "transform"]
                excluded = {"persp", "top", "front", "side"}
                for a in assemblies:
                    short = cmds.ls(a, shortNames=True)[0]
                    if short not in excluded:
                        top_group = short
                        break

            from rigging_pipeline.utils.utils_job import get_character_name
            # Use manual asset name for set generation if provided, otherwise use get_character_name()
            if manual_asset_name and manual_asset_name.strip():
                character_name = manual_asset_name.strip()
            else:
                character_name = get_character_name()
            main_set_name = f"{character_name}Sets" if character_name else "charHumanSets"
            anim_set_name = f"{character_name}AnimSet" if character_name else "AnimSet"
            deform_set_name = f"{character_name}DeformSet" if character_name else "DeformSet"
            geometry_set_name = f"{character_name}GeometrySet" if character_name else "GeometrySet"
            face_control_set_name = f"{character_name}FaceControlSet" if character_name else "FaceControlSet"
            valid_sets = {main_set_name, anim_set_name, deform_set_name, geometry_set_name, face_control_set_name}

            all_sets_debug = _get_filtered_custom_sets()
            _m("Debug: Total filtered custom sets (objectSet, excl. Maya defaults & renderable): {}".format(len(all_sets_debug)))
            for set_name in sorted(all_sets_debug):
                _m("  - {}".format(set_name))

            _m("Step 2: Creating character sets...")
            from rigging_pipeline.tools.ui_backend.rigx_validator.CharacterSet import create_character_sets
            set_result = create_character_sets(include_face_control=False)
            for name in set_result.get("created_sets", []):
                _m("Created set: " + name)
            for msg in set_result.get("renamed_sets", []):
                _m(msg)
            
            # If manual asset name provided, rename the created sets to match it
            if manual_asset_name and manual_asset_name.strip():
                auto_detected_name = get_character_name()
                if auto_detected_name and auto_detected_name != character_name:
                    _m("Step 2a: Renaming sets to match manual asset name...")
                    sets_to_rename = {
                        f"{auto_detected_name}Sets": main_set_name,
                        f"{auto_detected_name}AnimSet": anim_set_name,
                        f"{auto_detected_name}DeformSet": deform_set_name,
                        f"{auto_detected_name}GeometrySet": geometry_set_name,
                        f"{auto_detected_name}FaceControlSet": face_control_set_name,
                    }
                    for old_set_name, new_set_name in sets_to_rename.items():
                        if cmds.objExists(old_set_name) and not cmds.objExists(new_set_name):
                            try:
                                renamed = cmds.rename(old_set_name, new_set_name)
                                _m("Renamed set: {} -> {}".format(old_set_name, renamed))
                            except Exception as e:
                                _m("Warning: Could not rename {}: {}".format(old_set_name, e))

            _m("Step 2b: Cleaning up geometry sets outside our created sets...")
            all_sets_after = set(cmds.ls(sets=True) or [])
            all_geometry_sets = [s for s in all_sets_after if "GeometrySet" in s]
            deleted_count = 0
            for geo_set in all_geometry_sets:
                parent_sets = []
                for set_name in all_sets_after:
                    if set_name != geo_set:
                        try:
                            members = cmds.sets(set_name, query=True) or []
                            if geo_set in members:
                                parent_sets.append(set_name)
                        except Exception:
                            pass
                is_under_main_set = main_set_name in parent_sets
                should_delete = (geo_set == geometry_set_name and not is_under_main_set) or (geo_set not in valid_sets)
                if should_delete:
                    try:
                        cmds.delete(geo_set)
                        deleted_count += 1
                        for parent_set in parent_sets:
                            if parent_set not in valid_sets:
                                try:
                                    remaining = cmds.sets(parent_set, query=True) or []
                                    if not remaining:
                                        cmds.delete(parent_set)
                                        deleted_count += 1
                                except Exception:
                                    pass
                    except Exception:
                        pass
            if deleted_count > 0:
                _m("Deleted {} geometry/parent set(s).".format(deleted_count))

            _m("Step 2c: Renaming FaceControlSet and cleaning up AllSet, ControlSet, duplicates...")
            all_sets_current = set(cmds.ls(sets=True) or [])
            # Rename FaceControlSet to match character name
            if cmds.objExists("FaceControlSet") and "FaceControlSet" != face_control_set_name:
                try:
                    if not cmds.objExists(face_control_set_name):
                        renamed = cmds.rename("FaceControlSet", face_control_set_name)
                        _m("Renamed set: FaceControlSet -> {}".format(renamed))
                except Exception as e:
                    _m("Warning: Could not rename FaceControlSet: {}".format(e))
            for set_name in ["AllSet", "ControlSet"]:
                if cmds.objExists(set_name) and set_name not in valid_sets:
                    try:
                        cmds.delete(set_name)
                        deleted_count += 1
                    except Exception:
                        pass
            for set_name in list(all_sets_current):
                if set_name not in (anim_set_name, deform_set_name, geometry_set_name, face_control_set_name):
                    continue
                is_under_main = False
                try:
                    if cmds.objExists(main_set_name):
                        main_members = cmds.sets(main_set_name, query=True) or []
                        if set_name in main_members:
                            is_under_main = True
                except Exception:
                    pass
                if not is_under_main and cmds.objExists(set_name):
                    try:
                        cmds.delete(set_name)
                    except Exception:
                        pass

            _m("Step 2d: Remove all custom sets except our created sets...")
            filtered_custom = _get_filtered_custom_sets()
            removed = 0
            for set_name in filtered_custom:
                if set_name not in valid_sets and cmds.objExists(set_name):
                    try:
                        cmds.delete(set_name)
                        removed += 1
                        _m("Deleted set: {}.".format(set_name))
                    except Exception:
                        pass
            if removed > 0:
                _m("Removed {} custom set(s), kept only: {}.".format(removed, ", ".join(sorted(valid_sets))))

            _m("Step 3: Renaming controls...")
            for old_name, new_name in [("MainExtra2", "global_CTRL"), ("MainExtra1", "main_CTRL"), ("Main", "root_CTRL")]:
                if cmds.objExists(old_name):
                    try:
                        if not cmds.objExists(new_name) or new_name == old_name:
                            cmds.rename(old_name, new_name)
                            _m("Renamed {} to {}.".format(old_name, new_name))
                    except Exception as e:
                        _m("Could not rename {}: {}.".format(old_name, e))

            _m("Step 4: Adding control mapping metadata...")
            try:
                from rigging_pipeline.utils.rig_utils.utils_control_mapping import add_metadata_to_global_controls
                from rigging_pipeline.utils.rig_utils.utils_sets import add_objects_to_set
                target_controls = ["global_CTRL", "main_CTRL", "root_CTRL"]
                existing_controls = [c for c in target_controls if cmds.objExists(c)]
                if existing_controls and cmds.objExists(anim_set_name):
                    add_objects_to_set(anim_set_name, existing_controls)
                    add_metadata_to_global_controls(existing_controls, use_selection_order=False)
                    _m("Control mapping added.")
            except Exception as e:
                _m("Control mapping warning: {}.".format(e))

            _m("Step 5: Cleaning up outliner-visible sets...")
            all_sets = cmds.ls(sets=True) or []
            visible_sets = set()
            for set_name in all_sets:
                for other in all_sets:
                    if other != set_name:
                        try:
                            members = cmds.sets(other, query=True) or []
                            if set_name in members:
                                visible_sets.add(set_name)
                                break
                        except Exception:
                            pass
            for set_name in visible_sets:
                if (character_name and not set_name.startswith(character_name)) or (not character_name and set_name not in valid_sets):
                    try:
                        cmds.delete(set_name)
                    except Exception:
                        pass

            _m("Step 6: Setting up model display and display mode...")
            _setup_asset_finalize_attributes()

            _m("Step 7: Organizing rig groups...")
            if top_group and cmds.objExists(top_group):
                rig_group_name = "rig"
                rig_group_path = top_group + "|" + rig_group_name
                if not cmds.objExists(rig_group_path):
                    created = cmds.group(empty=True, name=rig_group_name, parent=top_group)
                    long_list = cmds.ls(created, long=True)
                    rig_group_path = long_list[0] if long_list else rig_group_path
                for group_name in ["FitSkeleton", "MotionSystem", "DeformationSystem", "MetaHumanSystem"]:
                    if cmds.objExists(group_name):
                        try:
                            parent = cmds.listRelatives(group_name, parent=True)
                            if not parent or rig_group_name not in (parent[0] or ""):
                                cmds.parent(group_name, rig_group_path)
                                _m("Moved {} under rig.".format(group_name))
                        except Exception:
                            pass
                if cmds.objExists("geo"):
                    try:
                        parent = cmds.listRelatives("geo", parent=True)
                        if not parent or top_group not in parent[0]:
                            cmds.parent("geo", top_group)
                    except Exception:
                        pass

            _m("Step 8: Biped IK Follow...")
            try:
                bipedIkFollow()
            except Exception as e:
                _m("Biped IK Follow: {}.".format(e))
            try:
                bipedIkFollowLegs()
            except Exception as e:
                _m("Biped IK Follow Legs: {}.".format(e))

            _m("Step 9: Cleaning up empty groups...")
            if top_group:
                for path in ["Group|Geometry", "Geometry", "Group"]:
                    if cmds.objExists(path):
                        try:
                            children = cmds.listRelatives(path, allDescendents=True) or []
                            if not children:
                                cmds.delete(path)
                                _m("Deleted empty: {}.".format(path))
                        except Exception:
                            pass
                excluded = {"persp", "top", "front", "side", top_group, "Group", "Geometry"}
                for node in (cmds.ls(assemblies=True) or []):
                    short = cmds.ls(node, shortNames=True)[0] if node else ""
                    if short in excluded:
                        continue
                    shapes = cmds.listRelatives(node, shapes=True) or []
                    if any(cmds.nodeType(s) == "camera" for s in shapes):
                        continue
                    if not (cmds.listRelatives(node, allDescendents=True) or []):
                        try:
                            cmds.delete(node)
                            _m("Deleted empty group: {}.".format(short))
                        except Exception:
                            pass

            asset_name = top_group or _get_asset_name() or "character"
            _m("Character finalize completed for: {}.".format(asset_name))
            return {"success": True, "error": None, "messages": messages}
        finally:
            cmds.undoInfo(closeChunk=True)
    except Exception as e:
        messages.append("Error: " + str(e))
        import traceback
        traceback.print_exc()
        return {"success": False, "error": str(e), "messages": messages}


def run_metahuman_pipeline(options, resume_from=None):
    """
    Run the MetaHuman rig pipeline: open file, optional AS build, meta-Maya config, metaCleanUp, character finalize, save.
    options: input_path, output_path, advanced_skeleton_version, fitskeleton_path, as_build_script_path (optional), metadata_json_path (optional).
    resume_from: if "after_build", skip open and build; start from meta-Maya config.
    Returns: success, error, paused, step, messages.
    """
    messages = []
    result = {"success": False, "error": None, "paused": False, "step": None, "messages": messages}

    def _m(msg):
        messages.append(msg)
        print(msg)

    try:
        if resume_from != "after_build":
            input_path = (options.get("input_path") or "").strip()
            if not input_path or not os.path.isfile(input_path):
                result["error"] = "Input file not found: {}".format(input_path or "(empty)")
                return result
            _m("Opening input: {}".format(input_path))
            cmds.file(input_path, open=True, force=True)
            _m("Opened.")

            as_script = (options.get("as_build_script_path") or "").strip()
            if as_script and os.path.isfile(as_script):
                _m("Running AS build script: {}".format(as_script))
                if as_script.lower().endswith(".mel"):
                    try:
                        import maya.mel as mel
                        mel.eval('source "{}"'.format(as_script.replace("\\", "/")))
                    except Exception as e:
                        _m("MEL script error: {}".format(e))
                        result["error"] = "AS build script failed: {}".format(e)
                        return result
                else:
                    try:
                        with open(as_script, "r") as f:
                            exec(compile(f.read(), as_script, "exec"), {"__file__": as_script})
                    except Exception as e:
                        _m("Script error: {}".format(e))
                        result["error"] = "AS build script failed: {}".format(e)
                        return result
                _m("AS build script done.")
            else:
                result["paused"] = True
                result["step"] = "build_rig"
                _m("Paused: Run Advanced Skeleton Build manually, then click Continue.")
                return result

        _m("Running meta-Maya config...")
        meta_result = apply_meta_maya_config(metadata_json_path=options.get("metadata_json_path"))
        for line in meta_result.get("report_lines", []):
            _m(line)
        if not meta_result.get("success"):
            result["error"] = meta_result.get("error", "meta-Maya config failed")
            return result
        _m("meta-Maya config done.")

        _m("Running metaCleanUp...")
        cleanup_result = meta_cleanup()
        for line in cleanup_result.get("done", []):
            _m(line)
        if not cleanup_result.get("success"):
            result["error"] = cleanup_result.get("error", "metaCleanUp failed")
            return result
        _m("metaCleanUp done.")

        _m("Running character finalize...")
        cf_result = run_character_finalize()
        messages.extend(cf_result.get("messages", []))
        if not cf_result.get("success"):
            result["error"] = cf_result.get("error", "Character finalize failed")
            return result
        _m("Character finalize done.")

        output_path = (options.get("output_path") or "").strip()
        if output_path:
            output_dir = os.path.dirname(output_path)
            if output_dir and not os.path.isdir(output_dir):
                try:
                    os.makedirs(output_dir, exist_ok=True)
                except Exception as e:
                    result["error"] = "Could not create output directory: {}".format(e)
                    return result
            _m("Saving: {}".format(output_path))
            cmds.file(rename=output_path)
            ext = os.path.splitext(output_path)[1].lower()
            file_type = "mayaBinary" if ext == ".mb" else "mayaAscii"
            cmds.file(save=True, type=file_type)
            _m("Saved.")
        else:
            _m("No output path set; user will save the scene manually.")
        result["success"] = True
    except Exception as e:
        result["error"] = str(e)
        messages.append("Error: " + str(e))
        import traceback
        traceback.print_exc()
    return result


if __name__ == "__main__":
    launch_finalize()
