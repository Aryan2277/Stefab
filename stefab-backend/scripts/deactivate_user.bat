@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0deactivate_user.ps1" %*
