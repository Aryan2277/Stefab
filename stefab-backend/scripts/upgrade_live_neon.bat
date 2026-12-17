@echo off
REM Guarded live database upgrade (backup -> rehearse on throwaway copy -> confirm -> upgrade).
REM Set STEFAB_LIVE_DATABASE_URL before running, e.g.
REM   set STEFAB_LIVE_DATABASE_URL=postgresql://user:pass@host/db?sslmode=require
REM Usage: upgrade_live_neon.bat [-RehearsalOnly] [-BackupDir <path>] [-ConfirmToken "UPGRADE LIVE <db>"]
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0upgrade_live_neon.ps1" %*
