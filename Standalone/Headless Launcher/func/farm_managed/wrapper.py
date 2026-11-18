"""Worker-side .bat wrapper for managed husk-backend jobs.

Same worker rules as the legacy `wrapper_latest.bat` (func/deadline/submitter.py
submit_job, step 3), which is NOT edited or reused as a file:
  * OCIO: the configured config if readable on THIS worker, else the shared
    pipeline fallback, else cleared so Houdini uses its bundled config.
  * Houdini build: the scene's EXACT build if installed, else the HIGHEST build
    of its major.minor, else exit 1 (a mixed farm routes the task elsewhere).
    RenderMan for Houdini registers per build, so this matters for husk too.

What differs: the executable is a parameter (hython for export/denoise, the
build's bundled Python for the license-free husk task), HFS is exported for the
child, and the file names start with `managed_` so they can never overwrite
the legacy wrapper/driver that legacy jobs in flight are reading.

The OCIO paths and the version-pick loop are COPIED FROM submitter.py
(lines ~205-344 at 2026-10-07). Keep them in step with the legacy wrapper.
"""

import os

from func.houdini_versions import major_minor_for_hip, read_hip_version

# COPIED FROM func/deadline/submitter.py (ocio_base_path / fallback).
OCIO_BASE_PATH = r"C:\Program Files\Pixar\RenderManProServer-26.3\lib\ocio\ACES-1.3"
OCIO_FALLBACK = r"Q:\Pipeline\OCIO\aces_1_2_vanilla\config.ocio"
_OCIO_ALT_NAMES = ("config_aces.ocio", "aces_1.3.ocio", "ACES-1.3.ocio")

# Executables, relative to the Houdini install, tried in order.
EXE_HYTHON = (r"bin\hython.exe",)
EXE_BUNDLED_PYTHON = (r"python311\python.exe", r"python313\python.exe", r"python310\python.exe")

_TEMPLATE = r"""@echo off
setlocal enabledelayedexpansion
echo [MANAGED] __KIND__ wrapper on: %COMPUTERNAME%

REM ---- OCIO: same worker-authoritative rule as the legacy wrapper ----
set "OCIO_CFG=__OCIO_CFG__"
set "OCIO_FALLBACK=__OCIO_FALLBACK__"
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

REM ---- Houdini build: exact scene build, else highest of the major.minor ----
set "SESI=C:\Program Files\Side Effects Software"
set "HOU_VER=__HOU_VER__"
set "HOU_FULL=__HOU_FULL__"
set "TARGET_HFS="
set "PICK_RULE="
if defined HOU_FULL (
    if exist "!SESI!\Houdini !HOU_FULL!\bin\hython.exe" (
        set "TARGET_HFS=!SESI!\Houdini !HOU_FULL!"
        set "PICK_RULE=exact scene build !HOU_FULL!"
    )
)
if not defined TARGET_HFS (
    set "BEST_BUILD="
    for /d %%D in ("!SESI!\Houdini !HOU_VER!.*") do (
        if exist "%%D\bin\hython.exe" (
            set "CAND=%%~xD"
            set "CAND=!CAND:.=!"
            if not defined BEST_BUILD (
                set "BEST_BUILD=!CAND!"
                set "TARGET_HFS=%%D"
            ) else (
                if !CAND! GTR !BEST_BUILD! (
                    set "BEST_BUILD=!CAND!"
                    set "TARGET_HFS=%%D"
                )
            )
        )
    )
    if defined TARGET_HFS set "PICK_RULE=highest !HOU_VER! build !BEST_BUILD! - scene wanted !HOU_FULL!"
)
if not defined TARGET_HFS (
    echo [ERROR] Houdini !HOU_VER! is NOT installed on this worker ^(%COMPUTERNAME%^).
    exit /b 1
)
echo [MANAGED] Houdini: !TARGET_HFS! ^(!PICK_RULE!^)
set "HFS=!TARGET_HFS!"

REM ---- Executable (first that exists) ----
set "TARGET_EXE="
__EXE_CHECKS__
if not defined TARGET_EXE (
    echo [ERROR] No __KIND__ executable under !TARGET_HFS!
    exit /b 1
)
echo [MANAGED] Running: !TARGET_EXE!
"!TARGET_EXE!" %*
set EXIT_CODE=!errorlevel!
if !EXIT_CODE! neq 0 echo [ERROR] __KIND__ returned exit code: !EXIT_CODE!
exit /b !EXIT_CODE!
"""


def resolve_ocio_config(base_path=OCIO_BASE_PATH, fallback=OCIO_FALLBACK):
    """The OCIO config to hand the worker, resolved on the SUBMIT machine the
    same way the legacy submitter does. Returns a path or ""."""
    if os.path.isdir(base_path):
        for name in ("config.ocio",) + _OCIO_ALT_NAMES:
            candidate = os.path.join(base_path, name)
            if os.path.exists(candidate):
                return candidate
    elif os.path.isfile(base_path):
        return base_path
    return fallback if os.path.exists(fallback) else ""


def build_wrapper(kind, exe_candidates, hou_ver, hou_full, ocio_cfg):
    """Return the .bat text. `kind` is a short ASCII label for the log."""
    checks = "\n".join(
        'if not defined TARGET_EXE if exist "!TARGET_HFS!\\%s" set "TARGET_EXE=!TARGET_HFS!\\%s"'
        % (rel, rel) for rel in exe_candidates
    )
    return (_TEMPLATE
            .replace("__KIND__", kind)
            .replace("__OCIO_CFG__", ocio_cfg or "")
            .replace("__OCIO_FALLBACK__", OCIO_FALLBACK)
            .replace("__HOU_VER__", hou_ver)
            .replace("__HOU_FULL__", hou_full)
            .replace("__EXE_CHECKS__", checks))


def scene_versions(hip_file):
    """(major.minor, exact build) for the wrapper, with the legacy 20.5 fallback."""
    hou_ver = major_minor_for_hip(hip_file) or "20.5"
    parts = read_hip_version(hip_file)
    return hou_ver, ("%d.%d.%d" % parts) if parts else ""
