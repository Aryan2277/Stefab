$ErrorActionPreference = 'Continue'
Write-Host "Stopping the public tunnel..."
docker rm -f stefab-tunnel 2>$null | Out-Null
Write-Host "Stopping the stack (volumes and backups are kept)..."
Push-Location $PSScriptRoot
docker compose stop
Pop-Location
Write-Host "Stopped. Start again with: powershell -ExecutionPolicy Bypass -File .\start-demo.ps1"
