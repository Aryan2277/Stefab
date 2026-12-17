param(
  [string]$BaseUrl = "http://127.0.0.1:8000",
  [string]$AdminEmail,
  [string]$AdminPassword,
  [string]$PmAEmail,
  [string]$PmAPassword,
  [string]$PmBEmail,
  [string]$PmBPassword,
  [int]$MachineId = 1,
  [int]$ComponentId = 1,
  [switch]$SkipConcurrency
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root 'venv\Scripts\python.exe'
if (!(Test-Path $py)) { $py = 'python' }
$argList = @(
  (Join-Path $PSScriptRoot 'verify_stage2_inventory.py'),
  '--base-url', $BaseUrl,
  '--machine-id', "$MachineId",
  '--component-id', "$ComponentId"
)
if ($AdminEmail) { $argList += @('--admin-email', $AdminEmail) }
if ($AdminPassword) { $argList += @('--admin-password', $AdminPassword) }
if ($PmAEmail) { $argList += @('--pm-a-email', $PmAEmail) }
if ($PmAPassword) { $argList += @('--pm-a-password', $PmAPassword) }
if ($PmBEmail) { $argList += @('--pm-b-email', $PmBEmail) }
if ($PmBPassword) { $argList += @('--pm-b-password', $PmBPassword) }
if ($SkipConcurrency) { $argList += '--skip-concurrency' }
& $py @argList
exit $LASTEXITCODE
