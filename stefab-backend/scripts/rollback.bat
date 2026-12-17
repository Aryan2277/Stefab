@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0rollback.ps1" %*
