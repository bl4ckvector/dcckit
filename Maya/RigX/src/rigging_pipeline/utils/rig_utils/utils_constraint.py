"""
Constraint utility functions for RigX pipeline.
Contains helper functions for exporting and importing constraint data.
"""
import maya.cmds as cmds

# Constraint type constants
CONSTRAINT_TYPES = [
    "parentConstraint",
    "pointConstraint",
    "orientConstraint",
    "aimConstraint",
    "scaleConstraint",
    "geometryConstraint",
    "normalConstraint",
    "tangentConstraint",
    "poleVectorConstraint"
]

CONSTRAINT_TYPES_WITH_MAINTAIN_OFFSET = [
    "parentConstraint",
    "pointConstraint",
    "orientConstraint",
    "aimConstraint",
    "scaleConstraint"
]

CONSTRAINT_TYPES_WITH_WEIGHTS = [
    "parentConstraint",
    "pointConstraint",
    "orientConstraint",
    "aimConstraint",
    "scaleConstraint"
]


# Constraint helper functions
def get_all_nodes_in_group(group_name):
    """Get all nodes in a group including the group itself and all descendants."""
    all_descendants = cmds.listRelatives(group_name, allDescendents=True, fullPath=True) or []
    return [group_name] + all_descendants


def find_constraint_nodes(nodes, constraint_types):
    """Find all constraint nodes from a list of nodes."""
    constraint_nodes = []
    for node in nodes:
        try:
            node_type = cmds.nodeType(node)
            if node_type in constraint_types:
                constraint_nodes.append(node)
                print(f"Found constraint: {node} (type: {node_type})")
        except Exception:
            continue
    return constraint_nodes


def query_constraint_sources(constraint, constraint_type):
    """Query source objects (targets) from a constraint node."""
    query_map = {
        "parentConstraint": lambda c: cmds.parentConstraint(c, query=True, targetList=True) or [],
        "pointConstraint": lambda c: cmds.pointConstraint(c, query=True, targetList=True) or [],
        "orientConstraint": lambda c: cmds.orientConstraint(c, query=True, targetList=True) or [],
        "aimConstraint": lambda c: cmds.aimConstraint(c, query=True, targetList=True) or [],
        "scaleConstraint": lambda c: cmds.scaleConstraint(c, query=True, targetList=True) or [],
        "geometryConstraint": lambda c: cmds.geometryConstraint(c, query=True, targetList=True) or [],
        "normalConstraint": lambda c: cmds.normalConstraint(c, query=True, targetList=True) or [],
        "tangentConstraint": lambda c: cmds.tangentConstraint(c, query=True, targetList=True) or [],
        "poleVectorConstraint": lambda c: cmds.poleVectorConstraint(c, query=True, targetList=True) or []
    }
    
    query_func = query_map.get(constraint_type)
    if query_func:
        try:
            return query_func(constraint)
        except Exception as e:
            print(f"Warning: Could not get sources for {constraint}: {e}")
    return []


def query_constraint_maintain_offset(constraint, constraint_type):
    """Query maintainOffset value from a constraint node."""
    if constraint_type not in CONSTRAINT_TYPES_WITH_MAINTAIN_OFFSET:
        return False
    
    # Map constraint types to their rest attribute names
    rest_attr_map = {
        "parentConstraint": "restTranslate",
        "pointConstraint": "restTranslate",
        "orientConstraint": "restRotate",
        "aimConstraint": "restRotate",
        "scaleConstraint": "restScale"
    }
    
    rest_attr = rest_attr_map.get(constraint_type)
    if rest_attr:
        try:
            return cmds.attributeQuery(rest_attr, node=constraint, exists=True)
        except Exception:
            return False
    return False


def query_constraint_weights(constraint, constraint_type):
    """Query weights from a constraint node."""
    if constraint_type not in CONSTRAINT_TYPES_WITH_WEIGHTS:
        return []
    
    query_map = {
        "parentConstraint": lambda c: cmds.parentConstraint(c, query=True, weightAliasList=True) or [],
        "pointConstraint": lambda c: cmds.pointConstraint(c, query=True, weightAliasList=True) or [],
        "orientConstraint": lambda c: cmds.orientConstraint(c, query=True, weightAliasList=True) or [],
        "aimConstraint": lambda c: cmds.aimConstraint(c, query=True, weightAliasList=True) or [],
        "scaleConstraint": lambda c: cmds.scaleConstraint(c, query=True, weightAliasList=True) or []
    }
    
    query_func = query_map.get(constraint_type)
    if query_func:
        try:
            weight_attrs = query_func(constraint)
            weights = []
            for weight_attr in weight_attrs:
                try:
                    weight_value = cmds.getAttr(f"{constraint}.{weight_attr}")
                    weights.append(weight_value)
                except Exception:
                    weights.append(1.0)  # Default weight
            return weights
        except Exception as e:
            print(f"Warning: Could not get weights for {constraint}: {e}")
    return []


def get_constraint_destination(constraint, constraint_type):
    """Get the destination (constrained object) from a constraint node."""
    destination = None
    try:
        # Check constraint output attributes to find constrained object
        output_attrs = []
        if constraint_type in ["parentConstraint", "pointConstraint"]:
            output_attrs.extend([f"{constraint}.constraintTranslateX", f"{constraint}.constraintTranslateY", f"{constraint}.constraintTranslateZ"])
        if constraint_type in ["parentConstraint", "orientConstraint"]:
            output_attrs.extend([f"{constraint}.constraintRotateX", f"{constraint}.constraintRotateY", f"{constraint}.constraintRotateZ"])
        if constraint_type in ["parentConstraint", "scaleConstraint"]:
            output_attrs.extend([f"{constraint}.constraintScaleX", f"{constraint}.constraintScaleY", f"{constraint}.constraintScaleZ"])
        if constraint_type == "aimConstraint":
            output_attrs = [f"{constraint}.constraintRotateX", f"{constraint}.constraintRotateY", f"{constraint}.constraintRotateZ"]
        
        # Find what's connected to these output attributes
        for attr in output_attrs:
            if cmds.objExists(attr):
                connections = cmds.listConnections(attr, source=False, destination=True, plugs=True) or []
                if connections:
                    dest_node = connections[0].split(".")[0]
                    if dest_node:
                        destination = dest_node
                        break
        
        # Fallback: try to get from constraint's message connection
        if not destination:
            msg_connections = cmds.listConnections(f"{constraint}.constraintParentInverseMatrix", source=False, destination=True) or []
            if msg_connections:
                destination = msg_connections[0]
    except Exception as e:
        print(f"Warning: Could not get destination for {constraint}: {e}")
    
    return destination


def create_constraint(constraint_type, sources, destination, maintain_offset, destination_short):
    """Create a constraint node based on type."""
    create_map = {
        "parentConstraint": lambda s, d, mo: cmds.parentConstraint(s, d, maintainOffset=mo, name=f"{destination_short}_parentConstraint")[0],
        "pointConstraint": lambda s, d, mo: cmds.pointConstraint(s, d, maintainOffset=mo, name=f"{destination_short}_pointConstraint")[0],
        "orientConstraint": lambda s, d, mo: cmds.orientConstraint(s, d, maintainOffset=mo, name=f"{destination_short}_orientConstraint")[0],
        "aimConstraint": lambda s, d, mo: cmds.aimConstraint(s, d, maintainOffset=mo, name=f"{destination_short}_aimConstraint")[0],
        "scaleConstraint": lambda s, d, mo: cmds.scaleConstraint(s, d, maintainOffset=mo, name=f"{destination_short}_scaleConstraint")[0],
        "geometryConstraint": lambda s, d, mo: cmds.geometryConstraint(s, d, name=f"{destination_short}_geometryConstraint")[0],
        "normalConstraint": lambda s, d, mo: cmds.normalConstraint(s, d, name=f"{destination_short}_normalConstraint")[0],
        "tangentConstraint": lambda s, d, mo: cmds.tangentConstraint(s, d, name=f"{destination_short}_tangentConstraint")[0],
        "poleVectorConstraint": lambda s, d, mo: cmds.poleVectorConstraint(s, d, name=f"{destination_short}_poleVectorConstraint")[0]
    }
    
    create_func = create_map.get(constraint_type)
    if create_func:
        try:
            return create_func(sources, destination, maintain_offset)
        except Exception as e:
            print(f"Error creating constraint {constraint_type} for {destination_short}: {e}")
            return None
    return None


def set_constraint_weights(constraint_node, constraint_type, weights):
    """Set weights on a constraint node."""
    if constraint_type not in CONSTRAINT_TYPES_WITH_WEIGHTS or not weights:
        return
    
    query_map = {
        "parentConstraint": lambda c: cmds.parentConstraint(c, query=True, weightAliasList=True) or [],
        "pointConstraint": lambda c: cmds.pointConstraint(c, query=True, weightAliasList=True) or [],
        "orientConstraint": lambda c: cmds.orientConstraint(c, query=True, weightAliasList=True) or [],
        "aimConstraint": lambda c: cmds.aimConstraint(c, query=True, weightAliasList=True) or [],
        "scaleConstraint": lambda c: cmds.scaleConstraint(c, query=True, weightAliasList=True) or []
    }
    
    query_func = query_map.get(constraint_type)
    if query_func:
        try:
            weight_attrs = query_func(constraint_node)
            for i, weight_value in enumerate(weights):
                if i < len(weight_attrs):
                    try:
                        cmds.setAttr(f"{constraint_node}.{weight_attrs[i]}", weight_value)
                    except Exception as e:
                        print(f"Warning: Could not set weight for {weight_attrs[i]}: {e}")
        except Exception as e:
            print(f"Warning: Could not apply weights to constraint: {e}")

