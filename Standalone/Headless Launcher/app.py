"""app.py -- Headless Launcher entry point.

Single-exe / mode-router model for the Batch Render Tool. Faithful re-packaging
of batchRender_v22.0_Beta_Testing.py (the single source of truth):

  0. put this file's own directory on sys.path -- the studio launcher runs us
     under an embeddable Python that does not do it for us (see the comment on
     the block below). Touches only os/sys, never Qt, so rule 1 still holds.
  1. import func.bootstrap FIRST -- arms the UTF-8 stdout/stderr reconfigure,
     faulthandler crash log, the subprocess no-console patch, and the Windows
     sleep-prevention block BEFORE any Qt import.
  2. import res_rc (compiled Qt resource bundle; optional in dev).
  3. create the QApplication, set the app/window icon, load Montserrat fonts.
  4. show the branded splash, advance it through startup stages, then route via
     func.app_core.run(splash=...) -- which shows ModeSelectionDialog and the
     RenderApp main window, fading the splash out at the hand-off.

hou / pxr are NEVER imported here.
"""

# --- 0. this file's directory must be importable before anything else --------
# The studio launcher (Q:\METAL\softwares\Launchers\launch.py) runs app.py with
# an embeddable Python whose python311._pth pins sys.path: the script's own
# directory is NOT auto-added, and PYTHONPATH is ignored, so the launcher cannot
# supply it from the outside. Without this insert the import below dies with
# "ModuleNotFoundError: No module named 'func'". Only os/sys are imported here
# -- no Qt -- so rule 1 below still holds.
import os
import sys

_APP_DIR = os.path.dirname(os.path.abspath(__file__))
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

# --- 1. bootstrap MUST come first (before any Qt import) ---------------------
import func.bootstrap  # noqa: F401  (side effects: UTF-8 stdout, faulthandler, patches)

# --- 2. compiled Qt resources (icons/fonts under :/). Optional in dev. -------
try:
    import res_rc  # noqa: F401
    _RES_RC_OK = True
except ImportError:
    _RES_RC_OK = False
    print("[WARN] res_rc not found - running without compiled Qt resources "
          "(dev mode). build.bat regenerates it via pyside6-rcc.")

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon, QFont, QFontDatabase
from PySide6.QtCore import QTimer, Qt


def _app_path():
    """App/exe directory: the anchor for icons/fonts/config/logs. Delegates to
    the single resolver in func.bootstrap so every module agrees across dev /
    PyInstaller / Nuitka standalone / Nuitka onefile."""
    from func.bootstrap import resolve_app_dir
    return resolve_app_dir()


def _ensure_disk_icons(app_path):
    """Materialize the baked-in :/icons resources to <DATA_DIR>\\icons on first
    run. func.app_core (verbatim from the monolith) loads its window / settings
    / Houdini-badge icons from disk; we write the compiled Qt resources into the
    per-user data dir (<Documents>\\Headless Launcher\\icons) so NOTHING lands
    beside the exe. No-op when already present or when res_rc was not compiled in.
    (app_path is kept for signature compatibility but is no longer used.)"""
    if not _RES_RC_OK:
        return
    try:
        from PySide6.QtCore import QFile, QIODevice
        from func.bootstrap import resolve_data_dir
        icons_dir = os.path.join(resolve_data_dir(), "icons")
        os.makedirs(icons_dir, exist_ok=True)
        for name in ("app_icon.ico", "Houdini--Streamline-Simple-Icons.png",
                     "houdini_badge_flat.png", "icons8-settings-100.png",
                     "icons8-settings-50.png", "network.png"):
            dest = os.path.join(icons_dir, name)
            if os.path.exists(dest):
                continue
            src = QFile(":/icons/" + name)
            if src.open(QIODevice.OpenModeFlag.ReadOnly):
                data = bytes(src.readAll())
                src.close()
                with open(dest, "wb") as fh:
                    fh.write(data)
    except Exception as e:
        print(f"[WARN] Could not materialize icons next to the exe: {e}")


def _set_app_icon(app, app_path):
    """Window/taskbar icon: Qt resource first, then icons/ next to the exe."""
    for name in ("app_icon.ico", "Houdini--Streamline-Simple-Icons.png"):
        icon = QIcon(":/icons/" + name)
        if icon.isNull():
            fpath = os.path.join(app_path, "icons", name)
            if os.path.exists(fpath):
                icon = QIcon(fpath)
        if not icon.isNull():
            app.setWindowIcon(icon)
            return


def _load_fonts(app, app_path):
    """Load Montserrat (resource + fonts/ dir); fall back to Segoe UI."""
    # Compiled resource fonts (registered under :/fonts via app.qrc). Montserrat
    # ships as a single VARIABLE TTF (all weights); Qt selects weight via QFont.
    for name in ("Montserrat-Variable.ttf",):
        QFontDatabase.addApplicationFont(":/fonts/" + name)
    # Filesystem fonts next to the exe (any ttf/otf in fonts/).
    fonts_dir = os.path.join(app_path, "fonts")
    if os.path.isdir(fonts_dir):
        for ff in os.listdir(fonts_dir):
            if ff.lower().endswith((".ttf", ".otf")):
                QFontDatabase.addApplicationFont(os.path.join(fonts_dir, ff))
    app_font = QFont("Montserrat", 10)
    if not app_font.exactMatch():
        for fname in ("Segoe UI Variable", "Segoe UI"):
            fb = QFont(fname, 10)
            if fb.exactMatch() or QFont(fname).family() == fname:
                app_font = fb
                break
    app_font.setWeight(QFont.Weight.Medium)
    if hasattr(QFont, "HintingPreference"):
        app_font.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
    app.setFont(app_font)


def main():
    app_path = _app_path()
    # Make sure func.app_core's disk-based icon loads (<app_path>\icons\*.png)
    # resolve in a single-file exe by writing the baked-in resources out once.
    _ensure_disk_icons(app_path)

    # Responsive 1K -> 4K: pass fractional display scale factors through
    # unrounded so the UI is crisp at 125%/150%/175% DPI. MUST be set before the
    # QApplication is constructed. (Qt6 enables high-DPI scaling by default;
    # AA_EnableHighDpiScaling / AA_UseHighDpiPixmaps are deprecated no-ops here.)
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)

    # QApplication is created here (before app_core.run) so the splash can show
    # while config/logging initialize. app_core.run() reuses this instance.
    app = QApplication.instance() or QApplication(sys.argv)
    _set_app_icon(app, app_path)
    _load_fonts(app, app_path)

    # --- 3. branded splash: a video-background ~10s loading screen, 0% -> 100% -
    splash = None
    try:
        from ui.shared.splash import BrandedSplash
        splash = BrandedSplash(app_path)
        splash.fade_in()
    except Exception as e:
        print(f"[WARN] Splash unavailable, continuing without it: {e}")
        splash = None

    # Real startup work, overlapped with the splash animation. The heavy steps
    # are importing func.config (config-path + logging) and func.app_core (which
    # runs add_methods_to_class on RenderApp). Fire them ~250ms into the splash
    # so the bar starts moving from 0 immediately; the elapsed-time-based fill
    # absorbs the brief pause while the imports run.
    def _do_startup_work():
        try:
            from func import config as _config  # noqa: F401
        except Exception as e:
            print(f"[WARN] Configuration init issue: {e}")
        try:
            import func.app_core  # noqa: F401  (triggers add_methods_to_class)
        except Exception as e:
            print(f"[WARN] app_core preload issue: {e}")

    if splash is not None:
        QTimer.singleShot(250, _do_startup_work)
        splash.drive()           # blocks ~8s via a nested event loop, 0% -> 100%
        splash.finish_to(None)   # fade out before the modal ModeSelectionDialog
    else:
        # No splash (e.g. res_rc / Qt issue): just do the work, no 4s delay.
        _do_startup_work()

    # --- 4. hand off to the verbatim GUI entry --------------------------------
    # The splash (if any) is already faded out, so pass None: app_core.run()'s
    # splash block becomes a no-op. run() shows ModeSelectionDialog + RenderApp
    # and ends with sys.exit(app.exec()).
    from func.app_core import run
    run(splash=None)


if __name__ == "__main__":
    main()
