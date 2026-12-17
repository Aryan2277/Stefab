param(
  [string]$ComposeDir = (Join-Path $PSScriptRoot "..\..\stefab-planning")
)
$ErrorActionPreference = "Stop"
Push-Location $ComposeDir
try {
  Write-Host "Starting Stefab stack (docker compose up -d --build)..."
  docker compose up -d --build
  Write-Host "Stack started. Run migrations if needed: docker compose run --rm backend alembic -c alembic.ini upgrade head"
} finally { Pop-Location }
