param(
  [string]$BaseUrl = "http://127.0.0.1:8000",
  [string]$AdminEmail,
  [string]$AdminPassword,
  [string]$LogFile,
  [switch]$SkipDb
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root 'venv\Scripts\python.exe'
if (!(Test-Path $py)) { $py = 'python' }
$argList = @((Join-Path $PSScriptRoot 'verify_stage4_security.py'))
if ($BaseUrl) { $argList += @('--base-url', $BaseUrl) }
if ($AdminEmail) { $argList += @('--admin-email', $AdminEmail) }
if ($AdminPassword) { $argList += @('--admin-password', $AdminPassword) }
if ($LogFile) { $argList += @('--log-file', $LogFile) }
if ($SkipDb) { $argList += '--skip-db' }
& $py @argList
exit $LASTEXITCODE
