"""
Shared Set Management Functions
Consolidated set operations used across multiple tools
"""

import maya.cmds as cmds
from rigging_pipeline.utils.utils_job import get_character_name


def create_set_with_objects(set_name, objects=None):
    """
    Create a new set with specified objects.
    
    Args:
        set_name (str): Name of the set to create
        objects (list): List of objects to add to the set. If None, uses current selection.
    
    Returns:
        str: Name of the created set, or None if creation failed
    """
    try:
        if objects is None:
            objects = cmds.ls(selection=True) or []
        
        if not objects:
            cmds.warning("No objects provided to create set with")
            return None
        
        if not set_name:
            cmds.warning("Please provide a set name")
            return None
        
        # Create new set with objects
        new_set = cmds.sets(objects, name=set_name)
        return new_set
        
    except Exception as e:
        cmds.error(f"Error creating set '{set_name}': {str(e)}")
        return None


def add_objects_to_set(set_name, objects=None):
    """
    Add objects to an existing set.
    
    Args:
        set_name (str): Name of the set to add objects to
        objects (list): List of objects to add. If None, uses current selection.
    
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        if objects is None:
            objects = cmds.ls(selection=True) or []
        
        if not objects:
            cmds.warning("No objects selected to add to set")
            return False
        
        if not set_name:
            cmds.warning("Please provide a set name")
            return False
        
        if not cmds.objExists(set_name):
            cmds.warning(f"Set '{set_name}' does not exist")
            return False
        
        # Add objects to set
        cmds.sets(objects, add=set_name)
        return True
        
    except Exception as e:
        cmds.error(f"Error adding objects to set '{set_name}': {str(e)}")
        return False


def remove_objects_from_sets(objects=None):
    """
    Remove objects from all sets they belong to.
    
    Args:
        objects (list): List of objects to remove from sets. If None, uses current selection.
    
    Returns:
        int: Number of object-set relationships removed
    """
    try:
        if objects is None:
            objects = cmds.ls(selection=True) or []
        
        if not objects:
            cmds.warning("No objects selected to remove from sets")
            return 0
        
        # Get all sets
        all_sets = cmds.ls(type='objectSet')
        removed_count = 0
        
        for obj in objects:
            for set_name in all_sets:
                try:
                    if cmds.sets(obj, isMember=set_name):
                        cmds.sets(obj, remove=set_name)
                        removed_count += 1
                except Exception:
                    # Skip if there's an error with this set
                    continue
        
        return removed_count
        
    except Exception as e:
        cmds.error(f"Error removing objects from sets: {str(e)}")
        return 0


def get_sets_containing_object(obj):
    """
    Query all sets that contain the given object (e.g. a shape node).
    Used when swapping control shapes so membership in every set is preserved;
    nothing is removed from any set.
    
    Args:
        obj (str): DAG node or shape to check (full path or short name).
    
    Returns:
        list: Names of all objectSet nodes that have this object as a member.
    """
    if not obj or not cmds.objExists(obj):
        return []
    all_sets = cmds.ls(type='objectSet') or []
    result = []
    for set_name in all_sets:
        try:
            if cmds.sets(obj, isMember=set_name):
                result.append(set_name)
        except Exception:
            continue
    return result


def create_character_set(set_type, objects=None):
    """
    Create a character-specific set (AnimSet, DeformSet, GeometrySet, etc.)
    
    Args:
        set_type (str): Type of set to create ('anim', 'deform', 'geometry', 'render', 'cache')
        objects (list): List of objects to add to the set. If None, uses current selection.
    
    Returns:
        str: Name of the created set, or None if creation failed
    """
    try:
        if objects is None:
            objects = cmds.ls(selection=True) or []
        
        if not objects:
            cmds.warning("No objects selected to create set with")
            return None
        
        character_name = get_character_name()
        
        if set_type == "anim":
            set_name = f"{character_name}AnimSet" if character_name else "AnimSet"
        elif set_type == "deform":
            set_name = f"{character_name}DeformSet" if character_name else "DeformSet"
        elif set_type == "geometry":
            set_name = f"{character_name}GeometrySet" if character_name else "GeometrySet"
        elif set_type == "render":
            set_name = "RenderSet"
        elif set_type == "cache":
            set_name = "CacheSet"
        else:
            cmds.warning(f"Unknown set type: {set_type}")
            return None
        
        # Create set with objects
        return create_set_with_objects(set_name, objects)
        
    except Exception as e:
        cmds.error(f"Error creating character set '{set_type}': {str(e)}")
        return None


def add_to_character_set(set_type, objects=None):
    """
    Add objects to an existing character-specific set.
    
    Args:
        set_type (str): Type of set ('anim', 'deform', 'geometry', 'render', 'cache')
        objects (list): List of objects to add. If None, uses current selection.
    
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        if objects is None:
            objects = cmds.ls(selection=True) or []
        
        if not objects:
            cmds.warning("No objects selected to add to set")
            return False
        
        character_name = get_character_name()
        
        if set_type == "anim":
            set_name = f"{character_name}AnimSet" if character_name else "AnimSet"
        elif set_type == "deform":
            set_name = f"{character_name}DeformSet" if character_name else "DeformSet"
        elif set_type == "geometry":
            set_name = f"{character_name}GeometrySet" if character_name else "GeometrySet"
        elif set_type == "render":
            set_name = "RenderSet"
        elif set_type == "cache":
            set_name = "CacheSet"
        else:
            cmds.warning(f"Unknown set type: {set_type}")
            return False
        
        if not cmds.objExists(set_name):
            cmds.warning(f"Set '{set_name}' does not exist. Create it first.")
            return False
        
        return add_objects_to_set(set_name, objects)
        
    except Exception as e:
        cmds.error(f"Error adding to character set '{set_type}': {str(e)}")
        return False
