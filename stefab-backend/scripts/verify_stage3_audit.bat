@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0verify_stage3_audit.ps1" %*
exit /b %ERRORLEVEL%
