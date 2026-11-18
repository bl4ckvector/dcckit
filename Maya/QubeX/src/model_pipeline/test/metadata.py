def get_geometry_sets(asset_name=None):
    """
    Get geometry sets from the Maya scene.
    For models: looks specifically for '<assetName>GeometrySet'.
    Returns a dictionary with set names as keys and list of members as values.
    Geometry sets are sets that contain mesh transforms, mesh shapes, or mesh components.
    
    Args:
        asset_name: Optional asset name. If provided, only looks for '<assetName>GeometrySet'.
    """
    geometry_sets = {}
    try:
        # If asset_name is provided, look specifically for '<assetName>GeometrySet'
        if asset_name:
            target_set_name = f"{asset_name}GeometrySet"
            if cmds.objExists(target_set_name):
                try:
                    members = cmds.sets(target_set_name, query=True) or []
                    geometry_members = []
                    
                    for member in members:
                        try:
                            # Check if member is a mesh shape
                            if cmds.nodeType(member) == "mesh":
                                geometry_members.append(member)
                            # Check if member is a transform with mesh shape
                            elif cmds.nodeType(member) == "transform":
                                shapes = cmds.listRelatives(member, shapes=True, type="mesh", fullPath=False) or []
                                if shapes:
                                    # Add transform name (not shape)
                                    geometry_members.append(member.split("|")[-1])
                            # Check for component selections (e.g., "mesh.vtx[0:5]", "pSphere1.f[0:10]")
                            elif "." in member:
                                # Extract the object name from component
                                obj_name = member.split(".")[0]
                                if cmds.objExists(obj_name):
                                    obj_type = cmds.nodeType(obj_name)
                                    if obj_type == "transform":
                                        shapes = cmds.listRelatives(obj_name, shapes=True, type="mesh") or []
                                        if shapes:
                                            geometry_members.append(member)
                                    elif obj_type == "mesh":
                                        geometry_members.append(member)
                        except Exception:
                            # Skip problematic members
                            continue
                    
                    if geometry_members:
                        # Store short name for cleaner metadata
                        geometry_sets[target_set_name] = list(set(geometry_members))  # Use set to remove duplicates
                        print(f"[✓] Found geometry set: {target_set_name} with {len(geometry_members)} member(s)")
                    else:
                        print(f"[INFO] Geometry set '{target_set_name}' exists but contains no geometry members")
                except Exception as e:
                    print(f"[WARNING] Failed to query geometry set '{target_set_name}': {e}")
            else:
                print(f"[INFO] Geometry set '{target_set_name}' not found in scene")
            return geometry_sets
        
        # If no asset_name provided, get all geometry sets (legacy behavior)
        # Get all sets in the scene (exclude default sets like 'defaultObjectSet', 'defaultLightSet', etc.)
        all_sets = cmds.ls(sets=True)
        default_sets = ['defaultObjectSet', 'defaultLightSet', 'defaultShaderList1', 'initialParticleSE', 'initialShadingGroup']
        
        for set_name in all_sets:
            # Skip default Maya sets
            if set_name in default_sets:
                continue
            
            try:
                # Check if it's a geometry set (typically contains mesh components or meshes)
                members = cmds.sets(set_name, query=True) or []
                
                # Filter to only include geometry-related sets
                # Geometry sets typically contain mesh nodes or mesh components
                geometry_members = []
                for member in members:
                    try:
                        # Check if member is a mesh shape
                        if cmds.nodeType(member) == "mesh":
                            geometry_members.append(member)
                        # Check if member is a transform with mesh shape
                        elif cmds.nodeType(member) == "transform":
                            shapes = cmds.listRelatives(member, shapes=True, type="mesh", fullPath=False) or []
                            if shapes:
                                # Add transform name (not shape)
                                geometry_members.append(member.split("|")[-1])
                        # Check for component selections (e.g., "mesh.vtx[0:5]", "pSphere1.f[0:10]")
                        elif "." in member:
                            # Extract the object name from component
                            obj_name = member.split(".")[0]
                            if cmds.objExists(obj_name):
                                obj_type = cmds.nodeType(obj_name)
                                if obj_type == "transform":
                                    shapes = cmds.listRelatives(obj_name, shapes=True, type="mesh") or []
                                    if shapes:
                                        geometry_members.append(member)
                                elif obj_type == "mesh":
                                    geometry_members.append(member)
                    except Exception:
                        # Skip problematic members
                        continue
                
                if geometry_members:
                    # Store short names for cleaner metadata
                    geometry_sets[set_name.split("|")[-1]] = list(set(geometry_members))  # Use set to remove duplicates
            except Exception as e:
                # Skip sets that can't be queried
                continue
        
        return geometry_sets
    except Exception as e:
        print(f"[WARNING] Failed to get geometry sets: {e}")
        return {}

def get_joint_data():
    """
    Get all joints/bones from the Maya scene.
    Returns a list of joint names with their hierarchy information.
    """
    joints_data = []
    try:
        # Get all joints in the scene
        all_joints = cmds.ls(type="joint", long=True) or []
        
        for joint in all_joints:
            try:
                joint_info = {
                    "name": joint.split("|")[-1],  # Short name
                    "fullPath": joint,  # Long name
                    "parent": None
                }
                
                # Get parent joint
                parent = cmds.listRelatives(joint, parent=True, type="joint")
                if parent:
                    joint_info["parent"] = parent[0].split("|")[-1]
                
                joints_data.append(joint_info)
            except Exception as e:
                continue
        
        return joints_data
    except Exception as e:
        print(f"[WARNING] Failed to get joint data: {e}")
        return []

def get_mesh_data():
    """
    Get all mesh data from the Maya scene.
    Returns a list of mesh transform nodes (not shapes).
    """
    meshes_data = []
    try:
        # Get all mesh shapes
        mesh_shapes = cmds.ls(type="mesh", long=True) or []
        
        for mesh_shape in mesh_shapes:
            try:
                # Get the transform parent of the mesh shape
                transform = cmds.listRelatives(mesh_shape, parent=True, fullPath=True)
                if transform:
                    mesh_name = transform[0].split("|")[-1]
                    full_path = transform[0]
                    
                    # Get vertex count
                    vertex_count = cmds.polyEvaluate(mesh_shape, vertex=True) if cmds.objExists(mesh_shape) else 0
                    
                    mesh_info = {
                        "name": mesh_name,
                        "fullPath": full_path,
                        "vertexCount": int(vertex_count) if vertex_count else 0
                    }
                    meshes_data.append(mesh_info)
            except Exception as e:
                continue
        
        return meshes_data
    except Exception as e:
        print(f"[WARNING] Failed to get mesh data: {e}")
        return []

def create_release_metadata(path,asset=None, variant=None,comment="N/A", department=None):
    """
    Creates a metadata.json file with release information in the specified path.
    Includes geometry set data based on department:
    - Model: Geometry sets from the file
    - Rig: Bone/joint data and mesh data
    """
    try:
        variant = get_variant_from_selection() if variant is None else variant
    except Exception as e:
        print(f"[ERROR] Failed to get variant: {e}")
        variant = "Base"

    # Get department from parameter or job info
    if department is None:
        department = get_job_info().get("department", "")

    metadata = {
        "Author": get_user_name_from_machine(),
        "Time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Asset": get_job_info().get("asset") if asset is None else asset,
        "Department": department,
        "Version": os.path.basename(path),
        "Path": str(path),
        "Variant": variant,
        "Rig": get_rig_from_selection() if get_rig_from_selection() else "N/A",
        "Comment": comment
    }

    # Add geometry set data based on department
    if department.lower() == "model":
        # For model publishes: get geometry set from '<assetName>GeometrySet'
        asset = metadata.get("Asset")
        if asset:
            geometry_sets = get_geometry_sets(asset_name=asset)
            if geometry_sets:
                metadata["GeometrySets"] = geometry_sets
                print(f"[✓] Found geometry set data for asset '{asset}'")
            else:
                metadata["GeometrySets"] = {}
                print(f"[INFO] No geometry set found for asset '{asset}' (expected: '{asset}GeometrySet')")
        else:
            metadata["GeometrySets"] = {}
            print("[WARNING] No asset name available to search for geometry set")
    
    elif department.lower() == "rig":
        # For rig publishes: get joint data and mesh data
        joints_data = get_joint_data()
        meshes_data = get_mesh_data()
        
        if joints_data:
            metadata["Joints"] = joints_data
            print(f"[✓] Found {len(joints_data)} joint(s) for metadata")
        else:
            metadata["Joints"] = []
            print("[INFO] No joints found in scene")
        
        if meshes_data:
            metadata["Meshes"] = meshes_data
            print(f"[✓] Found {len(meshes_data)} mesh(es) for metadata")
        else:
            metadata["Meshes"] = []
            print("[INFO] No meshes found in scene")

    metadata_file = os.path.join(path, "metadata.json")
    try:
        with open(metadata_file, "w") as f:
            json.dump(metadata, f, indent=4)
        print(f"[✓] Metadata saved to: {metadata_file}")
    except Exception as e:
        cmds.warning(f"Failed to save metadata: {e}")