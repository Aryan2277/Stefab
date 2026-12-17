param(
  [string]$BaseUrl = "http://127.0.0.1:8000",
  [string]$AdminEmail,
  [string]$AdminPassword,
  [string]$PmAEmail,
  [string]$PmAPassword,
  [string]$PmABranch = "MUM",
  [string]$PmBEmail,
  [string]$PmBPassword,
  [string]$PmBBranch = "DEL",
  [switch]$WriteCheck
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root 'venv\Scripts\python.exe'
if (!(Test-Path $py)) { $py = 'python' }
$argList = @((Join-Path $PSScriptRoot 'verify_branch_isolation.py'), '--base-url', $BaseUrl, '--pm-a-branch', $PmABranch, '--pm-b-branch', $PmBBranch)
if ($AdminEmail) { $argList += @('--admin-email', $AdminEmail) }
if ($AdminPassword) { $argList += @('--admin-password', $AdminPassword) }
if ($PmAEmail) { $argList += @('--pm-a-email', $PmAEmail) }
if ($PmAPassword) { $argList += @('--pm-a-password', $PmAPassword) }
if ($PmBEmail) { $argList += @('--pm-b-email', $PmBEmail) }
if ($PmBPassword) { $argList += @('--pm-b-password', $PmBPassword) }
if ($WriteCheck) { $argList += '--write-check' }
& $py @argList
exit $LASTEXITCODE
