param(
  [string]$ComposeDir = (Join-Path $PSScriptRoot "..\..\stefab-planning"),
  [string]$Revision = "-1"
)
$ErrorActionPreference = "Stop"
Push-Location $ComposeDir
try {
  Write-Host "Rolling back database to revision '$Revision' (Alembic downgrade)..."
  Write-Host "WARNING: review migration reversibility and take a backup before rollback."
  docker compose run --rm backend alembic -c alembic.ini downgrade $Revision
  Write-Host "Rollback migration step complete. Redeploy the matching application image/tag if required."
} finally { Pop-Location }
