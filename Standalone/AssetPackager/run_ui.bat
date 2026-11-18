@echo off
REM ZebuFX Asset Delivery Packager - UI launcher.
REM Uses the embedded Metal Python (ships with USD + PySide6).
REM Override the interpreter with %ZEBU_USD_PY% (e.g. point at hython).
setlocal
set PYDIR=Q:\METAL\softwares\ProgramFiles\python

REM Prefer pythonw.exe so no console window lingers behind the GUI.
set PYEXE=%ZEBU_USD_PY%
if not "%PYEXE%"=="" goto :launch
if exist "%PYDIR%\pythonw.exe" set PYEXE=%PYDIR%\pythonw.exe
if "%PYEXE%"=="" set PYEXE=%PYDIR%\python.exe

:launch
start "AssetPackager" "%PYEXE%" "%~dp0launch_ui.py" %*
endlocal
