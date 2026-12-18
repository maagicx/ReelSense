@echo off
setlocal
cd /d "%~dp0"
set "TARGET=reelsense-server"
set "STAGE="
if /i "%~1"=="auth" (
    set "TARGET=reelsense-server-auth"
    set "STAGE=-Auth"
) else if not "%~1"=="" exit /b 1
powershell.exe -NoProfile -NonInteractive -File .\release.ps1 -Mode Run %STAGE%
if errorlevel 1 exit /b 1
docker logs -f %TARGET%
