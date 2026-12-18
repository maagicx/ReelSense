@echo off
:: First-time (or full) build of the reelsense-server image.
:: "build.bat auth" builds the staging tag reelsense-server:auth instead, leaving the live
:: image (and update.bat's :prev rollback) untouched.
setlocal
cd /d "%~dp0"
set IMAGE=reelsense-server
if /i "%~1"=="auth" set IMAGE=reelsense-server:auth
set "GIT_SHA="
for /f %%i in ('git rev-parse --verify HEAD 2^>nul') do set "GIT_SHA=%%i"
docker build --progress=plain --build-arg GIT_SHA -t %IMAGE% .
