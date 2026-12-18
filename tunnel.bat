@echo off
setlocal
cd /d "%~dp0"
if not "%~1"=="" exit /b 1
:: Explicit connector replacement only. Migration uses release.ps1 -Mode Migrate.
powershell.exe -NoProfile -NonInteractive -File .\release.ps1 -Mode Tunnel
exit /b %errorlevel%
