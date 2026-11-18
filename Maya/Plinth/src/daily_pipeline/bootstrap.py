"""
bootstrap.py

Plinth hot-reload. The METAL menu item calls show_daily_window(), which reloads
first so an edited .py takes effect without restarting Maya.
"""


def reload_all():
    """Purge every daily_pipeline module so the next import is fresh.

    Hot-reload is a convenience, never a precondition for launching: failing to
    reach common_utils must not stop the tool opening.
    """
    try:
        from common_utils.bootstrap_utils import purge_modules
    except Exception as exc:
        print(f"[Plinth] Hot-reload unavailable (common_utils not importable: {exc}).")
        return

    try:
        purge_modules("daily_pipeline")
        import daily_pipeline  # noqa: F401
        print("[Plinth] daily_pipeline reloaded")
    except Exception as exc:
        print(f"[Plinth] Failed to reload daily_pipeline: {exc}")
        try:
            from common_utils.notifications import show_notification

            show_notification("Plinth: Failed to Reload", success=False)
        except Exception:
            pass


def show_daily_window():
    """Reload then open the window -- what the METAL menu item calls."""
    try:
        reload_all()
    except Exception as exc:
        print(f"[Plinth] reload_all() raised, opening anyway: {exc}")

    from daily_pipeline.ui.daily_window import show_daily_window as _show

    return _show()
