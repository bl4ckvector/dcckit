@echo off
REM =====================================================================
REM ZebuFX Asset Delivery Packager - studio launcher.
REM
REM Copy (or deploy) this single file to:
REM     Q:\METAL\softwares\Launchers\AssetPackager.bat
REM
REM Users then just run `AssetPackager` from a cmd prompt (that folder is
REM on PATH) and the packager UI opens.
REM
REM It delegates to the tool's own run_ui.bat at the deployed location.
REM Override the tool root with %ASSETPACKAGER_PATH% for dev checkouts, e.g.
REM     set ASSETPACKAGER_PATH=D:\ZBU_DEV\PIPELINETOOLS\Standalone\AssetPackager
REM =====================================================================
setlocal
set TOOL=Q:\METAL\tools\PIPELINETOOLS\Standalone\AssetPackager
if not "%ASSETPACKAGER_PATH%"=="" set TOOL=%ASSETPACKAGER_PATH%

if not exist "%TOOL%\run_ui.bat" (
    echo [AssetPackager] ERROR: tool not found at "%TOOL%".
    echo   Set ASSETPACKAGER_PATH to the AssetPackager folder, or deploy the tool.
    exit /b 1
)

call "%TOOL%\run_ui.bat" %*
endlocal
