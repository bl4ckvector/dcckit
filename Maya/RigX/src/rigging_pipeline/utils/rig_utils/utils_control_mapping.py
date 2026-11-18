"""
Shared Control Mapping Functions
Consolidated control mapping operations used across multiple tools
"""

import maya.cmds as cmds


def add_control_mapping_attribute(control, mapping_value):
    """
    Add or update controlMapping attribute on a control.
    
    Args:
        control (str): Name of the control object
        mapping_value (str): Value to set for controlMapping attribute
    
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        if not cmds.objExists(control):
            cmds.warning(f"Control '{control}' does not exist")
            return False
        
        # Check if controlMapping attribute exists
        if not cmds.attributeQuery("controlMapping", node=control, exists=True):
            # Create the attribute
            cmds.addAttr(control, longName="controlMapping", dataType="string")
        else:
            # Unlock if it's locked
            try:
                if cmds.getAttr(f"{control}.controlMapping", lock=True):
                    cmds.setAttr(f"{control}.controlMapping", lock=False)
            except Exception:
                pass
        
        # Set the value
        cmds.setAttr(f"{control}.controlMapping", str(mapping_value), type="string")
        
        # Lock and hide the attribute
        cmds.setAttr(f"{control}.controlMapping", lock=True, keyable=False, channelBox=False)
        
        return True
        
    except Exception as e:
        cmds.warning(f"Error adding controlMapping to '{control}': {e}")
        return False


def get_control_mapping_value(control):
    """
    Get the controlMapping value from a control.
    
    Args:
        control (str): Name of the control object
    
    Returns:
        str: The controlMapping value, or None if not found
    """
    try:
        if not cmds.objExists(control):
            return None
        
        if not cmds.attributeQuery("controlMapping", node=control, exists=True):
            return None
        
        mapping_value = cmds.getAttr(f"{control}.controlMapping")
        return str(mapping_value) if mapping_value else None
        
    except Exception as e:
        cmds.warning(f"Error reading controlMapping from '{control}': {e}")
        return None


def add_metadata_to_global_controls(global_controls, use_selection_order=True):
    """
    Add controlMapping metadata to global controls based on selection order or sequential numbering.
    
    Args:
        global_controls (list): List of control names to add metadata to
        use_selection_order (bool): If True, use current selection order. If False, use sequential numbering.
    
    Returns:
        int: Number of controls that were successfully updated
    """
    try:
        current_selection = cmds.ls(selection=True) or []
        selection_order_map = {}
        
        if use_selection_order and current_selection:
            # Map controls to their selection order
            for index, selected_item in enumerate(current_selection, start=1):
                for control in global_controls:
                    control_short = control.split('|')[-1].split(':')[-1]
                    selected_short = selected_item.split('|')[-1].split(':')[-1]
                    
                    if control == selected_item or control_short == selected_short:
                        if control not in selection_order_map:
                            selection_order_map[control] = index
        
        updated_count = 0
        for index, control in enumerate(global_controls, start=1):
            if not cmds.objExists(control):
                cmds.warning(f"Control '{control}' does not exist, skipping.")
                continue
            
            # Determine mapping value
            if control in selection_order_map:
                mapping_value = selection_order_map[control]
            elif use_selection_order:
                # Control not in selection, skip it
                print(f"Control '{control}' not found in current selection, skipping.")
                continue
            else:
                # Use sequential numbering
                mapping_value = index
            
            # Check if metadata already exists
            existing_mapping = get_control_mapping_value(control)
            if existing_mapping:
                print(f"Metadata already exists for: {control} (value: {existing_mapping}), skipping.")
                continue
            
            # Add the metadata
            if add_control_mapping_attribute(control, mapping_value):
                print(f"Set controlMapping to '{mapping_value}' for control '{control}'")
                updated_count += 1
        
        return updated_count
        
    except Exception as e:
        cmds.error(f"Error adding metadata to global controls: {str(e)}")
        return 0
