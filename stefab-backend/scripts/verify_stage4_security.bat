@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0verify_stage4_security.ps1" %*
exit /b %ERRORLEVEL%
