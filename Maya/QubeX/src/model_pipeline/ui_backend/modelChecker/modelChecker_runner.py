"""
Shared runner logic for Model Checker and QubeX Validator.

Provides commandToRun and parseErrors so both UIs use the same validation
and error-parsing code paths.
"""

import maya.cmds as cmds
import maya.api.OpenMaya as om

from . import modelChecker_commands as mcc


def get_global_nodes():
    """Return list of transform UUIDs to check (excludes default cameras). Same as ModelChecker UI filterGetAllNodes."""
    all_nodes = cmds.ls(transforms=True, long=True)
    usable = []
    for node in all_nodes:
        if node not in {"|front", "|persp", "|top", "|side"}:
            uuid = cmds.ls(node, uuid=True)
            if uuid:
                usable.append(uuid[0])
    return usable


def get_selection_nodes():
    """Return list of transform UUIDs for current selection (including hierarchy)."""
    selected = cmds.ls(selection=True, uuid=True, type="transform")
    if not selected:
        return []
    return _select_hierarchy(selected)


def _select_hierarchy(nodes):
    """Expand node list to include all descendants. Same as ModelChecker UI selectHierachy."""
    hierarchy = set()
    for node in nodes:
        name = cmds.ls(node, uuid=True, long=True)
        if name:
            name = name[0]
            children = cmds.listRelatives(name, type="transform", allDescendents=True, fullPath=True) or []
            if children:
                for child in children:
                    uid = cmds.ls(child, uuid=True)
                    if uid:
                        hierarchy.add(uid[0])
            hierarchy.add(node)
    return list(hierarchy)


def command_to_run(commands, nodes):
    """
    Run modelChecker commands on the given nodes. Same logic as ModelChecker UI commandToRun.

    Args:
        commands: list of command names (e.g. ["triangles", "ngons"])
        nodes: list of transform UUIDs to check

    Returns:
        diagnostics: dict of command -> {"type": str, "uuids": errors}
            For "nodes" type, uuids is a list. For polygon/edge/vertex/uv, uuids is dict uuid -> [ids].
    """
    diagnostics = {}
    sl_mesh = om.MSelectionList()
    nodes = [n for n in nodes if cmds.ls(n, uuid=True)]
    long_node_names = [cmds.ls(n, uuid=True)[0] for n in nodes]
    for node in long_node_names:
        node_name = cmds.ls(node)
        if node_name:
            shapes = cmds.listRelatives(node_name, shapes=True, type="mesh")
            if shapes:
                sl_mesh.add(node)
    for command in commands:
        if hasattr(mcc, command):
            result_type, errors = getattr(mcc, command)(nodes, sl_mesh)
            diagnostics[command] = {"type": result_type, "uuids": errors}
    sl_mesh.clear()
    return diagnostics


def parse_errors(errors):
    """
    Convert diagnostics entry to a list of selectable Maya objects/components. Same as ModelChecker UI parseErrors.

    Args:
        errors: dict with "type" and "uuids" (from command_to_run result for one command)

    Returns:
        List of strings (node names or component names like "node.f[0]") suitable for cmds.select().
    """
    uuids = errors["uuids"]
    result_type = errors["type"]

    if result_type == "nodes":
        out = []
        for node in errors["uuids"]:
            cur = cmds.ls(node)
            if cur:
                out.append(cur[0])
        return out

    type_mapping = {
        "uv": ".map[{}]",
        "vertex": ".vtx[{}]",
        "edge": ".e[{}]",
        "polygon": ".f[{}]",
    }
    fmt = type_mapping.get(result_type)
    if not fmt:
        return []

    output_errors = []
    for uuid in uuids:
        node_name = cmds.ls(uuid)
        if node_name:
            for comp in uuids[uuid]:
                output_errors.append(node_name[0] + fmt.format(comp))
    return output_errors
