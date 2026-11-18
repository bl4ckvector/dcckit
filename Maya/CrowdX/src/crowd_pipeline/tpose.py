"""
T-Pose module for CrowdX.
Sets specified joints to given rotation values to achieve a T-pose stance.
"""

import maya.cmds as cmds


DEFAULT_ARM_JOINTS = [
    {"joint": "LeftShoulder",  "rx": 0.0, "ry": 0.0, "rz": 0.0},
    {"joint": "LeftArm",       "rx": 0.0, "ry": 0.0, "rz": 0.0},
    {"joint": "LeftForeArm",   "rx": 0.0, "ry": 0.0, "rz": 0.0},
    {"joint": "RightShoulder", "rx": 0.0, "ry": 0.0, "rz": 0.0},
    {"joint": "RightArm",      "rx": 0.0, "ry": 0.0, "rz": 0.0},
    {"joint": "RightForeArm",  "rx": 0.0, "ry": 0.0, "rz": 0.0},
]


def find_joint(name, namespace=None):
    """
    Locate a joint by short name.
    Tries namespace-qualified name first, then bare name, then wildcard search.
    """
    if namespace:
        qualified = f"{namespace}:{name}"
        if cmds.objExists(qualified):
            return qualified

    if cmds.objExists(name):
        return name

    matches = cmds.ls(f"*:{name}", type="joint") or []
    if len(matches) == 1:
        return matches[0]

    matches = cmds.ls(name, type="joint") or []
    if len(matches) == 1:
        return matches[0]

    return None


def set_tpose(joint_rotations, namespace=None):
    """
    Apply rotation values to each joint entry.

    Parameters
    ----------
    joint_rotations : list of dict  {"joint": str, "rx": float, "ry": float, "rz": float}
    namespace       : str | None    Crowd skeleton namespace to try first.

    Returns list of log strings.
    """
    log = []
    cmds.undoInfo(openChunk=True)
    try:
        for entry in joint_rotations:
            joint_name = entry["joint"]
            rx = float(entry.get("rx", 0.0))
            ry = float(entry.get("ry", 0.0))
            rz = float(entry.get("rz", 0.0))

            resolved = find_joint(joint_name, namespace)
            if not resolved:
                log.append(f"  SKIP: '{joint_name}' not found in scene")
                continue

            applied = []
            for attr, val in (("rx", rx), ("ry", ry), ("rz", rz)):
                attr_path = f"{resolved}.{attr}"
                try:
                    if cmds.getAttr(attr_path, lock=True):
                        cmds.setAttr(attr_path, lock=False)
                    cmds.setAttr(attr_path, val)
                    applied.append(f"{attr}={val:.3f}")
                except Exception as e:
                    log.append(f"  Warning: {joint_name}.{attr}: {e}")

            if applied:
                log.append(f"  OK: {joint_name}  {', '.join(applied)}")
    finally:
        cmds.undoInfo(closeChunk=True)

    return log


def get_current_rotations(joint_names, namespace=None):
    """
    Read the current rx/ry/rz values for the given joints from the scene.
    Returns list of dicts matching the joint_rotations format.
    """
    result = []
    for name in joint_names:
        resolved = find_joint(name, namespace)
        if resolved:
            rx = cmds.getAttr(f"{resolved}.rx")
            ry = cmds.getAttr(f"{resolved}.ry")
            rz = cmds.getAttr(f"{resolved}.rz")
        else:
            rx = ry = rz = 0.0
        result.append({"joint": name, "rx": rx, "ry": ry, "rz": rz})
    return result
