"""Deadline submission layer.

Extracted VERBATIM from batchRender_v22.0_Beta_Testing.py
(monolith lines 9101-9192 and 9195-9845).

Contains the Deadline API availability/import block, DEADLINE_REPOSITORY_PATH,
_find_deadlinecommand, fetch_deadline_pool_names, and the DeadlineSubmitter class.

hou / pxr are NEVER imported here (GUI-process module).
"""

import os
import sys
import subprocess
import tempfile
import shutil
import time
import re
import traceback
import threading
import uuid

from func.bootstrap import _hidden_startupinfo, _WINDOWS_NO_WINDOW
from func.config import (
    logger,
    _deadline_os_login_name,
    DEFAULT_DEADLINE_PRIORITY,
    app_path,
    CONFIG_FILE_PATH,
)
from func.hython_scripts import HYTHON_RENDER_DRIVER_SCRIPT
from func.houdini_versions import major_minor_for_hip, read_hip_version


try:
    # Try to import Deadline API - may not be available on all systems
    import sys
    deadline_paths = [
        r"C:\Program Files\Thinkbox\Deadline10\bin\deadlinecommand.exe",
        r"C:\Program Files\Thinkbox\Deadline\bin\deadlinecommand.exe",
        os.path.join(os.environ.get("DEADLINE_PATH", ""), "bin", "deadlinecommand.exe"),
    ]
    DEADLINE_AVAILABLE = any(os.path.exists(p) for p in deadline_paths if p)

    # Try to find Deadline Python API
    deadline_api_paths = [
        r"C:\Program Files\Thinkbox\Deadline10\bin\python\Deadline",
        r"C:\Program Files\Thinkbox\Deadline\bin\python\Deadline",
        os.path.join(os.environ.get("DEADLINE_PATH", ""), "bin", "python", "Deadline"),
    ]
    deadline_api_found = None
    for api_path in deadline_api_paths:
        if api_path and os.path.exists(api_path):
            if api_path not in sys.path:
                sys.path.insert(0, api_path)
            deadline_api_found = api_path
            break

    if deadline_api_found:
        try:
            from Deadline.DeadlineConnect import DeadlineCon as DeadlineConnect
            DEADLINE_API_AVAILABLE = True
        except ImportError:
            DEADLINE_API_AVAILABLE = False
            DeadlineConnect = None
    else:
        DEADLINE_API_AVAILABLE = False
        DeadlineConnect = None
except Exception:
    DEADLINE_AVAILABLE = False
    DEADLINE_API_AVAILABLE = False
    DeadlineConnect = None

# Deadline Repository Path - Always use this repository
DEADLINE_REPOSITORY_PATH = "//10.190.11.13/DeadlineRepository"


def _find_deadlinecommand():
    """Locate deadlinecommand.exe: DEADLINE_PATH env first, then standard install paths.
    Returns the path string or None."""
    try:
        dp = os.environ.get("DEADLINE_PATH", "").strip().strip('"')
        if dp:
            cand = os.path.join(dp, "deadlinecommand.exe")
            if os.path.exists(cand):
                return cand
        for cand in [r"C:\Program Files\Thinkbox\Deadline10\bin\deadlinecommand.exe",
                     r"C:\Program Files\Thinkbox\Deadline\bin\deadlinecommand.exe"]:
            if os.path.exists(cand):
                return cand
    except Exception:
        pass
    return None


def fetch_deadline_pool_names(timeout=10):
    """Fetch the list of render pool names from Deadline via `deadlinecommand -GetPoolNames`.
    Returns an order-preserving, de-duplicated list of pool names. Never raises;
    returns [] on any failure (no deadlinecommand, timeout, non-zero exit)."""
    dc = _find_deadlinecommand()
    if not dc:
        return []
    try:
        result = subprocess.run(
            [dc, "-GetPoolNames"],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            startupinfo=_hidden_startupinfo(),
        )
        if result.returncode != 0:
            return []
        pools = []
        seen = set()
        for line in (result.stdout or "").splitlines():
            name = line.strip()
            if not name or name.lower() == "none":
                continue
            if name in seen:
                continue
            seen.add(name)
            pools.append(name)
        return pools
    except Exception:
        return []


class DeadlineSubmitter:
    """Handles Deadline job submission with full integration support."""

    def __init__(self, deadline_config, app_config=None):
        self.config = deadline_config
        self.app_config = app_config or {}
        self.connection = None
        # Serialises the shared driver_latest.py / wrapper_latest.bat writes so a
        # PARALLEL launch (submit_job called from a thread pool -- see
        # _submit_to_deadline) never has two threads writing the same file at
        # once. The write is ~5ms and the content is identical across a launch's
        # passes, so the lock never meaningfully blocks. (2026-09-10)
        self._script_lock = threading.Lock()
        self._connect()

    def _connect(self):
        self.deadlinecommand = _find_deadlinecommand()

        self.connection = None
        if DEADLINE_API_AVAILABLE and DeadlineConnect:
            try: self.connection = DeadlineConnect(self.config.get('server', 'localhost'), int(self.config.get('port', 8080)))
            except: self.connection = None

        if not self.deadlinecommand and not self.connection:
            raise Exception("Could not find deadlinecommand.exe and DeadlineConnect is unavailable.")

    def submit_job(self, job_data, dependencies=None, parent_job_id=None, batch_name=None):
        """Submit a CommandLine job that runs a wrapper .bat on workers.

        Args:
            job_data: Dictionary containing job information
            dependencies: List of job IDs this job depends on (optional)
            parent_job_id: ID of parent job if this is a child job (optional)
            batch_name: Batch name for grouping jobs (optional)
        """
        if not getattr(self, "deadlinecommand", None) and not self.connection:
            self._connect()

        try:
            is_parent = job_data.get('is_parent', False)
            # --- 1) Normalize/Map paths ---
            def swap_drive(path_str: str) -> str:
                if not path_str:
                    return ""
                # Farm convention: user Z: maps to Q: on workers
                if len(path_str) > 1 and path_str[0].lower() == "z" and path_str[1] == ":":
                    return "Q:" + path_str[2:]
                return path_str

            hip_file = os.path.normpath(swap_drive(job_data.get("hip_file", "")))
            output_path = os.path.normpath(swap_drive(job_data.get("output", "")))
            rop_path = job_data.get("rop_path", "")

            # --- 2) Write scripts next to the hip on shared storage (Q:) ---
            hip_dir = os.path.dirname(hip_file)
            scripts_dir = os.path.join(hip_dir, "_deadline_scripts")
            os.makedirs(scripts_dir, exist_ok=True)

            timestamp = int(time.time())
            # Use stable filenames so new submissions always overwrite old scripts
            driver_name = "driver_latest.py"
            wrapper_name = "wrapper_latest.bat"
            driver_path = os.path.normpath(os.path.join(scripts_dir, driver_name))
            wrapper_path = os.path.normpath(os.path.join(scripts_dir, wrapper_name))

            # Get driver script content from this module
            driver_content = HYTHON_RENDER_DRIVER_SCRIPT
            with self._script_lock:
                with open(driver_path, "w", encoding="utf-8") as f:
                    f.write(driver_content)

            # --- 3) Wrapper: strict Houdini version + Deadline frame passthrough ---
            # CRITICAL: Deadline substitutes %STARTFRAME% in the Arguments line.
            # The batch file receives: wrapper.bat arg1 arg2 ... arg11 %STARTFRAME%
            # Use a simple approach: pass all arguments through using %* and let Python handle parsing

            # CRITICAL: Set OCIO config path BEFORE launching Houdini
            # This path should be a directory containing config.ocio
            # CHANGED 2026-09-03 (Harshal approved): ACES-1.2 -> ACES-1.3. See the long note on
            # the other copy of this block below (the job-environment one) for the measurement.
            # THIS copy is the one that matters most: it feeds OCIO_CFG into wrapper_latest.bat,
            # and the wrapper is AUTHORITATIVE for OCIO on the worker (it clears OCIO first,
            # then re-sets it from OCIO_CFG), so it OVERRIDES the job-environment value.
            # Changing only the other copy silently changes nothing on the farm.
            ocio_base_path = r"C:\Program Files\Pixar\RenderManProServer-26.3\lib\ocio\ACES-1.3"
            ocio_config_path = None

            # Check if base path is a directory and look for config.ocio inside it
            if os.path.isdir(ocio_base_path):
                config_file = os.path.join(ocio_base_path, "config.ocio")
                if os.path.exists(config_file):
                    ocio_config_path = config_file
                    print(f"[DEADLINE][OCIO] Found OCIO config: {ocio_config_path}")
                else:
                    # Try alternative config file names
                    potential_configs = [
                        os.path.join(ocio_base_path, "config_aces.ocio"),
                        os.path.join(ocio_base_path, "aces_1.3.ocio"),
                        os.path.join(ocio_base_path, "ACES-1.3.ocio"),
                    ]
                    for potential_config in potential_configs:
                        if os.path.exists(potential_config):
                            ocio_config_path = potential_config
                            print(f"[DEADLINE][OCIO] Found OCIO config (alternative name): {ocio_config_path}")
                            break
            elif os.path.isfile(ocio_base_path):
                # Base path is actually a file (unlikely but handle it)
                ocio_config_path = ocio_base_path
                print(f"[DEADLINE][OCIO] Base path is a file: {ocio_config_path}")

            # Fallback: If RenderMan path doesn't have config, try the pipeline path
            if not ocio_config_path:
                fallback_path = r"Q:\Pipeline\OCIO\aces_1_2_vanilla\config.ocio"
                if os.path.exists(fallback_path):
                    ocio_config_path = fallback_path
                    print(f"[DEADLINE][OCIO] RenderMan config not found, using fallback: {ocio_config_path}")
                else:
                    print(f"[DEADLINE][OCIO] ✗ ERROR: Neither RenderMan nor fallback OCIO config found!")
                    print(f"[DEADLINE][OCIO] ✗ RenderMan path: {ocio_base_path}")
                    print(f"[DEADLINE][OCIO] ✗ Fallback path: {fallback_path}")

            # DIVERGES FROM MONOLITH (version-aware farm): detect the scene's Houdini major.minor
            # so the wrapper resolves a MATCHING husk on whichever worker picks up the task
            # (mixed 20.x / 21.x farm). Fallback "20.5" preserves prior behavior if unreadable.
            hou_ver = major_minor_for_hip(hip_file) or "20.5"
            print(f"[DEADLINE][VERSION] Scene Houdini major.minor for wrapper: {hou_ver}")
            # DIVERGES FROM MONOLITH (2026-09-03): also pass the scene's EXACT build, so the
            # wrapper can prefer an exact-build match. A renderer plugin is registered PER
            # BUILD (RenderMan for Houdini lives in "Houdini 20.5.445\packages\..."), so
            # 20.5.522 is NOT a drop-in for a 20.5.445 scene -- it has no RenderMan at all.
            _hv = read_hip_version(hip_file)
            hou_full = ("%d.%d.%d" % _hv) if _hv else ""
            print(f"[DEADLINE][VERSION] Scene Houdini exact build for wrapper: {hou_full or 'unknown'}")
            _ocio_set = (f'set "OCIO_CFG={ocio_config_path}"' if ocio_config_path else 'set "OCIO_CFG="')
            # Shared pipeline OCIO fallback (on the network share, reachable by workers) -- tried on
            # the worker if the primary config is absent there, before falling back to bundled OCIO.
            _ocio_fallback = r"Q:\Pipeline\OCIO\aces_1_2_vanilla\config.ocio"

            batch_content = f"""@echo off
setlocal enabledelayedexpansion

echo [DEBUG] Wrapper running on: %COMPUTERNAME%

REM ---- OCIO: only set it if the config is actually readable on THIS worker. ----
REM DIVERGES FROM MONOLITH: the old wrapper set OCIO unconditionally to a path that is often
REM unreadable on the worker (RenderMan ocio), which broke Houdini color init. Guard with IF EXIST
REM so a missing config falls back to Houdini's bundled OCIO instead of failing the render.
{_ocio_set}
set "OCIO_FALLBACK={_ocio_fallback}"
REM This wrapper is AUTHORITATIVE for OCIO on THIS worker: try the configured config, then the
REM shared pipeline fallback, else CLEAR OCIO so Houdini uses its bundled config. Clearing first
REM also discards any unreadable OCIO inherited from the Deadline job env (which would otherwise
REM break Houdini color init before our driver can intervene).
set "OCIO="
if defined OCIO_CFG (
    if exist "!OCIO_CFG!" set "OCIO=!OCIO_CFG!"
)
if not defined OCIO (
    if exist "!OCIO_FALLBACK!" set "OCIO=!OCIO_FALLBACK!"
)
if defined OCIO (
    echo [OCIO] Using OCIO: !OCIO!
) else (
    echo [OCIO] No readable OCIO config on this worker - using Houdini bundled OCIO
)

REM ---- Version-aware Houdini: resolve the hython matching the scene's Houdini version. ----
REM DIVERGES FROM MONOLITH: scene saved in Houdini {hou_ver}.x; find a matching install on THIS
REM worker. A worker without that version fails cleanly (acceptable on a mixed farm by design).
REM FIXED 2026-09-03: this used to be a bare `for /d ... set TARGET_HYTHON=%%D`, and `for /d`
REM has no break, so the LAST enumerated build won -- 20.5.522 for a 20.5.445 scene on
REM ZASBGRWKR004. A renderer plugin is registered PER BUILD (RenderMan for Houdini installs
REM into "Houdini 20.5.445 packages renderman_for_houdini.json" and supports .278/.410/.445
REM only), so the wrong 20.5.x means "Unknown renderer selected" on a capable machine.
REM (Path written with spaces on purpose: batch_content is a NON-raw f-string, so a literal
REM backslash-r in a comment becomes a CARRIAGE RETURN in the generated .bat.)
REM Order now: (1) the scene's EXACT build, (2) the HIGHEST installed build of that
REM major.minor -- never "whatever the shell listed last".
set "HOU_VER={hou_ver}"
set "HOU_FULL={hou_full}"
set "TARGET_HYTHON="
set "PICK_RULE="

if defined HOU_FULL (
    if exist "C:\\Program Files\\Side Effects Software\\Houdini !HOU_FULL!\\bin\\hython.exe" (
        set "TARGET_HYTHON=C:\\Program Files\\Side Effects Software\\Houdini !HOU_FULL!\\bin\\hython.exe"
        set "PICK_RULE=exact scene build !HOU_FULL!"
    )
)

if not defined TARGET_HYTHON (
    set "BEST_BUILD="
    for /d %%D in ("C:\\Program Files\\Side Effects Software\\Houdini !HOU_VER!.*") do (
        if exist "%%D\\bin\\hython.exe" (
            set "CAND=%%~xD"
            set "CAND=!CAND:.=!"
            if not defined BEST_BUILD (
                set "BEST_BUILD=!CAND!"
                set "TARGET_HYTHON=%%D\\bin\\hython.exe"
            ) else (
                if !CAND! GTR !BEST_BUILD! (
                    set "BEST_BUILD=!CAND!"
                    set "TARGET_HYTHON=%%D\\bin\\hython.exe"
                )
            )
        )
    )
    if defined TARGET_HYTHON set "PICK_RULE=highest !HOU_VER! build !BEST_BUILD! - scene wanted !HOU_FULL!, exact build not on this worker"
)

if not defined TARGET_HYTHON (
    echo [ERROR] Houdini !HOU_VER! is NOT installed on this worker ^(%COMPUTERNAME%^).
    echo [ERROR] This scene was saved in Houdini !HOU_FULL! and needs a matching install.
    echo [ERROR] Route the job to a worker that has Houdini !HOU_VER!, or install it there.
    exit /b 1
)
echo [DEBUG] Using Hython: !TARGET_HYTHON!
echo [DEBUG] Build pick rule: !PICK_RULE!

REM Pass all arguments through to hython - Python will parse them correctly
REM Deadline substitutes %STARTFRAME% which becomes the 12th argument
"!TARGET_HYTHON!" "%~dp0{driver_name}" %*
set EXIT_CODE=!errorlevel!
if !EXIT_CODE! neq 0 (
    echo [ERROR] Hython returned exit code: !EXIT_CODE!
)
exit /b !EXIT_CODE!
"""
            with self._script_lock:
                with open(wrapper_path, "w", encoding="utf-8") as f:
                    f.write(batch_content)

            # --- 4) Job Info ---
            # UNIQUE per call: a parallel launch submits many passes in the SAME
            # second, so a bare int-seconds timestamp would collide and two
            # threads would clobber each other's job/plugin info file. A uuid
            # suffix makes each pass's temp files its own. (2026-09-10)
            _uniq = uuid.uuid4().hex[:12]
            job_info_path = os.path.join(tempfile.gettempdir(), f"deadline_job_{timestamp}_{_uniq}.job")
            plugin_info_path = os.path.join(tempfile.gettempdir(), f"deadline_plugin_{timestamp}_{_uniq}.job")

            # CRITICAL: Format Frames field correctly for Deadline
            # Deadline accepts:
            # - Range format: "1001-1005" (Deadline splits into tasks with ChunkSize=1)
            # - Comma-separated: "1001,1043,1084" (Deadline creates one task per frame)
            # - Step notation: "1001-1005x1" (we need to remove 'x' notation)
            frames_str = job_data.get('frames', '1')
            f_mode = job_data.get("f_mode", "FFR")

            # For FML mode, frames_str is comma-separated (e.g., "1001,1043,1084")
            # Deadline accepts comma-separated frames and creates one task per frame
            if f_mode == "FML":
                print(f"[DEADLINE][FML] ========================================")
                print(f"[DEADLINE][FML] FML MODE DETECTED")
                print(f"[DEADLINE][FML] Comma-separated frames: '{frames_str}'")
                print(f"[DEADLINE][FML] ✓ Deadline will create one task per frame (3 tasks total)")
                print(f"[DEADLINE][FML] ✓ Using comma-separated format directly (no conversion needed)")
                print(f"[DEADLINE][FML] ========================================")
            # Range modes (FFR / Custom Frame Range). Only strip a redundant 'x1'
            # step; preserve a real step (e.g. Custom Frame Range '1001-1100x2') so
            # Deadline expands it into stepped tasks instead of rendering every frame.
            elif 'x' in frames_str:
                base, _, step_part = frames_str.partition('x')
                if step_part.strip() in ('', '1'):
                    frames_str = base
                    print(f"[DEADLINE] Removed redundant step (x1), using frames: '{frames_str}'")
                else:
                    print(f"[DEADLINE] Preserving stepped frame range: '{frames_str}'")
            # Deadline will split this range into individual tasks when ChunkSize=1

            # Get job name - ensure parent jobs use the exact name from job_data
            job_name = job_data.get('name', 'Houdini Render Job')

            # Debug: Log the job name being used
            if is_parent:
                print(f"[DEADLINE][DEBUG] Parent job name: {job_name}")
            else:
                print(f"[DEADLINE][DEBUG] Child job name: '{job_name}', BatchName: {batch_name or job_data.get('batch_name', 'NONE')}")

            # CRITICAL: Ensure job name is set exactly as specified - no modifications
            # For parent: LGT__[MODE]__[HIP_FILENAME]
            # For child: Just the pass name (rop_name)

            # Get Houdini icon path for custom job icon
            # FINAL ATTEMPT: Try multiple locations and naming conventions
            # Deadline CommandLine plugin may hardcode the CMD icon, but we'll try everything
            houdini_icon_path = None
            try:
                if getattr(sys, 'frozen', False):
                    app_path = os.path.dirname(sys.executable)
                else:
                    app_path = os.path.dirname(os.path.abspath(__file__))
                source_icon = os.path.join(app_path, "icons", "Houdini--Streamline-Simple-Icons.png")

                if os.path.exists(source_icon):
                    import shutil
                    copied_locations = []

                    # Try multiple Deadline icon locations
                    icon_locations = [
                        # Location 1: Custom icons folder
                        (os.path.join(DEADLINE_REPOSITORY_PATH, "custom", "icons"), "Houdini--Streamline-Simple-Icons.png"),
                        # Location 2: Plugin icons folder (might override CommandLine icon)
                        (os.path.join(DEADLINE_REPOSITORY_PATH, "plugins", "CommandLine", "icons"), "CommandLine.png"),
                        (os.path.join(DEADLINE_REPOSITORY_PATH, "plugins", "CommandLine", "icons"), "icon.png"),
                        # Location 3: Root icons folder
                        (os.path.join(DEADLINE_REPOSITORY_PATH, "icons"), "Houdini.png"),
                    ]

                    for icon_dir, icon_filename in icon_locations:
                        try:
                            os.makedirs(icon_dir, exist_ok=True)
                            dest_icon = os.path.join(icon_dir, icon_filename)
                            shutil.copy2(source_icon, dest_icon)
                            copied_locations.append(dest_icon)
                            print(f"[DEADLINE] Copied icon to: {dest_icon}")
                        except Exception as copy_err:
                            print(f"[DEADLINE] Failed to copy to {icon_dir}: {copy_err}")

                    # Use the first successful location as the icon path
                    if copied_locations:
                        # Try relative path from repository
                        rel_path = os.path.relpath(copied_locations[0], DEADLINE_REPOSITORY_PATH).replace("\\", "/")
                        houdini_icon_path = rel_path
                        print(f"[DEADLINE] Using icon path: {houdini_icon_path}")
                    else:
                        # Fallback: use original path
                        norm_path = os.path.normpath(source_icon)
                        houdini_icon_path = norm_path.replace("\\", "/")
                        print(f"[DEADLINE] Using original icon path: {houdini_icon_path}")
            except Exception as e:
                print(f"[DEADLINE] Could not set Houdini icon: {e}")
                import traceback
                print(f"[DEADLINE] Traceback: {traceback.format_exc()}")
                houdini_icon_path = None

            # Use CommandLine plugin (reverted from Houdini plugin)
            plugin_type = "CommandLine"

            # Per-hip values from ⚙ dialog (passed via job_data); fall back to global config
            chunk_size = max(1, int(job_data.get('chunk_size', self.config.get('chunk_size', 1))))
            priority = int(job_data.get('priority', self.config.get('priority', DEFAULT_DEADLINE_PRIORITY)))
            username = _deadline_os_login_name()
            # Failure detection (Job Properties): high error limits, no error-warning spam, ignore bad-worker marking.
            # See Deadline manual job info: OverrideJobFailureDetection, FailureDetectionJobErrors, etc.
            _deadline_fd_job_errors = 100000
            _deadline_fd_task_errors = 100000
            job_lines = [
                f"Plugin={plugin_type}",
                f"Name={job_name}",
                f"UserName={username}",
                f"Frames={frames_str}",
                f"ChunkSize={chunk_size}",
                f"ConcurrentTasks=1",
                f"Priority={priority}",
                "OverrideJobFailureDetection=true",
                f"FailureDetectionJobErrors={_deadline_fd_job_errors}",
                "OverrideTaskFailureDetection=true",
                f"FailureDetectionTaskErrors={_deadline_fd_task_errors}",
                "SendJobErrorWarning=false",
                "IgnoreBadJobDetection=true",
            ]

            # Add custom Houdini icon if available
            # Try multiple field names as different Deadline versions may use different fields
            if houdini_icon_path:
                job_lines.append(f"Icon={houdini_icon_path}")
                # Also try JobIcon (some Deadline versions use this)
                job_lines.append(f"JobIcon={houdini_icon_path}")
                # Try PluginIcon (plugin-specific icon override)
                job_lines.append(f"PluginIcon={houdini_icon_path}")
                print(f"[DEADLINE] Set custom icon fields: Icon, JobIcon, PluginIcon = {houdini_icon_path}")
            # Per-hip pools from ⚙ dialog, fall back to global config pools
            pools = job_data.get('pools')  # None when no per-hip settings configured
            if not pools or not isinstance(pools, list):
                pools = self.config.get('pools')
            if not pools or not isinstance(pools, list):
                pool_str = (self.config.get('pool') or "lgt_houdini").strip()
                pools = [p.strip() for p in pool_str.split(',') if p.strip()]
            if not pools:
                pools = ['lgt_houdini']
            job_lines.append(f"Pool={','.join(pools)}")
            if output_path:
                job_lines.append(f"OutputDirectory0={os.path.dirname(output_path)}")
                job_lines.append(f"OutputFilename0={os.path.basename(output_path)}")
            if dependencies:
                job_lines.append(f"JobDependencies={','.join(dependencies)}")

            # NEW APPROACH: Use BatchName for grouping (Deadline automatically groups by this)
            batch_name_to_use = batch_name or job_data.get('batch_name')
            if batch_name_to_use:
                job_lines.append(f"BatchName={batch_name_to_use}")
                print(f"[DEADLINE][DEBUG] Setting BatchName: {batch_name_to_use}")
                # Log the complete job info for debugging
                print(f"[DEADLINE][DEBUG] Job Info Lines (first 10):")
                for i, line in enumerate(job_lines[:10]):
                    print(f"[DEADLINE][DEBUG]   {i+1}. {line}")

            # Also set JobGroup for compatibility
            parent_job_name = job_data.get('parent_job_name')
            if parent_job_name:
                job_lines.append(f"JobGroup={parent_job_name}")

            if parent_job_id:
                # Also set ParentJobID (some Deadline versions use this)
                job_lines.append(f"ParentJobID={parent_job_id}")

            # For parent jobs, use a dummy command that waits a bit so the job is visible
            if is_parent:
                plugin_lines = [
                    r"Executable=C:\Windows\System32\cmd.exe",
                    r'Arguments=/c "timeout /t 2 /nobreak >nul & exit /b 0"',
                    r"StartupDirectory=C:\\",
                    "Shell=True",
                    "SingleFramesOnly=False",
                ]
                with open(job_info_path, "w", encoding="utf-8") as f:
                    f.write("\n".join(job_lines))
                with open(plugin_info_path, "w", encoding="utf-8") as f:
                    f.write("\n".join(plugin_lines))

                # Submit parent job
                submit_args = [self.deadlinecommand, job_info_path, plugin_info_path]
                proc = subprocess.Popen(
                    submit_args,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    creationflags=_WINDOWS_NO_WINDOW,
                    startupinfo=_hidden_startupinfo()
                )
                stdout, stderr = proc.communicate()
                if proc.returncode != 0:
                    raise Exception(f"Parent job submission failed: {stderr}\n{stdout}")
                m = re.search(r"JobID=([0-9a-fA-F]+)", stdout)
                if m:
                    return m.group(1)
                raise Exception(f"No Job ID returned for parent job: {stdout}")

            # --- 5) Plugin Info (rooted executable + rooted startup dir) ---
            # Get locked username from job_data (passed from _submit_to_deadline)
            locked_username = job_data.get("locked_username", "")
            cmd_args = [
                hip_file,
                rop_path,
                str(job_data.get("f_start", 1)),
                str(job_data.get("f_end", 100)),
                str(job_data.get("f_step", 1)),
                str(job_data.get("res_x", 0)),
                str(job_data.get("res_y", 0)),
                job_data.get("motion_blur", "Default"),
                output_path,
                str(1 if job_data.get("render_all_frames_single", False) else 0),
            ]
            # Pass locked username and version as explicit CLI arguments to the driver so it
            # does not rely solely on Deadline environment variables.
            # (Local renders ignore these extra args; the driver treats them as optional.)
            cmd_args.append(locked_username or "")
            # CRITICAL: Pass locked version as CLI argument (more reliable than environment variable)
            locked_version = job_data.get("locked_version", "")
            if locked_version:
                # Extract version number (e.g., "v002" -> 2)
                try:
                    version_num = int(locked_version.replace('v', ''))
                    cmd_args.append(str(version_num))
                    print(f"[DEADLINE] Passing locked version as CLI argument: {version_num}")
                except:
                    cmd_args.append("")  # Empty string if version parsing fails
            else:
                cmd_args.append("")  # Empty string if no locked version
            # Pass per-task frame token for CommandLine plugin.
            # Deadline replaces <STARTFRAME> at task time with the frame number.
            # CRITICAL: For FML mode, pass the comma-separated frame list
            # Driver script will use Deadline's task number to index into this list
            f_mode = job_data.get("f_mode", "FFR")
            if f_mode == "FML":
                # For FML, frames_str is comma-separated (e.g., "1001,1043,1084")
                # Pass it to driver script so it can determine which frame to render based on task number
                fml_frame_list = frames_str  # Comma-separated frame list
                cmd_args.append(fml_frame_list)
                print(f"[DEADLINE][FML] ✓ Passing FML frame list to driver (13th arg): '{fml_frame_list}'")
                print(f"[DEADLINE][FML] ✓ Driver script will use task number to index into this list")
            else:
                cmd_args.append("")  # Empty for non-FML modes
                print(f"[DEADLINE] Non-FML mode (f_mode='{f_mode}'), passing empty string for FML frame list")

            # Build arguments string for cmd.exe /c
            # The wrapper batch file uses %* to pass all arguments through
            # Format: /c wrapper_path arg1 arg2 ... <STARTFRAME>
            # Quote arguments that contain spaces OR cmd.exe metacharacters.
            # MEASURED 2026-09-04 (SPG_4910 scorpion pass): a RenderMan/husk output path
            # carries an angle-bracket frame token like "..._primary.<F4>.exr". Passed
            # UNQUOTED on a `cmd /c` line, cmd reads the `<` and `>` as input/output
            # REDIRECTION, so the task died in ~5s with "The system cannot find the file
            # specified" (exit 1) BEFORE the wrapper or hython ever ran. Karma outputs use
            # "$F4" (no metacharacters) so they were unaffected -- which is exactly why the
            # bug only showed on RenderMan passes. Quoting the arg makes cmd treat `<`/`>`
            # as literal; cmd then strips the quotes handing argv to the wrapper's %*, so
            # the driver still receives the clean path. Reproduced both ways at the cmd
            # level before fixing.
            _CMD_META = set(' \t<>&|^()')
            def safe_quote(s):
                """Quote if empty, or if it contains a space or a cmd.exe metacharacter."""
                s_str = str(s)
                if (not s_str) or any(ch in _CMD_META for ch in s_str):
                    escaped = s_str.replace('"', '\\"')
                    return f'"{escaped}"'
                return s_str

            # Build the command: wrapper_path followed by all arguments.
            # CRITICAL: the trailing <STARTFRAME> token MUST stay UNQUOTED -- Deadline
            # substitutes that literal tag with the per-task frame number at render time,
            # and it is a bare integer (e.g. 1001) with no metacharacters, so it never
            # needs quoting. Quote everything else (incl. an <F4>-style output path).
            quoted_args = [safe_quote(a) for a in ([wrapper_path] + cmd_args)]
            quoted_args.append("<STARTFRAME>")
            full_command = " ".join(quoted_args)

            plugin_lines = [
                r"Executable=C:\Windows\System32\cmd.exe",
                f'Arguments=/c {full_command}',
                r"StartupDirectory=C:\\",
                "Shell=True",
                # NOTE: We do NOT set SingleFramesOnly=True here because it can prevent
                # Deadline from properly splitting the job into multiple tasks.
                # Instead, we rely on ChunkSize=1 in the job info to create one task per frame,
                # and our driver script uses %STARTFRAME% to render only that frame.
            ]
            # Set environment variables for locked username and version (if provided)
            env_idx = 0
            if locked_username:
                plugin_lines.append(f"EnvironmentKeyValue{env_idx}=DEADLINE_LOCKED_USERNAME={locked_username}")
                env_idx += 1

            # CRITICAL: Set OCIO environment variable to RenderMan ACES config for correct colorspace
            # CHANGED 2026-09-03 (Harshal approved): ACES-1.2 -> ACES-1.3.
            # MEASURED with PyOpenColorIO 2.2.1 -- RenderMan 26.3 bundles OCIO 2.2.1, so:
            #   Houdini's own ...ocio-v2.3.ocio  -> RenderMan CANNOT read it (v2.3 too new)
            #   RenderMan ACES-1.2/config.ocio   -> readable, but it is an OCIO v1.0 config and
            #                                       its space NAMES do not match Houdini's
            #                                       (no "ACEScg", no "sRGB - Texture"), so the
            #                                       driver gave up and stamped all 45 products
            #                                       "ACES - ACES2065-1" as a fallback
            #   RenderMan ACES-1.3/config.ocio   -> OCIO v2.2, readable by BOTH, and the space
            #                                       names match Houdini on every column
            # NOTE: func/local/workers.py still forces ACES-1.2 for LOCAL renders -- deliberately
            # left alone here because that is a separate decision for Harshal to make.
            ocio_base_path = r"C:\Program Files\Pixar\RenderManProServer-26.3\lib\ocio\ACES-1.3"
            ocio_config_path = None

            # Check if base path is a directory and look for config.ocio inside it
            if os.path.isdir(ocio_base_path):
                config_file = os.path.join(ocio_base_path, "config.ocio")
                if os.path.exists(config_file):
                    ocio_config_path = config_file
                    print(f"[DEADLINE][OCIO] Found OCIO config: {ocio_config_path}")
                else:
                    # Try alternative config file names
                    potential_configs = [
                        os.path.join(ocio_base_path, "config_aces.ocio"),
                        os.path.join(ocio_base_path, "aces_1.3.ocio"),
                        os.path.join(ocio_base_path, "ACES-1.3.ocio"),
                    ]
                    for potential_config in potential_configs:
                        if os.path.exists(potential_config):
                            ocio_config_path = potential_config
                            print(f"[DEADLINE][OCIO] Found OCIO config (alternative name): {ocio_config_path}")
                            break
            elif os.path.isfile(ocio_base_path):
                # Base path is actually a file (unlikely but handle it)
                ocio_config_path = ocio_base_path
                print(f"[DEADLINE][OCIO] Base path is a file: {ocio_config_path}")

            # Fallback: If RenderMan path doesn't have config, try the pipeline path
            if not ocio_config_path:
                fallback_path = r"Q:\Pipeline\OCIO\aces_1_2_vanilla\config.ocio"
                if os.path.exists(fallback_path):
                    ocio_config_path = fallback_path
                    print(f"[DEADLINE][OCIO] RenderMan config not found, using fallback: {ocio_config_path}")
                    if logger:
                        logger.info(f"[DEADLINE][OCIO] Using fallback OCIO config: {ocio_config_path}")
                else:
                    print(f"[DEADLINE][OCIO] ✗ ERROR: Neither RenderMan nor fallback OCIO config found!")
                    print(f"[DEADLINE][OCIO] ✗ RenderMan path: {ocio_base_path}")
                    print(f"[DEADLINE][OCIO] ✗ Fallback path: {fallback_path}")
                    if logger:
                        logger.error(f"[DEADLINE][OCIO] OCIO config not found at RenderMan or fallback path")

            if ocio_config_path:
                # Verify the config file exists and is readable before setting
                if os.path.exists(ocio_config_path):
                    try:
                        with open(ocio_config_path, 'r') as f:
                            first_line = f.readline().strip()
                            if 'ocio' in first_line.lower() or 'version' in first_line.lower():
                                plugin_lines.append(f"EnvironmentKeyValue{env_idx}=OCIO={ocio_config_path}")
                                env_idx += 1
                                print(f"[DEADLINE][OCIO] ✓ Set OCIO environment variable: {ocio_config_path}")
                                print(f"[DEADLINE][OCIO] ✓ Verified OCIO config file is valid (first line: {first_line[:50]})")
                                if logger:
                                    logger.info(f"[DEADLINE][OCIO] Set OCIO={ocio_config_path}")
                            else:
                                print(f"[DEADLINE][OCIO] ⚠ WARNING: OCIO config may be invalid (first line: {first_line[:50]})")
                                print(f"[DEADLINE][OCIO] ⚠ Setting anyway, but colorspace may be incorrect")
                                plugin_lines.append(f"EnvironmentKeyValue{env_idx}=OCIO={ocio_config_path}")
                                env_idx += 1
                    except Exception as e:
                        print(f"[DEADLINE][OCIO] ✗ ERROR: Could not verify OCIO config file: {e}")
                        print(f"[DEADLINE][OCIO] ⚠ Setting anyway, but colorspace may be incorrect")
                        plugin_lines.append(f"EnvironmentKeyValue{env_idx}=OCIO={ocio_config_path}")
                        env_idx += 1
                else:
                    print(f"[DEADLINE][OCIO] ✗ ERROR: OCIO config file does NOT exist: {ocio_config_path}")
                    print(f"[DEADLINE][OCIO] ✗ Colorspace will be incorrect!")
                    if logger:
                        logger.error(f"[DEADLINE][OCIO] OCIO config file not found: {ocio_config_path}")
            else:
                print(f"[DEADLINE][OCIO] ✗ ERROR: OCIO config file not found")
                print(f"[DEADLINE][OCIO] ✗ Colorspace will be incorrect!")
                if logger:
                    logger.warning(f"[DEADLINE][OCIO] OCIO config file not found")

            # CRITICAL: Pass locked version as environment variable so all tasks use the same version
            locked_version = job_data.get("locked_version")
            if locked_version:
                # Extract version number (e.g., "v002" -> 2)
                try:
                    version_num = int(locked_version.replace('v', ''))
                    plugin_lines.append(f"EnvironmentKeyValue{env_idx}=DEADLINE_LOCKED_VERSION={version_num}")
                    # Keep env_idx correct for anything appended after this. Deadline reads
                    # EnvironmentKeyValue0..N and STOPS at the first missing index, so a gap or a
                    # duplicate index silently drops variables.
                    env_idx += 1
                    print(f"[DEADLINE][VERSION] Setting locked version environment variable: DEADLINE_LOCKED_VERSION={version_num} (from {locked_version})")
                    if logger:
                        logger.info(f"[DEADLINE][VERSION] Job {job_data.get('name', 'unknown')}: locked_version={locked_version} -> DEADLINE_LOCKED_VERSION={version_num}")
                except Exception as e:
                    print(f"[DEADLINE][VERSION] ERROR: Failed to parse locked_version '{locked_version}': {e}")
                    if logger:
                        logger.error(f"[DEADLINE][VERSION] Failed to parse locked_version: {locked_version} | error={e}")

            # DIVERGES FROM MONOLITH (2026-09-03): optional pass-throughs so a targeted or
            # diagnostic submission can add job-info lines and environment variables WITHOUT a
            # second submission path. Absent from job_data -> nothing is written and the job is
            # exactly what it was before. Used to pin a RenderMan job to the workers that
            # actually have RenderMan for Houdini registered (see CLAUDE.md "RenderMan support")
            # and to switch on the opt-in husk log (BATCHRENDER_HUSK_LOG).
            for _extra_line in (job_data.get("extra_job_info") or []):
                _extra_line = str(_extra_line).strip()
                if _extra_line:
                    job_lines.append(_extra_line)
                    print(f"[DEADLINE][EXTRA] job info: {_extra_line}")
            # MEASURED 2026-09-03: `EnvironmentKeyValue<N>` is a **JOB INFO** property. The
            # existing copies of it above are appended to `plugin_lines`, so Deadline stores
            # them as plugin-info entries and NEVER turns them into environment variables --
            # proved by adding BATCHRENDER_HUSK_LOG there and watching the driver read an
            # empty string on every task, while the key sat in the job's PluginInfoDictionary.
            # (The two existing ones do no harm because the same values also reach the driver
            # as CLI arguments, and OCIO is set by the wrapper, which is authoritative.)
            # So extra_env goes into job_lines, with its own index space.
            _extra_env = job_data.get("extra_env") or {}
            if isinstance(_extra_env, dict):
                _job_env_idx = 0
                for _ek, _ev in _extra_env.items():
                    job_lines.append(f"EnvironmentKeyValue{_job_env_idx}={_ek}={_ev}")
                    print(f"[DEADLINE][EXTRA] job env: {_ek}={_ev}")
                    _job_env_idx += 1

            # Log the complete job info before writing
            print(f"[DEADLINE][DEBUG] Writing job info file: {job_info_path}")
            print(f"[DEADLINE][DEBUG] Complete Job Info Lines:")
            for i, line in enumerate(job_lines):
                print(f"[DEADLINE][DEBUG]   {i+1}. {line}")

            with open(job_info_path, "w", encoding="utf-8") as f:
                f.write("\n".join(job_lines))
            with open(plugin_info_path, "w", encoding="utf-8") as f:
                f.write("\n".join(plugin_lines))

            # Debug: Verify environment variables are in plugin info
            if locked_version:
                try:
                    version_num = int(locked_version.replace('v', ''))
                    with open(plugin_info_path, "r", encoding="utf-8") as f:
                        plugin_content = f.read()
                        if f"DEADLINE_LOCKED_VERSION={version_num}" in plugin_content:
                            print(f"[DEADLINE] ✓ Verified DEADLINE_LOCKED_VERSION={version_num} in plugin info file")
                        else:
                            print(f"[DEADLINE] ✗ WARNING: DEADLINE_LOCKED_VERSION not found in plugin info file!")
                            print(f"[DEADLINE] Plugin info content preview: {plugin_content[:500]}")
                except:
                    pass

            # --- 6) Submit (wrapper/driver live on shared storage so no aux-files needed) ---
            submit_args = [self.deadlinecommand, job_info_path, plugin_info_path]
            print(f"[DEADLINE][SUBMIT] ========================================")
            print(f"[DEADLINE][SUBMIT] Submitting job: {job_name}")
            print(f"[DEADLINE][SUBMIT] Frames field (for Deadline): {frames_str}")
            print(f"[DEADLINE][SUBMIT] Mode: {f_mode}")
            if f_mode == "FML":
                print(f"[DEADLINE][SUBMIT] FML comma-separated frames: {frames_str}")
                print(f"[DEADLINE][SUBMIT] Deadline will create 3 tasks (one per frame)")
                print(f"[DEADLINE][SUBMIT] Driver will receive frame list as 13th argument")
            print(f"[DEADLINE][SUBMIT] Command args count: {len(cmd_args)}")
            print(f"[DEADLINE][SUBMIT] Full command preview (first 5 args): {cmd_args[:5]}")
            if f_mode == "FML" and len(cmd_args) > 12:
                print(f"[DEADLINE][SUBMIT] FML frame list (13th arg): {cmd_args[12]}")
            print(f"[DEADLINE][SUBMIT] ========================================")
            proc = subprocess.Popen(
                submit_args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=_WINDOWS_NO_WINDOW,
                startupinfo=_hidden_startupinfo()
            )
            stdout, stderr = proc.communicate()
            # Log submission output for debugging
            print(f"[DEADLINE][SUBMIT] Deadline command return code: {proc.returncode}")
            if stdout:
                print(f"[DEADLINE][SUBMIT] Deadline stdout (first 500 chars): {stdout[:500]}")
            if stderr:
                print(f"[DEADLINE][SUBMIT] Deadline stderr (first 500 chars): {stderr[:500]}")

            if proc.returncode != 0:
                error_msg = f"Submission failed (return code {proc.returncode})"
                if stderr:
                    error_msg += f"\nStderr: {stderr}"
                if stdout:
                    error_msg += f"\nStdout: {stdout}"
                print(f"[DEADLINE][SUBMIT] ✗ ERROR: {error_msg}")
                raise Exception(error_msg)

            m = re.search(r"JobID=([0-9a-fA-F]+)", stdout)
            if m:
                job_id = m.group(1)
                print(f"[DEADLINE][SUBMIT] ✓ Successfully submitted job, ID: {job_id}")
                return job_id

            # If no JobID found, log the full output for debugging
            print(f"[DEADLINE][SUBMIT] ✗ ERROR: No Job ID found in Deadline output")
            print(f"[DEADLINE][SUBMIT] Full stdout: {stdout}")
            print(f"[DEADLINE][SUBMIT] Full stderr: {stderr}")
            raise Exception(f"No Job ID returned from Deadline. Stdout: {stdout[:500]}, Stderr: {stderr[:500]}")
        except Exception as e:
            raise Exception(f"Failed to submit job: {str(e)}")

    def get_job_status(self, job_id):
        # Prefer deadlinecommand
        if getattr(self, "deadlinecommand", None):
            try:
                out = subprocess.check_output(
                    [self.deadlinecommand, "-GetJob", job_id],
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                low = out.lower()
                # Very lightweight parsing
                status = "Unknown"
                if "completed" in low: status = "Completed"
                elif "rendering" in low: status = "Rendering"
                elif "queued" in low: status = "Queued"
                elif "failed" in low: status = "Failed"
                # Progress sometimes included as "Progress=xx"
                pm = re.search(r"progress\s*=\s*([0-9.]+)", out, re.IGNORECASE)
                progress = float(pm.group(1)) if pm else 0.0
                return {'id': job_id, 'status': status, 'progress': progress, 'frames_done': 0, 'frames_total': 0}
            except Exception as e:
                return {'id': job_id, 'status': 'Error', 'error': str(e)}

        # Fallback: DeadlineConnect
        try:
            job = self.connection.Jobs.GetJob(job_id)
            return {
                'id': job_id,
                'status': job.get('Stat', 'Unknown'),
                'progress': float(job.get('Progress', 0)),
                'frames_done': int(job.get('FramesRendered', 0)),
                'frames_total': int(job.get('FramesTotal', 0)),
            }
        except Exception as e:
            return {'id': job_id, 'status': 'Error', 'error': str(e)}

    def get_job_tasks(self, job_id):
        """Get all tasks for a job."""
        if not self.connection:
            self._connect()

        try:
            tasks = self.connection.Jobs.GetJobTasks(job_id)
            return tasks
        except Exception as e:
            return []
