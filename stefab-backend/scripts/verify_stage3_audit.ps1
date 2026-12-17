param(
  [string]$BaseUrl = "http://127.0.0.1:8000",
  [string]$AdminEmail,
  [string]$AdminPassword,
  [string]$PmEmail,
  [string]$PmPassword,
  [switch]$SkipDb
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root 'venv\Scripts\python.exe'
if (!(Test-Path $py)) { $py = 'python' }
$argList = @(
  (Join-Path $PSScriptRoot 'verify_stage3_audit.py'),
  '--base-url', $BaseUrl
)
if ($AdminEmail) { $argList += @('--admin-email', $AdminEmail) }
if ($AdminPassword) { $argList += @('--admin-password', $AdminPassword) }
if ($PmEmail) { $argList += @('--pm-email', $PmEmail) }
if ($PmPassword) { $argList += @('--pm-password', $PmPassword) }
if ($SkipDb) { $argList += '--skip-db' }
& $py @argList
exit $LASTEXITCODE
