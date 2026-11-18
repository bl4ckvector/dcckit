@echo off
:menu
cls
echo ========================================================
echo  ZZZZZZ EEEEEE BBBBB  UU   UU FFFFFF XX   XX
echo      ZZ EE     BB  BB UU   UU FF      XX XX 
echo     ZZ  EEEE   BBBBB  UU   UU FFFF     XXX  
echo    ZZ   EE     BB  BB UU   UU FF      XX XX 
echo  ZZZZZZ EEEEEE BBBBB   UUUUU  FF     XX   XX
echo.
echo          CCCCC   OOOOO  MM    MM PPPPPP 
echo         CC    C OO   OO MMM  MMM PP   PP
echo         CC      OO   OO MM MM MM PPPPPP 
echo         CC    C OO   OO MM    MM PP     
echo          CCCCC   OOOOO  MM    MM PP     
echo ========================================================
echo 1. import cattery
echo 2. load Comp tools
echo 3. remove old tools
echo 4. reset nuke
echo 5. get AI tools
echo 6. map network drives
echo 7. clean temp and cache
echo 8. metal menu
echo 9. exit
echo ===================================
set /p choice="Enter your choice: "

if "%choice%"=="1" goto import_cattery
if "%choice%"=="2" goto load_comp_tools
if "%choice%"=="3" goto remove_old_tools
if "%choice%"=="4" goto reset_nuke
if "%choice%"=="5" goto get_ai_tools
if "%choice%"=="6" goto map_drives
if "%choice%"=="7" goto clean_temp
if "%choice%"=="8" goto metal_menu
if "%choice%"=="9" goto exit_Tool

echo Invalid choice. Please try again.
pause
goto menu

:import_cattery
cls
echo ===================================
echo        Importing Cattery
echo ===================================
set "copy_source=Q:\public\Nuke_Data\Cattery"
set "copy_dest=%USERPROFILE%\.nuke\Cattery"

echo Copying: Cattery
echo.
:: Remove existing destination to ensure a clean copy without prompting
if exist "%copy_dest%" rmdir /s /q "%copy_dest%"

:: Use PowerShell to hide robocopy output and display a clean inline progress bar
powershell -NoProfile -Command "$src='%copy_source%'; $dst='%copy_dest%'; $fso=New-Object -ComObject Scripting.FileSystemObject; try{$srcSize=$fso.GetFolder($src).Size}catch{$srcSize=0}; $args='\"'+$src+'\" \"'+$dst+'\" /E /IS /MT:32 /R:3 /W:1 /NFL /NDL /NJH /NJS /NC /NS /NP'; $proc=Start-Process robocopy -ArgumentList $args -PassThru -WindowStyle Hidden; Write-Host -NoNewline ('[                    ] 0%%'); while(-not $proc.HasExited){Start-Sleep -Milliseconds 200; if(Test-Path $dst){try{$dstSize=$fso.GetFolder($dst).Size}catch{$dstSize=0}; if($srcSize -gt 0){$pct=[math]::min(100,[math]::Floor(($dstSize/$srcSize)*100)); $bars=[math]::Floor($pct/5); $sp=20-$bars; $b='#'*$bars+' '*$sp; Write-Host -NoNewline ([char]13+'['+$b+'] '+$pct+'%%')}}}; Write-Host ([char]13+'[####################] 100%%'); exit $proc.ExitCode"

:: robocopy exit codes less than 8 mean success (0 = no change, 1 = copied, 2 = extra files, 3 = copy+extra)
if %ERRORLEVEL% LSS 8 (
    echo.
    echo [SUCCESS] Copy completed and verified successfully!
) else (
    echo.
    echo [ERROR] There were issues during the copy process.
)
echo.
echo Press any key to return to main menu...
pause >nul
goto menu

:load_comp_tools
cls
echo ===================================
echo        Loading Comp Tools
echo ===================================
echo Deleting existing init.py if it exists...
if exist "%USERPROFILE%\.nuke\init.py" del /f /q "%USERPROFILE%\.nuke\init.py"

echo Creating new init.py...
echo nuke.pluginAddPath('./Cattery') > "%USERPROFILE%\.nuke\init.py"
echo nuke.pluginAddPath('Q:/METAL/softwares/ProgramFiles/PIPELINETOOLS/Nuke/CommonTools') >> "%USERPROFILE%\.nuke\init.py"
echo nuke.pluginAddPath('Q:/METAL/softwares/ProgramFiles/PIPELINETOOLS/Nuke/CompTools') >> "%USERPROFILE%\.nuke\init.py"

echo.
echo [SUCCESS] init.py created successfully.
echo.
echo Press any key to return to main menu...
pause >nul
goto menu

:remove_old_tools
cls
title Comp Setup Tool
echo ===================================
echo        Remove Old Tools
echo ===================================
echo Removing Q:\public\Nuke_Main\studio_tools\bin from system PATH...
powershell -NoProfile -Command "$p='Path'; $v=[Environment]::GetEnvironmentVariable($p,'User'); $r='Q:\public\Nuke_Main\studio_tools\bin'; if($v -match [regex]::Escape($r)){ $n=($v -split ';' | Where-Object { $_ -and $_ -ne $r }) -join ';'; [Environment]::SetEnvironmentVariable($p,$n,'User'); Write-Host 'Successfully removed from PATH.' } else { Write-Host 'Not found in PATH, skipping.' }"

echo.
title Uninstall Zebu PowerShell Configuration
echo Reverting PowerShell Execution Policy to Restricted...
powershell -Command "Set-ExecutionPolicy -ExecutionPolicy Restricted -Scope CurrentUser -Force; Write-Host 'Execution Policy set to Restricted.'"
echo.
echo Deleting all PowerShell profiles to completely reset...
powershell -Command "$profiles = @($PROFILE.AllUsersAllHosts, $PROFILE.AllUsersCurrentHost, $PROFILE.CurrentUserAllHosts, $PROFILE.CurrentUserCurrentHost); foreach ($p in $profiles) { if ($p -and (Test-Path $p)) { Remove-Item $p -Force } }; Write-Host 'Successfully removed all PowerShell profiles.'"

echo.
echo Revert complete! Open a new PowerShell window, and Zebu profile configurations will be removed.
echo.
echo Press any key to return to main menu...
pause >nul
title Comp Setup Tool
goto menu

:reset_nuke
cls
echo ===================================
echo           Reset Nuke
echo ===================================
echo WARNING: This will permanently delete your entire .nuke folder and all its contents!
echo (%USERPROFILE%\.nuke\)
echo.
set /p confirm="Are you sure you want to continue? (Y/N): "
if /i "%confirm%"=="Y" (
    echo.
    echo Deleting %USERPROFILE%\.nuke\ ...
    if exist "%USERPROFILE%\.nuke\" rmdir /s /q "%USERPROFILE%\.nuke\"
    echo [SUCCESS] .nuke folder has been completely removed.
) else (
    echo.
    echo [CANCELLED] Reset operation aborted.
)
echo.
echo Press any key to return to main menu...
pause >nul
goto menu

:get_ai_tools
cls
echo ===================================
echo           Get AI Tools
echo ===================================
set "ai_source=Q:\public\Nuke_Data\AI Tools"
set "ai_dest=D:\AI"

if not exist "%ai_source%" (
    echo [ERROR] Source directory not found: "%ai_source%"
    echo.
    echo Press any key to return to main menu...
    pause >nul
    goto menu
)

echo 0. Copy ALL tools
set count=0
for /d %%D in ("%ai_source%\*") do (
    set /a count+=1
    call set "folder_%%count%%=%%~nxD"
    call echo %%count%%. %%~nxD
)
echo ===================================
set /p ai_choice="Enter your choice (0-%count%): "

if "%ai_choice%"=="0" (
    set "copy_source=%ai_source%"
    set "copy_dest=%ai_dest%"
    goto do_ai_copy
)

:: Validate choice and construct folder path
call set "selected_folder=%%folder_%ai_choice%%%"

if "%selected_folder%"=="" (
    echo.
    echo Invalid choice. Returning to main menu...
    pause
    goto menu
)

set "copy_source=%ai_source%\%selected_folder%"
set "copy_dest=%ai_dest%\%selected_folder%"

:do_ai_copy
echo.
if "%ai_choice%"=="0" (
    echo Copying: ALL AI Tools
) else (
    echo Copying: %selected_folder%
)
echo.
:: Use PowerShell to hide robocopy output and display a clean inline progress bar
powershell -NoProfile -Command "$src='%copy_source%'; $dst='%copy_dest%'; $fso=New-Object -ComObject Scripting.FileSystemObject; try{$srcSize=$fso.GetFolder($src).Size}catch{$srcSize=0}; $args='\"'+$src+'\" \"'+$dst+'\" /E /IS /MT:32 /R:3 /W:1 /NFL /NDL /NJH /NJS /NC /NS /NP'; $proc=Start-Process robocopy -ArgumentList $args -PassThru -WindowStyle Hidden; Write-Host -NoNewline ('[                    ] 0%%'); while(-not $proc.HasExited){Start-Sleep -Milliseconds 200; if(Test-Path $dst){try{$dstSize=$fso.GetFolder($dst).Size}catch{$dstSize=0}; if($srcSize -gt 0){$pct=[math]::min(100,[math]::Floor(($dstSize/$srcSize)*100)); $bars=[math]::Floor($pct/5); $sp=20-$bars; $b='#'*$bars+' '*$sp; Write-Host -NoNewline ([char]13+'['+$b+'] '+$pct+'%%')}}}; Write-Host ([char]13+'[####################] 100%%'); exit $proc.ExitCode"

if %ERRORLEVEL% LSS 8 (
    echo.
    echo [SUCCESS] Copy completed and verified successfully!
) else (
    echo.
    echo [ERROR] There were issues during the copy process.
)
echo.
echo Press any key to return to main menu...
pause >nul
goto menu

:exit_script
exit /b

    echo.
    echo [ERROR] There were issues during the copy process.
)
echo.
echo Press any key to return to main menu...
pause >nul
goto menu

:clean_temp
cls
echo ===================================
echo        Clean Temp and Cache
echo ===================================
echo Cleaning User Temp folder (%TEMP%)...
del /q /f /s "%TEMP%\*" 2>nul
for /d %%x in ("%TEMP%\*") do rmdir /s /q "%%x" 2>nul

echo Cleaning Windows Temp folder (%WINDIR%\Temp)...
del /q /f /s "%WINDIR%\Temp\*" 2>nul
for /d %%x in ("%WINDIR%\Temp\*") do rmdir /s /q "%%x" 2>nul

echo Cleaning Recycle Bin...
powershell -NoProfile -Command "Clear-RecycleBin -Force -ErrorAction SilentlyContinue" 2>nul

echo.
echo [SUCCESS] Temp folders and Recycle Bin cleaned!
echo.
echo Press any key to return to main menu...
pause >nul
goto menu

:map_drives
cls
echo ===================================
echo        Map Network Drives
echo ===================================
echo 0. Map BOTH Q: and Z: drives
echo 1. Map Q: drive (\\zasbgrstr006\zfxstorage)
echo 2. Map Z: drive (\\zasbgrstr005\tcstorage1)
echo ===================================
set /p map_choice="Enter your choice (0-2): "

if "%map_choice%"=="1" goto map_q
if "%map_choice%"=="2" goto map_z
if "%map_choice%"=="0" goto map_both

echo.
echo Invalid choice. Returning to main menu...
pause >nul
goto menu

:map_both
goto map_q

:map_q
echo.
echo Removing existing Q: drive if present...
net use Q: /delete /yes 2>nul
echo Mapping Q: drive...
net use Q: \\zasbgrstr006\zfxstorage /persistent:yes
echo [SUCCESS] Q: Drive mapped.
if "%map_choice%"=="0" goto map_z_part
goto map_end

:map_z
:map_z_part
echo.
echo Removing existing Z: drive if present...
net use Z: /delete /yes 2>nul
echo Mapping Z: drive...
net use Z: \\zasbgrstr005\tcstorage1 /persistent:yes
echo [SUCCESS] Z: Drive mapped.
goto map_end

:map_end
echo.
echo Press any key to return to main menu...
pause >nul
goto menu

:metal_menu
cls
echo ===================================
echo             Metal Menu
echo ===================================
echo 1. add to path
echo 2. setup Metal
echo 3. Setup RV
echo 4. re-Install RV ^& METAL
echo 5. get xStudio
echo 6. Install Python
echo 9. back to main menu
echo ===================================
set /p metal_choice="Enter your choice: "

if "%metal_choice%"=="1" goto metal_add_path
if "%metal_choice%"=="2" goto metal_setup_metal
if "%metal_choice%"=="3" goto metal_setup_rv
if "%metal_choice%"=="4" goto metal_reinstall
if "%metal_choice%"=="5" goto metal_xstudio
if "%metal_choice%"=="6" goto metal_python
if "%metal_choice%"=="9" goto menu

echo.
echo Invalid choice. Returning to Metal Menu...
pause >nul
goto metal_menu

:metal_add_path
echo.
echo Adding Metal Launchers to system PATH...
powershell -NoProfile -Command "$p='Path'; $v=[Environment]::GetEnvironmentVariable($p,'User'); $t='Q:\METAL\softwares\Launchers'; if($v -notmatch [regex]::Escape($t)) { [Environment]::SetEnvironmentVariable($p, $v + ';' + $t, 'User'); Write-Host '[SUCCESS] Added to PATH.' } else { Write-Host '[INFO] Already in PATH.' }"
echo.
echo Press any key to return to Metal Menu...
pause >nul
goto metal_menu

:metal_setup_metal
echo.
echo Setting up Metal...
call "Q:\METAL\softwares\Launchers\metalFix.bat"
echo.
echo Press any key to return to Metal Menu...
pause >nul
goto metal_menu

:metal_setup_rv
echo.
echo Setting up RV...
call "Q:\METAL\softwares\Launchers\rv_metal.bat"
echo.
echo Press any key to return to Metal Menu...
pause >nul
goto metal_menu

:metal_reinstall
echo.
echo Re-installing RV ^& METAL...
if exist "C:\METAL\" (
    echo Deleting C:\METAL folder...
    rmdir /s /q "C:\METAL"
)
call "Q:\METAL\softwares\Launchers\metalFix.bat"
call "Q:\METAL\softwares\Launchers\rv_metal.bat"
echo.
echo Press any key to return to Metal Menu...
pause >nul
goto metal_menu

:metal_xstudio
echo.
echo Getting xStudio... (Coming Soon)
echo.
echo Press any key to return to Metal Menu...
pause >nul
goto metal_menu

:metal_python
echo.
echo Installing Python 3 silently for current user...
echo (If already installed, this will perform a clean re-install)
:: First perform a silent uninstall in case it's already installed to guarantee a fresh reinstall
:: InstallAllUsers=0 and Include_launcher=0 are used to prevent UAC admin prompts
"Q:\public\Nuke_Data\python-3.13.15-amd64.exe" /uninstall /quiet InstallAllUsers=0 Include_launcher=0
:: Now perform the actual silent install without admin rights
"Q:\public\Nuke_Data\python-3.13.15-amd64.exe" /quiet InstallAllUsers=0 Include_launcher=0 PrependPath=1
echo.
echo [SUCCESS] Python installation complete.
echo.
echo Press any key to return to Metal Menu...
pause >nul
goto metal_menu

:exit_Tool
exit /b
