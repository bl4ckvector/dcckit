@echo off
REM Nuitka bundles the MSVC runtime sitting next to shiboken6, so the PySide6
REM version installed here decides whether the exe can convert at all.
REM check_build_env.py refuses the build if that DLL is too old for OpenImageIO.
python check_build_env.py
if errorlevel 1 (
    echo.
    echo Build aborted.
    exit /b 1
)

echo Compiling Texture Converter...
python -m nuitka --follow-imports --enable-plugin=pyside6 --onefile --output-dir=./output/ --windows-icon-from-ico=res/logo.ico ./app.py
echo.
echo Compilation complete!
echo.
