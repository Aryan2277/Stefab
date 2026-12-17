param([switch]$Heal)
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $root '.env'

$url = ((Get-Content $envFile | Where-Object { $_ -match '^\s*PUBLIC_URL=' }) -replace '^\s*PUBLIC_URL=', '').Trim()
$tunnelUrl = $null
$logs = docker logs stefab-tunnel 2>&1 | Out-String
$m = [regex]::Matches($logs, 'https://[a-z0-9-]+\.trycloudflare\.com')
if ($m.Count -gt 0) { $tunnelUrl = $m[$m.Count - 1].Value }

Write-Host "Configured URL : $url"
Write-Host "Tunnel URL     : $tunnelUrl"

function Test-Link($u) {
  if (-not $u) { return $false }
  try {
    $r = Invoke-RestMethod "$u/api/health" -TimeoutSec 20
    return ($r.status -eq 'healthy')
  } catch { return $false }
}

$ok = Test-Link $url
Write-Host "Status         : $(if ($ok) { 'WORKING' } else { 'DEAD' })"

if (-not $ok) {
  if ($Heal) {
    Write-Host "Healing: creating a fresh tunnel..." -ForegroundColor Yellow
    & (Join-Path $root 'start-demo.ps1')
    exit 0
  }
  Write-Warning "The public link is dead. Run this with -Heal to fix it automatically:"
  Write-Host "   .\scripts\current-link.ps1 -Heal"
  exit 1
}

Write-Host ""
Write-Host "Share this link: $url" -ForegroundColor Green
