from collections import defaultdict

import maya.cmds as cmds
import maya.api.OpenMaya as om

# Returns Error Tuple
#     "uv": {}, [UUID] : [... uvId]
#     "vertex": {},[UUID] : [... vertexId ]
#     "edge" : {},[UUID] : [... edgeId ]
#     "polygon": {}, -> [UUID] : [... polygonId ]
#     "nodes" : [] -> [... nodes UUIDs]

# Cache for UUID to name conversions (performance optimization)
_node_name_cache = {}

# Internal Utility Functions
def _getNodeName(uuid):
    """Get node name from UUID with caching"""
    if uuid in _node_name_cache:
        return _node_name_cache[uuid]
    
    nodeName = cmds.ls(uuid, uuid=True)
    if nodeName:
        _node_name_cache[uuid] = nodeName[0]
        return nodeName[0]
    return None

def _clearNodeNameCache():
    """Clear the node name cache"""
    global _node_name_cache
    _node_name_cache.clear()

def _batchGetNodeNames(uuids):
    """Batch get node names for multiple UUIDs (much faster)"""
    global _node_name_cache
    
    if not uuids:
        return []
    
    # Find UUIDs not in cache
    uncached_uuids = [u for u in uuids if u not in _node_name_cache]
    
    # Batch convert uncached UUIDs
    if uncached_uuids:
        try:
            # Use ls with uuid flag to convert UUIDs to names
            node_names = cmds.ls(uncached_uuids, uuid=True) or []
            for i, uuid in enumerate(uncached_uuids):
                if i < len(node_names) and node_names[i]:
                    _node_name_cache[uuid] = node_names[i]
                else:
                    # If batch failed, try individual lookup
                    name = _getNodeName(uuid)
                    if name:
                        _node_name_cache[uuid] = name
        except Exception as e:
            # Fallback to individual lookups
            for uuid in uncached_uuids:
                name = _getNodeName(uuid)
                if name:
                    _node_name_cache[uuid] = name
    
    # Return all names from cache (or None if not found)
    return [_node_name_cache.get(uuid) for uuid in uuids]


# Functions to be imported
def trailingNumbers(nodes, _):
    if not nodes:
        return "nodes", []
    
    # Batch get all node names at once
    nodeNames = _batchGetNodeNames(nodes)
    trailingNumbers = []
    for i, node in enumerate(nodes):
        nodeName = nodeNames[i]
        if nodeName and nodeName[-1].isdigit():
            trailingNumbers.append(node)
    return "nodes", trailingNumbers

def duplicatedNames(nodes, _):
    if not nodes:
        return "nodes", []
    
    # Batch get all node names at once
    nodeNames = _batchGetNodeNames(nodes)
    nodesByShortName = defaultdict(list)
    
    for i, node in enumerate(nodes):
        if i < len(nodeNames):
            nodeName = nodeNames[i]
            if nodeName:
                # Get short name (last part after '|')
                fullName = nodeName.rsplit('|', 1)[-1]
                # Strip namespace to get actual short name for comparison
                # e.g., "namespace:nodeName" -> "nodeName"
                shortName = fullName.split(':', 1)[-1] if ':' in fullName else fullName
                # Skip default Maya objects
                if shortName not in ['persp', 'top', 'front', 'side', 'defaultLightSet', 'defaultObjectSet']:
                    nodesByShortName[shortName].append(node)
    
    invalid = []
    for name, shortNameNodes in nodesByShortName.items():
        if len(shortNameNodes) > 1:
            invalid.extend(shortNameNodes)
    
    return "nodes", invalid


def namespaces(nodes, _):
    if not nodes:
        return "nodes", []
    
    # Batch get all node names at once
    nodeNames = _batchGetNodeNames(nodes)
    namespaces = []
    for i, node in enumerate(nodes):
        nodeName = nodeNames[i]
        if nodeName and ':' in nodeName:
            namespaces.append(node)
    return "nodes", namespaces


def pastedNames(nodes, _):
    """Check for names containing 'pasted__' pattern"""
    if not nodes:
        return "nodes", []
    
    # Batch get all node names at once
    nodeNames = _batchGetNodeNames(nodes)
    pastedNames = []
    for i, node in enumerate(nodes):
        nodeName = nodeNames[i]
        if nodeName:
            shortName = nodeName.rsplit('|', 1)[-1]
            if 'pasted__' in shortName:
                pastedNames.append(node)
    return "nodes", pastedNames


def shapeNames(nodes, _):
    if not nodes:
        return "nodes", []
    
    # Batch get all node names at once
    nodeNames = _batchGetNodeNames(nodes)
    shapeNames = []
    for i, node in enumerate(nodes):
        nodeName = nodeNames[i]
        if nodeName:
            new = nodeName.split('|')
            shape = cmds.listRelatives(nodeName, shapes=True)
            if shape:
                shapename = new[-1] + "Shape"
                if shape[0] != shapename:
                    shapeNames.append(node)
    return "nodes", shapeNames

def triangles(_, SLMesh):
    triangles = defaultdict(list)
    selIt = om.MItSelectionList(SLMesh)
    while not selIt.isDone():
        faceIt = om.MItMeshPolygon(selIt.getDagPath())
        fn = om.MFnDependencyNode(selIt.getDagPath().node())
        uuid = fn.uuid().asString()
        while not faceIt.isDone():
            numOfEdges = faceIt.getEdges()
            if len(numOfEdges) == 3:
                triangles[uuid].append(faceIt.index())
            faceIt.next()
        selIt.next()
    return "polygon", triangles


def ngons(_, SLMesh):
    ngons = defaultdict(list)
    selIt = om.MItSelectionList(SLMesh)
    while not selIt.isDone():
        faceIt = om.MItMeshPolygon(selIt.getDagPath())
        fn = om.MFnDependencyNode(selIt.getDagPath().node())
        uuid = fn.uuid().asString()
        while not faceIt.isDone():
            numOfEdges = faceIt.getEdges()
            if len(numOfEdges) > 4:
                ngons[uuid].append(faceIt.index())
            faceIt.next()
        selIt.next()
    return "polygon", ngons

def hardEdges(_, SLMesh):
    hardEdges = defaultdict(list)
    selIt = om.MItSelectionList(SLMesh)
    while not selIt.isDone():
        edgeIt = om.MItMeshEdge(selIt.getDagPath())
        fn = om.MFnDependencyNode(selIt.getDagPath().node())
        uuid = fn.uuid().asString()
        while not edgeIt.isDone():
            if edgeIt.isSmooth is False and edgeIt.onBoundary() is False:
                hardEdges[uuid].append(edgeIt.index())
            edgeIt.next()
        selIt.next()
    return "edge", hardEdges

def lamina(_, SLMesh):
    lamina = defaultdict(list)
    selIt = om.MItSelectionList(SLMesh)
    while not selIt.isDone():
        faceIt = om.MItMeshPolygon(selIt.getDagPath())
        fn = om.MFnDependencyNode(selIt.getDagPath().node())
        uuid = fn.uuid().asString()
        while not faceIt.isDone():
            laminaFaces = faceIt.isLamina()
            if laminaFaces is True:
                lamina[uuid].append(faceIt.index())
            faceIt.next()
        selIt.next()
    return "polygon", lamina


def zeroAreaFaces(_, SLMesh):
    zeroAreaFaces = defaultdict(list)
    selIt = om.MItSelectionList(SLMesh)
    while not selIt.isDone():
        faceIt = om.MItMeshPolygon(selIt.getDagPath())
        fn = om.MFnDependencyNode(selIt.getDagPath().node())
        uuid = fn.uuid().asString()
        while not faceIt.isDone():
            faceArea = faceIt.getArea()
            if faceArea <= 0.00000001:
                zeroAreaFaces[uuid].append(faceIt.index())
            faceIt.next()
        selIt.next()
    return "polygon", zeroAreaFaces


def zeroLengthEdges(_, SLMesh):
    zeroLengthEdges = defaultdict(list)
    selIt = om.MItSelectionList(SLMesh)
    while not selIt.isDone():
        edgeIt = om.MItMeshEdge(selIt.getDagPath())
        fn = om.MFnDependencyNode(selIt.getDagPath().node())
        uuid = fn.uuid().asString()
        while not edgeIt.isDone():
            if edgeIt.length() <= 0.00000001:
                zeroLengthEdges[uuid].append(edgeIt.index())
            edgeIt.next()
        selIt.next()
    return "edge", zeroLengthEdges

def selfPenetratingUVs(transformNodes, _):
    selfPenetratingUVs = defaultdict(list)
    for node in transformNodes:
        nodeName = _getNodeName(node)
        shapes = cmds.listRelatives(
            nodeName,
            shapes=True,
            type="mesh",
            noIntermediate=True)
        if shapes:
            overlapping = cmds.polyUVOverlap("{}.f[*]".format(shapes[0]), oc=True)
            if overlapping:
                formatted = [ overlap.split("{}.f[".format(shapes[0]))[1][:-1] for overlap in overlapping ]
                selfPenetratingUVs[node].extend(formatted)
    return "polygon", selfPenetratingUVs

def noneManifoldEdges(_, SLMesh):
    noneManifoldEdges = defaultdict(list)
    selIt = om.MItSelectionList(SLMesh)
    while not selIt.isDone():
        edgeIt = om.MItMeshEdge(selIt.getDagPath())
        fn = om.MFnDependencyNode(selIt.getDagPath().node())
        uuid = fn.uuid().asString()
        while not edgeIt.isDone():
            if edgeIt.numConnectedFaces() > 2:
                noneManifoldEdges[uuid].append(edgeIt.index())
            edgeIt.next()
        selIt.next()
    return "edge", noneManifoldEdges


def openEdges(_, SLMesh):
    openEdges = defaultdict(list)
    selIt = om.MItSelectionList(SLMesh)
    while not selIt.isDone():
        edgeIt = om.MItMeshEdge(selIt.getDagPath())
        fn = om.MFnDependencyNode(selIt.getDagPath().node())
        uuid = fn.uuid().asString()
        while not edgeIt.isDone():
            if edgeIt.numConnectedFaces() < 2:
                openEdges[uuid].append(edgeIt.index())
            edgeIt.next()
        selIt.next()
    return "edge", openEdges


def poles(_, SLMesh):
    poles = defaultdict(list)
    selIt = om.MItSelectionList(SLMesh)
    while not selIt.isDone():
        vertexIt = om.MItMeshVertex(selIt.getDagPath())
        fn = om.MFnDependencyNode(selIt.getDagPath().node())
        uuid = fn.uuid().asString()
        while not vertexIt.isDone():
            if vertexIt.numConnectedEdges() > 5:
                poles[uuid].append(vertexIt.index())
            vertexIt.next()
        selIt.next()
    return "vertex", poles


def starlike(_, SLMesh):
    noneStarlike = defaultdict(list)
    selIt = om.MItSelectionList(SLMesh)
    while not selIt.isDone():
        polyIt = om.MItMeshPolygon(selIt.getDagPath())
        fn = om.MFnDependencyNode(selIt.getDagPath().node())
        uuid = fn.uuid().asString()
        while not polyIt.isDone():
            if polyIt.isStarlike() is False:
                noneStarlike[uuid].append(polyIt.index())
            polyIt.next()
        selIt.next()
    return "polygon", noneStarlike

def missingUVs(_, SLMesh):
    missingUVs = defaultdict(list)
    selIt = om.MItSelectionList(SLMesh)
    while not selIt.isDone():
        faceIt = om.MItMeshPolygon(selIt.getDagPath())
        fn = om.MFnDependencyNode(selIt.getDagPath().node())
        uuid = fn.uuid().asString()
        while not faceIt.isDone():
            if faceIt.hasUVs() is False:
                missingUVs[uuid].append(faceIt.index())
            faceIt.next()
        selIt.next()
    return "polygon", missingUVs

def uvRange(_, SLMesh):
    uvRange = defaultdict(list)
    selIt = om.MItSelectionList(SLMesh)
    while not selIt.isDone():
        mesh = om.MFnMesh(selIt.getDagPath())
        fn = om.MFnDependencyNode(selIt.getDagPath().node())
        uuid = fn.uuid().asString()
        Us, Vs = mesh.getUVs()
        for i in range(len(Us)):
            if Us[i] < 0 or Us[i] > 10 or Vs[i] < 0:
                uvRange[uuid].append(i)
        selIt.next()
    return "uv", uvRange

def onBorder(_, SLMesh):
    onBorder = defaultdict(list)
    selIt = om.MItSelectionList(SLMesh)
    while not selIt.isDone():
        mesh = om.MFnMesh(selIt.getDagPath())
        fn = om.MFnDependencyNode(selIt.getDagPath().node())
        uuid = fn.uuid().asString()
        Us, Vs = mesh.getUVs()
        for i in range(len(Us)):
            if abs(int(Us[i]) - Us[i]) < 0.00001 or abs(int(Vs[i]) - Vs[i]) < 0.00001:
                onBorder[uuid].append(i)
        selIt.next()
    return "uv", onBorder

def crossBorder(_, SLMesh):
    crossBorder = defaultdict(list)
    selIt = om.MItSelectionList(SLMesh)
    while not selIt.isDone():
        faceIt = om.MItMeshPolygon(selIt.getDagPath())
        fn = om.MFnDependencyNode(selIt.getDagPath().node())
        uuid = fn.uuid().asString()
        while not faceIt.isDone():
            U, V = set(), set()
            try:
                UVs = faceIt.getUVs()
                Us, Vs, = UVs[0], UVs[1]
                for i in range(len(Us)):
                    uAdd = int(Us[i]) if Us[i] > 0 else int(Us[i]) - 1
                    vAdd = int(Vs[i]) if Vs[i] > 0 else int(Vs[i]) - 1
                    U.add(uAdd)
                    V.add(vAdd)
                if len(U) > 1 or len(V) > 1:
                    crossBorder[uuid].append(faceIt.index())
                faceIt.next()
            except:
                cmds.warning("Face " + str(faceIt.index()) + " has no UVs")
                faceIt.next()
        selIt.next()
    return "polygon", crossBorder

def unfrozenTransforms(nodes, _):
    if not nodes:
        return "nodes", []
    
    # Batch get all node names at once
    nodeNames = _batchGetNodeNames(nodes)
    unfrozenTransforms = []
    for i, node in enumerate(nodes):
        nodeName = nodeNames[i]
        if nodeName:
            translation = cmds.xform(
                nodeName, q=True, worldSpace=True, translation=True)
            rotation = cmds.xform(nodeName, q=True, worldSpace=True, rotation=True)
            scale = cmds.xform(nodeName, q=True, worldSpace=True, scale=True)
            if translation != [0.0, 0.0, 0.0] or rotation != [0.0, 0.0, 0.0] or scale != [1.0, 1.0, 1.0]:
                unfrozenTransforms.append(node)
    return "nodes", unfrozenTransforms

def layers(nodes, _):
    """Check for display layers and animation layers (like RigX) - finds all layers except defaults"""
    # Get all display layers directly (like RigX DisplayLayers validation)
    # Note: nodes parameter is ignored - we check all layers in scene
    try:
        all_layer_uuids = []
        layer_info = []  # Store (uuid, name, type) for better display
        
        # Check display layers
        all_display_layers = cmds.ls(type="displayLayer") or []
        for layer in all_display_layers:
            # Check both "defaultLayer" and "default" (Maya sometimes uses different names)
            if layer not in ["defaultLayer", "default"]:
                try:
                    uuid = cmds.ls(layer, uuid=True)
                    if uuid:
                        all_layer_uuids.append(uuid[0])
                        layer_info.append((uuid[0], layer, "displayLayer"))
                except Exception as e:
                    print(f"Warning: Could not get UUID for display layer '{layer}': {e}")
        
        # Check animation layers
        try:
            anim_layers = cmds.ls(type="animLayer") or []
            for anim_layer in anim_layers:
                # Skip default animation layer if it exists
                if anim_layer not in ["BaseAnimation"]:
                    try:
                        uuid = cmds.ls(anim_layer, uuid=True)
                        if uuid:
                            all_layer_uuids.append(uuid[0])
                            layer_info.append((uuid[0], anim_layer, "animLayer"))
                    except Exception as e:
                        print(f"Warning: Could not get UUID for animation layer '{anim_layer}': {e}")
        except Exception as e:
            print(f"Warning: Could not check animation layers: {e}")
        
        # Store layer info in a global cache for name retrieval
        global _layer_info_cache
        _layer_info_cache = {uuid: (name, layer_type) for uuid, name, layer_type in layer_info}
        
        return "nodes", all_layer_uuids
    except Exception as e:
        print(f"Error in layers validation: {e}")
        return "nodes", []

# Cache for layer info (uuid -> (name, type))
_layer_info_cache = {}

def _getLayerName(uuid):
    """Get layer name from UUID using cache"""
    global _layer_info_cache
    if uuid in _layer_info_cache:
        name, layer_type = _layer_info_cache[uuid]
        return name, layer_type
    # Fallback to standard UUID lookup
    try:
        name = cmds.ls(uuid, uuid=True)
        if name:
            return name[0], "unknown"
    except:
        pass
    return None, None

def _clearLayerInfoCache():
    """Clear the layer info cache"""
    global _layer_info_cache
    _layer_info_cache.clear()

def shaders(transformNodes, _):
    """Check for meshes with custom shaders (not initialShadingGroup) and unused shader nodes"""
    issues = []
    
    # Part 1: Check for meshes with custom shaders
    if transformNodes:
        # Batch get all node names at once
        nodeNames = _batchGetNodeNames(transformNodes)
        for i, node in enumerate(transformNodes):
            if i >= len(nodeNames):
                continue
            nodeName = nodeNames[i]
            if nodeName:
                try:
                    # Get shape nodes for this transform
                    shapes = cmds.listRelatives(nodeName, shapes=True, fullPath=True) or []
                    for shape in shapes:
                        # Check if it's a mesh
                        if cmds.nodeType(shape) == 'mesh':
                            # Get shading groups connected to this mesh
                            shadingGrps = cmds.listConnections(shape, type='shadingEngine') or []
                            if shadingGrps:
                                # Check if it's not using initialShadingGroup
                                if shadingGrps[0] != 'initialShadingGroup':
                                    # Return the node name directly (not UUID) for better display
                                    # Get long name to ensure uniqueness
                                    long_name = cmds.ls(nodeName, long=True)
                                    if long_name:
                                        issues.append(long_name[0])
                                    else:
                                        issues.append(nodeName)
                                    break  # Only add the transform once even if it has multiple shapes
                except Exception as e:
                    print(f"Warning: Error checking shaders for {nodeName}: {e}")
                    pass
    
    # Part 2: Check for unused materials using RigX logic
    try:
        # Get all materials in scene
        to_check_list = cmds.ls(selection=False, materials=True) or []
        
        if to_check_list and len(to_check_list) > 3:  # More than default materials
            # Getting data to analyse
            default_mat_list = ['lambert1', 'standardSurface1', 'particleCloud1']
            all_mat_list = list(set(to_check_list) - set(default_mat_list))
            
            # Get used materials by checking shadingEngine connections to geometry (RigX logic)
            used_mat_list = []
            for material in all_mat_list:
                # Get the shadingEngine connected to this material
                shading_engines = cmds.listConnections(material, type='shadingEngine') or []
                for sg in shading_engines:
                    # Check if the shadingEngine has any geometry members
                    members = cmds.sets(sg, query=True) or []
                    if members:
                        # Check if any members are actual geometry (mesh, nurbsSurface, etc.)
                        for member in members:
                            if cmds.objectType(member) in ['mesh', 'nurbsSurface', 'nurbsCurve']:
                                used_mat_list.append(material)
                                break
                        if material in used_mat_list:
                            break
            
            # Get truly unused materials
            unused_mat_list = list(set(all_mat_list) - set(used_mat_list))
            
            # Return material names directly (not UUIDs) for better display
            # The UI will handle conversion if needed
            for material in unused_mat_list:
                try:
                    # Get long name to ensure uniqueness
                    long_name = cmds.ls(material, long=True)
                    if long_name:
                        issues.append(long_name[0])
                    else:
                        issues.append(material)
                except:
                    issues.append(material)
    except Exception as e:
        print(f"Warning: Error checking for unused materials: {e}")
    
    return "nodes", issues

def history(nodes, _):
    if not nodes:
        return "nodes", []
    
    nodeNames = _batchGetNodeNames(nodes)
    history = []
    for i, node in enumerate(nodes):
        if i >= len(nodeNames):
            continue
        nodeName = nodeNames[i]
        if not nodeName:
            continue
        try:
            shape = cmds.listRelatives(nodeName, shapes=True, fullPath=True)
            if not shape or cmds.nodeType(shape[0]) != 'mesh':
                continue
            shapeNode = shape[0]
            hist = cmds.listHistory(shapeNode)
            if hist is None:
                hist = []
            if len(hist) > 1:
                history.append(node)
        except Exception:
            continue
    return "nodes", history

def uncenteredPivots(nodes, _):
    """Check for transforms with pivots not centered to their geometry's bounding box"""
    if not nodes:
        return "nodes", []
    
    # Batch get all node names at once
    nodeNames = _batchGetNodeNames(nodes)
    uncenteredPivots = []
    tolerance = 0.0001  # Small tolerance for floating point comparison
    
    for i, node in enumerate(nodes):
        if i >= len(nodeNames):
            continue
        nodeName = nodeNames[i]
        if nodeName:
            try:
                # Get the geometry's bounding box center
                bbox = cmds.xform(nodeName, query=True, boundingBox=True, worldSpace=True)
                if bbox:
                    # Calculate bounding box center
                    center_x = (bbox[0] + bbox[3]) / 2.0
                    center_y = (bbox[1] + bbox[4]) / 2.0
                    center_z = (bbox[2] + bbox[5]) / 2.0
                    bbox_center = [center_x, center_y, center_z]
                    
                    # Get current rotate pivot position
                    rotate_pivot = cmds.xform(nodeName, query=True, worldSpace=True, rotatePivot=True)
                    
                    # Check if pivot is at the bounding box center (with tolerance)
                    is_uncentered = False
                    if rotate_pivot:
                        if (abs(rotate_pivot[0] - bbox_center[0]) > tolerance or 
                            abs(rotate_pivot[1] - bbox_center[1]) > tolerance or 
                            abs(rotate_pivot[2] - bbox_center[2]) > tolerance):
                            is_uncentered = True
                    
                    if is_uncentered:
                        uncenteredPivots.append(node)
            except Exception as e:
                print(f"Warning: Error checking pivot for {nodeName}: {e}")
                pass
    return "nodes", uncenteredPivots


def emptyGroups(nodes, _):
    """Check for transform nodes that have no children (empty groups)"""
    if not nodes:
        return "nodes", []
    
    # Batch get all node names at once
    nodeNames = _batchGetNodeNames(nodes)
    emptyGroups = []
    skip_names = ['persp', 'top', 'front', 'side', 'bottom', 'back', 'left']
    
    for i, node in enumerate(nodes):
        if i >= len(nodeNames):
            continue
        nodeName = nodeNames[i]
        if not nodeName:
            continue
            
        try:
            # Skip default Maya cameras
            short_name = nodeName.split('|')[-1]
            if short_name in skip_names:
                continue
            
            # Check if node has any children (not descendants - just direct children)
            # Empty groups have no children at all (including shape nodes)
            children = cmds.listRelatives(nodeName, children=True, fullPath=True)
            
            # Also check for shape nodes - if it has shapes, it's not an empty group
            shapes = cmds.listRelatives(nodeName, shapes=True, fullPath=True)
            
            # If no children AND no shapes, it's an empty group
            if not children and not shapes:
                # Verify it's a transform node
                node_type = cmds.nodeType(nodeName)
                if node_type == 'transform':
                    emptyGroups.append(node)
        except Exception as e:
            print(f"Warning: Error checking empty group for {nodeName}: {e}")
            pass
    
    return "nodes", emptyGroups

def parentGeometry(transformNodes, _):
    if not transformNodes:
        return "nodes", []
    
    # Batch get all node names at once
    nodeNames = _batchGetNodeNames(transformNodes)
    parentGeometry = []
    for i, node in enumerate(transformNodes):
        nodeName = nodeNames[i]
        if nodeName:
            parents = cmds.listRelatives(nodeName, p=True, fullPath=True)
            if parents:
                for parent in parents:
                    children = cmds.listRelatives(parent, fullPath=True)
                    for child in children:
                        if cmds.nodeType(child) == 'mesh':
                            parentGeometry.append(node)
    return "nodes", parentGeometry
