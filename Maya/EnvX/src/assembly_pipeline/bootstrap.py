"""
bootstrap.py

EnvX package bootstrap and hot-reload. Called by the shelf button and the
METAL menu item so an edited .py takes effect without restarting Maya.
"""

import sys


def reload_all():
    """Purge and reload every assembly_pipeline module.

    Hot-reload is a convenience, never a precondition for launching. Failing to
    reach common_utils must not stop the tool opening, so the helpers are
    imported defensively rather than at function top level.
    """
    try:
        from common_utils.bootstrap_utils import purge_modules
    except Exception as exc:
        print(
            f"[EnvX] Hot-reload unavailable (common_utils not importable: {exc}). "
            f"Continuing without purging modules."
        )
        return

    has_errors = False

    try:
        purge_modules("assembly_pipeline")
    except Exception as exc:
        print(f"[EnvX] Error purging assembly_pipeline modules: {exc}")
        has_errors = True

    try:
        import assembly_pipeline  # noqa: F401
        print("[EnvX] assembly_pipeline reloaded")
    except Exception as exc:
        print(f"[EnvX] Failed to reload assembly_pipeline: {exc}")
        has_errors = True

    if has_errors:
        try:
            from common_utils.notifications import show_notification

            show_notification("EnvX: Failed to Reload", success=False)
        except Exception:
            pass


def show_assembly_window():
    """Reload then open the window — what the METAL menu item calls."""
    try:
        reload_all()
    except Exception as exc:
        # Never let a reload problem block the tool.
        print(f"[EnvX] reload_all() raised, opening anyway: {exc}")

    from assembly_pipeline.ui.assembly_window import show_assembly_window as _show

    return _show()
