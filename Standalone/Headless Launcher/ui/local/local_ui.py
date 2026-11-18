"""Local-mode UI placeholder.

Extracted from batchRender_v22.0_Beta_Testing.py (single source of truth).

There are NO Local-only standalone dialog/panel classes in the monolith that
are cleanly separable from RenderApp. All local-mode UI (splash screen, tabbed
local panels, queue table, log console) is built inside RenderApp methods within
the add_methods_to_class region and therefore stays in func/app_core.py per the
keep-cohesive decision.

CustomFrameRangeDialog (the local frame-range picker) is treated as shared and
lives in ui/shared/dialogs.py.

This module is intentionally a docstring-only placeholder so the ui/local
package layout is complete. It defines no symbols.
"""
