"""
Juicer Render - Menu Integration
"""
import nuke
from juicerSubmit import TestPanel, WidgetKnob, load_python_panel, submit_selected_to_render, render_panel

# --- Menu Registration ---

# Add to Pane menu
pane_menu = nuke.menu("Pane")
pane_menu.addCommand("Juicer Render", "from juicerSubmit import load_python_panel, render_panel; load_python_panel(render_panel)")

# Add to Nuke menu with shortcut
nuke_menu = nuke.menu("Nuke")
render_menu = nuke_menu.addMenu("Render")
render_menu.addCommand(
    "Juice Selected", 
    submit_selected_to_render, 
    "f5"
)
