"""
Configuration, paths, and logging.

Extracted VERBATIM from batchRender_v22.0_Beta_Testing.py (the single source
of truth). This module owns:
  - app_path / CONFIG_FILE_PATH resolution (frozen-aware)
  - the dedicated analysis debug log (_analysis_log)
  - the crash-log writer (_crash_log) -- the underlying file handle is owned by
    func.bootstrap and imported here
  - _deadline_os_login_name
  - DEFAULT_DEADLINE_PRIORITY
  - setup_logging() + the module-level `logger`

NOTE: in the split, every __file__-relative path from the monolith is
redirected to a single app/exe dir (`app_path`) so logs + config land beside
the exe and frozen-mode behavior is preserved.
"""

import os
import sys
import logging
import logging.handlers
from datetime import datetime

# _crash_log_file handle is created in bootstrap (faulthandler setup); _crash_log
# below writes through it. resolve_app_dir() is the single path resolver shared
# by bootstrap.py / config.py / app.py (Nuitka-onefile aware).
from func.bootstrap import _crash_log_file, resolve_app_dir, resolve_data_dir


# Single source of truth for the application version. Displayed on the splash
# (ui/shared/splash.py imports this) -- do NOT hardcode a duplicate version string
# elsewhere; import APP_VERSION from here instead.
#
# 3.0.0 ON 2026-08-31, when the LAST 2.0 surface went. It was deliberately held
# at 2.0.0 through the whole overhaul -- a splash reading 3.0.0 over a window
# that still had aqua tables in it would have been a lie to the artist looking
# at it. The five 3.0 rounds, in order: the splash, Screen 1 (Analyze), the mode
# dialog, the three small popups, and Screen 2 (Render Passes) in both modes,
# plus the entrance animation that had been approved but never built.
APP_VERSION = "3.0.0"


# app_path = the install/exe dir (read-only anchor; app_core imports this for
# file-dialog defaults etc.). _data_dir = the per-user WRITABLE dir under
# <Documents>\Headless Launcher where config.json + logs + icons live, so NOTHING
# is written beside the exe. (Both resolvers live in func/bootstrap.py.)
app_path = resolve_app_dir()
_data_dir = resolve_data_dir()
CONFIG_FILE_PATH = os.path.join(_data_dir, "config.json")

# Back-compat: migrate a legacy config.json that sat beside the exe into the new
# per-user location on first run, so existing per-machine settings are not lost.
_legacy_config = os.path.join(app_path, "config.json")
if os.path.exists(_legacy_config) and not os.path.exists(CONFIG_FILE_PATH):
    try:
        import shutil
        shutil.copy2(_legacy_config, CONFIG_FILE_PATH)
    except Exception:
        pass

# --- Dedicated analysis debug log (verbose, separate from crash log) ---
_ANALYSIS_LOG_PATH = os.path.join(_data_dir, "analysis_debug.log")
try:
    _analysis_log_file = open(_ANALYSIS_LOG_PATH, "a", encoding="utf-8", errors="replace")
    _analysis_log_file.write(f"\n{'='*60}\n[STARTUP] {datetime.now()}\n")
    _analysis_log_file.flush()
except Exception:
    _analysis_log_file = None

def _analysis_log(msg):
    """Write a timestamped line to analysis_debug.log (survives encoding errors)."""
    try:
        if _analysis_log_file:
            _analysis_log_file.write(f"[{datetime.now().strftime('%H:%M:%S.%f')}] {msg}\n")
            _analysis_log_file.flush()
    except Exception:
        pass

def _crash_log(msg):
    """Write a timestamped line to the crash log (persists across crashes)."""
    try:
        if _crash_log_file:
            _crash_log_file.write(f"[{datetime.now().strftime('%H:%M:%S.%f')}] {msg}\n")
            _crash_log_file.flush()
    except Exception:
        pass
# ─────────────────────────────────────────────────────────────────────────────


def _deadline_os_login_name():
    """Current OS session login for this machine (not from saved config)."""
    u = (os.environ.get("USERNAME") or os.environ.get("USER") or "").strip()
    if u:
        return u
    try:
        import getpass

        g = (getpass.getuser() or "").strip()
        if g:
            return g
    except Exception:
        pass
    try:
        gl = os.getlogin()
        if isinstance(gl, str) and gl.strip():
            return gl.strip()
    except Exception:
        pass
    return "User"


# Studio default for Deadline job Priority (UI + config fallback when key is missing).
DEFAULT_DEADLINE_PRIORITY = 50


def setup_logging():
    """Configure logging: WARNING to stderr, DEBUG to a rotating file in the tool folder."""
    import logging.handlers as _lh
    logger = logging.getLogger('BatchRenderTool')
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    # ── stderr (warnings + errors only) ──────────────────────────────────────
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(logging.WARNING)
    console_handler.setFormatter(logging.Formatter('%(levelname)s: %(message)s'))
    logger.addHandler(console_handler)

    # ── rotating file log (full DEBUG detail, 5 MB × 3 backups) ──────────────
    try:
        _log_dir = _data_dir
        _log_path = os.path.join(_log_dir, "batchrender_debug.log")
        file_handler = _lh.RotatingFileHandler(
            _log_path, maxBytes=5 * 1024 * 1024, backupCount=3,
            encoding="utf-8"
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(logging.Formatter(
            "%(asctime)s [%(levelname)-8s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        ))
        logger.addHandler(file_handler)
        logger.info(f"[LOGGING] Debug log: {_log_path}")
    except Exception as _le:
        logger.warning(f"Could not create file log handler: {_le}")

    return logger

# Initialize logger
try:
    logger = setup_logging()
    logger.info("BatchRenderTool started")
    logger.info(f"Python version: {sys.version}")
    logger.info(f"Script path: {__file__ if '__file__' in globals() else 'N/A'}")
except Exception as e:
    print(f"Warning: Could not setup logging: {e}")
    logger = None
