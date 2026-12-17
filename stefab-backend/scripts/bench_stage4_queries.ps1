param(
  [string]$DatabaseUrl = $env:DATABASE_URL,
  [int]$Orders = 100000
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root 'venv\Scripts\python.exe'
if (!(Test-Path $py)) { $py = 'python' }
if ($DatabaseUrl) { $env:DATABASE_URL = $DatabaseUrl; $env:MIGRATION_DATABASE_URL = $DatabaseUrl }
& $py (Join-Path $PSScriptRoot 'bench_stage4_queries.py') --orders $Orders
exit $LASTEXITCODE
