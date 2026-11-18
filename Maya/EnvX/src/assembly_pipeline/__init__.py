"""
assembly_pipeline — EnvX: env assembly builder for Maya.

Public entry point:
    from assembly_pipeline import show_assembly_window
    show_assembly_window()

The Qt-free halves (`core.discovery`, `core.assembly`, `core.paths`) are safe to
import headlessly — from a test, a farm job, or another DCC. Only `ui` and
`tools` require Maya, and they are imported lazily so that stays true.
"""

from .version import __version__, VERSION

__all__ = ["show_assembly_window", "__version__", "VERSION"]


def show_assembly_window():
    """Launch the EnvX window (requires a running Maya session)."""
    from .ui.assembly_window import show_assembly_window as _show

    return _show()
