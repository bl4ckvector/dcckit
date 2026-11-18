@echo off
REM ===========================================================================
REM run_dev.bat -- launch Headless Launcher from SOURCE (dev mode, no build).
REM
REM Runs "python app.py" so you can eyeball the branded splash + GUI before
REM installing MSVC / running build.bat. res_rc is optional in dev: icons and
REM the splash logo load from icons\ on disk instead of :/icons.
REM
REM ASCII-only output (Windows cp1252 console). Keeps the window open on exit
REM so any Python traceback stays visible.
REM ===========================================================================
setlocal
pushd "%~dp0"

echo [INFO] Headless Launcher - DEV run (python app.py)
echo [INFO] Folder: %CD%
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] python was not found on PATH.
    echo         Install Python 3.11 with PySide6, or activate the venv that
    echo         has PySide6, then re-run this script.
    goto :end
)

python app.py
if errorlevel 1 (
    echo.
    echo [FAIL] app.py exited with a non-zero code - see the traceback above.
) else (
    echo.
    echo [OK] app.py exited cleanly.
)

:end
popd
endlocal
echo.
echo Press any key to close...
pause >nul
