"""func/app_core.py

The RenderApp main window + its method-injection factory + the GUI run() entry,
extracted VERBATIM from batchRender_v22.0_Beta_Testing.py (the single source of
truth). Faithful re-packaging: class/method bodies are byte-for-byte identical to
the monolith; only the import wiring and the run() wrapper changed for the split.

KEEP COHESIVE: add_methods_to_class injects ~4600 lines of closures onto
RenderApp and is called at import time (add_methods_to_class(RenderApp)). The
sibling imports below are at module top so every name the injected methods
reference resolves when those methods RUN.

The two inline hython strings inside RenderApp methods (the frame-range bake
script and the deadline-copy username-lock script) are method-local and travel
verbatim with their method bodies -- they are NOT in func/hython_scripts.py.

hou / pxr are NEVER imported here; they live only inside embedded hython strings.
"""

import os
import sys
import json
import tempfile
import shutil
import subprocess
from datetime import datetime
import time
import threading
import re
import math
from html import escape
import logging
import traceback

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QGridLayout, QFormLayout,
    QGroupBox, QLabel, QLineEdit, QPushButton, QTextEdit,
    QFileDialog, QMessageBox, QStyleFactory, QComboBox,
    QDialog, QDialogButtonBox, QHBoxLayout, QSpacerItem, QMenu,
    QSizePolicy, QTableWidget, QTableWidgetItem, QHeaderView, QListView, QSplitter, QCheckBox,
    QProgressBar, QAbstractItemView, QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QTabWidget, QTreeWidget, QTreeWidgetItem, QStackedWidget, QStyledItemDelegate, QStyleOptionViewItem, QStyle,
    QScrollArea, QFrame, QWidgetAction,
)
from PySide6.QtCore import QObject, QThread, Signal, Slot, Qt, QSize, QTimer, QRect, QEvent, QItemSelectionModel, QItemSelection, QModelIndex
from PySide6.QtGui import QFont, QFontDatabase, QColor, QIcon, QPainter, QPixmap, QPen, QGuiApplication, QLinearGradient, QPalette, QShortcut, QKeySequence, QBrush, QPolygon
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QStyleOptionButton

# --- Sibling imports (split package wiring) ---------------------------------
from func.bootstrap import (
    _hidden_startupinfo,
    _hide_console_windows_by_title,
    _apply_initial_window_geometry,
    _WINDOWS_NO_WINDOW,
    _kernel32,
    _has_windows_api,
    psutil,
)
from func.config import (
    app_path,
    CONFIG_FILE_PATH,
    logger,
    _analysis_log,
    _crash_log,
    _deadline_os_login_name,
    DEFAULT_DEADLINE_PRIORITY,
)
from func.hython_scripts import HYTHON_INSPECT_SCRIPT, HYTHON_RENDER_DRIVER_SCRIPT
from func.houdini_versions import hython_for_hip, houdini_dir_for_hip, newest_installed_dir
from func.local.workers import (
    AnalysisWorker,
    RenderWorker,
    _AnalysisBridge,
    UiDispatcher,
    HipBakeWorker,
    ANALYSIS_HYTHON_TIMEOUT_SEC,
)
# SPLIT-PACKAGE IMPORT INVARIANT (see CLAUDE.md "Split-package import invariant"):
# Any bare module-level global from a sibling func/ module that app_core.py uses
# directly (not via self. or a local) MUST be imported here explicitly. Monolith-
# style implicit namespace sharing does NOT survive the package split, so a missing
# name surfaces as a NameError only when that code path runs (e.g. DEADLINE_AVAILABLE
# on a Launch-Render click). UI-only edits must never alter this block.
# CONFIDENTIAL SUBMITTER SPLIT (2026-09-02). The core no longer imports
# `func.deadline.submitter` (the 727-line crown jewel) directly. Everything goes
# through `func.deadline.remote`, which either forwards to a server Harshal
# controls (submit_mode="server") or lazily loads the real submitter
# (submit_mode="direct", the default -- Harshal's own unchanged behaviour).
# This indirection is what lets a PROTECTED client build EXCLUDE submitter.py
# entirely: nothing here hard-imports it. See server/ARCHITECTURE.md.
from func.deadline.remote import (
    make_submitter,
    deadline_available,
    fetch_pool_names,
)
from func.deadline.monitor import DeadlineMonitor
from ui.shared.widgets import (
    StatusColorDelegate,
    _PassesForegroundDelegate,
    PassStatusDelegate,
    PassesTable,
    PASS_TOGGLE_SLOT_W,
    PASS_TOGGLE_H,
    GlassyProgressBar,
    DropArea,
    DenoiseToggle,
    TreeArrowDelegate,
    DESIGN_TOKENS,
)
from ui.shared.dialogs import ModeSelectionDialog, ConfigDialog, CustomFrameRangeDialog, CustomFrameRangeInputDialog, _render_mode_icon
from ui.shared.titlebar import AppTitleBar, WindowFrame, _FramelessResizer, _houdini_logo_icon
# 3.0 UI overhaul (DIVERGES FROM MONOLITH). The hand-painted controls -- every
# lit element on the 3.0 screens is QPainter, because QSS has no additive blend
# and cannot draw outside a widget's rect, and the spill IS the look.
from ui.shared.widgets3 import (
    SplitButton, SplitTabBar, GearButton, credit_label_style, label_blue,
    table3_qss, log_console_qss, check3_qss, scroll3_qss, status3,
    TAB_H, ACTION_H,
)
from ui.shared.overview_panel import SubmissionOverviewPanel

#: How many Deadline pools one job may activate.
#:
#: PROMOTED TO MODULE LEVEL 2026-09-01. It used to be a local inside
#: `_open_pools_dropdown`, so the per-hip menu enforced it and the GLOBAL pool
#: checkboxes did not -- and a .hip with no per-hip override INHERITS the
#: global set (both `_hip_has_no_pool` and the submit builder fall back to it).
#: So a job could reach the farm with three pools that the per-hip control
#: would have refused. One number, both places.
MAX_POOLS_PER_HIP = 2

#: A CONSTANT FOR A RenderApp METHOD BELONGS AT MODULE LEVEL, LIKE THE ONE
#: ABOVE -- NEVER AS A CLASS ATTRIBUTE WRITTEN BESIDE THE METHODS.
#:
#: Nearly every RenderApp method is defined inside `add_methods_to_class`, which
#: ends with:
#:
#:     for name, func in locals().items(): setattr(cls, name, func) if callable(func) else None
#:
#: It attaches CALLABLES ONLY. A bare `SOME_CONST = 4` written beside those defs
#: is just a local in that function -- it never reaches the class, so
#: `self.SOME_CONST` raises AttributeError at runtime.
#:
#: Learned the expensive way on 2026-09-02 with LOCAL_STATUS_COL below: it was
#: written as a class attribute beside the methods, and because its one reader
#: wrapped itself in `except Exception` (so a cosmetic column could never take a
#: render down) the feature did NOTHING -- silently, with a green suite and a
#: clean sweep either side of it.
#:
#: PASSES-TABLE COLUMN INDICES (named so the 2026-09-03 Denoise column, inserted
#: BEFORE Frame Range, could not silently shift a magic number in one reader and
#: not another). The submit path is dict-keyed and index-agnostic; these matter
#: only for populate + the click/edit handlers + the right-click menu.
#:
#: Deadline: Hip | Pass | Output | DENOISE | Frame | Res | Priority | Chunk | Pools
DL_COL_HIP, DL_COL_PASS, DL_COL_OUTPUT, DL_COL_DENOISE = 0, 1, 2, 3
DL_COL_FRAME, DL_COL_RES, DL_COL_PRIORITY, DL_COL_CHUNK, DL_COL_POOLS = 4, 5, 6, 7, 8
DL_COL_COUNT = 9
#: Local: Pass | Output | DENOISE | Frame | Res | Status
LO_COL_PASS, LO_COL_OUTPUT, LO_COL_DENOISE = 0, 1, 2
LO_COL_FRAME, LO_COL_RES, LO_COL_STATUS = 3, 4, 5
LO_COL_COUNT = 6

#: The Local passes table's STATUS column index (now after the Denoise column).
LOCAL_STATUS_COL = LO_COL_STATUS

# Sentinel stored (Qt.UserRole) on an Output cell that carries a friendly placeholder
# ("No render settings node found") rather than a real path -- so the row-highlight
# leaves its muted note colour alone and "Open in folder" is not offered for it.
# MODULE level on purpose: a bare attribute among the add_methods_to_class methods is
# NOT attached to the class (that injector attaches callables only).
OUT_PLACEHOLDER_ROLE = "OUT_PLACEHOLDER"
from ui.shared import theme3 as _theme3
from ui.shared import paint3 as _paint3
from ui.shared import icons3 as _icons3
from ui.deadline.deadline_ui import DeadlineConfigDialog, RenderJobWindow

#: Option B "brighter blue" (Harshal's pick, 2026-09-03): the highlight colour
#: an ENABLED pass name goes bold in. The palette blue lifted toward the paper,
#: less than the 0.55 of a label so it reads brighter/more saturated than the
#: quiet .hip-band blue -- an enabled pass should pop, a scene name should not.
PASS_HIGHLIGHT_BLUE = _paint3.lift(_theme3.TOKENS["blue"], _theme3.TOKENS["text"], 0.30)


class RenderApp(QMainWindow):
    def __init__(self, render_mode="Local Render"):
        try:
            if logger:
                logger.debug("RenderApp.__init__ started")
            super().__init__()
            self.startup_mode = render_mode
            self.is_deadline_mode = (render_mode == "Deadline Launch")
            self.setWindowTitle("Houdini Render Launcher")
            # The window opens NON-maximized (run_app() calls show(), not
            # showMaximized()) in a comfortable LANDSCAPE window -- always wider
            # than tall, a bit smaller than the screen -- centered on the PRIMARY
            # monitor (absolute coords could land on a secondary). Height is
            # derived from the width so the shape stays landscape on any monitor
            # aspect ratio; still responsive 1K -> 4K via the screen-scaled width.
            _scr = QGuiApplication.primaryScreen()
            if _scr is not None:
                _ag = _scr.availableGeometry()
                _w = max(1024, min(int(_ag.width() * 0.66), 1500))
                _h = max(640, min(int(_w * 0.60), int(_ag.height() * 0.85)))
                self.setGeometry(_ag.x() + max(0, (_ag.width() - _w) // 2),
                                 _ag.y() + max(0, (_ag.height() - _h) // 2), _w, _h)
            else:
                self.setGeometry(120, 120, 1280, 768)
            # Floor so the layout never collapses; no ceiling -> free to 4K.
            self.setMinimumSize(960, 640)
            window_icon = self.create_window_icon()
            if not window_icon.isNull(): self.setWindowIcon(window_icon)
            self.hip_file_path = None; self.rop_info = {}; self.selected_passes = {}; self.config = {}
            self.resolution_overrides = {}; self.frange_overrides = {}; self.threads_overrides = {}; self.mblur_overrides = {}
            self.hip_settings = {}  # per-hip Deadline settings: {hip_basename: {priority, chunk_size, pools, frame_mode, ...}}
            self.pass_priority_overrides = {}  # per-pass priority: {(file_key, rop_path): int}
            # Per-pass Denoise toggle (2026-09-03). Holds EXPLICIT user toggles only;
            # a missing key falls back to the renderer default (Harshal 2026-09-04):
            # denoise is RenderMan-only, so Karma passes default OFF and RenderMan/Zebu
            # passes default ON (see _renderer_denoise_default / _denoise_on).
            # ON  = render the ZRS /out denoise chain; OFF = /stage direct render.
            # Keyed like the other per-pass dicts (Deadline: (file_key, rop_path);
            # Local: rop_path str). Read via `_denoise_on(key)`.
            self.denoise_overrides = {}
            self._hip_collapsed = {}  # per-hip fold state: {hip_display: bool}; True=collapsed (default expanded)
            self.scene_samples = None
            self._scene_frame_range = {}   # scene playbar range, for the Submission Overview panel
            self._cell_clip = None         # Excel-like copy/paste clipboard (C2)
            # Multi-file support for Deadline mode
            self.analysis_queue = []  # List of .hip files to analyze (Deadline mode only)
            self.analyzed_files = {}  # {file_path: analysis_result} (Deadline mode only)
            self.file_to_passes = {}  # {file_path: [list of rop_paths]} (Deadline mode only)
            self.queue_file_status = {}  # {file_path: {"status": "Waiting", "start_time": "...", "artist": "..."}} (Deadline mode only)
            self._current_queue_file = None
            self._queue_in_progress = False
            self._queue_pending = []
            self._ignore_analysis_results = False
            # Parallel analysis: maps file_path -> (QThread, AnalysisWorker)
            self._running_analyses = {}
            # Max concurrent analyses for the multi-file queue (each spawns ONE hython subprocess).
            # NOTE: this has ZERO effect on a single file's analysis SPEED -- one .hip = one hython
            # process whose scene-load + USD stage cook Houdini already multithreads internally.
            # It only governs how many DIFFERENT files analyze at once. Use (cpu_count - 2) to leave
            # headroom for the GUI + OS, capped at 8 since each concurrent hython on a heavy Solaris
            # scene can consume 4-8 GB RAM (uncapped cores-2 on a 32-core box would exhaust memory).
            _cpu = os.cpu_count() or 4
            self._max_parallel_analyses = min(max(1, _cpu - 2), 8)
        except Exception as e:
            error_msg = f"Error in RenderApp.__init__ (initial setup): {e}\n{traceback.format_exc()}"
            if logger:
                logger.error(error_msg)
            raise
        self.render_thread = None; self.render_worker = None; self.analysis_thread = None; self.analysis_worker = None
        self._retired_analysis = []  # strong refs to superseded analysis (thread, worker) until they finish
        self._analysis_generation = 0  # stale-result guard for retired analyses
        self.active_render_process = None
        self.is_rendering = False  # Track if rendering is in progress
        # One-time RAM cleanup flag: ensures we only force-close heavy apps once per analysis/session
        self._ram_freed_for_session = False
        # Per-job log windows (Local Render mode)
        self.job_windows = {}  # pass_name -> RenderJobWindow (legacy, kept for compatibility)
        self._active_job_pass = None
        self._render_queue = []  # Queue of jobs to render sequentially
        # LIVE RENDER STATE FOR THE LOCAL STATUS COLUMN.
        # {pass_name: "Waiting"|"Rendering"|"Done"|"Failed"|"Cancelled"}.
        # This dict, not the cell, is the truth: `on_item_changed` rewrites the
        # STATUS cell to Enabled/Disabled whenever a checkbox moves, so without
        # somewhere to remember the render state a single tick mid-render would
        # wipe "Rendering" off the row. Empty means no render is in flight and
        # the column means what it always did.
        self._local_render_state = {}
        self._current_render_window = None  # Single window for all passes
        self._current_render_worker = None  # Current worker being executed
        self._current_render_thread = None  # Current thread
        # Strong refs to finished-but-not-yet-destroyed render (thread, worker)
        # pairs. A QThread whose only Python ref is dropped right after quit() is
        # destroyed while its event loop may still be running -> a C++ abort that
        # ACCUMULATED across renders and crashed the tool by the 3rd launch
        # (Harshal 2026-09-10). We park each retired pair here until the thread's
        # `finished` actually fires, mirroring self._retired_analysis.
        self._retired_renders = []
        self._suppress_main_logs = False
        self._last_custom_range = {"start": "", "end": "", "step": "1"}
        self._custom_start_edited = False
        self._custom_end_edited = False
        self.log_panel_widget = None
        # Analyze-tab log simplification: raw hython/inspector passthrough is kept
        # OUT of the friendly log view (the full raw record is always written to
        # the on-disk analysis logs). The old "Show Technical Details" toggle was
        # removed 2026-09-09 -- the visible log now always reads as clean prose.
        self._last_friendly_msg = None            # de-dupe consecutive friendly error lines
        self._houdini_version_by_key = {}         # normalized hip path -> auto-resolved Houdini version info
        # UI thread dispatcher for worker callbacks
        self._ui_dispatcher = UiDispatcher()
        self._ui_dispatcher.job_finished.connect(self._on_job_finished_ui, Qt.QueuedConnection)
        self._ui_dispatcher.job_error.connect(self._on_job_error_ui, Qt.QueuedConnection)
        
        # --- Frameless window with a custom client-side titlebar -------------
        # Strip the native Windows chrome (the OS title bar + min/max/close) and
        # paint our own themed bar, so the main window matches the aqua/charcoal
        # ModeSelectionDialog. WA_TranslucentBackground must be set before show()
        # so the rounded-corner gutters are actually transparent.
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        # Single continuous glass surface: paints the charcoal gradient + aqua
        # blooms + one outer aqua hairline across the WHOLE window so the
        # titlebar zone melts into the content (no stacked-bar / divider seam).
        # AppTitleBar flattens it (square, borderless) when maximized.
        self._window_frame = WindowFrame()
        self._window_frame.setObjectName("windowFrame")

        # Content host. KEEPS the name 'central_widget' so every injected method
        # and create_layouts() that references self.central_widget / self.main_layout
        # keeps working unchanged. Transparent so the rounded frame shows at the
        # gutters/corners behind the content.
        self.central_widget = QWidget()
        self.central_widget.setObjectName("centralWidget")
        self.central_widget.setStyleSheet("#centralWidget { background: transparent; }")

        # Custom titlebar (frame ref lets it drop the corners when maximized).
        # 3.0: the mark is the real SideFX swirl in the palette accent, drawn by
        # ui.shared.icons3, and the render MODE is stated as a tag beside the
        # title -- see the note on _ModeTag. The `icon=` below is only the
        # fallback path now; the window/taskbar icon stays app_icon.ico.
        # DIVERGES FROM MONOLITH (3.0 UI overhaul).
        self.title_bar = AppTitleBar(
            self,
            title="Houdini Render Launcher",
            icon=_houdini_logo_icon(DESIGN_TOKENS['accent_primary'], size=64),
            frame=self._window_frame,
            mode_tag=("DEADLINE MODE" if self.is_deadline_mode
                      else "LOCAL RENDER"),
        )

        _frame_layout = QVBoxLayout(self._window_frame)
        _frame_layout.setContentsMargins(0, 0, 0, 0)
        _frame_layout.setSpacing(0)
        _frame_layout.addWidget(self.title_bar)
        _frame_layout.addWidget(self.central_widget, 1)
        self.setCentralWidget(self._window_frame)

        # MANAGED FARM MODE switch (feat/farm-managed-mode): Deadline mode only,
        # beside the DEADLINE MODE tag. A convenience -- any failure leaves the
        # window exactly as it was, so it can never stop the tool opening.
        if self.is_deadline_mode:
            try:
                from func.farm_managed.ui_hook import install_farm_switch
                install_farm_switch(self)
            except Exception as _farm_err:
                if logger:
                    logger.warning("Farm mode switch not shown: %s", _farm_err)

        # Frameless edge/corner resize (app-level filter -> startSystemResize).
        # Stored so the filter object is not garbage-collected.
        self._resizer = _FramelessResizer(self)

        self.main_layout = QVBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(10, 8, 10, 6)
        self.main_layout.setSpacing(8)
        try:
            if logger:
                logger.debug("Creating widgets...")
            self.create_widgets()
            if logger:
                logger.debug("Creating layouts...")
            self.create_layouts()
            if logger:
                logger.debug("Connecting signals...")
            self.connect_signals()
            if logger:
                logger.debug("Loading config...")
            self.load_config()
            if logger:
                logger.debug("Populating pass list...")
            self.populate_pass_list(None)
            if logger:
                logger.info("RenderApp initialization completed successfully")
        except Exception as e:
            error_msg = f"Error during RenderApp initialization: {e}\n{traceback.format_exc()}"
            if logger:
                logger.error(error_msg)
            QMessageBox.critical(self, "Initialization Error", f"Failed to initialize application:\n\n{error_msg}")
            raise

    # NOTE: frameless edge/corner resize is handled by _FramelessResizer (an
    # app-level event filter in ui/shared/titlebar.py, wired in __init__ as
    # self._resizer). A QMainWindow.mousePressEvent override does NOT work here:
    # the content fills the window, so child widgets consume the press before
    # the top-level ever sees it -- which is why the window felt "fixed".

    # -------------------------------------------------------------------------
    # ONE-TIME RAM CLEANUP
    # -------------------------------------------------------------------------
    def _ensure_ram_freed_before_render(self):
        """
        One-time per analysis/session:
        Before starting the first render job batch, force-close a set of
        heavy applications to free up RAM. If the user re-opens them after
        the render starts, we DO NOT touch them again.
        This flag is reset when a new .hip file is analyzed.
        """
        if getattr(self, "_ram_freed_for_session", False):
            return

        self._ram_freed_for_session = True

        # Processes to close (Windows EXE names - case-insensitive matching)
        # Note: For versioned apps like Nuke16.0.exe, we match by prefix pattern
        targets = {
            "Nuke": ["Nuke.exe", "NukeX.exe", "NukeStudio.exe", "nuke.exe", "nukex.exe", "nukestudio.exe"],
            "Houdini": ["houdinifx.exe", "hmaster.exe", "houdini.exe", "houdinicore.exe", "Houdinifx.exe", "Hmaster.exe", "Houdini.exe", "Houdinicore.exe"],
            "ReviewTool RV": ["rv.exe", "rv64.exe", "RV.exe", "RV64.exe"],
            "Google Chrome": ["chrome.exe", "Chrome.exe"],
            "Microsoft Edge": ["msedge.exe", "MsEdge.exe"],
            "Discord": ["Discord.exe", "discord.exe"],
        }
        
        # Versioned process patterns (e.g., Nuke16.0.exe, Nuke17.0.exe, etc.)
        versioned_patterns = {
            "Nuke": ["nuke"],  # Matches Nuke16.0.exe, Nuke17.0.exe, etc.
        }

        self.update_log_console("[SYS] Performing one-time RAM cleanup (Nuke/Houdini/RV/Chrome/Edge/Discord)...")

        # Use psutil for more reliable process detection and killing (if available)
        if psutil:
            for label, exe_list in targets.items():
                killed_count = 0
                processes_to_kill = set()  # Use set to avoid duplicates
                
                # First, collect all matching processes (exact matches)
                for exe_pattern in exe_list:
                    exe_name_lower = exe_pattern.lower()
                    try:
                        # Find all processes matching this executable name (case-insensitive)
                        for proc in psutil.process_iter(['pid', 'name']):
                            try:
                                proc_name_lower = proc.info['name'].lower() if proc.info['name'] else ''
                                if proc_name_lower == exe_name_lower:
                                    processes_to_kill.add(proc.info['pid'])
                            except (psutil.NoSuchProcess, psutil.AccessDenied):
                                continue
                    except Exception as e:
                        pass
                
                # Also check for versioned patterns (e.g., Nuke16.0.exe, Nuke17.0.exe, etc.)
                if label in versioned_patterns:
                    for pattern in versioned_patterns[label]:
                        pattern_lower = pattern.lower()
                        try:
                            for proc in psutil.process_iter(['pid', 'name']):
                                try:
                                    proc_name_lower = proc.info['name'].lower() if proc.info['name'] else ''
                                    # Match if process name starts with pattern and ends with .exe
                                    # e.g., "nuke" matches "nuke16.0.exe", "nukex.exe", etc.
                                    if proc_name_lower.startswith(pattern_lower) and proc_name_lower.endswith('.exe'):
                                        processes_to_kill.add(proc.info['pid'])
                                except (psutil.NoSuchProcess, psutil.AccessDenied):
                                    continue
                        except Exception as e:
                            pass
                
                # Now kill all collected processes (children first, then parents)
                for pid in processes_to_kill:
                    try:
                        parent = psutil.Process(pid)
                        children = parent.children(recursive=True)
                        # Kill children first
                        for child in children:
                            try:
                                child.kill()
                            except (psutil.NoSuchProcess, psutil.AccessDenied):
                                pass
                        # Then kill parent
                        parent.kill()
                        killed_count += 1
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                    except Exception:
                        pass
                
                if killed_count > 0:
                    self.update_log_console(f"[SYS] Closed {killed_count} {label} process(es)")
        else:
            # Fallback to taskkill if psutil not available
            for label, exe_list in targets.items():
                killed_any = False
                for exe in exe_list:
                    try:
                        # Use taskkill to mirror 'End task' in Task Manager
                        result = subprocess.run(
                            ["taskkill", "/F", "/IM", exe, "/T"],
                            check=False,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                            startupinfo=_hidden_startupinfo(),
                            text=True
                        )
                        # Check if any processes were actually killed
                        if result.returncode == 0 or "successfully" in result.stdout.lower():
                            killed_any = True
                    except Exception as e:
                        # Soft-log any issues but don't block rendering
                        pass
                
                # Also try versioned patterns with taskkill (e.g., Nuke16.0.exe)
                if label in versioned_patterns:
                    for pattern in versioned_patterns[label]:
                        try:
                            # Use wildcard pattern matching: taskkill /F /FI "IMAGENAME eq nuke*.exe" /T
                            result = subprocess.run(
                                ["taskkill", "/F", "/FI", f"IMAGENAME eq {pattern}*.exe", "/T"],
                                check=False,
                                stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                startupinfo=_hidden_startupinfo(),
                                text=True
                            )
                            if result.returncode == 0 or "successfully" in result.stdout.lower():
                                killed_any = True
                        except Exception as e:
                            pass
                
                if killed_any:
                    self.update_log_console(f"[SYS] Closed {label} process(es)")

        self.update_log_console("[SYS] RAM cleanup completed (this will not run again until you re-analyze a .hip file or restart the tool).")

    def create_widgets(self):
        # 3.0: the cog is DRAWN in the palette accent, not a loaded bitmap with a
        # QSS hover gradient -- it follows the theme for free and cannot go
        # missing in the frozen exe. DIVERGES FROM MONOLITH (3.0 UI overhaul).
        self.settings_button = GearButton(30)
        self.drop_area = DropArea()
        self.drop_area_opacity = QGraphicsOpacityEffect(self.drop_area.drop_label)
        self.drop_area_opacity.setOpacity(1.0)
        self.drop_area.drop_label.setGraphicsEffect(self.drop_area_opacity)
        self._hide_drop_area = False
        self.passes_group = QGroupBox(""); self.settings_group = QGroupBox("Per-Pass Render Settings")
        groupbox_style = f"""
            QGroupBox {{
                background-color: {DESIGN_TOKENS['bg_card']};
                border: 1px solid {DESIGN_TOKENS['border_medium']};
                border-radius: {DESIGN_TOKENS['radius_md']};
                margin-top: {DESIGN_TOKENS['spacing_lg']};
                padding-top: {DESIGN_TOKENS['spacing_lg']};
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                subcontrol-position: top center;
                padding: 0 {DESIGN_TOKENS['spacing_md']};
                color: {DESIGN_TOKENS['accent_primary']};
                font-weight: 600;
            }}
        """
        # passes_group is a transparent passthrough: the table already has its own
        # card border and the tab is already labeled "Render Passes", so the group
        # box title + margin-top are dropped. This aligns the Render Passes content
        # top with the Analyze drop-area top (removes the ~14px offset).
        self.passes_group.setStyleSheet("QGroupBox { background-color: transparent; border: none; margin-top: 0; padding-top: 0; }")
        self.settings_group.setStyleSheet(groupbox_style)

        # Inline Deadline summary group (Deadline mode only; values synced from config)
        self.deadline_summary_group = QGroupBox("Deadline Settings")
        self.deadline_summary_group.setStyleSheet(groupbox_style)
        self.deadline_summary_group.setVisible(False)
        dl_form = QFormLayout(self.deadline_summary_group)
        dl_form.setContentsMargins(4, 6, 8, 6)
        dl_form.setHorizontalSpacing(8)
        dl_form.setVerticalSpacing(3)
        dl_form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        dl_form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        dl_form.setFormAlignment(Qt.AlignLeft | Qt.AlignTop)

        value_style = f"color: {DESIGN_TOKENS['text_primary']};"
        label_style = f"color: {DESIGN_TOKENS['text_secondary']};"

        # Server is hard-coded and no longer exposed in the UI.
        self.dl_summary_username = QLabel(""); self.dl_summary_username.setStyleSheet(value_style)
        self.dl_summary_username.setToolTip("Read-only: OS login on this PC (USERNAME / USER / getpass)")
        self.dl_summary_department = QLabel(""); self.dl_summary_department.setStyleSheet(value_style)

        # Pools: checkbox grid with add field (horizontal, multi-column for readability)
        self.dl_pools_container = QWidget()
        self.dl_pools_layout = QVBoxLayout(self.dl_pools_container)
        self.dl_pools_layout.setContentsMargins(0, 0, 0, 0)
        self.dl_pools_layout.setSpacing(4)
        self.dl_pools_grid = QGridLayout()
        self.dl_pools_grid.setContentsMargins(0, 0, 0, 0)
        self.dl_pools_grid.setHorizontalSpacing(16)
        self.dl_pools_grid.setVerticalSpacing(4)
        self.dl_pools_layout.addLayout(self.dl_pools_grid)

        self.dl_pool_checkboxes = {}
        self.dl_pool_add_edit = QLineEdit()
        self.dl_pool_add_edit.setPlaceholderText("New pool...")
        self.dl_pool_add_edit.setStyleSheet(
            f"background-color: {DESIGN_TOKENS['bg_input']}; "
            f"color: {DESIGN_TOKENS['text_primary']}; "
            f"border: 1px solid {DESIGN_TOKENS['border_medium']}; "
            f"border-radius: {DESIGN_TOKENS['radius_sm']}; "
            "padding: 2px 6px;"
        )
        add_btn = QPushButton("Add")
        add_btn.setFixedHeight(20)
        add_btn.clicked.connect(self._deadline_add_pool_from_summary)
        add_row = QHBoxLayout()
        add_row.addWidget(self.dl_pool_add_edit)
        add_row.addWidget(add_btn)
        add_row.addStretch()
        # Add-row always lives under the grid; checkboxes are managed inside dl_pools_grid
        self.dl_pools_layout.addLayout(add_row)

        pools_scroll = QScrollArea()
        pools_scroll.setWidget(self.dl_pools_container)
        pools_scroll.setWidgetResizable(True)
        # Taller area so all pool checkboxes are clearly visible and not cramped
        pools_scroll.setMaximumHeight(200)
        pools_scroll.setFrameShape(QFrame.NoFrame)
        pools_scroll.setStyleSheet("background-color: transparent;")

        # Editable fields for priority / chunk size
        input_style = (
            f"background-color: {DESIGN_TOKENS['bg_input']}; "
            f"color: {DESIGN_TOKENS['text_primary']}; "
            f"border: 1px solid {DESIGN_TOKENS['border_medium']}; "
            f"border-radius: {DESIGN_TOKENS['radius_sm']}; "
            f"padding: 2px 6px; font-size: {DESIGN_TOKENS['font_size_base']};"
        )
        self.dl_summary_priority = QLineEdit(""); self.dl_summary_priority.setStyleSheet(input_style)
        self.dl_summary_chunk = QLineEdit(""); self.dl_summary_chunk.setStyleSheet(input_style)
        self.dl_summary_priority.setMaximumWidth(96)
        self.dl_summary_chunk.setMaximumWidth(96)
        dl_prio_chunk_row = QWidget()
        dl_prio_chunk_h = QHBoxLayout(dl_prio_chunk_row)
        dl_prio_chunk_h.setContentsMargins(0, 0, 0, 0)
        dl_prio_chunk_h.setSpacing(8)
        _lbl_prio = QLabel("Priority:"); _lbl_prio.setStyleSheet(label_style)
        dl_prio_chunk_h.addWidget(_lbl_prio)
        dl_prio_chunk_h.addWidget(self.dl_summary_priority)
        dl_prio_chunk_h.addSpacing(20)
        _lbl_chunk = QLabel("Chunk Size:"); _lbl_chunk.setStyleSheet(label_style)
        dl_prio_chunk_h.addWidget(_lbl_chunk)
        dl_prio_chunk_h.addWidget(self.dl_summary_chunk)
        dl_prio_chunk_h.addStretch()

        lbl = QLabel("Username:"); lbl.setStyleSheet(label_style); dl_form.addRow(lbl, self.dl_summary_username)
        lbl = QLabel("Department:"); lbl.setStyleSheet(label_style); dl_form.addRow(lbl, self.dl_summary_department)
        lbl = QLabel("Pools:"); lbl.setStyleSheet(label_style); dl_form.addRow(lbl, pools_scroll)
        dl_form.addRow(QLabel(""), dl_prio_chunk_row)

        self.filter_edit = QLineEdit(); self.filter_edit.setPlaceholderText("Filter passes...")
        # Style filter edit with glassy orange theme
        self.filter_edit.setStyleSheet(f"""
            QLineEdit {{
                background-color: {DESIGN_TOKENS['bg_input']};
                color: {DESIGN_TOKENS['text_primary']};
                border: 1px solid {DESIGN_TOKENS['border_medium']};
                border-radius: {DESIGN_TOKENS['radius_sm']};
                padding: {DESIGN_TOKENS['spacing_sm']} {DESIGN_TOKENS['spacing_md']};
            }}
            QLineEdit:hover {{
                background-color: {DESIGN_TOKENS['bg_input_hover']};
                border: 1px solid rgba(104, 207, 235, 0.5);
            }}
            QLineEdit:focus {{
                background-color: {DESIGN_TOKENS['bg_input_hover']};
                border: 2px solid {DESIGN_TOKENS['accent_primary']};
            }}
            QLineEdit::placeholder {{
                color: {DESIGN_TOKENS['text_muted']};
            }}
        """)
        self.pass_status_label = QLabel("Select passes..."); self.pass_status_label.setWordWrap(True)
        # 3.0: the selection count. It sat flush against the table's bottom
        # border in `text_muted` -- dim enough to look like an artifact and close
        # enough to be clipped by the rounded edge. It is a LABEL, so it is blue,
        # and it gets a little air.
        self.pass_status_label.setFont(_theme3.font(11, QFont.Weight.DemiBold, 0.6))
        self.pass_status_label.setStyleSheet(
            "background: transparent; color: %s; padding: 6px 4px 2px 4px;"
            % label_blue())
        
        # --- TABLE WIDGET SETUP ---
        # PassesTable is a QTableWidget that paints the approved Screen 2 card
        # (aurora + per-row scrims) underneath its cells. It is a SUBCLASS, so
        # every call site here is untouched -- the same reason the 3.0 buttons
        # subclass QPushButton rather than replacing it.
        self.passes_table = PassesTable()
        # LOCAL MODE IS FIVE COLUMNS, the fifth being STATUS.
        # Deadline mode replaces all of this with its own 8 columns.
        self.passes_table.setColumnCount(5)
        self.passes_table.setHorizontalHeaderLabels(["PASS NAME", "OUTPUT PATH", "FRAME RANGE", "RESOLUTION", "STATUS"])
        self.passes_table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.passes_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.passes_table.verticalHeader().hide()
        self.passes_table.verticalHeader().setDefaultSectionSize(34)
        self.passes_table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self.passes_table.setTextElideMode(Qt.ElideMiddle)
        self.passes_table.setWordWrap(False)
        self.passes_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        header = self.passes_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Interactive)
        header.resizeSection(0, 260)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Interactive)
        header.resizeSection(2, 150)   # Frame Range
        header.setSectionResizeMode(3, QHeaderView.Interactive)
        header.resizeSection(3, 160)   # Resolution
        header.setSectionResizeMode(4, QHeaderView.Fixed)
        header.resizeSection(4, 120)   # Status

        self.passes_table.setShowGrid(False)
        self.passes_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.passes_table.setEnabled(False)

        # 3.0 SKIN (2026-08-31). The shared table skin, plus the two things this
        # table needs that the Analyze queue does not: a checkbox indicator, and
        # an in-cell QLineEdit (the per-pass Resolution boxes and the editable
        # per-hip Priority / Chunk).
        #
        # `item_color=False` IS LOAD-BEARING. This table colours its own cells --
        # ORANGE where the artist has overridden a value, quiet grey where it is
        # still the default -- and a `QTableWidget::item {{ color: ... }}` rule
        # BEATS the model's ForegroundRole, so spelling one here would erase
        # exactly the distinction those columns exist to make. Measured in the
        # render-job window, not assumed.
        #
        # THE INDICATOR IS AN EMPTY SLOT, AND THAT IS THE WHOLE TRICK. The pass
        # on/off control is the G4 "iOS liquid glass" toggle Harshal picked on
        # 2026-08-29, which is hand-painted glass and cannot be expressed in a
        # stylesheet at all -- QSS has no additive blend and cannot refract.
        #
        # So the rule below asks Qt for an indicator of exactly the toggle's
        # size that draws NOTHING, and `PassStatusDelegate._paint_pass_toggle`
        # blits the real control into the rect Qt reserved. Qt therefore keeps
        # doing the layout, the column sizing, the hit-testing and the
        # CheckStateRole toggling, and the live Deadline submit path -- which
        # reads checkState from the MODEL -- is untouched by the re-skin.
        #
        # The slot is `toggle3.ROW_TOGGLE_H` (20) times the G4 aspect Harshal
        # chose (2.20, his "W3" -- *"it looks very long toggle button"*), PLUS
        # the measured room the lit state's glow needs either side. It is
        # spelled from the module rather than typed, so the slot and the control
        # cannot end up different sizes.
        #
        # WHAT THIS REPLACED: a filled accent block. Before that, 2.0 used
        # `image: url(:/icons/check_aqua.png)` -- worth remembering only because
        # QSS `url()` cannot take a `data:` URI and fails SILENTLY when given
        # one, a trap already paid for on this project.
        self.passes_table.setStyleSheet(
            table3_qss(item_color=False)
            + """
            QTableWidget {{
                font-family: 'Montserrat', 'Segoe UI', sans-serif;
                font-size: 12px;
                /* TRANSPARENT SO THE PAINTED CARD SURVIVES. `PassesTable`
                   draws the aurora and the per-row scrims in its paintEvent,
                   and QTableView fills the viewport with this brush right
                   afterwards -- a solid colour here erases the lot. The
                   border and radius still come from the shared skin above. */
                background: transparent;
            }}
            QTableWidget::indicator {{
                width: {t3togw}px; height: {t3togh}px;
                border: none;
                background: transparent;
                image: none;
            }}
            QTableWidget QLineEdit {{
                background-color: {t3field};
                color: {t3text};
                border: 1px solid {t3accent};
                border-radius: 5px;
                padding: 1px 5px;
                selection-background-color: {t3accent};
                selection-color: {t3text};
            }}
            """.format(t3line=_theme3.TOKENS["line"],
                       t3field=_theme3.TOKENS["field"],
                       t3accent=_theme3.TOKENS["accent"],
                       t3text=_theme3.TOKENS["text"],
                       t3togw=int(round(PASS_TOGGLE_SLOT_W)),
                       t3togh=int(round(PASS_TOGGLE_H))))
        # PassStatusDelegate (extends _PassesForegroundDelegate) handles three
        # things in one table-wide delegate: the Enabled/Disabled status pill
        # (col 2, Local mode), Deadline hip-file group-header hover suppression,
        # and ForegroundRole text colors for every other cell.
        self.passes_table.setItemDelegate(PassStatusDelegate(self.passes_table))

        # Create tree widget for Deadline mode (multiple files, hierarchical)
        self.passes_tree = QTreeWidget()
        self.passes_tree.setColumnCount(2)
        self.passes_tree.setHeaderLabels(["Pass Name", "Output Path"])
        self.passes_tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        # Ensure full row selection - QTreeWidget doesn't have setSelectionBehavior like QTableWidget
        # But we can use the selection model to select entire rows
        self.passes_tree.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.passes_tree.setTextElideMode(Qt.ElideMiddle)
        self.passes_tree.setWordWrap(False)
        self.passes_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.passes_tree.header().setSectionResizeMode(0, QHeaderView.Interactive)
        self.passes_tree.header().resizeSection(0, 200)
        self.passes_tree.header().setSectionResizeMode(1, QHeaderView.Stretch)
        self.passes_tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.passes_tree.setEnabled(False)
        self.passes_tree.setIndentation(12)  # Indentation to show parent/child hierarchy
        self.passes_tree.setRootIsDecorated(True)  # Keep expand/collapse functionality
        self.passes_tree.setRootIsDecorated(True)  # Keep expand/collapse icons for parent items
        # Note: Using Unicode arrow characters (â–¶/â–¼) in text instead of custom delegate for simplicity
        # Match Local mode table exactly: transparent by default, orange only on selection, no cards
        self.passes_tree.setStyleSheet(f"""
            QTreeWidget {{
                background-color: {DESIGN_TOKENS['bg_card']};
                border: 1px solid {DESIGN_TOKENS['border_medium']};
                border-radius: {DESIGN_TOKENS['radius_md']};
                gridline-color: transparent;
                selection-background-color: transparent;
                selection-color: {DESIGN_TOKENS['text_primary']};
                outline: 0;
                show-decoration-selected: 0;
            }}
            QTreeWidget::viewport {{
                background-color: {DESIGN_TOKENS['bg_card']};
            }}
            /* All items (parent and child) - NO ORANGE, transparent by default */
            QTreeWidget::item {{
                background-color: transparent !important;
                color: {DESIGN_TOKENS['text_primary']};
                border: none;
                border-radius: 0;
                padding: 2px 4px;
                padding-left: 0px;
                margin: 0;
            }}
            QTreeWidget::item:hover {{
                background-color: transparent !important;
            }}
            QTreeWidget::item:selected {{
                background-color: rgba(76, 175, 80, 0.3) !important;
                color: {DESIGN_TOKENS['text_primary']};
            }}
            QTreeWidget::item:selected:active {{
                background-color: rgba(76, 175, 80, 0.3) !important;
            }}
            QTreeWidget::item:!selected {{
                background-color: transparent !important;
            }}
            /* Parent items - NO ORANGE, same as child items */
            QTreeWidget::item:parent {{
                background-color: transparent !important;
                color: {DESIGN_TOKENS['text_primary']};
                border: none;
                border-radius: 0;
                padding-left: 0px !important;
                margin-left: 0px !important;
            }}
            QTreeWidget::item:parent:hover {{
                background-color: transparent !important;
            }}
            QTreeWidget::item:parent:selected {{
                background-color: rgba(76, 175, 80, 0.3) !important;
                color: {DESIGN_TOKENS['text_primary']};
            }}
            QTreeWidget::item:parent:selected:active {{
                background-color: rgba(76, 175, 80, 0.3) !important;
            }}
            QTreeWidget::item:parent:!selected {{
                background-color: transparent !important;
            }}
            /* Ensure checkboxes are always visible */
            QTreeWidget::indicator {{
                width: 16px;
                height: 16px;
            }}
            QTreeWidget::indicator:unchecked {{
                border: 1px solid {DESIGN_TOKENS['border_medium']};
                background-color: {DESIGN_TOKENS['bg_input']};
            }}
            QTreeWidget::indicator:checked {{
                border: 1px solid {DESIGN_TOKENS['accent_primary']};
                border-radius: 4px;
                background-color: rgba(104, 207, 235, 0.15);
                image: url(:/icons/check_aqua.png);
            }}
            /* Expand/collapse arrows for parent items - Custom arrow icons */
            QTreeWidget::branch {{
                background-color: transparent;
            }}
            /* Hide branch area for child items (they don't expand) */
            QTreeWidget::branch:!has-children {{
                width: 0px;
            }}
            /* Show branch arrows for parent items - remove width to eliminate padding */
            QTreeWidget::branch:has-children {{
                width: 0px;
                height: 0px;
            }}
            /* Hide default Qt branch indicators - we'll use custom delegate arrows */
            QTreeWidget::branch:has-children:open {{
                image: none;
            }}
            QTreeWidget::branch:has-children:closed {{
                image: none;
            }}
            QHeaderView::section {{
                background-color: {DESIGN_TOKENS['bg_input']};
                color: {DESIGN_TOKENS['text_primary']};
                border: none;
                border-bottom: 1px solid {DESIGN_TOKENS['border_medium']};
                padding: {DESIGN_TOKENS['spacing_sm']} {DESIGN_TOKENS['spacing_md']};
                font-weight: 600;
                border-radius: {DESIGN_TOKENS['radius_sm']};
            }}
        """)
        
        # Container widget to hold either table or tree
        self.passes_container = QWidget()
        self.passes_container_layout = QVBoxLayout(self.passes_container)
        self.passes_container_layout.setContentsMargins(0, 0, 0, 0)
        self.passes_container_layout.addWidget(self.passes_table)  # Default: show table
        self.passes_container_layout.addWidget(self.passes_tree)
        self.passes_tree.hide()  # Hide tree initially
        
        self.f_start_edit=QLineEdit(); self.f_mid_edit=QLineEdit(); self.f_end_edit=QLineEdit(); self.f_step_edit=QLineEdit()
        self.res_x_edit=QLineEdit(); self.res_y_edit=QLineEdit(); self.threads_edit=QLineEdit()
        self.f_start_edit.setPlaceholderText("Start"); self.f_mid_edit.setPlaceholderText("Mid"); self.f_end_edit.setPlaceholderText("End"); self.f_step_edit.setPlaceholderText("Step")
        self.res_x_edit.setPlaceholderText("Width"); self.res_y_edit.setPlaceholderText("Height"); self.threads_edit.setPlaceholderText("Default (0)")
        
        # Apply glassy bloomy orange styling to all input fields
        input_style = f"""
            QLineEdit {{
                background-color: {DESIGN_TOKENS['bg_input']};
                color: {DESIGN_TOKENS['text_primary']};
                border: 1px solid {DESIGN_TOKENS['border_medium']};
                border-radius: {DESIGN_TOKENS['radius_sm']};
                padding: {DESIGN_TOKENS['spacing_sm']} {DESIGN_TOKENS['spacing_md']};
            }}
            QLineEdit:hover {{
                background-color: {DESIGN_TOKENS['bg_input_hover']};
                border: 1px solid rgba(104, 207, 235, 0.5);
            }}
            QLineEdit:focus {{
                background-color: {DESIGN_TOKENS['bg_input_hover']};
                border: 2px solid {DESIGN_TOKENS['accent_primary']};
            }}
            QLineEdit::placeholder {{
                color: {DESIGN_TOKENS['text_muted']};
            }}
        """
        self.f_start_edit.setStyleSheet(input_style)
        self.f_mid_edit.setStyleSheet(input_style)
        self.f_end_edit.setStyleSheet(input_style)
        self.f_step_edit.setStyleSheet(input_style)
        self.res_x_edit.setStyleSheet(input_style)
        self.res_y_edit.setStyleSheet(input_style)
        self.threads_edit.setStyleSheet(input_style)
        
        self.res_reset_btn = QPushButton("Reset Overrides")
        # Style reset button with glassy orange theme
        self.res_reset_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {DESIGN_TOKENS['bg_input']};
                color: {DESIGN_TOKENS['text_primary']};
                border: 1px solid {DESIGN_TOKENS['border_medium']};
                border-radius: {DESIGN_TOKENS['radius_sm']};
                padding: {DESIGN_TOKENS['spacing_sm']} {DESIGN_TOKENS['spacing_lg']};
                font-weight: 500;
            }}
            QPushButton:hover {{
                background-color: rgba(104, 207, 235, 0.2);
                border: 1px solid {DESIGN_TOKENS['accent_primary']};
            }}
            QPushButton:pressed {{
                background-color: rgba(104, 207, 235, 0.3);
            }}
        """)
        self.motion_blur_combo = QComboBox(); self.motion_blur_combo.addItems(["Default", "ON", "OFF"])
        # Style motion blur combo with glassy orange theme
        self.motion_blur_combo.setStyleSheet(f"""
            QComboBox {{
                background-color: {DESIGN_TOKENS['bg_input']};
                color: {DESIGN_TOKENS['text_primary']};
                border: 1px solid {DESIGN_TOKENS['border_medium']};
                border-radius: {DESIGN_TOKENS['radius_sm']};
                padding: {DESIGN_TOKENS['spacing_sm']} {DESIGN_TOKENS['spacing_md']};
            }}
            QComboBox:hover {{
                background-color: {DESIGN_TOKENS['bg_input_hover']};
                border: 1px solid rgba(104, 207, 235, 0.5);
            }}
            QComboBox:focus {{
                border: 2px solid {DESIGN_TOKENS['accent_primary']};
            }}
            QComboBox QAbstractItemView {{
                background-color: {DESIGN_TOKENS['bg_input']};
                border: 1px solid {DESIGN_TOKENS['border_medium']};
                border-radius: {DESIGN_TOKENS['radius_sm']};
                selection-background-color: {DESIGN_TOKENS['accent_primary']};
                selection-color: {DESIGN_TOKENS['text_on_accent']};
            }}
            QComboBox QAbstractItemView::item {{
                padding: {DESIGN_TOKENS['spacing_sm']} {DESIGN_TOKENS['spacing_md']};
                color: {DESIGN_TOKENS['text_primary']};
            }}
            QComboBox QAbstractItemView::item:hover {{
                background-color: rgba(104, 207, 235, 0.3);
            }}
        """)
        
        # Style motion blur combo with glassy orange theme
        self.motion_blur_combo.setStyleSheet(f"""
            QComboBox {{
                background-color: {DESIGN_TOKENS['bg_input']};
                color: {DESIGN_TOKENS['text_primary']};
                border: 1px solid {DESIGN_TOKENS['border_medium']};
                border-radius: {DESIGN_TOKENS['radius_sm']};
                padding: {DESIGN_TOKENS['spacing_sm']} {DESIGN_TOKENS['spacing_md']};
            }}
            QComboBox:hover {{
                background-color: {DESIGN_TOKENS['bg_input_hover']};
                border: 1px solid rgba(104, 207, 235, 0.5);
            }}
            QComboBox:focus {{
                border: 2px solid {DESIGN_TOKENS['accent_primary']};
            }}
            QComboBox QAbstractItemView {{
                background-color: {DESIGN_TOKENS['bg_input']};
                border: 1px solid {DESIGN_TOKENS['border_medium']};
                border-radius: {DESIGN_TOKENS['radius_sm']};
                selection-background-color: {DESIGN_TOKENS['accent_primary']};
                selection-color: {DESIGN_TOKENS['text_on_accent']};
            }}
            QComboBox QAbstractItemView::item {{
                padding: {DESIGN_TOKENS['spacing_sm']} {DESIGN_TOKENS['spacing_md']};
                color: {DESIGN_TOKENS['text_primary']};
            }}
            QComboBox QAbstractItemView::item:hover {{
                background-color: rgba(104, 207, 235, 0.3);
            }}
        """)
        # Frame mode:
        # - FFR: uses .hip frame range (locked UI; no overrides)
        # - FML: First/Middle/Last logic (existing)
        # - Custom Frame Range: user-entered start/end/step (overrides baked into headless .hip copy)
        self.frame_mode_combo = QComboBox()
        self.frame_mode_combo.addItems(["FFR", "FML", "Custom Frame Range"])
        self.frame_mode_combo.setCurrentText("FFR")
        self.frame_mode_combo.setView(QListView())
        self.frame_mode_combo.setStyleSheet(f"""
            QComboBox {{
                min-width: 80px;
                background-color: {DESIGN_TOKENS['bg_input']};
                color: {DESIGN_TOKENS['text_primary']};
                border: 1px solid {DESIGN_TOKENS['border_medium']};
                border-radius: {DESIGN_TOKENS['radius_sm']};
                padding: {DESIGN_TOKENS['spacing_sm']} {DESIGN_TOKENS['spacing_md']};
            }}
            QComboBox:hover {{
                background-color: {DESIGN_TOKENS['bg_input_hover']};
                border: 1px solid {DESIGN_TOKENS['border_strong']};
            }}
            QComboBox:focus {{
                border: 2px solid {DESIGN_TOKENS['border_focus']};
            }}
            QListView {{
                background-color: {DESIGN_TOKENS['bg_input']};
                border: 1px solid {DESIGN_TOKENS['border_medium']};
                border-radius: {DESIGN_TOKENS['radius_sm']};
            }}
            QListView::item {{
                padding: {DESIGN_TOKENS['spacing_sm']} {DESIGN_TOKENS['spacing_md']};
                color: {DESIGN_TOKENS['text_primary']};
            }}
            QListView::item:hover {{
                background-color: {DESIGN_TOKENS['accent_primary']};
                color: {DESIGN_TOKENS['bg_content']};
            }}
        """)
        self.render_all_frames_single_process_checkbox = QCheckBox("Render all frames with a single process")
        # Style the checkbox: unchecked = empty with light border, checked = green with white checkmark
        self.render_all_frames_single_process_checkbox.setStyleSheet("""
            QCheckBox { 
                color: #ffffff; 
                spacing: 6px;
            }
            QCheckBox:checked { 
                color: #68cfeb;
            }
            QCheckBox::indicator { 
                width: 18px; 
                height: 18px; 
                border: 1.5px solid #ffffff;
                border-radius: 3px;
                background: transparent;
            }
            QCheckBox::indicator:checked { 
                background: #68cfeb;
                border: 1.5px solid #68cfeb;
                border-radius: 3px;
                image: url(data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMTgiIGhlaWdodD0iMTgiIHZpZXdCb3g9IjAgMCAxOCAxOCIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48cGF0aCBkPSJNNCA5TDcgMTJMMTQgNSIgc3Ryb2tlPSJ3aGl0ZSIgc3Ryb2tlLXdpZHRoPSIyLjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPjwvc3ZnPg==);
            }
            QCheckBox::indicator:checked:hover { 
                background: #8bddf3;
                border: 1.5px solid #8bddf3;
            }
            QCheckBox::indicator:unchecked:hover {
                border: 1.5px solid #ffffff;
            }
        """)
        self.render_all_frames_single_process_checkbox.setChecked(False)  # Default unchecked
        self.render_all_frames_single_process_checkbox.setVisible(False)  # Hidden for now - parking single process option
        
        # Deadline integration UI (Deadline mode only)
        self.deadline_config_button = QPushButton("Deadline Settings")
        if self.is_deadline_mode:
            self.render_mode_combo = QComboBox(); self.render_mode_combo.addItems(["Local Render", "Submit to Deadline"])
            self.render_mode_combo.setCurrentText("Submit to Deadline")  # Default to Deadline in Deadline mode
            self.render_mode_combo.setView(QListView())
            self.render_mode_combo.setStyleSheet(f"""
                QComboBox {{
                    min-width: 150px;
                    background-color: {DESIGN_TOKENS['bg_input']};
                    color: {DESIGN_TOKENS['text_primary']};
                    border: 1px solid {DESIGN_TOKENS['border_medium']};
                    border-radius: {DESIGN_TOKENS['radius_sm']};
                    padding: {DESIGN_TOKENS['spacing_sm']} {DESIGN_TOKENS['spacing_md']};
                }}
                QComboBox:hover {{
                    background-color: {DESIGN_TOKENS['bg_input_hover']};
                    border: 1px solid {DESIGN_TOKENS['border_strong']};
                }}
                QComboBox:focus {{
                    border: 2px solid {DESIGN_TOKENS['border_focus']};
                }}
                QListView {{
                    background-color: {DESIGN_TOKENS['bg_input']};
                    border: 1px solid {DESIGN_TOKENS['border_medium']};
                    border-radius: {DESIGN_TOKENS['radius_sm']};
                }}
                QListView::item {{
                    padding: {DESIGN_TOKENS['spacing_sm']} {DESIGN_TOKENS['spacing_md']};
                    color: {DESIGN_TOKENS['text_primary']};
                }}
                QListView::item:hover {{
                    background-color: {DESIGN_TOKENS['accent_primary']};
                    color: {DESIGN_TOKENS['bg_content']};
                }}
            """)
        self.deadline_config_button.setStyleSheet(f"""
            QPushButton {{
                background-color: {DESIGN_TOKENS['bg_input']};
                color: {DESIGN_TOKENS['text_primary']};
                border: 1px solid {DESIGN_TOKENS['border_medium']};
                border-radius: {DESIGN_TOKENS['radius_sm']};
                padding: {DESIGN_TOKENS['spacing_xs']} {DESIGN_TOKENS['spacing_md']};
            }}
            QPushButton:hover {{
                background-color: {DESIGN_TOKENS['bg_input_hover']};
                border: 1px solid {DESIGN_TOKENS['border_focus']};
            }}
        """)
        # Deadline widgets (Deadline mode only)
        if self.is_deadline_mode:
            # Neither widget lives in any layout (per-hip gear dialog replaced them).
            # A parentless widget made visible becomes a stray top-level popup window.
            self.deadline_config_button.setVisible(False)
            self.deadline_monitor_widget = QWidget()
            self.deadline_monitor_widget.setVisible(False)
            self.deadline_job_ids = []  # Track submitted job IDs
            self.deadline_jobs_table = QTableWidget()
            self.deadline_jobs_table.setColumnCount(5)
            self.deadline_jobs_table.setHorizontalHeaderLabels(["Job ID", "Pass", "Status", "Progress", "Frames"])
            self.deadline_jobs_table.horizontalHeader().setStretchLastSection(True)
            self.deadline_jobs_table.setMaximumHeight(150)
        else:
            # Create dummy widgets for Local mode to avoid errors
            self.deadline_config_button = QPushButton()
            self.deadline_config_button.setVisible(False)
            self.deadline_monitor_widget = QWidget()
            self.deadline_monitor_widget.setVisible(False)
            self.deadline_job_ids = []
            self.deadline_jobs_table = QTableWidget()
        
        # LAUNCH RENDER, 3.0 -- the S5 button REVERSED. Harshal spelled the
        # look out after a first wrong reading of "reverse the color coding":
        # *"Launch render bg section will filled with orange color and text will
        # be in pure white. and left side icon will be pure white and
        # surrounding will be black."* `controls3.s5_split(reverse=True)` is
        # exactly that, so this is a swap and not a new control.
        #
        # It stays a QPushButton subclass, so every call site is untouched --
        # `_reset_launch_button` still does setText / setEnabled / clicked
        # connect+disconnect, and that matters here more than usual because this
        # button is the entry point to the live render and Deadline submit path.
        # The mark is the ROCKET (L2), which is what `design/s2_passes.py` draws
        # and what Harshal picked on 2026-08-29. It shipped as `play` only
        # because `icons3` had no rocket yet, not by choice.
        self.launch_button = SplitButton("Launch Render", "rocket", 1.0,
                                         reverse=True)
        self.launch_button.setObjectName("launchButton")
        # 3.0: the SAME S5 split button as the tabs, at the tab height, so the
        # whole top strip reads as one control repeated. Lit when the log panel
        # is open -- driven by set_primary() in toggle_log_panel, which also
        # keeps the legacy `log_open` property in step for anything still
        # reading it. DIVERGES FROM MONOLITH (3.0 UI overhaul).
        self.log_toggle_btn = SplitButton("Analysis Log", "log", 0.0, TAB_H)
        self.log_toggle_btn.setToolTip("Show or hide the analysis log panel")
        self.log_toggle_btn.setProperty("log_open", False)

        self.log_console = QTextEdit(readOnly=True)
        self.log_console.setAcceptRichText(True)  # Ensure HTML rendering works
        # Set document to use default text color but allow HTML to override
        self.log_console.document().setDefaultStyleSheet("span { color: inherit; }")
        # Feature B: the Analyze log reads as friendly prose, so give this widget a
        # Montserrat base at a comfortable reading size (~13px) instead of the app-wide
        # 9px monospace QTextEdit rule. This widget-level rule MERGES with the app QSS
        # (bg/border/etc. preserved); only font-family/size are overridden. Raw technical
        # lines wrap themselves in a monospace span so paths/tracebacks stay legible.
        # 3.0: the console is a card on the flat window ground, same tone and
        # hairline as the tables. The per-line LEVEL colours are still set
        # inline by update_log_console. DIVERGES FROM MONOLITH.
        self.log_console.setStyleSheet(log_console_qss())
        # Status label above log to show current layer/frame/progress
        self.render_status_label = QLabel("")
        self.render_status_label.setFont(_theme3.font(12, QFont.Weight.Bold, 0.3))
        self.render_status_label.setStyleSheet(
            "background: transparent; color: %s;" % _theme3.TOKENS["accent"])
        
        # Create tab widget for Analyze and Render Passes tabs (both modes use tabs)
        if True:
            self.main_tabs = QTabWidget()
            # 3.0: the tab BAR is swapped for a hand-painted S5 strip, and only
            # the bar -- every addTab()/currentChanged call site below keeps
            # working untouched. Rebuilding the tab system as a button row would
            # have meant editing the render path to change a colour.
            # DIVERGES FROM MONOLITH (3.0 UI overhaul).
            self.main_tabs.setTabBar(SplitTabBar())
            self.main_tabs.setStyleSheet("""
                QTabWidget::pane { border: none; background: transparent; top: 0px; }
                QTabBar { background: transparent; border: none; padding: 0px; }
            """)

        # Queue widgets exist only for Deadline mode's Analyze tab
        if self.is_deadline_mode:
            # Create queue table for Analyze tab
            self.queue_table = QTableWidget()
            self.queue_table.setColumnCount(5)
            self.queue_table.setHorizontalHeaderLabels(["TASKS", "SCENE NAME", "ARTIST", "START TIME", "ANALYSIS STATUS"])
            self.queue_table.setAcceptDrops(True)
            self.queue_table.viewport().setAcceptDrops(True)
            self.queue_table.setDragDropMode(QAbstractItemView.DropOnly)
            self.queue_table.setDefaultDropAction(Qt.CopyAction)
            self.queue_table.setDropIndicatorShown(True)
            self.queue_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            self.queue_table.setSelectionMode(QTableWidget.SingleSelection)
            self.queue_table.setSelectionBehavior(QTableWidget.SelectRows)
            self.queue_table.setFocusPolicy(Qt.ClickFocus)  # Allow focus for keyboard events
            self.queue_table.setItemDelegateForColumn(4, StatusColorDelegate(self.queue_table))  # Analysis Status column
            self.queue_table.verticalHeader().hide()
            self.queue_table.verticalHeader().setDefaultSectionSize(30)
            self.queue_table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            self.queue_table.setShowGrid(False)
            self.queue_table.horizontalHeader().setStretchLastSection(False)
            # 3.0: the queue table only appears AFTER a drop, which is exactly
            # why it was missed in the Analyze round -- it kept the 2.0 aqua
            # skin (teal selected row, aqua Done pill) while the screen around
            # it went orange. Harshal, 2026-08-30: *"this section doesnt fit
            # witth our color palette theme. i think we missed it."*
            # DIVERGES FROM MONOLITH (3.0 UI overhaul).
            self.queue_table.setStyleSheet(table3_qss())
            self.queue_table.setAlternatingRowColors(False)
            # Column widths â€” Interactive so user can drag-resize; Stretch on Scene Name
            header = self.queue_table.horizontalHeader()
            header.setMinimumSectionSize(48)
            header.setSectionResizeMode(0, QHeaderView.Fixed)
            header.resizeSection(0, 80)             # Tasks (#) â€” wide enough for the "TASKS" header
            header.setSectionResizeMode(1, QHeaderView.Stretch)   # Scene Name â€” fills available space
            header.setSectionResizeMode(2, QHeaderView.Interactive)
            header.resizeSection(2, 110)            # Artist
            header.setSectionResizeMode(3, QHeaderView.Interactive)
            header.resizeSection(3, 178)            # Start Time â€” fits "22/04/2026 21:50:13" + padding
            header.setSectionResizeMode(4, QHeaderView.Interactive)
            header.resizeSection(4, 148)            # Analysis Status â€” fits "Analyzing 100%"
            header.setDefaultAlignment(Qt.AlignCenter)
            header_font = QFont("Montserrat", -1); header_font.setPixelSize(12); header_font.setWeight(QFont.Weight.Bold)
            header.setFont(header_font)
            self.queue_label = QLabel("Queued Files")
            # BLUE, NOT ORANGE. It NAMES the table below it; orange is reserved
            # for state (running, overridden, selected). DIVERGES FROM MONOLITH.
            self.queue_label.setFont(_theme3.font(12, QFont.Weight.Bold, 0.8))
            self.queue_label.setStyleSheet(
                "background: transparent; color: %s; margin-top: 8px;"
                % label_blue()
            )
            self.queue_label.hide()
            self.queue_table.hide()
            
            # 3.0: the two bottom actions are the SAME S5 split button as the
            # tabs, at the action height -- primary vs secondary is one gain
            # apart, never a different shape. Each carries its own mark: a
            # FILLED play (an outline triangle reads as "preview") and a BIN
            # (a cross would mean "close this"; this button throws work away,
            # and the difference matters at the moment it is misclicked).
            # They size themselves from the label via s5_width, so the old
            # hand-counted 120x22 is gone -- a guessed width crops an S5 label.
            # DIVERGES FROM MONOLITH (3.0 UI overhaul).
            self.start_analyzing_button = SplitButton(
                "Start Analyzing", "play", 1.0, ACTION_H)
            self.start_analyzing_button.setObjectName("startAnalyzingButton")
            self.start_analyzing_button.setEnabled(False)  # until files are added

            self.clear_queue_button = SplitButton(
                "Clear Queue", "clear", 0.0, ACTION_H)
            self.clear_queue_button.setObjectName("clearQueueButton")
            self.clear_queue_button.setEnabled(False)

    def create_layouts(self):
        top_layout = QHBoxLayout()
        top_layout.setContentsMargins(0, 0, 0, 0)
        # Both modes: buttons sit on the tab bar row (corner widget), not in top_layout.
        passes_group_layout = QVBoxLayout(self.passes_group)
        passes_group_layout.setContentsMargins(0, 0, 0, 0)  # no inner inset -> content top aligns with the Analyze drop area
        # ALL / NONE beside the filter (Harshal's Q1 pick, 2026-09-01). Ticking
        # a 30-pass scene used to be 30 clicks. They sit at the RIGHT end of the
        # filter row, and they act on whatever the filter is currently showing.
        # "All" starts INACTIVE (quiet) and only lights up when every filtered
        # pass is on -- pressing it, or ticking the last one (Harshal 2026-09-10:
        # "by default this ALL button should be disabled and if user press ALL
        # button then it should be activated"). Driven by _refresh_select_all_btn.
        self.select_all_btn = SplitButton("All", "check", 0.0, TAB_H, bold=True)
        self.select_all_btn.setToolTip(
            "Tick every pass the filter is currently showing")
        self.select_none_btn = SplitButton("None", "cross", 0.0, TAB_H, bold=True)
        self.select_none_btn.setToolTip(
            "Untick every pass the filter is currently showing")
        _filter_row = QHBoxLayout()
        _filter_row.setContentsMargins(0, 0, 0, 0)
        _filter_row.setSpacing(10)
        _filter_row.addWidget(self.filter_edit, 1)
        _filter_row.addWidget(self.select_all_btn)
        _filter_row.addWidget(self.select_none_btn)
        passes_group_layout.addLayout(_filter_row)
        passes_group_layout.addWidget(self.passes_container, 1)
        passes_group_layout.addWidget(self.pass_status_label)

        # Base layout for Perâ€‘Pass Render Settings (used in both modes)
        settings_layout = QGridLayout(self.settings_group)
        settings_layout.setContentsMargins(8, 6, 8, 6)
        settings_layout.setHorizontalSpacing(8)
        settings_layout.setVerticalSpacing(4)
        settings_layout.addWidget(QLabel("Frame Range:"), 0, 0); settings_layout.addWidget(self.f_start_edit, 0, 1); settings_layout.addWidget(self.f_mid_edit, 0, 2); settings_layout.addWidget(self.f_end_edit, 0, 3); settings_layout.addWidget(self.f_step_edit, 0, 4); settings_layout.addWidget(self.frame_mode_combo, 0, 5); settings_layout.addWidget(self.render_all_frames_single_process_checkbox, 0, 6)
        settings_layout.addWidget(QLabel("Resolution:"), 1, 0); settings_layout.addWidget(self.res_x_edit, 1, 1); settings_layout.addWidget(self.res_y_edit, 1, 2)
        settings_layout.addWidget(QLabel("Threads:"), 2, 0); settings_layout.addWidget(self.threads_edit, 2, 1)
        # No Motion Blur row (removed as requested)
        settings_layout.addWidget(self.res_reset_btn, 1, 3, 2, 3)
        settings_layout.setColumnStretch(6, 1)

        # In Deadline mode, the separate Deadline Settings group will be positioned
        # to the right of this group at the render-pass layout level (see below).

        # Create UI based on mode
        self.splitter = QSplitter(Qt.Horizontal)
        if self.is_deadline_mode:
            # Deadline mode: Use tabbed interface
            # Create Analyze tab
            analyze_tab = QWidget()
            analyze_tab.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            analyze_layout = QVBoxLayout(analyze_tab)
            # 3.0 GEOMETRY. `design/s1_analyze` puts the card at x=24 with a
            # 16 px gap under the tab strip and 32 px of air above the action
            # row. main_layout already contributes 10 px left/right, so 14 here
            # lands the card on 24. DIVERGES FROM MONOLITH (3.0 UI overhaul).
            analyze_layout.setContentsMargins(14, 16, 14, 4)
            analyze_layout.setSpacing(20)  # spacing_md = 12px
            # No header row in Analyze tab (button will sit on tab row)
            analyze_layout.addWidget(self.drop_area, 1)
            analyze_layout.addWidget(self.queue_label)
            analyze_layout.addWidget(self.queue_table, 1)
            analyze_actions_layout = QHBoxLayout()
            # 3.0: THE BOTTOM-LEFT "Deadline Mode" MARKER IS GONE. Harshal,
            # 2026-08-29, pointing straight at it: *"also remove this."* The
            # fact it carried -- which mode you are in, and therefore whether
            # the button renders here or hands the job to the farm -- did not
            # go with it: it is now a tag beside the window title, where a
            # window normally states what it is. See titlebar._ModeTag.
            #
            # `deadline_mode_widget` is kept as an EMPTY, HIDDEN widget rather
            # than deleted: several methods still reference it by name, and a
            # UI round is not the place to find out which.
            # DIVERGES FROM MONOLITH (3.0 UI overhaul).
            self.deadline_mode_widget = QWidget()
            self.deadline_mode_widget.setVisible(False)
            analyze_actions_layout.addStretch()
            analyze_actions_layout.addWidget(self.start_analyzing_button)
            analyze_actions_layout.addWidget(self.clear_queue_button)
            analyze_actions_layout.setSpacing(14)
            analyze_actions_layout.setContentsMargins(0, 4, 0, 6)
            analyze_layout.addLayout(analyze_actions_layout)
            self.main_tabs.addTab(analyze_tab, "Analyze")
            # Hide drag-and-drop area for now
            self.drop_area.hide()
            
            # Create Render Passes tab
            render_passes_tab = QWidget()
            render_passes_layout = QVBoxLayout(render_passes_tab)
            render_passes_layout.setContentsMargins(8, 8, 8, 8)
            render_passes_layout.setSpacing(12)  # spacing_md = 12px
            render_passes_layout.addWidget(self.passes_group, 3)

            if self.is_deadline_mode:
                # Per-hip settings moved into âš™ dialog on each hip row â€” hide bottom panels
                self.settings_group.setVisible(False)
                self.deadline_summary_group.setVisible(False)
            else:
                render_passes_layout.addWidget(self.settings_group)

            # RIGHT-ALIGNED, not stretched across the window. The 2.0 button was
            # a full-width bar because it was a QSS pill that could be; an S5
            # button is sized by its own label (see `controls3.s5_width`), and a
            # 1700 px action button reads as a banner rather than as a control.
            # This also gives "N passes selected" its own room back -- it was
            # being clipped by the bar.
            # Bottom SUBMISSION OVERVIEW panel (Harshal 2026-09-10, "Style 2"):
            # fills the space below the table with a live summary of the ENABLED
            # passes, and HOSTS the Launch button + the developer credit in its
            # footer. Replaces the old right-aligned launch row + bottom-left
            # credit label; reparents self.launch_button so the render wiring
            # (launch_button.clicked -> start_render) is untouched.
            self.overview_panel = SubmissionOverviewPanel(self.launch_button, render_passes_tab)
            render_passes_layout.addWidget(self.overview_panel)
            self.main_tabs.addTab(render_passes_tab, "Render Passes")

            # Add tabs to splitter
            left_widget = QWidget()
            left_panel = QVBoxLayout(left_widget)
            left_panel.setContentsMargins(0, 0, 0, 0)
            corner_widget = QWidget()
            corner_layout = QHBoxLayout(corner_widget)
            corner_layout.setContentsMargins(0, 0, 6, 0)
            corner_layout.setSpacing(6)
            corner_layout.setAlignment(Qt.AlignVCenter)
            corner_layout.addWidget(self.log_toggle_btn)
            corner_layout.addWidget(self.settings_button)
            # 3.0: the strip is TAB_H tall so the tabs, the Analysis Log button
            # and the cog all sit on one baseline. The Analysis Log button sizes
            # ITSELF from its label (s5_width) -- the old setFixedHeight(22) is
            # gone with the pills. DIVERGES FROM MONOLITH (3.0 UI overhaul).
            tab_height = TAB_H
            self.main_tabs.tabBar().setFixedHeight(tab_height)
            corner_widget.setFixedHeight(tab_height)
            self.main_tabs.setCornerWidget(corner_widget, Qt.TopRightCorner)
            left_panel.addWidget(self.main_tabs)
            self.splitter.addWidget(left_widget)
            # Deadline mode now uses passes_table (same as Local mode)
            # Table is already visible by default, tree is hidden
            if hasattr(self, 'passes_tree'):
                self.passes_tree.hide()
            if hasattr(self, 'passes_table'):
                self.passes_table.show()
            self._update_analyze_view_state()
        else:
            # Local mode: tabbed interface matching Deadline mode
            # Analyze tab â€” drop area (analysis starts immediately on drop)
            analyze_tab = QWidget()
            analyze_tab.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            analyze_layout = QVBoxLayout(analyze_tab)
            # 3.0 GEOMETRY. `design/s1_analyze` puts the card at x=24 with a
            # 16 px gap under the tab strip and 32 px of air above the action
            # row. main_layout already contributes 10 px left/right, so 14 here
            # lands the card on 24. DIVERGES FROM MONOLITH (3.0 UI overhaul).
            analyze_layout.setContentsMargins(14, 16, 14, 4)
            analyze_layout.setSpacing(20)
            # 3.0: the "Local Mode" marker row is GONE for the same reason its
            # Deadline twin is -- the mode is now a tag beside the window title
            # (titlebar._ModeTag), and saying it twice on one screen made the
            # second one read as a control. Kept as an empty hidden widget
            # because other methods still reference the name.
            # DIVERGES FROM MONOLITH (3.0 UI overhaul).
            self.local_mode_widget = QWidget()
            self.local_mode_widget.setVisible(False)
            analyze_layout.addWidget(self.drop_area, 1)
            self.main_tabs.addTab(analyze_tab, "Analyze")

            # Render Passes tab â€” passes + pre-render settings + launch
            render_passes_tab = QWidget()
            render_passes_layout = QVBoxLayout(render_passes_tab)
            render_passes_layout.setContentsMargins(8, 8, 8, 8)
            render_passes_layout.setSpacing(12)
            render_passes_layout.addWidget(self.passes_group, 3)
            # Per-pass Frame Range / Resolution are now INLINE table columns -- the old
            # bottom "Per-Pass Render Settings" panel is hidden (its widgets stay alive
            # since the render path still reads frame_mode_combo + the parked checkbox).
            self.settings_group.setVisible(False)
            # RIGHT-ALIGNED, not stretched across the window. The 2.0 button was
            # a full-width bar because it was a QSS pill that could be; an S5
            # button is sized by its own label (see `controls3.s5_width`), and a
            # 1700 px action button reads as a banner rather than as a control.
            # This also gives "N passes selected" its own room back -- it was
            # being clipped by the bar.
            # Bottom SUBMISSION OVERVIEW panel (Harshal 2026-09-10, "Style 2"):
            # fills the space below the table with a live summary of the ENABLED
            # passes, and HOSTS the Launch button + the developer credit in its
            # footer. Replaces the old right-aligned launch row + bottom-left
            # credit label; reparents self.launch_button so the render wiring
            # (launch_button.clicked -> start_render) is untouched.
            self.overview_panel = SubmissionOverviewPanel(self.launch_button, render_passes_tab)
            render_passes_layout.addWidget(self.overview_panel)
            self.main_tabs.addTab(render_passes_tab, "Render Passes")

            # Same chrome as Deadline mode: tabs + corner buttons on the tab bar row
            left_widget = QWidget()
            left_panel = QVBoxLayout(left_widget)
            left_panel.setContentsMargins(0, 0, 0, 0)
            corner_widget = QWidget()
            corner_layout = QHBoxLayout(corner_widget)
            corner_layout.setContentsMargins(0, 0, 6, 0)
            corner_layout.setSpacing(6)
            corner_layout.setAlignment(Qt.AlignVCenter)
            corner_layout.addWidget(self.log_toggle_btn)
            corner_layout.addWidget(self.settings_button)
            # 3.0: the strip is TAB_H tall so the tabs, the Analysis Log button
            # and the cog all sit on one baseline. The Analysis Log button sizes
            # ITSELF from its label (s5_width) -- the old setFixedHeight(22) is
            # gone with the pills. DIVERGES FROM MONOLITH (3.0 UI overhaul).
            tab_height = TAB_H
            self.main_tabs.tabBar().setFixedHeight(tab_height)
            corner_widget.setFixedHeight(tab_height)
            self.main_tabs.setCornerWidget(corner_widget, Qt.TopRightCorner)
            left_panel.addWidget(self.main_tabs)
            self.splitter.addWidget(left_widget)
        
        right_widget = QWidget(); right_panel = QVBoxLayout(right_widget); right_panel.setContentsMargins(0, 0, 0, 0); right_panel.setSpacing(6)
        right_panel.addWidget(self.log_console)
        self.splitter.addWidget(right_widget); self.splitter.setStretchFactor(0, 7); self.splitter.setStretchFactor(1, 5)
        self.log_panel_widget = right_widget
        self.log_panel_widget.setVisible(False)
        try:
            total_w = self.splitter.size().width()
            if total_w > 0:
                self.splitter.setSizes([total_w, 0])
        except Exception:
            pass

        self.main_layout.addLayout(top_layout); self.main_layout.addWidget(self.splitter, 1)
        # 3.0: THE CREDIT MOVED TO THE BOTTOM-LEFT, and both halves of that are
        # on purpose. Taking the Deadline Mode switch out left that corner
        # empty, and the credit was sitting directly under Start Analyzing where
        # the button's own glow washed over it. One move fixes an empty corner
        # and an unreadable line. DIVERGES FROM MONOLITH (3.0 UI overhaul).
        # The developer credit is ONE window-bottom label shown on BOTH tabs, so
        # its position never shifts when the artist switches Analyze <-> Render
        # Passes (Harshal 2026-09-10: no jerk/shift). The Submission Overview panel
        # deliberately does NOT draw its own credit -- this label is the only one.
        # Centered.
        # "Developed by " stays faint; the NAME is the tool blue (#60a5e5) --
        # Harshal 2026-09-10. Rich text on the single shared label, so both tabs
        # get the blue name AND stay pixel-aligned (one widget, one position).
        self.credit_label = QLabel(
            '<span style="color:%s">Developed by </span>'
            '<span style="color:#60a5e5;font-weight:600">Harshal Raval</span>'
            % _theme3.TOKENS["text_faint"])
        self.credit_label.setTextFormat(Qt.RichText)
        self.credit_label.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
        self.credit_label.setFont(_theme3.font(11, QFont.Weight.Medium, 0.6))
        self.credit_label.setStyleSheet(credit_label_style())
        self.main_layout.addWidget(self.credit_label)
        # Show the window credit only on the Analyze tab; hide it on Render Passes
        # (the panel carries it there) and keep the panel current on tab switch.
        try:
            self.main_tabs.currentChanged.connect(self._on_main_tab_changed)
        except Exception:
            pass

    def connect_signals(self):
        self.drop_area.fileDropped.connect(self.on_file_dropped); self.drop_area.clear_button_clicked.connect(self.on_clear_requested)
        if self.is_deadline_mode:
            if hasattr(self, 'render_mode_combo'):
                self.render_mode_combo.currentTextChanged.connect(self.on_render_mode_changed)
            if hasattr(self, 'deadline_config_button'):
                self.deadline_config_button.clicked.connect(self.open_deadline_config_dialog)
            if hasattr(self, 'start_analyzing_button'):
                self.start_analyzing_button.clicked.connect(self.start_queue_analysis)
            if hasattr(self, 'clear_queue_button'):
                self.clear_queue_button.clicked.connect(self.clear_queue)
            if hasattr(self, 'passes_tree'):
                self.passes_tree.itemChanged.connect(self.on_tree_item_changed)
                self.passes_tree.itemSelectionChanged.connect(self.on_tree_selection_changed)
                self.passes_tree.itemClicked.connect(self.on_tree_item_clicked)
                self.passes_tree.itemExpanded.connect(self.on_tree_item_expanded)
                self.passes_tree.itemCollapsed.connect(self.on_tree_item_collapsed)
                self.passes_tree.customContextMenuRequested.connect(self.on_passes_tree_context_menu)
                self.passes_tree.installEventFilter(self)
                self.passes_tree.viewport().installEventFilter(self)
            if hasattr(self, 'queue_table'):
                self.queue_table.installEventFilter(self)
                self.queue_table.viewport().installEventFilter(self)
                self.queue_table.itemSelectionChanged.connect(self.on_queue_selection_changed)
                self.queue_table.cellClicked.connect(self.on_queue_row_clicked)
                # Add Delete key shortcut
                delete_shortcut = QShortcut(QKeySequence(Qt.Key_Delete), self.queue_table)
                delete_shortcut.activated.connect(self.handle_queue_delete)
                if logger:
                    logger.info("[QUEUE] Delete key shortcut registered")
            app = QApplication.instance()
            if app:
                app.focusChanged.connect(self.on_app_focus_changed)
        self.settings_button.clicked.connect(self.open_settings_dialog); self.launch_button.clicked.connect(self.start_render)
        self.log_toggle_btn.clicked.connect(self.toggle_log_panel)
        self.filter_edit.textChanged.connect(self.on_filter_changed)
        self.select_all_btn.clicked.connect(lambda: self._set_all_passes(True))
        self.select_none_btn.clicked.connect(lambda: self._set_all_passes(False))
        self.passes_table.itemChanged.connect(self.on_item_changed)
        # Excel-like copy/paste on the passes table (Harshal 2026-09-10): Ctrl+C
        # copies the current Resolution / Frame Range / Priority / Chunk cell,
        # Ctrl+V pastes it onto every selected row. Scoped to the table so it does
        # not shadow the app-wide copy. Both modes.
        _copy_sc = QShortcut(QKeySequence.Copy, self.passes_table)
        _copy_sc.setContext(Qt.WidgetWithChildrenShortcut)
        _copy_sc.activated.connect(self._copy_cell)
        _paste_sc = QShortcut(QKeySequence.Paste, self.passes_table)
        _paste_sc.setContext(Qt.WidgetWithChildrenShortcut)
        _paste_sc.activated.connect(self._paste_cell)
        # Single-click on a hip-header name band (cols 0-4) folds/unfolds its passes.
        self.passes_table.cellClicked.connect(self._on_passes_cell_clicked)
        self.passes_table.itemSelectionChanged.connect(self.update_visuals_and_state)
        self.passes_table.customContextMenuRequested.connect(self.on_passes_table_context_menu)
        self.res_reset_btn.clicked.connect(self.on_reset_overrides_clicked)
        self.res_x_edit.editingFinished.connect(self.on_resolution_edited); self.res_y_edit.editingFinished.connect(self.on_resolution_edited)
        self.f_start_edit.editingFinished.connect(self.on_frange_edited); self.f_mid_edit.editingFinished.connect(self.on_frange_edited)
        self.f_end_edit.editingFinished.connect(self.on_frange_edited); self.f_step_edit.editingFinished.connect(self.on_frange_edited)
        self.threads_edit.editingFinished.connect(self.on_threads_edited); self.motion_blur_combo.currentIndexChanged.connect(self.on_mblur_edited)
        self.frame_mode_combo.currentTextChanged.connect(self.on_frame_mode_changed)


def add_methods_to_class(cls):
    def hide_spawned_console_windows(self):
        if self.is_deadline_mode:
            hidden = _hide_console_windows_by_title(None)
            if logger:
                logger.info(f"Hidden console windows: {hidden}")

    def eventFilter(self, obj, event):
        # Thin guard: an exception escaping an event filter aborts the Qt loop.
        try:
            return self._event_filter_impl(obj, event)
        except Exception:
            if logger:
                logger.exception("eventFilter error (suppressed)")
            try:
                return QObject.eventFilter(self, obj, event)
            except Exception:
                return False

    def _event_filter_impl(self, obj, event):
        if self.is_deadline_mode and hasattr(self, 'queue_table'):
            if obj in (self.queue_table, self.queue_table.viewport()):
                if event.type() == QEvent.DragEnter:
                    if event.mimeData().hasUrls():
                        urls = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
                        if any(p.lower().endswith(".hip") for p in urls):
                            event.acceptProposedAction()
                            return True
                elif event.type() == QEvent.DragMove:
                    if event.mimeData().hasUrls():
                        urls = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
                        if any(p.lower().endswith(".hip") for p in urls):
                            event.acceptProposedAction()
                            return True
                elif event.type() == QEvent.Drop:
                    if event.mimeData().hasUrls():
                        files = [
                            u.toLocalFile()
                            for u in event.mimeData().urls()
                            if u.isLocalFile() and u.toLocalFile().lower().endswith(".hip")
                        ]
                        if files:
                            self.on_file_dropped(files)
                            event.acceptProposedAction()
                            return True
                elif event.type() == QEvent.MouseButtonPress and obj is self.queue_table.viewport():
                    try:
                        row = self.queue_table.rowAt(event.pos().y())
                        if row >= 0:
                            item = self.queue_table.item(row, 1)  # Scene Name column
                            if item:
                                file_key = item.data(Qt.UserRole)
                                if file_key:
                                    if logger:
                                        logger.info(f"[QUEUE] Click row={row} key={file_key}")
                                    self._show_queue_file_passes(file_key)
                    except Exception:
                        pass
                elif event.type() == QEvent.KeyPress:
                    if logger:
                        logger.info(f"[QUEUE][KEY] Key pressed: {event.key()} | obj={obj} | table_focused={self.queue_table.hasFocus()}")
                    if event.key() == Qt.Key_Delete:
                        if logger:
                            logger.info(f"[QUEUE][DELETE] Delete key detected in eventFilter")
                        self.handle_queue_delete()
                        return True
        
        # Handle passes_tree mouse clicks to ensure row selection works and handle arrow clicks
        if self.is_deadline_mode and hasattr(self, 'passes_tree'):
            if obj is self.passes_tree.viewport():
                if event.type() == QEvent.MouseButtonPress:
                    try:
                        # Get the item at the click position
                        pos = event.pos()
                        item = self.passes_tree.itemAt(pos)
                        if item and item.childCount() > 0:
                            # Check if click was on the arrow area (first ~16 pixels)
                            item_rect = self.passes_tree.visualItemRect(item)
                            arrow_area_width = 16
                            
                            # Calculate if click is in arrow area
                            click_x = pos.x()
                            item_left = item_rect.left()
                            
                            if click_x >= item_left and click_x <= item_left + arrow_area_width:
                                # Click was on arrow - toggle expand/collapse
                                if item.isExpanded():
                                    item.setExpanded(False)
                                else:
                                    item.setExpanded(True)
                                if logger:
                                    logger.info(f"[TREE][ARROW] Arrow clicked, toggled: {item.text(0)}")
                                return True  # Consume the event
                        
                        if item:
                            # Select the item when clicked (even if clicking checkbox or anywhere on row)
                            if logger:
                                logger.info(f"[TREE][CLICK] Mouse click detected on item: {item.text(0)} | pos={pos}")
                            # Schedule selection AFTER Qt processes the checkbox click
                            # Use a small delay to ensure checkbox toggle happens first
                            QTimer.singleShot(10, lambda: self._select_tree_item(item))
                            # Don't return True - let Qt process the event normally (for checkbox toggle and selection)
                    except Exception as e:
                        if logger:
                            logger.warning(f"[TREE][CLICK] Error handling click: {e}")
        
        return QObject.eventFilter(self, obj, event)

    def on_app_focus_changed(self, old, new):
        # Fires on minimize/restore/focus changes â€” must never raise (would abort
        # the app via the event loop). Guard all widget access.
        try:
            if not self.is_deadline_mode or not hasattr(self, 'queue_table'):
                return
            if old in (self.queue_table, self.queue_table.viewport()):
                if new is None:
                    self.queue_table.clearSelection()
                else:
                    try:
                        if new is not self.queue_table and not self.queue_table.isAncestorOf(new):
                            self.queue_table.clearSelection()
                    except Exception:
                        self.queue_table.clearSelection()
                if logger:
                    logger.info("[QUEUE] Selection cleared on focus change.")
        except Exception:
            pass

    @Slot(list)
    def on_file_dropped(self, file_paths):
        try:
            if isinstance(file_paths, str):
                file_paths = [file_paths]
            else:
                file_paths = list(file_paths or [])
            if logger:
                logger.info(f"File(s) dropped: {file_paths}")
            
            if self.is_deadline_mode:
                # Deadline mode: Add to queue instead of analyzing immediately
                for file_path in file_paths:
                    file_key = self._normalize_path(file_path)
                    already_queued = any(self._normalize_path(p) == file_key for p in self.analysis_queue)
                    if not already_queued:
                        self.analysis_queue.append(file_path)
                        # Store file status (keyed by normalized path)
                        self.queue_file_status[file_key] = {
                            "status": "Waiting",
                            "start_time": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
                            "artist": os.environ.get('USERNAME', 'User'),
                            "path": file_path,
                        }
                        self.update_log_console(f"[QUEUE] Added to queue: {os.path.basename(file_path)}", False)
                        if logger:
                            logger.info(f"Added file to queue: {os.path.basename(file_path)}")
                self.update_queue_table()
                self._update_analyze_view_state()
                self.start_analyzing_button.setEnabled(len(self.analysis_queue) > 0)
            else:
                # Local mode: Analyze immediately (existing behavior)
                if not file_paths:
                    return
                file_path = file_paths[0]
                # Retire any previous analysis WITHOUT destroying a running QThread
                # (fail-fast 0xC0000409); late results die on the generation guard.
                self._retire_current_analysis()
                self.on_file_cleared(clear_logs=False)
                self.hip_file_path = file_path
                self._ram_freed_for_session = False
                self.drop_area.set_loading_state("Analyzing... 0%")
                self.drop_area.reset_progress()
                self.update_log_console("[RUN] Analyzing .hip file...", False)
                if logger:
                    logger.info(f"Starting analysis for: {os.path.basename(file_path)}")
                # No Qt parent â€” self.analysis_thread/_worker hold the only strong refs;
                # they are released in _on_analysis_thread_finished AFTER the thread exits.
                self._analysis_generation += 1
                self.analysis_thread = QThread()
                # DIVERGES FROM MONOLITH: analyze with the Houdini matching THIS file's saved version.
                _an_dir, _an_info = houdini_dir_for_hip(file_path, fallback_dir=self.config.get('houdini_path'))
                self.update_log_console(f"[ANALYZE][VERSION] {_an_info}")
                # Remember the auto-resolved Houdini version so the friendly analysis
                # summary can surface it (keyed by normalized path -> survives overlap).
                try:
                    self._houdini_version_by_key[self._normalize_path(file_path)] = _an_info
                except Exception:
                    pass
                self._last_friendly_msg = None   # fresh analysis -> allow friendly errors to re-show
                self.analysis_worker = AnalysisWorker(file_path, _an_dir or self.config.get('houdini_path', ''), self.config.get('renderman_path', ''), timeout_sec=self.config.get('analysis_timeout_sec', ANALYSIS_HYTHON_TIMEOUT_SEC))
                self.analysis_worker._gen = self._analysis_generation  # stale-signal guard
                self.analysis_worker.moveToThread(self.analysis_thread)
                # CRITICAL: queued connections MUST target bound methods of a main-thread
                # QObject (self). A queued connection to a lambda/partial is delivered on
                # the SENDER's (worker) thread â€” whose event loop has already quit by
                # then, so the signal is silently dropped (see _AnalysisBridge docstring).
                self.analysis_worker.finished.connect(self._on_local_analysis_finished, Qt.QueuedConnection)
                self.analysis_worker.error.connect(self._on_local_analysis_error, Qt.QueuedConnection)
                self.analysis_worker.debug.connect(self._on_local_analysis_debug, Qt.QueuedConnection)
                self.analysis_worker.progress.connect(self._on_local_analysis_progress, Qt.QueuedConnection)
                # Quit the thread event loop as soon as worker.run() returns (DirectConnection = fires in worker thread)
                self.analysis_worker.finished.connect(self.analysis_thread.quit, Qt.DirectConnection)
                self.analysis_worker.error.connect(lambda _msg: self.analysis_thread.quit() if self.analysis_thread else None, Qt.DirectConnection)
                self.analysis_thread.started.connect(self.analysis_worker.run)
                self.analysis_thread.finished.connect(self.analysis_worker.deleteLater, Qt.QueuedConnection)
                self.analysis_thread.finished.connect(self.analysis_thread.deleteLater, Qt.QueuedConnection)
                # Only after the thread has fully exited is it safe to drop the refs.
                self.analysis_thread.finished.connect(self._on_analysis_thread_finished, Qt.QueuedConnection)
                self.analysis_thread.start()
        except Exception as e:
            error_msg = f"Error in on_file_dropped: {e}\n{traceback.format_exc()}"
            if logger:
                logger.error(error_msg)
            QMessageBox.critical(self, "File Drop Error", f"Failed to process dropped file:\n\n{error_msg}")

    def _update_analyze_view_state(self):
        if not self.is_deadline_mode:
            return
        has_queue = bool(self.analysis_queue)
        if hasattr(self, 'queue_label'):
            self.queue_label.setVisible(has_queue)
        if hasattr(self, 'queue_table'):
            self.queue_table.setVisible(has_queue)
        if hasattr(self, 'drop_area_opacity'):
            self.drop_area_opacity.setOpacity(0.35 if has_queue else 1.0)
        if hasattr(self, 'drop_area'):
            if getattr(self, "_hide_drop_area", False):
                self.drop_area.setVisible(False)
            else:
                self.drop_area.setVisible(not has_queue)
        if hasattr(self, 'clear_queue_button'):
            self.clear_queue_button.setEnabled(has_queue)
        if not has_queue:
            self.drop_area.clear_file_visuals()

    def start_queue_analysis(self):
        """Start analyzing queued .hip files using parallel threads (Deadline mode only)."""
        if not self.is_deadline_mode:
            return
        if self._queue_in_progress:
            return  # Already running; button is disabled, but guard just in case
        pending = [
            f for f in self.analysis_queue
            if self.queue_file_status.get(self._normalize_path(f), {}).get("status") == "Waiting"
        ]
        if not pending:
            self.update_log_console("[QUEUE] No files in queue to analyze.")
            return
        if logger:
            logger.info(f"[QUEUE] Starting analysis of {len(pending)} file(s), max_parallel={self._max_parallel_analyses}")
        self._queue_in_progress = True
        self._queue_pending = list(pending)
        self._ignore_analysis_results = False
        self.start_analyzing_button.setEnabled(False)
        if hasattr(self, 'clear_queue_button'):
            self.clear_queue_button.setEnabled(True)
        # Kick off up to max_parallel analyses simultaneously
        for _ in range(self._max_parallel_analyses):
            if self._queue_pending:
                self._start_one_queue_analysis()

    def _start_one_queue_analysis(self):
        """Start analysis for the next pending file in its own dedicated thread."""
        if not self._queue_pending:
            self._check_queue_complete()
            return
        if self._ignore_analysis_results:
            self._queue_pending.clear()
            self._check_queue_complete()
            return
        file_path = self._queue_pending.pop(0)
        file_key = self._normalize_path(file_path)
        if logger:
            logger.info(f"[QUEUE] Launching analysis: {os.path.basename(file_path)} | remaining={len(self._queue_pending)}")

        status_info = self.queue_file_status.get(file_key, {})
        status_info["status"] = "Analyzing"
        self.queue_file_status[file_key] = status_info
        self.update_queue_table()

        hfs  = self.config.get('houdini_path', '')
        rman = self.config.get('renderman_path', '')
        # DIVERGES FROM MONOLITH: analyze with the Houdini matching THIS file's saved version.
        _vh_dir, _vh_info = houdini_dir_for_hip(file_path, fallback_dir=(hfs or None))
        if _vh_dir:
            hfs = _vh_dir
        try:
            _analysis_log(f"[ANALYZE][VERSION] {_vh_info}")
        except Exception:
            pass
        # Remember the auto-resolved Houdini version so the friendly analysis summary
        # (in _apply_analysis_success_payload) can surface it per file.
        try:
            self._houdini_version_by_key[file_key] = _vh_info
        except Exception:
            pass
        self._last_friendly_msg = None   # fresh analysis -> allow friendly errors to re-show

        # No Qt parent â€” _running_analyses dict is the SOLE strong Python ref.
        # QThread(self) would leave the C++ object alive after Python GC drops the wrapper,
        # which causes dangling weak-ref connections and "QThread destroyed while running" aborts.
        thread = QThread()
        worker = AnalysisWorker(file_path, hfs, rman, timeout_sec=self.config.get('analysis_timeout_sec', ANALYSIS_HYTHON_TIMEOUT_SEC))
        worker.moveToThread(thread)

        # _AnalysisBridge lives in the MAIN thread (created here, never moved).
        # Connecting worker signals to bridge @Slot methods means Qt delivers them
        # to the main thread's event loop â€” not the worker thread's (which exits on quit).
        # Lambda QueuedConnections from a moved-to-thread worker are delivered to the
        # SENDER's thread queue; after thread.quit() that queue is dead and signals drop.
        bridge = _AnalysisBridge(
            file_path,
            self._on_queue_analysis_finished,
            self._on_queue_analysis_error,
            self._on_queue_analysis_progress,
            lambda t: self.update_log_console(f"[SYS][{os.path.basename(file_path)}] {t}"),
        )
        worker.finished.connect(bridge.on_finished, Qt.QueuedConnection)
        worker.error.connect(bridge.on_error,       Qt.QueuedConnection)
        worker.progress.connect(bridge.on_progress, Qt.QueuedConnection)
        worker.debug.connect(bridge.on_debug,       Qt.QueuedConnection)

        # DirectConnection: quit the thread's event loop the moment worker.run() finishes.
        worker.finished.connect(thread.quit, Qt.DirectConnection)
        worker.error.connect(lambda _msg, t=thread: t.quit(), Qt.DirectConnection)

        # thread.finished fires from the main thread (QThread object lives here),
        # so this lambda QueuedConnection is safe.
        thread.finished.connect(
            lambda fp=file_path: self._on_thread_done(fp),
            Qt.QueuedConnection
        )

        thread.started.connect(worker.run)

        # Store strong refs â€” keeps thread+worker+bridge alive until _on_thread_done fires.
        self._running_analyses[file_path] = (thread, worker, bridge)
        thread.start()
        _crash_log(f"[_start_one_queue_analysis] thread started for {os.path.basename(file_path)}")
        if logger:
            logger.debug(f"[QUEUE][THREAD] Thread started: {os.path.basename(file_path)}")
        self.update_log_console(f"[QUEUE] Analyzing: {os.path.basename(file_path)}", False)

    def _on_thread_done(self, file_path):
        """Called when QThread.finished fires â€” thread event loop fully exited, safe to delete."""
        _analysis_log(f"[THREAD_DONE] thread finished for {os.path.basename(file_path)}")
        pair = self._running_analyses.pop(file_path, None)
        if pair:
            thread, worker, bridge = pair
            worker.deleteLater()
            thread.deleteLater()
            bridge.deleteLater()
        # Don't touch UI during shutdown â€” _ignore_analysis_results is set by closeEvent/clear_queue
        if not self._ignore_analysis_results:
            QTimer.singleShot(0, self._advance_queue)

    def _on_queue_analysis_progress(self, file_path, pct):
        """Set the real target pct and let the animation timer smooth-scroll the display to it."""
        if self._ignore_analysis_results:
            return
        file_key = self._normalize_path(file_path)
        _crash_log(f"[_on_queue_analysis_progress] pct={pct} file={os.path.basename(file_path)}")
        if logger:
            logger.debug(f"[PROGRESS] {os.path.basename(file_path)} â†’ {pct}%")
        info = self.queue_file_status.get(file_key, {})
        cur = info.get("status", "")
        if cur == "Analyzing" or cur.startswith("Analyzing "):
            if not hasattr(self, '_anim_targets'):
                self._anim_targets = {}
                self._anim_display = {}
            self._anim_targets[file_key] = pct
            if file_key not in self._anim_display:
                self._anim_display[file_key] = 0
            if not hasattr(self, '_anim_timer'):
                self._anim_timer = QTimer(self)
                self._anim_timer.timeout.connect(self._tick_analysis_anim)
            if not self._anim_timer.isActive():
                self._anim_timer.start(120)

    def _update_queue_status_cell(self, file_key, text):
        """Update only the Analysis Status cell (col 4) for one file â€” no full table rebuild."""
        if not hasattr(self, 'queue_table'):
            return
        for i, fp in enumerate(self.analysis_queue):
            if self._normalize_path(fp) == file_key:
                item = self.queue_table.item(i, 4)
                if item:
                    item.setText(text)
                else:
                    new_item = QTableWidgetItem(text)
                    new_item.setTextAlignment(Qt.AlignCenter)
                    new_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    self.queue_table.setItem(i, 4, new_item)
                break

    def _tick_analysis_anim(self):
        """Timer slot: advance each file's displayed % by 1 toward its real target."""
        if not hasattr(self, '_anim_targets') or not self._anim_targets:
            if hasattr(self, '_anim_timer'):
                self._anim_timer.stop()
            return
        any_moving = False
        for file_key, target in list(self._anim_targets.items()):
            current = self._anim_display.get(file_key, 0)
            if current < target:
                current += 1
                self._anim_display[file_key] = current
                info = self.queue_file_status.get(file_key, {})
                if info.get("status", "").startswith("Analyzing"):
                    info["status"] = f"Analyzing {current}%"
                    self.queue_file_status[file_key] = info
                    self._update_queue_status_cell(file_key, f"Analyzing {current}%")
                if current < target:
                    any_moving = True
        if not any_moving:
            if hasattr(self, '_anim_timer'):
                self._anim_timer.stop()

    @Slot(str, dict)
    def _on_queue_analysis_finished(self, file_path, result):
        """Handle successful analysis of one queued file (data processing only).
        Thread lifetime and queue advancement are handled by _on_thread_done."""
        _crash_log(f"[_on_queue_analysis_finished] CALLED file={os.path.basename(file_path)} success={result.get('success')}")
        _analysis_log(f"[FINISHED_SLOT] CALLED file={os.path.basename(file_path)} success={result.get('success')} error={result.get('error','')}")
        if logger:
            logger.debug(f"[QUEUE][DONE] _on_queue_analysis_finished: {os.path.basename(file_path)} success={result.get('success')}")
        if self._ignore_analysis_results:
            return
        file_key = self._normalize_path(file_path)
        try:
            if result.get("success"):
                data = result["data"]
                self._scene_frame_range = data.get("frame_range", {}) or {}
                rops = data.get("rops", []) or []
                self.analyzed_files[file_key] = rops
                self.file_to_passes[file_key] = [p.get("path") for p in rops if p.get("path")]
                for p_info in rops:
                    rop_path = p_info.get('path', '')
                    if rop_path:
                        p_info["source_file"] = file_path
                        self.rop_info[(file_key, rop_path)] = p_info
                status_info = self.queue_file_status.get(file_key, {})
                status_info["status"] = "Done"
                self.queue_file_status[file_key] = status_info
                if hasattr(self, '_anim_targets'):
                    self._anim_targets.pop(file_key, None)
                    self._anim_display.pop(file_key, None)
                # Clean per-shot analysis block (Harshal 2026-09-09), one per queued
                # shot so multiple shots stay partitioned and never look congested.
                _hv = None
                try:
                    _hv = self._houdini_version_by_key.get(self._normalize_path(file_path))
                except Exception:
                    _hv = None
                try:
                    self._log_shot_analysis(data, os.path.basename(file_path), hou_ver=_hv, is_multi=True)
                except Exception as _e:
                    if logger:
                        logger.exception("shot analysis log failed: %s", _e)
                if logger:
                    logger.info(f"[QUEUE][DONE] {os.path.basename(file_path)} | passes={len(rops)}")
                self.populate_pass_list(None, source_file=None)
                # Defer visual update so Qt can process table paint events first.
                QTimer.singleShot(0, self.update_visuals_and_state)
                QTimer.singleShot(0, lambda fp=file_path: self._select_queue_row(fp))
            else:
                self._on_queue_analysis_error(file_path, result.get("error", "Unknown error"))
        except Exception as e:
            if logger:
                logger.exception("[QUEUE] Error processing analysis result for %s: %s", file_path, e)
            status_info = self.queue_file_status.get(file_key, {})
            status_info["status"] = "Failed"
            self.queue_file_status[file_key] = status_info
            self.update_log_console(f"[ERR] Result processing failed for {os.path.basename(file_path)}: {e}", True)
        finally:
            self.update_queue_table()
        # NOTE: do NOT call _advance_queue here â€” _on_thread_done handles it after
        # the thread event loop fully exits. Calling it here would pop a still-running thread.

    @Slot(str, str)
    def _on_queue_analysis_error(self, file_path, msg):
        """Handle failed analysis of one queued file (data processing only).
        Thread lifetime and queue advancement are handled by _on_thread_done."""
        _analysis_log(f"[ERROR_SLOT] CALLED file={os.path.basename(file_path)} msg={msg}")
        if self._ignore_analysis_results:
            return
        file_key = self._normalize_path(file_path)
        status_info = self.queue_file_status.get(file_key, {})
        status_info["status"] = "Failed"
        self.queue_file_status[file_key] = status_info
        if hasattr(self, '_anim_targets'):
            self._anim_targets.pop(file_key, None)
            self._anim_display.pop(file_key, None)
        self.update_queue_table()
        self.update_log_console(f"[ERR] Analysis failed: {os.path.basename(file_path)}: {msg}", True)
        if logger:
            logger.error(f"[QUEUE][FAIL] {file_path}: {msg}")
        # NOTE: do NOT advance queue here â€” _on_thread_done handles it

    def _advance_queue(self):
        """Start the next pending file if slots are available."""
        if self._ignore_analysis_results:
            self._queue_pending.clear()
        while len(self._running_analyses) < self._max_parallel_analyses and self._queue_pending:
            self._start_one_queue_analysis()
        self._check_queue_complete()

    def _check_queue_complete(self):
        """Mark queue as finished once all threads are done and no pending files remain."""
        if self._running_analyses or self._queue_pending:
            return
        if not self._queue_in_progress:
            return
        self._queue_in_progress = False
        self._current_queue_file = None
        self._current_queue_key = None
        remaining = any(
            self.queue_file_status.get(self._normalize_path(f), {}).get("status") == "Waiting"
            for f in self.analysis_queue
        )
        self.start_analyzing_button.setEnabled(remaining)
        self.update_log_console("[QUEUE] All analyses complete.", False)
        if logger:
            logger.info("[QUEUE] All analyses complete.")
        self._update_analyze_view_state()

    def _start_next_queue_analysis(self):
        """Legacy shim â€” redirects to new parallel system."""
        self._advance_queue()
    
    def update_queue_table(self):
        """Update the queue table with current queued files."""
        if not self.is_deadline_mode or not hasattr(self, 'queue_table'):
            return
        try:
            if logger:
                logger.debug(f"Updating queue table with {len(self.analysis_queue)} files")
            self.queue_table.blockSignals(True)
            self.queue_table.setRowCount(len(self.analysis_queue))
            for i, file_path in enumerate(self.analysis_queue):
                file_key = self._normalize_path(file_path)
                file_name = os.path.basename(file_path)
                status_info = self.queue_file_status.get(file_key, {})
                bold_font = QFont("Montserrat", -1); bold_font.setPixelSize(12); bold_font.setWeight(QFont.Weight.DemiBold)
                
                # Tasks column (row number)
                tasks_item = QTableWidgetItem(str(i + 1))
                tasks_item.setTextAlignment(Qt.AlignCenter)
                tasks_item.setFont(bold_font)
                tasks_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self.queue_table.setItem(i, 0, tasks_item)
                
                # Scene Name column
                name_item = QTableWidgetItem(file_name)
                name_item.setData(Qt.UserRole, file_key)  # Store normalized path
                name_item.setData(Qt.UserRole + 1, file_path)  # Store original path
                name_item.setTextAlignment(Qt.AlignCenter)
                name_item.setFont(bold_font)
                self.queue_table.setItem(i, 1, name_item)
                
                # Artist column
                artist_item = QTableWidgetItem(status_info.get("artist", os.environ.get('USERNAME', 'User')))
                artist_item.setTextAlignment(Qt.AlignCenter)
                artist_item.setFont(bold_font)
                self.queue_table.setItem(i, 2, artist_item)
                
                # Start Time column
                time_item = QTableWidgetItem(status_info.get("start_time", ""))
                time_item.setTextAlignment(Qt.AlignCenter)
                time_item.setFont(bold_font)
                self.queue_table.setItem(i, 3, time_item)
                
                # Analysis Status column â€” plain text, StatusColorDelegate renders pill badge
                status_text = status_info.get("status", "Waiting")
                status_item = QTableWidgetItem(status_text)
                status_item.setTextAlignment(Qt.AlignCenter)
                status_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self.queue_table.setItem(i, 4, status_item)
                
                if logger:
                    logger.info(
                        "[QUEUE][ROW] scene=%s | artist=%s | start=%s | status=%s",
                        file_name,
                        artist_item.text(),
                        time_item.text(),
                        status_text,
                    )
            if hasattr(self, 'clear_queue_button'):
                self.clear_queue_button.setEnabled(len(self.analysis_queue) > 0)
            self.queue_table.blockSignals(False)
            self._update_analyze_view_state()
        except Exception as e:
            try:
                self.queue_table.blockSignals(False)
            except Exception:
                pass
            error_msg = f"Error updating queue table: {e}\n{traceback.format_exc()}"
            if logger:
                logger.error(error_msg)
            self.update_log_console(f"[ERR] Queue table update failed: {e}", False)

    def delete_queue_file(self, row, file_path, file_key):
        """Delete a file from the queue and rebuild the tree."""
        if not self.is_deadline_mode:
            return
        try:
            if logger:
                logger.info(f"[QUEUE][DELETE] Deleting file: {os.path.basename(file_path)} | key={file_key} | row={row}")
            
            # Remove from analysis_queue
            if file_path in self.analysis_queue:
                self.analysis_queue.remove(file_path)
                if logger:
                    logger.info(f"[QUEUE][DELETE] Removed from analysis_queue. Remaining: {len(self.analysis_queue)}")
            
            # Remove from analyzed_files
            if file_key in self.analyzed_files:
                del self.analyzed_files[file_key]
                if logger:
                    logger.info(f"[QUEUE][DELETE] Removed from analyzed_files. Remaining: {len(self.analyzed_files)}")
            
            # Remove from file_to_passes and rop_info (Deadline keys are (file_key, rop_path))
            if file_key in self.file_to_passes:
                for rop_path in self.file_to_passes[file_key]:
                    key = (file_key, rop_path)
                    if key in self.rop_info:
                        del self.rop_info[key]
                    for d in (self.resolution_overrides, self.frange_overrides, self.threads_overrides, self.mblur_overrides):
                        d.pop(key, None)
                del self.file_to_passes[file_key]
                if logger:
                    logger.info(f"[QUEUE][DELETE] Removed from file_to_passes")
            
            # Remove from queue_file_status
            if file_key in self.queue_file_status:
                del self.queue_file_status[file_key]
            
            # If this was the current file being analyzed, stop it
            if self._current_queue_file == file_path:
                if self.analysis_thread and self.analysis_thread.isRunning():
                    self._ignore_analysis_results = True
                    # Never deleteLater/None a RUNNING thread â€” retire it instead.
                    self._retire_current_analysis()
                self._current_queue_file = None
                self._current_queue_key = None
                if logger:
                    logger.info(f"[QUEUE][DELETE] Stopped analysis for deleted file")

            # Stop parallel analysis worker if running for this file.
            # Only quit â€” do NOT pop from dict or call deleteLater yet.
            # _on_thread_done fires when thread exits and handles safe deletion.
            if file_path in self._running_analyses:
                thread, _worker, _bridge = self._running_analyses[file_path]
                thread.quit()

            # Remove from pending queue if present
            if file_path in self._queue_pending:
                self._queue_pending.remove(file_path)
            
            # Update UI
            self.update_queue_table()
            self.populate_pass_list(None, source_file=None)  # Rebuild tree from remaining files
            self.update_visuals_and_state()
            self._update_analyze_view_state()
            
            self.update_log_console(f"[QUEUE] Deleted: {os.path.basename(file_path)}", False)
            if logger:
                logger.info(f"[QUEUE][DELETE] Successfully deleted file. Queue: {len(self.analysis_queue)} | Analyzed: {len(self.analyzed_files)}")
        except Exception as e:
            error_msg = f"Error deleting queue file: {e}\n{traceback.format_exc()}"
            if logger:
                logger.error(f"[QUEUE][DELETE] {error_msg}")
            QMessageBox.warning(self, "Delete Error", f"Failed to delete file:\n\n{error_msg}")

    def _normalize_path(self, path_text):
        try:
            return os.path.normcase(os.path.normpath(path_text)) if path_text else path_text
        except Exception:
            return path_text

    def _normalize_pass_key(self, val):
        """Return a hashable key for pass lookup. Qt may return list for UserRole; dict/set require hashable (tuple)."""
        if val is None:
            return None
        if isinstance(val, (list, tuple)) and len(val) == 2:
            return (val[0], val[1])
        return val

    def _find_queue_path(self, file_key):
        for file_path in self.analysis_queue:
            if self._normalize_path(file_path) == file_key:
                return file_path
        return None

    def _select_queue_row(self, file_path):
        if not self.is_deadline_mode or not hasattr(self, 'queue_table') or not file_path:
            return
        file_key = self._normalize_path(file_path)
        for row in range(self.queue_table.rowCount()):
            item = self.queue_table.item(row, 1)  # Scene Name column
            if item and item.data(Qt.UserRole) == file_key:
                self.queue_table.setCurrentCell(row, 1)
                self.queue_table.selectRow(row)
                break

    def on_queue_selection_changed(self):
        if not self.is_deadline_mode or not hasattr(self, 'queue_table'):
            return
        selected_rows = {index.row() for index in self.queue_table.selectedIndexes()}
        if not selected_rows:
            return
        row = sorted(selected_rows)[0]
        item = self.queue_table.item(row, 1)  # Scene Name column
        if not item:
            return
        file_key = item.data(Qt.UserRole)
        if not file_key:
            return
        self._show_queue_file_passes(file_key)

    def on_tree_selection_changed(self):
        """Handle tree item selection changes with logging."""
        if not self.is_deadline_mode or not hasattr(self, 'passes_tree'):
            return
        selected_items = self.passes_tree.selectedItems()
        if logger:
            logger.info(f"[TREE][SELECTION] Selection changed: {len(selected_items)} items selected")
            for item in selected_items:
                is_parent = item.parent() is None
                item_text = item.text(0)
                logger.info(f"[TREE][SELECTION] Selected: {item_text} | is_parent={is_parent} | column0_bg={item.background(0).color().name() if item.background(0).style() != Qt.NoBrush else 'transparent'}")
        self.update_visuals_and_state()
    
    def on_queue_row_clicked(self, row, col):
        if not self.is_deadline_mode or not hasattr(self, 'queue_table'):
            return
        item = self.queue_table.item(row, 1)  # Scene Name column
        if not item:
            return
        file_key = item.data(Qt.UserRole)
        if not file_key:
            return
        self._show_queue_file_passes(file_key)
    
    def handle_queue_delete(self):
        """Handle Delete key press for queue table."""
        if not self.is_deadline_mode or not hasattr(self, 'queue_table'):
            return
        if logger:
            logger.info(f"[QUEUE][DELETE] handle_queue_delete called")
        selected_rows = self.queue_table.selectionModel().selectedRows()
        if logger:
            logger.info(f"[QUEUE][DELETE] Selected rows count: {len(selected_rows)}")
        if not selected_rows:
            if logger:
                logger.info(f"[QUEUE][DELETE] No rows selected, ignoring delete")
            return
        row = selected_rows[0].row()
        item = self.queue_table.item(row, 1)  # Scene Name column
        if not item:
            if logger:
                logger.warning(f"[QUEUE][DELETE] No item at row={row}, column=1")
            return
        file_path = item.data(Qt.UserRole + 1)  # Original path
        file_key = item.data(Qt.UserRole)  # Normalized key
        if logger:
            logger.info(f"[QUEUE][DELETE] Row={row} | file_path={file_path} | file_key={file_key}")
        if file_path and file_key:
            self.delete_queue_file(row, file_path, file_key)
        else:
            if logger:
                logger.warning(f"[QUEUE][DELETE] Missing file_path or file_key")

    def _show_queue_file_passes(self, file_path_or_key):
        """Show passes for a specific file (Deadline mode) - now shows all passes from all files."""
        file_key = self._normalize_path(file_path_or_key)
        rops = self.analyzed_files.get(file_key)
        if rops is None:
            # File not analyzed yet - show empty message
            if self.is_deadline_mode:
                self._populate_deadline_table()  # Will show empty message if no files analyzed
            else:
                self._populate_table(None, message_override="Analyze this file to view render passes.")
            self.passes_table.setEnabled(False)
            keys = list(self.analyzed_files.keys())
            self.update_log_console(
                f"[QUEUE] Selected file not analyzed yet. key={file_key} | available={len(keys)}"
            )
            return
        # Show all passes from all analyzed files (not just this one file)
        self.populate_pass_list(None, source_file=None)
        self.update_visuals_and_state()
        original_path = self._find_queue_path(file_key) or file_key
        total_passes = sum(len(data) for data in self.analyzed_files.values() if data)
        self.update_log_console(
            f"[QUEUE] Showing {total_passes} total passes from {len(self.analyzed_files)} file(s) | selected={os.path.basename(original_path)}"
        )

    def clear_queue(self):
        """Clear the analysis queue and stop all running analyses (Deadline mode only)."""
        if not self.is_deadline_mode:
            return
        if logger:
            logger.info("[QUEUE] Clearing queue â€” stopping all running analyses.")
        # Signal all running workers to be ignored and stop their threads
        self._ignore_analysis_results = True
        self._queue_in_progress = False
        self._queue_pending.clear()
        self._current_queue_file = None
        self._current_queue_key = None
        # Only quit â€” do NOT deleteLater here. _on_thread_done will fire when each
        # thread's event loop exits and handle safe C++ deletion.
        for fp, (thread, worker, bridge) in list(self._running_analyses.items()):
            try:
                thread.quit()
            except Exception:
                pass
        # Don't clear _running_analyses â€” _on_thread_done pops entries as threads exit.
        self.analysis_queue.clear()
        self.queue_file_status.clear()
        self.analyzed_files.clear()
        self.file_to_passes.clear()
        self.start_analyzing_button.setEnabled(False)
        if hasattr(self, 'clear_queue_button'):
            self.clear_queue_button.setEnabled(False)
        self.update_queue_table()
        self.on_file_cleared(clear_logs=False)
        self._update_analyze_view_state()
    @Slot(dict)
    def _retire_current_analysis(self):
        """Detach self.analysis_thread/_worker WITHOUT destroying a running thread.
        Strong refs are parked in self._retired_analysis until the thread finishes â€”
        dropping the only ref to a running parentless QThread fail-fast aborts the
        app (0xC0000409). The worker has no kill switch (blocking communicate), so
        a retired analysis simply runs out in the background."""
        old_t, old_w = self.analysis_thread, self.analysis_worker
        self.analysis_thread = None
        self.analysis_worker = None
        if old_t is None:
            return
        try:
            still_running = old_t.isRunning()
        except RuntimeError:
            return  # C++ object already deleted
        if not still_running:
            return
        self._retired_analysis.append((old_t, old_w))

        def _drop_retired(t=old_t):
            self._retired_analysis = [
                (tt, ww) for (tt, ww) in self._retired_analysis if tt is not t
            ]
        old_t.quit()
        try:
            old_t.finished.connect(_drop_retired, Qt.QueuedConnection)
            if not old_t.isRunning():
                _drop_retired()  # finished between quit and connect
        except RuntimeError:
            _drop_retired()

    def _stale_analysis_signal(self):
        """True when the emitting worker belongs to a retired (superseded) analysis."""
        try:
            snd = self.sender()
        except Exception:
            return False
        if snd is None:
            return False
        return getattr(snd, "_gen", None) != self._analysis_generation

    @Slot(dict)
    def _on_local_analysis_finished(self, result):
        if self._stale_analysis_signal():
            return
        self.on_analysis_finished(result)

    @Slot(str)
    def _on_local_analysis_error(self, msg):
        if self._stale_analysis_signal():
            return
        self.on_analysis_error(msg)

    @Slot(str)
    def _on_local_analysis_debug(self, t):
        self.update_log_console(f"[SYS] {t}")

    @Slot(int)
    def _on_local_analysis_progress(self, v):
        if self._stale_analysis_signal():
            return
        self.drop_area.set_progress(v)

    def _on_analysis_thread_finished(self):
        """Drop the current analysis refs only AFTER the thread has fully exited.
        Dropping them earlier (e.g. in on_analysis_finished, which fires while the
        worker thread is still winding down) destroys a RUNNING parentless QThread
        -> Windows fail-fast abort 0xC0000409. Retired threads clean themselves up."""
        snd = None
        try:
            snd = self.sender()
        except Exception:
            pass
        if snd is None or snd is self.analysis_thread:
            self.analysis_worker = None
            self.analysis_thread = None

    def on_analysis_finished(self, result):
        """Handles single-file (Local mode) analysis completion only."""
        # Deadline mode uses _on_queue_analysis_finished instead
        if self.is_deadline_mode:
            return
        # Discard results if shutdown was requested
        if self._ignore_analysis_results:
            return
        # NOTE: do NOT touch self.analysis_thread/_worker here â€” the worker thread is
        # usually still exiting when this queued slot runs; refs are released in
        # _on_analysis_thread_finished (connected to thread.finished).
        if result.get("success"):
            try:
                self._apply_analysis_success_payload(result)
            except Exception as e:
                if logger:
                    logger.exception("on_analysis_finished failed while applying results: %s", e)
                self.update_log_console(f"[ERR] Analysis UI update failed: {e}", True)
                try:
                    QMessageBox.critical(
                        self, "Analysis",
                        f"The inspector returned data, but the UI update failed:\n\n{e}\n\nCheck the log for details.",
                    )
                except Exception:
                    pass
        else:
            self.on_analysis_error(result.get("error", "Unknown error."))

    def _apply_analysis_success_payload(self, result):
        data = result["data"]
        self._scene_frame_range = data.get("frame_range", {}) or {}
        # Houdini version auto-resolved for THIS scene (stored at analysis-launch time,
        # keyed by normalized path). Captured here BEFORE the deadline branch clears
        # self._current_queue_file, so the friendly summary below can surface it.
        _sf = getattr(self, "_current_queue_file", None) if self.is_deadline_mode else getattr(self, "hip_file_path", None)
        _hou_ver_info = None
        if _sf:
            try:
                _hou_ver_info = self._houdini_version_by_key.get(self._normalize_path(_sf))
            except Exception:
                _hou_ver_info = None
        if self.is_deadline_mode and self._queue_in_progress and self._current_queue_file:
            try:
                current_file = self._current_queue_file
                current_key = self._current_queue_key or self._normalize_path(current_file)
                rops = data.get("rops", []) or []

                # Store with normalized key for consistent lookup
                self.analyzed_files[current_key] = rops
                self.file_to_passes[current_key] = [p_info.get("path") for p_info in rops if p_info.get("path")]

                # Store rop_info by (file_key, rop_path) so multiple shots never overwrite each other
                for p_info in rops:
                    rop_path = p_info.get('path', '')
                    if not rop_path:
                        continue
                    res = p_info.get("resolution", {})
                    if logger:
                        logger.info(
                            f"[ANALYZE][RESOLUTION] rop={os.path.basename(rop_path)} | "
                            f"res_x={res.get('x', 'N/A')} | res_y={res.get('y', 'N/A')} | "
                            f"resolution_from={p_info.get('debug', {}).get('resolution_from', 'N/A')}"
                        )
                    key = (current_key, rop_path)
                    self.rop_info[key] = p_info
                    p_info["source_file"] = current_file

                self.update_log_console(
                    f"[QUEUE] Stored {len(rops)} passes for {os.path.basename(current_file)} | key={current_key}"
                )
                if logger:
                    logger.info(
                        f"[QUEUE][STORE] file={os.path.basename(current_file)} | key={current_key} | passes={len(rops)} | total_files={len(self.analyzed_files)}"
                    )

                # ALWAYS rebuild entire table from ALL analyzed files
                self.populate_pass_list(None, source_file=None)
                self.update_visuals_and_state()
                self.drop_area.set_loaded_state(os.path.basename(current_file))

                status_info = self.queue_file_status.get(current_key, {})
                status_info["status"] = "Done"
                self.queue_file_status[current_key] = status_info
                if logger:
                    logger.info(
                        "[QUEUE][DONE] scene=%s | artist=%s | start=%s | status=Done",
                        os.path.basename(current_file),
                        status_info.get("artist", os.environ.get('USERNAME', 'User')),
                        status_info.get("start_time", ""),
                    )
                self.update_queue_table()
                self._current_queue_file = None
                self._current_queue_key = None
                self._select_queue_row(current_file)
            except Exception as e:
                if logger:
                    logger.exception("[QUEUE] Error after analysis finished (multi-file): %s", e)
                self.update_log_console(f"[QUEUE] Error: {e}", True)
                QMessageBox.critical(
                    self, "Analysis Error",
                    f"Error updating after analyzing {os.path.basename(self._current_queue_file or '')}:\n\n{e}\n\nCheck the log for details."
                )
                self._current_queue_file = None
                self._current_queue_key = None
        else:
            rops_list = data.get("rops", []) or []
            self.rop_info = {p_info.get("path"): p_info for p_info in rops_list if p_info.get("path")}
            self.populate_pass_list(data.get("rops"))
            self.update_visuals_and_state()
            self.drop_area.set_loaded_state(os.path.basename(self.hip_file_path))
            # Jump to the Render Passes tab so the analyzed passes are immediately visible
            if hasattr(self, "main_tabs"):
                try:
                    self.main_tabs.setCurrentIndex(1)
                except Exception:
                    pass
        # Clean per-shot analysis block (Harshal 2026-09-09 log overhaul): ONE
        # readable block per shot -- passes + renderer/settings + output, the
        # HDA inventory, and an ISSUES section (missing ROP / render settings /
        # geometry / lookdev / frame-range mismatch). Replaces the old
        # [ANALYZE][DEBUG] dumps + aqua summary; the full raw record stays in
        # the on-disk analysis log.
        try:
            _shot_lbl = os.path.basename(_sf) if _sf else "scene"
            self._log_shot_analysis(data, _shot_lbl, hou_ver=_hou_ver_info, is_multi=False)
        except Exception as _e:
            if logger:
                logger.exception("shot analysis log failed: %s", _e)

    @Slot(str)
    def on_analysis_error(self, msg):
        """Handles single-file (Local mode) analysis errors only."""
        self.drop_area.reset_progress()
        # Deadline mode errors go to _on_queue_analysis_error
        if self.is_deadline_mode:
            return
        if self._ignore_analysis_results:
            return
        # NOTE: refs released in _on_analysis_thread_finished â€” dropping them here
        # while the worker thread is still exiting hard-crashes the app (0xC0000409).
        QMessageBox.critical(self, "Analysis Failed", f"Could not analyze .hip file:\n\n{msg}")
        self.on_clear_requested()
        self.update_log_console(f"[ERR] Analysis failed: {msg}")

    def _autofix_version_folder(self, path_text, bump_next=True):
        """
        Scan directory and calculate next version for UI display only.
        Matches AutoPathGen_v4.0_beta's version scanning logic.
        This is for DISPLAY purposes - AutoPathGen inside .hip file handles actual version locking.
        """
        try:
            if not path_text: return path_text
            normalized = path_text.replace("\\", "/")
            
            # Find the version folder in the path (e.g., /v001/ or /v002/)
            # Match pattern: /v###/ or \v###\ (with separators on both sides)
            version_match = re.search(r'[\\/](v\d+)([\\/])', normalized)
            if not version_match: return path_text
            
            cur_ver = version_match.group(1)  # e.g., "v001"
            version_start = version_match.start()  # Position of leading separator
            version_end = version_match.end()  # Position after trailing separator
            
            # Extract the base directory path (everything before /v###/)
            # This matches AutoPathGen's version_scan_path logic
            base_path = normalized[:version_start].rstrip("/")
            suffix = normalized[version_end:]  # Everything after /v###/ (includes the next path component)
            
            # Ensure suffix starts with a separator if it doesn't already
            # This handles cases where the path might be malformed
            if suffix and not suffix.startswith(("/", "\\")):
                suffix = "/" + suffix
            
            # Convert to filesystem path and check if directory exists
            base_path_fs = os.path.expandvars(base_path).replace("/", os.sep)
            if not os.path.isdir(base_path_fs):
                # Directory doesn't exist yet - return original path
                return path_text
            
            # Scan for existing version folders (matching AutoPathGen_v4.0_beta logic)
            candidates = []
            try:
                for d in os.listdir(base_path_fs):
                    d_path = os.path.join(base_path_fs, d)
                    # Match pattern: v### (e.g., v001, v002, v003)
                    if re.fullmatch(r"v\d+", d) and os.path.isdir(d_path):
                        try:
                            version_num = int(d[1:])  # Extract number (e.g., "001" -> 1)
                            candidates.append((version_num, d))
                        except ValueError:
                            continue
            except (OSError, PermissionError) as e:
                # Can't read directory - return original path
                return path_text
            
            if not candidates:
                # No existing versions found - if bump_next, use v002, otherwise keep v001
                if bump_next:
                    target_dir = "v002"
                    corrected = (base_path + "/" + target_dir + suffix).replace("/", os.sep)
                    if target_dir != cur_ver:
                        self.update_log_console(f"[INFO] Version preview: {cur_ver} -> {target_dir} (no existing versions found)")
                    return corrected
                else:
                    return path_text
            
            # Find maximum version number (matching AutoPathGen_v4.0_beta's logic)
            max_num, max_dir = max(candidates, key=lambda t: t[0])
            
            # Calculate next version (matching AutoPathGen_v4.0_beta: next_version_num = max_version + 1)
            if bump_next:
                next_version_num = max_num + 1
                # Format with 3 digits (v001, v002, etc.) matching AutoPathGen's format
                target_dir = f"v{next_version_num:03d}"
            else:
                # Don't bump - use the max existing version
                target_dir = max_dir
            
            # Reconstruct path with corrected version
            corrected = (base_path + "/" + target_dir + suffix).replace("/", os.sep)
            
            if target_dir != cur_ver:
                self.update_log_console(f"[INFO] Version preview: {cur_ver} -> {target_dir} (found max: {max_dir})")
            
            return corrected
        except Exception as e:
            # On any error, return original path unchanged
            return path_text
    
    @Slot()
    def _create_headless_render_copy(self, original_hip_path):
        """
        Create a copy of the .hip file in a 'Headless Render' folder with versioning.
        Returns the path to the copied file, or original path if copy fails.
        """
        try:
            # Get directory and filename from original path
            hip_dir = os.path.dirname(original_hip_path)
            hip_filename = os.path.basename(original_hip_path)
            
            # Create "Headless Render" folder in the same directory
            headless_dir = os.path.join(hip_dir, "Headless Render")
            os.makedirs(headless_dir, exist_ok=True)
            
            # Extract base name and extension
            base_name, ext = os.path.splitext(hip_filename)
            
            # Generate new filename: {original_name}_BatchRender_v001.hip
            version = 1
            while True:
                new_filename = f"{base_name}_BatchRender_v{version:03d}{ext}"
                new_path = os.path.join(headless_dir, new_filename)
                
                # If file doesn't exist, we can use this version
                if not os.path.exists(new_path):
                    break
                version += 1
            
            # Copy the file
            shutil.copy2(original_hip_path, new_path)
            self.update_log_console(f"[SYS] Created headless render copy: {new_filename}")
            return new_path
            
        except Exception as e:
            self.update_log_console(f"[WARN] Failed to create headless render copy: {e}. Using original file.")
            return original_hip_path

    def _bake_frame_range_overrides_into_hip(self, hip_path: str, overrides_by_rop: dict, log_to_ui: bool = True):
        """
        Bake ONLY frame range overrides into the given hip file by setting ROP parms:
        - trange = 1
        - f1/f2/f3 = start/end/step

        This is intentionally minimal (unlike earlier baking attempts) to keep it robust and fast.
        """
        if not hip_path or not overrides_by_rop:
            return

        # Find hython MATCHING the scene's Houdini version (DIVERGES FROM MONOLITH: version-aware).
        # A 21.x hip modified+saved by 20.5 hython would not cook correctly, so resolve the matching
        # install first; fall back to the configured path, then any installed Houdini.
        houdini_path = (self.config or {}).get("houdini_path", "")
        hython_exe, _hdir, _vinfo = hython_for_hip(hip_path, fallback_dir=(houdini_path or None))
        try:
            _analysis_log(f"[BAKE_FR][VERSION] {_vinfo}")
        except Exception:
            pass
        if not hython_exe:
            _nd = newest_installed_dir()
            if _nd:
                _cand = os.path.join(_nd, "bin", "hython.exe")
                if os.path.exists(_cand):
                    hython_exe = _cand
        if not hython_exe:
            raise RuntimeError("Could not find hython.exe. Please configure Houdini path in Settings.")

        # Build a tiny hython script that sets parms and saves.
        import tempfile, json as _json

        payload = {"hip": hip_path, "overrides": overrides_by_rop}
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as jf:
            jf.write(_json.dumps(payload))
            json_path = jf.name

        script = r"""
import hou, os, sys, json

# CRITICAL: Override houdini.env's hou.setUpdateMode(hou.updateMode.Manual)
hou.setUpdateMode(hou.updateMode.AutoUpdate)

def _eprint(*a):
    try:
        print(*a, file=sys.stderr)
    except Exception:
        pass

json_path = sys.argv[1]
with open(json_path, "r", encoding="utf-8") as f:
    data = json.load(f)

hip = data.get("hip", "")
overrides = data.get("overrides", {}) or {}

_eprint(f"[BAKE_FR] Loading hip: {hip}")
hou.hipFile.load(hip, suppress_save_prompt=True, ignore_load_warnings=True)

applied = 0
for rop_path, fr in overrides.items():
    try:
        rop = hou.node(rop_path)
        if not rop:
            _eprint(f"[BAKE_FR][WARN] ROP not found: {rop_path}")
            continue
        start = int(fr.get("start", 1))
        end = int(fr.get("end", 1))
        step = int(fr.get("step", 1))
        if start <= 0 or end <= 0 or step <= 0 or start > end:
            _eprint(f"[BAKE_FR][WARN] Invalid range for {rop_path}: {start}-{end}x{step}")
            continue

        p = rop.parm("trange")
        if p: p.set(1)
        p = rop.parm("f1")
        if p: p.set(start)
        p = rop.parm("f2")
        if p: p.set(end)
        # f3 naming can vary
        p = rop.parm("f3") or rop.parm("inc") or rop.parm("frameinc")
        if p: p.set(step)

        _eprint(f"[BAKE_FR] Applied {rop_path}: {start}-{end}x{step}")
        applied += 1
    except Exception as e:
        _eprint(f"[BAKE_FR][WARN] Failed for {rop_path}: {e}")

_eprint(f"[BAKE_FR] Saving hip (applied={applied})...")
hou.hipFile.save(file_name=hip)
_eprint("[BAKE_FR] Done")
"""

        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as sf:
            sf.write(script)
            script_path = sf.name

        try:
            if log_to_ui:
                self.update_log_console(f"[SYS] Baking frame range overrides into headless hip...")
            else:
                print("[SYS] Baking frame range overrides into headless hip...")
            result = subprocess.run(
                [hython_exe, script_path, json_path],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                startupinfo=_hidden_startupinfo(),
            )
            out = (result.stdout or "") + ("\n" + result.stderr if result.stderr else "")
            for line in (out.splitlines() if out else []):
                if line.strip():
                    if log_to_ui:
                        self.update_log_console(f"[BAKE_FR] {line.strip()}")
                    else:
                        print(f"[BAKE_FR] {line.strip()}")
            if result.returncode != 0:
                raise RuntimeError(f"hython returned {result.returncode}")
        finally:
            for p in (script_path, json_path):
                try:
                    os.unlink(p)
                except Exception:
                    pass
    
    def _create_deadline_render_copy(self, original_hip_path, locked_username):
        """
        Create a Deadline-specific copy of the .hip file in a 'Deadline' folder.
        Injects a Python script node that locks the username for AutoPathGen.
        Returns the path to the copied file, or original path if copy fails.
        """
        try:
            # Get directory and filename from original path
            hip_dir = os.path.dirname(original_hip_path)
            hip_filename = os.path.basename(original_hip_path)
            
            # Create "Deadline" folder in the same directory
            deadline_dir = os.path.join(hip_dir, "Deadline")
            os.makedirs(deadline_dir, exist_ok=True)
            
            # Extract base name and extension
            base_name, ext = os.path.splitext(hip_filename)
            
            # Generate new filename: {original_name}_Deadline_v001.hip
            version = 1
            while True:
                new_filename = f"{base_name}_Deadline_v{version:03d}{ext}"
                new_path = os.path.join(deadline_dir, new_filename)
                
                # If file doesn't exist, we can use this version
                if not os.path.exists(new_path):
                    break
                version += 1
            
            # Copy the file
            shutil.copy2(original_hip_path, new_path)
            
            # Now inject a Python script node to lock the username
            # We'll use hython to modify the .hip file
            hython_script = f"""
import hou
import sys
import os

# CRITICAL: Override houdini.env's hou.setUpdateMode(hou.updateMode.Manual)
# This ensures nodes cook automatically when modifying the Deadline .hip file
hou.setUpdateMode(hou.updateMode.AutoUpdate)

def main():
    hip_file = r"{new_path}"
    locked_username = r"{locked_username}"
    
    try:
        print(f"[DEADLINE] Loading {{hip_file}}...")
        hou.hipFile.load(hip_file, suppress_save_prompt=True, ignore_load_warnings=True)
        
        # Find /stage node
        stage_node = hou.node("/stage")
        if not stage_node:
            print("[DEADLINE] Warning: /stage node not found. Cannot inject username lock script.")
            return
        
        # Check if username lock node already exists
        existing = stage_node.node("deadline_username_lock")
        if existing:
            try:
                existing.destroy()
            except:
                pass
        
        # Create a Python script node that runs early to lock username
        # This node will monkey-patch os.getlogin() to return the locked username
        lock_script = f'''
import os
import hou

# Lock username for AutoPathGen
_locked_username = r"{locked_username}"

# Monkey-patch os.getlogin() to return locked username
_original_getlogin = os.getlogin
def _locked_getlogin():
    return _locked_username

os.getlogin = _locked_getlogin

# Also set as session variable and environment overrides for extra safety
setattr(hou.session, "deadline_locked_username", _locked_username)
try:
    os.environ["USERNAME"] = _locked_username
    os.environ["USER"] = _locked_username
    hou.putenv("USERNAME", _locked_username)
    hou.putenv("USER", _locked_username)
except Exception as _e:
    print(f"[DEADLINE][USERNAME_LOCK] Failed to override USER/USERNAME env: {{_e}}")

print(f"[DEADLINE][USERNAME_LOCK] Locked username to: {{_locked_username}}")
'''
        
        # Create the Python script node at /stage
        py_node = stage_node.createNode("pythonscript", "deadline_username_lock")
        py_node.parm("python").set(lock_script)
        py_node.setDisplayFlag(False)  # Hide it in the UI
        py_node.moveToGoodPosition()
        
        # Make sure this node runs early by setting it to execute first
        # We'll set it as a pre-render script by placing it before any render ROPs
        
        print(f"[DEADLINE] Injected username lock script. Saving {{hip_file}}...")
        hou.hipFile.save(file_name=hip_file)
        print("[DEADLINE] Deadline .hip file created and modified successfully.")
        
    except Exception as e:
        print(f"[DEADLINE] Error: {{e}}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
"""
            
            # Write the hython script to a temp file
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False, encoding='utf-8') as f:
                f.write(hython_script)
                temp_script = f.name
            
            try:
                # Run hython to modify the .hip file -- MATCHING the scene's Houdini version
                # (DIVERGES FROM MONOLITH: version-aware). Modifying+saving a 21.x hip with 20.5
                # hython corrupts/fails it, so resolve the matching install for original_hip_path.
                houdini_path = self.config.get('houdini_path', '')
                hython_exe, _hdir, _vinfo = hython_for_hip(original_hip_path, fallback_dir=(houdini_path or None))
                print(f"[DEADLINE][VERSION] {_vinfo}")

                # Last resort: any installed Houdini
                if not hython_exe:
                    _nd = newest_installed_dir()
                    if _nd:
                        _cand = os.path.join(_nd, 'bin', 'hython.exe')
                        if os.path.exists(_cand):
                            hython_exe = _cand

                if not hython_exe:
                    raise Exception("Could not find hython.exe. Please ensure Houdini is installed.")
                
                result = subprocess.run(
                    [hython_exe, temp_script],
                    capture_output=True,
                    text=True,
                    encoding='utf-8',
                    errors='replace',
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    startupinfo=_hidden_startupinfo()
                )
                
                if result.returncode != 0:
                    raise Exception(f"hython script failed: {result.stderr}")
                
                self.update_log_console(f"[DEADLINE] Created Deadline render copy: {new_filename}")
                return new_path
                
            finally:
                # Clean up temp script
                try:
                    os.unlink(temp_script)
                except:
                    pass
            
        except Exception as e:
            self.update_log_console(f"[WARN] Failed to create Deadline render copy: {e}. Using original file.")
            return original_hip_path
    
    def _calculate_fml_even_end_frame(self, start, end):
        """
        Calculate FML (First, Middle, Last) for even end frame numbers.
        FOX Render Farm logic for even end frames:
        - middle = (start/2) + (end/2) + 1
        - step = (end - start) / 2
        Example: start=1001, end=1048 (even) -> middle=1025, step=23
        """
        # Middle calculation: (start/2) + (end/2) + 1
        middle = math.floor((start / 2) + (end / 2) + 1)
        # Step calculation: (end - start) / 2
        step = math.floor((end - start) / 2)
        return middle, step
    
    def _calculate_fml_odd_end_frame(self, start, end):
        """
        Calculate FML (First, Middle, Last) for odd end frame numbers.
        FOX Render Farm logic for odd end frames:
        - middle = (start + end + 1) / 2
        - step = (end - start + 1) / 2
        Example: start=1001, end=1073 (odd) -> middle=1037, step=36
        """
        # Middle calculation: (start + end + 1) / 2
        middle = math.floor((start + end + 1) / 2)
        # Step calculation: (end - start + 1) / 2
        step = math.floor((end - start + 1) / 2)
        return middle, step
    
    def start_render(self):
        if logger:
            logger.info("Launch Render clicked.")
        # A local render queue is sequential; starting a second one would wipe
        # self._render_queue mid-render and double-render the same outputs.
        if self.is_rendering:
            QMessageBox.information(self, "Render In Progress",
                                    "A render queue is already running.\n"
                                    "Cancel it from the render window or wait for it to finish.")
            return
        # Get checked passes based on visible widget
        checked_rops = []
        if self.is_deadline_mode and hasattr(self, 'passes_table') and self.passes_table.isVisible():
            # Deadline mode: UserRole is (file_key, rop_path) per row; normalize to tuple (Qt may return list)
            for i in range(self.passes_table.rowCount()):
                name_item = self.passes_table.item(i, 1)
                if name_item and name_item.checkState() == Qt.Checked:
                    key = self._normalize_pass_key(name_item.data(Qt.UserRole))
                    if key and isinstance(key, tuple) and len(key) == 2:
                        checked_rops.append(key)
        else:
            # Local mode: get from table
            for row in range(self.passes_table.rowCount()):
                item = self.passes_table.item(row, 0)
                if item and item.checkState() == Qt.Checked:
                    rop_path = item.data(Qt.UserRole)
                    if rop_path: checked_rops.append(rop_path)
        
        if not checked_rops:
            QMessageBox.warning(self, "Missing Info", "Please check at least one pass."); return
        
        # For Local mode, need hip_file_path
        if not self.is_deadline_mode:
            if not self.hip_file_path:
                QMessageBox.warning(self, "Missing Info", "Please drop a .hip file."); return

        # Check render mode (only for Deadline mode UI)
        if self.is_deadline_mode and hasattr(self, 'render_mode_combo'):
            render_mode = self.render_mode_combo.currentText()
            if render_mode == "Submit to Deadline":
                self._submit_to_deadline(checked_rops)
                return

        # Local rendering path (single queue window)
        # v17-stable approach: use analyzed .hip frame range by default; only bake to headless copy when an override differs.
        if not self.is_deadline_mode:
            self._suppress_main_logs = True
        try:
            # Force-save current UI edits into override dicts (mirrors resolution override behavior).
            # This avoids relying on focus/Enter to trigger editingFinished.
            try:
                self.on_resolution_edited()
                self.on_frange_edited()
                self.on_threads_edited()
                self.on_mblur_edited()
            except Exception:
                pass

            render_all_frames_single = self.render_all_frames_single_process_checkbox.isChecked()
            frame_mode = (self.frame_mode_combo.currentText() or "").strip()
            is_custom_mode = "custom" in frame_mode.lower()

            # Collect per-ROP frame overrides that actually differ from the analyzed .hip values.
            # We bake ONLY those into the copied hip to keep renders stable.
            overrides_to_bake = {}

            render_jobs = []

            # IMPORTANT: In Custom Frame Range mode, apply UI values to ALL checked passes at launch.
            # Many users only "check" passes and don't click-select them, so editingFinished won't
            # update per-pass overrides otherwise.
            custom_start = None
            custom_end = None
            custom_step = None
            if is_custom_mode:
                ui_start = self.f_start_edit.text().strip()
                ui_end = self.f_end_edit.text().strip()
                ui_step = self.f_step_edit.text().strip()
                if not ui_start or not ui_end:
                    # If user only entered Start (common for single-frame render), default End = Start
                    if ui_start and not ui_end:
                        ui_end = ui_start
                    else:
                        QMessageBox.warning(self, "Invalid Custom Frame Range", "Please enter Start and End frames.")
                        return
                try:
                    _cs = int(ui_start)
                    _ce = int(ui_end)
                    _cst = int(ui_step) if ui_step else 1
                    if _cs <= 0 or _ce <= 0 or _cst <= 0 or _cs > _ce:
                        raise ValueError("Invalid range")
                except Exception:
                    QMessageBox.warning(
                        self,
                        "Invalid Custom Frame Range",
                        f"Invalid Custom Frame Range:\nStart: {ui_start}\nEnd: {ui_end}\nStep: {ui_step or '1'}",
                    )
                    return
                custom_start, custom_end, custom_step = _cs, _ce, _cst
                # If user did not edit End explicitly, force End = Start for single-frame use case
                if not self._custom_end_edited:
                    custom_end = custom_start
                    ui_end = str(custom_end)
                self.update_log_console(f"[CUSTOM_RANGE] Using UI range: {custom_start}-{custom_end}x{custom_step}")
                for rp in checked_rops:
                    self.frange_overrides[rp] = {
                        "start": ui_start,
                        "mid": "",
                        "end": ui_end,
                        "step": ui_step or "1",
                        "mode": "Custom Frame Range",
                    }

            # Create the headless copy only after validation passed â€” an early
            # return above must not leave an orphan copy on disk.
            render_hip_path = self._create_headless_render_copy(self.hip_file_path)

            for rop_path in checked_rops:
                try:
                    base_info = self.rop_info.get(rop_path)
                    if not base_info:
                        self.update_log_console(f"[WARN] No base_info for {rop_path}, skipping")
                        continue

                    base_fr = base_info.get("frame_range", {}) or {}
                    base_start = int(base_fr.get("start", 1))
                    base_end = int(base_fr.get("end", 1))
                    base_step = int(base_fr.get("step", 1))

                    res_override = self.resolution_overrides.get(rop_path, base_info.get("resolution", {}))
                    fr_override = self.frange_overrides.get(rop_path, base_fr)
                    threads_override = self.threads_overrides.get(rop_path, "0")
                    mblur_override = self.mblur_overrides.get(rop_path, "Default")

                    # Parse override (strings in dict) -> int, with fallback to base
                    try:
                        start = int(str(fr_override.get("start", base_start)).strip() or base_start)
                    except Exception:
                        start = base_start
                    try:
                        end = int(str(fr_override.get("end", base_end)).strip() or base_end)
                    except Exception:
                        end = base_end
                    try:
                        step = int(float(str(fr_override.get("step", base_step)).strip() or base_step))
                    except Exception:
                        step = base_step

                    # Validate
                    if start <= 0 or end <= 0 or step <= 0 or start > end:
                        QMessageBox.warning(
                            self,
                            "Invalid Frame Range",
                            f"Invalid frame range for {os.path.basename(rop_path)}:\n"
                            f"Start: {start}\nEnd: {end}\nStep: {step}",
                        )
                        continue

                    # Resolve effective mode
                    if is_custom_mode:
                        effective_mode = "Custom Frame Range"
                    else:
                        effective_mode = str(fr_override.get("mode", frame_mode)) or "FFR"
                        if effective_mode not in ("FFR", "FML", "Custom Frame Range"):
                            effective_mode = "FFR"

                    # FFR is locked to the analyzed .hip values ALWAYS (no overrides, no baking).
                    if effective_mode == "FFR":
                        start, end, step = base_start, base_end, base_step
                    elif effective_mode == "Custom Frame Range" and custom_start is not None:
                        # Force UI-specified custom range for ALL checked passes.
                        # If user only changed Start (common single-frame use), End is often left at base_end.
                        # Detect that and clamp End to Start.
                        start, end, step = custom_start, custom_end, custom_step
                        try:
                            if (start != base_start) and (end == base_end):
                                end = start
                                self.update_log_console(f"[CUSTOM_RANGE] End matched base range; clamping end to start ({start})")
                        except Exception:
                            pass

                    # Frame-range delivery by mode:
                    #   FFR / FML                      -> passed via the render job payload (f_start/f_end/f_step).
                    #   Custom Frame Range (per-pass)  -> ALSO passed via the job payload, NOT baked. DIVERGES
                    #        INTENTIONALLY from the legacy hidden-combo bake flow (the `is_custom_mode` branch
                    #        below): the per-pass right-click range is handed to the render like FFR already is,
                    #        with no .hip baking. If a per-shot prerender hook is ever found to need the frame
                    #        range readable from the .hip itself, this per-pass path would need to bake too.
                    #   Custom Frame Range (legacy GLOBAL combo, is_custom_mode) -> baked into the headless copy.
                    if is_custom_mode and effective_mode == "Custom Frame Range" and (start != base_start or end != base_end or step != base_step):
                        overrides_to_bake[rop_path] = {"start": start, "end": end, "step": step}
                        self.update_log_console(
                            f"[FRAME_RANGE][OVERRIDE] {os.path.basename(rop_path)}: {base_start}-{base_end}x{base_step} -> {start}-{end}x{step}"
                        )
                    elif effective_mode == "Custom Frame Range":
                        self.update_log_console(
                            f"[FRAME_RANGE][CUSTOM] {os.path.basename(rop_path)}: per-pass custom range {start}-{end}x{step} (passed to render, not baked)"
                        )
                    else:
                        self.update_log_console(
                            f"[FRAME_RANGE][HIP] {os.path.basename(rop_path)}: using .hip range {base_start}-{base_end}x{base_step}"
                        )

                    original_output = base_info.get("output", "")
                    output_corrected = base_info.get("output_corrected", "")
                    source_output = output_corrected if output_corrected else original_output

                    locked_version = None
                    output_pattern = source_output or original_output
                    if output_pattern:
                        normalized = str(output_pattern).replace("\\", "/")
                        version_match = re.search(r"[\\/](v\d+)[\\/]", normalized)
                        if version_match:
                            locked_version = version_match.group(1)

                    jobs_to_create = []
                    if effective_mode == "FML":
                        if end % 2 == 0:
                            middle, fml_step = self._calculate_fml_even_end_frame(start, end)
                        else:
                            middle, fml_step = self._calculate_fml_odd_end_frame(start, end)
                        jobs_to_create.append(
                            {"f_start": str(start), "f_end": str(end), "f_step": str(fml_step), "desc": f"FML (frames {start}, {middle}, {end})"}
                        )
                    else:
                        jobs_to_create.append({"f_start": str(start), "f_end": str(end), "f_step": str(step), "desc": "Full Range"})

                    for j_data in jobs_to_create:
                        # Hard-lock Custom Frame Range into the job payload (authoritative for render)
                        if is_custom_mode and custom_start is not None:
                            j_data["f_start"] = str(custom_start)
                            j_data["f_end"] = str(custom_end)
                            j_data["f_step"] = str(custom_step)
                        render_jobs.append(
                            {
                                "output": output_pattern,
                                "rop_path": rop_path,
                                "type": base_info.get("type"),
                                "res_x": str(res_override.get("x", "")),
                                "res_y": str(res_override.get("y", "")),
                                "f_start": j_data["f_start"],
                                "f_end": j_data["f_end"],
                                "f_step": j_data["f_step"],
                                "f_mode": effective_mode,
                                "already_split": False,
                                "desc": j_data["desc"],
                                "threads": threads_override,
                                "motion_blur": mblur_override,
                                "samples": self.scene_samples or "n/a",
                                "locked_version": locked_version,
                                "render_all_frames_single": render_all_frames_single,
                                # Per-pass Denoise toggle -> worker env (see workers.py).
                                # True/ON renders the ZRS /out denoise chain; False/OFF /stage.
                                "denoise": self._denoise_on(rop_path),
                            }
                        )
                except Exception as e:
                    import traceback
                    self.update_log_console(f"[ERROR] Error creating job for {os.path.basename(rop_path)}: {e}")
                    self.update_log_console(f"[ERROR] Traceback:\n{traceback.format_exc()}")
                    QMessageBox.critical(self, "Job Creation Error", f"Error creating job for {os.path.basename(rop_path)}:\n\n{e}")
                    continue

            # Bake overrides into the copied hip (ONLY if overrides differ).
            if overrides_to_bake:
                self.update_log_console("[SYS] Applying Custom Frame Range into headless .hip...")
                self.launch_button.setEnabled(False)
                self.launch_button.setText("Preparing...")

                # IMPORTANT: Keep thread/worker as attributes so they aren't garbage-collected.
                # If they are collected while running, Qt aborts the process:
                # "QThread: Destroyed while thread is still running"
                try:
                    if getattr(self, "_bake_thread", None):
                        try:
                            self._bake_thread.quit()
                            self._bake_thread.wait(500)
                        except Exception:
                            pass
                except Exception:
                    pass

                self._bake_thread = QThread()
                self._bake_worker = HipBakeWorker(self, render_hip_path, overrides_to_bake)
                self._bake_worker.moveToThread(self._bake_thread)

                # Store pending data for the UI-thread completion handler
                self._pending_bake_render_hip_path = render_hip_path
                self._pending_bake_render_jobs = render_jobs
                self._pending_bake_checked_rops = checked_rops

                # IMPORTANT: Connect to a QObject method so Qt guarantees UI-thread execution.
                self._bake_worker.finished.connect(self._on_bake_finished, Qt.QueuedConnection)
                self._bake_thread.started.connect(self._bake_worker.run)
                self._bake_thread.start()
                return

            if not render_jobs:
                QMessageBox.warning(self, "No Valid Jobs", "Could not create valid render jobs.")
                return

            # Extract all selected pass names (unique, in order)
            all_pass_names = []
            seen_passes = set()
            for rop_path in checked_rops:
                pass_name = os.path.basename(rop_path) or "UnknownPass"
                if pass_name not in seen_passes:
                    all_pass_names.append(pass_name)
                    seen_passes.add(pass_name)

            # Create ONE window for all passes
            window_title = f"Render Queue - {len(all_pass_names)} pass{'es' if len(all_pass_names) != 1 else ''}"
            # A previous queue window (done/cancelled/closed) must not be reused â€”
            # its _is_stopping / pass states / disabled Cancel would stall the new queue.
            if self._current_render_window:
                try:
                    self._current_render_window.close()
                    self._current_render_window.deleteLater()
                except Exception:
                    pass
                self._current_render_window = None
            if not self._current_render_window:
                self._current_render_window = RenderJobWindow("Queue", all_passes=all_pass_names, parent=self)
                try:
                    self._current_render_window.setStyleSheet(self.styleSheet())
                except Exception:
                    pass
                self._current_render_window.setWindowTitle(window_title)
                self._current_render_window.show()
                self._current_render_window.raise_()
                self._current_render_window.activateWindow()
            
            # Queue all jobs for sequential rendering
            self._mark_local_passes_queued(render_jobs)
            self._render_queue = []
            for job in render_jobs:
                pass_name = os.path.basename(job.get("rop_path", "")) or "UnknownPass"
                self._render_queue.append({
                    'job': job,
                    'pass_name': pass_name,
                })
            
            # Start rendering the first job in the queue
            self._start_next_queued_job(render_hip_path)

            # Queue is live from here until it drains (or is cancelled/errors out).
            self.is_rendering = True
            self._reset_launch_button()
        except Exception as e:
            # CRITICAL: Catch any unhandled exceptions to prevent crashes
            error_msg = f"Critical error during render setup: {str(e)}"
            self.update_log_console(f"[CRITICAL ERROR] {error_msg}")
            import traceback
            full_traceback = traceback.format_exc()
            self.update_log_console(f"[CRITICAL ERROR] Full traceback:\n{full_traceback}")
            
            # Show error dialog
            try:
                QMessageBox.critical(self, "Render Setup Failed", 
                                    f"{error_msg}\n\n"
                                    "The render could not be started. Please check:\n"
                                    "- Frame range values are valid\n"
                                    "- All required fields are filled\n"
                                    "- Check the log console for details")
            except Exception as dialog_error:
                # Even dialog failed - log to console
                print(f"[CRITICAL] Failed to show error dialog: {dialog_error}")
                print(f"[CRITICAL] Original error: {error_msg}")
                print(f"[CRITICAL] Traceback:\n{full_traceback}")
            
            # Reset state
            self.is_rendering = False
            self._reset_launch_button()
        except Exception as e:
            import traceback
            self.update_log_console(f"[CRITICAL ERROR] Render setup failed: {e}")
            self.update_log_console(f"[CRITICAL ERROR] Traceback:\n{traceback.format_exc()}")
            QMessageBox.critical(self, "Render Setup Failed", f"Render setup failed:\n\n{e}\n\nCheck log console for details.")
        finally:
            self._suppress_main_logs = False

    @Slot(bool, str)
    def _on_bake_finished(self, success: bool, msg: str):
        """Handle Custom Frame Range bake completion on the UI thread."""
        try:
            if not success:
                self.update_log_console(f"[ERROR] Failed to bake frame overrides:\n{msg}")
                QMessageBox.critical(
                    self,
                    "Frame Range Override Failed",
                    f"Failed to apply Custom Frame Range into the headless .hip file.\n\n{msg}\n\n"
                    "Render was not started. Please check the log console.",
                )
                return

            self.update_log_console("[SYS] Custom Frame Range applied. Starting render...")
            render_hip_path = getattr(self, "_pending_bake_render_hip_path", None)
            render_jobs = getattr(self, "_pending_bake_render_jobs", None)
            checked_rops = getattr(self, "_pending_bake_checked_rops", None)
            if render_hip_path and render_jobs and checked_rops:
                self._start_render_queue_after_bake(render_hip_path, render_jobs, checked_rops)
        finally:
            # Cleanup thread/worker
            try:
                if getattr(self, "_bake_thread", None):
                    self._bake_thread.quit()
                    self._bake_thread.wait(2000)
            except Exception:
                pass
            try:
                self._bake_worker = None
                self._bake_thread = None
            except Exception:
                pass
            # Only restore the button when no queue started (bake failed / nothing to run);
            # after a successful bake the queue is live and owns the button state.
            if not self.is_rendering:
                self.launch_button.setEnabled(True)
                self.launch_button.setText("Launch Render")

    # ---- Local-mode STATUS column: live render state ------------------------
    #
    # The Local passes table's STATUS column (col 4) used to mirror the checkbox
    # and nothing else -- Enabled / Disabled -- so while a render was actually
    # running it said nothing, and every bit of progress lived in the separate
    # RenderJobWindow. These helpers route the render queue's OWN lifecycle into
    # that column: Waiting -> Rendering -> Done / Failed.
    #
    # DELIBERATELY NOT A NEW SIGNAL PATH. `RenderWorker.progress` already emits
    # per-frame "[PROG] pass|frame|pct|metrics", and it is already connected to
    # RenderJobWindow.handle_worker_message. Nothing here touches that wire, the
    # worker, or the render itself -- these are called from the queue handlers
    # that already exist, so a render cannot fail because of this feature.
    #
    # DEADLINE MODE HAS NO STATUS COLUMN (its table is 8 farm columns, and col 4
    # there is RESOLUTION -- a cell WIDGET, so item() is None), so every one of
    # these no-ops when it is not Local. That guard is the load-bearing part.
    #
    # The column index is the module-level `LOCAL_STATUS_COL` -- see its comment
    # for why it CANNOT live here as a class attribute.

    def _set_local_pass_status(self, pass_name, state):
        """Write a live render state into the Local STATUS column. Never raises.

        Wrapped end-to-end because every caller is a render-queue handler: a
        cosmetic column must never be able to take a render down with it.
        """
        if getattr(self, "is_deadline_mode", False):
            return
        try:
            if state:
                self._local_render_state[pass_name] = state
            else:
                self._local_render_state.pop(pass_name, None)
            table = getattr(self, "passes_table", None)
            if table is None or table.columnCount() <= LOCAL_STATUS_COL:
                return
            for row in range(table.rowCount()):
                name_item = table.item(row, 0)
                if name_item is None:
                    continue
                # Col 0 carries the FULL rop path in UserRole; the queue keys its
                # jobs by the basename (see `_pass_states` on the render window),
                # so compare on the basename to match what the queue hands us.
                rop = name_item.data(Qt.UserRole)
                if not rop or os.path.basename(rop) != pass_name:
                    continue
                cell = table.item(row, LOCAL_STATUS_COL)
                if cell is None:
                    continue
                if state:
                    text = state
                else:
                    text = "Enabled" if name_item.checkState() == Qt.Checked else "Disabled"
                # Signals blocked: this is a display-only write and must not wake
                # `on_item_changed`, which owns check state and would treat this
                # as an artist toggling the pass.
                table.blockSignals(True)
                cell.setText(text)
                table.blockSignals(False)
                break
        except Exception as e:
            # WARNING, NOT DEBUG, AND THAT IS THE POINT. The broad catch is
            # deliberate -- a cosmetic column must never be able to fail a
            # render -- but the first version of this logged at debug, and when
            # the column index turned out to be unreachable (see
            # LOCAL_STATUS_COL) the feature simply did nothing, with a green
            # suite and a clean sweep either side. A swallowed programming error
            # that says nothing anywhere is indistinguishable from working code.
            if logger:
                logger.warning("[STATUS] could not set %s=%s: %s",
                               pass_name, state, e)

    def _local_status_locked(self, row):
        """True if this row currently carries a live render state.

        `on_item_changed` rewrites STATUS to Enabled/Disabled on every checkbox
        move. Without this, an artist ticking ANY pass while a render is running
        would blank "Rendering" off the row that is actually rendering -- the
        column would then be wrong for the rest of the job, and only for people
        who touched a checkbox mid-render, which is close to unfindable.
        """
        if not self._local_render_state:
            return False
        try:
            name_item = self.passes_table.item(row, 0)
            if name_item is None:
                return False
            rop = name_item.data(Qt.UserRole)
            if not rop:
                return False
            return os.path.basename(rop) in self._local_render_state
        except Exception:
            return False

    def _clear_local_render_states(self):
        """Drop every live render state and return STATUS to mirroring the ticks."""
        if getattr(self, "is_deadline_mode", False):
            self._local_render_state = {}
            return
        for pass_name in list(self._local_render_state.keys()):
            self._set_local_pass_status(pass_name, None)
        self._local_render_state = {}

    def _mark_local_passes_queued(self, render_jobs):
        """Stamp every pass in a freshly built queue as Waiting.

        Called from BOTH queue-building sites -- `start_render` and
        `_start_render_queue_after_bake` (the Custom Frame Range path). They are
        two copies of the same six lines, and a feature added to only one of
        them works for every render except the CFR ones, which is the kind of
        gap nobody finds until an artist is mid-shot.
        """
        if getattr(self, "is_deadline_mode", False):
            return
        self._clear_local_render_states()
        for job in render_jobs or []:
            pass_name = os.path.basename(job.get("rop_path", "")) or "UnknownPass"
            self._set_local_pass_status(pass_name, "Waiting")

    def _start_render_queue_after_bake(self, render_hip_path: str, render_jobs: list, checked_rops: list):
        """Start the queue window + sequential render after the Custom Frame Range bake completes."""
        if not render_jobs:
            QMessageBox.warning(self, "No Valid Jobs", "Could not create valid render jobs.")
            return

        # Extract all selected pass names (unique, in order)
        all_pass_names = []
        seen_passes = set()
        for rop_path in checked_rops:
            pass_name = os.path.basename(rop_path) or "UnknownPass"
            if pass_name not in seen_passes:
                all_pass_names.append(pass_name)
                seen_passes.add(pass_name)

        # Create ONE window for all passes
        window_title = f"Render Queue - {len(all_pass_names)} pass{'es' if len(all_pass_names) != 1 else ''}"
        # Same as start_render: never reuse a finished/cancelled/closed queue window.
        if self._current_render_window:
            try:
                self._current_render_window.close()
                self._current_render_window.deleteLater()
            except Exception:
                pass
            self._current_render_window = None
        if not self._current_render_window:
            self._current_render_window = RenderJobWindow("Queue", all_passes=all_pass_names, parent=self)
            try:
                self._current_render_window.setStyleSheet(self.styleSheet())
            except Exception:
                pass
            self._current_render_window.setWindowTitle(window_title)
            self._current_render_window.show()
            self._current_render_window.raise_()
            self._current_render_window.activateWindow()

        # Queue all jobs for sequential rendering
        self._mark_local_passes_queued(render_jobs)
        self._render_queue = []
        for job in render_jobs:
            pass_name = os.path.basename(job.get("rop_path", "")) or "UnknownPass"
            self._render_queue.append({
                'job': job,
                'pass_name': pass_name,
            })

        # Start rendering the first job in the queue
        self._start_next_queued_job(render_hip_path)

        # Queue is live from here until it drains (or is cancelled/errors out).
        self.is_rendering = True
        self._reset_launch_button()

    @Slot(str, str)
    def _on_job_finished_ui(self, pass_name: str, render_hip_path: str):
        """UI-thread handler for a completed job."""
        if not self._current_render_window:
            return
        if not self._current_render_window._is_stopping:
            if self._current_render_window._pass_states.get(pass_name) != "cancelled":
                self._current_render_window.append_log_line("done", f"Pass {pass_name} finished")
                self._current_render_window._update_pass_state(pass_name, "done")
                # Mirrored onto the SAME branch as the render window's own pass
                # state, so the STATUS column and the queue window can never
                # disagree about whether a pass finished. (Same reasoning as
                # `_hip_has_no_pool`: one condition, two readers.)
                self._set_local_pass_status(pass_name, "Done")
                if self._current_render_window._current_rendering_pass == pass_name:
                    from html import escape
                    self._current_render_window.current_pass_label.setText(
                        f"Completed: <span style='color: #2E9F28; font-weight: bold;'>{escape(pass_name)}</span>"
                    )
        else:
            if self._current_render_window._pass_states.get(pass_name) != "cancelled":
                self._current_render_window._update_pass_state(pass_name, "cancelled")
                self._set_local_pass_status(pass_name, "Cancelled")

        self._current_render_window.on_render_finished()
        self._retire_current_render()
        if not self._current_render_window._is_stopping:
            self._start_next_queued_job(render_hip_path)
        else:
            # User cancelled / closed the queue window: drop the remaining jobs and
            # return the Launch button to ready â€” otherwise it stays disabled forever.
            self._render_queue = []
            self.is_rendering = False
            self._reset_launch_button()

    @Slot(str, str, str)
    def _on_job_error_ui(self, pass_name: str, render_hip_path: str, error_msg: str):
        """UI-thread handler for a job error."""
        if not self._current_render_window:
            return
        if not error_msg or not str(error_msg).strip():
            error_msg = "Unknown error occurred during render"
        try:
            error_text = f"Render failed for pass: {pass_name}\n\n{str(error_msg)}\n\n"
            error_text += "Please check:\n"
            error_text += "- Frame range values are valid\n"
            error_text += "- .hip file exists and is valid\n"
            error_text += "- ROP path is correct\n"
            error_text += "- Houdini installation is correct"
            QMessageBox.critical(self._current_render_window, "Render Error", error_text)
        except Exception as e:
            print(f"[ERROR] Failed to show error dialog: {e}")
            print(f"[ERROR] Original error: {error_msg}")

        self._current_render_window._update_pass_state(pass_name, "cancelled")
        # The row the artist is looking at should say FAILED, not "cancelled":
        # the render window marks an errored pass "cancelled" internally (it
        # shares one terminal state for both), but in the passes table a pass
        # that ERRORED and a pass the artist STOPPED are different news.
        self._set_local_pass_status(pass_name, "Failed")
        if self._current_render_window._current_rendering_pass == pass_name:
            from html import escape
            self._current_render_window.current_pass_label.setText(
                f"Error: <span style='color: #ff6b6b; font-weight: bold;'>{escape(pass_name)}</span>"
            )
        for frame_str, row_idx in self._current_render_window._frame_rows.items():
            status_item = self._current_render_window.frames_table.item(row_idx, 2)
            if status_item:
                current_status = status_item.text()
                if current_status == "Rendering" or current_status == "":
                    status_item.setText("Failed")
                    status_item.setForeground(QColor("#ff6b6b"))
        self._current_render_window.cancel_btn.setText("Failed")
        self._current_render_window.cancel_btn.setStyleSheet("background-color: #ff6b6b; color: white;")
        self._current_render_window.cancel_btn.setEnabled(False)
        self._current_render_window.append_log_line("error", f"Pass {pass_name} failed: {error_msg}")
        self._retire_current_render()
        self._start_next_queued_job(render_hip_path)
    
    def _start_next_queued_job(self, render_hip_path):
        """Start the next job in the render queue."""
        if not self._render_queue:
            # Queue drained â€” return the Launch button to ready state.
            self.is_rendering = False
            self._reset_launch_button()
            # All jobs finished - check if all passes are done
            if self._current_render_window:
                self._current_render_window.append_log_line("done", "All passes completed")
                
                # Update current pass indicator
                self._current_render_window.current_pass_label.setText("<span style='color: #2E9F28; font-weight: bold;'>All passes completed!</span>")
                
                # Check if all passes are done or cancelled and update button
                all_finished = True
                has_cancelled = False
                for pass_name, state in self._current_render_window._pass_states.items():
                    if state not in ("done", "cancelled"):
                        all_finished = False
                        break
                    if state == "cancelled":
                        has_cancelled = True
                
                if all_finished:
                    self._current_render_window.cancel_btn.setEnabled(False)
                    if has_cancelled:
                        self._current_render_window.cancel_btn.setText("Terminated")
                        self._current_render_window.cancel_btn.setStyleSheet(
                            f"QPushButton {{ background-color: rgba(255,69,58,0.12); color: {DESIGN_TOKENS['accent_error']};"
                            f" border: 1px solid rgba(255,69,58,0.3); border-radius: {DESIGN_TOKENS['radius_sm']}; padding: 6px 16px; font-weight: 600; }}"
                        )
                    else:
                        self._current_render_window.cancel_btn.setText("Done")
                        self._current_render_window.cancel_btn.setStyleSheet(
                            f"QPushButton {{ background-color: rgba(48,209,88,0.12); color: {DESIGN_TOKENS['accent_success']};"
                            f" border: 1px solid rgba(48,209,88,0.3); border-radius: {DESIGN_TOKENS['radius_sm']}; padding: 6px 16px; font-weight: 600; }}"
                        )
            return
        
        if self._current_render_worker and self._current_render_thread and self._current_render_thread.isRunning():
            # Still rendering, don't start next job yet
            return
        
        # Get next job from queue
        queue_item = self._render_queue.pop(0)
        job = queue_item['job']
        pass_name = queue_item['pass_name']
        # This pass is now the live one (Local STATUS column; no-op in Deadline).
        self._set_local_pass_status(pass_name, "Rendering")

        if not self._current_render_window:
            return
        
        # Clear table and prepare for new pass
        self._current_render_window.clear_table_for_new_pass(pass_name)
        
        # CRITICAL: Pre-populate table with expected frames based on frame range
        # This ensures the table shows frames even if the render fails immediately
        f_start = int(job.get('f_start', 1))
        f_end = int(job.get('f_end', 1))
        f_step = int(job.get('f_step', 1))
        
        # Generate list of frames to render
        expected_frames = []
        current_frame = f_start
        while current_frame <= f_end:
            expected_frames.append(str(int(current_frame)))
            current_frame += f_step
        
        # Pre-populate table with expected frames
        for frame_str in expected_frames:
            self._current_render_window.insert_frame_header(frame_str)
            # Set initial status to "Waiting" (gray) - will update to "Rendering" when actual render starts
            if frame_str in self._current_render_window._frame_rows:
                row_idx = self._current_render_window._frame_rows[frame_str]
                status_item = self._current_render_window.frames_table.item(row_idx, 2)
                if status_item:
                    status_item.setText("Waiting")
                    status_item.setForeground(QColor("#888888"))
        
        self._current_render_window.append_log_line("run", f"Starting pass: {pass_name} (frames {f_start}-{f_end}, step {f_step})")
        self._current_render_window.append_log_line("info", f"Pre-populated {len(expected_frames)} frame rows in table")
        
        # Update pass state to "rendering" (orange)
        self._current_render_window._update_pass_state(pass_name, "rendering")
        
        # Create worker and thread for this job
        settings = {
            **self.config,
            "hip_file": render_hip_path,
            "jobs": [job],
            "samples": self.scene_samples or "n/a",
            "optimize_system": False,
        }
        
        t = QThread()
        worker = RenderWorker(settings)
        worker.moveToThread(t)
        
        self._current_render_window.bind_worker(worker, t)
        # IMPORTANT: Ensure UI updates happen on the main thread.
        # Some of our slots are plain Python callables; without an explicit QueuedConnection,
        # PySide can invoke them in the worker thread, causing "Cannot set parent, new parent is in a different thread"
        # and hard crashes.
        worker.progress.connect(self._current_render_window.handle_worker_message, Qt.QueuedConnection)
        worker.process_started.connect(self._current_render_window.on_process_started, Qt.QueuedConnection)

        # Route worker signals through a UI-thread dispatcher to avoid cross-thread UI updates.
        import functools
        worker.finished.connect(functools.partial(self._ui_dispatcher.job_finished.emit, pass_name, render_hip_path))
        worker.error.connect(functools.partial(self._ui_dispatcher.job_error.emit, pass_name, render_hip_path))
        
        self._current_render_worker = worker
        self._current_render_thread = t

        # Safe teardown: delete the C++ thread + worker only AFTER the thread's
        # event loop has actually exited (QueuedConnection, so each runs from the
        # thread's own `finished` signal). `_retire_current_render()` keeps a
        # strong Python ref alive until then. Together these prevent the
        # "QThread: Destroyed while thread is still running" abort that
        # accumulated across renders and crashed the tool by the 3rd launch.
        t.finished.connect(worker.deleteLater, Qt.QueuedConnection)
        t.finished.connect(t.deleteLater, Qt.QueuedConnection)
        t.started.connect(worker.run)
        t.start()

    def _retire_current_render(self):
        """Tear down the just-finished render worker/thread SAFELY.

        The old code did `self._current_render_thread.quit()` immediately
        followed by `self._current_render_thread = None`, dropping the ONLY
        Python reference to a QThread whose event loop had not necessarily
        returned yet. Python then GC'd the wrapper, the C++ QThread destructor
        ran while the thread was still alive, and Qt aborted the process
        ("QThread: Destroyed while thread is still running"). It accumulated
        across renders and reliably crashed by the 3rd launch (Harshal
        2026-09-10).

        The safe pattern (mirrors `_retire_analysis`): clear `_current_*` so the
        next job can start, but PARK a strong ref to (thread, worker) in
        `_retired_renders` and drop it only when the thread's `finished` actually
        fires. `deleteLater` (wired at creation) then frees the C++ objects from
        the right thread, after it has stopped. Never null a running thread's
        last reference.
        """
        t = self._current_render_thread
        w = self._current_render_worker
        self._current_render_thread = None
        self._current_render_worker = None
        if t is None:
            return
        self._retired_renders.append((t, w))

        def _drop(_t=t):
            self._retired_renders = [
                (tt, ww) for (tt, ww) in self._retired_renders if tt is not _t]

        if t.isRunning():
            # Drop the park entry once the thread has really stopped; deleteLater
            # (wired at creation) frees the C++ objects safely afterwards.
            t.finished.connect(_drop, Qt.QueuedConnection)
            t.quit()
        else:
            t.quit()
            _drop()

    def _submit_to_deadline(self, checked_rops):
        """Submit render jobs to Deadline with dependency support."""
        if not deadline_available(self.config):
            QMessageBox.critical(self, "Deadline Not Available",
                               "Deadline is not installed or not found.\n"
                               "Please ensure Deadline is properly installed.")
            return
        # Before reading config, push any inline Deadline edits back into config
        if getattr(self, "is_deadline_mode", False):
            try:
                self._sync_deadline_summary_to_config()
            except Exception:
                pass
        
        deadline_config = self.config.get('deadline', {})
        if not deadline_config:
            QMessageBox.warning(self, "Deadline Not Configured", 
                              "Please configure Deadline settings first.")
            self.open_deadline_config_dialog()
            deadline_config = self.config.get('deadline', {})
            if not deadline_config:
                return
        
        # MANAGED FARM MODE (feat/farm-managed-mode): opt-in alternate submit path.
        # Only deadline.farm_mode == "managed" takes it; anything else -- including
        # any failure to read the switch -- runs the legacy line, unchanged.
        _farm_mode = "legacy"
        try:
            from func.farm_managed.mode import farm_mode
            _farm_mode = farm_mode(deadline_config)
        except Exception:
            _farm_mode = "legacy"

        try:
            if _farm_mode == "managed":
                from func.farm_managed.submitter import ManagedDeadlineSubmitter
                submitter = ManagedDeadlineSubmitter(deadline_config, self.config,
                                                     pass_info=self.rop_info)
                self.update_log_console("[SYS] Farm mode: managed (Deadline limit groups on)")
            else:
                submitter = make_submitter(deadline_config, self.config)
        except Exception as e:
            QMessageBox.critical(self, "Deadline Connection Failed", f"Failed to connect to Deadline:\n{e}")
            return

        # Min-1 pool guard: every hip going to Deadline must have at least one pool
        # activated -- its per-hip selection, else the global pool checkboxes. Block
        # launch (before any render-copy side effects) naming any hip that has none.
        # THE CONDITION LIVES IN `_hip_has_no_pool`, so this guard and the NO
        # POOL tag on the band are the same test asked twice, never two tests
        # that might disagree.
        _no_pool_hips, _seen_hips = [], set()
        for _k in checked_rops:
            _k = self._normalize_pass_key(_k)
            if not _k or not isinstance(_k, tuple) or len(_k) != 2:
                continue
            _bi = self.rop_info.get(_k)
            if not _bi:
                continue
            _src = _bi.get("source_file") or self._find_queue_path(_k[0]) or self.hip_file_path
            if not _src:
                continue
            _hd = os.path.basename(_src)
            if _hd in _seen_hips:
                continue
            _seen_hips.add(_hd)
            if self._hip_has_no_pool(_hd):
                _no_pool_hips.append(_hd)
        if _no_pool_hips:
            # 3.0 themed warning (was a plain native QMessageBox). Same block
            # behaviour -- a launch with any pool-less hip is refused here.
            from ui.shared.dialogs import ThemedWarningDialog
            ThemedWarningDialog.warn(self, "No Pool Selected",
                "At least 1 Deadline pool must be selected before launching.\n\n"
                "These hip files have no pool assigned:\n  "
                + "\n  ".join(_no_pool_hips)
                + "\n\nOpen the Pools dropdown on each hip header row and select 1 or 2 pools.")
            return

        # Get submitting user's username from OS login data
        # CRITICAL: This detects the actual OS user who launched the render tool and submitted to Deadline.
        # This username will be locked for the entire job, ensuring all frames render under the submitting
        # user's folder, regardless of which worker machine renders each frame.
        try:
            submitting_username = os.getlogin().replace('.', '_')
            self.update_log_console(f"[DEADLINE] Detected submitting user from os.getlogin(): {submitting_username}")
        except:
            try:
                submitting_username = os.environ.get('USERNAME', 'User').replace('.', '_')
                self.update_log_console(f"[DEADLINE] Detected submitting user from USERNAME env var: {submitting_username}")
            except:
                submitting_username = 'User'
                self.update_log_console(f"[DEADLINE] WARNING: Could not detect submitting user, using fallback: {submitting_username}")
        
        # Shot-by-shot: create one Deadline render copy per unique source .hip file
        # Each pass may come from a different .hip when multiple files were analyzed
        self.update_log_console(f"[DEADLINE] Creating Deadline render copy/copies (locked to user: {submitting_username})...")
        self.update_log_console(f"[DEADLINE] All frames will render under: .../houdini/{submitting_username}/renders/...")
        render_hip_paths = {}  # normalized source hip path -> path to Deadline copy
        
        # Write driver script for Deadline (same as local rendering uses)
        driver_script_path = os.path.join(tempfile.gettempdir(), "batch_render_driver.py")
        
        render_all_frames_single = self.render_all_frames_single_process_checkbox.isChecked()
        frame_mode = self.frame_mode_combo.currentText()
        
        # One timestamp for this submission (used per-shot batch names below)
        import datetime
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        
        self.deadline_job_ids = []
        submitted_jobs = []
        previous_job_ids = []  # For dependency chain
        # PARALLEL SUBMIT (Harshal 2026-09-10): the loop below PREPARES each
        # pass's job_data serially (version-lock + render-copy have disk side
        # effects and log to the UI, so they must stay in order), then the jobs
        # are submitted to Deadline IN PARALLEL after the loop. Measured: each
        # deadlinecommand.exe spawn is ~0.5s, so submitting serially made a
        # 10-pass launch freeze the UI for ~5s. Overlapping the spawns drops that
        # to ~1s. Each submit_job call is byte-identical to the old serial one.
        pending_jobs = []
        
        self.update_log_console("[DEADLINE] Preparing jobs for submission...", True)
        self.update_log_console(f"[DEADLINE] Jobs will be grouped by hip file (batch per shot)", True)
        self.update_log_console("[DEADLINE] If many frames fail on one machine, check Limit Groups and Z: drive mapping (no wrong project path).", True)
        
        # Batch name is set PER JOB from that job's source_hip so Deadline shows separate hierarchy per shot
        self.deadline_batch_name = None  # Set to first batch name after first submit
        
        # checked_rops are (file_key, rop_path) keys; normalize in case Qt returned list from UserRole
        for rop_idx, key in enumerate(checked_rops):
            key = self._normalize_pass_key(key)
            if not key or not isinstance(key, tuple) or len(key) != 2:
                continue
            base_info = self.rop_info.get(key)
            if not base_info:
                continue
            file_key, rop_path = key[0], key[1]
            source_hip = base_info.get("source_file") or self._find_queue_path(file_key) or self.hip_file_path
            if not source_hip:
                self.update_log_console(f"[DEADLINE] Skipping pass (no source .hip): {rop_path}", True)
                continue
            key_hip = self._normalize_path(source_hip)
            if key_hip not in render_hip_paths:
                self.update_log_console(f"[DEADLINE] Creating render copy for shot: {os.path.basename(source_hip)}", True)
                render_hip_paths[key_hip] = self._create_deadline_render_copy(source_hip, submitting_username)
            render_hip_path = render_hip_paths[key_hip]
            
            rop_name = os.path.basename(rop_path)
            hip_display_name = os.path.basename(source_hip)
            hip_s = self.hip_settings.get(hip_display_name, {})

            # Frame range: ALWAYS per-pass from frange_overrides (right-click FFR/FML sets this)
            # Falls back to base_info from hip analysis if not set
            frange_override = self.frange_overrides.get(key, base_info.get("frame_range", {}))

            # Resolution: hip-level override wins; if not set, use per-pass override or base
            if hip_s:
                rx = int(hip_s.get('res_x') or 0)
                ry = int(hip_s.get('res_y') or 0)
                if rx or ry:
                    res_override = {'x': rx, 'y': ry}
                else:
                    res_override = self.resolution_overrides.get(key, base_info.get("resolution", {}))
                threads_override = str(hip_s.get('threads') or '0')
                mblur_override   = 'Default'
                hip_chunk = int(hip_s.get('chunk_size', self.config.get('chunk_size', 1)))
                hip_pools = hip_s.get('pools', None)
            else:
                res_override     = self.resolution_overrides.get(key, base_info.get("resolution", {}))
                threads_override = self.threads_overrides.get(key, "0")
                mblur_override   = self.mblur_overrides.get(key, "Default")
                hip_chunk = int(self.config.get('chunk_size', 1))
                hip_pools = None

            # Priority: ALWAYS from hip_settings (edited inline in Priority col 5)
            hip_prio = int(self.hip_settings.get(hip_display_name, {}).get(
                'priority', self.config.get('priority', DEFAULT_DEADLINE_PRIORITY)))

            # Determine effective frame mode (per-hip dialog > per-pass override > global combo)
            # Modes: FFR / FML / LOF (List of Frames, discrete) / Custom Frame Range (contiguous).
            mode_override = str(frange_override.get('mode', '') or '').strip()
            if mode_override in ("FFR", "FML", "LOF", "Custom Frame Range"):
                effective_mode = mode_override
            else:
                effective_mode = frame_mode if frame_mode in ("FFR", "FML", "Custom Frame Range") else "FFR"

            # Batch name per shot so Deadline shows separate hierarchy per hip
            hip_basename_no_ext = os.path.splitext(os.path.basename(source_hip))[0]
            if effective_mode == "FML":
                mode_label = "FML"
            elif effective_mode == "LOF":
                mode_label = "LOF"
            elif effective_mode == "Custom Frame Range":
                mode_label = "CFR"
            else:
                mode_label = "FFR"
            batch_name_for_job = f"LGT__{mode_label}__{hip_basename_no_ext}__{timestamp}"
            if self.deadline_batch_name is None:
                self.deadline_batch_name = batch_name_for_job
            self.update_log_console(
                f"[DEADLINE] Pass '{rop_name}' -> shot: {os.path.basename(source_hip)} (batch: {batch_name_for_job}) | effective_mode={effective_mode}",
                True,
            )
            start = int(frange_override.get('start', 1))
            end = int(frange_override.get('end', 1))
            step_val = frange_override.get('step', 1)
            try:
                step = int(float(step_val)) if step_val else 1
            except (ValueError, TypeError):
                step = 1

            # Custom Frame Range override from UI â€” only in local mode (Deadline mode uses
            # frange_overrides[key] set via right-click, and the UI widgets are hidden)
            if effective_mode == "Custom Frame Range" and not hip_s and not self.is_deadline_mode:
                try:
                    ui_start = self.f_start_edit.text().strip()
                    ui_end = self.f_end_edit.text().strip()
                    ui_step = self.f_step_edit.text().strip()
                    if ui_start:
                        start = int(ui_start)
                    if ui_end:
                        end = int(ui_end)
                    if ui_step:
                        step = max(1, int(float(ui_step)))
                except (ValueError, TypeError):
                    pass
            
            # Get output path and lock version (same logic as local rendering)
            # CRITICAL: Lock version at JOB submission time, not per-task, so all tasks use the same version
            original_output = base_info.get("output", "")
            source_output = base_info.get("source_output", original_output)
            locked_version = None
            output_pattern = original_output
            
            if source_output:
                normalized = source_output.replace("\\", "/")
                version_match = re.search(r'[\\/](v\d+)[\\/]', normalized)
                if version_match:
                    locked_version = version_match.group(1)
                    output_pattern = source_output
                    if logger:
                        logger.info(f"[DEADLINE][VERSION] Found version in path: {locked_version} | output={source_output[:100]}")
                    self.update_log_console(f"[DEADLINE][VERSION] Found version in path: {locked_version}")
                else:
                    # No version in path - scan for next version and lock it
                    # This ensures all tasks use the same version
                    output_pattern = source_output
                    # Extract the base path without version
                    base_path_match = re.search(r'^(.*/renders/preview/[^/]+)/', normalized)
                    if base_path_match:
                        base_path = base_path_match.group(1)
                        if logger:
                            logger.info(f"[DEADLINE][VERSION] Scanning for versions in: {base_path}")
                        # Scan for existing versions
                        if os.path.exists(base_path):
                            existing_versions = []
                            for item in os.listdir(base_path):
                                item_path = os.path.join(base_path, item)
                                if os.path.isdir(item_path) and item.startswith('v') and len(item) >= 4:
                                    try:
                                        v_num = int(item[1:])
                                        existing_versions.append(v_num)
                                        if logger:
                                            logger.info(f"[DEADLINE][VERSION] Found existing version folder: {item} (num={v_num})")
                                    except:
                                        pass
                            if existing_versions:
                                max_existing = max(existing_versions)
                                next_version_num = max_existing + 1
                                if logger:
                                    logger.info(f"[DEADLINE][VERSION] Max existing version: v{max_existing:03d} | Next version: v{next_version_num:03d}")
                            else:
                                next_version_num = 1
                                if logger:
                                    logger.info(f"[DEADLINE][VERSION] No existing versions found, starting with v001")
                            locked_version = f"v{next_version_num:03d}"
                            self.update_log_console(f"[DEADLINE][VERSION] Locked version for all tasks: {locked_version} (scanned {len(existing_versions)} existing versions)")
                            if logger:
                                logger.info(f"[DEADLINE][VERSION] âœ“ LOCKED VERSION: {locked_version} | version_num={next_version_num}")
                        else:
                            locked_version = "v001"
                            self.update_log_console(f"[DEADLINE][VERSION] No existing versions found, locking to: {locked_version}")
                            if logger:
                                logger.info(f"[DEADLINE][VERSION] Base path does not exist, defaulting to: {locked_version}")
                    
                    # CRITICAL: ALWAYS inject locked version into output path to ensure consistency
                    # Even if version appears to be in path, force it to match locked_version
                    if locked_version:
                        normalized_pattern = output_pattern.replace("\\", "/")
                        # Pattern: .../preview/{pass_name}/... or .../preview/{pass_name}/v###/...
                        # First, remove any existing version folder
                        normalized_pattern = re.sub(r'[\\/](v\d+)[\\/]', '/', normalized_pattern)
                        # Then insert the locked version
                        version_insert_match = re.search(r'^(.*/renders/preview/[^/]+)(/.*)$', normalized_pattern)
                        if version_insert_match:
                            base_part = version_insert_match.group(1)
                            rest_part = version_insert_match.group(2)
                            output_pattern = f"{base_part}/{locked_version}{rest_part}".replace("/", os.sep)
                            self.update_log_console(f"[DEADLINE][VERSION] âœ“ FORCED locked version into output path: {locked_version}")
                            if logger:
                                logger.info(f"[DEADLINE][VERSION] FORCED output_pattern with version: {output_pattern[:150]}")
                        else:
                            self.update_log_console(f"[DEADLINE][VERSION] âš  WARNING: Could not inject version into path pattern")
                            if logger:
                                logger.warning(f"[DEADLINE][VERSION] Path pattern: {output_pattern[:150]}")
            
            # Create frame range string for Deadline
            # FML mode:                1 job with 3 tasks (comma-separated frames)
            # LOF mode (List of Frames): 1 job with N tasks (comma-separated list from user)
            # Custom Frame Range mode: 1 job, contiguous start-end x step (range format)
            # FFR mode:                1 job with all frames (range format)
            if effective_mode == "FML":
                # Calculate FML frames
                if end % 2 == 0:
                    middle, _fml_step = self._calculate_fml_even_end_frame(start, end)
                else:
                    middle, _fml_step = self._calculate_fml_odd_end_frame(start, end)

                # FML: Comma-separated frames for 1 job with 3 tasks
                frame_range = f"{start},{middle},{end}"
                step_to_use = 1
                self.update_log_console(f"[DEADLINE][FML] ========================================", True)
                self.update_log_console(f"[DEADLINE][FML] FML mode: Submitting 1 job with 3 tasks", True)
                self.update_log_console(f"[DEADLINE][FML] Frame range: {start}-{end}", True)
                self.update_log_console(f"[DEADLINE][FML] Calculated middle frame: {middle}", True)
                self.update_log_console(f"[DEADLINE][FML] FML frames (comma-separated): {frame_range}", True)
                self.update_log_console(f"[DEADLINE][FML] Deadline will create 3 tasks (one per frame)", True)
                self.update_log_console(f"[DEADLINE][FML] ========================================", True)
            elif effective_mode == "LOF":
                # LOF (List of Frames): user-supplied comma-separated frame list ->
                # Deadline creates one task per frame.
                _lof_list = str(frange_override.get('frame_list', '') or '').strip()
                if not _lof_list:
                    # Fallback: treat like FFR if no frame list was saved
                    _lof_list = f"{start}-{end}"
                frame_range = _lof_list
                step_to_use = 1
                self.update_log_console(f"[DEADLINE][LOF] Submitting frame list: {frame_range}", True)
            elif effective_mode == "Custom Frame Range":
                # Custom Frame Range: contiguous start-end x step from the per-pass override.
                # Passed to Deadline as the job/task frame range (range format) -- NOT baked
                # into the .hip (parallel to how FFR passes its range). DIVERGES INTENTIONALLY
                # from the legacy hidden-combo bake flow: if a per-shot prerender hook is ever
                # found to need the frame range readable from the .hip itself, this path (and
                # the local one in start_render) would need to bake instead of pass-through.
                frame_range = f"{start}-{end}x{step}"
                step_to_use = step
                self.update_log_console(f"[DEADLINE][CFR] Custom frame range: {frame_range}", True)
            else:
                # FFR: range format for 1 job with all frames
                frame_range = f"{start}-{end}x{step}"
                step_to_use = step
            
            # Prepare job data - ONE job (FML has 3 tasks, FFR has all frames as tasks)
            # hip_file is the Deadline copy for this pass's source .hip (shot-by-shot)
            # CRITICAL: Unique job name per (hip, pass) so multi-file submissions don't
            # share the same Name= in Deadline; helps scheduler distribute tasks across machines
            job_name_for_submission = f"{hip_basename_no_ext}__{rop_name}"
            job_data = {
                'name': job_name_for_submission,  # Unique per shot+pass for multi-file
                'hip_file': render_hip_path,
                'rop_path': rop_path,
                'output': output_pattern,
                'f_start': start,
                'f_end': end,
                'f_step': step_to_use,
                'res_x': res_override.get('x', 0),
                'res_y': res_override.get('y', 0),
                'motion_blur': mblur_override,
                'render_all_frames_single': render_all_frames_single,
                'frames': frame_range,  # Comma-separated for FML/LOF, range for FFR/Custom Frame Range
                'f_mode': ("FML" if effective_mode == "FML"
                           else "LOF" if effective_mode == "LOF"
                           else "CFR" if effective_mode == "Custom Frame Range"
                           else "FFR"),
                'locked_username': submitting_username,
                'locked_version': locked_version,
                'batch_name': batch_name_for_job,
                # Per-pass priority overrides hip-level priority when set
                'priority':   self.pass_priority_overrides.get(key, hip_prio),
                'chunk_size': hip_chunk,
                'pools':      hip_pools,  # None = use global config pools in submit_job
                # Per-pass Denoise toggle -> worker env. "1" (default/ON) renders
                # the ZRS /out denoise chain; "0" (OFF) renders /stage directly.
                'extra_env':  {"BATCHRENDER_DENOISE": "1" if self._denoise_on(key) else "0"},
            }
            
            # PREPARED. Collect it -- the actual submit_job calls run IN PARALLEL
            # after the loop (see pending_jobs). Keep the FML debug log here where
            # the per-pass context is still in scope.
            if effective_mode == "FML":
                self.update_log_console(f"[DEADLINE][FML] Job data frames: {job_data.get('frames', 'N/A')}", True)
                self.update_log_console(f"[DEADLINE][FML] Job data f_mode: {job_data.get('f_mode', 'N/A')}", True)
                self.update_log_console(f"[DEADLINE][FML] Job data f_start: {job_data.get('f_start', 'N/A')}", True)
                self.update_log_console(f"[DEADLINE][FML] Job data f_end: {job_data.get('f_end', 'N/A')}", True)
            pending_jobs.append({
                'job_data': job_data,
                'batch': batch_name_for_job,
                'rop_name': rop_name,
                'mode_label': mode_label,
                'shot': hip_basename_no_ext,
                'base_info': base_info,
            })

        # --- Submit all prepared jobs IN PARALLEL ------------------------------
        # Each submit_job call is byte-identical to the old serial one (same
        # command, files and job-id parsing); only the ~0.5s deadlinecommand
        # spawns overlap, so a 10-pass launch drops from ~5s to ~1s. The pool
        # threads run pure-Python submit_job (submit_job makes NO Qt calls and
        # was made thread-safe: unique temp files + a lock on the shared
        # driver/wrapper write) and are JOINED here before any widget is touched,
        # so this adds no persistent QThread and cannot race the UI.
        if pending_jobs:
            from concurrent.futures import ThreadPoolExecutor
            _n = len(pending_jobs)
            _results = [None] * _n

            def _submit_one(_idx):
                _pj = pending_jobs[_idx]
                try:
                    _jid = submitter.submit_job(_pj['job_data'], None,
                                                parent_job_id=None,
                                                batch_name=_pj['batch'])
                    return (_idx, _jid, None)
                except Exception:
                    import traceback as _tb
                    return (_idx, None, _tb.format_exc())

            _workers = min(8, max(1, _n))
            with ThreadPoolExecutor(max_workers=_workers) as _ex:
                for _idx, _jid, _err in _ex.map(_submit_one, range(_n)):
                    _results[_idx] = (_jid, _err)

            # Apply results IN ORDER on the main thread: log, collect ids, build
            # the D09 dialog rows, and gather any failures for ONE dialog.
            _failures = []
            for _idx in range(_n):
                _pj = pending_jobs[_idx]
                _jid, _err = _results[_idx]
                if _err is None and _jid:
                    self.deadline_job_ids.append(_jid)
                    previous_job_ids.append(_jid)
                    # Enrich for the D09 "Jobs Submitted" dialog (groups by SHOT,
                    # colour-codes by RENDERER). Guarded so a cosmetic field can
                    # never fail a live submit.
                    try:
                        _rlabel = self._pass_renderer_label(_pj['base_info'])
                    except Exception:
                        _rlabel = ""
                    submitted_jobs.append({'id': _jid, 'name': _pj['job_data']['name'],
                                           'rop': _pj['rop_name'], 'mode': _pj['mode_label'],
                                           'shot': _pj['shot'],
                                           'layer': _pj['rop_name'], 'renderer': _rlabel})
                    self.update_log_console(
                        f"[DEADLINE] Submitted job: {_pj['job_data']['name']} (ID: {_jid})", True)
                else:
                    _failures.append((_pj['rop_name'], _err or "unknown error"))
                    self.update_log_console(
                        f"[DEADLINE] Failed to submit {_pj['rop_name']}:\n{_err}", True)
            if _failures:
                _msg = "\n".join("  - %s: %s" % (_fn, (_fe or '').strip().splitlines()[-1] if _fe else 'unknown')
                                 for _fn, _fe in _failures)
                QMessageBox.warning(self, "Submission Failed",
                                    "These passes failed to submit:\n" + _msg +
                                    "\n\nCheck the console for full details.")

        if not self.deadline_job_ids:
            QMessageBox.warning(self, "No Jobs Submitted", "No jobs were successfully submitted to Deadline.")
            return

        submitted_count = len(self.deadline_job_ids)
        self.update_log_console(f"[DEADLINE] âœ“ Successfully submitted {submitted_count} job(s) to Deadline", True)

        # Themed in-app summary dialog listing each submitted job + its mode tag.
        self._show_deadline_submission_notification(submitted_jobs, self.deadline_batch_name or "Deadline")

        # Populate the Deadline jobs table once (static snapshot of what we submitted).
        # NOTE: in-app polling/monitoring is intentionally NOT started â€” submit-and-forget.
        # Track jobs in Deadline Monitor. This also removes the recurring poll timer that
        # could throw while the tool is minimized.
        self._update_deadline_jobs_table(submitted_jobs)

        # --- Keep the tool alive: auto-reset for the next batch ----------------
        # Clear the analyzed queue/passes so the drop area returns and the user can
        # immediately drop a fresh set of .hip files without restarting the app.
        self.is_rendering = False
        try:
            self.clear_queue()
        except Exception as e:
            if logger:
                logger.exception("Post-submit queue reset failed: %s", e)
        # Restore the main button to its ready/submit state (stays bound to start_render).
        try:
            self._reset_launch_button()
        except Exception:
            pass
        self.update_log_console(
            f"[DEADLINE] Ready for the next batch â€” drop more .hip files to submit again "
            f"({submitted_count} job(s) sent; track them in Deadline Monitor).",
            False,
        )
    
    def _show_deadline_submission_notification(self, submitted_jobs, batch_name=None):
        """Show the themed (frameless, ocean-palette) submission summary dialog --
        lists EACH submitted job with its frame-mode tag (FFR / FML / CFR). Replaces
        the old native Windows toast / MessageBox so the popup matches the tool's
        theme. Presentation only; runs after the jobs are already submitted."""
        try:
            from ui.shared.dialogs import ThemedMessageDialog
            dlg = ThemedMessageDialog(self, "Deadline Jobs Submitted", submitted_jobs, batch_name)
            dlg.exec()
        except Exception as e:
            # Non-fatal: jobs are already submitted; just log if the dialog fails.
            print(f"[DEADLINE] Could not show submission dialog: {e}")
    
    def _start_deadline_monitoring(self, deadline_config):
        """Start monitoring Deadline jobs."""
        if not self.deadline_job_ids:
            return
        
        self.deadline_monitor = DeadlineMonitor(deadline_config, self.deadline_job_ids, self.config)
        self.deadline_monitor.status_update.connect(self.on_deadline_status_update)
        self.deadline_monitor.start_monitoring(2000)  # Poll every 2 seconds
    
    def stop_deadline_monitoring(self):
        """Stop monitoring Deadline jobs."""
        if hasattr(self, 'deadline_monitor'):
            self.deadline_monitor.stop_monitoring()
        self.is_rendering = False
        self._reset_launch_button()
        self.update_log_console("[DEADLINE] Stopped monitoring Deadline jobs", True)
    
    def on_deadline_status_update(self, status):
        """Handle Deadline job status updates."""
        # Update jobs table
        for row in range(self.deadline_jobs_table.rowCount()):
            item = self.deadline_jobs_table.item(row, 0)
            if item and item.text() == status['id']:
                # Update status column
                status_item = self.deadline_jobs_table.item(row, 2)
                if status_item:
                    status_item.setText(status.get('status', 'Unknown'))
                # Update progress
                progress_item = self.deadline_jobs_table.item(row, 3)
                if progress_item:
                    progress = status.get('progress', 0)
                    progress_item.setText(f"{progress:.1f}%")
                # Update frames
                frames_item = self.deadline_jobs_table.item(row, 4)
                if frames_item:
                    frames_done = status.get('frames_done', 0)
                    frames_total = status.get('frames_total', 0)
                    frames_item.setText(f"{frames_done}/{frames_total}")
                break
    
    def _update_deadline_jobs_table(self, jobs):
        """Update Deadline jobs monitoring table."""
        self.deadline_jobs_table.setRowCount(len(jobs))
        for row, job in enumerate(jobs):
            self.deadline_jobs_table.setItem(row, 0, QTableWidgetItem(job['id']))
            self.deadline_jobs_table.setItem(row, 1, QTableWidgetItem(job['rop']))
            self.deadline_jobs_table.setItem(row, 2, QTableWidgetItem("Submitted"))
            self.deadline_jobs_table.setItem(row, 3, QTableWidgetItem("0%"))
            self.deadline_jobs_table.setItem(row, 4, QTableWidgetItem("0/0"))
        
    def load_config(self):
        if os.path.exists(CONFIG_FILE_PATH):
            with open(CONFIG_FILE_PATH, 'r') as f: self.config = json.load(f)
            self.update_log_console("[SYS] Loaded config from config.json")
        else: self.auto_detect_paths()
        dl = self.config.get("deadline")
        if not isinstance(dl, dict):
            self.config["deadline"] = {}
            dl = self.config["deadline"]
        dl.setdefault("priority", DEFAULT_DEADLINE_PRIORITY)
        # Update inline Deadline summary if we're in Deadline mode
        if getattr(self, "is_deadline_mode", False):
            try:
                self._refresh_deadline_summary_from_config()
            except Exception:
                pass

    def _get_live_deadline_pools(self, force=False):
        """Return Deadline pool names fetched via deadlinecommand, cached for the session.
        Returns [] if Deadline is unreachable. Pass force=True to re-fetch."""
        if force:
            self._cached_deadline_pools = None
        cached = getattr(self, "_cached_deadline_pools", None)
        if cached is not None:
            return cached
        pools = fetch_pool_names(self.config)
        self._cached_deadline_pools = pools
        return pools

    def _refresh_deadline_summary_from_config(self):
        """Populate the inline Deadline Settings section from the saved config."""
        if not getattr(self, "is_deadline_mode", False):
            return
        # Group might not exist yet in Local mode or during early init
        if not hasattr(self, "deadline_summary_group") or self.deadline_summary_group is None:
            return

        cfg = (self.config.get("deadline", {}) if hasattr(self, "config") else {}) or {}
        # Server is now hard-coded in code and not editable in the UI.
        cfg.setdefault("server", "localhost")
        username = _deadline_os_login_name()
        department = cfg.get("department", "ZFX - LIGHTING")
        pools = cfg.get("pools")
        if not pools:
            pools = [p.strip() for p in str(cfg.get("pool", "lgt_houdini")).split(",") if p.strip()]
        if not pools:
            pools = ["lgt_houdini"]
        priority = cfg.get("priority", DEFAULT_DEADLINE_PRIORITY)
        chunk = cfg.get("chunk_size", 1)

        # These widgets are created in create_widgets; guard in case of early calls.
        if hasattr(self, "dl_summary_username") and self.dl_summary_username is not None:
            self.dl_summary_username.setText(username)
        if hasattr(self, "dl_summary_department") and self.dl_summary_department is not None:
            self.dl_summary_department.setText(department)
        # Rebuild pool checkboxes horizontally using the grid
        if hasattr(self, "dl_pools_grid") and self.dl_pools_grid is not None:
            # Remove existing checkboxes from the grid
            while self.dl_pools_grid.count():
                item = self.dl_pools_grid.takeAt(0)
                w = item.widget()
                if w is not None:
                    w.setParent(None)
            self.dl_pool_checkboxes = {}
            DEFAULT_POOL_NAMES = [
                "fx_pool", "lgt_4090", "lgt_comp_4090", "lgt_houdini",
                "lgt_houdini_new_machines", "lgt_low_config",
            ]
            extra_pools = cfg.get("extra_pools", [])
            if not isinstance(extra_pools, list):
                extra_pools = [p for p in (extra_pools or "").split(",") if p.strip()]
            # Merge live Deadline pools (cached) with defaults + extras, preserving order.
            all_pool_names = list(DEFAULT_POOL_NAMES)
            for p in self._get_live_deadline_pools():
                if p and p not in all_pool_names:
                    all_pool_names.append(p)
            for p in extra_pools:
                name = str(p).strip()
                if name and name not in all_pool_names:
                    all_pool_names.append(name)
            # NO POOL IS PRE-SELECTED (Harshal 2026-09-09). Pre-checking a default pool
            # (lgt_houdini) silently satisfied the min-1 pool guard, so a launch with
            # "nothing selected" went through. The artist must now consciously tick at
            # least one pool each launch; _submit_to_deadline's guard blocks otherwise.
            selected = set()
            cols = 3  # number of checkbox columns
            for idx, name in enumerate(all_pool_names):
                row_idx = idx // cols
                col_idx = idx % cols
                cb = QCheckBox(name)
                cb.setStyleSheet(f"color: {DESIGN_TOKENS['text_primary']};")
                cb.setChecked(name in selected)
                self.dl_pool_checkboxes[name] = cb
                cb.stateChanged.connect(
                    lambda _s=0: self._enforce_global_pool_max())
                self.dl_pools_grid.addWidget(cb, row_idx, col_idx)
            # initial=True trims a set saved before the cap existed.
            self._enforce_global_pool_max(initial=True)
        if hasattr(self, "dl_summary_priority") and self.dl_summary_priority is not None:
            self.dl_summary_priority.setText(str(priority))
        if hasattr(self, "dl_summary_chunk") and self.dl_summary_chunk is not None:
            self.dl_summary_chunk.setText(str(chunk))

    def _sync_deadline_summary_to_config(self):
        """Write inline Deadline Settings edits back to self.config['deadline'] before submit."""
        if not getattr(self, "is_deadline_mode", False):
            return
        if 'deadline' not in self.config or not isinstance(self.config['deadline'], dict):
            self.config['deadline'] = {}
        cfg = self.config['deadline']

        # Pools: from checked boxes ONLY. Do NOT inject a default (lgt_houdini) when none
        # are checked -- that silently poisoned the config so a pool was always pre-checked
        # next launch, defeating the min-1 pool guard. An empty selection is saved as empty;
        # _submit_to_deadline's guard refuses the launch before it matters. (Harshal 2026-09-09)
        pools = [name for name, cb in getattr(self, "dl_pool_checkboxes", {}).items() if cb.isChecked()]

        # Priority and Chunk Size
        try:
            priority = int(self.dl_summary_priority.text()) if hasattr(self, "dl_summary_priority") and self.dl_summary_priority is not None else int(cfg.get("priority", DEFAULT_DEADLINE_PRIORITY))
        except ValueError:
            priority = int(cfg.get("priority", DEFAULT_DEADLINE_PRIORITY) or DEFAULT_DEADLINE_PRIORITY)
        try:
            chunk = int(self.dl_summary_chunk.text()) if hasattr(self, "dl_summary_chunk") and self.dl_summary_chunk is not None else int(cfg.get("chunk_size", 1))
        except ValueError:
            chunk = int(cfg.get("chunk_size", 1) or 1)
        if chunk < 1:
            chunk = 1

        # Server / Department remain as in config; username is always from OS in the UI (not edited here)
        cfg["pools"] = pools
        cfg["pool"] = ",".join(pools)
        cfg["priority"] = priority
        cfg["chunk_size"] = chunk

        # Persist so next launch shows the same values
        self.save_config()

    def _deadline_add_pool_from_summary(self):
        """Add a new pool checkbox from the inline Deadline Settings panel."""
        if not getattr(self, "is_deadline_mode", False):
            return
        if not hasattr(self, "dl_pool_add_edit") or self.dl_pool_add_edit is None:
            return
        if not hasattr(self, "dl_pools_layout") or self.dl_pools_layout is None:
            return

        name = self.dl_pool_add_edit.text().strip()
        if not name:
            return
        # Avoid duplicates
        if hasattr(self, "dl_pool_checkboxes") and name in self.dl_pool_checkboxes:
            self.dl_pool_add_edit.clear()
            return

        cb = QCheckBox(name)
        cb.setStyleSheet(f"color: {DESIGN_TOKENS['text_primary']};")
        cb.setChecked(True)

        # Ensure mapping exists
        if not hasattr(self, "dl_pool_checkboxes") or self.dl_pool_checkboxes is None:
            self.dl_pool_checkboxes = {}
        self.dl_pool_checkboxes[name] = cb
        cb.stateChanged.connect(lambda _s=0: self._enforce_global_pool_max())
        # A newly added pool arrives already CHECKED, and that happened before
        # the connect above existed -- so apply the cap by hand or adding a
        # third pool would slip past it.
        self._enforce_global_pool_max()

        # Insert into grid next to existing checkboxes (3 columns layout)
        if hasattr(self, "dl_pools_grid") and self.dl_pools_grid is not None:
            count = self.dl_pools_grid.count()
            cols = 3
            row_idx = count // cols
            col_idx = count % cols
            self.dl_pools_grid.addWidget(cb, row_idx, col_idx)

        self.dl_pool_add_edit.clear()
    def save_config(self):
        with open(CONFIG_FILE_PATH, 'w') as f: json.dump(self.config, f, indent=4)
        self.update_log_console("[SYS] Configuration saved to config.json")
    def auto_detect_paths(self):
        self.update_log_console("[WARN] No config.json found, using defaults")
        # DIVERGES FROM MONOLITH: default to the NEWEST installed Houdini (boxes may have only 21.x
        # or only 20.x), not a hardcoded 20.5.445. Per-file version detection still picks the right
        # Houdini at analysis/render time regardless of this default.
        _hdir = newest_installed_dir() or r"C:\Program Files\Side Effects Software\Houdini 20.5.445"
        self.config = {'houdini_path': _hdir, 'renderman_path': r"C:\Program Files\Pixar\RenderManProServer-26.3"}
    def populate_pass_list(self, data, source_file=None):
        """Populate pass list. Use table for both Deadline and Local mode."""
        if self.is_deadline_mode:
            # In Deadline mode, use table with flattened data from all analyzed files
            self._populate_deadline_table()
        else:
            # Local mode: use flat table
            self._populate_table(data)
        self.update_status_label()
    
    def _output_cell_text(self, p_info, out):
        """The Output Path cell's text + whether it is a PLACEHOLDER (Harshal
        2026-09-10: never leave it blank -- say WHY). Returns (text, is_placeholder).
        A real path -> (path, False). No path -> a friendly reason:
        a pass whose own flow has no render-settings node (ZebuFX.RenderPass HDA
        referencing an unauthored /Render/rendersettings) -> 'No render settings
        node found'; anything else empty -> 'Output path not found'."""
        _o = str(out or "").strip()
        if _o:
            return _o, False
        if p_info.get("output_unresolved"):
            return "No render settings node found", True
        return "Output path not found", True

    def _apply_output_cell(self, out_item, text, is_placeholder):
        """Style an Output cell as a real path (default) or a friendly placeholder
        (muted, italic) and stamp the sentinel so the row-highlight skips it."""
        out_item.setText(text)
        out_item.setToolTip(text)
        if is_placeholder:
            out_item.setData(Qt.UserRole, OUT_PLACEHOLDER_ROLE)
            # Harshal 2026-09-10: the old text_faint italic read as unreadably thin.
            # Brighter (text_dim) + DemiBold, still italic so it stays a "note", not
            # a real path.
            out_item.setForeground(QColor(_theme3.TOKENS["text_dim"]))
            # FORCE MONTSERRAT (Harshal 2026-09-10, 2nd report). `out_item.font()`
            # returns the item's DEFAULT font, whose family is NOT Montserrat, so
            # `setItalic(True)` made Qt substitute a serif italic face -- the wrong
            # font he kept seeing. Pin the family (and clear any styleName) so the
            # note renders as Montserrat oblique, matching the rest of the table.
            _f = out_item.font()
            _f.setFamilies([_theme3.UI_FAMILY])
            _f.setStyleName("")
            _f.setItalic(True)
            _f.setWeight(QFont.Weight.DemiBold)
            out_item.setFont(_f)
        return out_item

    def _build_fr_cell_item(self, key, p_info):
        """Per-pass Frame Range cell item -- 'start-end [FFR]' (gray), 'a,mid,b [FML]',
        'list [LOF]' (List of Frames) or 'start-end [CFR]' (Custom Frame Range), aqua.
        Shared by the local + deadline tables. `key` may be a local rop_path (str) or a
        deadline (file_key, rop_path) tuple -- both index the frange_overrides dict
        identically. NOTE: the deadline table keeps its own inline copy of this display
        logic (in _populate_deadline_table); keep the two in sync by hand (intentional)."""
        _fr = self.frange_overrides.get(key, p_info.get("frame_range", {}))
        _fr_start = int(_fr.get('start', 1))
        _fr_end   = int(_fr.get('end',   _fr_start))
        _fr_mode  = str(_fr.get('mode', 'FFR'))
        if _fr_mode == 'FML':
            if (_fr_end % 2) == 0:
                _fr_mid, _ = self._calculate_fml_even_end_frame(_fr_start, _fr_end)
            else:
                _fr_mid, _ = self._calculate_fml_odd_end_frame(_fr_start, _fr_end)
            _fr_text = f"{_fr_start},{_fr_mid},{_fr_end}  [FML]"
            _fr_color = QColor(_theme3.TOKENS["accent"])
        elif _fr_mode == 'LOF':
            _fl = str(_fr.get('frame_list', '') or '').strip()
            _fr_text = f"{_fl}  [LOF]" if _fl else f"{_fr_start}-{_fr_end}  [LOF]"
            _fr_color = QColor(_theme3.TOKENS["accent"])
        elif _fr_mode == 'Custom Frame Range':
            _cst = int(_fr.get('step', 1) or 1)
            _fr_text = f"{_fr_start}-{_fr_end}  [CFR]" if _cst == 1 else f"{_fr_start}-{_fr_end}x{_cst}  [CFR]"
            _fr_color = QColor(_theme3.TOKENS["accent"])
        else:
            _fr_text = f"{_fr_start}-{_fr_end}  [FFR]"
            _fr_color = QColor(_theme3.TOKENS["text_dim"])
        fr_item = QTableWidgetItem(_fr_text)
        fr_item.setData(Qt.UserRole, key)   # pass key for right-click lookup
        fr_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        # white/blue-bold rule: active when enabled OR a non-default mode (FML/LOF/CFR).
        _on = bool(self.selected_passes.get(self._normalize_pass_key(key)))
        self._apply_active_item_style(fr_item, _on or _fr_mode != 'FFR')
        fr_item.setToolTip(_fr_text)
        fr_item.setTextAlignment(Qt.AlignVCenter | Qt.AlignCenter)
        return fr_item

    @staticmethod
    def _res_display_text(res):
        """A resolution dict {x,y} -> the editable-cell text 'W x H' (or '' when
        unknown). ONE format, so the cell text, copy/paste and parsing agree."""
        try:
            rx = str((res or {}).get('x', '') or '').strip()
            ry = str((res or {}).get('y', '') or '').strip()
        except Exception:
            return ""
        return ("%s x %s" % (rx, ry)) if rx and ry else ""

    @staticmethod
    def _parse_resolution(text):
        """Parse an edited/pasted Resolution string into {x,y}, or None if it is
        empty / unparseable. Accepts 'W x H', 'WxH', 'W X H', 'W*H', 'W,H',
        'W  H' -- anything with two positive integers (Harshal 2026-09-10:
        'store that res data ... normal string data ... like excel')."""
        import re as _re
        nums = _re.findall(r"\d+", str(text or ""))
        if len(nums) < 2:
            return None
        try:
            x, y = int(nums[0]), int(nums[1])
        except ValueError:
            return None
        if x <= 0 or y <= 0:
            return None
        return {'x': x, 'y': y}

    def _build_res_cell_item(self, key, p_info):
        """Per-pass Resolution as a SINGLE editable string cell 'W x H' (Harshal
        2026-09-10: remove the two-box widget; store res as normal string data,
        double-click to edit, Enter / click-away stores an override, copy/paste
        like Excel). Replaces `_build_res_cell_widget`. Shared by local + deadline.
        Colour follows the white/blue-bold rule: BLUE + BOLD when enabled OR
        overridden, else white. `key` is the local rop_path (str) or the deadline
        (file_key, rop_path) tuple -- both index resolution_overrides identically."""
        _res = self.resolution_overrides.get(key, p_info.get('resolution', {}))
        _is_override = key in self.resolution_overrides
        _on = bool(self.selected_passes.get(self._normalize_pass_key(key)))
        item = QTableWidgetItem(self._res_display_text(_res))
        item.setData(Qt.UserRole, key)          # pass key for edit + right-click lookup
        item.setData(Qt.UserRole + 1, "PASS_RES")  # marker: this is a resolution cell
        item.setFlags(Qt.ItemIsEditable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        item.setTextAlignment(Qt.AlignVCenter | Qt.AlignCenter)
        item.setToolTip("Double-click to edit (e.g. 1920 x 1080). Copy/paste like a spreadsheet.")
        # white/blue-bold rule: BLUE + BOLD when enabled OR overridden, else white.
        self._apply_active_item_style(item, _on or _is_override)
        return item

    # (The old two-box `_build_res_cell_widget` + its `_res_field_ss` stylesheet
    # were removed on 2026-09-10 when Resolution became a single editable string
    # cell -- see `_build_res_cell_item`.)

    # ------------------------------------------------------------------ Denoise
    def _renderer_denoise_default(self, nkey):
        """Default denoise state for a pass, from its renderer (Harshal 2026-09-04):
        the ZRS denoise is a RENDERMAN-only feature, so a Karma pass defaults to OFF
        and a RenderMan/Zebu pass to ON. Reads the renderer family the analyzer stored
        on the pass (p_info['renderer'], same classification the render driver acts on).
        Unknown/again-unclassified -> ON (the historical default)."""
        try:
            info = self.rop_info.get(nkey) or {}
            r = info.get("renderer") or {}
            fam = r.get("settings_family") or r.get("current_family")
            if fam == "karma":
                return False
        except Exception:
            pass
        return True

    def _denoise_on(self, key):
        """Whether this pass renders WITH denoise. An explicit user toggle (in
        denoise_overrides) always wins; otherwise the default comes from the renderer
        (Karma -> OFF, RenderMan -> ON) -- denoise is RenderMan-only."""
        nkey = self._normalize_pass_key(key)
        if nkey in self.denoise_overrides:
            return bool(self.denoise_overrides[nkey])
        return self._renderer_denoise_default(nkey)

    def _build_denoise_cell(self, key):
        """A per-pass Denoise T4 toggle wrapped in a transparent, centred holder
        (same idiom as the Pools button cell) so it floats on the row ground.

        Key-agnostic: `key` is the Deadline (file_key, rop_path) tuple or the
        Local rop_path str -- exactly what the other per-pass override dicts use.
        Toggling writes `denoise_overrides[key]`; the render driver reads it in
        P5 to pick /out (ON) vs /stage (OFF).
        """
        nkey = self._normalize_pass_key(key)
        holder = QWidget()
        holder.setStyleSheet("background: transparent;")
        # Denoise is a RENDERMAN-only feature, so the toggle appears ONLY on
        # RenderMan/Zebu passes; a Karma pass shows a BLANK cell (Harshal
        # 2026-09-09: "for Karma render passes its not at all required"). The
        # render path still reads _denoise_on(key), which returns the renderer
        # default (Karma -> OFF), so a blank cell renders Karma without denoise.
        if not self._pass_shows_denoise(nkey):
            return holder
        tog = DenoiseToggle(on=self._denoise_on(nkey))

        def _on_toggled(state, k=nkey):
            self.denoise_overrides[k] = bool(state)
            self._refresh_overview_panel()   # DENOISE count is live in the panel

        tog.toggled.connect(_on_toggled)
        lay = QHBoxLayout(holder)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(tog, 0, Qt.AlignCenter)
        return holder

    def _pass_shows_denoise(self, nkey):
        """Whether the per-pass Denoise toggle is SHOWN for this pass. Denoise is
        a RenderMan-only feature (Harshal 2026-09-09), so it appears for
        RenderMan/Zebu passes and is HIDDEN for Karma passes. An
        unknown/unclassified pass keeps the toggle (its denoise default is ON,
        the same as RenderMan), so control is never removed from a pass that may
        actually be RenderMan. Reads the renderer family the analyzer stored on
        the pass (p_info['renderer']), the same family the render driver acts on."""
        try:
            info = self.rop_info.get(nkey) or {}
            r = info.get("renderer") or {}
            fam = r.get("settings_family") or r.get("current_family")
            if fam == "karma":
                return False
        except Exception:
            pass
        return True

    # ------------------------------------------------------------- highlight
    def _apply_active_item_style(self, item, active):
        """The passes-table colour language (Harshal 2026-09-10): an INACTIVE
        cell is GREYED-OUT / disabled-looking (dim grey, Medium weight) so the
        active rows read at a glance; the tool BLUE + BOLD the moment the pass is
        enabled OR the value is overridden. (Harshal, 2026-09-10 pt.7: OFF rows
        used to be plain white, which made ON vs OFF hard to tell apart -- they
        are now dimmed like a disabled row.) ONE definition so the name, output,
        frame, resolution and priority cells cannot drift. Callers that touch an
        editable item (Priority / Resolution) must block the table's signals
        first: setFont / setForeground emit itemChanged."""
        if item is None:
            return
        f = item.font()
        f.setBold(bool(active))
        if not active:
            f.setWeight(QFont.Weight.Medium)   # quieter than the active Bold/DemiBold
        item.setFont(f)
        item.setForeground(QColor(PASS_HIGHLIGHT_BLUE) if active
                           else QColor(_theme3.TOKENS["text_faint"]))

    def _style_pass_name(self, name_item, is_checked):
        """Pass name: WHITE + readable when the pass is OFF, tool BLUE + BOLD when
        it is ON (Harshal 2026-09-10). ONE definition, called from both the
        immediate checkbox handler and the central refresh so they cannot drift.
        The passes delegate honours FontRole + ForegroundRole."""
        self._apply_active_item_style(name_item, is_checked)

    def _res_field_ss(self, state):
        """The QLineEdit stylesheet for a per-pass Resolution W/H field. ONE
        definition (was inline-duplicated in two builders) so the three states
        stay in sync:
          'default' -> resolution came from analysis (quiet white),
          'blue'    -> the pass is ENABLED (whole-row highlight, Harshal 2026-09-03),
          'orange'  -> the artist typed a custom override (state; outranks 'blue')."""
        _ocean = _theme3.TOKENS["field"]
        if state == "orange":
            _col, _border = _theme3.TOKENS["accent"], _theme3.TOKENS["accent"]
        elif state == "blue":
            _col, _border = PASS_HIGHLIGHT_BLUE, _theme3.TOKENS["line"]
        else:
            _col, _border = _theme3.TOKENS["text"], _theme3.TOKENS["line"]
        return (
            "QLineEdit { background: " + _ocean + "; color: " + _col + ";"
            " border: 1px solid " + _border + "; border-radius: 3px;"
            " padding: 2px 3px; font-size: 11px; }"
            "QLineEdit:focus { border: 1px solid " + _theme3.TOKENS["accent"] + "; }"
        )

    def _style_res_cell(self, row, res_col, is_checked, is_override):
        """Recolour the Resolution cell ITEM by the white/blue-bold rule: BLUE +
        BOLD when the pass is enabled OR the value is overridden, else WHITE
        (Harshal 2026-09-10). Called only from _style_pass_row, which already
        blocks the table's signals, so setFont/setForeground cannot re-enter
        on_item_changed."""
        self._apply_active_item_style(self.passes_table.item(row, res_col),
                                      is_checked or is_override)

    def _style_pass_row(self, row, is_checked):
        """The WHOLE ROW follows the white/blue-bold rule (Harshal 2026-09-10):
        Output path, Frame Range, Resolution and (Deadline) Priority go the tool
        BLUE + BOLD the moment the pass is enabled OR that value is OVERRIDDEN,
        and plain WHITE otherwise. (This replaces the old blue-enabled /
        orange-override split -- orange no longer appears here.) ONE definition,
        called from on_item_changed (both branches) and update_visuals_and_state
        so the row colours cannot drift. The pass NAME is styled by
        _style_pass_name, which shares the same helper."""
        tbl = self.passes_table
        dead = self.is_deadline_mode
        pass_col = DL_COL_PASS if dead else LO_COL_PASS
        out_col = DL_COL_OUTPUT if dead else LO_COL_OUTPUT
        fr_col = DL_COL_FRAME if dead else LO_COL_FRAME
        res_col = DL_COL_RES if dead else LO_COL_RES
        name_item = tbl.item(row, pass_col)
        if name_item is None:
            return
        key = self._normalize_pass_key(name_item.data(Qt.UserRole))

        # setFont/setForeground emit itemChanged. The Priority cell is an editable
        # PASS_PRIORITY item, and on_item_changed reads that as a PRIORITY EDIT
        # (writing pass_priority_overrides, and crashing on the unhashable raw
        # key) -- so a purely cosmetic recolour must not fire the handler. Block
        # the table's signals for the whole recolour; save/restore so it nests
        # safely inside the selected-rows branch, which already blocks them.
        _prev_blocked = tbl.blockSignals(True)
        try:
            # Output path -- no override concept, so it is 'active' only when the
            # pass is enabled. A PLACEHOLDER cell (no path -> a friendly reason)
            # keeps its own muted note style and is never tinted.
            out_item = tbl.item(row, out_col)
            if out_item and out_item.data(Qt.UserRole) != OUT_PLACEHOLDER_ROLE:
                self._apply_active_item_style(out_item, is_checked)

            # Frame Range -- active when enabled OR when the mode is non-default
            # (FML / LOF / CFR).
            fr_item = tbl.item(row, fr_col)
            if fr_item:
                _mode = str(self.frange_overrides.get(key, {}).get('mode', 'FFR'))
                self._apply_active_item_style(fr_item, is_checked or _mode != 'FFR')

            # Resolution -- active when enabled OR overridden.
            self._style_res_cell(row, res_col, is_checked, key in self.resolution_overrides)

            # Priority -- Deadline only, a per-pass editable item. Active when
            # enabled OR when the pass-level value differs from the hip default.
            if dead:
                prio_item = tbl.item(row, DL_COL_PRIORITY)
                if prio_item is not None and prio_item.data(Qt.UserRole) == "PASS_PRIORITY":
                    _p_info = self.rop_info.get(key, {})
                    _src = _p_info.get("source_file", "") or ""
                    _hip_display = os.path.basename(_src) if _src else "Unknown .hip"
                    _hip_def = int(self.hip_settings.get(_hip_display, {}).get(
                        'priority', self.config.get('priority', DEFAULT_DEADLINE_PRIORITY)))
                    _ov = self.pass_priority_overrides.get(key, None)
                    _is_prio_override = (_ov is not None and int(_ov) != _hip_def)
                    self._apply_active_item_style(prio_item, is_checked or _is_prio_override)
        finally:
            tbl.blockSignals(_prev_blocked)

    def _populate_table(self, data, message_override=None):
        """Populate table widget for Local Render mode (single file, flat list)."""
        self.passes_table.setRowCount(0); self.selected_passes.clear(); self.filter_edit.clear()
        self.resolution_overrides.clear(); self.frange_overrides.clear(); self.threads_overrides.clear(); self.mblur_overrides.clear()
        # Live render states belong to the rows being replaced. Left behind they
        # would keep `_local_status_locked` true for pass names that no longer
        # exist here, so ticking those passes would stop updating STATUS -- a
        # dead lock on a column, with nothing on screen to explain it.
        self._local_render_state = {}
        # Local mode is a 6-column table: PASS NAME | OUTPUT PATH | DENOISE | FRAME RANGE | RESOLUTION | STATUS
        # (per-pass Denoise toggle + Frame Range + Resolution inline, mirroring Deadline mode).
        # Re-establish it here so we recover cleanly if returning from Deadline mode.
        self.passes_table.setColumnCount(LO_COL_COUNT)
        self.passes_table.setHorizontalHeaderLabels(
            ["PASS NAME", "OUTPUT PATH", "RENDERMAN DENOISE", "FRAME RANGE", "RESOLUTION", "STATUS"])
        self.passes_table.verticalHeader().setDefaultSectionSize(34)  # room for the Resolution W x H cell
        _ph = self.passes_table.horizontalHeader()
        _ph.setSectionResizeMode(LO_COL_PASS, QHeaderView.Interactive); _ph.resizeSection(LO_COL_PASS, 260)
        _ph.setSectionResizeMode(LO_COL_OUTPUT, QHeaderView.Stretch)
        # Denoise is RenderMan-only, so the header reads "RenderMan Denoise" (Harshal
        # 2026-09-04) -- wider than the old 96px so the label is not clipped.
        _ph.setSectionResizeMode(LO_COL_DENOISE, QHeaderView.Fixed); _ph.resizeSection(LO_COL_DENOISE, 150)
        _ph.setSectionResizeMode(LO_COL_FRAME, QHeaderView.Interactive); _ph.resizeSection(LO_COL_FRAME, 150)
        _ph.setSectionResizeMode(LO_COL_RES, QHeaderView.Interactive); _ph.resizeSection(LO_COL_RES, 160)
        _ph.setSectionResizeMode(LO_COL_STATUS, QHeaderView.Fixed); _ph.resizeSection(LO_COL_STATUS, 120)
        if message_override is not None:
            msg = message_override
        elif data is None:
            msg = "Drop a .hip file to analyze render passes."
        elif not data: msg = "No active render passes found."
        else: msg = None
        if msg:
            self.passes_table.setRowCount(1); item = QTableWidgetItem(msg); item.setTextAlignment(Qt.AlignCenter)
            self.passes_table.setItem(0, 0, item); self.passes_table.setSpan(0, 0, 1, LO_COL_COUNT); self.passes_table.setEnabled(False)
        else:
            # IMPORTANT: Scan and display the correct next version for UI preview.
            # AutoPathGen inside the .hip file is the single source of truth for actual version locking.
            # We scan the directory here to show the user what version WILL be used (for preview only).
            valid_rows = [p for p in data if p.get("path")]
            if not valid_rows:
                self.passes_table.setRowCount(1)
                item = QTableWidgetItem("No pass paths found (inspect JSON may be incomplete).")
                item.setTextAlignment(Qt.AlignCenter)
                self.passes_table.setItem(0, 0, item)
                self.passes_table.setSpan(0, 0, 1, LO_COL_COUNT)
                self.passes_table.setEnabled(False)
                return
            self.passes_table.setRowCount(len(valid_rows))
            for i, p_info in enumerate(valid_rows):
                rop, out = p_info["path"], p_info.get("output", "") or ""
                # Scan directory and calculate next version for UI display (matches AutoPathGen_v4.0_beta logic)
                corrected_out = self._autofix_version_folder(out, bump_next=True) if out else ""
                p_info["output_corrected"] = corrected_out
                self.rop_info[rop] = p_info
                name_item = QTableWidgetItem(os.path.basename(rop)); name_item.setData(Qt.UserRole, rop) 
                name_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable); name_item.setCheckState(Qt.Unchecked)
                self._apply_active_item_style(name_item, False)  # white default (off)
                display_out = corrected_out if corrected_out else (out if out else "")
                _out_txt, _out_ph = self._output_cell_text(p_info, display_out)
                out_item = QTableWidgetItem(); out_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                out_item.setForeground(QColor(_theme3.TOKENS["text"]))  # white default (real path)
                self._apply_output_cell(out_item, _out_txt, _out_ph)
                self.passes_table.setItem(i, LO_COL_PASS, name_item); self.passes_table.setItem(i, LO_COL_OUTPUT, out_item)
                # Per-pass Denoise toggle (col 2), then inline Frame Range (col 3)
                # + Resolution (col 4) -- same UX as Deadline mode. These write
                # denoise_overrides / frange_overrides / resolution_overrides keyed
                # by the local rop_path (str); the render path reads those dicts.
                self.passes_table.setCellWidget(i, LO_COL_DENOISE, self._build_denoise_cell(rop))
                self.passes_table.setItem(i, LO_COL_FRAME, self._build_fr_cell_item(rop, p_info))
                self.passes_table.setItem(i, LO_COL_RES, self._build_res_cell_item(rop, p_info))
                status_item = QTableWidgetItem("Disabled")  # mirrors the checkbox; updated in on_item_changed
                status_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                status_item.setTextAlignment(Qt.AlignVCenter | Qt.AlignLeft)
                self.passes_table.setItem(i, LOCAL_STATUS_COL, status_item)
            # FIT THE PASS NAME TO ITS CONTENT, as Deadline mode already does.
            #
            # Local names are the FULL rop basename: there is no .hip band here
            # to strip a common prefix against, so a pass reads
            # "s010_0100_lighting_v012_char_beauty" -- about 230 px of text in a
            # 260 px column, which after the stylesheet's padding elided to
            # "s010_0100_light...012_char_beauty". That is the ONE column an
            # artist scans, and the elision fell in the middle, hiding both the
            # shot and the pass.
            #
            # CAPPED at 460: Output Path stretches into whatever is left, and a
            # long scene name must not starve it. The `max` keeps the old 260 as
            # the floor so a short list does not shrink the column.
            self.passes_table.resizeColumnToContents(0)
            self.passes_table.setColumnWidth(
                0, max(260, min(self.passes_table.columnWidth(0), 460)))
            self.passes_table.setEnabled(True)
    
    def _populate_deadline_table(self):
        """Populate table widget for Deadline mode (multiple files, grouped by hip file).

        IMPORTANT: This function is defensive â€“ if anything goes wrong while building the
        grouped UI, it falls back to a simple flat table so the tool never crashes during
        multi-file analysis.
        """
        try:
            # Clear previous state
            self.passes_table.setRowCount(0)
            self.selected_passes.clear()
            self.filter_edit.clear()
            self.resolution_overrides.clear()
            self.frange_overrides.clear()
            self.threads_overrides.clear()
            self.mblur_overrides.clear()
            
            # Flatten all passes from all files; key by (file_key, rop_path) so each shot's passes are kept
            all_passes = []  # list of (key, p_info) with key = (file_key, rop_path)
            if logger:
                logger.info(f"[TABLE][DEBUG] Starting _populate_deadline_table | analyzed_files count: {len(self.analyzed_files)}")
            
            for file_key, file_data in self.analyzed_files.items():
                if logger:
                    logger.info(f"[TABLE][DEBUG] Processing file_key: {file_key} | file_data length: {len(file_data) if file_data else 0}")
                if not file_data:
                    continue
                for p_info in file_data:
                    rop = p_info.get("path", "")
                    if not rop:
                        continue
                    key = (file_key, rop)
                    out = p_info.get("output", "") or ""
                    # Deadline mode: skip per-pass filesystem scans (_autofix_version_folder does
                    # os.listdir per pass which blocks the main thread for seconds on network shares).
                    # AutoPathGen inside the .hip handles version locking; Deadline handles the rest.
                    corrected_out = out

                    if key in self.rop_info:
                        existing_info = self.rop_info[key]
                        existing_info["output_corrected"] = corrected_out
                        if logger:
                            res = existing_info.get("resolution", {})
                            logger.info(
                                f"[TABLE][RESOLUTION] Preserving rop={os.path.basename(rop)} | "
                                f"res_x={res.get('x', 'N/A')} | res_y={res.get('y', 'N/A')}"
                            )
                        all_passes.append((key, existing_info))
                    else:
                        p_info["output_corrected"] = corrected_out
                        if logger:
                            res = p_info.get("resolution", {})
                            logger.info(
                                f"[TABLE][RESOLUTION] New rop={os.path.basename(rop)} | "
                                f"res_x={res.get('x', 'N/A')} | res_y={res.get('y', 'N/A')}"
                            )
                        self.rop_info[key] = p_info
                        all_passes.append((key, p_info))
            
            if logger:
                logger.info(f"[TABLE][DEBUG] Total passes collected: {len(all_passes)}")
            
            if not all_passes:
                # No passes found
                self.passes_table.setRowCount(1)
                item = QTableWidgetItem("Drop .hip file(s) and click 'Start Analyzing'")
                item.setTextAlignment(Qt.AlignCenter)
                self.passes_table.setItem(0, 0, item)
                self.passes_table.setSpan(0, 0, 1, self.passes_table.columnCount())
                self.passes_table.setEnabled(False)
                if logger:
                    logger.info("[TABLE] No passes found, showing empty message")
                return
            
            # Deadline mode: 9 columns â€” Hip File | Pass Name | Output Path | Denoise | Frame Range | Resolution | Priority | Chunk Size | Pools
            self.passes_table.setColumnCount(DL_COL_COUNT)
            self.passes_table.setHorizontalHeaderLabels(
                ["Hip File", "Pass Name", "Output Path", "RenderMan Denoise", "Frame Range", "Resolution", "Priority", "Chunk", "Pools"])

            header = self.passes_table.horizontalHeader()
            header.setSectionResizeMode(DL_COL_HIP, QHeaderView.Interactive)
            header.resizeSection(DL_COL_HIP, 260)
            header.setSectionResizeMode(DL_COL_PASS, QHeaderView.Interactive)
            header.resizeSection(DL_COL_PASS, 210)
            header.setSectionResizeMode(DL_COL_OUTPUT, QHeaderView.Stretch)   # Output Path takes remaining space
            header.setSectionResizeMode(DL_COL_DENOISE, QHeaderView.Fixed)
            # Denoise is RenderMan-only, so the header reads "RenderMan Denoise" (Harshal
            # 2026-09-04) -- wider than the old 96px so the label is not clipped.
            header.resizeSection(DL_COL_DENOISE, 150)  # RenderMan Denoise toggle
            header.setSectionResizeMode(DL_COL_FRAME, QHeaderView.Interactive)
            header.resizeSection(DL_COL_FRAME, 150)  # Frame Range
            header.setSectionResizeMode(DL_COL_RES, QHeaderView.Interactive)
            header.resizeSection(DL_COL_RES, 160)  # Resolution â€” wide enough for W Ã— H fields
            header.setSectionResizeMode(DL_COL_PRIORITY, QHeaderView.Fixed)
            header.resizeSection(DL_COL_PRIORITY, 80)   # Priority
            header.setSectionResizeMode(DL_COL_CHUNK, QHeaderView.Fixed)
            header.resizeSection(DL_COL_CHUNK, 65)   # Chunk Size
            header.setSectionResizeMode(DL_COL_POOLS, QHeaderView.Interactive)
            header.resizeSection(DL_COL_POOLS, 130)  # Pools
            
            # Group passes by hip file so we can show a parent-style header row per .hip
            hip_groups = {}
            for key, p_info in all_passes:
                source_hip = p_info.get("source_file", "") or ""
                hip_display = os.path.basename(source_hip) if source_hip else "Unknown .hip"
                hip_groups.setdefault(hip_display, []).append((key, p_info))
            
            # Row layout: for each hip we create
            #   - one bold header row (hip name, non-checkable)
            #   - N child rows (pass name + output path, with checkbox)
            #   - one thin separator row (non-selectable) between hip blocks
            total_rows = 0
            for _, passes in hip_groups.items():
                total_rows += 1 + len(passes) + 1  # header + children + separator
            if total_rows > 0:
                total_rows -= 1  # trim trailing separator
            
            self.passes_table.setRowCount(total_rows if total_rows > 0 else 0)
            self.passes_table.setEnabled(total_rows > 0)
            
            # Block signals during population to avoid re-entrant updates and crashes when
            # itemChanged/itemSelectionChanged fire mid-loop (e.g. when analyzing 2+ files).
            self.passes_table.blockSignals(True)
            try:
                row = 0
                hip_items = list(hip_groups.items())
                for hip_index, (hip_display, passes) in enumerate(hip_items):
                    # --- Header row for this hip file (Hip File column only) ---
                    if row >= self.passes_table.rowCount():
                        break

                    # â”€â”€ Hip header row â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
                    # THE .hip BAND, 3.0. It was a warm-brown fill with an
                    # aqua label; it is now the panel tone with the label in
                    # LABEL BLUE. Harshal's Screen 2 rule -- BLUE NAMES A THING
                    # (a scene, a column), ORANGE MEANS STATE -- so the scene
                    # name is blue, and orange is left free to mean "live / you
                    # changed this", which is the only reason the override
                    # colours below can be read at a glance.
                    _acc_bg = QColor(_theme3.TOKENS["panel"])
                    _acc_fg = QColor(label_blue())

                    # Collapsible parent: the fold chevron is drawn by PassStatusDelegate
                    # (bigger + aqua) from the UserRole+5 state; the text is name + count.
                    _collapsed = self._hip_collapsed.get(hip_display, False)
                    _child_rows = []  # model rows of this hip's pass children (for fold/unfold)
                    _sep_row = None   # this hip's separator row (None for the last block)
                    header_item = QTableWidgetItem(f"{hip_display}   [{len(passes)}]")
                    hf = QFont("Montserrat", -1); hf.setPixelSize(12); hf.setWeight(QFont.Weight.Bold); header_item.setFont(hf)
                    header_item.setForeground(_acc_fg)
                    header_item.setBackground(_acc_bg)
                    header_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    header_item.setTextAlignment(Qt.AlignVCenter | Qt.AlignLeft)
                    header_item.setToolTip(hip_display)
                    header_item.setData(Qt.UserRole + 2, "GROUP_HEADER")
                    header_item.setData(Qt.UserRole + 1, hip_display)  # hip identity for the fold toggle
                    header_item.setData(Qt.UserRole + 5, _collapsed)   # fold chevron state (delegate draws it)
                    self.passes_table.setItem(row, 0, header_item)
                    self.passes_table.setRowHeight(row, 34)

                    # Pass / Output / Denoise / Frame / Res are all blank on the
                    # hip band (they are per-pass); a blank GROUP_HEADER item on
                    # each lets PassStatusDelegate paint the seamless band across
                    # them. Denoise has NO master toggle on the band -- the ask is
                    # per-pass only.
                    for _c in (DL_COL_PASS, DL_COL_OUTPUT, DL_COL_DENOISE,
                               DL_COL_FRAME, DL_COL_RES):
                        _bi = QTableWidgetItem("")
                        _bi.setFlags(Qt.ItemIsEnabled)
                        _bi.setBackground(_acc_bg)
                        _bi.setTextAlignment(Qt.AlignCenter)
                        _bi.setData(Qt.UserRole + 2, "GROUP_HEADER")
                        self.passes_table.setItem(row, _c, _bi)

                    _hip_s = self.hip_settings.get(hip_display, {})

                    # Priority â€” editable per-hip header row
                    _def_prio = int(self.config.get('priority', DEFAULT_DEADLINE_PRIORITY))
                    _cur_prio = int(_hip_s.get('priority', _def_prio))
                    prio_item = QTableWidgetItem(str(_cur_prio))
                    prio_item.setData(Qt.UserRole,     "HIP_PRIORITY")
                    prio_item.setData(Qt.UserRole + 1, hip_display)
                    prio_item.setData(Qt.UserRole + 2, "GROUP_HEADER")
                    prio_item.setFlags(Qt.ItemIsEditable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    # ORANGE = OVERRIDDEN, quiet = still the default. Not blue:
                    # blue is what a row is CALLED; orange is what the artist has
                    # done to it.
                    prio_item.setForeground(QColor(_theme3.TOKENS["accent"])
                                            if _cur_prio != _def_prio
                                            else QColor(_theme3.TOKENS["text_dim"]))
                    prio_item.setBackground(_acc_bg)
                    prio_item.setTextAlignment(Qt.AlignCenter)
                    prio_item.setToolTip("Click to edit Deadline priority (0â€“100) for this hip file")
                    self.passes_table.setItem(row, DL_COL_PRIORITY, prio_item)

                    # Chunk Size â€” editable per-hip header row
                    _def_chunk = int(self.config.get('chunk_size', 1))
                    _cur_chunk = int(_hip_s.get('chunk_size', _def_chunk))
                    chunk_item = QTableWidgetItem(str(_cur_chunk))
                    chunk_item.setData(Qt.UserRole,     "HIP_CHUNK")
                    chunk_item.setData(Qt.UserRole + 1, hip_display)
                    chunk_item.setData(Qt.UserRole + 2, "GROUP_HEADER")
                    chunk_item.setFlags(Qt.ItemIsEditable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    chunk_item.setForeground(QColor(_theme3.TOKENS["accent"])
                                             if 'chunk_size' in _hip_s
                                             else QColor(_theme3.TOKENS["text_dim"]))
                    chunk_item.setBackground(_acc_bg)
                    chunk_item.setTextAlignment(Qt.AlignCenter)
                    chunk_item.setToolTip("Click to edit frames-per-task (chunk size) for this hip file")
                    self.passes_table.setItem(row, DL_COL_CHUNK, chunk_item)

                    # Pools â€” combobox-styled dropdown button
                    _global_pools = [n for n, cb in getattr(self, 'dl_pool_checkboxes', {}).items() if cb.isChecked()] or ['lgt_houdini']
                    _all_pool_names = list(getattr(self, 'dl_pool_checkboxes', {}).keys()) or [
                        "fx_pool", "lgt_4090", "lgt_comp_4090",
                        "lgt_houdini", "lgt_houdini_new_machines", "lgt_low_config",
                    ]
                    _hip_pools_cur = _hip_s.get('pools', None)
                    # Default to "None" -- no pool is pre-selected; the user must
                    # pick 1-2 (the launch guard enforces >=1 before submit).
                    _cur_pools = _hip_pools_cur if _hip_pools_cur else []
                    if not _cur_pools:
                        _pools_display = "None"
                    elif len(_cur_pools) == 1:
                        _pools_display = _cur_pools[0]
                    else:
                        _pools_display = f"{len(_cur_pools)} pools"
                    # THE CARET IS A DRAWN ICON, NOT A TYPED GLYPH. It was a
                    # literal U+25BE in a Montserrat label, and Montserrat has no
                    # geometric-shapes block -- so it rendered as a TOFU BOX while
                    # raising nothing and logging nothing. Right-to-left layout on
                    # this one button puts the mark after the words, where a
                    # dropdown caret belongs, without moving the text.
                    _pools_btn = QPushButton(_pools_display)
                    _pools_btn.setIcon(QIcon(_icons3.icon(
                        "chev_down", _theme3.TOKENS["text_dim"], 11, 1.4)))
                    _pools_btn.setIconSize(QSize(11, 11))
                    _pools_btn.setLayoutDirection(Qt.RightToLeft)
                    _pools_btn.setFixedHeight(26)
                    _pools_btn.setToolTip("Click to select Deadline pools for this hip file")
                    # Plain, borderless trigger -- no box frame in ANY state (rest,
                    # hover, pressed, focus). Just label + arrow that brightens to the
                    # aqua accent on hover/press, sitting flat in the header band.
                    _pools_btn.setStyleSheet(f"""
                        QPushButton {{
                            background-color: transparent;
                            color: {_theme3.TOKENS['text_dim']};
                            border: none;
                            outline: none;
                            padding: 3px 8px 3px 10px;
                            text-align: left;
                            font-size: 11px;
                        }}
                        QPushButton:hover {{ color: {_theme3.TOKENS['accent']}; }}
                        QPushButton:pressed {{ color: {_theme3.TOKENS['accent']}; }}
                        QPushButton:focus {{ border: none; outline: none; }}
                    """)
                    _pools_btn.clicked.connect(
                        lambda checked=False, btn=_pools_btn, hd=hip_display,
                               ap=list(_all_pool_names), gp=list(_global_pools):
                        self._open_pools_dropdown(btn, hd, ap, gp)
                    )
                    # Give the Pools cell a blank GROUP_HEADER item so PassStatusDelegate
                    # overpaints its background with fillRect(_acc_bg) -- the SAME
                    # paint path as the other band cells. A separately-coloured container
                    # widget rendered a lighter seam at the cell edges (visible box); the
                    # delegate paint is pixel-identical, so the band is seamless. The
                    # transparent container just floats the button on top of it.
                    _col7_item = QTableWidgetItem("")
                    _col7_item.setFlags(Qt.ItemIsEnabled)
                    _col7_item.setBackground(_acc_bg)
                    _col7_item.setData(Qt.UserRole + 2, "GROUP_HEADER")
                    self.passes_table.setItem(row, DL_COL_POOLS, _col7_item)
                    _pools_cell = QWidget()
                    _pools_cell.setStyleSheet("background-color: transparent;")
                    _pools_cell_lay = QHBoxLayout(_pools_cell)
                    _pools_cell_lay.setContentsMargins(4, 4, 4, 4)
                    _pools_cell_lay.setSpacing(0)
                    _pools_cell_lay.addWidget(_pools_btn)
                    self.passes_table.setCellWidget(row, DL_COL_POOLS, _pools_cell)

                    row += 1

                    # â”€â”€ Pass child rows â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
                    for key, p_info in passes:
                        if row >= self.passes_table.rowCount():
                            break
                        rop = p_info.get("path", "")
                        if not rop:
                            if logger:
                                logger.warning(f"[TABLE][DEBUG] Skipping pass (no path): hip={hip_display}")
                            continue
                        out = p_info.get("output_corrected") or p_info.get("output", "") or ""

                        # Col 0: blank indent (visual indent for child rows)
                        hip_item = QTableWidgetItem("    ")
                        hip_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                        hip_item.setTextAlignment(Qt.AlignVCenter | Qt.AlignLeft)

                        # Col 1: Pass name + checkbox
                        hip_basename_no_ext = os.path.splitext(hip_display)[0]
                        pass_raw = os.path.basename(rop)
                        pass_display = (pass_raw[len(hip_basename_no_ext) + 1:]
                                        if hip_basename_no_ext and pass_raw.startswith(hip_basename_no_ext + "_")
                                        else pass_raw)
                        name_item = QTableWidgetItem(pass_display)
                        name_item.setData(Qt.UserRole, key)
                        name_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                        name_item.setCheckState(Qt.Unchecked)
                        name_item.setForeground(QColor(_theme3.TOKENS["text"]))  # white default (off)
                        name_item.setTextAlignment(Qt.AlignVCenter | Qt.AlignLeft)
                        _nf = QFont("Montserrat", -1); _nf.setPixelSize(12); _nf.setWeight(QFont.Weight.DemiBold); name_item.setFont(_nf)

                        # Col 2: Output path (friendly placeholder when there is none)
                        out_item = QTableWidgetItem()
                        out_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                        out_item.setForeground(QColor(_theme3.TOKENS["text"]))  # white default (real path)
                        out_item.setTextAlignment(Qt.AlignVCenter | Qt.AlignLeft)
                        _out_txt, _out_ph = self._output_cell_text(p_info, out)
                        self._apply_output_cell(out_item, _out_txt, _out_ph)

                        # Col 3: Frame Range â€” build display text from frange_overrides or p_info
                        _fr = self.frange_overrides.get(key, p_info.get("frame_range", {}))
                        _fr_start = int(_fr.get('start', 1))
                        _fr_end   = int(_fr.get('end',   _fr_start))
                        _fr_step  = int(_fr.get('step', 1) or 1)
                        _fr_mode  = str(_fr.get('mode', 'FFR'))
                        # NOTE: intentional inline copy of _build_fr_cell_item's display
                        # logic (kept separate to protect the shipping deadline path).
                        # Keep both in sync by hand: FFR / FML / LOF (List of Frames) / CFR.
                        if _fr_mode == 'FML':
                            if (_fr_end % 2) == 0:
                                _fr_mid, _ = self._calculate_fml_even_end_frame(_fr_start, _fr_end)
                            else:
                                _fr_mid, _ = self._calculate_fml_odd_end_frame(_fr_start, _fr_end)
                            _fr_text = f"{_fr_start},{_fr_mid},{_fr_end}  [FML]"
                            _fr_color = QColor(_theme3.TOKENS["accent"])
                        elif _fr_mode == 'LOF':
                            _fl = str(_fr.get('frame_list', '') or '').strip()
                            _fr_text = f"{_fl}  [LOF]" if _fl else f"{_fr_start}-{_fr_end}  [LOF]"
                            _fr_color = QColor(_theme3.TOKENS["accent"])
                        elif _fr_mode == 'Custom Frame Range':
                            _cst = int(_fr_step or 1)
                            _fr_text = f"{_fr_start}-{_fr_end}  [CFR]" if _cst == 1 else f"{_fr_start}-{_fr_end}x{_cst}  [CFR]"
                            _fr_color = QColor(_theme3.TOKENS["accent"])
                        else:
                            _fr_text = f"{_fr_start}-{_fr_end}  [FFR]"
                            _fr_color = QColor(_theme3.TOKENS["text_dim"])
                        fr_item = QTableWidgetItem(_fr_text)
                        fr_item.setData(Qt.UserRole, key)   # pass key for right-click lookup
                        fr_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                        # white/blue-bold rule (build is unchecked -> active only if a
                        # non-default mode; the row refresh re-applies the enabled tint).
                        self._apply_active_item_style(fr_item, _fr_mode != 'FFR')
                        fr_item.setToolTip(_fr_text)
                        fr_item.setTextAlignment(Qt.AlignVCenter | Qt.AlignCenter)

                        # Col 4: Resolution -- a SINGLE editable 'W x H' string cell
                        # (Harshal 2026-09-10, replaces the two-box widget). Shared
                        # builder; on_item_changed parses the edit into
                        # resolution_overrides. Set below with the other items.
                        res_item = self._build_res_cell_item(key, p_info)

                        # Priority â€” per-pass editable (overrides hip-level priority)
                        _hip_def_prio = int(self.hip_settings.get(hip_display, {}).get(
                            'priority', self.config.get('priority', DEFAULT_DEADLINE_PRIORITY)))
                        _pass_prio_override = self.pass_priority_overrides.get(key, None)
                        _pass_prio_val = str(_pass_prio_override) if _pass_prio_override is not None else str(_hip_def_prio)
                        pass_prio_item = QTableWidgetItem(_pass_prio_val)
                        pass_prio_item.setData(Qt.UserRole,     "PASS_PRIORITY")
                        pass_prio_item.setData(Qt.UserRole + 1, key)
                        pass_prio_item.setFlags(Qt.ItemIsEditable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                        pass_prio_item.setTextAlignment(Qt.AlignCenter)
                        _pass_prio_is_override = (_pass_prio_override is not None and _pass_prio_override != _hip_def_prio)
                        # white/blue-bold rule (build unchecked -> active only if overridden).
                        self._apply_active_item_style(pass_prio_item, _pass_prio_is_override)
                        pass_prio_item.setToolTip("Click to set priority for this pass (overrides hip priority)")
                        self.passes_table.setItem(row, DL_COL_PRIORITY, pass_prio_item)

                        # Chunk / Pools: blank for pass rows (they are per-hip on the band)
                        for _pc in (DL_COL_CHUNK, DL_COL_POOLS):
                            _pb = QTableWidgetItem("")
                            _pb.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                            _pb.setTextAlignment(Qt.AlignCenter)
                            self.passes_table.setItem(row, _pc, _pb)

                        self.passes_table.setItem(row, DL_COL_HIP, hip_item)
                        self.passes_table.setItem(row, DL_COL_PASS, name_item)
                        self.passes_table.setItem(row, DL_COL_OUTPUT, out_item)
                        self.passes_table.setItem(row, DL_COL_FRAME, fr_item)
                        self.passes_table.setItem(row, DL_COL_RES, res_item)
                        # Per-pass Denoise T4 toggle (default ON). A cell WIDGET, so
                        # it floats on the row ground and stays off the pass-enable
                        # toggle's CheckStateRole (col 1).
                        self.passes_table.setCellWidget(row, DL_COL_DENOISE,
                                                        self._build_denoise_cell(key))

                        if logger and row < 5:
                            logger.info(f"[TABLE][DEBUG] Row {row}: {hip_display} | {pass_display} | {_fr_text}")
                        _child_rows.append(row)
                        row += 1
                    
                    # --- Separator row between hips (thin, non-selectable) ---
                    if hip_index < len(hip_items) - 1 and row < self.passes_table.rowCount():
                        sep_item = QTableWidgetItem("")
                        sep_item.setFlags(Qt.NoItemFlags)
                        sep_color = QColor(80, 64, 48)
                        sep_color.setAlpha(180)
                        sep_item.setBackground(sep_color)
                        self.passes_table.setItem(row, 0, sep_item)
                        # Span full width so separator is a clean bar across the table
                        self.passes_table.setSpan(row, 0, 1, self.passes_table.columnCount())
                        self.passes_table.setRowHeight(row, 4)
                        _sep_row = row
                        row += 1

                    # Record this hip's children + separator on the header item so a
                    # click on its name band can fold/unfold exactly these rows.
                    header_item.setData(Qt.UserRole + 3, _child_rows)
                    header_item.setData(Qt.UserRole + 4, _sep_row)
            finally:
                self.passes_table.blockSignals(False)
            
            # Re-apply per-hip fold state (persists across re-analysis). Outside the
            # blockSignals region -- setRowHidden emits no itemChanged.
            self._apply_all_collapse_states()

            # Stamp the NO POOL tags BEFORE the auto-fit below, because the tag
            # is part of what column 0 has to be wide enough for.
            self._refresh_pool_warnings()

            # Auto-fit Hip File and Pass Name columns to their content
            self.passes_table.resizeColumnToContents(0)
            self.passes_table.resizeColumnToContents(1)

            # Clear selection
            self.passes_table.clearSelection()
            self.passes_table.setVisible(True)
            
            if logger:
                logger.info(f"[TABLE] Table populated: {len(self.analyzed_files)} files, {len(all_passes)} total passes")
                logger.info(f"[TABLE][DEBUG] Table rowCount: {self.passes_table.rowCount()} | columnCount: {self.passes_table.columnCount()}")
                logger.info(f"[TABLE][DEBUG] Table isVisible: {self.passes_table.isVisible()} | isEnabled: {self.passes_table.isEnabled()}")
                for i in range(min(3, self.passes_table.rowCount())):
                    item0 = self.passes_table.item(i, 0)
                    item1 = self.passes_table.item(i, 1)
                    logger.info(f"[TABLE][DEBUG] Row {i}: item0={item0.text() if item0 else 'None'} | item1={item1.text()[:30] if item1 else 'None'}...")
            
            self.update_log_console(
                f"[TABLE] Displaying {len(self.analyzed_files)} file(s) with {len(all_passes)} total passes", False
            )
        except Exception as e:
            # HARDENING: if anything fails here, fall back to a simple flat table so the tool
            # never crashes while analyzing multiple files.
            if logger:
                logger.exception("[TABLE] Error in _populate_deadline_table (grouped view), falling back to flat table: %s", e)
            self.update_log_console(f"[TABLE] Error building grouped view: {e}. Falling back to flat list.", False)
            
            try:
                # Simple flat fallback: one row per pass, no headers/separators
                self.passes_table.setRowCount(0)
                self.passes_table.setColumnCount(3)
                self.passes_table.setHorizontalHeaderLabels(["Hip File", "Pass Name", "Output Path"])
                header = self.passes_table.horizontalHeader()
                header.setSectionResizeMode(0, QHeaderView.Interactive)
                header.resizeSection(0, 260)
                header.setSectionResizeMode(1, QHeaderView.Interactive)
                header.resizeSection(1, 220)
                header.setSectionResizeMode(2, QHeaderView.Stretch)
                
                flat = []
                for file_key, file_data in self.analyzed_files.items():
                    if not file_data:
                        continue
                    for p_info in file_data:
                        rop = p_info.get("path", "")
                        if not rop:
                            continue
                        key = (file_key, rop)
                        flat.append((key, p_info))
                
                self.passes_table.setRowCount(len(flat))
                for row, (key, p_info) in enumerate(flat):
                    source_hip = p_info.get("source_file", "") or ""
                    hip_display = os.path.basename(source_hip) if source_hip else "Unknown .hip"
                    out = p_info.get("output", "") or ""
                    hip_basename_no_ext = os.path.splitext(hip_display)[0]
                    pass_raw = os.path.basename(p_info.get("path", "") or "")
                    if hip_basename_no_ext and pass_raw.startswith(hip_basename_no_ext + "_"):
                        pass_display = pass_raw[len(hip_basename_no_ext) + 1:]
                    else:
                        pass_display = pass_raw
                    hip_item = QTableWidgetItem(hip_display)
                    hip_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    name_item = QTableWidgetItem(pass_display)
                    name_item.setData(Qt.UserRole, key)
                    name_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    name_item.setCheckState(Qt.Unchecked)
                    
                    out_item = QTableWidgetItem(out)
                    out_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    
                    self.passes_table.setItem(row, 0, hip_item)
                    self.passes_table.setItem(row, 1, name_item)
                    self.passes_table.setItem(row, 2, out_item)
            except Exception:
                # If even the fallback fails, disable the table but keep the app alive.
                self.passes_table.setRowCount(0)
                self.passes_table.setEnabled(False)
    
    def _ensure_tree_selection_cleared(self):
        """Ensure tree selection is cleared after rendering (called via QTimer)."""
        if not self.is_deadline_mode or not hasattr(self, 'passes_tree'):
            return
        selected_items = self.passes_tree.selectedItems()
        if logger:
            logger.info(f"[TREE][CLEAR][DEBUG] Checking selection state after render delay...")
            logger.info(f"[TREE][CLEAR][DEBUG] Selected items count: {len(selected_items)}")
        
        if len(selected_items) > 0:
            if logger:
                logger.warning(f"[TREE][CLEAR] Found {len(selected_items)} selected items after render, clearing...")
                for item in selected_items:
                    logger.warning(f"[TREE][CLEAR] Selected item: {item.text(0)} | isSelected={item.isSelected()}")
            
            # Clear selection model explicitly
            selection_model = self.passes_tree.selectionModel()
            if selection_model:
                selected_indexes = selection_model.selectedIndexes()
                if logger:
                    logger.warning(f"[TREE][CLEAR] Selection model has {len(selected_indexes)} selected indexes before clear")
            
            self.passes_tree.blockSignals(True)
            self.passes_tree.clearSelection()
            self.passes_tree.setCurrentItem(None)
            
            # Also clear selection model explicitly and reset current index
            if selection_model:
                selection_model.clearSelection()
                selection_model.setCurrentIndex(QModelIndex(), QItemSelectionModel.NoUpdate)
                if logger:
                    logger.info(f"[TREE][CLEAR] Selection model cleared explicitly and current index reset")
            
            self.passes_tree.blockSignals(False)
            
            # Verify after clear
            selected_after = self.passes_tree.selectedItems()
            if logger:
                logger.info(f"[TREE][CLEAR] Selected items after clear: {len(selected_after)}")
                if len(selected_after) > 0:
                    logger.error(f"[TREE][CLEAR] ERROR: Still {len(selected_after)} items selected after clear!")
                    for item in selected_after:
                        logger.error(f"[TREE][CLEAR] Still selected: {item.text(0)}")
        else:
            if logger:
                logger.info(f"[TREE][CLEAR] No items selected - selection already clear")
    
    def _select_tree_item(self, item):
        """Select a tree item (called via QTimer after click event)."""
        if not self.is_deadline_mode or not hasattr(self, 'passes_tree') or not item:
            return
        try:
            # Use setCurrentItem() which should select the item
            # For multi-selection, we need to use selection model
            if not item.isSelected():
                # Set as current item (this selects it in single-selection mode)
                self.passes_tree.setCurrentItem(item)
                
                # For ExtendedSelection mode, we need to use the selection model
                selection_model = self.passes_tree.selectionModel()
                if selection_model:
                    # Get indices for both columns
                    index_col0 = self.passes_tree.indexFromItem(item, 0)
                    index_col1 = self.passes_tree.indexFromItem(item, 1)
                    if index_col0.isValid() and index_col1.isValid():
                        # Create a selection that spans both columns (full row)
                        selection = QItemSelection(index_col0, index_col1)
                        selection_model.select(selection, QItemSelectionModel.Select | QItemSelectionModel.Rows)
                        if logger:
                            logger.info(f"[TREE][SELECT] Item selected via QItemSelection (full row): {item.text(0)}")
                    elif index_col0.isValid():
                        # Fallback: select using Rows flag
                        selection_model.select(index_col0, QItemSelectionModel.Select | QItemSelectionModel.Rows)
                        if logger:
                            logger.info(f"[TREE][SELECT] Item selected via selection model (fallback): {item.text(0)}")
                
                # Force update to ensure styling is applied
                self.passes_tree.update()
                if logger:
                    logger.info(f"[TREE][SELECT] Item selected: {item.text(0)} | isSelected={item.isSelected()}")
            else:
                if logger:
                    logger.debug(f"[TREE][SELECT] Item already selected: {item.text(0)}")
            
            # Verify selection is actually set
            selected_items = self.passes_tree.selectedItems()
            if item in selected_items:
                if logger:
                    logger.info(f"[TREE][SELECT] Selection verified: {item.text(0)} is in selectedItems()")
            else:
                if logger:
                    logger.warning(f"[TREE][SELECT] WARNING: {item.text(0)} NOT in selectedItems() after selection attempt!")
        except Exception as e:
            if logger:
                logger.warning(f"[TREE][SELECT] Error selecting item: {e}")
    
    def _on_passes_cell_clicked(self, row, col):
        """Fold/unfold a hip group when its name band (cols 0-5) is clicked. The
        interactive controls (Priority/Chunk/Pools) live to the right of that and
        never toggle the fold. Denoise (col 3) and Frame/Res are blank on a band
        row, so clicking them just folds -- there is no per-hip Denoise toggle."""
        if not getattr(self, "is_deadline_mode", False) or col > DL_COL_RES:
            return
        item = self.passes_table.item(row, 0)
        if not item or item.data(Qt.UserRole + 2) != "GROUP_HEADER":
            return
        hip_display = item.data(Qt.UserRole + 1)
        if not hip_display:
            return
        collapsed = not self._hip_collapsed.get(hip_display, False)
        self._hip_collapsed[hip_display] = collapsed
        self._set_hip_collapsed(item, collapsed)

    def _set_hip_collapsed(self, header_item, collapsed):
        """Hide/show a hip's pass rows + its separator and swap the chevron glyph."""
        child_rows = header_item.data(Qt.UserRole + 3) or []
        try:
            child_rows = list(child_rows)
        except TypeError:
            child_rows = []
        for r in child_rows:
            self.passes_table.setRowHidden(int(r), collapsed)
        sep_row = header_item.data(Qt.UserRole + 4)
        if sep_row is not None:
            self.passes_table.setRowHidden(int(sep_row), collapsed)
        # Update the fold state; PassStatusDelegate redraws the aqua chevron.
        header_item.setData(Qt.UserRole + 5, collapsed)

    def _apply_all_collapse_states(self):
        """Re-apply the stored fold state to every hip-header row after a populate."""
        for i in range(self.passes_table.rowCount()):
            it = self.passes_table.item(i, 0)
            if it and it.data(Qt.UserRole + 2) == "GROUP_HEADER":
                hd = it.data(Qt.UserRole + 1)
                if hd:
                    self._set_hip_collapsed(it, self._hip_collapsed.get(hd, False))

    @Slot(QTableWidgetItem)
    def on_item_changed(self, item):
        if self.is_deadline_mode:
            role = item.data(Qt.UserRole)
            hip_display = item.data(Qt.UserRole + 1)

            # Priority (0-100) -- hip band
            if item.column() == DL_COL_PRIORITY and role == "HIP_PRIORITY" and hip_display:
                raw = item.text().strip()
                try:
                    new_prio = max(0, min(100, int(raw)))
                    if hip_display not in self.hip_settings:
                        self.hip_settings[hip_display] = {}
                    self.hip_settings[hip_display]['priority'] = new_prio
                    if str(new_prio) != raw:
                        self.passes_table.blockSignals(True)
                        item.setText(str(new_prio))
                        self.passes_table.blockSignals(False)
                    _cfg_prio = int(self.config.get('priority', DEFAULT_DEADLINE_PRIORITY))
                    item.setForeground(QColor("#68cfeb") if new_prio != _cfg_prio else QColor("#888888"))
                except ValueError:
                    prev = self.hip_settings.get(hip_display, {}).get(
                        'priority', self.config.get('priority', DEFAULT_DEADLINE_PRIORITY))
                    self.passes_table.blockSignals(True)
                    item.setText(str(prev))
                    self.passes_table.blockSignals(False)
                return

            # Per-pass priority override (0-100)
            if item.column() == DL_COL_PRIORITY and role == "PASS_PRIORITY":
                # NORMALIZE: Qt hands a stored tuple back as a LIST, which is
                # unhashable and crashed the override dict write (surfaced when a
                # Ctrl+V paste fired this handler; the manual-edit path could hit
                # it too). _normalize_pass_key makes it the hashable tuple again.
                pass_key = self._normalize_pass_key(item.data(Qt.UserRole + 1))
                if pass_key:
                    raw = item.text().strip()
                    try:
                        new_prio = max(0, min(100, int(raw)))
                        self.pass_priority_overrides[pass_key] = new_prio
                        if str(new_prio) != raw:
                            self.passes_table.blockSignals(True)
                            item.setText(str(new_prio))
                            self.passes_table.blockSignals(False)
                        _hip_display = os.path.basename(pass_key[0]) if isinstance(pass_key, tuple) else ''
                        _hip_prio = int(self.hip_settings.get(_hip_display, {}).get(
                            'priority', self.config.get('priority', DEFAULT_DEADLINE_PRIORITY)))
                        item.setForeground(QColor("#68cfeb") if new_prio != _hip_prio else QColor("#aaaaaa"))
                    except ValueError:
                        prev = self.pass_priority_overrides.get(pass_key, DEFAULT_DEADLINE_PRIORITY)
                        self.passes_table.blockSignals(True)
                        item.setText(str(prev))
                        self.passes_table.blockSignals(False)
                return

            # Chunk Size (>= 1) -- hip band
            if item.column() == DL_COL_CHUNK and role == "HIP_CHUNK" and hip_display:
                raw = item.text().strip()
                try:
                    new_chunk = max(1, int(raw))
                    if hip_display not in self.hip_settings:
                        self.hip_settings[hip_display] = {}
                    self.hip_settings[hip_display]['chunk_size'] = new_chunk
                    if str(new_chunk) != raw:
                        self.passes_table.blockSignals(True)
                        item.setText(str(new_chunk))
                        self.passes_table.blockSignals(False)
                    item.setForeground(QColor("#68cfeb"))
                except ValueError:
                    prev = self.hip_settings.get(hip_display, {}).get(
                        'chunk_size', self.config.get('chunk_size', 1))
                    self.passes_table.blockSignals(True)
                    item.setText(str(prev))
                    self.passes_table.blockSignals(False)
                return

            # Pools is a cell widget (QPushButton); Denoise is a cell widget
            # (DenoiseToggle) -- neither fires itemChanged, so no handler here.

        # Resolution edit (BOTH modes): the cell is a single editable 'W x H'
        # string (Harshal 2026-09-10). Parse it into resolution_overrides; a
        # blank/unparseable value clears the override and restores the analyzed
        # resolution. Recolour to match the row (override orange, enabled blue,
        # else quiet). Runs before the pass-checkbox handler below.
        res_col = DL_COL_RES if self.is_deadline_mode else LO_COL_RES
        if item.column() == res_col and item.data(Qt.UserRole + 1) == "PASS_RES":
            rkey = self._normalize_pass_key(item.data(Qt.UserRole))
            parsed = self._parse_resolution(item.text())
            _base = (self.rop_info.get(rkey, {}) or {}).get("resolution", {})
            _base_norm = self._parse_resolution(self._res_display_text(_base))
            _on = bool(self.selected_passes.get(rkey))
            self.passes_table.blockSignals(True)
            try:
                # An override ONLY when the parsed value DIFFERS from the analyzed
                # resolution. This also swallows the echo `setItem` fires during
                # populate (the cell text then equals the base, so nothing is
                # stored) -- otherwise every pass would come up "overridden".
                if parsed is not None and parsed != _base_norm:
                    self.resolution_overrides[rkey] = parsed
                    item.setText(self._res_display_text(parsed))   # normalize display
                    self._apply_active_item_style(item, True)      # override -> active
                else:
                    self.resolution_overrides.pop(rkey, None)
                    # blank/invalid -> restore the analyzed value; equals-base ->
                    # keep what was typed. Either way white unless the pass is ON.
                    if parsed is None:
                        item.setText(self._res_display_text(_base))
                    else:
                        item.setText(self._res_display_text(parsed))
                    self._apply_active_item_style(item, _on)
            finally:
                self.passes_table.blockSignals(False)
            self._refresh_overview_panel()
            return

        # Deadline: 9 cols (Hip=0, Pass=1, Output=2, Denoise=3, FrameRange=4, Res=5, Priority=6, Chunk=7, Pools=8)
        # Local: 6 cols (Pass=0, Output=1, Denoise=2, FrameRange=3, Res=4, Status=5). Checkbox is in Pass column.
        pass_col = DL_COL_PASS if self.is_deadline_mode else LO_COL_PASS
        out_col = DL_COL_OUTPUT if self.is_deadline_mode else LO_COL_OUTPUT
        if item.column() != pass_col:
            return
        new_state = item.checkState()
        _on = new_state == Qt.Checked
        selected_rows = set(index.row() for index in self.passes_table.selectedIndexes())
        if item.row() in selected_rows:
            self.passes_table.blockSignals(True)
            try:
                for row in selected_rows:
                    row_item = self.passes_table.item(row, pass_col)
                    if row_item and row_item.flags() & Qt.ItemIsUserCheckable:
                        row_item.setCheckState(new_state)
                        # NAME goes bold + blue; the WHOLE ROW (output / frame /
                        # resolution / priority) goes blue too -- one helper so
                        # the two branches here and update_visuals_and_state can
                        # never drift (Harshal, 2026-09-03).
                        self._style_pass_name(row_item, _on)
                        self._style_pass_row(row, _on)
                        # Keep selected_passes -- what the count line and the
                        # Submission Overview panel READ -- live on every toggle
                        # (Harshal 2026-09-10: the panel "was not updating in
                        # realtime"). It used to be rebuilt only by
                        # update_visuals_and_state, which fires on a SELECTION
                        # change, so toggling passes on an already-selected set
                        # left the panel frozen until the next click.
                        # update_visuals_and_state rebuilds this the same way
                        # (checkState off the model), so the two cannot drift.
                        _k = self._normalize_pass_key(row_item.data(Qt.UserRole))
                        if _k is not None:
                            self.selected_passes[_k] = _on
                        if not self.is_deadline_mode and not self._local_status_locked(row):
                            _st = self.passes_table.item(row, LOCAL_STATUS_COL)
                            if _st:
                                _st.setText("Enabled" if new_state == Qt.Checked else "Disabled")
            finally:
                self.passes_table.blockSignals(False)
        else:
            self._style_pass_name(item, _on)
            self._style_pass_row(item.row(), _on)
            _k = self._normalize_pass_key(item.data(Qt.UserRole))
            if _k is not None:
                self.selected_passes[_k] = _on
            if not self.is_deadline_mode and not self._local_status_locked(item.row()):
                _st = self.passes_table.item(item.row(), LOCAL_STATUS_COL)
                if _st:
                    _st.setText("Enabled" if new_state == Qt.Checked else "Disabled")
        # LIVE, REALTIME refresh (Harshal 2026-09-10): the count line, the All
        # button and the Submission Overview panel now follow the toggle
        # immediately instead of waiting for the next selection change. All three
        # are cheap -- measured sub-millisecond on a 40-pass table. A bulk
        # All/None run suspends this (see _set_all_passes) so it refreshes ONCE
        # at the end rather than once per pass.
        if not getattr(self, "_suspend_live_refresh", False):
            self.update_status_label()
            self._refresh_select_all_btn()
            self._refresh_overview_panel()

    def _enforce_global_pool_max(self, initial=False):
        """Hold the GLOBAL pool checkboxes to the same cap the per-hip menu uses.

        A .hip with no per-hip override INHERITS this set, so an uncapped global
        selection quietly let three pools reach a job that the per-hip control
        would have refused. Mirrors `_open_pools_dropdown._enforce_max`: once
        `MAX_POOLS_PER_HIP` are ticked the remaining UNCHECKED boxes are
        disabled, and re-enabled when the count drops.

        `initial=True` also trims an already-over-cap selection to the first
        `MAX_POOLS_PER_HIP` -- exactly what the per-hip menu does when it opens
        -- because a config saved before this cap existed would otherwise stay
        over it forever.

        RE-ENTRANCY GUARD, and it is load-bearing: the trim calls `setChecked`,
        which DOES emit `stateChanged`, which lands back here. (`setEnabled`
        does not emit, which is why the cap itself cannot recurse.)
        """
        boxes = getattr(self, 'dl_pool_checkboxes', {}) or {}
        if not boxes or getattr(self, '_in_pool_cap', False):
            return
        self._in_pool_cap = True
        try:
            if initial:
                kept = 0
                for cb in boxes.values():
                    if not cb.isChecked():
                        continue
                    if kept < MAX_POOLS_PER_HIP:
                        kept += 1
                    else:
                        cb.setChecked(False)
            at_cap = (sum(1 for c in boxes.values() if c.isChecked())
                      >= MAX_POOLS_PER_HIP)
            for c in boxes.values():
                if not c.isChecked():
                    c.setEnabled(not at_cap)
        finally:
            self._in_pool_cap = False
        # The NO POOL band tag reads the global set, and a global tick may not
        # reach `update_status_label`.
        self._refresh_pool_warnings()

    def _hip_has_no_pool(self, hip_display):
        """True when this .hip would BLOCK a Deadline submit for want of a pool.

        THE ONE DEFINITION. `_submit_to_deadline`'s min-1 guard and the NO POOL
        tag on the band both call this, so the warning an artist sees and the
        refusal they would actually hit cannot drift apart -- which is the only
        thing that would make the tag worse than no tag at all.

        A hip is covered by its OWN pool selection when it has one, and
        otherwise by whatever is ticked globally. An empty per-hip selection
        deliberately does NOT fall back to global (see `_on_hide` below), so
        "None" on the band really does mean none.
        """
        per_hip = (self.hip_settings.get(hip_display, {}) or {}).get('pools', None)
        if per_hip:
            return False
        return not [n for n, cb in getattr(self, 'dl_pool_checkboxes', {}).items()
                    if cb.isChecked()]

    def _refresh_pool_warnings(self):
        """Stamp every .hip band with whether it currently has no pool.

        The delegate paints from the MODEL (UserRole+6) rather than calling back
        into the window, which keeps it a plain item delegate and means a repaint
        cannot trigger app logic.

        Signals are blocked while stamping: this writes a display-only role, and
        letting it raise `itemChanged` would run `on_item_changed` -- the handler
        that owns check state and the STATUS column -- for no reason at all.
        """
        if not getattr(self, 'is_deadline_mode', False):
            return
        t = self.passes_table
        changed = False
        blocked = t.signalsBlocked()
        t.blockSignals(True)
        try:
            for r in range(t.rowCount()):
                it = t.item(r, 0)
                if it is None or it.data(Qt.UserRole + 2) != "GROUP_HEADER":
                    continue
                hd = it.data(Qt.UserRole + 1)
                warn = bool(hd) and self._hip_has_no_pool(hd)
                if bool(it.data(Qt.UserRole + 6)) != warn:
                    it.setData(Qt.UserRole + 6, warn)
                    changed = True
        finally:
            t.blockSignals(blocked)
        if changed:
            # The tag changes how wide column 0 wants to be, so re-fit it before
            # repainting -- a tag drawn into a column sized without it is the
            # elision bug all over again.
            t.resizeColumnToContents(0)
            t.viewport().update()
        # RENDER POOL stat + the no-pool warning in the Submission Overview panel
        # follow the pool state.
        self._refresh_overview_panel()

    def _open_pools_dropdown(self, btn, hip_display, all_pool_names, global_pools):
        """Styled stay-open checkbox dropdown for Deadline pool selection (hip header row col 7)."""
        D = DESIGN_TOKENS
        menu = QMenu(btn)
        menu.setStyleSheet(f"""
            QMenu {{
                background-color: {D['accent_secondary']};
                border: 1px solid rgba(120,120,145,0.38);
                border-radius: 7px;
                padding: 4px 0;
            }}
            QCheckBox {{
                color: {D['text_primary']};
                spacing: 8px;
                font-size: 12px;
                padding: 5px 14px;
                min-width: 190px;
            }}
            QCheckBox::indicator {{
                width: 16px; height: 16px;
                border: 1.5px solid {D['border_strong']};
                border-radius: 4px;
                background-color: {D['bg_input']};
            }}
            QCheckBox::indicator:unchecked:hover {{
                border: 1.5px solid rgba(104, 207, 235, 0.65);
                background-color: {D['bg_input_hover']};
            }}
            QCheckBox::indicator:checked {{
                border: 1.5px solid {D['accent_primary']};
                border-radius: 4px;
                background-color: rgba(104, 207, 235, 0.15);
                image: url(:/icons/check_aqua.png);
            }}
            QCheckBox:hover {{ background-color: rgba(104, 207, 235,0.10); }}
            QPushButton#poolCtrlBtn {{
                background: rgba(35,35,50,0.90);
                color: rgba(185,185,205,0.85);
                border: 1px solid rgba(120,120,145,0.28);
                border-radius: 3px;
                font-size: 11px;
                padding: 3px 10px;
            }}
            QPushButton#poolCtrlBtn:hover {{
                background: rgba(104, 207, 235,0.15);
                border: 1px solid rgba(104, 207, 235,0.50);
                color: #68cfeb;
            }}
        """)

        cur_hip = self.hip_settings.get(hip_display, {}).get('pools', None)
        cur_set = set(cur_hip) if cur_hip else set()  # default None: nothing checked
        extra = [p for p in (cur_hip or []) if p not in all_pool_names]
        full_list = list(all_pool_names) + extra

        # â”€â”€ outer container
        outer = QWidget()
        outer.setStyleSheet("background:transparent;")
        outer_layout = QVBoxLayout(outer)
        outer_layout.setContentsMargins(0, 2, 0, 4)
        outer_layout.setSpacing(0)

        # â”€â”€ Select All / Deselect All row
        ctrl_row = QWidget()
        ctrl_row.setStyleSheet("background:transparent;")
        ctrl_layout = QHBoxLayout(ctrl_row)
        ctrl_layout.setContentsMargins(8, 4, 8, 4)
        ctrl_layout.setSpacing(6)
        sel_all_btn = QPushButton("Select First 2")
        sel_all_btn.setObjectName("poolCtrlBtn")
        desel_btn = QPushButton("Deselect All")
        desel_btn.setObjectName("poolCtrlBtn")
        ctrl_layout.addWidget(sel_all_btn)
        ctrl_layout.addWidget(desel_btn)
        outer_layout.addWidget(ctrl_row)

        # â”€â”€ divider
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("background: rgba(120,120,145,0.22); border: none; max-height: 1px;")
        outer_layout.addWidget(sep)

        # â”€â”€ scrollable checkboxes
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setStyleSheet("""
            QScrollArea { border: none; background: transparent; }
            QScrollBar:vertical {
                background: rgba(28,28,42,0.80); width: 5px; border-radius: 2px;
            }
            QScrollBar::handle:vertical {
                background: rgba(104, 207, 235,0.40); border-radius: 2px; min-height: 16px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
        """)
        scroll_content = QWidget()
        scroll_content.setStyleSheet("background: transparent;")
        cb_layout = QVBoxLayout(scroll_content)
        cb_layout.setContentsMargins(0, 4, 0, 4)
        cb_layout.setSpacing(0)

        # A user may activate at most MAX_POOLS pools per hip. Cap the initial
        # checked state too, in case a legacy selection saved more than the cap.
        MAX_POOLS = MAX_POOLS_PER_HIP
        checkboxes = {}
        _init_checked = 0
        for pname in full_list:
            cb = QCheckBox(pname)
            _want = (pname in cur_set) and (_init_checked < MAX_POOLS)
            cb.setChecked(_want)
            if _want:
                _init_checked += 1
            cb_layout.addWidget(cb)
            checkboxes[pname] = cb

        def _enforce_max():
            # Once MAX_POOLS are checked, disable the remaining UNCHECKED boxes so a
            # third cannot be added; re-enable them when the count drops below cap.
            # (setEnabled does not emit stateChanged, so this cannot recurse.)
            at_cap = sum(1 for c in checkboxes.values() if c.isChecked()) >= MAX_POOLS
            for c in checkboxes.values():
                if not c.isChecked():
                    c.setEnabled(not at_cap)

        def _set_bold(cb):
            # Bold the label of a checked pool (matches the reference design). QSS
            # `QCheckBox:checked { font-weight }` does NOT bold the label in Qt, so
            # the weight is driven here via the widget font.
            f = cb.font(); f.setBold(cb.isChecked()); cb.setFont(f)
        for _cb in checkboxes.values():
            _set_bold(_cb)
            _cb.stateChanged.connect(lambda _s=0, c=_cb: (_set_bold(c), _enforce_max()))
        _enforce_max()

        scroll.setWidget(scroll_content)
        scroll.setFixedHeight(min(len(full_list), 8) * 30)
        outer_layout.addWidget(scroll)

        def _select_first_two():
            items = list(checkboxes.values())
            for c in items:
                c.setChecked(False)
            for c in items[:MAX_POOLS]:
                c.setChecked(True)
        sel_all_btn.clicked.connect(_select_first_two)
        desel_btn.clicked.connect(lambda: [c.setChecked(False) for c in checkboxes.values()])

        wa = QWidgetAction(menu)
        wa.setDefaultWidget(outer)
        menu.addAction(wa)

        def _on_hide():
            selected = [n for n, w in checkboxes.items() if w.isChecked()]
            # Allow an empty selection to persist as "None" (no auto-fallback to
            # global). The min-1 launch guard enforces >=1 pool before submit.
            if hip_display not in self.hip_settings:
                self.hip_settings[hip_display] = {}
            self.hip_settings[hip_display]['pools'] = selected
            if not selected:
                label = "None"
            elif len(selected) == 1:
                label = selected[0]
            else:
                label = f"{len(selected)} pools"
            # Label only -- the caret is the button's ICON (set where the
            # button is built), so it survives every relabel.
            btn.setText(label)
            # The band's NO POOL tag is driven by the same state this just
            # changed, so refresh it here rather than waiting for a repaint.
            self._refresh_pool_warnings()

        menu.aboutToHide.connect(_on_hide)
        menu.popup(btn.mapToGlobal(QPoint(0, btn.height())))

    @Slot(QTreeWidgetItem, int)
    def on_tree_item_expanded(self, item):
        """Update arrow icon when tree item is expanded."""
        if item and item.childCount() > 0:
            current_text = item.text(0)
            # Replace right arrow (â–¶) with down arrow (â–¼)
            if "â–¶" in current_text:
                new_text = current_text.replace("â–¶", "â–¼", 1)
                item.setText(0, new_text)
    
    def on_tree_item_collapsed(self, item):
        """Update arrow icon when tree item is collapsed."""
        if item and item.childCount() > 0:
            current_text = item.text(0)
            # Replace down arrow (â–¼) with right arrow (â–¶)
            if "â–¼" in current_text:
                new_text = current_text.replace("â–¼", "â–¶", 1)
                item.setText(0, new_text)
    
    def on_tree_item_clicked(self, item, column):
        """Handle tree item click - check if arrow was clicked for expand/collapse."""
        if not self.is_deadline_mode or not hasattr(self, 'passes_tree') or not item:
            return
        try:
            # Only handle parent items (items with children) in column 0
            if column == 0 and item.childCount() > 0:
                # Get the click position
                viewport = self.passes_tree.viewport()
                item_rect = self.passes_tree.visualItemRect(item)
                cursor_pos = QGuiApplication.cursor().pos()
                viewport_pos = viewport.mapFromGlobal(cursor_pos)
                
                # Calculate arrow area (first ~16 pixels of the item, accounting for indentation)
                # For top-level items, the arrow starts at the left edge
                arrow_area_width = 16
                item_left = item_rect.left()
                
                # Check if click was in the arrow area
                if viewport_pos.x() >= item_left and viewport_pos.x() <= item_left + arrow_area_width:
                    # Click was on the arrow area - toggle expand/collapse
                    if item.isExpanded():
                        item.setExpanded(False)
                    else:
                        item.setExpanded(True)
                    if logger:
                        logger.info(f"[TREE][ARROW] Arrow clicked, toggled expand/collapse: {item.text(0)}")
                    return  # Don't proceed with selection logic
            
            if logger:
                logger.info(f"[TREE][CLICKED] Item clicked: {item.text(0)} | column={column}")
            # Select the item when clicked (even if clicking checkbox)
            # Use QTimer to ensure this happens AFTER Qt processes the checkbox click
            QTimer.singleShot(10, lambda: self._select_tree_item(item))
        except Exception as e:
            if logger:
                logger.warning(f"[TREE][CLICKED] Error handling click: {e}")
    
    def on_tree_item_changed(self, item, column):
        """Handle tree item checkbox change (Deadline mode only)."""
        if column == 0 and item.parent() is not None:  # Only handle child items (passes), not parents (files)
            rop = item.data(0, Qt.UserRole)
            if rop:
                new_state = item.checkState(0)
                # Update selected_passes dict
                if new_state == Qt.Checked:
                    self.selected_passes[rop] = True
                else:
                    self.selected_passes.pop(rop, None)
                
                # Update text color
                text_color = QColor("#ffffff") if new_state == Qt.Checked else QColor("#888888")
                item.setForeground(0, text_color)
                item.setForeground(1, text_color)
                
                # Also select the row when checkbox is clicked
                if not item.isSelected():
                    self.passes_tree.setCurrentItem(item)
                    # Use selection model for ExtendedSelection mode - select full row
                    selection_model = self.passes_tree.selectionModel()
                    if selection_model:
                        index_col0 = self.passes_tree.indexFromItem(item, 0)
                        index_col1 = self.passes_tree.indexFromItem(item, 1)
                        if index_col0.isValid() and index_col1.isValid():
                            # Create a selection that spans both columns (full row)
                            selection = QItemSelection(index_col0, index_col1)
                            selection_model.select(selection, QItemSelectionModel.Select | QItemSelectionModel.Rows)
                    if logger:
                        logger.info(f"[TREE][CHECKBOX] Checkbox clicked, full row selected: {item.text(0)}")
                
                # Update visuals
                self.update_visuals_and_state()
    
    def on_passes_tree_context_menu(self, pos):
        """Context menu for tree widget (Deadline mode)."""
        item = self.passes_tree.itemAt(pos)
        if item and item.parent() is not None:  # Only show menu for child items (passes)
            menu = QMenu(self)
            # User-friendly hover styling for the "Open in folder" action.
            menu.setStyleSheet(f"""
                QMenu {{
                    background-color: rgba(26, 26, 31, 0.98);
                    border: 1px solid rgba(255, 255, 255, 0.10);
                    padding: 4px 0px;
                }}
                QMenu::item {{
                    color: {DESIGN_TOKENS['text_primary']};
                    padding: 6px 18px;
                }}
                QMenu::item:selected {{
                    background-color: {DESIGN_TOKENS['accent_primary']};
                    color: {DESIGN_TOKENS['text_on_accent']};
                }}
            """)
            open_action = menu.addAction("Open in folder")
            # QAction.triggered emits checked(bool); ignore it.
            open_action.triggered.connect(lambda *a, it=item: self._open_output_path_for_tree_item(it))
            menu.exec(self.passes_tree.mapToGlobal(pos))

    def _open_output_path_for_tree_item(self, item):
        """Resolve output path from tree pass row and open its folder in Explorer."""
        if not item:
            return
        key = self._normalize_pass_key(item.data(0, Qt.UserRole))
        if key is not None and key in self.rop_info:
            out_path = self.rop_info[key].get("output_corrected") or self.rop_info[key].get("output", "")
            if out_path:
                self._open_output_dir(out_path)
                return
        out_text = (item.text(1) or "").strip()
        if out_text:
            self._open_output_dir(out_text)
    
    def _open_output_path_for_table_item(self, item):
        """Open output path for a table item. UserRole is (file_key, rop_path) in Deadline, rop_path in Local."""
        key = self._normalize_pass_key(item.data(Qt.UserRole))
        if key is not None and key in self.rop_info:
            out_path = self.rop_info[key].get("output_corrected") or self.rop_info[key].get("output", "")
            if out_path:
                self._open_output_dir(out_path)

    def get_selected_rop_paths(self):
        """Get selected ROP paths from table. Deadline: returns list of (file_key, rop_path). Local: returns list of rop_path."""
        selected_indexes = self.passes_table.selectedIndexes()
        if not selected_indexes:
            return []
        pass_col = 1 if self.is_deadline_mode else 0
        seen = set()
        result = []
        for index in selected_indexes:
            row = index.row()
            item = self.passes_table.item(row, pass_col)
            if item:
                val = item.data(Qt.UserRole)
                if val is not None:
                    key = self._normalize_pass_key(val) if self.is_deadline_mode else val
                    if key not in seen:
                        seen.add(key)
                        result.append(key)
        return result

    @Slot()
    def on_resolution_edited(self):
        rop_paths = self.get_selected_rop_paths()
        if not rop_paths: return
        new_res = {"x": self.res_x_edit.text(), "y": self.res_y_edit.text()}
        for rop in rop_paths: self.resolution_overrides[rop] = new_res
    @Slot()
    def on_frange_edited(self):
        mode = self.frame_mode_combo.currentText()

        # FFR is locked to .hip values â€” do not record overrides from UI edits.
        if mode == "FFR":
            return

        if mode == "FML":
            try:
                s = int(self.f_start_edit.text())
                e = int(self.f_end_edit.text())
                # Use helper functions to calculate middle and step based on whether END frame is odd or even
                if e % 2 == 0:  # END frame is EVEN
                    mid, step = self._calculate_fml_even_end_frame(s, e)
                else:  # END frame is ODD
                    mid, step = self._calculate_fml_odd_end_frame(s, e)
                self.f_mid_edit.setText(str(mid))
                self.f_step_edit.setText(str(step))
            except ValueError:
                pass
        rop_paths = self.get_selected_rop_paths()
        if not rop_paths: return
        new_frange = {
            "start": self.f_start_edit.text(),
            "mid": self.f_mid_edit.text(),
            "end": self.f_end_edit.text(),
            "step": self.f_step_edit.text(),
            "mode": mode,
        }
        if mode == "Custom Frame Range":
            self._last_custom_range = {
                "start": self.f_start_edit.text(),
                "end": self.f_end_edit.text(),
                "step": self.f_step_edit.text() or "1",
            }
            # Track which fields were actually edited by the user
            try:
                if self._last_custom_range.get("start") != "":
                    self._custom_start_edited = True
                if self._last_custom_range.get("end") != "":
                    self._custom_end_edited = True
            except Exception:
                pass
        for rop in rop_paths: self.frange_overrides[rop] = new_frange
    @Slot()
    def on_threads_edited(self):
        rop_paths = self.get_selected_rop_paths()
        if not rop_paths: return
        for rop in rop_paths: self.threads_overrides[rop] = self.threads_edit.text()
    @Slot()
    def on_mblur_edited(self):
        rop_paths = self.get_selected_rop_paths()
        if not rop_paths: return
        for rop in rop_paths: self.mblur_overrides[rop] = self.motion_blur_combo.currentText()
    @Slot(str)
    def on_frame_mode_changed(self, text):
        # UI locking rules:
        # - FFR: lock all frame edits (start/mid/end/step) to prevent overrides
        # - FML: start/end editable, mid/step auto-calculated (locked)
        # - Custom Frame Range: start/end/step editable, mid locked (unused)
        if text == "FFR":
            for w in (self.f_start_edit, self.f_mid_edit, self.f_end_edit, self.f_step_edit):
                w.setEnabled(False)
            # In FFR mode, mid field is unused but keep it visible for consistent layout.
            self.f_mid_edit.show()
        elif text == "FML":
            self.f_start_edit.setEnabled(True)
            self.f_end_edit.setEnabled(True)
            self.f_mid_edit.setEnabled(False)   # preview only
            self.f_step_edit.setEnabled(False)  # auto
            try:
                s = int(self.f_start_edit.text())
                e = int(self.f_end_edit.text())
                if e % 2 == 0:
                    mid, step = self._calculate_fml_even_end_frame(s, e)
                else:
                    mid, step = self._calculate_fml_odd_end_frame(s, e)
                self.f_mid_edit.setText(str(mid))
                self.f_step_edit.setText(str(step))
            except ValueError:
                pass
        else:  # "Custom Frame Range"
            self.f_start_edit.setEnabled(True)
            self.f_end_edit.setEnabled(True)
            self.f_step_edit.setEnabled(True)
            # Custom mode does not use a mid frame at all â€“ hide the box entirely.
            self.f_mid_edit.setEnabled(False)
            self.f_mid_edit.setText("")
            self.f_mid_edit.hide()
            # Restore last custom values if available
            try:
                if self._last_custom_range.get("start"):
                    self.f_start_edit.setText(self._last_custom_range.get("start", ""))
                if self._last_custom_range.get("end"):
                    self.f_end_edit.setText(self._last_custom_range.get("end", ""))
                if self._last_custom_range.get("step"):
                    self.f_step_edit.setText(self._last_custom_range.get("step", "1"))
            except Exception:
                pass
        # Ensure mid field is visible again when leaving Custom mode
        if text in ("FFR", "FML"):
            self.f_mid_edit.show()

        rop_paths = self.get_selected_rop_paths()
        if not rop_paths: return
        new_frange = {"start": self.f_start_edit.text(), "mid": self.f_mid_edit.text(), "end": self.f_end_edit.text(), "step": self.f_step_edit.text(), "mode": text}
        for rop in rop_paths: self.frange_overrides[rop] = new_frange

    def toggle_log_panel(self):
        if not self.log_panel_widget:
            return
        is_visible = self.log_panel_widget.isVisible()
        if is_visible:
            if logger:
                logger.info("Analysis log panel hidden.")
            self.log_panel_widget.setVisible(False)
            self.log_toggle_btn.setText("Analysis Log")
            self.log_toggle_btn.setProperty("log_open", False)
            # 3.0: the button paints itself, so "on" is a GAIN, not a QSS
            # property. The property + repolish stay for anything else reading
            # them. DIVERGES FROM MONOLITH (3.0 UI overhaul).
            if hasattr(self.log_toggle_btn, "set_primary"):
                self.log_toggle_btn.set_primary(0.0)
            self.log_toggle_btn.style().unpolish(self.log_toggle_btn)
            self.log_toggle_btn.style().polish(self.log_toggle_btn)
            try:
                total_w = self.splitter.size().width()
                if total_w > 0:
                    self.splitter.setSizes([total_w, 0])
            except Exception:
                pass
        else:
            if logger:
                logger.info("Analysis log panel shown.")
            self.log_panel_widget.setVisible(True)
            self.log_toggle_btn.setText("Hide Analysis Log")
            self.log_toggle_btn.setProperty("log_open", True)
            if hasattr(self.log_toggle_btn, "set_primary"):
                self.log_toggle_btn.set_primary(1.0)
            self.log_toggle_btn.style().unpolish(self.log_toggle_btn)
            self.log_toggle_btn.style().polish(self.log_toggle_btn)
            try:
                total_w = self.splitter.size().width()
                if total_w > 0:
                    self.splitter.setSizes([int(total_w * 0.6), int(total_w * 0.4)])
            except Exception:
                pass
    @Slot()
    def on_reset_overrides_clicked(self):
        rop_paths = self.get_selected_rop_paths()
        if not rop_paths: return
        for rop in rop_paths:
            if rop in self.resolution_overrides: del self.resolution_overrides[rop]
            if rop in self.frange_overrides: del self.frange_overrides[rop]
            if rop in self.threads_overrides: del self.threads_overrides[rop]
            if rop in self.mblur_overrides: del self.mblur_overrides[rop]
        self.update_visuals_and_state()
    @Slot()
    def update_visuals_and_state(self, checkbox_changed=False):
        for widget in [self.res_x_edit, self.res_y_edit, self.f_start_edit, self.f_mid_edit, self.f_end_edit, self.f_step_edit, self.threads_edit, self.motion_blur_combo, self.frame_mode_combo]: widget.blockSignals(True)
        self.selected_passes.clear()
        pass_col = DL_COL_PASS if self.is_deadline_mode else LO_COL_PASS
        for i in range(self.passes_table.rowCount()):
            name_item = self.passes_table.item(i, pass_col)
            if name_item:
                row_key = self._normalize_pass_key(name_item.data(Qt.UserRole))  # must be hashable (tuple not list)
                if row_key is not None:
                    is_checked = name_item.checkState() == Qt.Checked
                    self.selected_passes[row_key] = is_checked
                    # HIGHLIGHT (Harshal, 2026-09-10): every cell is WHITE by
                    # default and goes tool-BLUE + BOLD the moment the pass is
                    # enabled OR the value is overridden (name / output / frame /
                    # resolution / priority). ONE helper shared with
                    # on_item_changed so the two paths cannot drift.
                    self._style_pass_name(name_item, is_checked)
                    self._style_pass_row(i, is_checked)
        rop_paths = self.get_selected_rop_paths()
        if not rop_paths:
            # No selection: clear numeric fields but DO NOT reset frame mode.
            # The frame mode combo reflects the last chosen mode and is the user's source of truth.
            for widget in [self.res_x_edit, self.res_y_edit, self.f_start_edit, self.f_mid_edit, self.f_end_edit, self.f_step_edit, self.threads_edit]:
                widget.setText("")
            self.motion_blur_combo.setCurrentIndex(0)
            self.f_mid_edit.setEnabled(False)
            self.f_step_edit.setEnabled(True)
        elif len(rop_paths) == 1:
            rop = rop_paths[0]; base_info = self.rop_info.get(rop, {})
            res = self.resolution_overrides.get(rop, base_info.get("resolution", {})); frange = self.frange_overrides.get(rop, base_info.get("frame_range", {}))
            threads = self.threads_overrides.get(rop, "0"); mblur = self.mblur_overrides.get(rop, "Default")
            # Log resolution data when displaying in UI (rop may be key (file_key, rop_path) in Deadline)
            if logger:
                rop_name = os.path.basename(rop[1]) if isinstance(rop, (tuple, list)) and len(rop) == 2 else os.path.basename(str(rop))
                logger.info(
                    f"[UI][RESOLUTION] rop={rop_name} | "
                    f"base_res={base_info.get('resolution', {})} | "
                    f"override_res={self.resolution_overrides.get(rop, {})} | "
                    f"final_res_x={res.get('x', 'N/A')} | final_res_y={res.get('y', 'N/A')}"
                )
            self.res_x_edit.setText(str(res.get('x', ''))); self.res_y_edit.setText(str(res.get('y', '')))
            # If in FFR mode, ALWAYS display the analyzed .hip values (no overrides).
            ui_mode = self.frame_mode_combo.currentText()
            base_fr = base_info.get("frame_range", {}) or {}
            if ui_mode == "FFR":
                self.f_start_edit.setText(str(base_fr.get("start", "")))
                self.f_mid_edit.setText("")  # unused in FFR
                self.f_end_edit.setText(str(base_fr.get("end", "")))
                self.f_step_edit.setText(str(base_fr.get("step", "")))
            elif ui_mode == "Custom Frame Range":
                # Keep user-entered values (do not overwrite with base/frange)
                if not self.f_start_edit.text().strip() and self._last_custom_range.get("start"):
                    self.f_start_edit.setText(self._last_custom_range.get("start", ""))
                if not self.f_end_edit.text().strip() and self._last_custom_range.get("end"):
                    self.f_end_edit.setText(self._last_custom_range.get("end", ""))
                if not self.f_step_edit.text().strip() and self._last_custom_range.get("step"):
                    self.f_step_edit.setText(self._last_custom_range.get("step", "1"))
            else:
                self.f_start_edit.setText(str(frange.get('start', ''))); self.f_mid_edit.setText(str(frange.get('mid', '')))
                self.f_end_edit.setText(str(frange.get('end', ''))); self.f_step_edit.setText(str(frange.get('step', '')))
            self.threads_edit.setText(threads); self.motion_blur_combo.setCurrentText(mblur)
            # If user is in Custom Frame Range, do NOT override their mode on selection changes.
            if ui_mode != "Custom Frame Range":
                mode = frange.get('mode', 'FFR') or "FFR"
                if mode not in ("FFR", "FML", "Custom Frame Range"):
                    mode = "FFR"
                self.frame_mode_combo.setCurrentText(mode)
                # Apply locking based on mode (keeps UI consistent when switching selection)
                self.on_frame_mode_changed(mode)
        else:
            # Multiple passes selected:
            # Show common values where they match; otherwise leave fields blank (no 'Mixed Values' text).
            def get_values(rop_path):
                base = self.rop_info.get(rop_path, {})
                res_v = self.resolution_overrides.get(rop_path, base.get("resolution", {}))
                fr_v = self.frange_overrides.get(rop_path, base.get("frame_range", {}))
                th_v = self.threads_overrides.get(rop_path, "0")
                mb_v = self.mblur_overrides.get(rop_path, "Default")
                return res_v, fr_v, th_v, mb_v

            first_res, first_fr, first_threads, first_mblur = get_values(rop_paths[0])

            def common_or_blank(getter):
                ref = str(getter(first_res, first_fr, first_threads, first_mblur))
                for rp in rop_paths[1:]:
                    r, f, t, m = get_values(rp)
                    val = str(getter(r, f, t, m))
                    if val != ref:
                        return ""
                return ref

            # Resolution
            self.res_x_edit.setText(common_or_blank(lambda r, f, t, m: r.get("x", "")))
            self.res_y_edit.setText(common_or_blank(lambda r, f, t, m: r.get("y", "")))

            # Frame range
            self.f_start_edit.setText(common_or_blank(lambda r, f, t, m: f.get("start", "")))
            self.f_mid_edit.setText(common_or_blank(lambda r, f, t, m: f.get("mid", "")))
            self.f_end_edit.setText(common_or_blank(lambda r, f, t, m: f.get("end", "")))
            self.f_step_edit.setText(common_or_blank(lambda r, f, t, m: f.get("step", "")))

            # Threads
            self.threads_edit.setText(common_or_blank(lambda r, f, t, m: t))

            # Frame mode (FFR/FML)
            common_mode = common_or_blank(lambda r, f, t, m: f.get("mode", "FFR"))
            effective_mode = common_mode if common_mode else "FFR"
            self.frame_mode_combo.setCurrentText(effective_mode)

            if effective_mode == "FFR":
                self.f_mid_edit.setEnabled(False)
                self.f_step_edit.setEnabled(True)
            else:  # FML
                self.f_mid_edit.setEnabled(False)
                self.f_step_edit.setEnabled(False)

        for widget in [self.res_x_edit, self.res_y_edit, self.f_start_edit, self.f_mid_edit, self.f_end_edit, self.f_step_edit, self.threads_edit, self.motion_blur_combo, self.frame_mode_combo]: widget.blockSignals(False)
        self.update_status_label()
        # "All" button lit only when every filtered pass is on (Harshal 2026-09-10).
        self._refresh_select_all_btn()
        # Keep the bottom Submission Overview panel in step with the enabled set.
        self._refresh_overview_panel()
    def _pass_rows_matching_filter(self):
        """Every checkable pass row the current filter admits, as (row, item).

        SHARES `on_filter_changed`'s match rule deliberately: "All" has to mean
        the passes the artist can actually SEE listed, not some other set that
        happened to be easier to compute. If the filter rule changes, this
        follows it.

        COLLAPSE IS NOT A FILTER HERE. A ticked pass inside a folded scene still
        submits -- that is long-standing behaviour with a test guarding it -- so
        folding a scene must not quietly exclude its passes from "All" either.
        """
        f = (self.filter_edit.text() or "").lower()
        pass_col = 1 if self.is_deadline_mode else 0
        hip_col = 0 if self.is_deadline_mode else -1
        out = []
        for i in range(self.passes_table.rowCount()):
            it = self.passes_table.item(i, pass_col)
            if it is None or not (it.flags() & Qt.ItemIsUserCheckable):
                continue
            match = f in it.text().lower()
            if not match and hip_col >= 0:
                hip_item = self.passes_table.item(i, hip_col)
                if hip_item:
                    match = f in hip_item.text().lower()
            if match:
                out.append((i, it))
        return out

    def _set_all_passes(self, checked):
        """Tick / untick every pass the filter admits (Harshal's Q1 pick).

        Writes through the MODEL, one `setCheckState` per row, and deliberately
        does NOT block signals: `on_item_changed` is what keeps
        `selected_passes` and the Local-mode STATUS column in step, and
        silencing it to save a few dozen no-op refreshes would mean
        reimplementing both here. Pass counts are in the tens; correctness is
        worth more than the microseconds.
        """
        state = Qt.Checked if checked else Qt.Unchecked
        rows = self._pass_rows_matching_filter()
        if not rows:
            return
        # on_item_changed now does a LIVE count/panel refresh on every toggle.
        # Suspend it across the bulk loop so All/None refreshes ONCE (below) via
        # update_visuals_and_state, not once per pass.
        self._suspend_live_refresh = True
        try:
            for _i, it in rows:
                if it.checkState() != state:
                    it.setCheckState(state)
        finally:
            self._suspend_live_refresh = False
        # A programmatic setCheckState does NOT fire itemSelectionChanged, which
        # is what normally drives this refresh -- a real click only refreshes
        # because clicking a checkbox also selects the row.
        self.update_visuals_and_state()

    def _refresh_select_all_btn(self):
        """Light the 'All' button only when EVERY filter-matching pass is ticked
        (and there is at least one), else keep it quiet. So it reads as active
        after 'All' is pressed / the last pass is ticked, and inactive otherwise
        (Harshal 2026-09-10). One definition, called from _set_all_passes and
        update_visuals_and_state so the two cannot drift."""
        btn = getattr(self, "select_all_btn", None)
        if btn is None or not hasattr(btn, "set_primary"):
            return
        rows = self._pass_rows_matching_filter()
        all_on = bool(rows) and all(it.checkState() == Qt.Checked for _i, it in rows)
        btn.set_primary(1.0 if all_on else 0.0)

    def _target_pass_rows(self, clicked_row):
        """The rows a right-click action should apply to (Harshal 2026-09-10:
        a frame-range mode or a resolution scale chosen on one of several
        SELECTED rows applies to ALL of them, not just the clicked one).

        If the clicked row is part of a multi-row selection, returns every
        SELECTED pass row as (row, key); otherwise just the clicked row. Hip-band
        header rows (not checkable) are excluded -- only real pass rows."""
        pass_col = DL_COL_PASS if self.is_deadline_mode else LO_COL_PASS

        def _key_of(r):
            it = self.passes_table.item(r, pass_col)
            if it is None or not (it.flags() & Qt.ItemIsUserCheckable):
                return None
            return self._normalize_pass_key(it.data(Qt.UserRole))

        sel_rows = set(ix.row() for ix in self.passes_table.selectedIndexes())
        if clicked_row in sel_rows and len(sel_rows) > 1:
            out = [(r, _key_of(r)) for r in sorted(sel_rows)]
            out = [(r, k) for r, k in out if k is not None]
            if len(out) > 1:
                return out
        k = _key_of(clicked_row)
        return [(clicked_row, k)] if k is not None else []

    def _pass_key_at(self, r):
        """Normalized pass key for row r, or None if it is not a real pass row."""
        pc = DL_COL_PASS if self.is_deadline_mode else LO_COL_PASS
        it = self.passes_table.item(r, pc)
        if it is None or not (it.flags() & Qt.ItemIsUserCheckable):
            return None
        return self._normalize_pass_key(it.data(Qt.UserRole))

    def _copyable_col_kind(self, c):
        """The copy/paste KIND of a column, or None if it is not copyable
        (Harshal 2026-09-10, Excel-like copy/paste). 'res' and 'frame' are
        special (parsed / mode-applied); 'text' is a plain editable item cell
        (Priority / Chunk) whose on_item_changed already stores the override."""
        if self.is_deadline_mode:
            return {DL_COL_RES: 'res', DL_COL_FRAME: 'frame',
                    DL_COL_PRIORITY: 'text', DL_COL_CHUNK: 'text'}.get(c)
        return {LO_COL_RES: 'res', LO_COL_FRAME: 'frame'}.get(c)

    def _copy_cell(self):
        """Ctrl+C: copy the CURRENT cell's value so it can be pasted onto other
        selected rows (Harshal 2026-09-10, 'just like excel'). Works on the
        Resolution / Frame Range / Priority / Chunk columns. Also mirrors the
        text to the system clipboard so it reads out like a spreadsheet."""
        tbl = self.passes_table
        r, c = tbl.currentRow(), tbl.currentColumn()
        kind = self._copyable_col_kind(c)
        if kind is None or r < 0:
            return
        it = tbl.item(r, c)
        if kind == 'frame':
            key = self._pass_key_at(r)
            if key is None:
                return
            fr = self.frange_overrides.get(key, (self.rop_info.get(key, {}) or {}).get('frame_range', {}))
            self._cell_clip = {'col': c, 'kind': 'frame', 'frange': dict(fr)}
            _txt = it.text() if it else ''
        else:
            if it is None:
                return
            _txt = it.text()
            self._cell_clip = {'col': c, 'kind': kind, 'text': _txt}
        try:
            from PySide6.QtWidgets import QApplication as _QA
            _QA.clipboard().setText(_txt)
        except Exception:
            pass

    def _paste_cell(self):
        """Ctrl+V: paste the copied cell value onto every SELECTED row in the
        copied column (or the current row if nothing is selected). Resolution and
        Priority/Chunk go through the cells' own edit handlers (so an override is
        stored exactly as if typed); a Frame Range paste re-applies the copied
        MODE (with any LOF list / CFR range) to each target."""
        clip = getattr(self, '_cell_clip', None)
        if not clip:
            return
        tbl = self.passes_table
        c = clip['col']
        rows = sorted(set(ix.row() for ix in tbl.selectedIndexes()))
        if not rows and tbl.currentRow() >= 0:
            rows = [tbl.currentRow()]
        if not rows:
            return
        if clip['kind'] == 'frame':
            fr = clip['frange']
            mode = str(fr.get('mode', 'FFR'))
            lof = fr.get('frame_list')
            custom = None
            if mode == 'Custom Frame Range':
                custom = (fr.get('start'), fr.get('end'), fr.get('step'))
            tgt = [(r, self._pass_key_at(r)) for r in rows]
            tgt = [(r, k) for r, k in tgt if k is not None]
            if tgt:
                self._apply_frange_mode_to_rows(tgt, mode, lof, custom)
        else:
            # 'res' and 'text' are editable items: setText triggers their own
            # on_item_changed handler, which stores the override the same way a
            # manual edit would (so pasting a value equal to the pass's own
            # analyzed value correctly stores NO override).
            _txt = clip.get('text', '')
            for r in rows:
                it = tbl.item(r, c)
                if it is None or not (it.flags() & Qt.ItemIsEditable):
                    continue
                if clip['kind'] == 'res' and it.data(Qt.UserRole + 1) != 'PASS_RES':
                    continue
                it.setText(_txt)
        self._refresh_overview_panel()

    def _apply_frange_mode_to_rows(self, targets, mode, lof_frame_list=None, custom_range=None):
        """Apply a frame-range MODE to every (row, key) in `targets` (Harshal
        2026-09-10, multi-row apply). Each row keeps its OWN start/end (FML mid,
        FFR bounds differ per pass); the LOF list and CFR range are the shared
        values entered once. Updates frange_overrides + the Frame Range cell
        text/colour, then refreshes the overview panel. A real method (not a menu
        closure) so it is directly testable."""
        fr_col = DL_COL_FRAME if self.is_deadline_mode else LO_COL_FRAME
        for r, k in targets:
            _rfr = self.frange_overrides.get(k, (self.rop_info.get(k, {}) or {}).get("frame_range", {}))
            _rs = int(_rfr.get('start', 1)); _re = int(_rfr.get('end', _rs))
            if mode == 'FML':
                if (_re % 2) == 0:
                    mid, step = self._calculate_fml_even_end_frame(_rs, _re)
                else:
                    mid, step = self._calculate_fml_odd_end_frame(_rs, _re)
                new_fr = {**_rfr, 'mode': 'FML', 'mid': mid, 'step': step}
                display = f"{_rs},{mid},{_re}  [FML]"
            elif mode == 'LOF':
                new_fr = {**_rfr, 'mode': 'LOF', 'frame_list': lof_frame_list}
                display = f"{lof_frame_list}  [LOF]"
            elif mode == 'Custom Frame Range':
                _cs, _ce, _cst = custom_range
                new_fr = {**_rfr, 'mode': 'Custom Frame Range',
                          'start': str(_cs), 'end': str(_ce), 'step': str(_cst)}
                display = f"{_cs}-{_ce}  [CFR]" if _cst == 1 else f"{_cs}-{_ce}x{_cst}  [CFR]"
            else:  # FFR
                new_fr = {**_rfr, 'mode': 'FFR'}
                display = f"{_rs}-{_re}  [FFR]"
            self.frange_overrides[k] = new_fr
            fr_item = self.passes_table.item(r, fr_col)
            if fr_item:
                self.passes_table.blockSignals(True)
                fr_item.setText(display)
                _on = bool(self.selected_passes.get(self._normalize_pass_key(k)))
                # active when enabled OR a non-default mode (FML/LOF/CFR).
                self._apply_active_item_style(fr_item, _on or mode != 'FFR')
                fr_item.setToolTip(display)
                self.passes_table.blockSignals(False)
        self._refresh_overview_panel()

    def _apply_res_scale_to_rows(self, targets, divisor):
        """Half / Quarter resolution for every (row, key) in `targets`, computed
        from each pass's ANALYZED resolution (deterministic -- Half is always
        analyzed/2, Quarter analyzed/4, not compounding). Stores an override and
        updates the Resolution cell. A real method so it is directly testable."""
        res_col = DL_COL_RES if self.is_deadline_mode else LO_COL_RES
        for r, k in targets:
            _base = (self.rop_info.get(k, {}) or {}).get("resolution", {})
            try:
                _bx = int(_base.get('x')); _by = int(_base.get('y'))
            except (TypeError, ValueError):
                continue
            _nx = max(1, _bx // divisor); _ny = max(1, _by // divisor)
            self.resolution_overrides[k] = {'x': _nx, 'y': _ny}
            it = self.passes_table.item(r, res_col)
            if it:
                self.passes_table.blockSignals(True)
                it.setText(self._res_display_text({'x': _nx, 'y': _ny}))
                self._apply_active_item_style(it, True)   # override -> active
                self.passes_table.blockSignals(False)
        self._refresh_overview_panel()

    def _apply_res_full_to_rows(self, targets):
        """Restore each target pass's Resolution to its ANALYZED (full) value and
        CLEAR any override (Harshal 2026-09-10: 'Full' alongside Half / Quarter).
        With no override the cell is 'active' only if the pass itself is enabled."""
        res_col = DL_COL_RES if self.is_deadline_mode else LO_COL_RES
        for r, k in targets:
            self.resolution_overrides.pop(k, None)
            _base = (self.rop_info.get(k, {}) or {}).get("resolution", {})
            it = self.passes_table.item(r, res_col)
            if it:
                self.passes_table.blockSignals(True)
                it.setText(self._res_display_text(_base))
                _on = bool(self.selected_passes.get(self._normalize_pass_key(k)))
                self._apply_active_item_style(it, _on)
                self.passes_table.blockSignals(False)
        self._refresh_overview_panel()

    def _refresh_overview_panel(self):
        """Recompute the bottom Submission Overview panel from the ENABLED passes
        and push it to the panel widget. No-op until the panel is built, and
        always defensive -- a cosmetic summary must never break a refresh."""
        panel = getattr(self, "overview_panel", None)
        if panel is None:
            return
        try:
            panel.set_data(self._compute_submission_overview())
        except Exception:
            if logger:
                logger.exception("overview panel refresh failed")

    def _on_main_tab_changed(self, idx):
        """The developer credit is ONE window-bottom label shown on BOTH tabs, so
        it never shifts when switching (Harshal 2026-09-10: no jerk/shift between
        Analyze and Render Passes). The Submission Overview panel deliberately does
        NOT draw its own credit any more. Refresh the panel on entry."""
        try:
            if getattr(self, "credit_label", None) is not None:
                self.credit_label.setVisible(True)
        except Exception:
            pass
        if idx == 1:
            self._refresh_overview_panel()

    def _pass_frame_count(self, fr):
        """Number of frames a pass renders, from its effective frame range dict."""
        try:
            mode = str((fr or {}).get('mode', 'FFR'))
            s = int(fr.get('start', 1)); e = int(fr.get('end', s))
            if mode == 'FML':
                return 3
            if mode == 'LOF':
                _fl = str(fr.get('frame_list', '') or '').strip()
                return len([x for x in _fl.replace(' ', '').split(',') if x]) or (e - s + 1)
            st = int(fr.get('step', 1) or 1) if mode == 'Custom Frame Range' else 1
            st = max(1, st)
            return max(1, (e - s) // st + 1)
        except Exception:
            return 0

    def _compute_submission_overview(self):
        """The live Submission Overview data, computed from the ENABLED passes
        ONLY (Harshal 2026-09-10: show counts/details for passes toggled ON;
        leave the OFF ones out). Returns the dict the panel draws. When nothing is
        enabled, the stats read 0 / - with a hint so the panel is never blank."""
        enabled = [k for k, on in (self.selected_passes or {}).items() if on]
        n = len(enabled)

        def _info(k):
            return self.rop_info.get(k, {}) or {}

        # renderers among enabled
        rm = kar = 0
        for k in enabled:
            r = _info(k).get("renderer") or {}
            fam = (r.get("settings_family") or r.get("current_family")
                   or (_info(k).get("settings_source") or {}).get("family"))
            if fam == "karma":
                kar += 1
            else:
                rm += 1  # renderman / zebu / unknown

        # resolution set among enabled
        res_set = []
        for k in enabled:
            r = self.resolution_overrides.get(k) or _info(k).get("resolution", {})
            rx, ry = (r or {}).get("x"), (r or {}).get("y")
            if rx and ry:
                pair = (int(rx), int(ry))
                if pair not in res_set:
                    res_set.append(pair)
        if not res_set:
            res_txt = "-"
        elif len(res_set) == 1:
            res_txt = "%d x %d" % res_set[0]
        else:
            res_txt = "Mixed"

        # frame range + total frames among enabled
        scene = getattr(self, "_scene_frame_range", {}) or {}
        scene_key = (scene.get("start"), scene.get("end"))
        fr_disp = []
        total_frames = 0
        differs = False
        for k in enabled:
            fr = self.frange_overrides.get(k, _info(k).get("frame_range", {}))
            total_frames += self._pass_frame_count(fr)
            s, e = fr.get("start"), fr.get("end")
            disp = "%s-%s" % (s, e)
            if disp not in fr_disp:
                fr_disp.append(disp)
            if scene_key != (None, None) and (s, e) != scene_key:
                differs = True
        fr_txt = fr_disp[0] if len(fr_disp) == 1 else ("Mixed" if fr_disp else "-")

        # denoise ON among enabled
        dn = sum(1 for k in enabled if self._denoise_on(k))

        # render pool (deadline only)
        pool_txt, pool_role = "n/a", "dim"
        no_pool = False
        if self.is_deadline_mode:
            hips = set()
            for k in enabled:
                _src = _info(k).get("source_file", "") or ""
                hips.add(os.path.basename(_src) if _src else "")
            no_pool = any(self._hip_has_no_pool(h) for h in hips) if hips else True
            if no_pool:
                pool_txt, pool_role = "None", "red"
            else:
                _globals = [nm for nm, cb in getattr(self, 'dl_pool_checkboxes', {}).items() if cb.isChecked()]
                pool_txt, pool_role = (", ".join(_globals) if _globals else "Set"), "white"

        # priority / chunk (defaults; per-pass/hip overrides vary)
        _prio = self.config.get("priority", DEFAULT_DEADLINE_PRIORITY)
        _chunk = self.config.get("chunk_size", 1)

        stats = [
            ("ENABLED PASSES", str(n), "blue"),
            ("RENDERERS", ("%d RM %s %d Karma" % (rm, "·", kar)) if n else "-", "white"),
            ("RESOLUTION", res_txt, "white"),
            ("FRAME RANGE", fr_txt, "orange" if differs else "white"),
            ("TOTAL FRAMES", str(total_frames) if n else "0", "blue"),
            ("DENOISE", ("%d on" % dn) if n else "-", "white"),
        ]
        if self.is_deadline_mode:
            stats.append(("RENDER POOL", pool_txt, pool_role))
            stats.append(("PRIO / CHUNK", "%s / %s" % (_prio, _chunk), "white"))

        # warnings, scoped to the enabled passes
        warnings = []
        if n == 0:
            warnings.append("Enable passes to build a submission")
        else:
            _missing = sum(1 for k in enabled
                           if _info(k).get("output_unresolved")
                           or not str(_info(k).get("output", "") or "").strip())
            if _missing:
                warnings.append("%d pass%s have no render settings"
                                % (_missing, "" if _missing == 1 else "es"))
            if self.is_deadline_mode and no_pool:
                warnings.append("no render pool selected")
            if differs:
                warnings.append("frame range differs from scene")

        return {
            "stats": stats,
            "warnings": warnings,
            "count": "%d pass%s selected" % (n, "" if n == 1 else "es"),
            "credit": "Harshal Raval",
        }

    @Slot(str)
    def on_filter_changed(self, text):
        f = text.lower()
        pass_col = 1 if self.is_deadline_mode else 0
        hip_col = 0 if self.is_deadline_mode else -1  # only Deadline has Hip File column
        for i in range(self.passes_table.rowCount()):
            pass_item = self.passes_table.item(i, pass_col)
            match = pass_item and f in pass_item.text().lower() if pass_item else False
            if not match and hip_col >= 0:
                hip_item = self.passes_table.item(i, hip_col)
                if hip_item:
                    match = f in hip_item.text().lower()
            if pass_item:
                self.passes_table.setRowHidden(i, not match)
        # Filter cleared -> restore per-hip fold state (filtering only reveals
        # matches; it never mutates self._hip_collapsed, so user intent persists).
        if not f:
            self._apply_all_collapse_states()
    def update_status_label(self):
        c = sum(self.selected_passes.values()); self.pass_status_label.setText(f"{c} pass{'es' if c!=1 else ''} selected.")
        # Cheap (it walks the few band rows and no-ops when nothing changed) and
        # it is the one place reached after every interaction that can alter the
        # GLOBAL pool checkboxes, which the per-hip dropdown's own refresh
        # cannot see.
        self._refresh_pool_warnings()
    @Slot()
    def on_clear_requested(self): self.drop_area.clear_file_visuals(); self.on_file_cleared()
    @Slot()
    def on_file_cleared(self, clear_logs=True):
        if clear_logs: self.log_console.clear()
        self.hip_file_path=None; self.rop_info.clear()
        self.populate_pass_list(None); self.update_visuals_and_state(); self.passes_table.setEnabled(False)
        if not self.is_deadline_mode and hasattr(self, "main_tabs"):
            # Back to the Analyze (drop) tab when the file is cleared
            try:
                self.main_tabs.setCurrentIndex(0)
            except Exception:
                pass
        if self.is_deadline_mode:
            self._update_analyze_view_state()
    def _reset_launch_button(self):
        # Only reset if not currently rendering
        if not self.is_rendering:
            self.launch_button.setText("Launch Render")
            self.launch_button.setEnabled(True)
            try: self.launch_button.clicked.disconnect()
            except RuntimeError: pass
            self.launch_button.clicked.connect(self.start_render)
        else:
            # Queue active: cancellation lives in the render window's Cancel button;
            # a clickable Launch here would re-enter start_render mid-queue.
            self.launch_button.setText("Rendering...")
            self.launch_button.setEnabled(False)
    @Slot()
    def open_settings_dialog(self):
        if logger:
            logger.info("Opening settings dialog.")
        dialog = ConfigDialog(self.config, self)
        if dialog.exec(): self.config = dialog.get_config_data(); self.save_config()
    
    def on_render_mode_changed(self, mode):
        """Handle render mode selection change (only for Deadline mode UI)."""
        # This method is only relevant in Deadline mode
        # In Local mode, there's no mode selection combo
        if not self.is_deadline_mode:
            return
        if logger:
            logger.info(f"Render mode changed to: {mode}")
        
        is_deadline = (mode == "Submit to Deadline")
        # deadline_config_button / deadline_monitor_widget are parentless (no layout):
        # making them visible would spawn stray top-level popup windows.
        self.deadline_config_button.setVisible(False)
        self.deadline_monitor_widget.setVisible(False)
        self.start_analyzing_button.setEnabled(is_deadline)
        
        # Both Deadline and Local modes now use passes_table
        # Ensure table is visible
        if hasattr(self, 'passes_table'):
            self.passes_table.show()
        if hasattr(self, 'passes_tree'):
            self.passes_tree.hide()
        if not is_deadline:
            # Clear multi-file data when switching to Local mode
            self.analysis_queue.clear()
            self.analyzed_files.clear()
            self.file_to_passes.clear()
        
        if is_deadline and not deadline_available(self.config):
            QMessageBox.warning(self, "Deadline Not Available",
                              "Deadline is not installed or not found in the system.\n"
                              "Please ensure Deadline is properly installed.")
            self.render_mode_combo.setCurrentText("Local Render")
    
    def open_deadline_config_dialog(self):
        """Open Deadline configuration dialog."""
        dialog = DeadlineConfigDialog(self.config, self)
        if dialog.exec():
            if 'deadline' not in self.config:
                self.config['deadline'] = {}
            self.config['deadline'].update(dialog.get_config())
            self.save_config()
            self.update_log_console("[SYS] Deadline configuration saved", True)
            # Refresh inline summary group so the newly-saved values are visible
            if getattr(self, "is_deadline_mode", False):
                try:
                    self._refresh_deadline_summary_from_config()
                except Exception:
                    pass
    @Slot(object)
    def store_active_process(self, process): self.active_render_process = process
    def force_kill_render_process(self):
        if self.active_render_process and self.active_render_process.poll() is None:
            self.update_log_console(f"[WARN] Force killing render process PID: {self.active_render_process.pid}")
            try:
                subprocess.run(
                    ['taskkill', '/F', '/PID', str(self.active_render_process.pid), '/T'],
                    check=True,
                    capture_output=True,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    startupinfo=_hidden_startupinfo()
                )
                self.update_log_console("[OK] Process killed via taskkill")
            except Exception as e:
                self.update_log_console(f"[WARN] taskkill failed: {e}. Trying process.kill()")
                try: self.active_render_process.kill(); self.update_log_console("[OK] Process killed via fallback")
                except Exception as kill_e: self.update_log_console(f"[ERR] Fallback kill failed: {kill_e}")
            finally: self.active_render_process = None
    @Slot()
    def cancel_render(self):
        # Mark rendering as stopping
        self.is_rendering = False
        self.launch_button.setEnabled(False)
        self.launch_button.setText("Cancelling...")
        if self.render_worker: self.render_worker.stop()
        self.force_kill_render_process()
    @Slot()
    def on_render_finished(self):
        # Mark rendering as finished
        self.is_rendering = False
        # Clear live status label
        if hasattr(self, "render_status_label"):
            self.render_status_label.setText("")
        self.active_render_process = None; self._child_proc = None
        if self.render_thread: self.render_thread.quit(); self.render_thread.deleteLater(); self.render_thread = None
        # Restore system settings after rendering completes
        if self.render_worker and hasattr(self.render_worker, '_restore_system_settings'):
            self.render_worker._restore_system_settings()
        self.render_worker = None
        self._reset_launch_button()
        self.update_log_console("[DONE] Render finished")
    @Slot(str)
    def on_render_error(self, msg): QMessageBox.critical(self,"Render Error",f"Error:\n\n{msg}"); self.on_render_finished()

    def _get_or_create_job_window(self, pass_name: str, all_passes: list = None) -> RenderJobWindow:
        pass_name = str(pass_name or "").strip()
        if not pass_name:
            pass_name = "UnknownPass"
        w = self.job_windows.get(pass_name)
        if w is None:
            w = RenderJobWindow(pass_name, all_passes=all_passes, parent=self)
            # Inherit tool theme styling
            try:
                w.setStyleSheet(self.styleSheet())
            except Exception:
                pass
            self.job_windows[pass_name] = w
        if not w.isVisible():
            w.show()
        w.raise_()
        w.activateWindow()
        return w

    def _set_active_job_pass(self, pass_name: str):
        pass_name = str(pass_name or "").strip()
        if not pass_name:
            return
        self._active_job_pass = pass_name
        # Ensure the window exists and is visible
        try:
            self._get_or_create_job_window(pass_name)
        except Exception:
            pass

    def _active_job_window(self):
        if self._active_job_pass and self._active_job_pass in self.job_windows:
            return self.job_windows[self._active_job_pass]
        return None

    # â”€â”€ Analyze-tab log simplification helpers (Feature B) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def _is_technical_log_line(self, level, body, low):
        """True if this log line is raw hython/inspector/bake/JSON noise that should be
        hidden from the friendly Analyze view (kept only in the on-disk analysis log).
        Deliberately scoped to analyze/raw-passthrough markers -- NOT render/[DRV] lines."""
        _b = str(body or "").lower()
        for marker in ("[analyze][out]", "[analyze][debug]", "[analyze][warn]",
                       "[analyze][err]", "[analyze][version]", "[bake_fr]"):
            if marker in _b:
                return True
        # Raw JSON dumps (marker-prefixed or a bare {...} object line).
        if "___json___" in _b:
            return True
        _bs = str(body or "").strip()
        if _bs.startswith("{") and (_bs.endswith("}") or '"success"' in _bs or '"rops"' in _bs):
            return True
        return False

    def _translate_analysis_error(self, raw_line):
        """Map a raw hython/inspector passthrough line to a short, artist-readable
        message, or None if it is not a recognized error/warning. Lets raw stack traces
        stay hidden while the artist still sees WHAT went wrong."""
        if not raw_line:
            return None
        low = str(raw_line).lower()
        # (a) Houdini install for this scene's saved version missing on this machine.
        if ("no licenses could be found" in low
                or ("license" in low and ("could not" in low or "not found" in low))):
            return "Houdini could not get a license to analyze this scene (see the analysis log file)."
        if ("houdini" in low and ("not found" in low or "could not" in low or "no such" in low)
                and ("install" in low or "version" in low or "hython" in low)):
            return "Houdini for this scene's saved version was not found on this machine (see the analysis log file)."
        # (b) RenderMan path not found.
        if "renderman" in low and ("not found" in low or "no such" in low
                                   or "does not exist" in low or "missing" in low):
            return "RenderMan path was not found -- check the RenderMan path in Settings."
        # (c) No frame range detected in job info (defaulted).
        if ("frame range" in low or "framerange" in low) and ("default" in low or "not " in low):
            return "No frame range detected in the scene -- a default was used (see the Frame Range column)."
        # (d) Mastersublayer / render-settings node not found.
        if (("mastersublayer" in low or "render settings" in low or "rendersettings" in low)
                and ("not found" in low or "missing" in low)):
            return "A render-settings node was not found in this scene (see the analysis log file)."
        # (e) Resolution defaulted / fallback used.
        if "resolution" in low and ("default" in low or "fallback" in low):
            return "Resolution could not be read from the scene -- a default was used (see the Resolution column)."
        # Inspector produced no usable data.
        if "did not return json" in low or "no valid analysis data" in low:
            return "The scene could not be analyzed (see the analysis log file)."
        return None

    def _append_log_html(self, html):
        """Append a timestamped RAW-HTML line to the log (bypasses the escaping in
        update_log_console) so the friendly summary can use bold/aqua inline spans.
        Honors the per-job-window log suppression flag like update_log_console."""
        if getattr(self, "_suppress_main_logs", False):
            return
        try:
            ts = datetime.now().strftime("%H:%M:%S")
            self.log_console.append(f'<span style="color:#888;">[{ts}]</span> {html}')
        except Exception:
            pass

    def _summary_html(self, label, value, suffix=None, muted_value=False, suffix_accent=False):
        """Build one friendly summary line's HTML: 'Label: VALUE  suffix'. VALUE is bold
        + aqua (the highlighted field) unless muted_value; suffix is muted unless
        suffix_accent (used for the aqua 'version: vNNN' tag)."""
        t = DESIGN_TOKENS
        aqua = t['accent_primary']
        val_color = t['text_muted'] if muted_value else aqua
        val_weight = "400" if muted_value else "800"
        val_size = "12px" if muted_value else "14px"
        html = (f'<span style="color:{t["text_secondary"]}; font-size:13px;">{escape(str(label))}: </span>'
                f'<span style="color:{val_color}; font-weight:{val_weight}; font-size:{val_size};">{escape(str(value))}</span>')
        if suffix:
            if suffix_accent:
                html += f' <span style="color:{aqua}; font-weight:700; font-size:12px;">{escape(str(suffix))}</span>'
            else:
                html += f' <span style="color:{t["text_muted"]}; font-size:12px;">{escape(str(suffix))}</span>'
        return html

    def _extract_version_token(self, path):
        """Return a 'vNNN' version token from a path (e.g. .../v003/...), or None.
        Matches a 'v' + 2-4 digits not embedded in a longer word/number."""
        try:
            m = re.search(r'(?<![A-Za-z0-9])[vV](\d{2,4})(?![0-9])', str(path))
            if m:
                return "v" + m.group(1)
        except Exception:
            pass
        return None

    def _first_scene_resolution(self, rops):
        """Best-effort scene resolution for the summary: the first pass with a WxH, or
        'varies per pass' if passes disagree, or None if none report a resolution."""
        seen = []
        for p in rops or []:
            r = p.get("resolution", {}) if isinstance(p, dict) else {}
            rx = str(r.get("x", "") or "").strip()
            ry = str(r.get("y", "") or "").strip()
            if rx and ry:
                pair = f"{rx} x {ry}"
                if pair not in seen:
                    seen.append(pair)
        if not seen:
            return None
        if len(seen) == 1:
            return seen[0]
        return f"{seen[0]} (varies per pass)"

    def _detected_renderer(self, zr_info, rm_info, kr_info):
        """Name the render-settings node(s) the scene uses, for the friendly summary."""
        found = []
        if zr_info and zr_info.get("found"):
            found.append("Zebu")
        if kr_info and kr_info.get("found"):
            found.append("Karma")
        if rm_info and rm_info.get("found"):
            found.append("RenderMan")
        return " + ".join(found) if found else None

    # -- Analysis log: the clean per-shot block (Harshal 2026-09-09 overhaul) --
    def _log_raw(self, html):
        """Append raw HTML to the analysis log WITHOUT a timestamp prefix, so the
        per-shot block reads as a document, not a console dump. Honors the per-job
        suppression flag like _append_log_html."""
        if getattr(self, "_suppress_main_logs", False):
            return
        try:
            self.log_console.append(html)
        except Exception:
            pass

    @staticmethod
    def _short_hda_type(t):
        """'ns::Name::ver' -> 'Name'; a plain type name is returned unchanged."""
        t = str(t or "")
        if not t:
            return ""
        parts = t.split("::")
        if len(parts) >= 2 and re.match(r'^[0-9]', parts[-1]):
            parts = parts[:-1]
        return parts[-1] if parts else t

    def _pass_renderer_label(self, p):
        """Which RENDERER a pass uses, for the log: RenderMan (incl. Zebu) or Karma."""
        r = p.get("renderer") or {}
        fam = r.get("settings_family") or r.get("current_family")
        if not fam:
            fam = (p.get("settings_source") or {}).get("family")
        return {"karma": "Karma", "renderman": "RenderMan", "zebu": "RenderMan"}.get(
            fam, (str(fam).title() if fam else "unknown"))

    def _pass_settings_label(self, p):
        """The render-settings NODE feeding a pass, e.g. 'ZebuFX.RenderSettings15',
        'beauty_fx_debris_010 (ZebuFX.RenderPass)', or 'karmarendersettings'."""
        ss = p.get("settings_source") or {}
        name = ss.get("name") or ""
        short_t = self._short_hda_type(ss.get("type"))
        if name and short_t and short_t.lower() not in name.lower():
            return "%s (%s)" % (name, short_t)
        return name or short_t or "(none)"

    @staticmethod
    def _elide_left(path, keep=78):
        p = str(path or "")
        return p if len(p) <= keep else "..." + p[-(keep - 3):]

    def _analysis_issues(self, data):
        """Compute the ISSUES list for a shot. Returns [(severity, message), ...]
        where severity is 'error' (breaks/blocks a render) or 'warn' (check this).
        Covers, per Harshal 2026-09-09: missing render ROP, render settings missing
        per pass (blank output), geometry/lookdev missing (via the StageMaster
        node), and frame-range mismatch -- pass-vs-scene AND passes-vs-each-other."""
        issues = []
        rops = data.get("rops", []) or []
        nodes = data.get("nodes", {}) or {}
        scene_fr = data.get("frame_range", {}) or {}

        if not rops:
            issues.append(("error", "No render ROP (usdrender_rop) found in this scene."))

        for p in rops:
            nm = (p.get("path") or "").rsplit("/", 1)[-1]
            if p.get("output_unresolved"):
                issues.append(("error",
                    "%s: no render settings node in its flow -- output path is blank." % nm))
            elif not str(p.get("output") or "").strip():
                issues.append(("error", "%s: output path could not be resolved." % nm))

        sm = nodes.get("stagemaster") or {}
        msl = nodes.get("mastersublayer") or {}
        if sm.get("found"):
            master = str(sm.get("master_usd") or "").strip()
            if not master:
                issues.append(("error",
                    "Stage Master USD path is not set -- no geometry or lookdev will load."))
            else:
                try:
                    _ex = os.path.exists(os.path.expandvars(master))
                except Exception:
                    _ex = None
                if _ex is False:
                    issues.append(("error",
                        "Stage Master USD not found on disk: %s" % self._elide_left(master)))
            cats = sm.get("categories") or {}
            geo_off = [c for c in ("characters", "props", "environments")
                       if (cats.get(c) or {}).get("load") and not (cats.get(c) or {}).get("geo")]
            mtl_off = [c for c in ("characters", "props", "environments")
                       if (cats.get(c) or {}).get("load") and (cats.get(c) or {}).get("mtl") == 0]
            if geo_off:
                issues.append(("warn",
                    "Geometry not loaded on Stage Master for: %s (Load Geo is off)." % ", ".join(geo_off)))
            if mtl_off:
                issues.append(("warn",
                    "Lookdev/materials not loaded on Stage Master for: %s (Load Mtl is off)." % ", ".join(mtl_off)))
        elif msl.get("found"):
            if not str(msl.get("character") or "").strip():
                issues.append(("error", "Geometry (anim) input on the master layer is empty."))
            if not str(msl.get("environment") or "").strip():
                issues.append(("error", "Lookdev/environment input on the master layer is empty."))
        else:
            issues.append(("warn",
                "StageMaster node not found -- geometry / lookdev could not be checked."))

        def _fmt(f):
            s, e, st = f.get("start"), f.get("end"), f.get("step")
            return "%s-%s%s" % (s, e, (" step %s" % st if st and str(st) != "1" else ""))
        if rops and scene_fr:
            scene_key = (scene_fr.get("start"), scene_fr.get("end"), scene_fr.get("step"))
            pass_keys = {}
            for p in rops:
                pf = p.get("frame_range") or {}
                pass_keys.setdefault((pf.get("start"), pf.get("end"), pf.get("step")), []).append(
                    (p.get("path") or "").rsplit("/", 1)[-1])
            differing = {k: v for k, v in pass_keys.items() if k != scene_key}
            if differing:
                if len(pass_keys) == 1:
                    only = next(iter(pass_keys))
                    issues.append(("warn",
                        "All %d passes render %s, but the scene range is %s." % (
                            len(rops), _fmt({"start": only[0], "end": only[1], "step": only[2]}),
                            _fmt(scene_fr))))
                else:
                    for k, names in list(differing.items())[:6]:
                        _who = ", ".join(names[:3]) + (" +%d" % (len(names) - 3) if len(names) > 3 else "")
                        issues.append(("warn",
                            "%s: frame range %s differs from the scene %s." % (
                                _who, _fmt({"start": k[0], "end": k[1], "step": k[2]}), _fmt(scene_fr))))
            if len(pass_keys) > 1:
                issues.append(("warn",
                    "Passes do not all use the same frame range (%d different ranges)." % len(pass_keys)))
        return issues

    def _log_shot_analysis(self, data, shot_label, hou_ver=None, is_multi=False):
        """Print ONE shot's clean, artist-readable analysis block: shot header
        (multi-shot adds a separator + shot name), key facts, every render pass
        with its renderer settings + output path, the HDA inventory, and an ISSUES
        section. Shared by Local (single shot) and Deadline (one block per queued
        shot, so many shots never look congested). Harshal 2026-09-09."""
        t = _theme3.TOKENS
        BLUE = PASS_HIGHLIGHT_BLUE
        WHITE, DIM, FAINT = t["text"], t["text_dim"], t["text_faint"]
        ORANGE, RED, GREEN = t["accent"], "#FF5A47", t["ok"]
        esc = escape
        L = self._log_raw

        rops = data.get("rops", []) or []
        nodes = data.get("nodes", {}) or {}
        hdas = data.get("hdas", []) or []
        fr = data.get("frame_range", {}) or {}

        # keep the render-path side effect the old summary set
        zr = nodes.get("zeburendersettings") or {}
        self.scene_samples = zr.get("pixel_samples") if zr else None

        # -- shot header --
        if is_multi:
            L('<div style="margin-top:12px;">'
              '<span style="color:%s; font-weight:800; font-size:11px; letter-spacing:1px;">SHOT&nbsp;&nbsp;</span>'
              '<span style="color:%s; font-weight:800; font-size:14px;">%s</span></div>'
              % (FAINT, BLUE, esc(shot_label)))
        else:
            L('<div style="margin-top:4px;">'
              '<span style="color:%s; font-weight:800; font-size:15px;">Analysis&nbsp;&middot;&nbsp;</span>'
              '<span style="color:%s; font-weight:800; font-size:15px;">%s</span></div>'
              % (BLUE, WHITE, esc(shot_label)))

        # -- one-line facts --
        facts = [("Passes", str(len(rops))), ("HDAs", str(len(hdas)))]
        if fr:
            facts.append(("Frame range", "%s-%s%s" % (
                fr.get("start", "?"), fr.get("end", "?"),
                (" step %s" % fr.get("step") if str(fr.get("step", "1")) != "1" else ""))))
        if hou_ver:
            facts.append(("Houdini", str(hou_ver)))
        fact_html = '&nbsp;&nbsp;&nbsp;&nbsp;'.join(
            '<span style="color:%s;">%s</span>&nbsp;<span style="color:%s; font-weight:700;">%s</span>'
            % (DIM, esc(a), WHITE, esc(b)) for a, b in facts)
        L('<div style="margin:2px 0; font-size:12px;">%s</div>' % fact_html)

        # -- render passes --
        L('<div style="margin-top:8px; color:%s; font-weight:800; font-size:11px; letter-spacing:1px;">RENDER PASSES</div>' % BLUE)
        for p in rops:
            nm = (p.get("path") or "").rsplit("/", 1)[-1]
            rend = self._pass_renderer_label(p)
            setl = self._pass_settings_label(p)
            res = p.get("resolution") or {}
            res_txt = ("%s x %s" % (res.get("x"), res.get("y"))) if res.get("x") and res.get("y") else "?"
            pf = p.get("frame_range") or {}
            fr_txt = "%s-%s" % (pf.get("start", "?"), pf.get("end", "?"))
            fr_diff = bool(fr) and (pf.get("start"), pf.get("end"), pf.get("step")) != (fr.get("start"), fr.get("end"), fr.get("step"))
            fr_col = ORANGE if fr_diff else DIM
            L('<div style="margin-top:5px;"><span style="color:%s; font-weight:700; font-size:13px;">%s</span></div>' % (BLUE, esc(nm)))
            L('<div style="margin-left:16px; font-size:12px;">'
              '<span style="color:%s; font-weight:700;">%s</span>'
              '<span style="color:%s;"> - %s</span>'
              '<span style="color:%s;">&nbsp;&nbsp;&nbsp;%s</span>'
              '<span style="color:%s;">&nbsp;&nbsp;&nbsp;frames %s</span></div>'
              % (WHITE, esc(rend), DIM, esc(setl), DIM, esc(res_txt), fr_col, esc(fr_txt)))
            if p.get("output_unresolved"):
                L('<div style="margin-left:16px; font-size:11px; color:%s;">output: (blank - no render settings in this pass)</div>' % ORANGE)
            elif str(p.get("output") or "").strip():
                L('<div style="margin-left:16px; font-size:11px; color:%s;">output: %s</div>' % (FAINT, esc(self._elide_left(p.get("output")))))
            else:
                L('<div style="margin-left:16px; font-size:11px; color:%s;">output: (could not resolve)</div>' % ORANGE)

        # -- HDAs --
        L('<div style="margin-top:10px; color:%s; font-weight:800; font-size:11px; letter-spacing:1px;">HDAs (%d)</div>' % (BLUE, len(hdas)))
        _cap = 40
        for h in hdas[:_cap]:
            byp = ' <span style="color:%s;">[bypassed]</span>' % ORANGE if h.get("bypassed") else ""
            L('<div style="margin-left:16px; font-size:12px;">'
              '<span style="color:%s; font-weight:600;">%s</span>'
              '<span style="color:%s;">&nbsp;&nbsp;&nbsp;%s</span>%s</div>'
              % (WHITE, esc(h.get("name", "?")), FAINT, esc(h.get("type", "")), byp))
        if len(hdas) > _cap:
            L('<div style="margin-left:16px; font-size:11px; color:%s;">... and %d more</div>' % (FAINT, len(hdas) - _cap))

        # -- issues --
        issues = self._analysis_issues(data)
        if not issues:
            L('<div style="margin-top:10px; color:%s; font-weight:800; font-size:12px;">No issues found</div>' % GREEN)
        else:
            n_err = sum(1 for s, _ in issues if s == "error")
            n_warn = len(issues) - n_err
            L('<div style="margin-top:10px; font-size:11px; letter-spacing:1px;">'
              '<span style="color:%s; font-weight:800;">ISSUES</span>&nbsp;&nbsp;'
              '<span style="color:%s; font-weight:700;">%d error%s</span>&nbsp;&nbsp;'
              '<span style="color:%s; font-weight:700;">%d warning%s</span></div>'
              % (WHITE, RED, n_err, "" if n_err == 1 else "s", ORANGE, n_warn, "" if n_warn == 1 else "s"))
            for sev, msg in issues:
                col = RED if sev == "error" else ORANGE
                tag = "ERROR" if sev == "error" else "WARN&nbsp;"
                L('<div style="margin-left:16px; font-size:12px;">'
                  '<span style="color:%s; font-weight:800;">%s</span>&nbsp;&nbsp;'
                  '<span style="color:%s;">%s</span></div>' % (col, tag, WHITE, esc(msg)))

    @Slot(str)
    def update_log_console(self, text, clear=False):
        # When running Local Render in per-job windows, keep the main UI completely quiet.
        if getattr(self, "_suppress_main_logs", False):
            return
        if clear: self.log_console.clear()
        if text is None: return
        msg = str(text).strip("\n"); 
        if not msg: return

        # Extract level early for special message handling
        level = "info"; body = msg
        if msg.startswith("[") and "]" in msg[:6]:
            tag_end = msg.index("]"); level = msg[1:tag_end].lower(); body = msg[tag_end + 1:].lstrip()

        # ------------------------------------------------------------------
        # Frame headers & separators (visual structure between frames)
        # CRITICAL: Handle these BEFORE any other processing to prevent raw text logging
        # ------------------------------------------------------------------
        if level == "frame_header":
            try:
                # Format: "<pass_name>|<frame>"
                parts = body.split("|")
                if len(parts) == 2:
                    pass_name = parts[0].strip()
                    frame_num = parts[1].strip()
                    # Route to per-job window (Local Render mode)
                    try:
                        self._set_active_job_pass(pass_name)
                        jw = self._get_or_create_job_window(pass_name)
                        jw._ensure_frame_row(frame_num)
                        jw.insert_frame_header(frame_num)
                    except Exception:
                        pass
                    # The per-pass header in the render log. 3.0: BLUE, because
                    # it NAMES the pass -- orange is kept for state (running,
                    # overridden, failed). DIVERGES FROM MONOLITH.
                    _hdr = label_blue()
                    header_html = (
                        f'<div style="margin-top: 10px; margin-bottom: 6px; padding: 4px 0;">'
                        f'<span style="color:{_hdr} !important; font-weight:bold !important; font-size:18pt !important; display:inline-block;">'
                        f'Pass Name : {escape(pass_name)}</span><br>'
                        f'<span style="color:{_hdr} !important; font-weight:bold !important; font-size:18pt !important; display:inline-block;">'
                        f'Frame : {escape(frame_num)}</span>'
                        f'</div>'
                    )
                    cursor = self.log_console.textCursor()
                    cursor.movePosition(cursor.MoveOperation.End)
                    cursor.insertHtml(header_html)
                    self.log_console.setTextCursor(cursor)
                    # CRITICAL: Return immediately to prevent any further processing/logging
                    return
            except Exception as e:
                # If HTML fails, at least suppress the raw text
                pass
            return

        if level == "frame_sep":
            try:
                # Route to per-job window (Local Render mode)
                try:
                    jw = self._active_job_window()
                    if jw:
                        jw.insert_frame_separator()
                except Exception:
                    pass
                # Thick grey line as visual separator, no text - full width
                # Use insertHtml at end to ensure HTML rendering works
                separator_html = (
                    f'<div style="border-top:2px solid {DESIGN_TOKENS["border_medium"]}; margin:12px 0; width:100%; height:0; display:block; background:transparent;"></div>'
                )
                cursor = self.log_console.textCursor()
                cursor.movePosition(cursor.MoveOperation.End)
                cursor.insertHtml(separator_html)
                self.log_console.setTextCursor(cursor)
                # CRITICAL: Return immediately to prevent any further processing/logging
                return
            except Exception as e:
                # If HTML fails, at least suppress the raw text
                pass
            return

        # Suppress very verbose / repetitive lines we don't need in the UI log
        suppress = [
            "successfully loaded:",
            "multi-script bridge loaded",
            "master sublayer automation script loaded",
            "could not initialize the help server",
            "houdinihelp",
            "hutil.qt",
            "hbatch version",
            # Environment / ocio warnings that are always present
            "unbalanced quotes while parsing line",
            "_update_ocio: failed to load ocio profile",
            "error: loading the ocio profile",
            "the minor version 3 is not supported for major version 2",
            "the environment variable \"metaltools\" is not defined",
            # Very verbose usd pipeline / metadata / aov setup spam
            "starting robust collection generation",
            "using global strip patterns",
            "processing automatic asset rules",
            "processing rule #",
            "processing specific 'all' collections",
            "processing manual collection",
            "failed (include): pattern",
            "scanning children under:",
            "found asset (xform):",
            "metadata complete",
            "ðŸ“¦ using 'none' compression",
            "ðŸ“¦ using",
            "added: hip_file =",
            "added: artist =",
            "added: host =",
            "added: houdini_version =",
            "added: render_date_time =",
            "added: render_camera =",
            "added: render_camera_cache =",
            "added: farm_job_id =",
            "added global: master_file =",
            "added: asset_shot_",
            "info: no 'mtl' scope prim found",
            "usd pipeline reports final path:",
            # Extremely verbose per-product colorspace logs
            "[drv][colorspace] set colorspace",
            "[drv][colorspace] processed",
            "[drv][out] applied:",
            # Suppress raw frame header/separator text (we render them as HTML instead)
            "[frame_header]",
            "[frame_sep]",
            # Very verbose collection/pattern matching logs
            "rule (inc/exc):",
            "rule (inc only):",
            "...searching (include pattern):",
            "...searching (exclude pattern):",
            "...adding match:",
            "âœ… manual (include):",
            "âœ… manual (exclude):",
            "âš ï¸ failed (exclude):",
        ]
        low = msg.lower()
        if any(k in low for k in suppress): return
        
        # Special handling for structured progress updates used for the header status
        if level == "prog":
            try:
                # Format: "<rop_name>|<frame>|<pct>|<metrics>"
                parts = body.split("|")
                if len(parts) >= 3:
                    rop_name = parts[0].strip()
                    frame_str = parts[1].strip()
                    pct_str = parts[2].strip()
                    metrics_str = parts[3].strip() if len(parts) > 3 else ""
                    # Route to per-job window (Local Render mode)
                    try:
                        self._set_active_job_pass(rop_name)
                        jw = self._get_or_create_job_window(rop_name)
                        jw.update_frame_progress(frame_str, int(float(pct_str)), metrics_str)
                    except Exception:
                        pass
                    if hasattr(self, "render_status_label"):
                        # Show: layer name, frame, percent, and live RAM/CPU metrics
                        if metrics_str:
                            self.render_status_label.setText(f"{rop_name}  {frame_str}  ({pct_str}%)  |  {metrics_str}")
                        else:
                            self.render_status_label.setText(f"{rop_name}  {frame_str}  ({pct_str}%)")
            except Exception:
                pass
            # Do not add a separate log line for PROG messages
            return

        # Detect job switches from worker log lines and open a dedicated window per job.
        # Example: "[RUN] Job 1/3: myPass"
        if level == "run" and body.lower().startswith("job ") and ":" in body:
            try:
                # Body format: "Job X/Y: PASS"
                pass_name = body.split(":", 1)[1].strip()
                if pass_name:
                    self._set_active_job_pass(pass_name)
            except Exception:
                pass
        
        # â”€â”€ Analyze-tab log simplification (Feature B) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        # Raw hython/inspector passthrough + bake/JSON dumps are TECHNICAL noise and
        # are kept OUT of the visible log entirely (the "Show Technical Details"
        # toggle was removed 2026-09-09). The complete raw record is always written
        # to the on-disk analysis logs (workers.py _analysis_log); here we surface
        # only a short friendly one-liner for a recognized error and drop the rest.
        # Scoped to the analyze/raw-passthrough paths; the Local-Render frame-header/
        # separator/progress levels returned earlier are untouched.
        if self._is_technical_log_line(level, body, low):
            _friendly = self._translate_analysis_error(body)
            if _friendly is None and (level in ("err", "error")
                    or "traceback" in low or " error" in low or low.startswith("error")
                    or "failed" in low or "exception" in low):
                _friendly = "Analysis reported an issue (see the analysis log file)."
            if _friendly and _friendly != getattr(self, "_last_friendly_msg", None):
                self._last_friendly_msg = _friendly
                ts = datetime.now().strftime("%H:%M:%S")
                self.log_console.append(
                    f'<span style="color:#888;">[{ts}]</span> '
                    f'<span style="color:#f5c542; font-weight:600;">{escape(_friendly)}</span>'
                )
            return

        color_map = {"ok": "#7bd88f", "success": "#7bd88f", "run": "#7abaff", "info": "#dcdcdc", "warn": "#f5c542", "warning": "#f5c542", "err": "#ff6b6b", "error": "#ff6b6b", "sys": "#9fa3b0", "done": "#7bd88f"}
        color = color_map.get(level, "#dcdcdc"); weight = "font-weight:700;" if level in ("done",) else ""
        ts = datetime.now().strftime("%H:%M:%S"); self.log_console.append(f'<span style="color:#888;">[{ts}]</span> <span style="color:{color};{weight}">{escape(body)}</span>')
        # Also append to active per-job window, if available
        try:
            jw = self._active_job_window()
            if jw:
                jw.append_log_line(level, body)
        except Exception:
            pass
        # Don't reset button on "done" messages - only reset when on_render_finished is called
    @Slot()
    def on_passes_table_context_menu(self, pos):
        """Right-click on pass rows: frame-range mode selector (col 3) or open output folder."""
        hit = self.passes_table.itemAt(pos)
        if not hit:
            return
        row = hit.row()
        col = hit.column()

        if self.is_deadline_mode:
            pass_col, out_col, fr_col, res_col = DL_COL_PASS, DL_COL_OUTPUT, DL_COL_FRAME, DL_COL_RES
        else:
            pass_col, out_col, fr_col, res_col = LO_COL_PASS, LO_COL_OUTPUT, LO_COL_FRAME, LO_COL_RES   # local inline cols

        pass_item = self.passes_table.item(row, pass_col)
        if not pass_item:
            return
        key = self._normalize_pass_key(pass_item.data(Qt.UserRole))

        _menu_style = f"""
            QMenu {{
                background-color: rgba(26,26,31,0.98);
                border: 1px solid rgba(255,255,255,0.10);
                padding: 4px 0;
            }}
            QMenu::item {{
                color: {DESIGN_TOKENS['text_primary']};
                padding: 6px 18px;
            }}
            QMenu::item:selected {{
                background-color: {DESIGN_TOKENS['accent_primary']};
                color: {DESIGN_TOKENS['text_on_accent']};
            }}
            QMenu::separator {{ height:1px; background:rgba(255,255,255,0.10); margin:4px 0; }}
        """
        menu = QMenu(self)
        menu.setStyleSheet(_menu_style)

        # â”€â”€ Frame Range column right-click: FFR / FML / List of Frames / Custom Frame Range â”€â”€
        # Mode keys stored in frange_overrides[key]['mode']:
        #   'FFR'                -> full analyzed range           tag [FFR]
        #   'FML'                -> first / mid / last             tag [FML]
        #   'LOF'                -> discrete "List of Frames"      tag [LOF]  (was 'CFR')
        #   'Custom Frame Range' -> contiguous start-end x step    tag [CFR]  (new)
        # Which rows a right-click acts on: a multi-row selection applies to
        # ALL selected passes (Harshal 2026-09-10), else just the clicked row.
        targets = self._target_pass_rows(row)
        if len(targets) > 1 and col in (fr_col, res_col):
            _hdr = menu.addAction("Apply to %d selected passes" % len(targets))
            _hdr.setEnabled(False)
            menu.addSeparator()

        # Frame Range column right-click: FFR / FML / List of Frames / Custom Frame Range
        # (applies to every row in `targets`). Mode keys stored in frange_overrides[key]['mode'].
        if col == fr_col and fr_col >= 0 and key is not None and key in self.rop_info:
            p_info = self.rop_info[key]
            _fr = self.frange_overrides.get(key, p_info.get("frame_range", {}))
            fr_start = int(_fr.get('start', 1))
            fr_end   = int(_fr.get('end', fr_start))
            cur_mode = str(_fr.get('mode', 'FFR'))

            def _set_fr_mode(mode, lof_frame_list=None, custom_range=None):
                self._apply_frange_mode_to_rows(targets, mode, lof_frame_list, custom_range)

            def _open_lof_dialog():
                if cur_mode == 'LOF' and _fr.get('frame_list'):
                    prefill = _fr['frame_list']
                else:
                    prefill = f"{fr_start},{fr_end}"
                dlg = CustomFrameRangeDialog(prefill, parent=self)
                if dlg.exec() == QDialog.Accepted:
                    try:
                        frame_list = dlg.get_frame_list()
                        _set_fr_mode('LOF', lof_frame_list=frame_list)
                    except ValueError as err:
                        QMessageBox.warning(self, "Invalid Frame List", str(err))

            def _open_cfr_dialog():
                if cur_mode == 'Custom Frame Range':
                    _ps = str(_fr.get('start', fr_start)); _pe = str(_fr.get('end', fr_end)); _pst = str(_fr.get('step', 1) or 1)
                else:
                    _ps, _pe, _pst = str(fr_start), str(fr_end), "1"
                dlg = CustomFrameRangeInputDialog(_ps, _pe, _pst, parent=self)
                if dlg.exec() == QDialog.Accepted:
                    try:
                        _cs, _ce, _cst = dlg.get_range()
                    except ValueError as err:
                        QMessageBox.warning(self, "Invalid Custom Frame Range", str(err))
                        return
                    if _cs < fr_start or _ce > fr_end:
                        QMessageBox.warning(self, "Custom Frame Range",
                            f"The range {_cs}-{_ce} is outside this pass's analyzed frame "
                            f"range ({fr_start}-{fr_end}).\n\nThe render will still use your custom range.")
                    _set_fr_mode('Custom Frame Range', custom_range=(_cs, _ce, _cst))

            ffr_action = menu.addAction("✓ FFR  (Full Frame Range)" if cur_mode == 'FFR' else "FFR  (Full Frame Range)")
            fml_action = menu.addAction("✓ FML  (First / Mid / Last)" if cur_mode == 'FML' else "FML  (First / Mid / Last)")
            lof_action = menu.addAction("✓ List of Frames..." if cur_mode == 'LOF' else "List of Frames...")
            cfr_action = menu.addAction("✓ Custom Frame Range..." if cur_mode == 'Custom Frame Range' else "Custom Frame Range...")
            ffr_action.triggered.connect(lambda *a: _set_fr_mode('FFR'))
            fml_action.triggered.connect(lambda *a: _set_fr_mode('FML'))
            lof_action.triggered.connect(lambda *a: _open_lof_dialog())
            cfr_action.triggered.connect(lambda *a: _open_cfr_dialog())
            menu.addSeparator()

        # Resolution column right-click: Full / Half / Quarter (applies to every row in
        # `targets`). Half/Quarter are computed from each pass's ANALYZED resolution so
        # Half is always analyzed/2 and Quarter analyzed/4 (deterministic, not compounding
        # on a prior override); Full CLEARS any override and restores the analyzed value.
        if col == res_col and key is not None and key in self.rop_info:
            full_action = menu.addAction("Full Resolution")
            half_action = menu.addAction("Half Resolution")
            quarter_action = menu.addAction("Quarter Resolution")
            full_action.triggered.connect(lambda *a: self._apply_res_full_to_rows(targets))
            half_action.triggered.connect(lambda *a: self._apply_res_scale_to_rows(targets, 2))
            quarter_action.triggered.connect(lambda *a: self._apply_res_scale_to_rows(targets, 4))
            menu.addSeparator()

        # â”€â”€ Always offer "Open output folder" when output path is known â”€â”€â”€â”€â”€â”€â”€â”€â”€
        path_text = ""
        if key is not None and key in self.rop_info:
            path_text = self.rop_info[key].get("output_corrected") or self.rop_info[key].get("output", "") or ""
        if not path_text:
            out_item = self.passes_table.item(row, out_col)
            # A placeholder cell ("No render settings node found") is NOT a path.
            if out_item and out_item.data(Qt.UserRole) != OUT_PLACEHOLDER_ROLE:
                path_text = out_item.text().strip()
        if path_text:
            action = menu.addAction("Open in folder")
            action.triggered.connect(lambda *a, p=path_text: self._open_output_dir(p))

        if not menu.isEmpty():
            menu.exec(self.passes_table.viewport().mapToGlobal(pos))

    def _open_output_dir(self, path_text):
        try:
            if path_text is None or isinstance(path_text, bool):
                QMessageBox.warning(self, "Path not found", "No valid output path for this row.")
                return
            expanded = os.path.expandvars(str(path_text)).replace("/", os.sep).strip('"').strip("'")
            if not expanded:
                QMessageBox.warning(self, "Path not found", "No output path for this row.")
                return
            # If the path looks like a file (exr + $F token), open its directory.
            base_name = os.path.basename(expanded.replace("\\", "/"))
            probe = expanded
            if base_name and ("." in base_name or "$" in base_name):
                probe = os.path.dirname(expanded)

            # Walk up until we find an existing directory.
            while probe and not os.path.isdir(probe):
                parent = os.path.dirname(probe)
                if parent == probe:
                    break
                probe = parent

            if probe and os.path.isdir(probe):
                # os.startfile is the most reliable way to open Windows Explorer.
                try:
                    self.update_log_console(f"[UI] Open in folder -> {probe}")
                    os.startfile(probe)
                except Exception:
                    subprocess.Popen(["explorer", probe])
            else:
                QMessageBox.warning(self, "Path not found", f"Could not locate folder for:\n{path_text}")
        except Exception as e:
            QMessageBox.critical(self, "Open in folder failed", f"Failed to open location for:\n{path_text}\n\n{e}")
    def closeEvent(self, event):
        self.update_log_console("[SYS] Closing application, attempting to stop all processes...")
        # Signal all workers to discard results first â€” prevents callbacks firing during teardown
        self._ignore_analysis_results = True
        try:
            self.force_kill_render_process()
        except Exception:
            pass
        try:
            if self.render_worker:
                self.render_worker.stop()
        except Exception:
            pass
        # Parallel analysis threads â€” only quit, do NOT deleteLater on running threads.
        # _on_thread_done fires when each thread's event loop exits and handles safe deletion.
        for fp, (thread, worker, bridge) in list(getattr(self, '_running_analyses', {}).items()):
            try:
                thread.quit()
            except Exception:
                pass
        # Single-file analysis thread: the worker blocks on communicate (up to 180s),
        # so quit() alone never stops it. Kill the hython child tree so communicate
        # returns, then a bounded wait. If the thread STILL runs, PARK the refs in
        # _retired_analysis â€” destroying a running QThread fail-fast aborts (0xC0000409),
        # and terminate() cannot stop a thread blocked in a syscall.
        try:
            if self.analysis_worker is not None:
                try:
                    self.analysis_worker.kill_child()
                except Exception:
                    pass
            if self.analysis_thread:
                self.analysis_thread.quit()
                if not self.analysis_thread.wait(4000):
                    self._retired_analysis.append((self.analysis_thread, self.analysis_worker))
                self.analysis_thread = None
            self.analysis_worker = None
        except Exception:
            pass
        # Render thread â€” child process was force-killed above, so run() returns;
        # bounded wait, then park instead of destroy (same hazard as above).
        try:
            if self.render_thread:
                self.render_thread.quit()
                if not self.render_thread.wait(3000):
                    self._retired_analysis.append((self.render_thread, self.render_worker))
                self.render_thread = None
        except Exception:
            pass
        # The LIVE queue render runs on _current_render_thread (self.render_thread
        # is unused/always None). Its child was force-killed above so run()
        # returns; quit + a bounded wait, then PARK rather than destroy a thread
        # that is still winding down -- the same "destroyed while running" abort
        # the retire fix guards against, but at exit.
        try:
            if getattr(self, "_current_render_thread", None):
                self._current_render_thread.quit()
                if not self._current_render_thread.wait(3000):
                    self._retired_renders.append(
                        (self._current_render_thread, self._current_render_worker))
                self._current_render_thread = None
                self._current_render_worker = None
        except Exception:
            pass
        # Already-retired render threads: quit + a short bounded wait so their C++
        # objects are not torn down mid-run as the process exits.
        try:
            for _rt, _rw in list(getattr(self, "_retired_renders", [])):
                try:
                    _rt.quit()
                    _rt.wait(1000)
                except Exception:
                    pass
        except Exception:
            pass
        event.accept()
    def create_gear_icon(self):
        # Themed vector gear (aqua) drawn from DESIGN_TOKENS -- no PNG, no file I/O,
        # so it always tracks the active palette and the frozen build needs no asset.
        size = 20
        pixmap = QPixmap(size, size); pixmap.fill(Qt.transparent)
        p = QPainter(pixmap); p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor(DESIGN_TOKENS['accent_primary']), 1.8)
        pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen); p.setBrush(Qt.NoBrush)
        p.translate(size / 2.0, size / 2.0)
        for _ in range(8):
            p.drawLine(0, -9, 0, -6)        # gear tooth (radial spoke)
            p.rotate(45)
        p.drawEllipse(-6, -6, 12, 12)       # gear body ring
        p.drawEllipse(-2, -2, 4, 4)         # hub
        p.end()
        return QIcon(pixmap), QSize(size, size)
    def create_header_icon(self):
        from func.bootstrap import resolve_data_dir
        app_path = resolve_data_dir()  # icons live in the per-user data dir, not beside the exe
        icon_path = os.path.join(app_path, "icons", "Houdini--Streamline-Simple-Icons.png")
        if os.path.exists(icon_path): return QPixmap(icon_path).scaled(24, 24, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return None
    def create_window_icon(self):
        from func.bootstrap import resolve_data_dir
        app_path = resolve_data_dir()  # icons live in the per-user data dir, not beside the exe
        # app_icon.ico first â€” same icon as the exe; .ico is multi-size, no scaling needed
        ico_path = os.path.join(app_path, "icons", "app_icon.ico")
        if os.path.exists(ico_path):
            ico = QIcon(ico_path)
            if not ico.isNull(): return ico
        icon_path = os.path.join(app_path, "icons", "Houdini--Streamline-Simple-Icons.png")
        if os.path.exists(icon_path): return QIcon(QPixmap(icon_path).scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        return QIcon()
    for name, func in locals().items(): setattr(cls, name, func) if callable(func) else None
add_methods_to_class(RenderApp)


# =============================================================================
# --- GUI ENTRY (wrapped from the monolith __main__ block) ---
# =============================================================================
def run(splash=None):
    """Construct/reuse QApplication, route via ModeSelectionDialog, run RenderApp.

    Verbatim port of the monolith's `if __name__ == "__main__":` block. Only the
    QApplication acquisition and an optional splash hand-off were adapted for the
    split: when app.py already created a QApplication (to show the branded
    splash), this reuses it instead of constructing a second one, and fades the
    splash out right before the main window appears.

    app.py calls this after the branded splash has been shown.
    """
    app = QApplication.instance() or QApplication(sys.argv)

    # Application icon must be set BEFORE the first dialog (ModeSelectionDialog),
    # or early windows fall back to the default icon. app_icon.ico carries the
    # same multi-size icon baked into the exe, so every titlebar/taskbar matches.
    from func.bootstrap import resolve_data_dir
    _icon_dir = resolve_data_dir()  # icons live in the per-user data dir, not beside the exe
    for _icon_name in ("app_icon.ico", "Houdini--Streamline-Simple-Icons.png"):
        _icon_file = os.path.join(_icon_dir, "icons", _icon_name)
        if os.path.exists(_icon_file):
            _early_icon = QIcon(_icon_file)
            if not _early_icon.isNull():
                app.setWindowIcon(_early_icon)
                break

    # --- Global crash safety -------------------------------------------------
    # In PySide6/Qt6 an unhandled exception inside ANY slot or QTimer callback
    # aborts the whole process (the app silently closes). Installing a custom
    # excepthook lets us log the traceback and keep the event loop alive instead
    # of dying â€” the single most important reliability fix for self-closing.
    def _global_exception_hook(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        try:
            tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        except Exception:
            tb_text = f"{exc_type.__name__}: {exc_value}"
        try:
            if logger:
                logger.critical("Unhandled exception (kept alive):\n%s", tb_text)
            else:
                print(tb_text, file=sys.stderr)
        except Exception:
            pass
        # Non-fatal notice; do NOT exit â€” keep the tool alive for the user.
        try:
            QMessageBox.critical(
                None,
                "Unexpected Error (tool kept running)",
                "An unexpected error occurred but the tool is still running.\n"
                "You can continue working.\n\n"
                f"{exc_type.__name__}: {exc_value}\n\nSee the log file for details.",
            )
        except Exception:
            pass

    sys.excepthook = _global_exception_hook
    # -------------------------------------------------------------------------

    # Branded-splash hand-off (split addition): fade the startup splash out now,
    # right before the first interactive dialog. No-op when run() is called
    # without a splash (e.g. `python -c "from func.app_core import run; run()"`).
    if splash is not None:
        try:
            splash.set_stage("Ready")
            QApplication.processEvents()
            splash.finish_to(None)
        except Exception:
            try:
                splash.close()
            except Exception:
                pass

    # Show mode selection dialog
    selected_mode = "Local Render"  # Default
    try:
        if logger:
            logger.info("Showing mode selection dialog...")
        mode_dialog = ModeSelectionDialog()
        if mode_dialog.exec() != QDialog.Accepted:
            if logger:
                logger.info("User cancelled mode selection, exiting...")
            sys.exit(0)
        
        selected_mode = mode_dialog.get_selected_mode()
        if logger:
            logger.info(f"User selected mode: {selected_mode}")
        
        if not selected_mode:
            if logger:
                logger.warning("No mode selected, defaulting to Local Render")
            selected_mode = "Local Render"
        if selected_mode == "Deadline Launch":
            hidden = _hide_console_windows_by_title(None)
            if logger:
                logger.info(f"Hidden console windows (pre-show): {hidden}")
    except Exception as e:
        error_msg = f"Error in mode selection dialog: {e}\n{traceback.format_exc()}"
        if logger:
            logger.error(error_msg)
        # Default to Local Render on error
        selected_mode = "Local Render"
        QMessageBox.warning(None, "Mode Selection Error", f"Could not show mode selection dialog. Defaulting to Local Render.\n\n{error_msg}")
    
    from func.bootstrap import resolve_data_dir
    app_path = resolve_data_dir()  # icons live in the per-user data dir, not beside the exe
    # Keep the same priority as the early icon set above (app_icon.ico = exe icon)
    _ico = os.path.join(app_path, "icons", "app_icon.ico")
    icon_path = _ico if os.path.exists(_ico) else os.path.join(app_path, "icons", "Houdini--Streamline-Simple-Icons.png")
    if os.path.exists(icon_path):
        app_icon = QIcon(icon_path)
        if not app_icon.isNull(): app.setWindowIcon(app_icon)
    # Load Montserrat from fonts/ directory (place Montserrat-Medium.ttf + Montserrat-SemiBold.ttf there)
    _fonts_dir = os.path.join(app_path, "fonts")
    if os.path.isdir(_fonts_dir):
        for _ff in os.listdir(_fonts_dir):
            if _ff.lower().endswith((".ttf", ".otf")):
                QFontDatabase.addApplicationFont(os.path.join(_fonts_dir, _ff))
    _app_font = QFont("Montserrat", 10)
    if not _app_font.exactMatch():
        for _fname in ("Segoe UI Variable", "Segoe UI"):
            _fb = QFont(_fname, 10)
            if _fb.exactMatch() or QFont(_fname).family() == _fname:
                _app_font = _fb
                break
    _app_font.setWeight(QFont.Weight.Medium)
    _app_font.setHintingPreference(QFont.HintingPreference.PreferFullHinting if hasattr(QFont, "HintingPreference") else 2)
    app.setFont(_app_font)
    # Main application stylesheet â€” macOS-style Dark Glass with Orange Accent
    app.setStyleSheet("""
        * {{
            font-family: {font_family};
            font-size: {font_size_base};
        }}

        /* â”€â”€ Base windows â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        /* Main window is frameless + translucent: the rounded #windowFrame card
           paints the background, so QMainWindow itself stays transparent (its
           corner gutters must show through). Dialogs keep the opaque fill. */
        QMainWindow {{
            background: transparent;
            color: {text_primary};
        }}
        QDialog {{
            background-color: {bg_content};
            color: {text_primary};
        }}
        QWidget {{
            background: transparent;
        }}

        /* â”€â”€ Typography â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        QLabel {{
            color: {text_primary};
            font-weight: 450;
        }}

        /* â”€â”€ Inputs â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        QLineEdit {{
            background-color: {bg_input};
            color: {text_primary};
            border: 1px solid {border_medium};
            border-radius: {radius_sm};
            padding: {spacing_sm} {spacing_md};
            selection-background-color: {accent_primary};
            selection-color: {text_on_accent};
        }}
        QLineEdit:hover {{
            background-color: {bg_input_hover};
            border: 1px solid {border_strong};
        }}
        QLineEdit:focus {{
            background-color: {bg_input_hover};
            border: 2px solid {border_focus};
            padding: 7px 11px;
        }}
        QLineEdit:disabled {{
            background-color: rgba(28, 28, 34, 0.6);
            color: {text_muted};
            border: 1px solid {border_soft};
        }}
        QLineEdit::placeholder {{
            color: {text_muted};
        }}

        /* â”€â”€ ComboBox â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        QComboBox {{
            background-color: {bg_input};
            color: {text_primary};
            border: 1px solid {border_medium};
            border-radius: {radius_sm};
            padding: {spacing_sm} {spacing_md};
        }}
        QComboBox:hover {{
            background-color: {bg_input_hover};
            border: 1px solid {border_strong};
        }}
        QComboBox:focus {{
            background-color: {bg_input_hover};
            border: 2px solid {border_focus};
        }}
        QComboBox::drop-down {{
            border: none;
            width: 24px;
            subcontrol-origin: padding;
            subcontrol-position: right center;
        }}
        QComboBox::down-arrow {{
            image: none;
            border-left: 4px solid transparent;
            border-right: 4px solid transparent;
            border-top: 5px solid {text_secondary};
            width: 0; height: 0;
        }}
        QComboBox QAbstractItemView {{
            background-color: {bg_card};
            border: 1px solid {border_medium};
            border-radius: {radius_md};
            selection-background-color: {accent_primary};
            selection-color: {text_on_accent};
            outline: 0;
            padding: 4px;
        }}
        QComboBox QAbstractItemView::item {{
            background-color: transparent;
            color: {text_primary};
            padding: {spacing_sm} {spacing_md};
            border-radius: {radius_sm};
        }}
        QComboBox QAbstractItemView::item:hover {{
            background-color: {accent_glow};
            color: {text_primary};
        }}
        QComboBox QAbstractItemView::item:selected {{
            background-color: {accent_primary};
            color: {text_on_accent};
        }}

        /* â”€â”€ Buttons â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        QPushButton {{
            background-color: {bg_button};
            color: {text_primary};
            border: 1px solid {border_medium};
            border-radius: {radius_sm};
            padding: {spacing_sm} {spacing_md};
            font-weight: 600;
            min-height: 28px;
        }}
        QPushButton:hover {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 rgba(104, 207, 235, 0.16),
                stop:0.5 rgba(36, 36, 44, 0.95),
                stop:1 rgba(255, 180, 46, 0.10));
            border: 1px solid rgba(104, 207, 235, 0.55);
            color: {text_primary};
        }}
        QPushButton:pressed {{
            background-color: rgba(22, 22, 28, 0.95);
            border: 1px solid {border_medium};
        }}
        QPushButton:disabled {{
            background-color: rgba(28, 28, 34, 0.6);
            color: {text_disabled};
            border: 1px solid {border_soft};
        }}

        /* Primary launch button */
        QPushButton#launchButton {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 {accent_primary_hover},
                stop:0.45 {accent_primary},
                stop:1 {accent_primary_pressed});
            color: {text_on_accent};
            border: 1px solid {accent_primary_pressed};
            border-radius: {radius_sm};
            font-weight: 700;
            font-size: {font_size_lg};
            letter-spacing: 0.5px;
            min-height: 36px;
        }}
        QPushButton#launchButton:hover {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 #a9e2f4,
                stop:0.45 {accent_primary_hover},
                stop:1 {accent_primary});
            border-color: {accent_primary_hover};
        }}
        QPushButton#launchButton:pressed {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 {accent_primary},
                stop:1 {accent_primary_pressed});
            border-color: {accent_primary_pressed};
        }}
        QPushButton#launchButton:disabled {{
            background: rgba(80, 60, 20, 0.35);
            color: rgba(104, 207, 235, 0.35);
            border-color: rgba(104, 207, 235, 0.18);
        }}

        /* â”€â”€ Text / Log area â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        QTextEdit {{
            background-color: {bg_card};
            color: {text_primary};
            border: 1px solid {border_medium};
            border-radius: {radius_md};
            font-family: "Cascadia Code", "Consolas", "Courier New", monospace;
            font-size: {font_size_sm};
            padding: {spacing_sm};
            selection-background-color: {accent_primary};
            selection-color: {text_on_accent};
        }}

        /* â”€â”€ Tables â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        QTableWidget, QTreeWidget {{
            background-color: {bg_table};
            alternate-background-color: {bg_table_alt};
            border: 1px solid {border_medium};
            border-radius: {radius_md};
            selection-background-color: {accent_primary};
            selection-color: {text_on_accent};
            outline: 0;
            gridline-color: transparent;
        }}
        QHeaderView::section {{
            background-color: {bg_input};
            color: {accent_primary};
            padding: 7px {spacing_sm};
            border: none;
            border-bottom: 2px solid rgba(104, 207, 235, 0.40);
            border-right: 1px solid {border_soft};
            font-weight: 700;
            font-size: {font_size_sm};
            letter-spacing: 0.4px;
        }}
        QHeaderView::section:last {{
            border-right: none;
        }}
        QTableWidget::item, QTreeWidget::item {{
            padding: {spacing_sm} {spacing_xs};
            border-bottom: 1px solid {border_soft};
        }}
        QTableWidget::item:hover, QTreeWidget::item:hover {{
            background-color: {accent_glow};
        }}
        QTableWidget::item:selected, QTreeWidget::item:selected {{
            background-color: {accent_primary};
            color: {text_on_accent};
            font-weight: 600;
        }}

        /* â”€â”€ GroupBox (glass card) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        QGroupBox {{
            background-color: {bg_card};
            border: 1px solid {border_medium};
            border-top: 2px solid {accent_primary};
            border-radius: {radius_md};
            margin-top: {spacing_lg};
            padding-top: {spacing_lg};
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            subcontrol-position: top left;
            left: 12px;
            padding: 0 6px;
            color: {accent_primary};
            font-weight: 700;
        }}

        /* â”€â”€ CheckBox â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        QCheckBox {{
            color: {text_primary};
            spacing: {spacing_sm};
            font-weight: 500;
        }}
        QCheckBox::indicator {{
            width: 17px;
            height: 17px;
            border: 1.5px solid {border_medium};
            border-radius: 5px;
            background: {bg_input};
        }}
        QCheckBox::indicator:hover {{
            border: 1.5px solid rgba(104, 207, 235, 0.65);
            background: {bg_input_hover};
        }}
        QCheckBox::indicator:checked {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 {accent_primary_hover}, stop:1 {accent_primary});
            border: 1.5px solid {accent_primary};
        }}
        QCheckBox::indicator:checked:hover {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 #a9e2f4, stop:1 {accent_primary_hover});
            border: 1.5px solid {accent_primary_hover};
        }}
        QCheckBox:disabled {{
            color: {text_disabled};
        }}
        QCheckBox::indicator:disabled {{
            background: rgba(30, 30, 36, 0.4);
            border: 1.5px solid {border_soft};
        }}

        /* â”€â”€ SpinBox â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        QSpinBox, QDoubleSpinBox {{
            background-color: {bg_input};
            color: {text_primary};
            border: 1px solid {border_medium};
            border-radius: {radius_sm};
            padding: {spacing_sm} {spacing_md};
        }}
        QSpinBox:hover, QDoubleSpinBox:hover {{
            border: 1px solid {border_strong};
            background-color: {bg_input_hover};
        }}
        QSpinBox:focus, QDoubleSpinBox:focus {{
            border: 2px solid {border_focus};
        }}
        QSpinBox::up-button, QSpinBox::down-button,
        QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
            background: transparent;
            border: none;
            width: 16px;
        }}

        /* â”€â”€ Scrollbars â€” macOS ultra-thin â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        QScrollBar:vertical {{
            background: transparent;
            width: 6px;
            margin: 3px 1px;
            border: none;
        }}
        QScrollBar::handle:vertical {{
            background: rgba(255, 255, 255, 0.18);
            min-height: 28px;
            border-radius: 3px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: rgba(104, 207, 235, 0.55);
        }}
        QScrollBar::handle:vertical:pressed {{
            background: rgba(104, 207, 235, 0.80);
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
            height: 0; background: none;
        }}
        QScrollBar:horizontal {{
            background: transparent;
            height: 6px;
            margin: 1px 3px;
            border: none;
        }}
        QScrollBar::handle:horizontal {{
            background: rgba(255, 255, 255, 0.18);
            min-width: 28px;
            border-radius: 3px;
        }}
        QScrollBar::handle:horizontal:hover {{
            background: rgba(104, 207, 235, 0.55);
        }}
        QScrollBar::handle:horizontal:pressed {{
            background: rgba(104, 207, 235, 0.80);
        }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
        QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
            width: 0; background: none;
        }}

        /* â”€â”€ Splitter â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        QSplitter::handle {{
            background-color: {border_soft};
            width: 4px;
        }}
        QSplitter::handle:hover {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 transparent, stop:0.5 {accent_primary}, stop:1 transparent);
        }}

        /* â”€â”€ ToolTip â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        QToolTip {{
            background-color: {bg_card};
            color: {text_primary};
            border: 1px solid {border_medium};
            border-radius: {radius_sm};
            padding: 5px 9px;
            font-size: {font_size_sm};
        }}

        /* â”€â”€ Menu â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        QMenu {{
            background-color: {bg_card};
            color: {text_primary};
            border: 1px solid {border_medium};
            border-radius: {radius_md};
            padding: 4px;
        }}
        QMenu::item {{
            padding: 7px 18px;
            border-radius: {radius_sm};
        }}
        QMenu::item:selected {{
            background-color: {accent_glow};
            color: {text_primary};
        }}
        QMenu::separator {{
            height: 1px;
            background: {border_medium};
            margin: 4px 8px;
        }}

        /* â”€â”€ MessageBox â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        QMessageBox {{
            background-color: {bg_content};
        }}
        QMessageBox QLabel {{
            color: {text_primary};
        }}

        /* â”€â”€ Frame / Panel â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ */
        QFrame[frameShape="4"], QFrame[frameShape="5"] {{
            color: {border_medium};
        }}
    """.format(**DESIGN_TOKENS))
    try: app.setStyle(QStyleFactory.create('Fusion'))
    except: pass
    try:
        if logger:
            logger.info(f"Creating RenderApp window with mode: {selected_mode}...")
        window = RenderApp(render_mode=selected_mode)
        # Open in a normal (non-maximized) landscape window -- geometry set in __init__.
        window.show()
        if selected_mode == "Deadline Launch":
            QTimer.singleShot(100, window.hide_spawned_console_windows)
            QTimer.singleShot(800, window.hide_spawned_console_windows)
            QTimer.singleShot(2000, window.hide_spawned_console_windows)
        if logger:
            logger.info("Application window shown, starting event loop...")
        sys.exit(app.exec())
    except Exception as e:
        error_msg = f"Fatal error in main execution: {e}\n{traceback.format_exc()}"
        if logger:
            logger.critical(error_msg)
        else:
            print(error_msg, file=sys.stderr)
        QMessageBox.critical(None, "Fatal Error", f"Application crashed:\n\n{error_msg}")
