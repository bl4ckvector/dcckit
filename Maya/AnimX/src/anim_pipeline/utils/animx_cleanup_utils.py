import maya.cmds as cmds
import maya.mel as mel


def _ensure_transform(node):
    """Return transform node for shape or transform input."""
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
    """Get full path of a node."""
    lst = cmds.ls(node, long=True)
    return lst[0] if lst else node


def transfer_custom_attributes(source_transform, target_transform, 
                             attributes=None, copy_connections=True, 
                             copy_animations=True, verbose=True):
    """
    Transfer custom attributes from one transform to another.
    
    Args:
        source_transform (str): Source transform node name
        target_transform (str): Target transform node name
        attributes (list, optional): List of specific attributes to transfer. 
                                   If None, transfers all custom attributes.
        copy_connections (bool): Whether to copy incoming connections
        copy_animations (bool): Whether to copy animation curves
        verbose (bool): Print progress information
        
    Returns:
        list: List of successfully transferred attributes
        
    Raises:
        ValueError: If source or target nodes don't exist
        RuntimeError: If nodes are not transforms or transfer fails
    """
    # Validate and resolve transforms
    source_transform = _ensure_transform(source_transform)
    target_transform = _ensure_transform(target_transform)
    
    source_transform = _full_path(source_transform)
    target_transform = _full_path(target_transform)
    
    if not cmds.objExists(source_transform):
        raise ValueError(f"Source transform does not exist: {source_transform}")
    if not cmds.objExists(target_transform):
        raise ValueError(f"Target transform does not exist: {target_transform}")
    
    if verbose:
        print(f"Transferring custom attributes from {source_transform} to {target_transform}")
    
    # Get all custom attributes from source
    if attributes is None:
        # Get all user-defined attributes (custom attributes)
        all_attrs = cmds.listAttr(source_transform, userDefined=True) or []
        # Filter out system attributes that shouldn't be transferred
        system_attrs = ['message', 'caching', 'isHistoricallyInteresting', 'nodeState']
        attributes = [attr for attr in all_attrs if attr not in system_attrs]
    
    if not attributes:
        if verbose:
            print("No custom attributes found to transfer")
        return []
    
    transferred_attrs = []
    
    for attr in attributes:
        try:
            source_attr = f"{source_transform}.{attr}"
            target_attr = f"{target_transform}.{attr}"
            
            # Check if source attribute exists
            if not cmds.objExists(source_attr):
                if verbose:
                    print(f"Warning: Source attribute does not exist: {source_attr}")
                continue
            
            # Get attribute information
            attr_type = cmds.getAttr(source_attr, type=True)
            is_keyable = cmds.getAttr(source_attr, keyable=True)
            is_locked = cmds.getAttr(source_attr, lock=True)
            is_in_channel_box = cmds.getAttr(source_attr, channelBox=True)
            
            # Check if target attribute already exists
            if cmds.objExists(target_attr):
                if verbose:
                    print(f"Warning: Target attribute already exists: {target_attr}")
                continue
            
            # Create the attribute on target
            if attr_type == 'string':
                cmds.addAttr(target_transform, longName=attr, dataType='string', keyable=False)
            elif attr_type == 'bool':
                cmds.addAttr(target_transform, longName=attr, attributeType='bool', keyable=False)
            elif attr_type == 'int':
                cmds.addAttr(target_transform, longName=attr, attributeType='long', keyable=False)
            elif attr_type == 'float':
                cmds.addAttr(target_transform, longName=attr, attributeType='double', keyable=False)
            elif attr_type == 'enum':
                enum_names = cmds.attributeQuery(attr, node=source_transform, listEnum=True)[0]
                cmds.addAttr(target_transform, longName=attr, attributeType='enum', enumName=enum_names, keyable=False)
            elif attr_type == 'double3':
                # Handle compound attributes (like color)
                cmds.addAttr(target_transform, longName=attr, attributeType='double3', keyable=False)
                cmds.addAttr(target_transform, longName=f"{attr}R", attributeType='double', parent=attr, keyable=False)
                cmds.addAttr(target_transform, longName=f"{attr}G", attributeType='double', parent=attr, keyable=False)
                cmds.addAttr(target_transform, longName=f"{attr}B", attributeType='double', parent=attr, keyable=False)
            else:
                # Generic fallback
                cmds.addAttr(target_transform, longName=attr, attributeType='double', keyable=False)
            
            if is_keyable:
            # Set keyable, channelBox, and locked states to match source
                cmds.setAttr(target_attr, keyable=is_keyable)
            else:
                cmds.setAttr(target_attr, keyable=False)
            if is_in_channel_box:
                # Use MEL command for channelBox as it's more reliable
                mel.eval(f"setAttr -cb true {target_attr};")
            if is_locked:
                cmds.setAttr(target_attr, lock=True)
            
            # Debug: Verify the states were set correctly
            if verbose:
                final_keyable = cmds.getAttr(target_attr, keyable=True)
                final_channel_box = cmds.getAttr(target_attr, channelBox=True)
                print(f"  Final states for {attr}: keyable={final_keyable}, channelBox={final_channel_box}")
            
            # Copy attribute value
            if attr_type == 'string':
                value = cmds.getAttr(source_attr)
                cmds.setAttr(target_attr, value, type='string')
            elif attr_type == 'double3':
                # Copy compound attribute values
                for component in ['R', 'G', 'B']:
                    source_comp = f"{source_transform}.{attr}{component}"
                    target_comp = f"{target_transform}.{attr}{component}"
                    if cmds.objExists(source_comp):
                        value = cmds.getAttr(source_comp)
                        cmds.setAttr(target_comp, value)
            else:
                value = cmds.getAttr(source_attr)
                cmds.setAttr(target_attr, value)
            
            # Copy incoming connections if requested
            if copy_connections:
                # Get connections where source_attr is the destination (incoming connections)
                incoming_connections = cmds.listConnections(source_attr, source=True, destination=False, plugs=True)
                if incoming_connections:
                    for source_connection in incoming_connections:
                        try:
                            cmds.connectAttr(source_connection, target_attr, force=True)
                            if verbose:
                                print(f"  Connected: {source_connection} -> {target_attr}")
                        except Exception as e:
                            if verbose:
                                print(f"  Warning: Failed to connect {source_connection} -> {target_attr}: {e}")
                
                # Also copy outgoing connections (where source_attr is the source)
                outgoing_connections = cmds.listConnections(source_attr, source=False, destination=True, plugs=True)
                if outgoing_connections:
                    for dest_connection in outgoing_connections:
                        try:
                            cmds.connectAttr(target_attr, dest_connection, force=True)
                            if verbose:
                                print(f"  Connected: {target_attr} -> {dest_connection}")
                        except Exception as e:
                            if verbose:
                                print(f"  Warning: Failed to connect {target_attr} -> {dest_connection}: {e}")
            
            # Copy animation curves if requested
            if copy_animations:
                anim_curves = cmds.listConnections(source_attr, type='animCurve')
                if anim_curves:
                    for curve in anim_curves:
                        try:
                            # Get curve data
                            keyframes = cmds.keyframe(curve, query=True, timeChange=True)
                            values = cmds.keyframe(curve, query=True, valueChange=True)
                            in_tangents = cmds.keyframe(curve, query=True, inTangentType=True)
                            out_tangents = cmds.keyframe(curve, query=True, outTangentType=True)
                            
                            if keyframes and values:
                                # Create new curve for target
                                new_curve = cmds.duplicate(curve, name=f"{curve}_copy")[0]
                                cmds.connectAttr(f"{new_curve}.output", target_attr, force=True)
                                
                                if verbose:
                                    print(f"  Copied animation: {curve} -> {new_curve}")
                        except Exception as e:
                            if verbose:
                                print(f"  Warning: Failed to copy animation for {attr}: {e}")
            
            transferred_attrs.append(attr)
            if verbose:
                print(f"  Transferred: {attr} ({attr_type})")
                
        except Exception as e:
            if verbose:
                print(f"  Error transferring attribute {attr}: {e}")
            continue
    
    if verbose:
        print(f"Successfully transferred {len(transferred_attrs)} attributes")
    
    # Force Maya to refresh the channel box and select target for visibility
    try:
        cmds.select(target_transform, replace=True)
        cmds.refresh()
        # Also try to refresh the channel box specifically
        mel.eval("updateChannelBox;")
    except:
        pass
    
    return transferred_attrs


def copy_transform_attributes(source_transform, target_transform, 
                            transform_attrs=None, verbose=True):
    """
    Copy standard transform attributes (translate, rotate, scale) from one transform to another.
    
    Args:
        source_transform (str): Source transform node name
        target_transform (str): Target transform node name
        transform_attrs (list, optional): List of transform attributes to copy.
                                        Default: ['tx', 'ty', 'tz', 'rx', 'ry', 'rz', 'sx', 'sy', 'sz']
        verbose (bool): Print progress information
        
    Returns:
        list: List of successfully copied attributes
    """
    if transform_attrs is None:
        transform_attrs = ['tx', 'ty', 'tz', 'rx', 'ry', 'rz', 'sx', 'sy', 'sz']
    
    # Validate transforms
    source_transform = _ensure_transform(source_transform)
    target_transform = _ensure_transform(target_transform)
    
    source_transform = _full_path(source_transform)
    target_transform = _full_path(target_transform)
    
    if not cmds.objExists(source_transform):
        raise ValueError(f"Source transform does not exist: {source_transform}")
    if not cmds.objExists(target_transform):
        raise ValueError(f"Target transform does not exist: {target_transform}")
    
    if verbose:
        print(f"Copying transform attributes from {source_transform} to {target_transform}")
    
    copied_attrs = []
    
    for attr in transform_attrs:
        try:
            source_attr = f"{source_transform}.{attr}"
            target_attr = f"{target_transform}.{attr}"
            
            if not cmds.objExists(source_attr):
                if verbose:
                    print(f"Warning: Source attribute does not exist: {source_attr}")
                continue
            
            # Get current value
            value = cmds.getAttr(source_attr)
            cmds.setAttr(target_attr, value)
            
            copied_attrs.append(attr)
            if verbose:
                print(f"  Copied: {attr} = {value}")
                
        except Exception as e:
            if verbose:
                print(f"  Error copying attribute {attr}: {e}")
            continue
    
    if verbose:
        print(f"Successfully copied {len(copied_attrs)} transform attributes")
    
    return copied_attrs


def list_custom_attributes(transform, verbose=True):
    """
    List all custom attributes on a transform node.
    
    Args:
        transform (str): Transform node name
        verbose (bool): Print detailed information
        
    Returns:
        list: List of custom attribute names
    """
    transform = _ensure_transform(transform)
    transform = _full_path(transform)
    
    if not cmds.objExists(transform):
        raise ValueError(f"Transform does not exist: {transform}")
    
    # Get all user-defined attributes
    all_attrs = cmds.listAttr(transform, userDefined=True) or []
    
    # Filter out system attributes
    system_attrs = ['message', 'caching', 'isHistoricallyInteresting', 'nodeState']
    custom_attrs = [attr for attr in all_attrs if attr not in system_attrs]
    
    if verbose:
        print(f"Custom attributes on {transform}:")
        for attr in custom_attrs:
            attr_type = cmds.getAttr(f"{transform}.{attr}", type=True)
            is_keyable = cmds.getAttr(f"{transform}.{attr}", keyable=True)
            is_locked = cmds.getAttr(f"{transform}.{attr}", lock=True)
            value = cmds.getAttr(f"{transform}.{attr}")
            print(f"  {attr} ({attr_type}) = {value} [keyable: {is_keyable}, locked: {is_locked}]")
    
    return custom_attrs
