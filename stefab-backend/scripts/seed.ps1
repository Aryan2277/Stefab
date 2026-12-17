param(
  [switch]$DemoData,
  [string]$Branch
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root 'venv\Scripts\python.exe'
if (!(Test-Path $py)) { $py = 'python' }
$argsList = @((Join-Path $PSScriptRoot 'seed.py'))
if ($DemoData) { $argsList += '--demo-data' }
if ($Branch) { $argsList += @('--branch', $Branch) }
& $py @argsList
