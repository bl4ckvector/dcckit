"""ui package: shared widgets/dialogs plus the Local and Deadline UI surfaces.

This package __init__ doubles as the org-mandated top-level `ui` router: it
re-exports the Local, Deadline, and shared entry points so callers can do
`import ui; ui.BrandedSplash` / `ui.RenderJobWindow`. (A top-level `ui.py` cannot
be imported as `ui` while this package exists -- the package always wins -- so
the re-export surface lives here. The sibling `ui.py` file is a thin shim that
delegates to this package for any tooling that opens it directly.)

Re-exports are best-effort: a failure to import one surface (e.g. a missing
optional dependency) must not break `import ui.shared.widgets` for the rest of
the app, so each group is guarded.
"""

# Shared widgets / style tokens
from ui.shared.widgets import (
    DESIGN_TOKENS,
    StatusColorDelegate,
    _PassesForegroundDelegate,
    GlassyProgressBar,
    DropArea,
    TreeArrowDelegate,
)

# Shared dialogs
from ui.shared.dialogs import (
    ModeSelectionDialog,
    ConfigDialog,
    CustomFrameRangeDialog,
    CustomFrameRangeInputDialog,
)

# Branded startup splash
from ui.shared.splash import BrandedSplash

# Deadline UI surface
from ui.deadline.deadline_ui import DeadlineConfigDialog, RenderJobWindow

# Local UI surface (placeholder module; no standalone classes)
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
