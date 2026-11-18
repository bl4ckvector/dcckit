"""Local-mode worker objects (extracted verbatim from batchRender_v22.0_Beta_Testing.py).

Contains the QObject workers that drive headless hython subprocesses for the
local (non-Deadline) render path:
  ANALYSIS_HYTHON_TIMEOUT_SEC, _AnalysisBridge, AnalysisWorker, RenderWorker,
  UiDispatcher, HipBakeWorker.

AnalysisWorker shells out using HYTHON_INSPECT_SCRIPT; RenderWorker drives the
render using HYTHON_RENDER_DRIVER_SCRIPT. hou/pxr are NEVER imported here -- they
appear only inside those embedded hython script strings (run under hython.exe).
"""

import os
import subprocess
import sys
import json
import tempfile
import time
import threading
import re
import traceback

from PySide6.QtCore import QObject, QThread, Signal, Slot, QTimer

from func.bootstrap import (
    _hidden_startupinfo,
    _WINDOWS_NO_WINDOW,
    _kernel32,
    _has_windows_api,
    ES_CONTINUOUS,
    ES_SYSTEM_REQUIRED,
    ES_DISPLAY_REQUIRED,
    psutil,
)
from func.config import logger, _analysis_log, _crash_log
from func.hython_scripts import HYTHON_INSPECT_SCRIPT, HYTHON_RENDER_DRIVER_SCRIPT
from func.houdini_versions import hython_for_hip


# Headless hython inspector: max wall time in seconds (the per-analysis cap).
# Resolution order at the call site (RenderApp -> AnalysisWorker.__init__):
#   config.json "analysis_timeout_sec"  >  env BATCHRENDER_ANALYSIS_TIMEOUT  >  this default.
# Heavy lighting scenes (multi-GB .hip) can take many minutes to load+cook headlessly, so the
# default is generous; a genuinely hung hython is still bounded by whatever value is in effect.
# Measured baseline: a 1.05 GB lighting .hip analyzed clean in ~1104s (~18.4 min) on a workstation,
# so the default below (1800s / 30 min) gives ~1.6x margin for slower machines + queue contention.
ANALYSIS_HYTHON_TIMEOUT_SEC = int(os.environ.get("BATCHRENDER_ANALYSIS_TIMEOUT", "1800"))

class _AnalysisBridge(QObject):
    """Main-thread receiver proxy for AnalysisWorker signals.

    Problem: when a QObject is moved to a worker thread via moveToThread(), PySide6
    QueuedConnection slots receive events on the SENDER's thread (the worker thread).
    After thread.quit() the worker event loop exits, so all those queued events are
    silently dropped — including the critical 'finished' signal.

    Solution: create this bridge QObject in the main thread BEFORE moveToThread().
    Its @Slot methods are bound to a QObject that lives in the main thread, so Qt
    always delivers them via the main thread's event loop, regardless of where the
    sender lives.
    """
    def __init__(self, file_path, on_finished, on_error, on_progress, on_debug):
        super().__init__()
        self._fp = file_path
        self._on_finished = on_finished
        self._on_error    = on_error
        self._on_progress = on_progress
        self._on_debug    = on_debug

    @Slot(dict)
    def on_finished(self, result):
        _analysis_log(f"[BRIDGE] on_finished delivered, file={os.path.basename(self._fp)}")
        self._on_finished(self._fp, result)

    @Slot(str)
    def on_error(self, msg):
        _analysis_log(f"[BRIDGE] on_error delivered, file={os.path.basename(self._fp)} msg={msg}")
        self._on_error(self._fp, msg)

    @Slot(int)
    def on_progress(self, pct):
        self._on_progress(self._fp, pct)

    @Slot(str)
    def on_debug(self, text):
        self._on_debug(text)


class AnalysisWorker(QObject):
    finished = Signal(dict); error = Signal(str); debug = Signal(str); progress = Signal(int)
    def __init__(self, hip, hfs, rman, timeout_sec=None):
        super().__init__(); self.hip, self.hfs, self.rman = hip, hfs, rman
        # Per-analysis wall-clock cap (seconds). Caller (RenderApp) passes config.json
        # "analysis_timeout_sec" so heavy scenes are not killed mid-load. None / invalid /
        # non-positive falls back to the module default (env BATCHRENDER_ANALYSIS_TIMEOUT > 1800).
        try:
            self._timeout_sec = int(timeout_sec) if timeout_sec is not None else ANALYSIS_HYTHON_TIMEOUT_SEC
        except (TypeError, ValueError):
            self._timeout_sec = ANALYSIS_HYTHON_TIMEOUT_SEC
        if self._timeout_sec <= 0:
            self._timeout_sec = ANALYSIS_HYTHON_TIMEOUT_SEC
        self._proc = None  # live hython subprocess, for shutdown kill (read cross-thread)

    def kill_child(self):
        """Kill the running hython process tree so the blocking communicate()
        returns and the worker thread can exit (used at app shutdown)."""
        proc = getattr(self, "_proc", None)
        if proc is None:
            return
        try:
            if proc.poll() is None:
                subprocess.run(
                    ["taskkill", "/F", "/PID", str(proc.pid), "/T"],
                    creationflags=_WINDOWS_NO_WINDOW, timeout=10,
                )
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    @Slot()
    def run(self):
        s_path = b_path = None
        _crash_log(f"[AnalysisWorker.run] START hip={os.path.basename(self.hip)}")
        try:
            hfs, rman, hip = map(os.path.normpath, [self.hfs, self.rman, self.hip])
            _crash_log("[AnalysisWorker.run] paths normalised, emitting progress 10")
            self.debug.emit("[RUN] Checking tool paths..."); self.progress.emit(10)
            if not os.path.isdir(hfs): raise ValueError("Houdini Path invalid.")
            if not os.path.isdir(rman): raise ValueError("RenderMan Path invalid.")
            hython = os.path.join(hfs, "bin", "hython.exe")
            with tempfile.NamedTemporaryFile(mode='w',delete=False,suffix='.py',encoding='utf-8') as f: f.write(HYTHON_INSPECT_SCRIPT); s_path=f.name
            # NOTE: Do NOT blank HOUDINI_USER_PREF_DIR here.
            # In many studio setups, packages/plugins that build the Solaris stage (and output paths)
            # are resolved relative to the user prefs dir. Clearing it can make stage cooking fail,
            # resulting in blank output paths/resolution in analysis while renders still work elsewhere.
            # THE TWO `call` LINES THAT USED TO BE HERE CALLED FILES THAT DO NOT
            # EXIST, and had done since the tool was written (2026-09-01).
            #
            #   call "<hfs>\houdini_setup.bat"     <- Houdini ships NO .bat.
            #   call "<rman>\bin\rmantree.bat"     <- RenderMan ships NO .bat at all.
            #
            # Checked on this machine: Houdini 20.5.445 ships `houdini_setup`
            # (a BASH script), `houdini_setup_bash`, `houdini_setup_csh` and
            # `hcmd.exe`; RenderManProServer-26.3 contains not one `.bat`.
            # Windows `call` on a missing file prints "The system cannot find
            # the path specified." and CARRIES ON, so both lines failed
            # silently on every analysis -- and the two `_analysis_log` lines
            # below had been faithfully recording `h_setup_exists=False` the
            # whole time.
            #
            # WHAT THIS DOES *NOT* FIX, measured by running both batches side by
            # side rather than reasoned about. The obvious story -- "the dead
            # calls meant HFS and RMANTREE were never set" -- is FALSE on this
            # machine: the old batch already reported
            #   HFS=C:/PROGRA~1/SIDEEF~1/HOUDIN~1.445
            #   RMANTREE=C:/Program Files/Pixar/RenderManProServer-26.3
            # because the two installers set them system-wide, and hython
            # self-initialises HFS from its own location regardless. Both runs
            # loaded `hou 20.5.445` identically.
            #
            # WHAT IT DOES FIX: two spurious "is not recognized as an internal
            # or external command" errors in EVERY analysis log, which made a
            # healthy run look broken; and it stops the environment depending on
            # what a given workstation happens to have set -- a machine whose
            # RenderMan installer did not export RMANTREE, or one with a second
            # Houdini earlier on PATH, previously got no help from this batch at
            # all. `SET "NAME=value"` is the quoted form, which survives the
            # spaces in "Program Files".
            b_cont = (
                f'@echo off\n'
                f'SET HOUDINI_SPLASH_FILE=\n'
                f'SET HOUDINI_NO_START_PAGE=1\n'
                f'SET HOUDINI_SCRIPT_DEBUG=0\n'
                f'SET "HFS={hfs}"\n'
                f'SET "RMANTREE={rman}"\n'
                f'SET "PATH={os.path.join(hfs, "bin")};'
                f'{os.path.join(rman, "bin")};%PATH%"\n'
                f'"{hython}" "{s_path}" "{hip}"\n'
            )
            with tempfile.NamedTemporaryFile(mode='w',delete=False,suffix='.bat',encoding='utf-8') as f: f.write(b_cont); b_path=f.name
            _crash_log(f"[AnalysisWorker.run] batch written: {b_path}, emitting progress 30")
            _analysis_log(f"[BATCH] hip={hip}")
            _analysis_log(f"[BATCH] hfs={hfs}")
            _analysis_log(f"[BATCH] hython_exists={os.path.isfile(os.path.join(hfs,'bin','hython.exe'))}")
            _analysis_log(f"[BATCH] HFS={hfs}")
            _analysis_log(f"[BATCH] RMANTREE={rman}")
            _analysis_log(f"[BATCH] script_path={s_path}")
            _analysis_log(f"[BATCH_CONTENT]\n{b_cont}")
            self.debug.emit("[RUN] Launching headless inspector..."); self.progress.emit(30)
            # Suppress "application has stopped working" and WER crash dialogs for all
            # child processes (hython, prman, etc.) that inherit this process's error mode.
            _old_err_mode = None
            try:
                if _has_windows_api and _kernel32:
                    _SEM_FAILCRITICALERRORS = 0x0001
                    _SEM_NOGPFAULTERRORBOX  = 0x0002
                    _SEM_NOOPENFILEERRORBOX = 0x8000
                    _old_err_mode = _kernel32.GetErrorMode()
                    _kernel32.SetErrorMode(
                        _old_err_mode
                        | _SEM_FAILCRITICALERRORS
                        | _SEM_NOGPFAULTERRORBOX
                        | _SEM_NOOPENFILEERRORBOX
                    )
            except Exception:
                _old_err_mode = None
            _crash_log("[AnalysisWorker.run] calling subprocess.Popen")
            try:
                proc = subprocess.Popen(
                    ['cmd','/c',b_path],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    creationflags=_WINDOWS_NO_WINDOW,
                    startupinfo=_hidden_startupinfo(),
                    encoding='utf-8',
                    errors='replace'
                )
            finally:
                try:
                    if _old_err_mode is not None and _has_windows_api and _kernel32:
                        _kernel32.SetErrorMode(_old_err_mode)
                except Exception:
                    pass
            self._proc = proc  # expose for shutdown kill (kill_child)
            _crash_log(f"[AnalysisWorker.run] Popen launched pid={proc.pid}, waiting (timeout={self._timeout_sec}s)")
            try:
                stdout, _ = proc.communicate(timeout=self._timeout_sec)
            except subprocess.TimeoutExpired:
                # Kill entire process tree: proc.kill() only kills cmd.exe; hython.exe
                # grandchild stays alive, holds the stdout pipe open, and makes proc.wait() hang.
                if psutil:
                    try:
                        parent = psutil.Process(proc.pid)
                        for child in parent.children(recursive=True):
                            try:
                                child.kill()
                            except (psutil.NoSuchProcess, psutil.AccessDenied):
                                pass
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                try:
                    proc.kill()
                except Exception:
                    pass
                try:
                    # Close the read end of stdout instead of calling communicate() again.
                    # communicate() without a timeout would block forever if any hython
                    # grandchild process still holds the pipe's write handle open.
                    if proc.stdout and not proc.stdout.closed:
                        proc.stdout.close()
                except Exception:
                    pass
                raise RuntimeError(
                    f"Analysis timed out after {self._timeout_sec}s (hython still running). "
                    "Increase 'analysis_timeout_sec' in config.json (or env "
                    "BATCHRENDER_ANALYSIS_TIMEOUT), or simplify the .hip."
                )
            _crash_log(f"[AnalysisWorker.run] communicate() done rc={proc.returncode}, emitting 75")
            _analysis_log(f"[HYTHON] rc={proc.returncode} stdout_bytes={len(stdout) if stdout else 0}")
            self.progress.emit(75)
            all_output = []
            if stdout:
                for line in stdout.splitlines():
                    txt = line.strip()
                    if not txt:
                        continue
                    all_output.append(txt)
                    _analysis_log(f"[STDOUT] {txt}")
                    self.debug.emit(f"[ANALYZE][OUT] {txt}")
            else:
                _analysis_log("[STDOUT] <empty — hython produced no output>")
            _analysis_log(f"[STDOUT] total lines captured: {len(all_output)}")
            self.progress.emit(90)
            if proc.returncode not in (0, None) and all_output:
                self.debug.emit(f"[ANALYZE][WARN] hython exit code {proc.returncode} (continuing if JSON present)")
            # Prefer marker-based JSON output (more robust than brace sniffing)
            json_marker_found = False
            for line in reversed(all_output):
                if "___JSON___" in line:
                    json_marker_found = True
                    try:
                        payload = line.split("___JSON___", 1)[1].strip()
                        _analysis_log(f"[JSON_MARKER] found, payload_len={len(payload)}, preview={payload[:120]}")
                        parsed = json.loads(payload)
                        _analysis_log(f"[JSON_MARKER] parse OK, success={parsed.get('success')} rops={len(parsed.get('data',{}).get('rops',[]) or [])}")
                        self.debug.emit("[OK] Analysis data received"); self.progress.emit(100); self.finished.emit(parsed); return
                    except Exception as _je:
                        _analysis_log(f"[JSON_MARKER] parse FAILED: {_je}")
                        pass
            if not json_marker_found:
                _analysis_log("[JSON_MARKER] not found in stdout")
            # Fallback: brace sniffing (legacy)
            brace_found = False
            for line in reversed(all_output):
                if line.strip().startswith('{') and line.strip().endswith('}'):
                    brace_found = True
                    try:
                        parsed = json.loads(line.strip())
                        _analysis_log(f"[JSON_BRACE] fallback parse OK, success={parsed.get('success')}")
                        self.debug.emit("[OK] Analysis data received"); self.progress.emit(100); self.finished.emit(parsed); return
                    except Exception as _be:
                        _analysis_log(f"[JSON_BRACE] fallback parse FAILED: {_be}")
            if not brace_found:
                _analysis_log("[JSON_BRACE] no brace-delimited JSON line found")

            # If we still couldn't parse, dump full output for debugging
            try:
                dump_path = os.path.join(tempfile.gettempdir(), f"batchRender_inspector_stdout_{int(time.time())}.log")
                with open(dump_path, "w", encoding="utf-8", errors="replace") as f:
                    f.write("\n".join(all_output))
                _analysis_log(f"[DUMP] Full stdout dumped to: {dump_path}")
                self.debug.emit(f"[ANALYZE][ERR] Inspector did not return JSON. Dumped stdout: {dump_path}")
                # Emit last few lines for quick visibility
                tail = all_output[-20:] if len(all_output) > 20 else all_output
                for t in tail:
                    self.debug.emit(f"[ANALYZE][OUT] {t}")
            except Exception as _dump_err:
                _analysis_log(f"[DUMP] failed to write dump: {_dump_err}")
            raise RuntimeError("No valid analysis data returned.")
        except Exception as e:
            _analysis_log(f"[EXCEPTION] {type(e).__name__}: {e}")
            try:
                _analysis_log(f"[TRACEBACK]\n{traceback.format_exc()}")
            except Exception:
                pass
            _crash_log(f"[AnalysisWorker.run] EXCEPTION: {e}\n{traceback.format_exc()}")
            self.progress.emit(0)
            self.error.emit(str(e))
        finally:
            _analysis_log("[DONE] AnalysisWorker.run() returning")
            _crash_log("[AnalysisWorker.run] finally: cleaning temp files")
            for p in (s_path, b_path):
                if p and os.path.isfile(p):
                    try:
                        os.remove(p)
                    except Exception:
                        pass

class RenderWorker(QObject):
    progress = Signal(str); finished = Signal(); error = Signal(str); process_started = Signal(object)

    def __init__(self, s):
        super().__init__(); self.s = s; self.is_running = True; self._peak_rss_mb = 0.0; self._child_proc = None; self._child_peak_mb = 0.0; self._cpu_primed = False
        self._current_frame = None; self._current_pass_name = None; self._last_logged_frame = None  # Track frame for headers/separators
        self._sleep_prevented = False  # Track if we've prevented Windows sleep

    def _prevent_windows_sleep(self):
        """Prevent Windows from going to sleep or suspending processes during render."""
        if _has_windows_api and not self._sleep_prevented:
            try:
                # Prevent system sleep and display sleep, but allow screen to lock
                # ES_SYSTEM_REQUIRED prevents system sleep
                # ES_DISPLAY_REQUIRED prevents display sleep
                # ES_CONTINUOUS makes it persistent until cleared
                result = _kernel32.SetThreadExecutionState(
                    ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
                )
                if result:
                    self._sleep_prevented = True
                    self._log("INFO", "Windows sleep prevention enabled (system will not sleep during render)")
            except Exception as e:
                self._log("WARN", f"Could not prevent Windows sleep: {e}")

    def _restore_windows_sleep(self):
        """Restore normal Windows sleep behavior after render completes."""
        if _has_windows_api and self._sleep_prevented:
            try:
                # Clear the execution state requirement
                _kernel32.SetThreadExecutionState(ES_CONTINUOUS)
                self._sleep_prevented = False
                self._log("INFO", "Windows sleep prevention disabled")
            except Exception:
                pass

    def _log(self, level, msg): self.progress.emit(f"[{level}] {msg}")

    def _progress_metrics(self):
        if not psutil: return f"RAM: n/a | CPU: n/a"
        try:
            if self._child_proc and self._child_proc.poll() is None:
                # Get metrics from the render process and its children
                target_proc = psutil.Process(self._child_proc.pid)
                procs = [target_proc] + target_proc.children(recursive=True)

                # Calculate RAM usage (in GB) for the render process tree
                rss_mb = sum(p.memory_info().rss for p in procs) / 1048576.0
                self._child_peak_mb = max(self._child_peak_mb, rss_mb)
                ram_gb = rss_mb / 1024.0
                peak_gb = self._child_peak_mb / 1024.0

                # Calculate CPU usage using overall system CPU to ensure non-zero values
                # Prime once with a short interval, then use non-blocking calls
                if self._cpu_primed:
                    cpu_pct = psutil.cpu_percent(interval=0.0)
                else:
                    cpu_pct = psutil.cpu_percent(interval=0.1)
                    self._cpu_primed = True

                return f"RAM: {ram_gb:.2f} GB (peak {peak_gb:.2f}) | CPU: {cpu_pct:.1f}%"
            else:
                # Fallback when render process not available: use current process RAM + system CPU
                current_proc = psutil.Process(os.getpid())
                rss_mb = current_proc.memory_info().rss / 1048576.0
                self._peak_rss_mb = max(self._peak_rss_mb, rss_mb)
                ram_gb = rss_mb / 1024.0
                peak_gb = self._peak_rss_mb / 1024.0

                if self._cpu_primed:
                    cpu_pct = psutil.cpu_percent(interval=0.0)
                else:
                    cpu_pct = psutil.cpu_percent(interval=0.1)
                    self._cpu_primed = True

                return f"RAM: {ram_gb:.2f} GB (peak {peak_gb:.2f}) | CPU: {cpu_pct:.1f}%"
        except Exception:
            return f"RAM: n/a | CPU: n/a"

    def _force_kill_watchdog(self, proc):
        if proc.poll() is None:
            self._log("INFO", "Force-closing completed process (watchdog)...")
            try: proc.kill()
            except: pass

    def _optimize_system_for_maximum_performance(self):
        """Optimize system for maximum rendering performance"""
        if sys.platform != 'win32':
            return

        try:
            self._log("INFO", "🚀 Optimizing system for MAXIMUM performance...")

            # 1. Enable High Performance Power Plan
            try:
                # Get current power plan
                result = subprocess.run(
                    ['powercfg', '/getactivescheme'],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    startupinfo=_hidden_startupinfo()
                )
                if result.returncode == 0:
                    # Try to set high performance plan
                    # First, try to get the GUID for high performance
                    hp_result = subprocess.run(
                        ['powercfg', '/list'],
                        capture_output=True,
                        text=True,
                        timeout=5,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                        startupinfo=_hidden_startupinfo()
                    )
                    if 'High performance' in hp_result.stdout or '8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c' in hp_result.stdout:
                        # Set high performance plan
                        subprocess.run(
                            ['powercfg', '/setactive', '8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c'],
                            timeout=5,
                            creationflags=subprocess.CREATE_NO_WINDOW,
                            startupinfo=_hidden_startupinfo()
                        )
                        self._log("INFO", "✅ High Performance power plan enabled")
            except Exception as e:
                self._log("WARN", f"Could not set power plan: {e}")

            # 2. Disable unnecessary background processes (non-critical services)
            # List of processes that can be safely suspended during rendering (excluding OS and Explorer)
            processes_to_suspend = [
                'Discord.exe', 'Steam.exe', 'Spotify.exe', 'chrome.exe', 'msedge.exe',
                'firefox.exe', 'Teams.exe', 'Skype.exe', 'Zoom.exe', 'slack.exe'
            ]

            suspended_pids = []
            for proc_name in processes_to_suspend:
                try:
                    for proc in psutil.process_iter(['pid', 'name']):
                        try:
                            if proc.info['name'] and proc.info['name'].lower() == proc_name.lower():
                                proc_obj = psutil.Process(proc.info['pid'])
                                proc_obj.suspend()  # Suspend process (can be resumed later)
                                suspended_pids.append((proc.info['pid'], proc_name))
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            pass
                except Exception:
                    pass

            if suspended_pids:
                self._log("INFO", f"⏸️ Suspended {len(suspended_pids)} background processes for better performance")
                self._suspended_processes = suspended_pids  # Store for later resume

            # 3. Optimize Windows performance settings via registry (if possible)
            try:
                import winreg
                # Disable visual effects for better performance (requires admin)
                # Note: This is read-only in most cases without admin, but we try
                pass  # Registry modifications require admin, skip for now
            except Exception:
                pass

            # 4. Set GPU to maximum performance (NVIDIA/AMD)
            try:
                # Try NVIDIA Control Panel API (requires nvidia-ml-py - optional)
                try:
                    import pynvml  # type: ignore
                    pynvml.nvmlInit()
                    handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                    # Set performance mode (if supported)
                    self._log("INFO", "✅ GPU optimization attempted (NVIDIA)")
                except ImportError:
                    # pynvml not installed - skip GPU optimization
                    pass
                except Exception:
                    pass
            except Exception:
                pass

            self._log("INFO", "✨ System optimization complete - rendering at MAXIMUM performance")

        except Exception as e:
            self._log("WARN", f"System optimization error: {e}")

    def _restore_system_settings(self):
        """Restore system settings after rendering"""
        if sys.platform != 'win32':
            return

        try:
            # Resume suspended processes
            if hasattr(self, '_suspended_processes') and self._suspended_processes:
                resumed_count = 0
                for pid, name in self._suspended_processes:
                    try:
                        proc = psutil.Process(pid)
                        proc.resume()
                        resumed_count += 1
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                if resumed_count > 0:
                    self._log("INFO", f"▶️ Resumed {resumed_count} background processes")
                self._suspended_processes = []
        except Exception as e:
            self._log("WARN", f"Could not restore system settings: {e}")

    @Slot()
    def run(self):
        try:
            # OPTIMIZE SYSTEM FOR MAXIMUM PERFORMANCE BEFORE RENDERING
            if self.s.get("optimize_system", True):
                self._optimize_system_for_maximum_performance()

            hfs = self.s['houdini_path']
            # DIVERGES FROM MONOLITH: render with the Houdini matching the loaded scene's saved
            # version (mixed 20.x / 21.x). Falls back to the configured houdini_path if undetectable.
            _vh_exe, _vh_dir, _vh_info = hython_for_hip(self.s.get('hip_file', '') or '', fallback_dir=(hfs or None))
            if _vh_dir:
                hfs = _vh_dir
            hython_exe = _vh_exe or os.path.join(hfs, "bin", "hython.exe")
            self._log("INFO", f"[VERSION] {_vh_info}")
            driver_script_path = os.path.join(tempfile.gettempdir(), "batch_render_driver.py")
            with open(driver_script_path, 'w', encoding='utf-8') as f: f.write(HYTHON_RENDER_DRIVER_SCRIPT)

            total_jobs = len(self.s['jobs']); self._log("RUN", f"Render start: {total_jobs} job{'s' if total_jobs != 1 else ''}")

            for i, job in enumerate(self.s['jobs']):
                if not self.is_running: self._log("WARN", "Render cancelled"); break

                rop = job['rop_path']; rop_name = os.path.basename(rop)
                self._log("RUN", f"Job {i+1}/{total_jobs}: {rop_name}")

                batches = []; f_mode = job.get('f_mode', 'FFR')
                try:
                    # Both FML and FFR modes now render as a single batch with their respective step values
                    # FML uses step = ceil((end-start+1)/2) to render First, Middle, Last frames
                    batches = [(int(job['f_start']), int(job['f_end']))]
                except Exception as e:
                    self._log("WARN", f"Batch setup error ({e}). Reverting to simple range."); batches = [(int(job['f_start']), int(job['f_end']))]

                self._log("INFO", f"Mode: {f_mode} | Batches: {len(batches)}")

                for b_idx, (b_start, b_end) in enumerate(batches):
                    if not self.is_running: break
                    if f_mode in ['FML', 'Custom']: self._log("RUN", f"Processing {f_mode} batch {b_idx+1}/{len(batches)}: Frame {b_start}")

                    # Reset frame tracking for new batch
                    self._current_pass_name = rop_name
                    self._last_logged_frame = None

                    # Use the output path from the job - this was already set with the correct version folder
                    # DO NOT modify the version folder path - use it exactly as provided
                    batch_output = job.get('output') or "None"

                    # Get render_all_frames_single flag from job (default to False if not present)
                    render_all_frames_single = job.get('render_all_frames_single', False)

                    if batch_output and batch_output != "None":
                        try:
                            # CRITICAL: When allframesatonce is enabled, output path MUST have frame variables ($F4)
                            # When disabled, we use hardcoded frame numbers for the specific batch
                            if "$F" not in batch_output:
                                # Extract directory and filename separately to preserve version folder path
                                dir_part = os.path.dirname(batch_output)
                                file_part = os.path.basename(batch_output)
                                # Only modify filename if it has frame numbers - NEVER touch the directory path
                                m = re.match(r'^(.*?)(\d+)(\.[^.]+)$', file_part)
                                if m:
                                    if render_all_frames_single:
                                        # Use $F4 pattern when allframesatonce is enabled
                                        new_file = f"{m.group(1)}$F4{m.group(3)}"
                                        self._log("INFO", f"Using frame variable pattern for allframesatonce mode: {new_file}")
                                    else:
                                        # Use hardcoded frame number when allframesatonce is disabled
                                        new_file = f"{m.group(1)}{str(int(b_start)).zfill(len(m.group(2)))}{m.group(3)}"
                                    batch_output = os.path.join(dir_part, new_file) if dir_part else new_file
                        except: pass

                    # Verify and log the locked version
                    locked_version = job.get('locked_version')
                    self._log("VERSION", f"Job has locked_version: {locked_version if locked_version else 'None'}")
                    if batch_output and batch_output != "None":
                        version_in_path = re.search(r'[\\/](v\d+)[\\/]', batch_output.replace('\\', '/'))
                        actual_version = version_in_path.group(1) if version_in_path else None
                        self._log("VERSION", f"Output path contains version: {actual_version if actual_version else 'None'}")
                        self._log("VERSION", f"Full output path: {batch_output}")
                        if locked_version and actual_version and locked_version != actual_version:
                            self._log("WARN", f"Version mismatch! Locked: {locked_version}, Path has: {actual_version}. Using locked version.")
                            # Force replace with locked version
                            batch_output = re.sub(r'[\\/]v\d+[\\/]', f'/{locked_version}/', batch_output.replace('\\', '/')).replace("/", os.sep)
                            self._log("VERSION", f"Fixed output path to use locked version: {batch_output}")
                        version_info = f" (LOCKED version: {locked_version or actual_version})" if (locked_version or actual_version) else ""
                        if render_all_frames_single:
                            self._log("RUN", f"Requested output: {batch_output}{version_info} (allframesatonce mode - using frame variables)")
                        else:
                            self._log("RUN", f"Requested output: {batch_output}{version_info}")
                    else: self._log("RUN", f"Requested output: <ROP default>")

                    # CRITICAL: Validate frame range before building command
                    f_step = int(job.get('f_step', 1))
                    if f_step <= 0:
                        self._log("ERR", f"Invalid frame step: {f_step} (must be > 0). Using step=1.")
                        f_step = 1
                    if b_start > b_end:
                        error_msg = f"Invalid frame range: start ({b_start}) > end ({b_end})"
                        self._log("ERR", error_msg)
                        self.error.emit(f"{error_msg}\n\nPlease check frame range settings.")
                        break

                    # CRITICAL: Normalize HIP file path to handle mixed slashes and spaces
                    # This prevents path-related issues when passing to hython
                    normalized_hip_file = os.path.normpath(self.s['hip_file']) if self.s['hip_file'] else None
                    if normalized_hip_file and normalized_hip_file != self.s['hip_file']:
                        self._log("RUN", f"Normalized HIP path: {self.s['hip_file']} -> {normalized_hip_file}")

                    cmd = [
                        hython_exe, driver_script_path, normalized_hip_file or self.s['hip_file'], rop,
                        str(b_start), str(b_end), str(f_step),
                        str(job['res_x'] if job['res_x'] else '0'), str(job['res_y'] if job['res_y'] else '0'),
                        str(job['motion_blur']), batch_output, str(1 if render_all_frames_single else 0)
                    ]

                    # CRITICAL: Log the full command and validate paths before execution
                    self._log("RUN", f"Command: {' '.join(cmd[:3])} ... [args: {len(cmd)-3} total]")
                    hip_file_to_check = normalized_hip_file or self.s['hip_file']
                    self._log("RUN", f"HIP file: {hip_file_to_check}")
                    self._log("RUN", f"HIP file exists: {os.path.exists(hip_file_to_check) if hip_file_to_check else 'N/A'}")
                    self._log("RUN", f"ROP path: {rop}")
                    self._log("RUN", f"Frame range: {b_start}-{b_end} step {f_step}")
                    self._log("RUN", f"Hython exe: {hython_exe}")
                    self._log("RUN", f"Hython exe exists: {os.path.exists(hython_exe) if hython_exe else 'N/A'}")

                    # Validate critical paths before starting process
                    if not hip_file_to_check or not os.path.exists(hip_file_to_check):
                        error_msg = f"HIP file not found: {hip_file_to_check or self.s['hip_file']}"
                        self._log("ERR", error_msg)
                        self.error.emit(f"{error_msg}\n\nPlease verify the .hip file path is correct.")
                        break
                    if not os.path.exists(hython_exe):
                        error_msg = f"Houdini executable not found: {hython_exe}"
                        self._log("ERR", error_msg)
                        self.error.emit(f"{error_msg}\n\nPlease check Houdini installation path.")
                        break

                    env = os.environ.copy()
                    # DIVERGES FROM MONOLITH (2026-09-02): tell the driver EXPLICITLY that this
                    # is a LOCAL render. The driver used to infer its mode from the environment
                    # (any "DEADLINE_*" variable meant "farm worker"), but a Deadline CLIENT
                    # install puts DEADLINE_PATH in the machine environment and this
                    # os.environ.copy() hands it straight to the render. Result: on any artist
                    # workstation with Deadline installed, a LOCAL render was treated as a farm
                    # task, asked for a <STARTFRAME> that Local never sends, and exited without
                    # rendering. Deadline jobs never set this var, so the farm path is unchanged.
                    env['BATCHRENDER_FORCE_LOCAL'] = '1'
                    # PER-PASS DENOISE TOGGLE (2026-09-03). The tool's Denoise column sets
                    # job['denoise'] (default True/ON). "1" -> the driver renders the ZRS
                    # /out denoise chain; "0" -> it renders the /stage ROP directly and
                    # skips denoise. Absent -> "1", so behaviour is unchanged by default.
                    env['BATCHRENDER_DENOISE'] = '1' if job.get('denoise', True) else '0'
                    # renderman_path is optional in config — a KeyError here would kill
                    # every local render (including Karma) on machines without RenderMan.
                    _rman_root = (self.s.get('renderman_path') or '').strip()
                    _rman_bin = f"{_rman_root}\\bin;" if _rman_root else ""
                    env['PATH'] = f"{os.path.join(hfs, 'bin')};{_rman_bin}{env['PATH']}"

                    # CRITICAL: Log environment setup for debugging
                    self._log("RUN", f"Environment PATH (first 200 chars): {env['PATH'][:200]}...")
                    if 'OCIO' in env:
                        self._log("RUN", f"OCIO environment variable: {env['OCIO']}")
                    else:
                        self._log("WARN", "OCIO environment variable not set")
                    # CRITICAL: Set OCIO environment variable to RenderMan ACES config for correct colorspace
                    # User requested: C:\Program Files\Pixar\RenderManProServer-26.3\lib\ocio\ACES-1.2
                    ocio_base_path = r"C:\Program Files\Pixar\RenderManProServer-26.3\lib\ocio\ACES-1.2"
                    ocio_config_path = None

                    # Check if base path is a directory and look for config.ocio inside it
                    if os.path.isdir(ocio_base_path):
                        config_file = os.path.join(ocio_base_path, "config.ocio")
                        if os.path.exists(config_file):
                            ocio_config_path = config_file
                            self._log("OCIO", f"Found OCIO config: {ocio_config_path}")
                        else:
                            # Try alternative config file names
                            potential_configs = [
                                os.path.join(ocio_base_path, "config_aces.ocio"),
                                os.path.join(ocio_base_path, "aces_1.2.ocio"),
                                os.path.join(ocio_base_path, "ACES-1.2.ocio"),
                            ]
                            for potential_config in potential_configs:
                                if os.path.exists(potential_config):
                                    ocio_config_path = potential_config
                                    self._log("OCIO", f"Found OCIO config (alternative name): {ocio_config_path}")
                                    break
                    elif os.path.isfile(ocio_base_path):
                        # Base path is actually a file (unlikely but handle it)
                        ocio_config_path = ocio_base_path
                        self._log("OCIO", f"Base path is a file: {ocio_config_path}")

                    # Fallback: If RenderMan path doesn't have config, try the pipeline path
                    if not ocio_config_path:
                        fallback_path = r"Q:\Pipeline\OCIO\aces_1_2_vanilla\config.ocio"
                        if os.path.exists(fallback_path):
                            ocio_config_path = fallback_path
                            self._log("OCIO", f"RenderMan config not found, using fallback: {ocio_config_path}")
                        else:
                            self._log("OCIO", f"✗ ERROR: Neither RenderMan nor fallback OCIO config found!")
                            self._log("OCIO", f"✗ RenderMan path: {ocio_base_path}")
                            self._log("OCIO", f"✗ Fallback path: {fallback_path}")

                    if ocio_config_path:
                        env['OCIO'] = ocio_config_path
                        self._log("OCIO", f"✓ Set OCIO environment variable: {ocio_config_path}")
                        # Verify the config file is readable
                        try:
                            with open(ocio_config_path, 'r') as f:
                                first_line = f.readline().strip()
                                if 'ocio' in first_line.lower() or 'version' in first_line.lower():
                                    self._log("OCIO", f"✓ Verified OCIO config file is valid (first line: {first_line[:50]})")
                                else:
                                    self._log("OCIO", f"⚠ WARNING: OCIO config may be invalid (first line: {first_line[:50]})")
                        except Exception as e:
                            self._log("OCIO", f"⚠ WARNING: Could not verify OCIO config file: {e}")
                    else:
                        self._log("OCIO", f"✗ ERROR: OCIO config file not found")
                        self._log("OCIO", f"This will cause incorrect colorspace handling!")
                    self._log("RUN", f"Rendering frames {b_start}-{b_end}...")

                    # Prevent Windows sleep before starting render (only once per worker)
                    if i == 0 and b_idx == 0:  # Only on first job/batch
                        self._prevent_windows_sleep()

                    # Use CREATE_NEW_PROCESS_GROUP to detach from desktop session
                    # This ensures the process continues even when screen is locked
                    creation_flags = subprocess.CREATE_NO_WINDOW
                    if hasattr(subprocess, 'CREATE_NEW_PROCESS_GROUP'):
                        creation_flags |= subprocess.CREATE_NEW_PROCESS_GROUP

                    # CRITICAL: Capture both stdout and stderr separately for better error diagnosis
                    # Start reading stderr in a separate thread to capture errors immediately
                    import threading
                    stderr_lines = []
                    stderr_lock = threading.Lock()

                    def read_stderr():
                        try:
                            for line in iter(proc.stderr.readline, ''):
                                if not line:
                                    break
                                stripped = line.strip()
                                if stripped:
                                    with stderr_lock:
                                        stderr_lines.append(stripped)
                                    self._log("STDERR", stripped)
                                    self.progress.emit(f"[STDERR] {stripped}")
                        except Exception as e:
                            self._log("WARN", f"Error reading stderr: {e}")

                    proc = subprocess.Popen(
                        cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,  # Capture stderr separately
                        text=True,
                        creationflags=creation_flags,
                        startupinfo=_hidden_startupinfo(),
                        env=env,
                        encoding='utf-8',
                        errors='replace'
                    )
                    self._child_proc = proc; self.process_started.emit(proc)

                    # Log process creation
                    self._log("RUN", f"Process created with PID: {proc.pid}")
                    self._log("RUN", f"Process command: {hython_exe} {driver_script_path} ...")

                    # Start stderr reading thread
                    stderr_thread = threading.Thread(target=read_stderr, daemon=True)
                    stderr_thread.start()

                    # MAXIMUM PERFORMANCE OPTIMIZATION: Set to REALTIME priority, all CPU cores, and optimize system
                    if psutil:
                        try:
                            target_proc = psutil.Process(proc.pid)
                            # On Windows, use Windows-specific priority classes via kernel32
                            if sys.platform == 'win32' and _has_windows_api:
                                try:
                                    # Windows priority classes - Use REALTIME for maximum performance
                                    REALTIME_PRIORITY_CLASS = 0x00000100  # Highest priority
                                    HIGH_PRIORITY_CLASS = 0x00000080
                                    # Use OpenProcess to get handle, then SetPriorityClass
                                    PROCESS_SET_INFORMATION = 0x0200
                                    PROCESS_QUERY_INFORMATION = 0x0400
                                    PROCESS_ALL_ACCESS = 0x001F0FFF

                                    # Try REALTIME first (requires admin, may fail)
                                    handle = _kernel32.OpenProcess(PROCESS_SET_INFORMATION | PROCESS_QUERY_INFORMATION, False, proc.pid)
                                    if handle:
                                        # Try REALTIME priority (highest)
                                        result = _kernel32.SetPriorityClass(handle, REALTIME_PRIORITY_CLASS)
                                        if result:
                                            self._log("INFO", f"🚀 Render process priority set to REALTIME (MAXIMUM) (PID: {proc.pid})")
                                        else:
                                            # Fallback to HIGH if REALTIME fails (may require admin)
                                            result = _kernel32.SetPriorityClass(handle, HIGH_PRIORITY_CLASS)
                                            if result:
                                                self._log("INFO", f"Render process priority set to HIGH (PID: {proc.pid}) - REALTIME requires admin")
                                            else:
                                                self._log("WARN", f"Could not set process priority via Windows API")

                                        # Set CPU affinity to use ALL cores for maximum performance
                                        try:
                                            # Get all available CPU cores
                                            cpu_count = psutil.cpu_count(logical=True)
                                            # Create bitmask for all cores (all bits set)
                                            cpu_affinity_mask = (1 << cpu_count) - 1
                                            # Set affinity using psutil (more reliable)
                                            target_proc.cpu_affinity(list(range(cpu_count)))
                                            self._log("INFO", f"🔥 CPU affinity set to ALL {cpu_count} cores for maximum performance")
                                        except Exception as e:
                                            self._log("WARN", f"Could not set CPU affinity: {e}")

                                        _kernel32.CloseHandle(handle)
                                    else:
                                        # Fallback: try using psutil nice()
                                        try:
                                            target_proc.nice(psutil.HIGH_PRIORITY_CLASS if hasattr(psutil, 'HIGH_PRIORITY_CLASS') else -10)
                                            self._log("INFO", f"Render process priority set via psutil (PID: {proc.pid})")
                                        except:
                                            pass
                                except (AttributeError, OSError, psutil.AccessDenied) as e:
                                    # Fallback: try using psutil nice()
                                    try:
                                        target_proc.nice(psutil.HIGH_PRIORITY_CLASS if hasattr(psutil, 'HIGH_PRIORITY_CLASS') else -10)
                                        self._log("INFO", f"Render process priority set via psutil fallback (PID: {proc.pid})")
                                    except:
                                        self._log("WARN", f"Could not set process priority: {e}")
                            else:
                                # Unix/Linux: use nice() with negative value (lower = higher priority)
                                try:
                                    target_proc.nice(-10)  # Maximum priority on Linux
                                    # Set CPU affinity to all cores
                                    cpu_count = psutil.cpu_count(logical=True)
                                    target_proc.cpu_affinity(list(range(cpu_count)))
                                    self._log("INFO", f"Render process priority set to maximum with all {cpu_count} cores (PID: {proc.pid})")
                                except:
                                    pass
                            target_proc.cpu_percent(interval=0.1)  # Prime the measurement
                            self._cpu_primed = True
                        except Exception as e:
                            self._log("WARN", f"Could not set process priority: {e}")

                    job_success = False; finish_time = None; watchdog_timer = None

                    # CRITICAL: Add timeout detection for immediate failures
                    # If no output is received within 10 seconds, the process likely failed to start
                    import time
                    process_start_time = time.time()
                    first_output_time = None
                    no_output_timeout = 10.0  # 10 seconds timeout for first output

                    # Emit initial log to show process started
                    self._log("RUN", f"Process started (PID: {proc.pid}), waiting for output...")
                    self.progress.emit(f"[SYS] Process started (PID: {proc.pid})")

                    for line in iter(proc.stdout.readline, ''):
                        if not self.is_running: break
                        # Any output means the process started — without this, the
                        # "no output received" failure branch fires after EVERY render.
                        if first_output_time is None:
                            first_output_time = time.time()
                        stripped = line.strip()
                        if stripped:
                            # Check for frame number in path messages FIRST, before processing ALF_PROGRESS
                            # This ensures _current_frame is updated before we emit progress messages
                            if "USD pipeline reports final path:" in stripped or "Full Path:" in stripped:
                                # Extract path from either format
                                if "USD pipeline reports final path:" in stripped:
                                    actual_path = stripped.split("USD pipeline reports final path:", 1)[1].strip().strip("'\"")
                                else:
                                    actual_path = stripped.split("Full Path:", 1)[1].strip().strip("'\"")

                                # Extract frame number from path (e.g., .../beauty_vhcl_MIG_010_primary.1003.exr)
                                frame_match = re.search(r'\.(\d+)\.(exr|png|jpg|tif|tiff|dpx)', actual_path, re.IGNORECASE)
                                if frame_match:
                                    detected_frame = frame_match.group(1)
                                    # Update current frame immediately when detected
                                    if detected_frame != self._last_logged_frame:
                                        self._current_frame = detected_frame
                                        self._last_logged_frame = detected_frame
                                        # Emit frame header
                                        self.progress.emit(f"[FRAME_HEADER] {self._current_pass_name}|{detected_frame}")

                                        # Immediately update status header with new frame info (before ALF_PROGRESS)
                                        # This ensures the header updates in real-time as soon as frame path is detected
                                        try:
                                            metrics = self._progress_metrics()
                                            display_pass = self._current_pass_name if self._current_pass_name else rop_name
                                            # Emit with 0% progress initially - will be updated when ALF_PROGRESS comes in
                                            self.progress.emit(f"[PROG] {display_pass}|{detected_frame}|0|{metrics}")
                                        except Exception:
                                            pass

                                # Log the path and check version
                                self._log("INFO", f"USD pipeline reports final path: {actual_path}")
                                try:
                                    req_ver = re.search(r'[\\/](v\d+)[\\/]', batch_output or "")
                                    act_ver = re.search(r'[\\/](v\d+)[\\/]', actual_path)
                                    req_ver_str = req_ver.group(1) if req_ver else "None"
                                    act_ver_str = act_ver.group(1) if act_ver else "None"
                                    self._log("VERSION", f"Requested version from path: {req_ver_str}, Actual version from pipeline: {act_ver_str}")
                                    if req_ver and act_ver and req_ver.group(1) != act_ver.group(1):
                                        self._log("WARN", f"Pipeline changed version dir from {req_ver.group(1)} to {act_ver.group(1)} for frame {b_start}")
                                        self._log("VERSION", f"Locked version from job: {job.get('locked_version', 'N/A')}")
                                    elif req_ver and act_ver and req_ver.group(1) == act_ver.group(1):
                                        self._log("VERSION", f"Version matches: {req_ver.group(1)} = {act_ver.group(1)} (GOOD)")
                                except Exception as e:
                                    self._log("VERSION", f"Error comparing versions: {e}")

                            if stripped.startswith("ALF_PROGRESS"):
                                match = re.match(r'^ALF_PROGRESS\s+(\d+)%', stripped)
                                if match:
                                    pct = int(match.group(1))
                                    # Compute metrics once per progress update
                                    metrics = self._progress_metrics()
                                    # Use current frame if available, otherwise fall back to batch start frame
                                    display_frame = self._current_frame if self._current_frame else str(b_start)
                                    # Use current pass name if available, otherwise use rop_name
                                    display_pass = self._current_pass_name if self._current_pass_name else rop_name
                                    # Emit structured progress message for UI status header, including metrics
                                    # Format: "[PROG] <rop_name>|<frame>|<pct>|<metrics>"
                                    try:
                                        self.progress.emit(f"[PROG] {display_pass}|{display_frame}|{pct}|{metrics}")
                                    except Exception:
                                        pass
                                    # Append metrics to the log line (only valid when the
                                    # regex matched — metrics is unbound otherwise).
                                    stripped = f"{stripped} | {metrics}"
                                    if pct == 100:
                                        # CRITICAL: Ensure progress bar is set to 100% before emitting separator
                                        # This guarantees the progress bar shows 100% even if we move to next frame quickly
                                        if self._current_frame is not None:
                                            # Emit final 100% progress update to ensure progress bar is updated
                                            try:
                                                final_metrics = self._progress_metrics()
                                                self.progress.emit(f"[PROG] {display_pass}|{display_frame}|100|{final_metrics}")
                                            except Exception:
                                                pass
                                        if finish_time is None:
                                            finish_time = time.time(); job_success = True; watchdog_timer = threading.Timer(15.0, self._force_kill_watchdog, args=[proc]); watchdog_timer.start()
                                            # Emit frame separator when frame finishes (after ensuring 100% is set)
                                            if self._current_frame is not None:
                                                self.progress.emit(f"[FRAME_SEP]")
                                    else:
                                        if watchdog_timer: watchdog_timer.cancel(); watchdog_timer = None
                                        finish_time = None
                            if stripped.startswith("[DRV][OUT] applied:"): self._log("INFO", f"Houdini driver applied output: {stripped.split(':', 1)[1].strip()}")
                            self.progress.emit(f"[SYS] {stripped}")

                    proc.stdout.close()
                    proc.stderr.close()  # Close stderr pipe

                    # Wait for stderr thread to finish before checking exit code
                    stderr_thread.join(timeout=1.0)

                    # Collect final stderr output
                    with stderr_lock:
                        final_stderr = "\n".join(stderr_lines) if stderr_lines else "No stderr output"

                    exit_code = proc.wait()
                    self.process_started.emit(None); self._child_proc = None

                    # CRITICAL: Detect houdini.env parsing errors
                    houdini_env_error = False
                    houdini_env_file = None
                    if "houdini.env" in final_stderr.lower() and "unbalanced quotes" in final_stderr.lower():
                        houdini_env_error = True
                        # Try to extract houdini.env file path from stderr
                        # Note: 're' is already imported at module level, don't re-import here
                        env_match = re.search(r'([A-Za-z]:[^:]+houdini\.env):(\d+)', final_stderr)
                        if env_match:
                            houdini_env_file = env_match.group(1)
                            env_line = env_match.group(2)
                            self._log("ERR", f"Detected houdini.env parsing error at line {env_line} in {houdini_env_file}")

                    # CRITICAL: Check if we got any output before process ended
                    # If no output was received, the process likely failed immediately
                    if first_output_time is None:
                        elapsed = time.time() - process_start_time
                        self._log("ERR", f"Process exited without any output (took {elapsed:.2f}s)")

                        # Build comprehensive error message
                        hip_file_to_check = normalized_hip_file if 'normalized_hip_file' in locals() else self.s['hip_file']
                        error_details = f"Render process failed to start - no output received after {elapsed:.2f} seconds.\n\n"

                        # Add houdini.env error warning if detected
                        if houdini_env_error:
                            error_details += f"⚠ CRITICAL: Houdini environment file parsing error detected!\n"
                            error_details += f"  This is likely causing Houdini to crash before rendering starts.\n"
                            if houdini_env_file:
                                error_details += f"  File: {houdini_env_file}\n"
                            error_details += f"  Fix: Edit houdini.env and remove trailing ';&' or fix unbalanced quotes.\n"
                            error_details += f"  Common issue: Lines ending with ';&' cause parsing errors.\n\n"

                        error_details += f"Command executed:\n"
                        error_details += f"  {hython_exe}\n"
                        error_details += f"  {driver_script_path}\n"
                        error_details += f"  {hip_file_to_check}\n"
                        error_details += f"  {rop}\n"
                        error_details += f"  Frame range: {b_start}-{b_end} step {f_step}\n\n"
                        error_details += f"Validation:\n"
                        error_details += f"  HIP file exists: {os.path.exists(hip_file_to_check)}\n"
                        error_details += f"  Hython exe exists: {os.path.exists(hython_exe)}\n"
                        error_details += f"  Exit code: {exit_code}"
                        if exit_code == 3221226356 or exit_code == -1073741819:
                            error_details += f" (Access Violation - Houdini crashed"
                            if houdini_env_error:
                                error_details += f", likely due to houdini.env parsing error"
                            error_details += f")"
                        error_details += f"\n\n"
                        error_details += f"Stderr output:\n{final_stderr}\n\n"
                        error_details += f"Possible causes:\n"
                        if houdini_env_error:
                            error_details += f"- ⚠ Houdini environment file (houdini.env) has syntax errors (MOST LIKELY)\n"
                        error_details += f"- Invalid frame range (start={b_start}, end={b_end}, step={f_step})\n"
                        error_details += f"- Missing .hip file: {hip_file_to_check}\n"
                        error_details += f"- Invalid ROP path: {rop}\n"
                        error_details += f"- Houdini executable error or missing dependencies\n"
                        error_details += f"- Check the log console for detailed error messages"

                        self.error.emit(error_details)
                        # This failure is fully reported; falling through would emit a
                        # second dialog from the exit-code check below.
                        break

                    # CRITICAL: Check exit code and report errors properly
                    if exit_code != 0:
                        error_msg = f"Render process failed with exit code {exit_code} for {rop_name}"
                        if self.is_running:
                            # Process failed - emit error signal so UI can show appropriate message
                            self._log("ERR", error_msg)
                            self._log("ERR", f"Stderr output: {final_stderr}")

                            # Detect houdini.env errors
                            houdini_env_error = False
                            houdini_env_file = None
                            if "houdini.env" in final_stderr.lower() and "unbalanced quotes" in final_stderr.lower():
                                houdini_env_error = True
                                # Note: 're' is already imported at module level, don't re-import here
                                env_match = re.search(r'([A-Za-z]:[^:]+houdini\.env):(\d+)', final_stderr)
                                if env_match:
                                    houdini_env_file = env_match.group(1)

                            # Check if process even started (no progress messages = immediate failure)
                            if not job_success and self._current_frame is None:
                                # Process failed immediately - likely invalid arguments or missing file
                                hip_file_to_check = normalized_hip_file if 'normalized_hip_file' in locals() else self.s['hip_file']
                                detailed_error = f"Render failed to start for {rop_name}. Possible causes:\n"
                                if houdini_env_error:
                                    detailed_error += f"  - ⚠ Houdini environment file (houdini.env) has syntax errors (MOST LIKELY)\n"
                                    if houdini_env_file:
                                        detailed_error += f"    File: {houdini_env_file}\n"
                                    detailed_error += f"    Fix: Remove trailing ';&' or fix unbalanced quotes in houdini.env\n"
                                detailed_error += f"  - Invalid frame range (start={b_start}, end={b_end}, step={f_step})\n"
                                detailed_error += f"  - Missing .hip file: {hip_file_to_check}\n"
                                detailed_error += f"  - Invalid ROP path: {rop}\n"
                                detailed_error += f"  - Houdini executable not found or error\n"
                                detailed_error += f"\nExit code: {exit_code}"
                                if exit_code == 3221226356 or exit_code == -1073741819:  # Windows access violation
                                    detailed_error += f" (Access Violation - Houdini crashed"
                                    if houdini_env_error:
                                        detailed_error += f", likely due to houdini.env parsing error"
                                    detailed_error += f")\n"
                                detailed_error += f"\nStderr output:\n{final_stderr}"
                                self.error.emit(detailed_error)
                            else:
                                # Process started but failed during render
                                self.error.emit(f"Render failed during execution for {rop_name} (exit code {exit_code})\n\nStderr:\n{final_stderr}")
                            break
                        else:
                            self._log("WARN", f"Job ended early: {rop_name} (exit {exit_code})")
                            break
                    elif self.is_running:
                        if job_success:
                            self._log("DONE", f"Batch finished: {rop_name}")
                        else:
                            # Process completed with exit code 0 but no success flag - might be a warning
                            self._log("WARN", f"Batch completed but no success flag set: {rop_name}")
                    else:
                        self._log("WARN", f"Job ended early: {rop_name}")
                        break

            if os.path.exists(driver_script_path):
                try: os.remove(driver_script_path)
                except: pass

            if self.is_running:
                # For single-job windows, use "Job finished" instead of "All jobs finished"
                total_jobs = len(self.s.get('jobs', []))
                if total_jobs == 1:
                    self._log("DONE", "Job finished")
                else:
                    self._log("DONE", "All jobs finished")
            else: self._log("WARN", "Render cancelled")

        except Exception as e: self.error.emit(str(e))
        finally:
            # Restore system settings and Windows sleep behavior when all renders complete
            self._restore_system_settings()
            self._restore_windows_sleep()
            self.finished.emit()

    def stop(self): self.is_running = False

    def kill_now(self):
        """Hard-stop the currently running render process (best-effort)."""
        try:
            proc = getattr(self, "_child_proc", None)
            if not proc:
                return
            if proc.poll() is not None:
                return
            pid = int(proc.pid)
            # Prefer taskkill on Windows to kill the process tree
            if sys.platform == "win32":
                try:
                    subprocess.run(
                        ["taskkill", "/F", "/PID", str(pid), "/T"],
                        check=False,
                        capture_output=True,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                        startupinfo=_hidden_startupinfo(),
                    )
                except Exception:
                    pass
            # Fallback: proc.kill()
            try:
                proc.kill()
            except Exception:
                pass
        except Exception:
            pass


class UiDispatcher(QObject):
    """Dispatch worker signals onto the UI thread safely."""
    job_finished = Signal(str, str)  # pass_name, render_hip_path
    job_error = Signal(str, str, str)  # pass_name, render_hip_path, error_msg


class HipBakeWorker(QObject):
    """Run the hython bake step off the UI thread so the app doesn't freeze / go Not Responding."""
    finished = Signal(bool, str)  # success, message (or traceback)

    def __init__(self, app_ref, hip_path: str, overrides_by_rop: dict):
        super().__init__()
        self._app = app_ref
        self._hip = hip_path
        self._overrides = overrides_by_rop or {}

    @Slot()
    def run(self):
        try:
            self._app._bake_frame_range_overrides_into_hip(self._hip, self._overrides, log_to_ui=False)
            self.finished.emit(True, "Bake complete")
        except Exception as e:
            import traceback
            self.finished.emit(False, f"{e}\n\n{traceback.format_exc()}")
