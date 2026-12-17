@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0migrate_from_neon.ps1" %*
