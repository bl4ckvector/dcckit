"""ui.py -- top-level thin UI router (shim).

The org layout mandates a top-level ui.py, but it also mandates a real ui/
PACKAGE (ui/shared, ui/local, ui/deadline). On the import system the package
always shadows this file: `import ui` resolves to ui/__init__.py, NOT this
module. To honor both, the actual re-export surface lives in ui/__init__.py
(which IS the top-level `ui` namespace at runtime), and this file is a thin shim
that delegates to it -- so tooling or a developer opening `ui.py` directly still
sees and gets the same re-exports.

Pure re-export; no widget definitions here.

  Shared   : DESIGN_TOKENS, GlassyProgressBar, DropArea, the delegates,
             ModeSelectionDialog, ConfigDialog, CustomFrameRangeDialog,
             BrandedSplash.
  Deadline : DeadlineConfigDialog, RenderJobWindow.
  Local    : (none standalone; local panels are built inside RenderApp).
"""

# Delegate to the package __init__ (the canonical top-level `ui` namespace).
from ui.shared.widgets import (
    DESIGN_TOKENS,
    StatusColorDelegate,
    _PassesForegroundDelegate,
    GlassyProgressBar,
    DropArea,
    TreeArrowDelegate,
)
from ui.shared.dialogs import (
    ModeSelectionDialog,
    ConfigDialog,
    CustomFrameRangeDialog,
    CustomFrameRangeInputDialog,
)
from ui.shared.splash import BrandedSplash
from ui.deadline.deadline_ui import DeadlineConfigDialog, RenderJobWindow
from ui.local import local_ui  # noqa: F401

__all__ = [
    "DESIGN_TOKENS",
    "StatusColorDelegate",
    "_PassesForegroundDelegate",
    "GlassyProgressBar",
    "DropArea",
    "TreeArrowDelegate",
    "ModeSelectionDialog",
    "ConfigDialog",
    "CustomFrameRangeDialog",
    "CustomFrameRangeInputDialog",
    "BrandedSplash",
    "DeadlineConfigDialog",
    "RenderJobWindow",
    "local_ui",
]
