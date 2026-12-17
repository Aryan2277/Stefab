@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0bench_stage4_queries.ps1" %*
exit /b %ERRORLEVEL%
