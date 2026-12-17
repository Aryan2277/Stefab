@echo off
setlocal
title Stefab - starting the demo
cd /d "%~dp0"

echo ============================================
echo  Stefab Planning - starting the demo
echo ============================================
echo.

for /f "tokens=2 delims==" %%v in ('wmic process where "name=''Docker Desktop.exe''" get ProcessId /value ^| find "ProcessId"') do set DOCKER_PID=%%v
cmd /c ""%ProgramFiles%\Docker\Docker\Docker Desktop.exe"" >nul 2>&1

echo Waiting for Docker's engine (up to 4 minutes)...
set /a tries=0
:waitloop
docker info --format "{{.ServerVersion}}" >nul 2>&1
if %errorlevel%==0 goto engineok
set /a tries+=1
if %tries% geq 48 goto enginefail
timeout /t 5 /nobreak >nul
goto waitloop

:enginefail
echo.
echo Docker's engine did not start.
echo   1. Open "Docker Desktop" from the Start menu
echo   2. Wait until it says "Engine running"
echo   3. Double-click this file again
echo.
pause
exit /b 1

:engineok
echo Engine is up.
echo.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-demo.ps1"
echo.
echo --------------------------------------------
echo  Copy the "Public link" printed above.
echo  Login: admin@stefab.in  /  StefabDemo!2026
echo --------------------------------------------
pause
