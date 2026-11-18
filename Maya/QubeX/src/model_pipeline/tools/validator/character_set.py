"""
CharacterSet Validation Module (QubeX)
Validates that main set and geometry set exist (geometry set under main).
"""

import maya.cmds as cmds

DESCRIPTION = "Validate character sets (main set and geometry set under it)."

# Example names; change as needed for your pipeline
MAIN_SET = "charHumanSets"
GEOMETRY_SET = "charHumanGeometrySet"


def run_validation(mode="check", objList=None):
    """Look for MAIN_SET and GEOMETRY_SET (geometry set under main). Both there = pass, else fail."""
    issues = []
    try:
        main_ok = bool(cmds.ls(MAIN_SET, type="objectSet"))
        geom_ok = bool(cmds.ls(GEOMETRY_SET, type="objectSet"))
        under_ok = False
        if main_ok and geom_ok:
            members = cmds.sets(MAIN_SET, query=True) or []
            under_ok = GEOMETRY_SET in members

        if main_ok and geom_ok and under_ok:
            issues.append({
                "object": MAIN_SET,
                "message": "Found '{}' and '{}' (geometry under main)".format(MAIN_SET, GEOMETRY_SET),
                "fixed": True
            })
        else:
            if not main_ok:
                issues.append({"object": "Scene", "message": "Missing '{}'".format(MAIN_SET), "fixed": False})
            if not geom_ok:
                issues.append({"object": "Scene", "message": "Missing '{}'".format(GEOMETRY_SET), "fixed": False})
            if main_ok and geom_ok and not under_ok:
                issues.append({
                    "object": "Scene",
                    "message": "'{}' must be a member of '{}'".format(GEOMETRY_SET, MAIN_SET),
                    "fixed": False
                })
    except Exception as e:
        issues.append({"object": "Scene", "message": "Error: {}".format(str(e)), "fixed": False})
    total_issues = sum(1 for i in issues if not i.get("fixed", False))
    return {"status": "success", "issues": issues, "total_checked": 2, "total_issues": total_issues}
