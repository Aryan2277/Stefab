@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0import_users.ps1" %*
