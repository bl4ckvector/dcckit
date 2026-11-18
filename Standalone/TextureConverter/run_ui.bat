@echo off
REM ZebuFX Texture Converter - UI launcher.
REM
REM Uses the embedded Metal Python, which already ships OpenImageIO + PySide6.
REM This matters for offline artist machines: the tool cannot run on a bare
REM system python, and `pip install OpenImageIO` needs internet they do not
REM have. The interpreter on the Q: share is the supported one.
REM
REM Override the interpreter with %ZEBU_USD_PY% (e.g. point at hython).
setlocal
set PYDIR=Q:\METAL\softwares\ProgramFiles\python

REM Prefer pythonw.exe so no console window lingers behind the GUI.
set PYEXE=%ZEBU_USD_PY%
if not "%PYEXE%"=="" goto :launch
if exist "%PYDIR%\pythonw.exe" set PYEXE=%PYDIR%\pythonw.exe
if "%PYEXE%"=="" set PYEXE=%PYDIR%\python.exe

:launch
if not exist "%PYEXE%" (
    echo [TextureConverter] ERROR: no interpreter at "%PYEXE%".
    echo   Check that the Q: share is mapped, or set ZEBU_USD_PY to a python
    echo   that has OpenImageIO and PySide6 installed.
    exit /b 1
)

start "TextureConverter" "%PYEXE%" "%~dp0app.py" %*
endlocal
