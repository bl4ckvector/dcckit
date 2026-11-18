"""
bootstrap.py

LayX Package Bootstrap and Reload System.
"""

import sys
import importlib


def reload_all():
    """
    Purge and reload all lay_pipeline modules.
    """
    from common_utils.bootstrap_utils import purge_modules
    from common_utils.notifications import show_notification

    # show_notification("LayX: Reloading...", success=True, color=[0.59, 0.82, 1.0])

    has_errors = False

    try:
        purge_modules("lay_pipeline")
    except Exception as e:
        print(f"❌ Error purging lay_pipeline modules: {e}")
        has_errors = True

    try:
        import lay_pipeline
        print("✅ lay_pipeline reloaded")
    except Exception as e:
        print(f"❌ Failed to reload lay_pipeline: {e}")
        has_errors = True

    if has_errors:
        show_notification("❌ LayX: Failed to Reload", success=False)
    else:
        # show_notification("✅ LayX: All Loaded Successfully!", success=True, color=[0.59, 0.82, 1.0])
        pass
