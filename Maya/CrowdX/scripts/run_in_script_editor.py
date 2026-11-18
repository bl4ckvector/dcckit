import sys
from pathlib import Path

# Point to your CrowdX installation
crowdx_path = Path(r"C:\Users\mohanraj.s\Documents\GitHub\PIPELINE-TOOLS\Maya\CrowdX\src")
common_utils_path = crowdx_path.parent.parent / "common_utils"

sys.path.insert(0, str(crowdx_path))
sys.path.insert(0, str(common_utils_path))

# Reload function - clear cached modules
def reload_crowdx():
    """Reload all CrowdX modules to pick up code changes."""
    modules_to_remove = [m for m in list(sys.modules.keys()) if m.startswith("crowd_pipeline")]
    for module in modules_to_remove:
        del sys.modules[module]
    if modules_to_remove:
        print(f"✓ Cleared {len(modules_to_remove)} cached modules")

# Clear modules before importing
reload_crowdx()

# Import and launch
from crowd_pipeline import show_crowdx_window
show_crowdx_window()
print("✓ CrowdX window opened!")
