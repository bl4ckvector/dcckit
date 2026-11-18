"""PySide6 authoring UI for FXNamingManager.

Importing this subpackage imports Qt — keep it out of DCC-side code, which
should use ``fx_naming.api`` instead.
"""
from .main_window import FXNamingManager, app_icon, load_stylesheet

__all__ = ["FXNamingManager", "app_icon", "load_stylesheet"]
