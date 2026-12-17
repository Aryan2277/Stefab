param(
  [string]$Dist = "../stefab-planning/dist"
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root 'venv\Scripts\python.exe'
if (!(Test-Path $py)) { $py = 'python' }
& $py (Join-Path $PSScriptRoot 'scan_frontend_bundle.py') --dist $Dist
exit $LASTEXITCODE
