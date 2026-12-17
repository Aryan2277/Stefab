# Entry point for the logon autostart task (scripts/install-autostart.ps1).
# Kept as a file so the scheduled action needs no nested -Command quoting.
#
# start-demo.ps1 is the only publishing path in this package: it brings the
# stack up and republishes the Cloudflare quick tunnel (or, with a named
# tunnel, point the task at scripts/tunnel-up.ps1 so the hostname stays stable).
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$logDir = Join-Path $root 'logs'
if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }

Start-Transcript -Path (Join-Path $logDir 'autostart.log') -Append | Out-Null
try {
  & (Join-Path $root 'start-demo.ps1')
} finally {
  Stop-Transcript | Out-Null
}
