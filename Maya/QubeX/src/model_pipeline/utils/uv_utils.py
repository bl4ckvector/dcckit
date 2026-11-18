import maya.cmds as cmds

"""
UV Utilities

Provides helper functions for UV-related operations in Maya.
"""


def list_selection(long_names=True):
    """
    Get a list of all currently selected objects in Maya.
    
    Args:
        long_names (bool): If True, returns full path names (e.g., "|group1|pCube1").
                          If False, returns short names (e.g., "pCube1").
                          Default is True.
    
    Returns:
        list: A list of selected object names. Returns an empty list if nothing is selected.
    
    """
    if long_names:
        selection = cmds.ls(selection=True, long=True) or []
    else:
        selection = cmds.ls(selection=True) or []
    
    return selection


def list_uv_sets_from_selection(long_names=True, return_dict=False):
    """
    Query and list all UV sets from selected objects.
    
    Args:
        long_names (bool): If True, uses full path names for objects.
                          If False, uses short names.
                          Default is True.
        return_dict (bool): If True, returns a dictionary mapping object names to their UV sets.
                           If False, returns a list of tuples (object_name, [uv_sets]).
                           Default is False.
    
    Returns:
        dict or list: 
            - If return_dict=True: Dictionary with object names as keys and lists of UV sets as values.
            - If return_dict=False: List of tuples, each containing (object_name, [list_of_uv_sets]).
            Returns empty dict/list if no valid mesh objects are selected.
    
    """
    selection = list_selection(long_names=long_names)
    
    if not selection:
        return {} if return_dict else []
    
    uv_data = {}
    
    for obj in selection:
        # Get mesh shapes from the object
        shapes = cmds.listRelatives(obj, shapes=True, type='mesh', fullPath=True) or []
        
        if not shapes:
            # If no mesh shapes found, try to see if the object itself is a shape
            if cmds.nodeType(obj) == 'mesh':
                shapes = [obj]
            else:
                continue
        
        # Get UV sets for each shape (usually there's only one shape per transform)
        all_uv_sets = set()
        for shape in shapes:
            uv_sets = cmds.polyUVSet(shape, query=True, allUVSets=True) or []
            all_uv_sets.update(uv_sets)
        
        if all_uv_sets:
            obj_name = obj if long_names else obj.split('|')[-1].split(':')[-1]
            uv_data[obj_name] = sorted(list(all_uv_sets))
    
    if return_dict:
        return uv_data
    else:
        return [(obj, uv_sets) for obj, uv_sets in uv_data.items()]


def copy_uv_set(source_uv_set, target_uv_set, objects=None, create_if_missing=True):
    """
    Copy UV coordinates from one UV set to another on selected or specified objects.
    
    Args:
        source_uv_set (str): Name of the source UV set to copy from.
        target_uv_set (str): Name of the target UV set to copy to.
        objects (list, optional): List of objects to process. If None, uses current selection.
                                 Can be transform nodes or mesh shape nodes.
        create_if_missing (bool): If True, creates the target UV set if it doesn't exist.
                                 If False, skips objects that don't have the target UV set.
                                 Default is True.
    
    Returns:
        dict: Dictionary with keys:
            - 'success': List of (object_name, shape_name) tuples that were successfully processed
            - 'failed': List of (object_name, error_message) tuples for failed operations
            - 'skipped': List of object names that were skipped (no mesh shapes or missing UV sets)
    """
    if objects is None:
        objects = list_selection(long_names=True)
    
    if not objects:
        cmds.warning("No objects specified or selected.")
        return {'success': [], 'failed': [], 'skipped': []}
    
    results = {
        'success': [],
        'failed': [],
        'skipped': []
    }
    
    for obj in objects:
        # Get mesh shapes from the object
        shapes = cmds.listRelatives(obj, shapes=True, type='mesh', fullPath=True) or []
        
        if not shapes:
            # If no mesh shapes found, check if the object itself is a shape
            if cmds.nodeType(obj) == 'mesh':
                shapes = [obj]
            else:
                results['skipped'].append(obj)
                continue
        
        obj_name = obj.split('|')[-1].split(':')[-1]
        
        for shape in shapes:
            try:
                # Get existing UV sets
                uv_sets = cmds.polyUVSet(shape, query=True, allUVSets=True) or []
                
                # Check if source UV set exists
                if source_uv_set not in uv_sets:
                    error_msg = f"Source UV set '{source_uv_set}' not found"
                    results['failed'].append((obj_name, error_msg))
                    continue
                
                # Check if target UV set exists
                if target_uv_set not in uv_sets:
                    if create_if_missing:
                        # Create the target UV set
                        cmds.polyUVSet(shape, create=True, uvSet=target_uv_set)
                    else:
                        error_msg = f"Target UV set '{target_uv_set}' not found and create_if_missing=False"
                        results['failed'].append((obj_name, error_msg))
                        continue
                
                # Copy UV set
                cmds.polyUVSet(shape, copy=True, uvSet=source_uv_set, newUVSet=target_uv_set)
                
                shape_name = shape.split('|')[-1].split(':')[-1]
                results['success'].append((obj_name, shape_name))
                
            except Exception as e:
                error_msg = str(e)
                results['failed'].append((obj_name, error_msg))
    
    # Print summary
    total_processed = len(results['success']) + len(results['failed'])
    if total_processed > 0:
        print(f"UV Copy Summary:")
        print(f"  Successfully copied: {len(results['success'])} shape(s)")
        if results['failed']:
            print(f"  Failed: {len(results['failed'])} shape(s)")
        if results['skipped']:
            print(f"  Skipped: {len(results['skipped'])} object(s)")
    
    return results


def set_current_uv_set(uv_set_name, objects=None):
    """
    Set the specified UV set as the current/active UV set for all selected or specified objects.
    
    Args:
        uv_set_name (str): Name of the UV set to set as current.
        objects (list, optional): List of objects to process. If None, uses current selection.
                                 Can be transform nodes or mesh shape nodes.
    
    Returns:
        dict: Dictionary with keys:
            - 'success': List of (object_name, shape_name) tuples that were successfully processed
            - 'failed': List of (object_name, error_message) tuples for failed operations
            - 'skipped': List of object names that were skipped (no mesh shapes or missing UV set)
    
    Example:
        >>> # Set 'map1' as current UV set on selected objects
        >>> result = set_current_uv_set('map1')
        >>> print(f"Successfully set: {result['success']}")
        
        >>> # Set UV set on specific objects
        >>> result = set_current_uv_set('uvSet1', objects=['pCube1', 'pSphere1'])
    """
    if objects is None:
        objects = list_selection(long_names=True)
    
    if not objects:
        cmds.warning("No objects specified or selected.")
        return {'success': [], 'failed': [], 'skipped': []}
    
    results = {
        'success': [],
        'failed': [],
        'skipped': []
    }
    
    for obj in objects:
        # Get mesh shapes from the object
        shapes = cmds.listRelatives(obj, shapes=True, type='mesh', fullPath=True) or []
        
        if not shapes:
            # If no mesh shapes found, check if the object itself is a shape
            if cmds.nodeType(obj) == 'mesh':
                shapes = [obj]
            else:
                results['skipped'].append(obj)
                continue
        
        obj_name = obj.split('|')[-1].split(':')[-1]
        
        for shape in shapes:
            try:
                # Get existing UV sets
                uv_sets = cmds.polyUVSet(shape, query=True, allUVSets=True) or []
                
                # Check if UV set exists
                if uv_set_name not in uv_sets:
                    error_msg = f"UV set '{uv_set_name}' not found"
                    results['failed'].append((obj_name, error_msg))
                    continue
                
                # Set UV set as current
                cmds.polyUVSet(shape, uvSet=uv_set_name, currentUVSet=True)
                
                shape_name = shape.split('|')[-1].split(':')[-1]
                results['success'].append((obj_name, shape_name))
                
            except Exception as e:
                error_msg = str(e)
                results['failed'].append((obj_name, error_msg))
    
    # Print summary
    total_processed = len(results['success']) + len(results['failed'])
    if total_processed > 0:
        print(f"UV Set Summary:")
        print(f"  Successfully set '{uv_set_name}' as current: {len(results['success'])} shape(s)")
        if results['failed']:
            print(f"  Failed: {len(results['failed'])} shape(s)")
        if results['skipped']:
            print(f"  Skipped: {len(results['skipped'])} object(s)")
    
    return results


