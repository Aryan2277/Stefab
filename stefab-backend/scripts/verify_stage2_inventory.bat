@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0verify_stage2_inventory.ps1" %*
exit /b %ERRORLEVEL%
