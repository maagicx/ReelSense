@echo off
setlocal enabledelayedexpansion
:: ---------------------------------------------------------------------------
:: Weekly yt-dlp refresh for the reelsense-server container.
::
:: Tags the current image :prev, rebuilds ONLY the yt-dlp layer (YTDLP_BUILD arg,
:: see Dockerfile), restarts the container and polls /healthz, then runs smoke.sh in
:: it (yt-dlp must still resolve real videos). If either fails it rolls back to :prev,
:: so a bad nightly can't leave the server down or unable to extract.
::
:: Run by Task Scheduler (weekly) or by hand. Appends to update.log. Never tails
:: logs, so the scheduled task always exits.
:: ---------------------------------------------------------------------------
cd /d %~dp0

set LOG=%~dp0update.log
if exist "%LOG%" for %%f in ("%LOG%") do if %%~zf GTR 10485760 move /y "%LOG%" "%LOG%.1.log" >nul
set HEALTH=http://localhost:8010/healthz
set TOKEN=%DATE:/=-%_%TIME::=-%
set TOKEN=%TOKEN: =%

call :log "=== update start %DATE% %TIME%"

docker image inspect reelsense-server >nul 2>&1
if errorlevel 1 (
    call :log "FATAL: image reelsense-server not found - run build.bat first."
    exit /b 1
)
docker tag reelsense-server reelsense-server:prev
if errorlevel 1 (
    call :log "FATAL: could not tag :prev - aborting before any change."
    exit /b 1
)
call :log "Tagged current image as reelsense-server:prev"

call :log "Building with YTDLP_BUILD=%TOKEN% ..."
docker build --progress=plain --build-arg YTDLP_BUILD=%TOKEN% -t reelsense-server:candidate . >>"%LOG%" 2>&1
if errorlevel 1 (
    call :log "Build FAILED - container untouched, still running the old image."
    exit /b 1
)
call :log "Build OK"
docker image inspect --format "{{.Id}}" reelsense-server:candidate >>"%LOG%" 2>&1
docker run --rm --network none --entrypoint cat reelsense-server:candidate /app/resolved.txt >>"%LOG%" 2>&1
if errorlevel 1 exit /b 1
docker tag reelsense-server:candidate reelsense-server
if errorlevel 1 exit /b 1

call :restart_container
if errorlevel 1 (
    call :log "Could not start the new container - rolling back."
    goto :rollback
)

call :log "Polling %HEALTH% ..."
set HEALTHY=0
for /L %%i in (1,1,12) do (
    if !HEALTHY!==0 (
        curl -sf -m 5 %HEALTH% >nul 2>&1
        if !errorlevel!==0 (
            set HEALTHY=1
            call :log "Healthy after %%i attempt(s)"
        ) else (
            timeout /t 5 /nobreak >nul
        )
    )
)
if !HEALTHY!==0 (
    call :log "UNHEALTHY after ~60s - rolling back."
    goto :rollback
)

call :log "Smoke test (smoke.sh) ..."
docker exec -u app -e HOME=/home/app reelsense-server sh /app/smoke.sh >>"%LOG%" 2>&1
if errorlevel 1 (
    call :log "SMOKE TEST FAILED (details above in update.log) - rolling back."
    goto :rollback
)
call :log "Smoke test OK"

for /f "tokens=*" %%v in ('docker exec reelsense-server yt-dlp --version 2^>nul') do set YTDLP=%%v
call :log "SUCCESS - yt-dlp now %YTDLP%"
call :log ""
exit /b 0

:rollback
docker tag reelsense-server:prev reelsense-server
if errorlevel 1 exit /b 2
call :restart_container
if errorlevel 1 (
    call :log "CRITICAL: rollback container failed to start - server is DOWN, fix by hand."
    exit /b 2
)
timeout /t 10 /nobreak >nul
curl -sf -m 5 %HEALTH% >nul 2>&1
if errorlevel 1 (
    timeout /t 15 /nobreak >nul
    curl -sf -m 5 %HEALTH% >nul 2>&1
    if errorlevel 1 (
        call :log "CRITICAL: rolled back but still unhealthy - server is DOWN, fix by hand."
        exit /b 2
    )
)
call :log "Rolled back to the previous image - healthy, yt-dlp NOT updated."
call :log ""
exit /b 1

:: Mirrors run.bat's docker run (minus the log tail). Keep in sync.
:restart_container
docker rm -f reelsense-server transcribe-mcp >nul 2>&1
set COOKIE_ARG=
if exist cookies.txt set COOKIE_ARG=-v "%~dp0cookies.txt:/cookies/cookies.txt:ro" -e COOKIES_FILE=/cookies/cookies.txt
docker network create reelsense >nul 2>&1
call limits.bat .env
docker run -d %RS_LIMITS% --name reelsense-server --network reelsense --env-file .env %COOKIE_ARG% -v transcribe-mcp-data:/data -p 127.0.0.1:8010:8010 --restart unless-stopped reelsense-server >>"%LOG%" 2>&1
exit /b %errorlevel%

:log
echo [%TIME%] %~1
echo [%TIME%] %~1>>"%LOG%"
exit /b 0
