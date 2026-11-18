import os
import re
from pathlib import Path

import maya.cmds as cmds  # type: ignore
import maya.mel as mel  # type: ignore

from anim_pipeline.tools import animx_curve_handler as anim_curve_handler


def _is_mayaReference(item):
    try:
        path = cmds.getAttr(f"{item}.Pull_UfePath")
        path = str(path)
        if path:
            return path.split(',')[1]
        else:
            return False
    except Exception:
        return False


def _export_reference_edits_locally(file_path=None):
    """
    Export reference edits (editMA files) for each selected character.

    - Determines the current Maya scene path (or uses the provided file_path).
    - Creates a "keys" folder next to the scene file if it does not exist.
    - For each selected top node, exports an .editMA whose name combines
      the animation file name and the selected asset name.

    Example output path:
        <scene_dir>/keys/<scene_name>_<asset_name>.editMA
    """

    # Resolve the base scene file path
    if not file_path:
        file_path = cmds.file(q=True, sceneName=True)

    if not file_path:
        cmds.warning("Please save the Maya scene to continue exporting keys.")
        return

    scene_dir = os.path.dirname(file_path)
    scene_name, _ = os.path.splitext(os.path.basename(file_path))

    # Ensure the "keys" directory exists next to the animation file
    keys_dir = os.path.join(scene_dir, "keys")
    if not os.path.isdir(keys_dir):
        try:
            os.makedirs(keys_dir)
        except Exception as e:
            cmds.warning(f"Failed to create keys directory: {e}")
            return

    selection = cmds.ls(sl=True, long=True) or []
    if not selection:
        cmds.warning("Nothing selected. Please select one or more character or camera roots.")
        return

    for sel in selection:
        asset_name = sel.split("|")[-1]  # Leaf transform name as asset identifier

        try:
            ref_node = None

            # First, check if the selected node itself is a referenced node
            try:
                if cmds.referenceQuery(sel, isNodeReferenced=True):
                    ref_node = cmds.referenceQuery(sel, referenceNode=True)
            except Exception:
                ref_node = None

            # If not, try to find a referenced child node under this selection
            if not ref_node:
                children = cmds.listRelatives(sel, c=True, f=True) or []
                for child in children:
                    try:
                        if cmds.referenceQuery(child, isNodeReferenced=True):
                            ref_node = cmds.referenceQuery(child, referenceNode=True)
                            break
                    except Exception:
                        # Ignore nodes that cannot be queried as references
                        continue

            if not ref_node:
                # For non-referenced USD cameras edited as Maya data, fall back to
                # exporting the selected camera as a standalone .editMA (mayaAscii) file.
                camera_shapes = cmds.listRelatives(sel, shapes=True, type="camera", fullPath=True) or []
                if not camera_shapes:
                    print(f"[INFO] No reference node found for selection: {asset_name}")
                    continue

            if ref_node:
                # Standard path: export reference edits as .editMA for Maya reference nodes
                ref_edit_path = os.path.join(keys_dir, f"{scene_name}_{asset_name}.editMA")
                cmds.exportEdits(
                    ref_edit_path,
                    f=False,
                    type="editMA",
                    orn=ref_node,
                    includeNetwork=1,
                    includeAnimation=1,
                    includeSetAttrs=1,
                )
            else:
                # Camera path: export animation curves as AnimCurvePackage .json (not .editMA)
                try:
                    cmds.select(sel, r=True)
                    camera_controls = anim_curve_handler._get_camera_controls_from_selection()
                    camera_json_path = os.path.join(keys_dir, f"{scene_name}_{asset_name}.json")

                    anim_curve_handler.extract_animation_package(
                        controls=camera_controls,
                        project_info={
                            "name": "",
                            "department": "camera",
                            "path": "",
                        },
                        shot_info={"name": scene_name},
                        asset_info={"name": asset_name},
                        rig_info={
                            "namespace": "",
                            "mayaFile": file_path or "",
                        },
                        output_path=camera_json_path,
                    )
                except Exception as e:
                    print(f"[SKIP] export camera animation curves for {asset_name}: {e}")

        except Exception as e:
            print(f"[SKIP] export reference edits for {asset_name}: {e}")


def check_for_stage_updates():
    """
    Check for any updates to the USD stage.
    """
    from anim_pipeline.utils.animx_pipeline_utils import get_job_info

    job_info = get_job_info()
    stage_name = f"{job_info['shot']}_layout_data_stage"
    if cmds.objExists(stage_name):
        print("Checking for updates to the USD stage:", stage_name)
        file_path = cmds.getAttr(f"{stage_name}.filePath")

        # Extract the parent folder path (up to the version folder)
        file_path_obj = Path(file_path)
        version_folder = file_path_obj.parent  # e.g., v001
        base_folder = version_folder.parent    # e.g., Base

        # Get all version folders in the base folder
        version_folders = [folder for folder in base_folder.iterdir()
                          if folder.is_dir() and re.match(r'v\d{3}', folder.name)]

        if version_folders:
            # Sort by version number (extract the number from vXXX)
            version_folders_sorted = sorted(
                version_folders,
                key=lambda f: int(re.search(r'v(\d+)', f.name).group(1))
            )

            latest_version = version_folders_sorted[-1]
            current_version = version_folder

            # Check if there's a newer version available
            if latest_version != current_version:
                cmds.warning(f"New update available for stage '{stage_name}': {latest_version.name} "
                           f"(current: {current_version.name})")
                print(f"Latest version path: {latest_version}")
                # Set outliner item color to red
                cmds.setAttr(f"{stage_name}.useOutlinerColor", True)
                cmds.setAttr(f"{stage_name}.outlinerColor", 1, 0, 0, type="double3")  # Red color
                cmds.select(stage_name)  # Select the stage in the outliner to refresh it
                cmds.select(clear=True)  # Clear selection to avoid confusion
                # Return the latest version path
                return Path(latest_version) / str(stage_name + ".usd")
            else:
                return None
    else:
        cmds.warning(f"USD stage '{stage_name}' does not exist in the scene. Not checking for updates.")
        return None


def _export_stage_reference_edits():
    """
    Export editMA files for all stage prims under the
    Characters, Props and Cameras scopes.

    This looks for pulled Maya references whose Pull_UfePath
    belongs to one of those scopes, selects each, and delegates
    the actual editMA export to the animation helper
    `_export_reference_edits_locally`.
    """
    refs = cmds.ls(type="transform") or []
    targets = []

    for ref in refs:
        ref_path = _is_mayaReference(ref)
        if not ref_path:
            continue
        ref_path_str = str(ref_path)
        if (
            "/Characters/" in ref_path_str
            or "/Props/" in ref_path_str
            or "/Cameras/" in ref_path_str
        ):
            targets.append(ref)

    if not targets:
        cmds.warning("No stage prims found under Characters, Props or Cameras scopes.")
        return

    for ref in targets:
        try:
            cmds.select(ref, r=True)
            _export_reference_edits_locally()
        except Exception as e:
            print(f"[SKIP] export reference edits for {ref}: {e}")

    cmds.select(clear=True)


def _update_usd_stage():
    """
    Update the USD stage with the latest usd stage file.
    """
    # 1) Check for a newer stage file first
    stage_path = check_for_stage_updates()
    if not stage_path:
        cmds.warning("No updated USD stage found.")
        return

    # stage name = base name of the stage path without extension
    stage_name = os.path.splitext(os.path.basename(stage_path))[0]

    if cmds.objExists(stage_name):
        print("Updating USD Stage:", stage_name)

        # 2) Cancel 'Edit as Maya' for all Characters / Props / Cameras prims
        #    using mayaUsdDiscardEdits on their Pull_UfePath, instead of
        #    deleting the pulled Maya transforms (which have locked attrs).
        refs = cmds.ls(type="transform") or []
        for ref in refs:
            ref_path = _is_mayaReference(ref)
            if not ref_path:
                continue
            ref_path_str = str(ref_path)
            if (
                "/Characters/" in ref_path_str
                or "/Props/" in ref_path_str
                or "/Cameras/" in ref_path_str
            ):
                try:
                    prim_path = str(ref_path)
                    prim_name = prim_path.rsplit("/", 1)[-1]
                    print(f"[CLEANUP] Discarding USD edits for: {ref} ({prim_name})")
                    mel.eval(f'mayaUsdDiscardEdits \"{prim_name}\";')
                except Exception as e:
                    print(f"[SKIP] Failed to discard USD edits for {ref}: {e}")

        # 3) Point the stage to the new USD file path (without the _stage suffix)
        new_stage_file_path = str(stage_path).replace("_stage", "")
        print("Setting new file path for USD stage:", new_stage_file_path)
        cmds.setAttr(f"{stage_name}.filePath", new_stage_file_path, type="string")

        # 4) Reset outliner color / feedback
        cmds.setAttr(f"{stage_name}.useOutlinerColor", False)  # Disable custom outliner color
        cmds.setAttr(f"{stage_name}.outlinerColor", 1, 1, 1, type="double3")  # White color
        cmds.select(stage_name)  # Select the stage in the outliner to refresh it
        cmds.select(clear=True)  # Clear selection to avoid confusion
        cmds.inViewMessage(amg="USD Stage updated and Maya edits cleared!", pos="midCenter", fade=True, alpha=.9)
