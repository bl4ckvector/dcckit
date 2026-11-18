"""
BSpirit Corrective Shape Tool
Integrates the BSpirit corrective shape workflow into RigX for creating corrective blend shapes.

Usage:
    1. Select the sculpted mesh
    2. Shift+Select the skinned mesh
    3. Click "Create Corrective Shape"
    
    Alternatively:
    1. Select specific vertices on the sculpted mesh
    2. Select the skinned mesh
    3. The tool will only process those vertices
"""

import maya.cmds as cmds


def bspirit_corrective_shape_vector_move(tweak_vertex_name, base_model_vertex_name,
                                        world_pos_x, world_pos_y, world_pos_z,
                                        target_pos_x, target_pos_y, target_pos_z,
                                        rel_pos_x, rel_pos_y, rel_pos_z):
    """
    Calculate and apply vertex position adjustments using matrix solving.
    
    Args:
        tweak_vertex_name: Full path to tweak node vertex
        base_model_vertex_name: Full path to base model vertex
        world_pos_x, world_pos_y, world_pos_z: World position of base vertex
        target_pos_x, target_pos_y, target_pos_z: Target position offset
        rel_pos_x, rel_pos_y, rel_pos_z: Relative position on deformed mesh
    """
    # Build transformation matrix by testing each axis
    temp_pos = [0, 0, 0]
    matrix = [0] * 12
    
    # Test X axis
    cmds.setAttr(f"{tweak_vertex_name}].xVertex", rel_pos_x + 1)
    temp_pos = cmds.pointPosition(base_model_vertex_name, world=True)
    matrix[0] = temp_pos[0] - world_pos_x
    matrix[4] = temp_pos[1] - world_pos_y
    matrix[8] = temp_pos[2] - world_pos_z
    matrix[3] = target_pos_x
    
    # Test Y axis
    cmds.setAttr(f"{tweak_vertex_name}].xVertex", rel_pos_x)
    cmds.setAttr(f"{tweak_vertex_name}].yVertex", rel_pos_y + 1)
    temp_pos = cmds.pointPosition(base_model_vertex_name, world=True)
    matrix[1] = temp_pos[0] - world_pos_x
    matrix[5] = temp_pos[1] - world_pos_y
    matrix[9] = temp_pos[2] - world_pos_z
    matrix[7] = target_pos_y
    
    # Test Z axis
    cmds.setAttr(f"{tweak_vertex_name}].yVertex", rel_pos_y)
    cmds.setAttr(f"{tweak_vertex_name}].zVertex", rel_pos_z + 1)
    temp_pos = cmds.pointPosition(base_model_vertex_name, world=True)
    matrix[2] = temp_pos[0] - world_pos_x
    matrix[6] = temp_pos[1] - world_pos_y
    matrix[10] = temp_pos[2] - world_pos_z
    matrix[11] = target_pos_z
    
    # Calculate determinant (3x3 submatrix)
    denominator = (
        matrix[0] * (matrix[5] * matrix[10] - matrix[6] * matrix[9]) -
        matrix[1] * (matrix[4] * matrix[10] - matrix[6] * matrix[8]) +
        matrix[2] * (matrix[4] * matrix[9] - matrix[5] * matrix[8])
    )
    
    # Solve using Cramer's rule if non-singular
    if abs(denominator) > 1e-10:
        result_x = (
            (matrix[3] * (matrix[5] * matrix[10] - matrix[6] * matrix[9]) -
             matrix[1] * (matrix[7] * matrix[10] - matrix[6] * matrix[11]) +
             matrix[2] * (matrix[7] * matrix[9] - matrix[5] * matrix[11])) / denominator
        )
        
        result_y = (
            (matrix[0] * (matrix[7] * matrix[10] - matrix[6] * matrix[11]) -
             matrix[3] * (matrix[4] * matrix[10] - matrix[6] * matrix[8]) +
             matrix[2] * (matrix[4] * matrix[11] - matrix[7] * matrix[8])) / denominator
        )
        
        result_z = (
            (matrix[0] * (matrix[5] * matrix[11] - matrix[7] * matrix[9]) -
             matrix[1] * (matrix[4] * matrix[11] - matrix[7] * matrix[8]) +
             matrix[3] * (matrix[4] * matrix[9] - matrix[5] * matrix[8])) / denominator
        )
        
        # Apply calculated offset
        cmds.setAttr(f"{tweak_vertex_name}].xVertex", rel_pos_x + result_x)
        cmds.setAttr(f"{tweak_vertex_name}].yVertex", rel_pos_y + result_y)
        cmds.setAttr(f"{tweak_vertex_name}].zVertex", rel_pos_z + result_z)


def bspirit_corrective_shape_position(blend_shape_vertex_name, base_model_vertex_name,
                                     offset_x, offset_y, offset_z):
    """
    Calculate corrective shape position data.
    
    Args:
        blend_shape_vertex_name: Full path to sculpted mesh vertex
        base_model_vertex_name: Full path to base mesh vertex
        offset_x, offset_y, offset_z: Transform offset between meshes
        
    Returns:
        List with position data if vertex has sufficient movement, else [-1.0]
    """
    # Get world positions
    target_pos = list(cmds.pointPosition(blend_shape_vertex_name, world=True))
    pos = list(cmds.pointPosition(base_model_vertex_name, world=True))
    rel_vertex_pos = list(cmds.getAttr(base_model_vertex_name))
    
    # Calculate offset from base mesh
    target_pos[0] -= (pos[0] + offset_x)
    target_pos[1] -= (pos[1] + offset_y)
    target_pos[2] -= (pos[2] + offset_z)
    
    # Only return if movement is significant (> 0.001 threshold)
    threshold = 0.001
    if abs(target_pos[0]) > threshold or abs(target_pos[1]) > threshold or abs(target_pos[2]) > threshold:
        return [1.0, pos[0], pos[1], pos[2], 
                target_pos[0], target_pos[1], target_pos[2],
                rel_vertex_pos[0], rel_vertex_pos[1], rel_vertex_pos[2]]
    else:
        return [-1.0]


def run_bs_corrective_shape():
    """
    Main BSpirit corrective shape creation tool.
    
    Selection modes:
    - Mode 1: Select vertices on sculpted mesh + shift-select skinned mesh
    - Mode 2: Select sculpted mesh + skinned mesh (process all vertices)
    
    Returns:
        bool: True if successful, False otherwise
    """
    # Get selected items
    selected_vertices = cmds.filterExpand(sm=31) or []
    selected_items = cmds.ls(selection=True, long=True) or []
    selected_meshes = cmds.filterExpand(sm=12) or []
    
    vertex_count = len(selected_vertices)
    item_count = len(selected_items)
    mesh_count = len(selected_meshes)
    
    # Determine selection mode
    base_model = None
    blend_shape = None
    vertex_numbers = []
    selection_valid = False
    
    if vertex_count > 0 and mesh_count == 1:
        # Mode 1: Vertices selected
        selection_valid = True
        base_model = selected_items[-1]
        
        # Extract mesh name from first vertex
        blend_shape = selected_vertices[0].split("[")[0]
        
        # Extract vertex numbers
        for vertex_path in selected_vertices:
            parts = vertex_path.split("[")
            vertex_num_str = parts[1].rstrip("]")
            vertex_numbers.append(int(vertex_num_str))
            
    elif mesh_count == 2 and item_count == 2:
        # Mode 2: Two meshes selected
        blend_shape = selected_items[0]
        base_model = selected_items[1]
        selection_valid = True
    
    if not selection_valid:
        cmds.confirmDialog(
            title="Error",
            message="Wrong selection!\n\nMode 1: Select vertices on sculpted mesh, then Shift+click skinned mesh\nMode 2: Select sculpted mesh, then Shift+click skinned mesh",
            button="OK"
        )
        return False
    
    # Find tweak node and skin cluster
    tweak_node = None
    skin_clusters = []
    
    base_history = cmds.listHistory(base_model, pruneDagObjects=True)
    for node in base_history:
        node_type = cmds.nodeType(node)
        if node_type == "tweak":
            tweak_node = node
        elif node_type == "skinCluster":
            skin_clusters.append(node)
    
    if not tweak_node or not skin_clusters:
        cmds.confirmDialog(
            title="Error",
            message="No skinCluster or tweak node found!",
            button="OK"
        )
        return False
    
    # Get vertex counts and validate
    base_vertex_count = cmds.polyEvaluate(base_model, vertex=True)
    blend_vertex_count = cmds.polyEvaluate(blend_shape, vertex=True)
    
    if base_vertex_count != blend_vertex_count:
        cmds.confirmDialog(
            title="Error",
            message="Vertex count mismatch!",
            button="OK"
        )
        return False
    
    # Get transform offsets
    base_offset = cmds.getAttr(f"{base_model}.translate")[0]
    blend_offset = cmds.getAttr(f"{blend_shape}.translate")[0]
    
    offset = [
        blend_offset[0] - base_offset[0],
        blend_offset[1] - base_offset[1],
        blend_offset[2] - base_offset[2]
    ]
    
    # If no specific vertices selected, process all
    if not vertex_numbers:
        vertex_numbers = list(range(base_vertex_count))
    
    # Calculate positions for all vertices
    vertex_names = []
    tweak_vertices = []
    abs_positions = []
    target_positions = []
    rel_positions = []
    
    total_vertices = len(vertex_numbers)
    
    cmds.progressWindow(
        title="BSpirit Corrective Shape",
        progress=0,
        status="Calculating",
        isInterruptable=True,
        min=0,
        max=100
    )
    
    try:
        for i, v_num in enumerate(vertex_numbers):
            if cmds.progressWindow(query=True, isCancelled=True):
                cmds.progressWindow(endProgress=True)
                cmds.confirmDialog(title="Aborted", message="Aborted!", button="OK")
                return False
            
            progress = int(20.0 * i / total_vertices)
            cmds.progressWindow(edit=True, progress=progress)
            
            vertex_appendix = f".vtx[{v_num}]"
            
            position_array = bspirit_corrective_shape_position(
                f"{blend_shape}{vertex_appendix}",
                f"{base_model}{vertex_appendix}",
                offset[0], offset[1], offset[2]
            )
            
            if position_array[0] == 1:  # Vertex has significant movement
                idx = len(vertex_names)
                vertex_names.append(f"{base_model}{vertex_appendix}")
                tweak_vertices.append(f"{tweak_node}.vlist[0].vertex[{v_num}]")
                
                abs_positions.extend([position_array[1], position_array[2], position_array[3]])
                target_positions.extend([position_array[4], position_array[5], position_array[6]])
                rel_positions.extend([position_array[7], position_array[8], position_array[9]])
        
        v_count = len(vertex_names)
        if v_count == 0:
            cmds.progressWindow(endProgress=True)
            cmds.confirmDialog(title="Error", message="Nothing to move!", button="OK")
            return False
        
        # Move vertices
        cmds.progressWindow(edit=True, status=f"Moving {v_count} vertices")
        
        for i in range(v_count):
            if cmds.progressWindow(query=True, isCancelled=True):
                cmds.progressWindow(endProgress=True)
                cmds.confirmDialog(title="Aborted", message="Aborted!", button="OK")
                return False
            
            progress = int(20 + 60 * i / v_count)
            cmds.progressWindow(edit=True, progress=progress)
            
            bspirit_corrective_shape_vector_move(
                tweak_vertices[i],
                vertex_names[i],
                abs_positions[i*3], abs_positions[i*3+1], abs_positions[i*3+2],
                target_positions[i*3], target_positions[i*3+1], target_positions[i*3+2],
                rel_positions[i*3], rel_positions[i*3+1], rel_positions[i*3+2]
            )
        
        # Disable deformers temporarily and duplicate
        cmds.progressWindow(edit=True, status="Creating blend shape", progress=80)
        
        all_inputs = cmds.listHistory(base_model, pruneDagObjects=True)
        for node in all_inputs:
            node_type = cmds.nodeType(node)
            if node_type in ["skinCluster", "blendShape"]:
                cmds.setAttr(f"{node}.nodeState", 1)  # Disable
        
        # Duplicate base model to create blend shape target
        blend_duplicate = cmds.duplicate(base_model, renameChildren=True, returnRootsOnly=True)
        
        # Unlock transform attributes
        attrs = [".tx", ".ty", ".tz", ".rx", ".ry", ".rz", ".sx", ".sy", ".sz"]
        for attr in attrs:
            cmds.setAttr(f"{blend_duplicate[0]}{attr}", lock=False)
        
        # Reset tweak values to relative positions
        for i in range(v_count):
            cmds.setAttr(f"{tweak_vertices[i]}].xVertex", rel_positions[i*3])
            cmds.setAttr(f"{tweak_vertices[i]}].yVertex", rel_positions[i*3+1])
            cmds.setAttr(f"{tweak_vertices[i]}].zVertex", rel_positions[i*3+2])
        
        # Re-enable deformers
        for node in all_inputs:
            node_type = cmds.nodeType(node)
            if node_type in ["skinCluster", "blendShape"]:
                cmds.setAttr(f"{node}.nodeState", 0)  # Enable
        
        cmds.select(blend_duplicate[0])
        cmds.progressWindow(endProgress=True)
        
        cmds.confirmDialog(
            title="Success",
            message=f"Corrective shape created successfully!\n{v_count} vertices processed.",
            button="OK"
        )
        return True
        
    except Exception as e:
        cmds.progressWindow(endProgress=True)
        cmds.confirmDialog(title="Error", message=f"Error: {str(e)}", button="OK")
        return False
