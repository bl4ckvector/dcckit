"""
daily_pipeline — Plinth: asset daily automation for Maya.

Turntable and custom-frame dailies with a live focus plane, so the artist sees
where the lens is focused before the playblast goes to review.

Public entry point:
    from daily_pipeline import show_daily_window
    show_daily_window()

`core` is Qt-free and Maya-free and safe to import headlessly. `tools` and
`ui` need Maya and are imported lazily so that stays true.
"""

from .version import __version__, VERSION

__all__ = ["show_daily_window", "__version__", "VERSION"]


def show_daily_window():
    """Launch the Plinth window (requires a running Maya session)."""
    from .ui.daily_window import show_daily_window as _show

    return _show()
