@echo off
setlocal
cd /d "%~dp0"
if not "%~1"=="" exit /b 1
:: Read the whole block before git replaces any scripts.
(
    git symbolic-ref --quiet --short HEAD >nul
    if errorlevel 1 exit /b 1
    for /f "delims=" %%b in ('git branch --show-current') do git pull --ff-only origin "refs/heads/%%b"
    if errorlevel 1 exit /b 1
    powershell.exe -NoProfile -NonInteractive -File release.ps1 -Mode Deploy
    if errorlevel 1 exit /b 1
    docker logs -f reelsense-server
)
