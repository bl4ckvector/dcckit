"""
animx_transfer_anim_to_rig.py

AnimX Animation Transfer Tool - Core Logic
Transfer animation from a source transform to a target rig control using constraints and baking.

Usage example:
    from animx_transfer_anim_to_rig import transfer_animation_to_rig
    transfer_animation_to_rig(
        source="helmet_match_geo",                    # the animated source transform
        target="global_CTRL",                        # the rig control to animate
        frame_range=(101, 140),
        sample_rate=1,
        constraint_type="parent",                     # "parent" | "pointorient" | "point" | "orient"
        keep_temp=False                               # if True, keep temp nodes for debugging
    )

Notes:
 - Works inside Maya with maya.cmds.
 - Simple constraint-based approach: constrain target to source, bake, remove constraint.
 - Bakes world transforms onto the target control.
"""

from maya import cmds
import traceback

def transfer_animation_to_rig(
        source,
        target,
        frame_range,
        sample_rate=1,
        constraint_type="parent",
        keep_temp=False
    ):
    """
    Transfer animation from 'source' transform to 'target' control.

    :param source: string, source animated transform node
    :param target: string, target rig control transform name
    :param frame_range: tuple (start, end)
    :param sample_rate: int, sample step when baking
    :param constraint_type: "parent" | "pointorient" | "point" | "orient"
    :param keep_temp: if True, do not delete temporary constraint nodes
    :returns: dict with keys: 'ok', 'errors', 'constraint_nodes'
    """
    result = {
        "ok": False,
        "errors": [],
        "constraint_nodes": []
    }

    # Validate inputs
    if not cmds.objExists(source):
        result["errors"].append(f"Source node does not exist: {source}")
        return result
    
    if not cmds.objExists(target):
        result["errors"].append(f"Target node does not exist: {target}")
        return result

    start, end = int(frame_range[0]), int(frame_range[1])
    
    # Store original state
    original_selection = cmds.ls(selection=True)
    original_time = cmds.currentTime(query=True)

    try:
        # Create constraint from source to target
        constraint_nodes = []
        
        if constraint_type == "parent":
            constraint = cmds.parentConstraint(source, target, maintainOffset=False)
            if constraint:
                constraint_nodes.extend(constraint if isinstance(constraint, (list, tuple)) else [constraint])
        
        elif constraint_type == "pointorient":
            point_constraint = cmds.pointConstraint(source, target, maintainOffset=False)
            orient_constraint = cmds.orientConstraint(source, target, maintainOffset=False)
            if point_constraint:
                constraint_nodes.append(point_constraint)
            if orient_constraint:
                constraint_nodes.append(orient_constraint)
        
        elif constraint_type == "point":
            constraint = cmds.pointConstraint(source, target, maintainOffset=False)
            if constraint:
                constraint_nodes.append(constraint)
        
        elif constraint_type == "orient":
            constraint = cmds.orientConstraint(source, target, maintainOffset=False)
            if constraint:
                constraint_nodes.append(constraint)
        
        else:
            result["errors"].append(f"Unknown constraint type: {constraint_type}")
            return result

        if not constraint_nodes:
            result["errors"].append("Failed to create constraint")
            return result

        result["constraint_nodes"] = constraint_nodes

        # Bake animation on the target control
        bake_attrs = ['translateX','translateY','translateZ',
                      'rotateX','rotateY','rotateZ',
                      'scaleX','scaleY','scaleZ']
        
        cmds.refresh(suspend=True)
        try:
            cmds.bakeResults(
                target,
                t=(start, end),
                sampleBy=sample_rate,
                attribute=bake_attrs,
                simulation=True,
                preserveOutsideKeys=True,
                sparseAnimCurveBake=False,
                removeBakedAttributeFromLayer=False,
                bakeOnOverrideLayer=False
            )
        finally:
            cmds.refresh(suspend=False)

        # Remove constraints
        if not keep_temp:
            for constraint in constraint_nodes:
                try:
                    if cmds.objExists(constraint):
                        cmds.delete(constraint)
                except Exception:
                    pass
            result["constraint_nodes"] = []

        result["ok"] = True
        
        # Restore original state
        if original_selection:
            try:
                cmds.select(original_selection, replace=True)
            except Exception:
                pass
        cmds.currentTime(original_time, edit=True)
        
        return result

    except Exception as exc:
        tb = traceback.format_exc()
        result["errors"].append(str(exc))
        result["errors"].append(tb)
        
        # Try to restore state
        try:
            if original_selection:
                cmds.select(original_selection, replace=True)
            cmds.currentTime(original_time, edit=True)
        except Exception:
            pass
        
        return result

