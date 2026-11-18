"""
func/bootstrap.py

Process-level bootstrap helpers extracted VERBATIM from
batchRender_v22.0_Beta_Testing.py (the single source of truth).

This module is IMPORTED FIRST by app.py, before any Qt import, so that the
UTF-8 stdout/stderr reconfigure and faulthandler crash diagnostics are armed
as early as possible.

Contains:
  - UTF-8 stdout/stderr reconfigure loop
  - faulthandler enable + _CRASH_LOG_PATH + _crash_log_file
  - optional psutil import
  - _WINDOWS_NO_WINDOW / _hidden_startupinfo
  - _apply_initial_window_geometry (dormant; lazy QGuiApplication import)
  - _hide_console_windows_by_title
  - subprocess.Popen no-console monkeypatch
  - Windows sleep-prevention ctypes block

Note: the crash-log directory is resolved to the app/exe directory (frozen-aware),
matching config.app_path, instead of this module's __file__.
hou / pxr are NEVER imported here (they live only inside embedded hython strings).
"""

import os
import subprocess
import sys
import faulthandler as _faulthandler
from datetime import datetime

# ── Console encoding safety ──────────────────────────────────────────────────
# Windows consoles default to the cp1252 ('charmap') codec, which cannot encode
# the Unicode glyphs (... ... ... -> ...) used throughout our log/print statements. A
# single failing print() raises UnicodeEncodeError, and in submit_job that
# exception bubbles up and aborts the entire Deadline submission ("Failed to
# submit job: 'charmap' codec can't encode character '...'"). Forcing UTF-8
# with errors='replace' makes every print() safe regardless of the host console.
for _std_stream in (sys.stdout, sys.stderr):
    try:
        if _std_stream is not None and hasattr(_std_stream, "reconfigure"):
            _std_stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# ── App directory (beside the LAUNCHED exe) ──────────────────────────────────
def resolve_app_dir():
    """Directory that holds config.json + logs, beside the launched exe.

    The single source of truth for path resolution (config.py and app.py both
    delegate here). Correct across every packaging mode:
      - Nuitka onefile  : NUITKA_ONEFILE_DIRECTORY (and __compiled__.containing_dir)
        point at the ORIGINAL exe dir; sys.executable points into the temp
        unpack dir that Nuitka auto-deletes on exit -- that is the trap.
      - Nuitka standalone: __compiled__.containing_dir is the dist dir (the exe).
      - PyInstaller      : sys.frozen is set; sys.executable is the exe.
      - dev (python app.py): the package root (this file is <root>/func/...).
    """
    _od = os.environ.get("NUITKA_ONEFILE_DIRECTORY")
    if _od:
        return _od
    _cc = globals().get("__compiled__", None)
    _cdir = getattr(_cc, "containing_dir", None) if _cc is not None else None
    if _cdir:
        return _cdir
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ── Writable per-user data directory (NEVER beside the exe) ──────────────────
def resolve_data_dir():
    """Per-user writable dir: <Documents>\\Headless Launcher (created on demand).

    ALL runtime-written state -- config.json, the icons folder, and the *.log
    files -- lives here so the shipped exe's own folder stays 100% clean.
    Redirect-aware via the Shell Folders 'Personal' value (handles OneDrive /
    relocated Documents), with a ~\\Documents fallback. No Qt: bootstrap is
    imported FIRST, before any Qt import.
    """
    docs = ""
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders",
        ) as _k:
            _v = winreg.QueryValueEx(_k, "Personal")[0]
            docs = os.path.expandvars(_v) if _v else ""
    except Exception:
        docs = ""
    if not docs or not os.path.isdir(docs):
        docs = os.path.join(os.path.expanduser("~"), "Documents")
    d = os.path.join(docs, "Headless Launcher")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return d


# ── Crash diagnostics ────────────────────────────────────────────────────────
# faulthandler dumps a Python traceback to a file even on C-level segfaults
# (the kind that produce no terminal output and silently close the app). The
# crash log lands in the per-user data dir (NOT beside the exe) so the exe
# folder stays clean while the log still survives across runs.
_app_dir = resolve_app_dir()
_CRASH_LOG_PATH = os.path.join(resolve_data_dir(), "batchrender_crash.log")
try:
    _crash_log_file = open(_CRASH_LOG_PATH, "a", encoding="utf-8")
    _crash_log_file.write(f"\n{'='*60}\n[STARTUP] {datetime.now()}\n")
    _crash_log_file.flush()
    _faulthandler.enable(file=_crash_log_file, all_threads=True)
except Exception:
    _crash_log_file = None

try:
    import psutil  # type: ignore
except ImportError:
    psutil = None

_WINDOWS_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
def _hidden_startupinfo():
    if os.name != "nt" or not hasattr(subprocess, "STARTUPINFO"):
        return None
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = subprocess.SW_HIDE
    return startupinfo


def _apply_initial_window_geometry(window):
    """
    Legacy geometry helper kept at monolith lines 30-62 for the Headless split script (core/main.py).
    The live app uses showMaximized() in run_app(); this body is not called on startup.
    """
    # Dormant helper: QGuiApplication/logger are imported lazily so this module
    # stays Qt-free at import time (it is imported before any Qt import).
    try:
        from PySide6.QtGui import QGuiApplication
    except Exception:
        return
    try:
        from func.config import logger
    except Exception:
        logger = None
    try:
        screen = QGuiApplication.primaryScreen()
        if not screen:
            return
        avail = screen.availableGeometry()
        if avail.width() <= 0 or avail.height() <= 0:
            return
        target_w = int(avail.width() * 0.4)
        target_h = int(avail.height() * 0.8)
        window.resize(target_w, target_h)
        frame_geo = window.frameGeometry()
        frame_geo.moveCenter(avail.center())
        window.move(frame_geo.topLeft())
    except Exception as e:
        if logger:
            logger.warning(f"Could not apply initial window geometry: {e}")
# split-pad 01 (Headless splitter: lines 51-62 pad; _hide_console at line 63)
# split-pad 02
# split-pad 03
# split-pad 04
# split-pad 05
# split-pad 06
# split-pad 07
# split-pad 08
# split-pad 09
# split-pad 10
# split-pad 11
# split-pad 12
def _hide_console_windows_by_title(title_substring=None):
    if os.name != "nt":
        return 0
    try:
        import ctypes
        user32 = ctypes.windll.user32
        EnumWindows = user32.EnumWindows
        GetClassNameW = user32.GetClassNameW
        GetWindowTextW = user32.GetWindowTextW
        PostMessageW = user32.PostMessageW
        WM_CLOSE = 0x0010
        count = {"closed": 0}
        def _enum_proc(hwnd, lparam):
            class_buf = ctypes.create_unicode_buffer(256)
            title_buf = ctypes.create_unicode_buffer(512)
            GetClassNameW(hwnd, class_buf, 256)
            GetWindowTextW(hwnd, title_buf, 512)
            cls = class_buf.value
            title = title_buf.value.lower()
            if title_substring is None:
                # Hide any window that looks like a python console window.
                if "python" in title or cls == "ConsoleWindowClass":
                    PostMessageW(hwnd, WM_CLOSE, 0, 0)
                    count["closed"] += 1
            else:
                if title_substring.lower() in title:
                    PostMessageW(hwnd, WM_CLOSE, 0, 0)
                    count["closed"] += 1
            return True

        EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(_enum_proc), 0)
        return count["closed"]
    except Exception:
        return 0

if os.name == "nt" and not getattr(subprocess, "_batchrender_patched", False):
    _orig_popen = subprocess.Popen
    def _popen_no_console(*args, **kwargs):
        creationflags = kwargs.get("creationflags", 0)
        kwargs["creationflags"] = creationflags | _WINDOWS_NO_WINDOW
        kwargs.setdefault("startupinfo", _hidden_startupinfo())
        return _orig_popen(*args, **kwargs)
    subprocess.Popen = _popen_no_console
    subprocess._batchrender_patched = True

# Windows API for preventing sleep during renders
try:
    import ctypes
    from ctypes import wintypes
    _kernel32 = ctypes.windll.kernel32
    ES_CONTINUOUS = 0x80000000
    ES_SYSTEM_REQUIRED = 0x00000001
    ES_DISPLAY_REQUIRED = 0x00000002
    _has_windows_api = True
except (ImportError, AttributeError, OSError):
    _has_windows_api = False
    _kernel32 = None
