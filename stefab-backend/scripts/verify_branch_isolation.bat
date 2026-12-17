@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0verify_branch_isolation.ps1" %*
exit /b %ERRORLEVEL%
