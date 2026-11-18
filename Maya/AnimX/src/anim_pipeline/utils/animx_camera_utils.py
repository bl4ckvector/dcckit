
import os
import maya.cmds as cmds
import maya.mel as mel


def _ensure_transform(node):
    """Return transform node for camera shape or transform input."""
    if not node:
        raise ValueError("No node supplied")
    if cmds.nodeType(node) == "transform":
        return node
    # shape -> parent transform
    parent = cmds.listRelatives(node, parent=True, fullPath=True)
    if parent:
        return parent[0]
    raise RuntimeError(f"Cannot resolve transform for node: {node}")


def _full_path(node):
    lst = cmds.ls(node, long=True)
    return lst[0] if lst else node


def _export_camera_attributes_to_json(camera_shape, attributes, json_path, 
                                    start_frame, end_frame, sample_by, verbose=True):
    """
    Export camera attributes to JSON file for attributes not supported by Alembic.
    
    Args:
        camera_shape (str): Camera shape node name
        attributes (list): List of attribute names to export
        json_path (str): Path to save JSON file
        start_frame (int): Start frame
        end_frame (int): End frame  
        sample_by (int): Sampling step
        verbose (bool): Print progress
    """
    import json
    
    # Ensure output directory exists
    out_dir = os.path.dirname(json_path)
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)
    
    # Initialize data structure
    attribute_data = {
        'camera_shape': camera_shape,
        'frame_range': {'start': start_frame, 'end': end_frame, 'sample_by': sample_by},
        'attributes': {attr: [] for attr in attributes}
    }
    
    if verbose:
        print(f"[camera_exporter] Exporting {len(attributes)} attributes over {end_frame - start_frame + 1} frames...")
    
    # Sample frames and collect attribute values
    current_time = cmds.currentTime(query=True)
    try:
        for frame in range(start_frame, end_frame + 1, sample_by):
            cmds.currentTime(frame)
            
            for attr in attributes:
                attr_path = f"{camera_shape}.{attr}"
                try:
                    value = cmds.getAttr(attr_path)
                    attribute_data['attributes'][attr].append({
                        'frame': frame,
                        'value': value
                    })
                except Exception as e:
                    if verbose:
                        print(f"[camera_exporter] Warning: Could not get {attr_path} at frame {frame}: {e}")
                    attribute_data['attributes'][attr].append({
                        'frame': frame,
                        'value': None,
                        'error': str(e)
                    })
    finally:
        # Restore original time
        cmds.currentTime(current_time)
    
    # Write JSON file
    try:
        with open(json_path, 'w') as f:
            json.dump(attribute_data, f, indent=2)
        if verbose:
            print(f"[camera_exporter] Successfully exported camera attributes to: {json_path}")
    except Exception as e:
        if verbose:
            print(f"[camera_exporter] Error writing JSON file: {e}")
        raise


def export_animated_camera_to_abc(camera, abc_path,
                                  start_frame=None, end_frame=None,
                                  sample_by=1, verbose=True):
    """
    Export animated camera to Alembic (.abc), baking transforms into a temporary camera.

    Args:
        camera (str): camera transform name or camera shape name.
        abc_path (str): absolute file path to write .abc (directory will be created if needed).
        start_frame (int|None): start frame; if None uses playbackOptions -min.
        end_frame (int|None): end frame; if None uses playbackOptions -max.
        sample_by (int): sampling step (1 == every frame).
        verbose (bool): print progress.

    Returns:
        str: path to exported Alembic file.

    Notes:
        - This approach creates a fresh Maya camera, constrains it to the original camera,
          copies and bakes camera shape attributes, bakes the fresh camera transforms, 
          exports the fresh camera, then deletes it.
        - Works when camera is inside offset groups and constrained by rig controls.
        - Avoids issues with custom attributes, locks, or complex settings on the original camera.
        - Exports transform animation and Alembic-supported camera attributes to .abc file.
        - Exports unsupported camera attributes (fStop, focusDistance, etc.) to separate JSON file.
        - JSON file is saved as: {abc_path}_camera_attrs.json
    """
    # resolve camera transform
    cam_tr = _ensure_transform(camera)
    cam_tr_long = _full_path(cam_tr)

    # resolve frames
    if start_frame is None:
        start_frame = int(cmds.playbackOptions(q=True, minTime=True))
    if end_frame is None:
        end_frame = int(cmds.playbackOptions(q=True, maxTime=True))

    # ensure output dir
    out_dir = os.path.dirname(abc_path)
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    if verbose:
        print(f"[camera_exporter] Camera: {cam_tr_long}")
        print(f"[camera_exporter] Frame range: {start_frame} -> {end_frame}, sampleBy={sample_by}")
        print(f"[camera_exporter] Export path: {abc_path}")

    # 1) Create a fresh Maya camera for export
    # This avoids issues with custom attributes, complex settings, or locks on the original camera
    temp_cam_name = cam_tr + "_ABC_TMP"
    temp_cam = cmds.camera(name=temp_cam_name)[0]  # camera() returns [transform, shape]
    temp_cam_long = _full_path(temp_cam)

    if verbose:
        print(f"[camera_exporter] Created fresh camera: {temp_cam_long}")

    try:
        # 2) Get camera shape nodes for attribute copying
        orig_cam_shape = cmds.listRelatives(cam_tr_long, shapes=True, fullPath=True)
        temp_cam_shape = cmds.listRelatives(temp_cam_long, shapes=True, fullPath=True)
        
        if not orig_cam_shape or not temp_cam_shape:
            raise RuntimeError("Could not find camera shape nodes")
        
        orig_cam_shape = orig_cam_shape[0]
        temp_cam_shape = temp_cam_shape[0]
        
        # 3) Copy camera shape attributes from original to temp camera
        # Alembic supports limited camera attributes, so we'll handle them in two groups:
        # - Alembic-supported attributes (exported via -attr flag)
        # - Unsupported attributes (exported as separate JSON file)
        
        # Attributes that Alembic natively supports
        alembic_supported_attrs = [
            'focalLength', 'lensSqueezeRatio', 'horizontalFilmAperture', 
            'verticalFilmAperture', 'horizontalFilmOffset', 'verticalFilmOffset'
        ]
        
        # Additional camera attributes that may not be supported by Alembic
        additional_camera_attrs = [
            'nearClipPlane', 'farClipPlane', 'fStop', 'focusDistance',
            'shutterAngle', 'cameraScale'
        ]
        
        # Combine all attributes for copying
        camera_attrs = alembic_supported_attrs + additional_camera_attrs
        
        # Copy current values and create connections for animated attributes
        animated_alembic_attrs = []
        animated_additional_attrs = []
        
        for attr in camera_attrs:
            orig_attr = f"{orig_cam_shape}.{attr}"
            temp_attr = f"{temp_cam_shape}.{attr}"
            
            if cmds.objExists(orig_attr):
                # Check if attribute is animated (has connections or keyframes)
                if cmds.listConnections(orig_attr, source=True, destination=False) or cmds.keyframe(orig_attr, query=True):
                    # Categorize animated attributes
                    if attr in alembic_supported_attrs:
                        animated_alembic_attrs.append(attr)
                    else:
                        animated_additional_attrs.append(attr)
                    
                    # Create connection to copy animation
                    try:
                        cmds.connectAttr(orig_attr, temp_attr, force=True)
                    except Exception as e:
                        if verbose:
                            print(f"[camera_exporter] Warning: Could not connect {attr}: {e}")
                        # Fallback: copy current value
                        try:
                            val = cmds.getAttr(orig_attr)
                            cmds.setAttr(temp_attr, val)
                        except Exception:
                            pass
                else:
                    # Just copy current value for non-animated attributes
                    try:
                        val = cmds.getAttr(orig_attr)
                        cmds.setAttr(temp_attr, val)
                    except Exception:
                        pass
        
        if verbose:
            if animated_alembic_attrs:
                print(f"[camera_exporter] Connected Alembic-supported animated attributes: {animated_alembic_attrs}")
            if animated_additional_attrs:
                print(f"[camera_exporter] Connected additional animated attributes: {animated_additional_attrs}")
        
        # 4) Create a parentConstraint so the fresh camera follows the original exactly
        # maintainOffset=False to match world transforms
        pc = cmds.parentConstraint(cam_tr_long, temp_cam_long, maintainOffset=False)[0]
        # ensure scale follows as well if needed (scaleConstraint)
        sc = None
        try:
            sc = cmds.scaleConstraint(cam_tr_long, temp_cam_long, maintainOffset=False)[0]
        except Exception:
            sc = None

        if verbose:
            print(f"[camera_exporter] Constraints created: parentConstraint={pc}, scaleConstraint={sc}")

        # 5) Bake the fresh camera transforms and shape attributes over the time range
        # Bake translate/rotate/scale on the temp camera transform
        if verbose:
            print("[camera_exporter] Baking animation onto fresh camera...")

        # Bake transform attributes
        cmds.bakeResults(temp_cam_long,
                         simulation=True,
                         time=(start_frame, end_frame),
                         sampleBy=sample_by,
                         preserveOutsideKeys=True,
                         sparseAnimCurveBake=False,
                         disableImplicitControl=True)
        
        # Bake camera shape attributes if any were animated
        all_animated_attrs = animated_alembic_attrs + animated_additional_attrs
        if all_animated_attrs:
            if verbose:
                print(f"[camera_exporter] Baking camera shape attributes: {all_animated_attrs}")
            
            # Build list of full attribute paths for baking
            shape_attrs_to_bake = [f"{temp_cam_shape}.{attr}" for attr in all_animated_attrs]
            
            cmds.bakeResults(shape_attrs_to_bake,
                             simulation=True,
                             time=(start_frame, end_frame),
                             sampleBy=sample_by,
                             preserveOutsideKeys=True,
                             sparseAnimCurveBake=False,
                             disableImplicitControl=True)

        if verbose:
            print("[camera_exporter] Baking complete.")

        # 6) Remove constraints from fresh camera so it has baked keys only
        if pc and cmds.objExists(pc):
            cmds.delete(pc)
        if sc and sc != pc and cmds.objExists(sc):
            cmds.delete(sc)

        # 7) Ensure fresh camera is parented to world (root), so exported transform is world transform
        try:
            cmds.parent(temp_cam_long, world=True)
        except Exception:
            # ignore if already world
            pass

        # 8) Export additional camera attributes to JSON file (for unsupported Alembic attributes)
        if animated_additional_attrs:
            json_path = abc_path.replace('.abc', '_camera_attrs.json')
            if verbose:
                print(f"[camera_exporter] Exporting additional camera attributes to: {json_path}")
            
            # Export additional attributes to JSON
            _export_camera_attributes_to_json(temp_cam_shape, animated_additional_attrs, 
                                            json_path, start_frame, end_frame, sample_by, verbose)
        
        # 9) Use AbcExport to export the fresh camera transform and supported shape attributes
        # construct the job string. Use -frameRange, -root, -file, and -attr if needed.
        root_arg = temp_cam_long
        
        # Build attribute list for export (only include Alembic-supported attributes)
        attr_args = ""
        if animated_alembic_attrs:
            # Add only Alembic-supported camera shape attributes to export
            shape_attrs = [f"{temp_cam_shape}.{attr}" for attr in animated_alembic_attrs]
            attr_list = " ".join(shape_attrs)
            attr_args = f" -attr {attr_list}"
        
        job = "-frameRange {start} {end} -step {step} -root {root} -file \"{file}\"{attrs}".format(
            start=int(start_frame),
            end=int(end_frame),
            step=float(sample_by),
            root=root_arg,
            file=abc_path.replace("\\", "/"),
            attrs=attr_args
        )

        if verbose:
            print(f"[camera_exporter] AbcExport job: {job}")

        # call AbcExport (Maya native command)
        # On some Maya installs you may need to call mel.eval('AbcExport -j "...";')
        # but cmds.AbcExport is available in Maya as a command:
        cmds.AbcExport(j=job)

        if verbose:
            print(f"[camera_exporter] Exported Alembic to: {abc_path}")

    finally:
        # 10) cleanup temporarily created camera
        if cmds.objExists(temp_cam_long):
            try:
                cmds.delete(temp_cam_long)
            except Exception:
                # attempt to remove children then delete
                children = cmds.listRelatives(temp_cam_long, allDescendents=True, fullPath=True) or []
                for c in children:
                    try:
                        cmds.delete(c)
                    except Exception:
                        pass
                try:
                    cmds.delete(temp_cam_long)
                except Exception:
                    pass

    return abc_path


# Small helper CLI usage example:
if __name__ == "__main__":
    # Example usage inside Maya script editor:
    # python("from camera_exporter import export_animated_camera_to_abc; export_animated_camera_to_abc('camera1', 'C:/tmp/cam.abc')")
    cam = cmds.ls(selection=True, transforms=True)
    if cam:
        default_out = os.path.expanduser("~/camera_export.abc").replace("\\", "/")
        export_animated_camera_to_abc(cam[0], default_out)
    else:
        print("Select the camera transform to export then run this script.")
