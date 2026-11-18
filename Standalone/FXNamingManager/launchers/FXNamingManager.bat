@echo off
REM FX Naming Manager - supervisor launcher.
REM
REM Resolves the tool from the studio share first, then a local dev checkout,
REM so the same shortcut works on an artist machine and a dev box.

setlocal

set "TOOL_DIR="
if exist "Q:\METAL\tools\PIPELINETOOLS\Standalone\FXNamingManager\app.py" (
    set "TOOL_DIR=Q:\METAL\tools\PIPELINETOOLS\Standalone\FXNamingManager"
) else if exist "D:\ZBU_DEV\PIPELINETOOLS\Standalone\FXNamingManager\app.py" (
    set "TOOL_DIR=D:\ZBU_DEV\PIPELINETOOLS\Standalone\FXNamingManager"
) else (
    echo ERROR: Could not find FXNamingManager.
    echo Checked Q:\METAL\tools\PIPELINETOOLS and D:\ZBU_DEV\PIPELINETOOLS
    pause
    exit /b 1
)

REM Prefer the embedded Metal python (ships PySide6); fall back to system python.
set "PY=Q:\METAL\softwares\ProgramFiles\python\python.exe"
if not exist "%PY%" set "PY=python"

cd /d "%TOOL_DIR%"
"%PY%" app.py %*
if errorlevel 1 pause

endlocal
