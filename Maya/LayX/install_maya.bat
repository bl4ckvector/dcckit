@echo off
echo.
echo ========================================
echo    LayX Maya Installation Script
echo ========================================
echo.
echo This script will install the LayX shelf and package to Maya.
echo.
echo Press any key to continue...
pause >nul

echo.
echo Installing LayX files to Maya...
python "%~dp0scripts\install_maya.py"

echo.
echo ========================================
echo IMPORTANT: You need to source the shelf in Maya!
echo ========================================
echo.
echo To create the LayX shelf in Maya:
echo 1. Open Maya
echo 2. Go to Window ^> General Editors ^> Script Editor
echo 3. In the MEL tab, run:
echo.
echo ========================================
echo source "%~dp0config\shelves\shelf_LayX.mel";
echo ========================================
echo.
echo Next steps:
echo 1. Restart Maya to apply userSetup.py changes
echo 2. Source the shelf MEL to create the LayX shelf tab
echo.
echo Press any key to exit...
pause >nul
