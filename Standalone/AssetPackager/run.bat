@echo off
REM ZebuFX Asset Delivery Packager launcher.
REM Uses the embedded Metal Python (ships with USD). Override with %ZEBU_USD_PY%.
setlocal
set PYEXE=%ZEBU_USD_PY%
if "%PYEXE%"=="" set PYEXE=Q:\METAL\softwares\ProgramFiles\python\python.exe
"%PYEXE%" "%~dp0run.py" %*
endlocal & exit /b %ERRORLEVEL%
