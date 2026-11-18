import maya.cmds as cmds

from common_utils.jobs_utils import get_current_job


def get_character_name():
    """Get character name from JOB_PATH. Falls back to first non-camera world-root node."""
    try:
        job = get_current_job()
        name = job.asset or ""
        if name:
            return name
    except Exception:
        pass

    try:
        excluded = {"persp", "top", "front", "side"}
        for node in (cmds.ls(assemblies=True) or []):
            short = (cmds.ls(node, shortNames=True) or [node])[0]
            if short in excluded:
                continue
            shapes = cmds.listRelatives(node, shapes=True) or []
            if not any(cmds.nodeType(s) == "camera" for s in shapes):
                return short
    except Exception:
        pass

    return ""


def rename_set_if_exists(old_name, new_name):
    """Rename an existing set if it exists and new name doesn't exist. Returns actual set name."""
    if not new_name or new_name == old_name:
        return new_name if new_name else old_name
    if cmds.objExists(new_name):
        return new_name
    if cmds.objExists(old_name):
        if "top" in old_name.lower():
            return old_name
        try:
            cmds.rename(old_name, new_name)
            return new_name
        except Exception:
            return old_name
    return new_name
