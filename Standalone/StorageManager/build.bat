@echo off
cd /d "%~dp0"
echo Building StorageManager...
echo.

python -c "import PyInstaller" >nul 2>&1
if errorlevel 1 (
    echo PyInstaller not found. Installing...
    pip install pyinstaller
)

if exist build rmdir /s /q build
if exist dist  rmdir /s /q dist

echo Compiling Qt resources...
pyside6-rcc resources.qrc -o resources.py

pyinstaller StorageManager.spec

echo.
if exist dist\StorageManager\StorageManager.exe (
    echo Build complete!
    echo Executable: dist\StorageManager\StorageManager.exe
    echo Dependencies: dist\StorageManager\_internal\
) else (
    echo ERROR: Build failed. Check output above.
)
echo.
pause
