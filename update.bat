@echo off
setlocal
cd /d "%~dp0"
if not "%~1"=="" exit /b 1
if exist update.log for %%f in (update.log) do if %%~zf GTR 10485760 move /y update.log update.log.1.log >nul
echo === %DATE% %TIME% >>update.log
powershell.exe -NoProfile -NonInteractive -File release.ps1 -Mode Update >>update.log 2>&1
exit /b %errorlevel%
