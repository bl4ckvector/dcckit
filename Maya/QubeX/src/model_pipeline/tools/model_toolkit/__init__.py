#!/usr/bin/env python3
"""
QubeX Model Toolkit — core logic.

The UI is handled separately in ui/qubeX_modelUtility_ui.py.
"""

import maya.cmds as cmds

from ...utils.hierarchy_utils import create_model_hierarchy
from ...utils.name_utils import search_replace
from ...utils.cleanup_utils import strip_extra_attributes_from_meshes, create_set_from_selection_and_groups


class ModelToolkit:
    """Core logic for QubeX Model Toolkit - Logic only."""

    def __init__(self):
        self.window_name = "QubeX_ModelToolkit_window"

    def show_ui(self):
        """Show the Model Toolkit UI."""
        if cmds.window(self.window_name, exists=True):
            cmds.deleteUI(self.window_name)
        from ...ui.qubeX_modelUtility_ui import ModelToolkitWindow
        self.ui = ModelToolkitWindow()
        self.ui.show()

    def create_hierarchy(self, asset_name, root=None, verbose=True):
        """Create model hierarchy."""
        return create_model_hierarchy(asset_name, root=root, verbose=verbose)

    def rename_objects(self, objects, search_pattern, replace_pattern):
        """Rename objects using search and replace."""
        return search_replace(objects, search_pattern, replace_pattern)

    def strip_attributes(self, selection_only=False):
        """Strip extra attributes from meshes."""
        return strip_extra_attributes_from_meshes(selection_only=selection_only)

    def create_set_from_selection(self):
        """Create set from selection and groups."""
        return create_set_from_selection_and_groups()


def show_model_toolkit():
    """Show the Model Toolkit window."""
    toolkit = ModelToolkit()
    toolkit.show_ui()
    return toolkit


def launch_model_toolkit():
    """Alias for show_model_toolkit()."""
    return show_model_toolkit()
