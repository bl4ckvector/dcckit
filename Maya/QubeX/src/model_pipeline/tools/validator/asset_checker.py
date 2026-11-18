import os
import maya.cmds as cmds

from common_utils.jobs_utils import get_current_job

DESCRIPTION = "Asset Checker: derive asset from JOB_PATH, verify/rename top node to match."


def _resolve_asset_name() -> str:
    """Return the asset name from the current Metal job, or 'unknown' if unavailable."""
    try:
        job = get_current_job()
        return (job.asset or "").strip() or "unknown"
    except Exception:
        return "unknown"


def _set_qubex_env(asset_name: str) -> None:
    """Publish resolved job identifiers as QUBEX_* environment variables."""
    try:
        job = get_current_job()
        os.environ["QUBEX_SHOW"]       = job.show       or ""
        os.environ["QUBEX_ASSET"]      = job.asset      or ""
        os.environ["QUBEX_DEPARTMENT"] = job.department or ""
    except Exception:
        os.environ["QUBEX_SHOW"]       = ""
        os.environ["QUBEX_ASSET"]      = asset_name if asset_name != "unknown" else ""
        os.environ["QUBEX_DEPARTMENT"] = ""


def run_validation(mode="check", objList=None, action=None):
    issues = []

    def _short_non_ns(name):
        n = name.split('|')[-1]
        return n.split(':')[-1]

    def _filtered_top_nodes():
        excluded = {"persp", "top", "front", "side"}
        result = []
        for node in (cmds.ls(assemblies=True) or []):
            if node in excluded:
                continue
            shapes = cmds.listRelatives(node, shapes=True) or []
            if any(cmds.nodeType(s) == "camera" for s in shapes):
                continue
            result.append(node)
        return result

    if mode == "check":
        try:
            asset_name = _resolve_asset_name()
            _set_qubex_env(asset_name)

            if asset_name == "unknown":
                return {
                    "status": "error",
                    "message": "Top node check failed: asset unknown (JOB_PATH not set)",
                    "issues": [{"object": "TopNode",
                                "message": "Asset unknown; cannot verify top node",
                                "fixed": False}],
                    "total_issues": 1,
                }

            normalized = [_short_non_ns(n) for n in _filtered_top_nodes()]
            exact_match = next((n for n in normalized if n.lower() == asset_name.lower()), None)

            if not exact_match:
                return {
                    "status": "error",
                    "message": f"Top group prefix is not matching with '{asset_name}'. Please update it manually according to the asset.",
                    "issues": [{"object": "TopNode",
                                "message": f"Top group prefix is not matching with '{asset_name}'. Please update it manually according to the asset.",
                                "fixed": False}],
                    "total_issues": 1,
                }

            return {
                "status": "success",
                "issues": [{"object": exact_match,
                            "message": f"Top node '{exact_match}' matches asset '{asset_name}'",
                            "fixed": True}],
                "total_issues": 1,
            }
        except Exception as e:
            return {"status": "error", "message": f"TopNode check failed: {e}", "total_issues": 1}

    if mode == "fix":
        try:
            asset_name = _resolve_asset_name()

            if asset_name == "unknown":
                return {
                    "status": "error",
                    "message": "Cannot fix: asset unknown (JOB_PATH not set)",
                    "issues": [{"object": "TopNode",
                                "message": "Asset unknown; cannot rename top node",
                                "fixed": False}],
                    "total_issues": 1,
                }

            filtered = _filtered_top_nodes()
            if not filtered:
                return {
                    "status": "error",
                    "message": "Cannot fix: no top-level nodes found",
                    "issues": [{"object": "TopNode",
                                "message": "No top-level outliner groups to rename",
                                "fixed": False}],
                    "total_issues": 1,
                }

            normalized = [_short_non_ns(n) for n in filtered]
            for node in normalized:
                if node.lower() == asset_name.lower():
                    return {
                        "status": "success",
                        "issues": [{"object": node,
                                    "message": f"Top node '{node}' already matches asset name '{asset_name}'",
                                    "fixed": True}],
                        "total_issues": 1,
                    }

            source_node = None
            for dag in filtered:
                if _short_non_ns(dag).lower() == asset_name.lower():
                    source_node = dag
                    break
            if source_node is None:
                for dag in filtered:
                    if asset_name.lower() in _short_non_ns(dag).lower():
                        source_node = dag
                        break
            if source_node is None and len(filtered) == 1:
                source_node = filtered[0]
            if source_node is None:
                return {
                    "status": "error",
                    "message": "Cannot auto-fix: multiple top-level nodes present",
                    "issues": [{"object": "TopNode",
                                "message": f"Found multiple top nodes: {', '.join(normalized)}",
                                "fixed": False}],
                    "total_issues": 1,
                }

            if cmds.objExists(asset_name) and source_node != asset_name:
                return {
                    "status": "error",
                    "message": f"Cannot fix: node named '{asset_name}' already exists",
                    "issues": [{"object": source_node,
                                "message": f"Target name '{asset_name}' already exists",
                                "fixed": False}],
                    "total_issues": 1,
                }

            try:
                new_name = cmds.rename(source_node, asset_name)
                fixed = (new_name.split('|')[-1] == asset_name)
                return {
                    "status": "success" if fixed else "error",
                    "issues": [{"object": new_name,
                                "message": f"Renamed top node to '{asset_name}'" if fixed
                                           else f"Rename did not result in exact name '{asset_name}'",
                                "fixed": fixed}],
                    "total_issues": 1,
                }
            except Exception as e:
                return {
                    "status": "error",
                    "message": f"Rename failed: {e}",
                    "issues": [{"object": source_node,
                                "message": f"Failed to rename to '{asset_name}'",
                                "fixed": False}],
                    "total_issues": 1,
                }
        except Exception as e:
            return {"status": "error", "message": f"TopNode fix failed: {e}", "total_issues": 1}

    return {"status": "success", "issues": issues, "total_issues": len(issues)}
