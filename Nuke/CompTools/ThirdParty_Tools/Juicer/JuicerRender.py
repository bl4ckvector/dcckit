"""
Author      : Ramesh Babu Customized by Prasannakumar T Bhat
Date        : Oct 25 2021
Script Name : Juicer Render
Version     : 2.0 - Stability & Performance Improvements
"""
import os
import sys
import time
import subprocess
import json
import ctypes
import shutil
import sqlite3
import re
import logging
import threading
from contextlib import contextmanager

# --- Logging Setup ---
logger = logging.getLogger("JuicerRender")
logger.setLevel(logging.INFO)
# No StreamHandler - logs surface only in the in-panel log window.


def get_clean_name(path):
    """Extract a clean name from a file path, removing frame padding but preserving versioning."""
    if not path:
        return ""
    try:
        base = os.path.basename(path)
        name, ext = os.path.splitext(base)
        
        # If it's a common video/audio format, don't strip trailing numbers as they are likely versioning
        if ext.lower() in ['.mov', '.mp4', '.m4v', '.avi', '.mxf', '.wav', '.mp3', '.mkv']:
            return name
            
        # Strip frame padding (e.g. .1001, .####, .%04d)
        # But use a negative lookbehind to avoid stripping version numbers like v01, V01
        return re.sub(r'[\._]?(#+|%\d+d|(?<![vV])[0-9]+)$', '', name)
    except Exception as e:
        logger.error(f"Failed to extract clean name: {e}")
        return ""


def suspend_process(pid):
    """
    Suspends a process on Windows using ntdll.NtSuspendProcess.
    Returns True if successful, False otherwise.
    """
    if not pid or pid <= 0:
        logger.warning(f"Invalid PID for suspend: {pid}")
        return False
    
    try:
        kernel32 = ctypes.windll.kernel32
        PROCESS_ALL_ACCESS = 0x1F0FFF
        handle = kernel32.OpenProcess(PROCESS_ALL_ACCESS, False, int(pid))
        if not handle or handle == 0:
            logger.warning(f"Could not open process {pid} for suspend")
            return False
        
        try:
            ctypes.windll.ntdll.NtSuspendProcess(handle)
            logger.info(f"Successfully suspended process {pid}")
            return True
        except Exception as e:
            logger.error(f"Failed to suspend process {pid}: {e}")
            return False
        finally:
            kernel32.CloseHandle(handle)
    except Exception as e:
        logger.error(f"Error in suspend_process({pid}): {e}")
        return False


def resume_process(pid):
    """
    Resumes a process on Windows using ntdll.NtResumeProcess.
    Returns True if successful, False otherwise.
    """
    if not pid or pid <= 0:
        logger.warning(f"Invalid PID for resume: {pid}")
        return False
    
    try:
        kernel32 = ctypes.windll.kernel32
        PROCESS_ALL_ACCESS = 0x1F0FFF
        handle = kernel32.OpenProcess(PROCESS_ALL_ACCESS, False, int(pid))
        if not handle or handle == 0:
            logger.warning(f"Could not open process {pid} for resume")
            return False
        
        try:
            ctypes.windll.ntdll.NtResumeProcess(handle)
            logger.info(f"Successfully resumed process {pid}")
            return True
        except Exception as e:
            logger.error(f"Failed to resume process {pid}: {e}")
            return False
        finally:
            kernel32.CloseHandle(handle)
    except Exception as e:
        logger.error(f"Error in resume_process({pid}): {e}")
        return False


def is_pid_running(pid):
    """Checks if a PID is actually alive on Windows without external libraries."""
    if not pid or pid <= 0:
        return False
    
    try:
        kernel32 = ctypes.windll.kernel32
        # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
        handle = kernel32.OpenProcess(0x1000 | 0x00100000, False, int(pid))
        if not handle or handle == 0:
            return False
        
        try:
            exit_code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return False
            return exit_code.value == 259  # 259 = STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    except Exception as e:
        logger.debug(f"Error checking PID {pid}: {e}")
        return False


def split_frame_range(first, last, parts=4):
    """
    Splits a frame range into N nearly-equal parts.
    Returns list of (start, end) tuples.
    """
    try:
        first = int(first)
        last = int(last)
        parts = max(1, int(parts))
        
        total = max(1, (last - first) + 1)
        parts = min(parts, total)
        
        if parts <= 1:
            return [(first, last)]
        
        size = total // parts
        extra = total % parts
        
        ranges = []
        current_f = first
        for i in range(parts):
            f_start = current_f
            f_end = current_f + size - 1 + (1 if i < extra else 0)
            ranges.append((f_start, f_end))
            current_f = f_end + 1
        
        logger.debug(f"Split frame range {first}-{last} into {len(ranges)} parts: {ranges}")
        return ranges
    except Exception as e:
        logger.error(f"Failed to split frame range {first}-{last} into {parts} parts: {e}")
        return [(first, last)]


from PySide6.QtWidgets import *
from PySide6.QtCore import Signal, QObject, QThreadPool, QRunnable, Qt, QTimer, QThread, QSettings
from PySide6.QtGui import *

# --- UI Styling Constants ---
STYLE_PROGRESS_BAR_RUNNING = """
QProgressBar {
    background-color: #222;
    border: 1px solid #333;
    border-radius: 4px;
    text-align: center;
    color: #fff;
    font-weight: bold;
}
QProgressBar::chunk {
    background-color: qlineargradient(spread:pad, x1:0.487, y1:0, x2:0.481, y2:1, stop:0 rgba(255, 167, 64, 255), stop:1 rgba(205, 122, 24, 255));
    border-radius: 3px;
    border-style: solid;
    border-width: 1px;
    border-left-color: rgb(240, 140, 50);
    border-bottom-color: rgb(240, 140, 50);
}
"""

STYLE_PROGRESS_BAR_PAUSED = """
QProgressBar {
    background-color: #222;
    border: 1px solid #333;
    border-radius: 4px;
    text-align: center;
    color: #fff;
    font-weight: bold;
}
QProgressBar::chunk {
    background-color: qlineargradient(spread:pad, x1:0.487, y1:0, x2:0.481, y2:1, stop:0 rgba(140, 140, 140, 255), stop:1 rgba(100, 100, 100, 255));
    border-radius: 3px;
    border-style: solid;
    border-width: 1px;
    border-left-color: rgb(120, 120, 120);
    border-bottom-color: rgb(120, 120, 120);
}
"""

STYLE_PROGRESS_BAR_THIN = """
QProgressBar {
    background-color: #111;
    border: 1px solid #333;
    border-radius: 2px;
}
QProgressBar::chunk {
    background-color: #f29c36;
    border-radius: 1px;
}
"""

STYLE_TABLE = """
QTableWidget {
    background-color: #282828;
    color: #ccc;
    selection-background-color: #3e3e3e;
    selection-color: #eee;
    border: none;
}
QHeaderView::section {
    background-color: #333;
    color: #aaa;
    padding: 4px;
    border: 1px solid #222;
    font-weight: bold;
}
"""

import nuke
import nukescripts

PACKAGE_PATH = os.path.dirname(__file__)
CACHE_DIR = os.path.join(os.path.expanduser("~"), ".nuke")
DB_PATH = os.path.join(CACHE_DIR, "juicer_jobs.db")
SETTINGS_PATH = os.path.join(CACHE_DIR, "juicer_settings.ini")

if not os.path.exists(CACHE_DIR):
    os.makedirs(CACHE_DIR)


# --- Centralized SQLite Job Store ---
class JobStore:
    """Thread-safe SQLite job store with connection pooling."""
    
    def __init__(self, db_path):
        self.db_path = db_path
        self._local = threading.local()
        self._init_db()

    def _get_connection(self):
        """Get thread-local database connection."""
        if not hasattr(self._local, 'connection') or self._local.connection is None:
            try:
                conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False)
                conn.execute("PRAGMA journal_mode=WAL")  # Better concurrency
                conn.execute("PRAGMA foreign_keys=ON")
                self._local.connection = conn
            except sqlite3.Error as e:
                logger.error(f"Failed to create database connection: {e}")
                raise
        return self._local.connection

    @contextmanager
    def _transaction(self):
        """Context manager for safe database transactions."""
        conn = self._get_connection()
        try:
            yield conn
            conn.commit()
        except sqlite3.Error as e:
            conn.rollback()
            logger.error(f"Database transaction failed: {e}")
            raise
        finally:
            pass

    def _init_db(self):
        """Initialize database schema."""
        try:
            with self._transaction() as conn:
                conn.execute('''
                    CREATE TABLE IF NOT EXISTS jobs (
                        node_name TEXT PRIMARY KEY,
                        parent_name TEXT,
                        nuke_node TEXT,
                        script_path TEXT,
                        render_path TEXT,
                        frame_range TEXT,
                        status TEXT,
                        progress INTEGER,
                        pid INTEGER,
                        last_heartbeat REAL,
                        remaining_time TEXT,
                        frame_now TEXT,
                        continue_on_error INTEGER DEFAULT 1,
                        missing_only INTEGER DEFAULT 0,
                        total_frames INTEGER,
                        created_at REAL,
                        retry_count INTEGER DEFAULT 0
                    )
                ''')
                conn.execute('''
                    CREATE TABLE IF NOT EXISTS job_logs (
                        node_name TEXT PRIMARY KEY,
                        log_text TEXT
                    )
                ''')
                # Ensure nuke_node exists for users with older database versions
                try:
                    conn.execute("ALTER TABLE jobs ADD COLUMN nuke_node TEXT")
                except sqlite3.OperationalError:
                    pass  # Column already exists
                
                # Add missing columns if they don't exist
                for col, col_type in [('frame_now', 'TEXT'), ('remaining_time', 'TEXT'), 
                                     ('continue_on_error', 'INTEGER DEFAULT 1'), 
                                     ('missing_only', 'INTEGER DEFAULT 0'),
                                     ('total_frames', 'INTEGER'),
                                     ('created_at', 'REAL'),
                                     ('retry_count', 'INTEGER DEFAULT 0')]:
                    try:
                        conn.execute(f"ALTER TABLE jobs ADD COLUMN {col} {col_type}")
                    except sqlite3.OperationalError:
                        pass
                
                logger.info("Database initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            raise

    def update_job(self, node_name, **kwargs):
        """Update a job record with error handling."""
        if not kwargs:
            return
        
        try:
            fields = ", ".join([f"{k} = ?" for k in kwargs.keys()])
            values = list(kwargs.values()) + [time.time(), node_name]
            
            with self._transaction() as conn:
                cursor = conn.execute(
                    f"UPDATE jobs SET {fields}, last_heartbeat = ? WHERE node_name = ?", 
                    values
                )
                
                if cursor.rowcount == 0:
                    logger.debug(f"No job found to update: {node_name}")
        except sqlite3.Error as e:
            logger.error(f"Failed to update job {node_name}: {e}")
        except Exception as e:
            logger.error(f"Unexpected error updating job {node_name}: {e}")

    def upsert_job(self, data):
        """Insert or update a job record."""
        if not data or 'node_name' not in data:
            logger.warning("upsert_job called with invalid data")
            return
        
        try:
            data_clean = {k: v for k, v in data.items() if k != 'last_heartbeat'}
            columns = ", ".join(data_clean.keys()) + ", last_heartbeat"
            placeholders = ", ".join(["?"] * (len(data_clean) + 1))
            values = list(data_clean.values()) + [time.time()]
            
            with self._transaction() as conn:
                conn.execute(
                    f"INSERT OR REPLACE INTO jobs ({columns}) VALUES ({placeholders})", 
                    values
                )
        except sqlite3.Error as e:
            logger.error(f"Failed to upsert job {data.get('node_name', 'unknown')}: {e}")
        except Exception as e:
            logger.error(f"Unexpected error in upsert_job: {e}")

    def get_all_jobs(self):
        """Retrieve all job records with error handling."""
        try:
            with self._transaction() as conn:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    "SELECT * FROM jobs ORDER BY created_at ASC, node_name ASC"
                ).fetchall()
                return [{k: row[k] for k in row.keys()} for row in rows]
        except sqlite3.Error as e:
            logger.error(f"Failed to get all jobs: {e}")
            return []
        except Exception as e:
            logger.error(f"Unexpected error getting jobs: {e}")
            return []

    def get_job(self, node_name):
        """Retrieve a single job record."""
        try:
            with self._transaction() as conn:
                conn.row_factory = sqlite3.Row
                row = conn.execute(
                    "SELECT * FROM jobs WHERE node_name = ?", 
                    (node_name,)
                ).fetchone()
                
                if row:
                    return {k: row[k] for k in row.keys()}
                return None
        except sqlite3.Error as e:
            logger.error(f"Failed to get job {node_name}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error getting job {node_name}: {e}")
            return None

    def get_children(self, parent_name):
        """Retrieve all children for a specific parent."""
        try:
            with self._transaction() as conn:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    "SELECT * FROM jobs WHERE parent_name = ?", 
                    (parent_name,)
                ).fetchall()
                return [{k: row[k] for k in row.keys()} for row in rows]
        except Exception as e:
            logger.error(f"Failed to get children for {parent_name}: {e}")
            return []

    def delete_job(self, node_name):
        """Delete a job and its children."""
        try:
            with self._transaction() as conn:
                cursor = conn.execute(
                    "DELETE FROM jobs WHERE node_name = ? OR parent_name = ?", 
                    (node_name, node_name)
                )
                conn.execute(
                    "DELETE FROM job_logs WHERE node_name = ? OR node_name LIKE ?",
                    (node_name, f"{node_name}%")
                )
                logger.debug(f"Deleted {cursor.rowcount} job records and associated logs for {node_name}")
        except sqlite3.Error as e:
            logger.error(f"Failed to delete job {node_name}: {e}")
        except Exception as e:
            logger.error(f"Unexpected error deleting job {node_name}: {e}")
    
    def cleanup_stale_jobs(self, timeout=300):
        """Mark jobs as crashed if their heartbeat is too old."""
        try:
            cutoff = time.time() - timeout
            with self._transaction() as conn:
                conn.execute(
                    "UPDATE jobs SET status = 'Crashed' WHERE (status = 'Running' OR status LIKE 'Retrying %') AND last_heartbeat < ?",
                    (cutoff,)
                )
        except Exception as e:
            logger.error(f"Failed to cleanup stale jobs: {e}")

    def reset_store(self):
        """Drop all tables and recreate them to fresh state."""
        try:
            with self._transaction() as conn:
                conn.execute("DROP TABLE IF EXISTS jobs")
                conn.execute("DROP TABLE IF EXISTS job_logs")
            self._init_db()
            logger.info("Database store reset successfully.")
        except Exception as e:
            logger.error(f"Failed to reset database store: {e}")

    def append_job_log(self, node_name, log_text):
        """Append text to a job's log in the database."""
        try:
            with self._transaction() as conn:
                conn.execute('''
                    INSERT INTO job_logs (node_name, log_text)
                    VALUES (?, ?)
                    ON CONFLICT(node_name) DO UPDATE SET
                    log_text = log_text || ?
                ''', (node_name, log_text, log_text))
        except sqlite3.Error as e:
            logger.debug(f"Failed to append log for {node_name}: {e}")

    def get_job_log(self, node_name):
        """Retrieve the log text for a specific job."""
        try:
            with self._transaction() as conn:
                row = conn.execute("SELECT log_text FROM job_logs WHERE node_name = ?", (node_name,)).fetchone()
                return row[0] if row else ""
        except sqlite3.Error as e:
            logger.error(f"Failed to get log for {node_name}: {e}")
            return ""


class JuicerRender(QWidget):
    """Main UI panel for managing render jobs."""
    
    def __init__(self):
        super(JuicerRender, self).__init__()
        
        # Load settings
        self.settings = QSettings(SETTINGS_PATH, QSettings.IniFormat)
        saved_max = self.settings.value("max_concurrent_processes", 4, type=int)

        # Process concurrency management
        self.max_concurrent_processes = saved_max
        self.running_processes = {}  # Track active subprocesses
        
        # Database and state management
        self.db = JobStore(DB_PATH)
        self.managers = {}
        self.pending_sync_jobs = []
        # Track log window visibility state to support toggle operation
        self.log_visible = False
        
        # Lock for thread-safe operations
        self._ui_lock = threading.RLock()
        self._managers_lock = threading.RLock()
        
        # Cleanup stale jobs on startup
        self.db.cleanup_stale_jobs(timeout=300)
        
        # Initialize queue and log buffers
        self._queued_launches = {}
        self.task_logs = {}  # {node_name: [logs]}
        self.global_log_buffer = []  # [log_lines]
        
        self._setup_ui()
        self._start_refresh_timer()

    def _setup_ui(self):
        """Build the UI programmatically using PySide6."""
        self.setObjectName("JuicerRenderForm")
        self.resize(1022, 500)
        
        # Main layout
        self.main_v_layout = QVBoxLayout(self)
        # Reduced outer padding to ~25% of previous value (approx 3px)
        self.main_v_layout.setContentsMargins(3, 3, 3, 3)
        self.main_v_layout.setSpacing(5)
        
        # Top controls layout
        self.horizontalLayout = QHBoxLayout()
        self.horizontalLayout.setSpacing(15)
        
        self.queue_checkBox = QCheckBox("Queue Renders")
        self.queue_checkBox.hide()  # Hidden as per original logical state
        self.horizontalLayout.addWidget(self.queue_checkBox)
        
        # Auto Retry Checkbox
        self.auto_retry_checkBox = QCheckBox("Auto Retry")
        self.auto_retry_checkBox.setToolTip("Automatically retry failed or crashed renders")
        saved_auto_retry = self.settings.value("auto_retry", True, type=bool)
        self.auto_retry_checkBox.setChecked(saved_auto_retry)
        self.auto_retry_checkBox.stateChanged.connect(self.update_auto_retry_setting)
        self.horizontalLayout.addWidget(self.auto_retry_checkBox)
        
        # Post-render options
        self.horizontalLayout.addSpacing(10)
        self.horizontalLayout.addWidget(QLabel("After Render:"))
        self.post_render_combo = QComboBox()
        self.post_render_combo.addItems(["nothing", "restart", "shutdown", "sleep", "hibernate"])
        self.post_render_combo.setFixedWidth(85)
        self.post_render_combo.setToolTip("Action to perform after all renders (including retries) finish")
        self.horizontalLayout.addWidget(self.post_render_combo)
        self.horizontalLayout.addSpacing(10)
        
        self.remove_tasks_pushButton = QPushButton("Clean Up")
        self.remove_tasks_pushButton.setFixedWidth(100)
        self.remove_tasks_pushButton.clicked.connect(self.remove_tasks)
        self.horizontalLayout.addWidget(self.remove_tasks_pushButton)
        
        # Add Refresh Button
        self.refresh_pushButton = QPushButton("Refresh")
        self.refresh_pushButton.setFixedWidth(100)
        self.refresh_pushButton.clicked.connect(self.reload_ui)
        self.horizontalLayout.addWidget(self.refresh_pushButton)

        # Add Log Toggle Button
        self.log_toggle_pushButton = QPushButton("Show Log")
        self.log_toggle_pushButton.setFixedWidth(100)
        self.log_toggle_pushButton.setCheckable(True)
        self.log_toggle_pushButton.clicked.connect(self.toggle_log_window)
        self.horizontalLayout.addWidget(self.log_toggle_pushButton)
        
        self.horizontalLayout.addStretch()
        
        # Concurrency controls
        self.thread_label = QLabel("Max Concurrent:")
        self.thread_spinBox = QSpinBox()
        self.thread_spinBox.setRange(1, 8)
        self.thread_spinBox.setValue(self.max_concurrent_processes)
        self.thread_spinBox.setFixedWidth(99)
        self.thread_spinBox.setToolTip("Maximum concurrent Nuke instances (Max 8)")

        self.running_count_label = QLabel(f"Running: 0/{self.max_concurrent_processes}")
        self.running_count_label.setStyleSheet("color: #f29c36; font-weight: bold; margin-right: 10px;")

        self.apply_threads_pushButton = QPushButton("Apply")
        self.apply_threads_pushButton.setFixedWidth(100)
        self.apply_threads_pushButton.clicked.connect(self.update_thread_count)

        self.horizontalLayout.addWidget(self.thread_label)
        self.horizontalLayout.addWidget(self.thread_spinBox)
        self.horizontalLayout.addWidget(self.running_count_label)
        self.horizontalLayout.addWidget(self.apply_threads_pushButton)
        
        self.main_v_layout.addLayout(self.horizontalLayout)
        
        # Table Widget
        self.render_tableWidget = QTableWidget()
        self.render_tableWidget.setStyleSheet(STYLE_TABLE)
        self.render_tableWidget.setFrameShape(QFrame.NoFrame)
        self.render_tableWidget.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.render_tableWidget.setSelectionMode(QAbstractItemView.SingleSelection)
        self.render_tableWidget.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.render_tableWidget.setShowGrid(False)
        self.render_tableWidget.verticalHeader().setVisible(False)
        self.render_tableWidget.horizontalHeader().setStretchLastSection(True)
        self.render_tableWidget.mousePressEvent = self.table_mouse_press
        self.render_tableWidget.itemSelectionChanged.connect(self._update_log_filter)
        
        # Enable context menu
        self.render_tableWidget.setContextMenuPolicy(Qt.CustomContextMenu)
        self.render_tableWidget.customContextMenuRequested.connect(self.show_context_menu)
        
        self.render_tableWidget.setColumnCount(7)
        self.render_tableWidget.setHorizontalHeaderLabels([
            "Format", "Task", "Progress", "Frame Status", "Status", "Time Left", "Range"
        ])
        self.render_tableWidget.setColumnWidth(0, 50)
        self.render_tableWidget.setColumnWidth(1, 350)
        self.render_tableWidget.setColumnWidth(2, 350)
        
        self.main_v_layout.addWidget(self.render_tableWidget)
        
        # Setup log window
        self._setup_log_window()
        self.main_v_layout.addWidget(self.log_container)

    def _setup_log_window(self):
        """Setup the log window UI components."""
        # Create log container
        self.log_container = QWidget()
        # Made log container resizable by letting layout control height
        self.log_container.setMinimumHeight(100)
        
        # Log layout
        log_layout = QVBoxLayout(self.log_container)
        log_layout.setContentsMargins(2, 2, 2, 2)
        log_layout.setSpacing(2)
        
        # Log text area
        self.log_text_edit = QTextEdit()
        self.log_text_edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.log_text_edit.setReadOnly(True)
        # Use native Nukes UI look; avoid forcing a dark style here to preserve consistency
        # with the host application. If needed, set a font size hint instead of a full style.
        
        # Log controls layout
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(5)
        btn_layout.setContentsMargins(0, 0, 0, 0)
        
        # Clear log button
        clear_log_btn = QPushButton("Clear Log")
        clear_log_btn.setFixedHeight(22)
        clear_log_btn.clicked.connect(self.clear_log)
        btn_layout.addWidget(clear_log_btn)
        
        # Restart Demon button
        self.restart_demon_btn = QPushButton("Restart Demon")
        self.restart_demon_btn.setFixedHeight(22)
        self.restart_demon_btn.setToolTip("Restart the background worker daemon")
        self.restart_demon_btn.clicked.connect(self.restart_demon)
        btn_layout.addWidget(self.restart_demon_btn)
        
        # Reset Settings button
        self.reset_settings_btn = QPushButton("Reset Settings")
        self.reset_settings_btn.setFixedHeight(22)
        self.reset_settings_btn.setToolTip("Permanently reset all Juicer settings, config, and database logs")
        self.reset_settings_btn.clicked.connect(self.reset_juicer_settings)
        btn_layout.addWidget(self.reset_settings_btn)
        
        btn_layout.addStretch()
        log_layout.addLayout(btn_layout)
        log_layout.addWidget(self.log_text_edit)
        
        # Initially hidden
        self.log_container.setVisible(False)
        
        # Add custom logging handler
        self._setup_log_handler()
    
    def _setup_log_handler(self):
        """Setup custom logging handler to capture logs safely across threads."""
        class LogSignalCarrier(QObject):
            log_emitted = Signal(str, str)
            
        self.log_carrier = LogSignalCarrier()
        
        # Connect with QueuedConnection to guarantee execution on Nuke's GUI thread
        def append_log_safe(msg, color):
            try:
                self.log_text_edit.append(f'<span style="color: {color}">{msg}</span>')
                self.log_text_edit.verticalScrollBar().setValue(
                    self.log_text_edit.verticalScrollBar().maximum()
                )
            except RuntimeError:
                pass  # Ignore if widget is being destroyed on shutdown
                
        self.log_carrier.log_emitted.connect(append_log_safe, Qt.QueuedConnection)

        class QTextEditLogger(logging.Handler):
            def __init__(self, carrier):
                super().__init__()
                self.carrier = carrier
            
            def emit(self, record):
                try:
                    msg = self.format(record)
                    # Color-code based on level
                    if record.levelno == logging.ERROR:
                        color = "#f44747"  # Red for errors
                    elif record.levelno == logging.WARNING:
                        color = "#cca700"  # Yellow for warnings
                    elif record.levelno == logging.INFO:
                        color = "#6a9955"  # Green for info
                    else:
                        color = "#808080"  # Gray for debug
                    
                    # Emit signal to delegate execution safely to the GUI thread
                    self.carrier.log_emitted.emit(msg, color)
                except Exception:
                    pass
        
        # Add handler to logger
        self.log_handler = QTextEditLogger(self.log_carrier)
        self.log_handler.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(message)s'))
        logger.addHandler(self.log_handler)
    
    def toggle_log_window(self):
        """Toggle log window visibility."""
        self.log_visible = not self.log_visible
        self.log_container.setVisible(self.log_visible)
        self.log_toggle_pushButton.setText("Hide Log" if self.log_visible else "Show Log")
        
        # Auto-scroll when showing
        if self.log_visible:
            self.log_text_edit.verticalScrollBar().setValue(
                self.log_text_edit.verticalScrollBar().maximum()
            )
    
    def update_auto_retry_setting(self):
        """Save the auto retry setting when the checkbox state changes."""
        val = self.auto_retry_checkBox.isChecked()
        self.settings.setValue("auto_retry", val)
        self.settings.sync()
        logger.info(f"Juicer: Auto Retry updated to {val}")
    
    def clear_log(self):
        """Clear the log window and buffers."""
        self.log_text_edit.clear()
        self.global_log_buffer = []
        self.task_logs = {}

    def reset_juicer_settings(self):
        """Reset all Juicer configurations, history, and settings to factory defaults."""
        try:
            # Check for pending/running tasks in the queue or DB
            all_jobs = self.db.get_all_jobs()
            has_pending = False
            for job in all_jobs:
                if job.get('status') in ["Running", "Queued", "Paused"] or job.get('status', '').startswith("Retrying"):
                    has_pending = True
                    break
                    
            if has_pending or self.running_processes or self._queued_launches:
                QMessageBox.warning(self, "Reset Aborted", 
                                    "Cannot reset Juicer while there are active, paused, or queued tasks!")
                return
                
            reply = QMessageBox.question(self, "Reset Juicer", 
                                         "Are you sure you want to reset Juicer to its fresh install state?\n"
                                         "This will permanently delete all render history, jobs, and settings.",
                                         QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if reply != QMessageBox.Yes:
                return

            logger.info("Performing factory reset...")
            
            # 1. Clear UI table and logs
            self.render_tableWidget.setRowCount(0)
            self.clear_log()
            
            # 2. Reset Settings
            self.settings.clear()
            self.settings.sync()
            
            # Remove settings file if possible
            if os.path.exists(SETTINGS_PATH):
                try:
                    os.remove(SETTINGS_PATH)
                except Exception:
                    pass
            
            # 3. Reset Database tables
            self.db.reset_store()
            
            # 4. Restore defaults for local state variables
            self.max_concurrent_processes = 4
            self.thread_spinBox.setValue(4)
            self.auto_retry_checkBox.setChecked(True)
            self.post_render_combo.setCurrentText("nothing")
            
            logger.info("Juicer has been successfully reset to factory defaults.")
            QMessageBox.information(self, "Reset Complete", "Juicer has been successfully reset to factory defaults!")
            
        except Exception as e:
            logger.error(f"Error resetting Juicer settings: {e}")
            QMessageBox.critical(self, "Reset Error", f"An error occurred while resetting: {e}")

    def restart_demon(self):
        """Force restart the background worker daemon."""
        try:
            logger.info("Restarting Juicer demon...")
            if sys.platform == 'win32':
                import subprocess
                cmd = 'powershell -NoProfile -Command "Get-WmiObject Win32_Process | Where-Object { $_.CommandLine -match \'juicer_worker.py\' -and $_.ProcessId -ne $PID } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"'
                subprocess.Popen(cmd, shell=True, creationflags=0x08000000)
            
            def _start_worker():
                try:
                    import subprocess
                    import sys
                    import nuke
                    import os
                    worker_path = os.path.join(os.path.dirname(__file__), "juicer_worker.py")
                    nuke_exe = nuke.env['ExecutablePath']
                    subprocess.Popen([nuke_exe, "-t", worker_path], creationflags=0x08000000, close_fds=True)
                except Exception as ex:
                    logger.error(f"Failed to start worker: {ex}")
            
            QTimer.singleShot(2000, _start_worker)
            logger.info("Demon restart initiated.")
        except Exception as e:
            logger.error(f"Failed to restart demon: {e}")

    def _on_task_log(self, msg, node_name):
        """Handle log messages from individual render tasks."""
        # Persist log batch directly to SQLite database for cross-session survival
        self.db.append_job_log(node_name, msg + "\n")
        lines = msg.split("\n")
        for line in lines:
            if not line:
                continue
            # Store in per-task buffer
            if node_name not in self.task_logs:
                self.task_logs[node_name] = []
            self.task_logs[node_name].append(line)
            if len(self.task_logs[node_name]) > 500:
                self.task_logs[node_name].pop(0)
                
            # Store in global buffer with tag
            tagged_msg = f'<span style="color: #808080">[{node_name}]</span> {line}'
            self.global_log_buffer.append(tagged_msg)
            if len(self.global_log_buffer) > 2000:
                self.global_log_buffer.pop(0)
                
            # Update UI if current filter matches
            selected_nodes = self._get_selected_node_names()
            if not selected_nodes or node_name in selected_nodes:
                self.log_text_edit.append(tagged_msg)
                if self.log_visible:
                    self.log_text_edit.verticalScrollBar().setValue(
                        self.log_text_edit.verticalScrollBar().maximum()
                    )

    def _get_selected_node_names(self):
        """Identify which node names are currently selected."""
        try:
            selected_items = self.render_tableWidget.selectedItems()
            if not selected_items:
                return []
                
            selected_names = []
            rows = set(item.row() for item in selected_items)
            
            for row in rows:
                name_item = self.render_tableWidget.item(row, 1)
                if not name_item: continue
                
                node_name = name_item.data(Qt.UserRole)
                if not node_name: continue
                
                selected_names.append(node_name)
                
                # Fetch children directly from the DB to be 100% robust
                children = self.db.get_children(node_name)
                for c in children:
                    if c.get('node_name'):
                        selected_names.append(c['node_name'])
                    
                for other_name, other_mgr in self.managers.items():
                    if getattr(other_mgr, 'parent_name', None) == node_name:
                        selected_names.append(other_name)
            
            return list(set(selected_names))
        except Exception as e:
            logger.error(f"Error in _get_selected_node_names: {e}")
            return []

    def _update_log_filter(self):
        """Re-populate log window based on current table selection."""
        try:
            selected_names = self._get_selected_node_names()
            
            # Expand parents to include children for filtering
            filter_names = set(selected_names)
            for name in selected_names:
                if not name:
                    continue
                children = self.db.get_children(name)
                for c in children:
                    if c.get('node_name'):
                        filter_names.add(c['node_name'])
                        
            self.log_text_edit.clear()
            
            if not selected_names:
                # Show everything
                for line in self.global_log_buffer:
                    self.log_text_edit.append(line)
            else:
                # Show persisted logs of the selected tasks and their children from the database!
                html_parts = []
                for name in filter_names:
                    log_text = self.db.get_job_log(name)
                    if log_text:
                        for line in log_text.splitlines():
                            if line:
                                # Escape HTML characters to prevent rendering glitches
                                escaped = line.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                                tagged_msg = f'<span style="color: #808080">[{name}]</span> {escaped}'
                                html_parts.append(tagged_msg)
                
                if html_parts:
                    self.log_text_edit.setHtml("<br>".join(html_parts))
        except Exception as e:
            logger.error(f"Error in _update_log_filter: {e}")
        
        # Scroll to bottom
        self.log_text_edit.verticalScrollBar().setValue(
            self.log_text_edit.verticalScrollBar().maximum()
        )

    def show_context_menu(self, position):
        """Show context menu for the selected task."""
        row = self.render_tableWidget.rowAt(position.y())
        if row == -1:
            return
            
        item = self.render_tableWidget.item(row, 1)
        if not item:
            return
            
        node_name = item.data(Qt.UserRole)
        manager = self.managers.get(node_name)
        if not manager:
            return
            
        menu = QMenu(self)
        menu.setStyleSheet("QMenu { background-color: #2b2b2b; color: #dcdcdc; border: 1px solid #3c3c3c; padding: 5px; }"
                          "QMenu::item { padding: 5px 25px 5px 20px; }"
                          "QMenu::item:selected { background-color: #3e3e3e; }")
        
        # 1. Master Task Options
        if not manager.is_chunk:
            menu.addAction("Open Render Folder", manager.open_render_folder)
            menu.addAction("Retry Missing Frames", manager.retry_missing_frames)
            menu.addSeparator()
            
        # 2. Shared Options (Pause / Resume) always visible
        menu.addAction("Pause Task", lambda: manager.set_paused_state(pause=True, auto=False))
        menu.addAction("Resume Task", lambda: manager.set_paused_state(pause=False, auto=False))
        
        # 3. Retry (if failed)
        status = manager.status_label.text().strip()
        if "Failed" in status or "Crashed" in status:
            menu.addAction("Retry Task", manager.retry_task)
            
        # 4. Delete (Master only)
        if not manager.is_chunk:
            menu.addSeparator()
            menu.addAction("Delete Task", manager.delete_kill_task)
        
        menu.exec_(self.render_tableWidget.viewport().mapToGlobal(position))

    def _update_running_label(self):
        """Update the running count label based on global database state."""
        try:
            with self._managers_lock:
                all_jobs = self.db.get_all_jobs()
                
                total_pids = 0
                running = 0
                queued = 0
                
                for job in all_jobs:
                    # We only count chunks (tasks with parents) since masters are just containers
                    if job.get('parent_name'):
                        stat = job.get('status', '')
                        if job.get('pid', 0) > 0:
                            total_pids += 1
                        
                        if stat == "Running" or stat.startswith("Retrying"):
                            running += 1
                        elif stat == "Queued":
                            queued += 1
                
                max_r = self.max_concurrent_processes
                label_text = f"Running: {running}/{max_r}  |  PIDs: {total_pids}/{max_r}  |  Queued: {queued}"
                self.running_count_label.setText(label_text)
                
                # Color coding: Red if we are at or over any limit
                if (max_r > 0 and running >= max_r) or (max_r > 0 and total_pids >= max_r):
                    self.running_count_label.setStyleSheet("color: #ff4444; font-weight: bold; margin-right: 10px;")
                else:
                    self.running_count_label.setStyleSheet("color: #f29c36; font-weight: bold; margin-right: 10px;")
        except Exception as e:
            logger.debug(f"Error updating label: {e}")

    def _get_global_running_count(self):
        """Count the total number of running chunks across ALL Nuke instances using the database."""
        try:
            count = 0
            for job in self.db.get_all_jobs():
                if job.get('parent_name'):
                    stat = job.get('status', '')
                    if stat == "Running" or stat.startswith("Retrying"):
                        pid = job.get('pid')
                        if pid and pid > 0:
                            if not is_pid_running(pid):
                                self.db.update_job(job['node_name'], status="Crashed")
                                continue
                        else:
                            if time.time() - job.get('last_heartbeat', 0) > 30:
                                self.db.update_job(job['node_name'], status="Crashed")
                                continue
                        count += 1
            return count
        except Exception:
            return 0

    def _check_queue(self, sync_from_db=False):
        """Process post-render actions and auto-retry logic based on DB state."""
        with self._managers_lock:
            global_running = self._get_global_running_count()
            all_jobs = self.db.get_all_jobs()

            # Auto-retry logic: If idle, pick ONE failed task to retry (up to 2 times)
            if self.auto_retry_checkBox.isChecked() and global_running == 0:
                retry_candidates = []
                for j in all_jobs:
                    if j.get('parent_name') and j.get('status') in ["Failed", "Crashed"] and j.get('retry_count', 0) < 2:
                        pid = j.get('pid')
                        if pid and pid > 0 and is_pid_running(pid):
                            continue
                        retry_candidates.append(j)
                        
                if retry_candidates:
                    target = retry_candidates[0]
                    name = target['node_name']
                    new_retry_count = target.get('retry_count', 0) + 1
                    logger.info(f"Auto-retrying failed task (Attempt {new_retry_count}/2): {name}")
                    
                    self.db.update_job(name, status="Queued", retry_count=new_retry_count, progress=0)
                    mgr = self.managers.get(name)
                    if mgr:
                        mgr._ensure_worker_running()

            # Post-render action check
            if global_running == 0:
                if all_jobs:
                    has_active = any(j.get('status') in ["Running", "Queued"] or j.get('status', '').startswith("Retrying") for j in all_jobs)
                    has_retry_potential = any(
                        j.get('parent_name') and j.get('status') in ["Failed", "Crashed"] 
                        and j.get('retry_count', 0) < 2 
                        for j in all_jobs
                    )
                    
                    if not has_active and not has_retry_potential:
                        self._handle_post_render_action()

        self._update_running_label()

    def _handle_post_render_action(self):
        """Execute system command after render completion."""
        action = self.post_render_combo.currentText()
        if action == "nothing":
            return
            
        # Reset to avoid re-triggering
        self.post_render_combo.setCurrentText("nothing")
        
        logger.info(f"Executing post-render action: {action}")
        import subprocess
        
        try:
            if action == "shutdown":
                # Use 30s delay for faster feedback, but still give time to cancel
                subprocess.Popen("shutdown /s /t 30 /c \"Juicer: All renders finished. Shutting down in 30s.\"", shell=True)
            elif action == "restart":
                subprocess.Popen("shutdown /r /t 30 /c \"Juicer: All renders finished. Restarting in 30s.\"", shell=True)
            elif action == "sleep":
                # More robust PowerShell command for sleep
                cmd = "powershell -windowstyle hidden -command \"Add-Type -Assembly 'System.Windows.Forms'; [System.Windows.Forms.Application]::SetSuspendState('Suspend', $false, $false)\""
                subprocess.Popen(cmd, shell=True)
            elif action == "hibernate":
                subprocess.Popen("shutdown /h", shell=True)
        except Exception as e:
            logger.error(f"Failed to execute post-render action {action}: {e}")

    def _start_refresh_timer(self):
        """Start the periodic refresh timer."""
        self.timer = QTimer()
        self.timer.timeout.connect(self.refresh_task_sync)
        self.timer.start(5000)

    def closeEvent(self, event):
        """Handle window close event - cleanup all running jobs."""
        try:
            logger.info("Shutting down JuicerRender panel...")
            if hasattr(self, 'timer'):
                self.timer.stop()
            
            logger.info("JuicerRender closed successfully. Background renders will continue.")
            event.accept()
        except Exception as e:
            logger.error(f"Error during close: {e}")
            event.accept()

    def update_thread_count(self):
        """Update the maximum concurrent processes and process queue."""
        val = self.thread_spinBox.value()
        old_max = self.max_concurrent_processes
        self.max_concurrent_processes = val
        
        # Save setting
        self.settings.setValue("max_concurrent_processes", val)
        self.settings.sync()
        
        logger.info(f"Juicer: Max concurrent processes updated from {old_max} to {val}")
        
        # Trigger a full reload to ensure everything is synced and new jobs start
        self.reload_ui()
        
        # If we reduced the limit and have too many running, log a warning
        if len(self.running_processes) > val:
            logger.warning(f"Currently running {len(self.running_processes)} processes, which exceeds new limit {val}")

    def table_mouse_press(self, event):
        """Clear selection when clicking on empty space."""
        item = self.render_tableWidget.itemAt(event.pos())
        if not item:
            self.render_tableWidget.clearSelection()
        QTableWidget.mousePressEvent(self.render_tableWidget, event)

    def reload_ui(self):
        """Hard refresh: Clear UI and re-fetch ALL data from DB."""
        try:
            logger.debug("Reloading UI...")
            with self._managers_lock:
                self.pending_sync_jobs = []
                # Preserve managers for running processes so we can still control them
                # (e.g. for auto-pausing when limit is reduced)
                current_running = set(self.running_processes.keys())
                self.managers = {name: mgr for name, mgr in self.managers.items() if name in current_running}
            
            # Clear the table but keep the rows for running processes if they exist? 
            # Actually, reload_ui usually clears the whole table. 
            # The refresh_task_sync will recreate/re-add them.
            self.render_tableWidget.setRowCount(0)
            
            # Reset managers so they can be accurately re-added by refresh_task_sync in the correct sorted order
            table = self.render_tableWidget
            for mgr in self.managers.values():
                mgr._cached_row = -1
                mgr._init_ui_elements()
                mgr.last_progress = -1
                mgr.last_status = ""
                mgr.last_time = ""
                mgr.last_frame_label = ""

            self.refresh_task_sync()
            
            # Manual refresh triggers a full queue sync/healing
            self._check_queue(sync_from_db=True)
        except Exception as e:
            logger.error(f"Error reloading UI: {e}")

    def refresh_task_sync(self):
        """High-speed data fetch and aggregation with thread safety."""
        try:
            all_jobs = self.db.get_all_jobs()
            if not all_jobs:
                return
            
            job_map = {j['node_name']: j for j in all_jobs}

            # First pass: Handle aggregation for parents
            for job in all_jobs:
                parent_name = job.get('parent_name')
                if parent_name and parent_name in job_map:
                    parent = job_map[parent_name]
                    if 'child_statuses' not in parent:
                        parent['child_statuses'] = []
                    if 'child_times' not in parent:
                        parent['child_times'] = []
                    if 'child_progress' not in parent:
                        parent['child_progress'] = []

                    parent['child_progress'].append(job.get('progress', 0))
                    parent['child_statuses'].append(job.get('status', 'Unknown'))

                    # Collect remaining times
                    t_str = job.get('remaining_time')
                    if t_str and "m" in t_str:
                        try:
                            m_part, s_part = t_str.replace("s", "").split("m")
                            secs = int(m_part.strip()) * 60 + int(s_part.strip())
                            parent['child_times'].append(secs)
                        except Exception:
                            pass

            # Calculate parent aggregates
            for node_name, job in job_map.items():
                if 'child_progress' in job and job['child_progress']:
                    prog_list = job['child_progress']
                    job['progress'] = int(sum(prog_list) / len(prog_list))

                    # Average remaining time
                    if job.get('child_times'):
                        avg_t = sum(job['child_times']) / len(job['child_times'])
                        job['remaining_time'] = f"{int(avg_t//60)}m {int(avg_t%60)}s"
                    else:
                        job['remaining_time'] = "N/A"

                    # Determine parent status
                    if all(p == 100 for p in job['child_progress']):
                        job['status'] = "Done"
                        job['remaining_time'] = "0m 0s"
                    elif any(s == "Running" or s.startswith("Retrying") for s in job.get('child_statuses', [])):
                        job['status'] = "Running"
                    elif all(s == "Queued" for s in job.get('child_statuses', [])):
                        job['status'] = "Queued"

            # Process updates synchronously to guarantee correct order and eliminate random separation
            if not self.render_tableWidget or not self.render_tableWidget.isVisible():
                return
                
            with self._managers_lock:
                # Iterate using all_jobs to strictly preserve the parent->child DB order
                for job in all_jobs:
                    node_name = job['node_name']
                    job_data = job_map.get(node_name, job)
                    
                    if node_name not in self.managers:
                        self.managers[node_name] = UpdateRenderWidget(self, None, task_data=job_data)
                    else:
                        manager = self.managers[node_name]
                        try:
                            # Re-insert cleanly if missing (e.g. after a reload_ui)
                            if manager.get_my_row() == -1:
                                row = self.render_tableWidget.rowCount()
                                if manager.is_chunk:
                                    row = manager._find_insert_row_for_chunk(self.render_tableWidget)
                                self.render_tableWidget.insertRow(row)
                                manager.initialize_ui(row)
                                manager._cached_row = row
                                
                            if not manager.is_owner:
                                manager.update_from_data(job_data)
                            else:
                                manager.check_heartbeat_locally()
                                manager.update_from_data(job_data)
                        except RuntimeError as e:
                            # Widget was deleted, recreate
                            logger.debug(f"Recreating manager for {node_name}: {e}")
                            self.managers[node_name] = UpdateRenderWidget(self, None, task_data=job_data)
                
                # Sync order numbers dynamically on format column
                self.update_order_numbers()
            
            with self._ui_lock:
                self.pending_sync_jobs = []
                
        except Exception as e:
            logger.error(f"Error in refresh_task_sync: {e}")

    def update_order_numbers(self):
        """Update the order numbers in Column 0 for all parent tasks."""
        try:
            table = self.render_tableWidget
            master_idx = 1
            for r in range(table.rowCount()):
                item = table.item(r, 1)  # Get node_name from Column 1
                if item:
                    node_name = item.data(Qt.UserRole)
                    manager = self.managers.get(node_name)
                    if manager and not manager.is_chunk:
                        # Find the QLabel inside the format container at Column 0
                        cell_widget = table.cellWidget(r, 0)
                        if cell_widget:
                            # It's a container with order_label as first child
                            label = cell_widget.findChild(QLabel)
                            if label:
                                label.setText(str(master_idx))
                                master_idx += 1
        except Exception as e:
            logger.debug(f"Error updating order numbers: {e}")

    def process_next_sync_item(self):
        """Deprecated: Replaced by synchronous updates in refresh_task_sync for accurate sorting."""
        pass

    def remove_tasks(self):
        """Remove completed/failed tasks efficiently and clean up untracked zombie processes.
        Clears root tasks (and their sub-tasks) only if the entire task tree is finished.
        """
        try:
            # Also clear logs during cleanup
            self.clear_log()
            
            logger.info("Cleaning up finished tasks and untracked zombies...")
            
            # 1. Fetch all jobs and identify parents/children
            all_jobs = self.db.get_all_jobs()
            
            if all_jobs:
                job_map = {j['node_name']: j for j in all_jobs}
                parent_child_map = {}
                for job in all_jobs:
                    p_name = job.get('parent_name')
                    if p_name:
                        if p_name not in parent_child_map:
                            parent_child_map[p_name] = []
                        parent_child_map[p_name].append(job)

                # 2. Identify root tasks that should be removed
                # Only remove tasks that are completely successful. 
                # Failed/Crashed ones are kept for easier retrying.
                finished_statuses = ["Done"]
                root_tasks_to_remove = []
                all_targets = []

                for job in all_jobs:
                    if job.get('parent_name') is None:
                        node_name = job['node_name']
                        children = parent_child_map.get(node_name, [])
                        
                        is_removable = False
                        if children:
                            # Task with sub-chunks: only remove if ALL children are finished
                            if all(c.get('status') in finished_statuses for c in children):
                                is_removable = True
                        else:
                            # Standalone task: remove if its own status is finished
                            if job.get('status') in finished_statuses:
                                is_removable = True
                        
                        if is_removable:
                            root_tasks_to_remove.append(node_name)
                            all_targets.append(node_name)
                            # Also target all children of this removable parent
                            for c in children:
                                all_targets.append(c['node_name'])

                if all_targets:
                    logger.info(f"Removing {len(root_tasks_to_remove)} completed task group(s) ({len(all_targets)} total rows)...")

                    # 3. Batch delete: using delete_kill_task with cascade suppressed to avoid recursion
                    for node_name in set(all_targets):
                        with self._managers_lock:
                            manager = self.managers.get(node_name)
                            if manager:
                                try:
                                    # Pass cascade_parent=False to prevent recursive calls during batch
                                    manager.delete_kill_task(cascade_parent=False)
                                except Exception as e:
                                    logger.error(f"Error removing {node_name}: {e}")
                            else:
                                # Direct database and UI cleanup for unmanaged tasks
                                self.db.delete_job(node_name)
                    
                    # 4. Final UI hard-sync to ensure everything matches the DB state
                    self.reload_ui()
                    logger.info("Finished clearing tasks.")
                else:
                    logger.info("No completed task groups found to remove.")
            else:
                logger.info("No tasks in the list.")

            # 5. Clean up zombie terminal Nuke processes (Windows only)
            if sys.platform == 'win32':
                try:
                    # Collect currently tracked PIDs to avoid killing them
                    active_pids = []
                    if all_jobs:
                        active_pids = [j.get('pid') for j in all_jobs if j.get('pid') and j.get('pid') > 0]
                    
                    self._kill_zombie_processes(active_pids)
                except Exception as e:
                    logger.debug(f"Failed to trigger zombie cleanup: {e}")
            
        except Exception as e:
            logger.error(f"Error in remove_tasks: {e}")

    def _kill_zombie_processes(self, active_tracked_pids):
        """Safely find and kill orphaned Nuke processes while protecting GUI frame servers."""
        import ctypes
        import subprocess
        import os

        logger.info("Scanning for true zombie processes...")
        gui_pids = set()
        
        # 1. Identify all active Nuke GUI instances using window titles
        try:
            ps_cmd = 'Get-Process nuke* | Select-Object Id, MainWindowTitle | Format-List'
            # Note: CREATE_NO_WINDOW (0x08000000) prevents powershell from flashing a window
            output = subprocess.check_output(['powershell', '-NoProfile', '-Command', ps_cmd], 
                                          text=True, creationflags=0x08000000)
            
            current_id = None
            for line in output.split('\n'):
                line = line.strip()
                if line.startswith('Id'):
                    try:
                        current_id = int(line.split(':', 1)[1].strip())
                    except:
                        pass
                elif line.startswith('MainWindowTitle'):
                    title = line.split(':', 1)[1].strip()
                    if title and current_id:
                        gui_pids.add(current_id)
        except Exception as e:
            logger.debug(f"PowerShell GUI check failed: {e}")

        # Protect current GUI process explicitly
        gui_pids.add(os.getpid())
        
        # 2. Take a fast, native process snapshot to map parent-child relationships
        TH32CS_SNAPPROCESS = 0x00000002
        class PROCESSENTRY32(ctypes.Structure):
            _fields_ = [("dwSize", ctypes.c_uint32),
                        ("cntUsage", ctypes.c_uint32),
                        ("th32ProcessID", ctypes.c_uint32),
                        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_uint32)),
                        ("th32ModuleID", ctypes.c_uint32),
                        ("cntThreads", ctypes.c_uint32),
                        ("th32ParentProcessID", ctypes.c_uint32),
                        ("pcPriClassBase", ctypes.c_long),
                        ("dwFlags", ctypes.c_uint32),
                        ("szExeFile", ctypes.c_char * 260)]

        kernel32 = ctypes.windll.kernel32
        hProcessSnap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if hProcessSnap == -1:
            return

        pe32 = PROCESSENTRY32()
        pe32.dwSize = ctypes.sizeof(PROCESSENTRY32)
        
        processes = {} # pid -> ppid
        nuke_pids = set()
        
        if kernel32.Process32First(hProcessSnap, ctypes.byref(pe32)):
            while True:
                pid = pe32.th32ProcessID
                ppid = pe32.th32ParentProcessID
                processes[pid] = ppid
                try:
                    name = pe32.szExeFile.decode('utf-8', 'ignore').lower()
                    if 'nuke' in name:
                        nuke_pids.add(pid)
                except:
                    pass
                if not kernel32.Process32Next(hProcessSnap, ctypes.byref(pe32)):
                    break
        kernel32.CloseHandle(hProcessSnap)

        # 3. Filter zombies by protecting GUIs, their children, and tracked tasks
        protected = set(active_tracked_pids).union(gui_pids)
        zombies_to_kill = []
        
        for pid in nuke_pids:
            if pid in protected:
                continue
            # If the process's parent is an actively tracked Juicer render, spare it.
            # We explicitly do NOT protect children of the GUI (frame servers), 
            # allowing them to be flushed out as requested.
            ppid = processes.get(pid, 0)
            if ppid in active_tracked_pids:
                continue
            zombies_to_kill.append(pid)

        # 4. Terminate identified true zombies
        if zombies_to_kill:
            logger.info(f"Terminating {len(zombies_to_kill)} orphaned zombie PIDs: {zombies_to_kill}")
            for z_pid in zombies_to_kill:
                try:
                    subprocess.Popen(['taskkill', '/F', '/T', '/PID', str(z_pid)], 
                                   shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except Exception as e:
                    logger.debug(f"Failed to kill zombie {z_pid}: {e}")
        else:
            logger.info("No true zombie processes found.")


class UpdateRenderWidget:
    """Manages the UI and execution lifecycle for a single render task."""
    
    def __init__(self, render_panel_obj, node, frame_range=None, task_data=None, chunks=1, script_path=None,
                 missing_only=False, continue_on_error=True, nuke_node=None):
        try:
            self.node = node
            self._cached_row = -1

            # Robustly resolve the actual JuicerRender widget instance
            if hasattr(render_panel_obj, 'db'):
                self.multi_render_obj = render_panel_obj
            else:
                try:
                    self.multi_render_obj = render_panel_obj.customKnob.getObject().widget
                except Exception as e:
                    logger.error(f"Failed to resolve render panel: {e}")
                    self.multi_render_obj = render_panel_obj

            self.db = self.multi_render_obj.db
            self.is_chunk = bool(task_data.get('parent_name')) if task_data else False
            self.is_owner = node is not None and not self.is_chunk
            self.is_paused = False
            self.is_auto_paused = False
            self.is_expanded = True
            self.cached_pid = task_data.get("pid") if task_data else None
            
            # Feature flags
            if task_data:
                self.missing_only = bool(task_data.get("missing_only", False))
                self.continue_on_error = bool(task_data.get("continue_on_error", True))
            else:
                self.missing_only = missing_only
                self.continue_on_error = continue_on_error

            # Cache for performance optimizations
            self.last_progress = -1
            self.last_status = ""
            self.last_time = ""
            self.last_frame_label = ""
            self.last_heartbeat_time = 0

            # UI Elements
            self._init_ui_elements()

            # Initialize task data
            if task_data:
                self._init_from_task_data(task_data)
            else:
                self._init_from_node(node, frame_range, script_path, nuke_node)

            # Register manager
            self.multi_render_obj.managers[self.node_name] = self

            # Determine chunk count
            if self.is_owner:
                self.chunks_count = chunks
            else:
                parent_id = self.parent_name or self.node_name
                self.chunks_count = len([
                    j for j in self.db.get_all_jobs() 
                    if j.get('parent_name') == parent_id
                ])

            # Setup UI row
            row = self.get_my_row()
            self._cached_row = row
            if row == -1:
                table = self.multi_render_obj.render_tableWidget
                row = table.rowCount()

                # Smart sorting: Insert chunks after their parent
                if self.is_chunk:
                    row = self._find_insert_row_for_chunk(table)

                table.insertRow(row)
                self.initialize_ui(row)
                self._cached_row = row

            # Start or update rendering
            if self.is_owner:
                self.start_parallel_render(chunks)
            elif task_data:
                self.update_from_data(task_data)
                
        except Exception as e:
            logger.error(f"Error initializing UpdateRenderWidget: {e}")
            raise

    def _init_ui_elements(self):
        """Initialize UI element references."""
        self.progress_bar = QProgressBar()
        self.control_widget = QWidget()
        self.control_layout = QHBoxLayout()
        self.open_button = QPushButton()
        self.pause_button = QPushButton()
        self.stop_button = QPushButton()
        self.retry_button = QPushButton()

        self.status_label = QLabel()
        self.frame_label = QLabel()
        self.toggle_btn = QPushButton("+") if not self.is_chunk else None

    def _init_from_task_data(self, task_data):
        """Initialize from database task data."""
        self.node_name = task_data.get("node_name")
        self.parent_name = task_data.get("parent_name")
        self.nuke_node = task_data.get("nuke_node")
        self.render_path = task_data.get("render_path")
        self.frame_range = task_data.get("frame_range")
        self.script_path = task_data.get("script_path")
        self.missing_only = bool(task_data.get("missing_only", 0))
        self.continue_on_error = bool(task_data.get("continue_on_error", 1))
        self._parse_frame_range()

    def _init_from_node(self, node, frame_range, script_path, nuke_node=None):
        """Initialize from Nuke node."""
        try:
            self.nuke_node = nuke_node or node.fullName()
            self.parent_name = None
            self.render_path = node['file'].value()
            self.script_path = script_path or nuke.scriptName()
            self.frame_range = frame_range

            # Create unique ID
            clean_name = get_clean_name(self.render_path)
            uid = f"{self.script_path}:{self.nuke_node}"
            self.node_name = f"{clean_name}|{uid}" if clean_name else uid

            # Check for existing jobs with same render path
            self._check_overwrite_guard()
            self._parse_frame_range()
        except Exception as e:
            logger.error(f"Error initializing from node: {e}")
            raise

    def _parse_frame_range(self):
        """Parse frame range string into first/last frame."""
        try:
            if "-" in str(self.frame_range):
                self.first_frame, self.last_frame = map(int, self.frame_range.split("-"))
            else:
                self.first_frame = self.last_frame = int(self.frame_range)
        except Exception as e:
            logger.warning(f"Failed to parse frame range '{self.frame_range}': {e}")
            self.first_frame = self.last_frame = 0

    def _check_overwrite_guard(self):
        """Check if render path is already being used by another active job."""
        # Removed blocking nuke.ask as it causes multiple popups during refresh/retry.
        # Overwrite protection is now handled primarily at the submission dialog level.
        pass

    def open_render_folder(self):
        """Open the folder containing the render files."""
        try:
            if not self.render_path:
                return
            folder = os.path.dirname(self.render_path)
            # Normalize path slashes for Windows UNC support
            folder = os.path.normpath(folder)
            
            if os.path.exists(folder):
                if sys.platform == 'win32':
                    os.startfile(folder)
                else:
                    nukescripts.start(folder)
            else:
                logger.warning(f"Render folder does not exist: {folder}")
        except Exception as e:
            logger.error(f"Failed to open render folder: {e}")

    def _find_insert_row_for_chunk(self, table):
        """Find the correct row position to insert a chunk after its parent."""
        for r in range(table.rowCount()):
            item = table.item(r, 1)
            if item and item.data(Qt.UserRole) == self.parent_name:
                row = r + 1
                while row < table.rowCount():
                    next_item = table.item(row, 1)
                    if next_item:
                        next_node = next_item.data(Qt.UserRole)
                        parent_info = self.db.get_job(next_node)
                        if parent_info and parent_info.get('parent_name') == self.parent_name:
                            row += 1
                        else:
                            break
                    else:
                        break
                return row
        return table.rowCount()

    def get_my_row(self):
        """Get the current row index in the table. Uses cache if possible."""
        if self._cached_row != -1:
            table = self.multi_render_obj.render_tableWidget
            if self._cached_row < table.rowCount():
                item = table.item(self._cached_row, 1)
                if item and item.data(Qt.UserRole) == self.node_name:
                    return self._cached_row
        
        table = self.multi_render_obj.render_tableWidget
        for r in range(table.rowCount()):
            item = table.item(r, 1)
            if item and item.data(Qt.UserRole) == self.node_name:
                self._cached_row = r
                return r
        return -1

    def initialize_ui(self, row):
        table = self.multi_render_obj.render_tableWidget

        # Progress Bar Styling
        self.progress_bar.setMinimumWidth(230)
        self.progress_bar.setAlignment(Qt.AlignCenter)

        if not self.is_chunk:
            # Full Master Bar
            self.progress_bar.setTextVisible(True)
            self.progress_bar.setFormat("%p%")
            self.progress_bar.setMaximumHeight(22)
            self.progress_bar.setStyleSheet(STYLE_PROGRESS_BAR_RUNNING)
        else:
            # Ultra-thin sub-task line
            self.progress_bar.setTextVisible(False)
            self.progress_bar.setMaximumHeight(8)
            self.progress_bar.setStyleSheet(STYLE_PROGRESS_BAR_THIN)

        # Wrap everything in a container to enforce vertical centering
        bar_container = QWidget()
        bar_layout = QVBoxLayout(bar_container)
        bar_layout.setContentsMargins(5, 0, 5, 0)
        bar_layout.setAlignment(Qt.AlignCenter)
        bar_layout.addWidget(self.progress_bar)

        # Name Column
        label_text = self.node_name.split("|")[0]
        ext_tag = ""
        if not self.is_chunk and self.render_path:
            ext = os.path.splitext(self.render_path.lower())[1]
            ext_tag = ext.lstrip('.').upper()

        if self.is_chunk:
            chunk_num = self.node_name.split("_part_")[-1]
            label_text = f"Part {chunk_num}"

        # Column 0: Format / Order number Column
        format_container = QWidget()
        format_layout = QHBoxLayout(format_container)
        format_layout.setContentsMargins(5, 0, 5, 0)
        format_layout.setSpacing(5)

        self.order_label = QLabel("")
        self.order_label.setStyleSheet("color: #888; font-weight: bold;")
        format_layout.addWidget(self.order_label)

        if ext_tag:
            self.format_badge = QLabel(ext_tag)
            self.format_badge.setFixedWidth(34)
            self.format_badge.setAlignment(Qt.AlignCenter)
            if ext_tag.lower() in ['mov', 'mp4', 'm4v', 'avi', 'mxf', 'mkv']:
                badge_style = "background-color: #5c351b; color: #ffbc85; border-radius: 4px; font-size: 9px; font-weight: bold; padding: 2px 2px;"
            else:
                badge_style = "background-color: #1e3557; color: #a4c9fa; border-radius: 4px; font-size: 9px; font-weight: bold; padding: 2px 2px;"
            self.format_badge.setStyleSheet(badge_style)
            format_layout.addWidget(self.format_badge)
        format_layout.addStretch()
        table.setCellWidget(row, 0, format_container)

        # Column 1: Task name column
        name_container = QWidget()
        name_layout = QHBoxLayout(name_container)
        name_layout.setContentsMargins(5 if not self.is_chunk else 30, 0, 5, 0)
        name_layout.setSpacing(5)

        if not self.is_chunk:
            self.toggle_btn.setFixedSize(18, 18)
            self.toggle_btn.setText("-")
            self.toggle_btn.setStyleSheet("font-weight: bold;")
            self.toggle_btn.clicked.connect(self.toggle_collapse)
            name_layout.addWidget(self.toggle_btn)
            if self.chunks_count <= 1:
                self.toggle_btn.setText("")
                self.toggle_btn.setEnabled(False)
                self.toggle_btn.setStyleSheet("border: none; background: transparent;")

        name_label = QLabel(label_text)
        if not self.is_chunk:
            name_label.setFont(QFont("Arial", 9, QFont.Bold))
        name_layout.addWidget(name_label)
        name_layout.addStretch()

        name_item = QTableWidgetItem()
        name_item.setData(Qt.UserRole, self.node_name)
        table.setItem(row, 1, name_item)
        table.setCellWidget(row, 1, name_container)

        # Heavy Cell Widgets (Set ONCE)
        table.setCellWidget(row, 2, bar_container)
        table.setCellWidget(row, 3, self.frame_label)
        table.setCellWidget(row, 4, self.status_label)

        # Create persistent items for text-only updates (Columns 5 and 6)
        table.setItem(row, 5, QTableWidgetItem("N/A"))
        table.setItem(row, 6, QTableWidgetItem(str(self.frame_range)))

        # Setup buttons (now hidden, controlled via context menu)
        # We still initialize them to keep logic consistency
        self.pause_button.clicked.connect(self.toggle_resume_pause_task)
        self.stop_button.clicked.connect(self.delete_kill_task)
        self.retry_button.clicked.connect(self.retry_task)
        self.open_button.clicked.connect(self.open_render_folder)

        # Hide subtask if it's the only one
        if self.is_chunk and self.chunks_count <= 1:
            table.setRowHidden(row, True)

    def toggle_collapse(self):
        """Toggle expand/collapse for parallel chunks."""
        try:
            self.is_expanded = not self.is_expanded
            self.toggle_btn.setText("-" if self.is_expanded else "+")
            
            all_jobs = self.db.get_all_jobs()
            table = self.multi_render_obj.render_tableWidget
            
            for job in all_jobs:
                if job.get('parent_name') == self.node_name:
                    for r in range(table.rowCount()):
                        item = table.item(r, 1)
                        if item and item.data(Qt.UserRole) == job.get('node_name'):
                            table.setRowHidden(r, not self.is_expanded)
                            break
        except Exception as e:
            logger.error(f"Error in toggle_collapse: {e}")

    def start_parallel_render(self, chunks_count):
        """Start rendering with parallel chunking."""
        try:
            self.chunks_count = chunks_count
            logger.info(f"Starting parallel render for {self.node_name} with {chunks_count} chunks")
            
            now = time.time()
            self.db.upsert_job({
                "node_name": self.node_name,
                "parent_name": None,
                "nuke_node": self.nuke_node,
                "script_path": self.script_path,
                "render_path": self.render_path,
                "frame_range": self.frame_range,
                "status": "Queued",
                "progress": 0,
                "pid": 0,
                "missing_only": int(self.missing_only),
                "continue_on_error": int(self.continue_on_error),
                "total_frames": (self.last_frame - self.first_frame) + 1,
                "created_at": now
            })

            ranges = []
            if self.missing_only:
                # Find gaps in the range
                missing_frames = []
                for f in range(self.first_frame, self.last_frame + 1):
                    try:
                        f_path = nukescripts.replaceHashes(self.render_path) % f
                    except Exception:
                        f_path = self.render_path
                        
                    if not os.path.exists(f_path):
                        missing_frames.append(f)
                
                if not missing_frames:
                    logger.info(f"No missing frames found for {self.node_name}")
                    self.db.update_job(self.node_name, status="Done", progress=100, total_frames=0)
                    return

                # Update master with actual missing count
                self.db.update_job(self.node_name, total_frames=len(missing_frames))

                # Group missing frames into ranges
                if missing_frames:
                    start_f = missing_frames[0]
                    for i in range(1, len(missing_frames)):
                        if missing_frames[i] != missing_frames[i-1] + 1:
                            ranges.append((start_f, missing_frames[i-1]))
                            start_f = missing_frames[i]
                    ranges.append((start_f, missing_frames[-1]))
                
                logger.info(f"Found {len(ranges)} missing frame group(s) for {self.node_name}: {ranges}")
            else:
                ranges = split_frame_range(self.first_frame, self.last_frame, parts=chunks_count)

            for i, (f_start, f_end) in enumerate(ranges):
                chunk_name = f"{self.node_name}_part_{i+1:03d}"
                chunk_range = f"{f_start}-{f_end}"

                chunk_data = {
                    "node_name": chunk_name,
                    "parent_name": self.node_name,
                    "nuke_node": self.nuke_node,
                    "script_path": self.script_path,
                    "render_path": self.render_path,
                    "frame_range": chunk_range,
                    "status": "Queued",
                    "progress": 0,
                    "pid": 0,
                    "missing_only": int(self.missing_only),
                    "continue_on_error": int(self.continue_on_error),
                    "total_frames": (f_end - f_start) + 1,
                    "created_at": now + (i * 0.001) # Small offset to keep chunk order within parent
                }
                self.db.upsert_job(chunk_data)
                self.launch_chunk_engine(chunk_data, f_start, f_end)
            
            # Immediately trigger a queue check to start as many as allowed by global limits
            self.multi_render_obj._check_queue()
                
        except Exception as e:
            logger.error(f"Error in start_parallel_render: {e}")
            self.db.update_job(self.node_name, status="Failed")

    def launch_chunk_engine(self, data, f_start=None, f_end=None, ignore_limit=False):
        """Queue the task and trigger the background worker if not already running."""
        try:
            name = data['node_name']
            f_range = data['frame_range']
            
            logger.debug(f"Adding {name} to launch queue...")
            self.db.update_job(name, status="Queued")
            self._ensure_worker_running()
            self.multi_render_obj._update_running_label()
        except Exception as e:
            logger.error(f"Error launching chunk engine for {data.get('node_name', 'unknown')}: {e}")
            self.db.update_job(data.get('node_name'), status="Failed")

    def _ensure_worker_running(self):
        """Launch the standalone background worker if not already running."""
        try:
            worker_script = os.path.join(PACKAGE_PATH, "juicer_worker.py")
            if not os.path.exists(worker_script):
                logger.error(f"Worker script not found at {worker_script}")
                return
            
            # Try to use python.exe to avoid showing Nuke window
            exe_path = sys.executable
            if "nuke" in exe_path.lower():
                python_path = os.path.join(os.path.dirname(exe_path), "python.exe")
                if os.path.exists(python_path):
                    exe_path = python_path
            
            if exe_path.lower().endswith("python.exe") or exe_path.lower().endswith("pythonw.exe"):
                cmd = [exe_path, worker_script, sys.executable]
            else:
                cmd = [exe_path, "-t", worker_script, sys.executable]
                
            # Use CREATE_NO_WINDOW to run invisibly
            subprocess.Popen(cmd, creationflags=0x08000000, close_fds=True)
            logger.info("Triggered Juicer background worker.")
        except Exception as e:
            logger.error(f"Failed to launch worker: {e}")

    def _on_pid_acquired(self, name, pid):
        """Deprecated."""
        pass
        
    def _on_process_finished(self, name):
        """Deprecated."""
        pass
    def _safe_db_update(self, node_name, **kwargs):
        """Safely update database with error handling."""
        try:
            self.db.update_job(node_name, **kwargs)
        except Exception as e:
            logger.debug(f"Failed to update job {node_name}: {e}")

    def update_from_data(self, data):
        """Update UI from task data with optimization and safety."""
        try:
            self.cached_pid = data.get("pid")
            prog = data.get("progress", 0)
            stat = data.get("status", "Running")
            rem_time = data.get("remaining_time", "N/A")
            frame_now = data.get("frame_now", "N/A")
            self.last_heartbeat_time = data.get("last_heartbeat", 0)

            # Heartbeat check for running chunks
            if self.is_chunk and stat == "Running" and self.cached_pid:
                # Skip heartbeat check if actively monitored by a live thread in this session
                if self.node_name not in self.multi_render_obj.running_processes:
                    if (time.time() - self.last_heartbeat_time) > 30:
                        if not is_pid_running(self.cached_pid):
                            stat = "Crashed"
                            self.db.update_job(self.node_name, status=stat)

            # Optimized Row Lookup
            row = self.get_my_row()
            if row == -1:
                return
            
            table = self.multi_render_obj.render_tableWidget
            # Verify table is still valid
            if not table or not table.isVisible():
                return

            # Only update UI if data changed
            if prog != self.last_progress:
                try:
                    self.progress_bar.setValue(prog)
                    self.last_progress = prog
                except Exception:
                    pass  # Widget might be deleted

            if stat != self.last_status:
                try:
                    self.status_label.setText(f" {stat.upper()} ")
                    self.status_label.setAlignment(Qt.AlignCenter)
                    self.status_label.setMinimumHeight(18)
                    self.status_label.setMaximumHeight(18)
                    
                    styles = {
                        "Done": "background-color: rgba(76, 175, 80, 0.15); color: #81c784; border: 1px solid rgba(76, 175, 80, 0.3); border-radius: 9px; font-size: 9px; font-weight: bold;",
                        "Crashed": "background-color: rgba(244, 67, 54, 0.15); color: #e57373; border: 1px solid rgba(244, 67, 54, 0.3); border-radius: 9px; font-size: 9px; font-weight: bold;",
                        "Failed": "background-color: rgba(244, 67, 54, 0.15); color: #e57373; border: 1px solid rgba(244, 67, 54, 0.3); border-radius: 9px; font-size: 9px; font-weight: bold;",
                        "Paused": "background-color: rgba(128, 128, 128, 0.15); color: #b0bec5; border: 1px solid rgba(128, 128, 128, 0.3); border-radius: 9px; font-size: 9px; font-weight: bold;",
                        "Queued": "background-color: rgba(150, 150, 150, 0.15); color: #b0bec5; border: 1px solid rgba(150, 150, 150, 0.3); border-radius: 9px; font-size: 9px; font-weight: bold;"
                    }
                    default_style = "background-color: rgba(255, 152, 0, 0.15); color: #ffb74d; border: 1px solid rgba(255, 152, 0, 0.3); border-radius: 9px; font-size: 9px; font-weight: bold;"
                    
                    self.status_label.setStyleSheet(styles.get(stat, default_style))
                    
                    if stat == "Paused":
                        self.progress_bar.setStyleSheet(STYLE_PROGRESS_BAR_PAUSED)
                    else:
                        if not self.is_chunk:
                            self.progress_bar.setStyleSheet(STYLE_PROGRESS_BAR_RUNNING)
                            
                    self.last_status = stat
                except Exception:
                    pass  # Widget might be deleted

            # Frame text updates
            if not self.is_chunk:
                total_f = data.get("total_frames")
                if total_f is None:
                    total_f = max(1, (self.last_frame - self.first_frame) + 1)
                
                rendered = int((prog / 100.0) * total_f)
                frame_txt = f"{rendered} of {total_f}"
            else:
                total_f = (self.last_frame - self.first_frame) + 1
                frame_txt = f"{frame_now} of {self.last_frame}"
                
            if frame_txt != self.last_frame_label:
                try:
                    self.frame_label.setText(frame_txt)
                    self.last_frame_label = frame_txt
                except Exception:
                    pass

            # Time left update
            if rem_time != self.last_time:
                try:
                    item = table.item(row, 5)
                    if item:
                        item.setText(rem_time)
                    self.last_time = rem_time
                except Exception:
                    pass
                    
        except RuntimeError:
            # Widget deleted
            pass
        except Exception as e:
            logger.error(f"Error in update_from_data for {self.node_name}: {e}")

    def retry_task(self):
        """Retry this task. If Master, retries all failed/crashed children."""
        try:
            logger.info(f"Retrying task: {self.node_name}")
            
            # Check status live before retrying
            if self.is_chunk:
                job_data = self.db.get_job(self.node_name)
                if job_data:
                    pid = job_data.get('pid')
                    if pid and pid > 0 and is_pid_running(pid):
                        logger.info(f"Task {self.node_name} is actually still running (PID {pid}). Skipping retry.")
                        self.db.update_job(self.node_name, status="Running")
                        return
            
            self.db.update_job(self.node_name, status="Running", progress=0)

            if not self.is_chunk:
                # Master Retry: Loop all children
                jobs = self.db.get_all_jobs()
                for j in jobs:
                    if j.get('parent_name') == self.node_name and j.get('status') in ["Failed", "Crashed"]:
                        pid = j.get('pid')
                        if pid and pid > 0 and is_pid_running(pid):
                            logger.info(f"Task {j['node_name']} is actually still running (PID {pid}). Skipping retry.")
                            self.db.update_job(j['node_name'], status="Running")
                            continue
                        child_mgr = self.multi_render_obj.managers.get(j['node_name'])
                        if child_mgr:
                            child_mgr.retry_task()
            else:
                # Individual Chunk Retry
                job_data = self.db.get_job(self.node_name)
                if job_data:
                    self.launch_chunk_engine(job_data)
                else:
                    logger.error(f"Cannot retry - job data not found for {self.node_name}")
                    
        except Exception as e:
            logger.error(f"Error in retry_task for {self.node_name}: {e}")

    def retry_missing_frames(self):
        """Check subtask progress/last frame and re-submit only remaining work."""
        try:
            if self.is_chunk:
                return
                
            logger.info(f"Retrying unfinished frames for: {self.node_name}")
            
            # 1. Identify remaining ranges based on subtask progress
            children = self.db.get_children(self.node_name)
            new_ranges = []
            
            for c in children:
                if c.get('status') == "Done":
                    continue
                    
                # Get original range
                f_range = c.get('frame_range', '')
                try:
                    if "-" in f_range:
                        orig_start, orig_end = map(int, f_range.split("-"))
                    else:
                        orig_start = orig_end = int(f_range)
                except:
                    continue
                
                # Get last successful frame
                last_f = c.get('frame_now')
                try:
                    # If frame_now is a number, the next start is last_f + 1
                    new_start = int(last_f) + 1
                except (ValueError, TypeError):
                    # If not a number (N/A), start from the beginning of this chunk
                    new_start = orig_start
                
                if new_start <= orig_end:
                    new_ranges.append((new_start, orig_end))
            
            if not new_ranges:
                logger.info(f"No unfinished frames found for {self.node_name} based on progress metadata.")
                return

            # 2. Clean up existing chunks to make way for the retry chunks
            for c in children:
                child_name = c['node_name']
                child_mgr = self.multi_render_obj.managers.get(child_name)
                if child_mgr:
                    child_mgr.delete_kill_task(cascade_parent=False)
                else:
                    self.db.delete_job(child_name)
                    table = self.multi_render_obj.render_tableWidget
                    for r in range(table.rowCount()):
                        item = table.item(r, 1)
                        if item and item.data(Qt.UserRole) == child_name:
                            table.removeRow(r)
                            break
            
            # 3. Re-submit master and create new optimized chunks for the remaining work
            now = time.time()
            self.db.update_job(self.node_name, status="Queued", progress=0, created_at=now)
            
            for i, (f_s, f_e) in enumerate(new_ranges):
                # Use a specific naming convention for retry chunks to avoid collisions
                retry_chunk_name = f"{self.node_name}_retry_{int(now)}_{i+1:03d}"
                chunk_range = f"{f_s}-{f_e}"
                
                chunk_data = {
                    "node_name": retry_chunk_name,
                    "parent_name": self.node_name,
                    "nuke_node": self.nuke_node,
                    "script_path": self.script_path,
                    "render_path": self.render_path,
                    "frame_range": chunk_range,
                    "status": "Queued",
                    "progress": 0,
                    "pid": 0,
                    "missing_only": 0, # We are already providing the explicit missing range
                    "continue_on_error": int(self.continue_on_error),
                    "total_frames": (f_e - f_s) + 1,
                    "created_at": now + (i * 0.001)
                }
                self.db.upsert_job(chunk_data)
                self.launch_chunk_engine(chunk_data, f_s, f_e)

            # Trigger immediate queue check
            self.multi_render_obj._check_queue()
                
        except Exception as e:
            logger.error(f"Error in retry_missing_frames: {e}")

    def check_heartbeat_locally(self):
        """Check if the process is still alive based on heartbeat."""
        try:
            if self.is_chunk and self.cached_pid and self.status_label.text() == "Running":
                # Skip check if actively monitored by a live thread in this session
                if self.node_name in self.multi_render_obj.running_processes:
                    return
                if (time.time() - getattr(self, "last_heartbeat_time", 0)) > 30:
                    if not is_pid_running(self.cached_pid):
                        logger.warning(f"Chunk {self.node_name} crashed (PID {self.cached_pid} not running)")
                        self.db.update_job(self.node_name, status="Crashed")
        except Exception as e:
            logger.debug(f"Error in check_heartbeat_locally: {e}")

    def toggle_resume_pause_task(self):
        """Toggle pause/resume for the render process."""
        self.set_paused_state(pause=not self.is_paused, auto=False)

    def set_paused_state(self, pause=True, auto=False):
        """Programmatically pause or resume the task with suspension."""
        try:
            self.is_paused = pause
            self.is_auto_paused = auto if pause else False
            
            all_child_pids = []
            if self.cached_pid and self.cached_pid > 0:
                all_child_pids.append(self.cached_pid)
            
            if not self.is_chunk:
                jobs = self.db.get_all_jobs()
                for j in jobs:
                    if j.get('parent_name') == self.node_name and j.get('pid'):
                        all_child_pids.append(j['pid'])
            
            for pid in all_child_pids:
                if pause:
                    if suspend_process(pid):
                        logger.debug(f"Suspended PID {pid}")
                else:
                    if resume_process(pid):
                        logger.debug(f"Resumed PID {pid}")
            
            if pause:
                new_stat = "Paused"
            else:
                job_data = self.db.get_job(self.node_name)
                retry_count = job_data.get('retry_count', 0) if job_data else 0
                new_stat = f"Retrying ({retry_count})" if retry_count > 0 else "Running"
                
            self._safe_db_update(self.node_name, status=new_stat)
            self.update_from_data({"status": new_stat, "progress": self.last_progress})
            
            if not self.is_chunk:
                for j in self.db.get_all_jobs():
                    if j.get('parent_name') == self.node_name:
                        if pause:
                            child_stat = "Paused"
                        else:
                            retry_count = j.get('retry_count', 0)
                            child_stat = f"Retrying ({retry_count})" if retry_count > 0 else "Running"
                        self._safe_db_update(j['node_name'], status=child_stat)
                        child_mgr = self.multi_render_obj.managers.get(j['node_name'])
                        if child_mgr:
                            child_mgr.update_from_data({"status": child_stat, "progress": child_mgr.last_progress})
            
            # Trigger immediate UI label update and queue check
            self.multi_render_obj._update_running_label()
            self.multi_render_obj._check_queue()
            
        except Exception as e:
            logger.error(f"Error in set_paused_state for {self.node_name}: {e}")

    def delete_kill_task(self, cascade_parent=True):
        """Delete the task, kill its process, and clean up UI/DB."""
        try:
            logger.info(f"Deleting and killing task: {self.node_name}")
            
            table = self.multi_render_obj.render_tableWidget
            node_name = self.node_name
            parent_name = self.parent_name
 
            # 1. Identify all components to kill/delete (self + children)
            all_to_delete = [node_name]
            pids_to_kill = []
            
            if self.cached_pid and self.cached_pid > 0:
                pids_to_kill.append(self.cached_pid)
 
            if not self.is_chunk:
                # Optimized child lookup
                children = self.db.get_children(node_name)
                for c in children:
                    all_to_delete.append(c['node_name'])
                    if c.get('pid') and c.get('pid') > 0:
                        pids_to_kill.append(c['pid'])
 
            # 2. Stop monitors and kill processes (Non-blocking)
            with self.multi_render_obj._managers_lock:
                running_procs = self.multi_render_obj.running_processes
                for name in all_to_delete:
                    if name in running_procs:
                        try:
                            running_procs[name].stop()
                        except Exception: 
                            pass
 
            for pid in pids_to_kill:
                try:
                    subprocess.Popen(['taskkill', '/F', '/T', '/PID', str(int(pid))],
                                   shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except Exception: 
                    pass
 
            # 3. Purge DB Records
            self.db.delete_job(node_name)
 
            # 4. Filter pending sync queue
            with self.multi_render_obj._ui_lock:
                self.multi_render_obj.pending_sync_jobs = [
                    j for j in self.multi_render_obj.pending_sync_jobs if j[0] not in all_to_delete
                ]
 
            # 5. Optimized UI Row Removal
            # Collect row indices once to avoid repeated full table scans
            rows_to_remove = []
            for r in range(table.rowCount()):
                item = table.item(r, 1)
                if item and item.data(Qt.UserRole) in all_to_delete:
                    rows_to_remove.append(r)
                    # If this is the current widget, invalidate cache
                    if item.data(Qt.UserRole) == self.node_name:
                        self._cached_row = -1
            
            # Remove rows in reverse order
            for r in sorted(rows_to_remove, reverse=True):
                table.removeRow(r)
            
            # Clean up managers and pending launch queue
            with self.multi_render_obj._managers_lock:
                for name in all_to_delete:
                    self.multi_render_obj.managers.pop(name, None)
                    self.multi_render_obj._queued_launches.pop(name, None)
            
            # 6. Cascade deletion: Remove parent if this was the last remaining child
            if cascade_parent and parent_name:
                with self.multi_render_obj._managers_lock:
                    remaining_siblings = self.db.get_children(parent_name)
                    if not remaining_siblings:
                        parent_mgr = self.multi_render_obj.managers.get(parent_name)
                        if parent_mgr:
                            # Recursively delete parent
                            parent_mgr.delete_kill_task(cascade_parent=True)
                        else:
                            # No manager? Manually clean DB and UI for parent
                            self.db.delete_job(parent_name)
                            for r in range(table.rowCount()):
                                item = table.item(r, 1)
                                if item and item.data(Qt.UserRole) == parent_name:
                                    table.removeRow(r)
                                    break
                            # Clean up from memory buffers
                            self.multi_render_obj.managers.pop(parent_name, None)
                            self.multi_render_obj._queued_launches.pop(parent_name, None)

                                
        except Exception as e:
            logger.error(f"Error in delete_kill_task for {self.node_name}: {e}")




if __name__ == '__main__':
    app = QApplication(sys.argv)
    render = JuicerRender()
    render.show()
    sys.exit(app.exec())
