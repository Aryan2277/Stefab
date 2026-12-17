@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0scan_frontend_bundle.ps1" %*
exit /b %ERRORLEVEL%
