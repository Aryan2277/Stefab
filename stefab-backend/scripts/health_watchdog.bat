@echo off
REM Use the absolute PowerShell path: 'powershell' may be missing from PATH.
if exist "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" (
  "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0health_watchdog.ps1" %*
) else (
  echo PowerShell not found at %SystemRoot%\System32\WindowsPowerShell1.0\powershell.exe
  exit /b 1
)
