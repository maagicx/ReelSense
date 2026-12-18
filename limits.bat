@echo off
set RS_LOG_SIZE=10m
set RS_LOG_FILES=3
set RS_CPUS=4
set RS_MEMORY=6g
set RS_PIDS=256
set RS_SCRATCH=2g
for /f "usebackq tokens=1,* delims==" %%a in ("%~1") do (
    for %%k in (RS_LOG_SIZE RS_LOG_FILES RS_CPUS RS_MEMORY RS_PIDS RS_SCRATCH) do if /i "%%a"=="%%k" set "%%k=%%b"
)
set "RS_LIMITS=--log-driver json-file --log-opt max-size=%RS_LOG_SIZE% --log-opt max-file=%RS_LOG_FILES% --init --cpus %RS_CPUS% --memory %RS_MEMORY% --pids-limit %RS_PIDS% --tmpfs /scratch:rw,nosuid,nodev,noexec,size=%RS_SCRATCH%,uid=10001,gid=10001,mode=0700"
