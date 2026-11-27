@echo off
REM =====================================================================
REM ZebuFX Texture Converter - studio launcher.
REM
REM Copy (or deploy) this single file to:
REM     Q:\METAL\softwares\Launchers\TextureConverter.bat
REM
REM Users then just run `TextureConverter` from a cmd prompt (that folder is
REM on PATH) and the converter UI opens.
REM
REM It delegates to the tool's own run_ui.bat at the deployed location, which
REM pins the embedded Metal python (the only interpreter here that has
REM OpenImageIO installed). Override the tool root with
REM %TEXTURECONVERTER_PATH% for dev checkouts, e.g.
REM     set TEXTURECONVERTER_PATH=D:\ZBU_DEV\PIPELINETOOLS\Standalone\TextureConverter
REM =====================================================================
setlocal
REM TARS: the DCCKIT install (TARS_DCCKIT_ROOT) wins over the old METAL share path.
set TOOL=Q:\METAL\tools\PIPELINETOOLS\Standalone\TextureConverter
if not "%TARS_DCCKIT_ROOT%"=="" set TOOL=%TARS_DCCKIT_ROOT%\Standalone\TextureConverter
if not "%TEXTURECONVERTER_PATH%"=="" set TOOL=%TEXTURECONVERTER_PATH%

if not exist "%TOOL%\run_ui.bat" (
    echo [TextureConverter] ERROR: tool not found at "%TOOL%".
    echo   Set TEXTURECONVERTER_PATH to the TextureConverter folder, or deploy the tool.
    exit /b 1
)

call "%TOOL%\run_ui.bat" %*
endlocal
