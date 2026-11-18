#!/usr/bin/env python3
"""
QubeX Rename Tool — core logic.

The UI is integrated into ui/qubeX_modelUtility_ui.py.
"""

import maya.cmds as cmds

from ...utils import name_utils
from ...utils import cleanup_utils


class RenameTool:
    """Core logic for QubeX Rename Tool - Logic only."""

    def __init__(self):
        self.window_name = "QubeX_RenameTool_window"

    def show_ui(self):
        """Show the Rename Tool UI."""
        if cmds.window(self.window_name, exists=True):
            cmds.deleteUI(self.window_name)
        from ...ui.qubeX_modelUtility_ui import RenameToolUI
        self.ui = RenameToolUI()
        self.ui.show()

    def get_selected_objects(self, mode='selected', objtype='All', include_hierarchy=False):
        """Get objects based on selection mode and type."""
        if mode == 'selected':
            objs = cmds.ls(selection=True, long=True)
        elif mode == 'hierarchy':
            sel = cmds.ls(selection=True, long=True)
            objs = []
            for o in sel:
                descendants = cmds.listRelatives(o, allDescendents=True, fullPath=True) or []
                objs += [d for d in descendants if cmds.nodeType(d) == 'transform']
        else:
            objs = cmds.ls(type='transform', long=True)

        return [o for o in objs if objtype == 'All' or cmds.nodeType(o).lower() == objtype.lower()]

    def rename_objects(self, objects, base_name, start_num=0, padding=0):
        """Rename objects with base name and numbering."""
        for idx, obj in enumerate(objects):
            num = str(start_num + idx).zfill(padding)
            try:
                cmds.rename(obj, f"{base_name}{num}")
            except Exception:
                cmds.warning(f"Failed to rename {obj}")

    def apply_affix(self, objects, affix, mode='prefix'):
        name_utils.apply_affix(objects, affix, mode)

    def search_replace(self, objects, search_text, replace_text):
        name_utils.search_replace(objects, search_text, replace_text)

    def change_case(self, objects, method):
        name_utils.change_case(objects, method)

    def fix_duplicates(self):
        name_utils.fix_duplicates()

    def fix_shape_names(self):
        name_utils.fix_shape_names()

    def cleanup_namespaces(self):
        cleanup_utils.cleanup_namespaces()


def show_rename_tool():
    """Show the Rename Tool window."""
    tool = RenameTool()
    tool.show_ui()
    return tool


def launch_rename_tool():
    """Alias for show_rename_tool()."""
    return show_rename_tool()
