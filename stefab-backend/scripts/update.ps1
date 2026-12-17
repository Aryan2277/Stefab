param(
  [string]$ComposeDir = (Join-Path $PSScriptRoot "..\..\stefab-planning")
)
$ErrorActionPreference = "Stop"
Push-Location $ComposeDir
try {
  Write-Host "Pulling/rebuilding and restarting services..."
  docker compose up -d --build
  Write-Host "Applying migrations (alembic upgrade head)..."
  docker compose run --rm backend alembic -c alembic.ini upgrade head
  Write-Host "Update complete. Verify /health and application behavior."
} finally { Pop-Location }
