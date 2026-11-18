import maya.cmds as cmds

"""
Maya Scene Cleanup Utilities — shared across RigX, QubeX, AnimX.

Individual tool modules (utils_cleanup.py, cleanup_utils.py) re-export
from here for backward compatibility.
"""


def delete_unknown_nodes():
    """
    Remove unknown plugin requirements from the scene to prevent runtime errors when loading.
    Uses the Maya 2016.5+ 'unknownPlugin' command to list and remove plugin entries.
    """
    unknowns = cmds.unknownPlugin(q=True, list=True) or []
    if not unknowns:
        print("No unknown plugin requirements found.")
        return
    for plugin in unknowns:
        try:
            cmds.unknownPlugin(plugin, remove=True)
            print(f"Removed unknown plugin requirement: {plugin}")
        except Exception as e:
            print(f"Failed to remove unknown plugin '{plugin}': {e}")


def remove_empty_groups():
    """Remove all transform nodes that have no children."""
    empties = []
    for grp in cmds.ls(type='transform'):
        if not cmds.listRelatives(grp, children=True):
            empties.append(grp)
    if empties:
        cmds.delete(empties)
        print(f"Deleted empty groups: {empties}")
    else:
        print("No empty groups to delete.")


def cleanup_mesh_history():
    """Delete construction history on all mesh transforms."""
    meshes = cmds.ls(type='mesh', long=True) or []
    for mesh in meshes:
        transform = cmds.listRelatives(mesh, parent=True, fullPath=True)[0]
        cmds.delete(transform, constructionHistory=True)
    print(f"Cleared construction history on {len(meshes)} meshes.")


def freeze_transforms():
    """Freeze transforms on all transform nodes."""
    transforms = cmds.ls(type='transform') or []
    for t in transforms:
        cmds.makeIdentity(t, apply=True, translate=True, rotate=True, scale=True, normal=False)
    print(f"Froze transforms on {len(transforms)} nodes.")


def delete_default_cameras():
    """Delete Maya's default cameras (persp, top, front, side)."""
    defaults = ['persp', 'top', 'front', 'side']
    found = [cam for cam in defaults if cmds.objExists(cam)]
    if found:
        cmds.delete(found)
        print(f"Deleted default cameras: {found}")
    else:
        print("No default cameras found.")


def delete_default_lights():
    """Delete Maya's default directional light."""
    lights = cmds.ls(type='directionalLight') or []
    if lights:
        cmds.delete(lights)
        print(f"Deleted default lights: {lights}")
    else:
        print("No default directional lights found.")


def remove_unused_uv_sets(default_uv='map1'):
    """For each mesh shape, delete all UV sets except the default."""
    shapes = cmds.ls(type='mesh', long=True) or []
    for shape in shapes:
        uvsets = cmds.polyUVSet(shape, query=True, allUVSets=True) or []
        for uv in uvsets:
            if uv != default_uv:
                cmds.polyUVSet(shape, delete=True, uvSet=uv)
                print(f"Deleted UV set '{uv}' on {shape}")
    print("Completed UV set cleanup.")


def delete_unused_materials():
    """Remove materials (shadingEngines) not assigned to any geometry."""
    sgs = cmds.ls(type='shadingEngine') or []
    removed = []
    for sg in sgs:
        if sg in ('initialShadingGroup', 'initialParticleSE'):
            continue
        members = cmds.sets(sg, query=True) or []
        if not members:
            cmds.delete(sg)
            removed.append(sg)
    print(f"Deleted unused shadingEngines: {removed}")


def delete_unknown_plugins():
    """Unload any plugins that are loaded but not in use."""
    loaded = cmds.pluginInfo(query=True, listPlugins=True) or []
    for plugin in loaded:
        try:
            cmds.unloadPlugin(plugin)
            print(f"Unloaded plugin: {plugin}")
        except Exception:
            pass
    print("Plugin cleanup complete.")


def delete_unused_nodes():
    """Delete nodes that are not connected to the DAG."""
    unused = cmds.ls(dag=False, transforms=False) or []
    if unused:
        cmds.delete(unused)
        print(f"Deleted unused nodes: {unused}")
    else:
        print("No unused nodes found.")


def cleanup_namespaces():
    """Remove all namespaces not belonging to references or Maya built-ins."""
    all_ns = cmds.namespaceInfo(listOnlyNamespaces=True, recurse=True) or []
    ignore = {'UI', 'shared'}
    refs = cmds.file(query=True, referenceNode=True) or []
    ref_ns = {cmds.referenceQuery(r, namespace=True) for r in refs if cmds.referenceQuery(r, namespace=True)}
    to_remove = [ns for ns in all_ns if ns.split(':')[0] not in ignore | ref_ns]
    to_remove.sort(key=lambda n: n.count(':'), reverse=True)
    for ns in to_remove:
        try:
            cmds.namespace(removeNamespace=ns, mergeNamespaceWithRoot=True)
        except Exception:
            pass
    cmds.inViewMessage(statusMessage="Namespaces cleared", fade=True)
    print("Namespace Removed.")


def delete_unused_curves():
    """Delete curves that are not connected to any other nodes."""
    curves = cmds.ls(type='nurbsCurve', long=True) or []
    unused = []
    for curve in curves:
        connections = cmds.listConnections(curve, source=True, destination=True) or []
        if not connections:
            unused.append(curve)
    if unused:
        cmds.delete(unused)
        print(f"Deleted unused curves: {unused}")
    else:
        print("No unused curves found.")


def cleanup_reference_nodes():
    """Remove reference nodes that are no longer valid or needed."""
    refs = cmds.ls(type='reference') or []
    for ref in refs:
        try:
            if not cmds.referenceQuery(ref, isLoaded=True):
                cmds.file(removeReference=True, referenceNode=ref)
                print(f"Removed invalid reference: {ref}")
        except Exception:
            pass
    print("Reference cleanup complete.")


def delete_unused_anim_layers():
    """Delete animation layers that contain no animation data."""
    layers = cmds.ls(type='animLayer') or []
    unused = []
    for layer in layers:
        if layer == 'BaseAnimation':
            continue
        if not cmds.animLayer(layer, query=True, animCurves=True):
            unused.append(layer)
    if unused:
        cmds.delete(unused)
        print(f"Deleted unused animation layers: {unused}")
    else:
        print("No unused animation layers found.")


def create_clean_mesh_duplicate():
    """
    Creates a clean duplicate of selected geometry meshes.

    The duplicate will have no construction history, frozen transforms,
    no custom attributes, no connections, no orig shapes, all attributes
    unlocked, and a '_clean' suffix.

    Returns:
        list: Names of the created clean duplicates.
    """
    selection = cmds.ls(selection=True, long=True) or []
    if not selection:
        print("No objects selected.")
        return []

    mesh_transforms = []
    for obj in selection:
        if cmds.objectType(obj) == 'transform':
            shapes = cmds.listRelatives(obj, shapes=True, fullPath=True) or []
            if any(cmds.objectType(s) == 'mesh' for s in shapes):
                mesh_transforms.append(obj)

    if not mesh_transforms:
        print("No mesh objects selected.")
        return []

    clean_duplicates = []
    for transform in mesh_transforms:
        duplicate = cmds.duplicate(transform, name=f"{transform.split('|')[-1]}_clean")[0]

        all_shapes = cmds.listRelatives(duplicate, shapes=True, allDescendants=True, fullPath=True) or []
        for shape in all_shapes:
            if shape.endswith('Orig') or cmds.getAttr(f"{shape}.intermediateObject"):
                try:
                    cmds.delete(shape)
                except Exception:
                    pass

        cmds.delete(duplicate, constructionHistory=True)

        for attr in ['tx', 'ty', 'tz', 'rx', 'ry', 'rz', 'sx', 'sy', 'sz', 'v']:
            try:
                cmds.setAttr(f"{duplicate}.{attr}", lock=False)
                cmds.setAttr(f"{duplicate}.{attr}", keyable=True)
            except Exception:
                pass

        cmds.makeIdentity(duplicate, apply=True, translate=True, rotate=True, scale=True)

        for attr in cmds.listAttr(duplicate, userDefined=True) or []:
            try:
                cmds.deleteAttr(f"{duplicate}.{attr}")
            except Exception:
                pass

        for conn in cmds.listConnections(duplicate, source=True, destination=True, plugs=True) or []:
            try:
                cmds.disconnectAttr(conn)
            except Exception:
                pass

        clean_duplicates.append(duplicate)
        print(f"Created clean duplicate: {duplicate}")

    return clean_duplicates


def strip_extra_attributes_from_meshes(selection_only=False):
    """
    Strip all extra (user-defined) attributes from mesh transforms and shape nodes.

    Args:
        selection_only (bool): If True, only process selected meshes.

    Returns:
        dict: {transform: count_removed}
    """
    if selection_only:
        selection = cmds.ls(selection=True, long=True) or []
        if not selection:
            print("No objects selected.")
            return {}
        mesh_transforms = []
        for obj in selection:
            if cmds.objectType(obj) == 'transform':
                shapes = cmds.listRelatives(obj, shapes=True, fullPath=True) or []
                if any(cmds.objectType(s) == 'mesh' for s in shapes):
                    mesh_transforms.append(obj)
        if not mesh_transforms:
            print("No mesh objects selected.")
            return {}
    else:
        meshes = cmds.ls(type='mesh', long=True) or []
        mesh_transforms = list({
            cmds.listRelatives(m, parent=True, fullPath=True)[0]
            for m in meshes
            if cmds.listRelatives(m, parent=True, fullPath=True)
        })

    if not mesh_transforms:
        print("No mesh objects found.")
        return {}

    results = {}
    total_removed = 0

    for transform in mesh_transforms:
        removed_count = 0
        shapes = cmds.listRelatives(transform, shapes=True, fullPath=True) or []
        mesh_shapes = [s for s in shapes if cmds.objectType(s) == 'mesh']

        for node in [transform] + mesh_shapes:
            for attr in cmds.listAttr(node, userDefined=True) or []:
                try:
                    attr_path = f"{node}.{attr}"
                    if cmds.getAttr(attr_path, lock=True):
                        cmds.setAttr(attr_path, lock=False)
                    cmds.deleteAttr(attr_path)
                    removed_count += 1
                except Exception:
                    pass

        if removed_count > 0:
            results[transform] = removed_count
            total_removed += removed_count
            print(f"Removed {removed_count} extra attribute(s) from {transform}")

    if total_removed > 0:
        print(f"Stripped {total_removed} extra attribute(s) from {len(results)} mesh object(s).")
    else:
        print("No extra attributes found on meshes.")

    return results


def create_set_from_selection_and_groups():
    """
    Create a named set from selected geometry plus any geometry in
    'allModel' and 'hiRes' groups.

    Returns:
        str: Name of the created main set, or None if creation failed.
    """
    selection = cmds.ls(selection=True, long=True) or []
    if not selection:
        print("No objects selected.")
        return None

    # Find root parent for set naming
    current = selection[0]
    while True:
        parent = cmds.listRelatives(current, parent=True, fullPath=True)
        if not parent:
            top_node = current
            break
        current = parent[0]

    top_node_name = top_node.split('|')[-1]
    set_name = f"{top_node_name}Sets"
    subset_name = f"{top_node_name}GeometrySet"

    all_geometries = []

    def _collect_mesh_transforms(nodes):
        result = []
        for obj in nodes:
            if cmds.objectType(obj) == 'transform':
                shapes = cmds.listRelatives(obj, shapes=True, fullPath=True) or []
                if any(cmds.objectType(s) == 'mesh' for s in shapes):
                    result.append(obj)
        return result

    # 1. Selected geometries
    all_geometries.extend(_collect_mesh_transforms(selection))

    # 2. 'allModel' and 'hiRes' groups
    top_children = cmds.listRelatives(top_node, allDescendents=True, fullPath=True) or []

    for group_name in ('allModel', 'hiRes'):
        group = None
        for child in top_children:
            if child.split('|')[-1] == group_name and cmds.objectType(child) == 'transform':
                group = child
                break
        if not group and cmds.objExists(group_name):
            group = cmds.ls(group_name, long=True)[0]
        if group:
            descendants = cmds.listRelatives(group, allDescendents=True, fullPath=True, type='transform') or []
            for geo in _collect_mesh_transforms(descendants):
                if geo not in all_geometries:
                    all_geometries.append(geo)

    if not all_geometries:
        print("No mesh geometries found to add to set.")
        return None

    # Create / update subset
    if cmds.objExists(subset_name):
        existing = cmds.sets(subset_name, query=True) or []
        if existing:
            cmds.sets(existing, remove=subset_name)
        cmds.sets(all_geometries, add=subset_name)
    else:
        cmds.sets(all_geometries, name=subset_name)

    # Create / update main set
    if cmds.objExists(set_name):
        if subset_name not in (cmds.sets(set_name, query=True) or []):
            cmds.sets(subset_name, add=set_name)
    else:
        cmds.sets(subset_name, name=set_name)

    print(f"Set '{set_name}' → '{subset_name}' ({len(all_geometries)} geometries)")
    return set_name
