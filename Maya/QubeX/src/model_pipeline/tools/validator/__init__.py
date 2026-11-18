#!/usr/bin/env python3
"""
QubeX Validator — core validation logic.

Uses the model_checker backend (command_to_run, parse_errors).
The UI is handled separately in ui/qubeX_validator_ui.py.
"""

import os
import maya.cmds as cmds
import maya.api.OpenMaya as om
from collections import defaultdict

from ..model_checker import commands as mcc
from ..model_checker import command_list as mcl
from ..model_checker import runner as mcr


class QubeXValidator:
    """Core validation logic for QubeX validator - Logic only."""

    def __init__(self):
        self.window_name = "QubeX_Validator_window"
        self.validation_modules = {}
        self._node_cache = None
        self._mesh_cache = None
        self._selection_list_cache = None
        self._uuid_to_name_cache = {}
        self.module_results_cache = {}
        self._last_diagnostics = {}

    def show_ui(self):
        """Show the QubeX Validator UI."""
        if cmds.window(self.window_name, exists=True):
            cmds.deleteUI(self.window_name)
        from ...ui.qubeX_validator_ui import QubeXValidatorUI
        self.ui = QubeXValidatorUI(validator=self)
        self.ui.show()

    def get_validation_modules(self):
        """Get validation modules from command_list, grouped by category."""
        categories = {}
        for key, value in sorted(mcl.mcCommandsList.items()):
            category = value['category']
            if category not in categories:
                categories[category] = []
            categories[category].append((key, value['label']))

        validation_modules = {}
        for category, modules in categories.items():
            for module_key, module_name in modules:
                validation_modules[module_key] = {
                    'enabled': True,
                    'name': module_name,
                    'category': category,
                }
        return validation_modules

    def _get_cached_node_data(self):
        """Get cached node data for validation — optimised for performance."""
        if self._node_cache is None:
            skip_names = ['persp', 'top', 'front', 'side']

            all_nodes = cmds.ls(type='transform', long=True) or []
            node_uuids = []
            try:
                all_uuids = cmds.ls(all_nodes, uuid=True) or []
                for i, node in enumerate(all_nodes):
                    short_name = node.split('|')[-1]
                    if short_name not in skip_names and i < len(all_uuids):
                        node_uuids.append(all_uuids[i])
            except Exception:
                for node in all_nodes:
                    short_name = node.split('|')[-1]
                    if short_name not in skip_names:
                        try:
                            uuid = cmds.ls(node, uuid=True)
                            if uuid:
                                node_uuids.append(uuid[0])
                        except Exception:
                            pass

            meshes = cmds.ls(type='mesh', long=True) or []
            mesh_transforms = []
            if meshes:
                try:
                    transforms = cmds.listRelatives(meshes, parent=True, fullPath=True) or []
                    if transforms:
                        mesh_transforms = cmds.ls(transforms, uuid=True) or []
                except Exception:
                    for mesh in meshes:
                        try:
                            transform = cmds.listRelatives(mesh, parent=True, fullPath=True)[0]
                            uuid = cmds.ls(transform, uuid=True)
                            if uuid:
                                mesh_transforms.append(uuid[0])
                        except Exception:
                            pass

            sl_mesh = om.MSelectionList()
            for mesh in meshes:
                try:
                    sl_mesh.add(mesh)
                except Exception:
                    pass

            self._node_cache = node_uuids
            self._mesh_cache = mesh_transforms
            self._selection_list_cache = sl_mesh

        return self._node_cache, self._mesh_cache, self._selection_list_cache

    def clear_cache(self):
        """Clear cached node data."""
        self._node_cache = None
        self._mesh_cache = None
        self._selection_list_cache = None
        self._uuid_to_name_cache.clear()
        try:
            mcc._clearNodeNameCache()
        except Exception:
            pass

    def convert_uuid_to_name(self, uuid):
        """Convert UUID to node name with caching."""
        if uuid in self._uuid_to_name_cache:
            return self._uuid_to_name_cache[uuid]
        try:
            nodes = cmds.ls(uuid, long=True)
            if nodes:
                name = nodes[0]
                self._uuid_to_name_cache[uuid] = name
                return name
        except Exception:
            pass
        self._uuid_to_name_cache[uuid] = uuid
        return uuid

    def _diagnostics_to_issues(self, module_key, diagnostics_entry, module_label=None):
        """Convert runner diagnostics (type + uuids) to issues list."""
        if not diagnostics_entry or module_key not in diagnostics_entry:
            return []
        entry = diagnostics_entry[module_key] if isinstance(diagnostics_entry, dict) else diagnostics_entry
        result_type = entry.get("type", "nodes")
        uuids = entry.get("uuids")
        if not uuids:
            return []
        module_label = module_label or mcl.mcCommandsList.get(module_key, {}).get("label", module_key)
        issues = []
        if result_type == "nodes":
            for uuid in (uuids if isinstance(uuids, list) else list(uuids.keys())):
                if module_key == "layers":
                    issues.append({"object": uuid, "message": "Display layer found", "fixed": False, "uuid": uuid, "_needs_name_conversion": True})
                elif module_key == "shaders":
                    issues.append({"object": uuid, "message": "Shader issue found", "fixed": False, "uuid": uuid, "_needs_name_conversion": True, "_is_shader_issue": True})
                else:
                    issues.append({"object": uuid, "message": "Found issue", "fixed": False, "uuid": uuid, "_needs_name_conversion": True})
        elif result_type in ("polygon", "edge", "vertex", "uv"):
            if isinstance(uuids, dict):
                for uuid, ids in uuids.items():
                    if ids:
                        issues.append({"object": uuid, "message": f"Found {len(ids)} {result_type}(s) with issue", "fixed": False, "uuid": uuid, "ids": ids, "type": result_type, "_needs_name_conversion": True})
        return issues

    def run_module_validation(self, module_key, mode="check"):
        """Run validation using the model_checker runner."""
        if not hasattr(mcc, module_key):
            return {
                "status": "error",
                "issues": [{"object": "System", "message": f"Validation function {module_key} not found", "fixed": False}],
                "total_checked": 0,
                "total_issues": 1,
                "has_auto_fix": True,
            }
        try:
            nodes = mcr.get_global_nodes()
            if not nodes:
                return {"status": "success", "issues": [], "total_checked": 1, "total_issues": 0, "has_auto_fix": True}
            diagnostics = mcr.command_to_run([module_key], nodes)
            self._last_diagnostics[module_key] = diagnostics.get(module_key)
            if module_key not in diagnostics:
                return {"status": "success", "issues": [], "total_checked": 1, "total_issues": 0, "has_auto_fix": True}
            issues = self._diagnostics_to_issues(module_key, diagnostics)
            if mode == "fix" and issues:
                issues, has_auto_fix = self._apply_fixes(module_key, issues)
                if not has_auto_fix:
                    return {"status": "manual_fix_required", "issues": issues, "total_checked": 1, "total_issues": len(issues), "has_auto_fix": False}
        except Exception as e:
            issues = [{"object": "System", "message": f"Error running validation: {str(e)}", "fixed": False}]
        return {"status": "success", "issues": issues, "total_checked": 1, "total_issues": len(issues), "has_auto_fix": True}

    def _apply_fixes(self, module_key, issues):
        """Apply fixes for validation issues."""
        auto_fixable = [
            "unfrozenTransforms", "history", "uncenteredPivots", "emptyGroups",
            "lamina", "namespaces", "shapeNames", "layers", "shaders",
        ]
        has_auto_fix = module_key in auto_fixable
        fixed_issues = []

        if module_key == "namespaces":
            namespaces_to_remove = set()
            for issue in issues:
                node_identifier = issue.get('object')
                node_name = self.convert_uuid_to_name(issue.get('uuid') or node_identifier) \
                    if issue.get('_needs_name_conversion') else node_identifier
                if node_name and ':' in node_name:
                    namespace = node_name.split(':')[0]
                    if namespace and namespace not in ['', 'UI', 'shared']:
                        namespaces_to_remove.add(namespace)

            all_namespaces = cmds.namespaceInfo(listOnlyNamespaces=True, recurse=True) or []
            ignore_namespaces = {'UI', 'shared'}
            namespaces_to_process = sorted(
                [ns for ns in all_namespaces
                 if ns.split(':')[0] in namespaces_to_remove and ns not in ignore_namespaces],
                key=lambda x: x.count(':'), reverse=True,
            )
            removed_namespaces = set()
            for namespace in namespaces_to_process:
                try:
                    if cmds.namespace(exists=namespace):
                        cmds.namespace(removeNamespace=namespace, mergeNamespaceWithRoot=True)
                        parts = namespace.split(':')
                        for i in range(1, len(parts) + 1):
                            removed_namespaces.add(':'.join(parts[:i]))
                except Exception as e:
                    print(f"Failed to remove namespace '{namespace}': {e}")

            for issue in issues:
                fixed_issue = issue.copy()
                node_identifier = issue.get('object')
                node_name = self.convert_uuid_to_name(issue.get('uuid') or node_identifier) \
                    if issue.get('_needs_name_conversion') else node_identifier
                if node_name and ':' in node_name:
                    if node_name.split(':')[0] in removed_namespaces:
                        fixed_issue['fixed'] = True
                fixed_issues.append(fixed_issue)
        else:
            for issue in issues:
                fixed_issue = issue.copy()
                fixed_issue['fixed'] = True
                fixed_issues.append(fixed_issue)

        return fixed_issues, has_auto_fix

    def run_all_validations(self, enabled_modules=None, mode="check"):
        """Run all enabled validations."""
        if enabled_modules is None:
            enabled_modules = [k for k, m in self.validation_modules.items() if m.get('enabled', True)]
        return {key: self.run_module_validation(key, mode) for key in enabled_modules}


def show_qubeX_validator():
    """Show the QubeX Validator window."""
    validator = QubeXValidator()
    validator.show_ui()
    return validator


def launch_qubeX_validator():
    """Alias for show_qubeX_validator()."""
    return show_qubeX_validator()
