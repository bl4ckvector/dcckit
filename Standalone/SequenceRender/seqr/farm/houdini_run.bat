@echo off
REM houdini_run.bat <tool> <build> <args...>
REM
REM Runs hython or husk from the Houdini 20.5 install on THIS worker. Farm workers are
REM artist workstations with mixed builds, so the submitter's absolute path cannot be
REM trusted. Same pick rule as the lighting wrapper (wrapper_latest.bat):
REM   1. the exact build the job asked for (e.g. 20.5.522)
REM   2. otherwise the HIGHEST installed 20.5.x  (for /d has no break - compare, never "last")
REM Karma ships inside every 20.5 build, so any 20.5.x renders a SEQR job.
REM
REM ASCII only: Deadline logs are read through cp1252.
setlocal enabledelayedexpansion

set "TOOL=%~1"
set "WANT=%~2"
set "HOU_VER=20.5"
set "SIDEFX=C:\Program Files\Side Effects Software"
echo [SEQR] worker %COMPUTERNAME% tool %TOOL% wants Houdini %WANT%

set "ARGS="
:collect
if "%~3"=="" goto pick
set ARGS=!ARGS! %3
shift /3
goto collect

:pick
set "EXE="
if exist "%SIDEFX%\Houdini %WANT%\bin\%TOOL%.exe" (
    set "EXE=%SIDEFX%\Houdini %WANT%\bin\%TOOL%.exe"
    set "RULE=exact build %WANT%"
)
if not defined EXE (
    set "BEST="
    for /d %%D in ("%SIDEFX%\Houdini %HOU_VER%.*") do (
        if exist "%%D\bin\%TOOL%.exe" (
            set "CAND=%%~xD"
            set "CAND=!CAND:.=!"
            if not defined BEST (
                set "BEST=!CAND!"
                set "EXE=%%D\bin\%TOOL%.exe"
            ) else (
                if !CAND! GTR !BEST! (
                    set "BEST=!CAND!"
                    set "EXE=%%D\bin\%TOOL%.exe"
                )
            )
        )
    )
    if defined EXE set "RULE=highest %HOU_VER% build !BEST! (job wanted %WANT%)"
)
if not defined EXE (
    echo [SEQR] ERROR: no Houdini %HOU_VER% %TOOL%.exe on %COMPUTERNAME%. Route the job to a worker with Houdini %HOU_VER%.
    exit /b 1
)
echo [SEQR] using !EXE!  [!RULE!]

REM OCIO only when readable here, else Houdini's bundled config (an unreadable OCIO breaks colour init).
if defined SEQR_OCIO (
    if exist "!SEQR_OCIO!" (
        set "OCIO=!SEQR_OCIO!"
        echo [SEQR] OCIO !SEQR_OCIO!
    ) else (
        set "OCIO="
        echo [SEQR] OCIO !SEQR_OCIO! not readable here - using Houdini bundled OCIO
    )
)

"!EXE!" !ARGS!
set "CODE=!errorlevel!"
if not "!CODE!"=="0" echo [SEQR] %TOOL% exited with code !CODE!
exit /b !CODE!
