"""Puts the FarmModeSwitch in the title bar and saves what the lighter picks.

Called once from RenderApp.__init__ in Deadline mode (one guarded line), so the
switch logic lives here and not in app_core. Any failure is swallowed by that
caller: the switch is a convenience and must never stop the window opening.

Saving writes `deadline.farm_mode` = "managed" / "legacy" into the per-user
config.json through the app's own save_config(). _submit_to_deadline reads
that key on the next submit, so a switch takes effect on the very next launch
of jobs -- nothing else needs restarting.
"""

from func.farm_managed.mode import FARM_MODE_LEGACY, FARM_MODE_MANAGED, farm_mode


def current_mode(app):
    return farm_mode((getattr(app, "config", None) or {}).get("deadline"))


def save_mode(app, managed):
    """Persist the switch. A non-dict `deadline` entry is replaced, as
    _sync_deadline_summary_to_config already does."""
    config = app.config
    if not isinstance(config.get("deadline"), dict):
        config["deadline"] = {}
    config["deadline"]["farm_mode"] = FARM_MODE_MANAGED if managed else FARM_MODE_LEGACY
    app.save_config()
    if managed:
        app.update_log_console(
            "[SYS] Farm mode: MANAGED - farm jobs now carry the Deadline license limit")
    else:
        app.update_log_console(
            "[SYS] Farm mode: LEGACY - farm jobs submit exactly as before")


def install_farm_switch(app):
    """Add the switch right after the DEADLINE MODE tag, then load the saved
    state once __init__ has finished loading config."""
    from PySide6.QtCore import Qt, QTimer
    from ui.shared.farm_switch import FarmModeSwitch

    bar = app.title_bar
    layout = bar.layout()
    anchor = getattr(bar, "_mode_tag", None)
    index = layout.indexOf(anchor) + 1 if anchor is not None else layout.count()
    switch = FarmModeSwitch(managed=False, on_change=lambda m: save_mode(app, m), parent=bar)
    layout.insertSpacing(index, 10)
    layout.insertWidget(index + 1, switch, 0, Qt.AlignVCenter)
    app._farm_mode_switch = switch
    QTimer.singleShot(0, lambda: switch.set_managed(current_mode(app) == FARM_MODE_MANAGED))
    return switch
