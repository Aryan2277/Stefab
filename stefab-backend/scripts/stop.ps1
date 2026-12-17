param(
  [string]$ComposeDir = (Join-Path $PSScriptRoot "..\..\stefab-planning"),
  [switch]$RemoveVolumes
)
$ErrorActionPreference = "Stop"
Push-Location $ComposeDir
try {
  if ($RemoveVolumes) {
    Write-Host "Stopping stack and removing volumes (DATA WILL BE LOST)..."
    docker compose down -v
  } else {
    Write-Host "Stopping stack (volumes preserved)..."
    docker compose down
  }
} finally { Pop-Location }
