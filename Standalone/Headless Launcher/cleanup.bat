@echo off
REM ===========================================================================
REM cleanup.bat -- remove regenerable cruft from the Headless Launcher folder.
REM
REM Deletes ONLY safe, auto-regenerated items (zero build / runtime impact):
REM   - every __pycache__\ bytecode cache (recursive)
REM   - scratch\                  (offscreen UI-preview PNG output)
REM   - *.log                     (runtime analysis / crash / debug logs)
REM   - nuitka-crash-report.xml   (stale Nuitka build artifact)
REM
REM Does NOT touch: dist\, icons\, ui designs\, color palette\, .gitignore, or
REM any source / build / config file -- those are judgment calls, delete by hand.
REM ASCII-only output (Windows cp1252 console).
REM ===========================================================================
setlocal
pushd "%~dp0"

echo [INFO] Cleaning regenerable cruft in: %CD%
echo.

REM --- __pycache__ folders (recursive) ---------------------------------------
for /d /r %%d in (__pycache__) do (
    if exist "%%d" (
        rd /s /q "%%d"
        echo [OK] removed %%d
    )
)

REM --- scratch\ (UI-preview output) ------------------------------------------
if exist "scratch" (
    rd /s /q "scratch"
    echo [OK] removed scratch\
) else (
    echo [INFO] scratch\ already absent
)

REM --- runtime logs ----------------------------------------------------------
if exist *.log (
    del /q /f *.log
    echo [OK] removed *.log
) else (
    echo [INFO] no *.log to remove
)

REM --- stale Nuitka crash report ---------------------------------------------
if exist "nuitka-crash-report.xml" (
    del /q /f "nuitka-crash-report.xml"
    echo [OK] removed nuitka-crash-report.xml
) else (
    echo [INFO] nuitka-crash-report.xml already absent
)

echo.
echo [OK] Cleanup complete. Build/runtime files left untouched.
popd
endlocal
echo.
echo Press any key to close...
pause >nul
