param(
  [string]$Url,
  [switch]$FromTunnel,
  [switch]$NoRestart
)
$ErrorActionPreference = 'Continue'   # docker prints warnings on stderr
$root = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $root '.env'
if (!(Test-Path $envFile)) { throw "Missing $envFile" }

function Get-TunnelUrl {
  $logs = docker logs stefab-tunnel 2>&1 | Out-String
  $m = [regex]::Matches($logs, 'https://[a-z0-9-]+\.trycloudflare\.com')
  if ($m.Count -eq 0) { throw "No trycloudflare URL found in the tunnel container logs." }
  return $m[$m.Count - 1].Value
}

if ($FromTunnel) { $Url = Get-TunnelUrl }
if ([string]::IsNullOrWhiteSpace($Url)) { throw "Pass -Url https://....trycloudflare.com or -FromTunnel" }
$Url = $Url.TrimEnd('/')
if ($Url -notmatch '^https?://') { throw "URL must start with http:// or https://" }

# CORS_ORIGINS stays same-origin only: the SPA calls /api on its own host, so the
# browser never needs a cross-origin grant. The entry keeps credentialed tools and
# curl-based checks working against the tunnel host.
$origins = "$Url,$($Url.Replace('https://','http://'))"

# Host-header allowlist: the public hostname plus the loopback names the
# container healthcheck and local operators use. Without the public host here a
# hard 400 ("Invalid host header") would replace the app.
$publicHost = ([uri]$Url).Host
$allowedHosts = "$publicHost,localhost,127.0.0.1,backend"

$lines = Get-Content $envFile
$seenUrl = $false; $seenCors = $false; $seenHosts = $false
$out = foreach ($line in $lines) {
  if ($line -match '^\s*PUBLIC_URL=') { $seenUrl = $true; "PUBLIC_URL=$Url" }
  elseif ($line -match '^\s*CORS_ORIGINS=') { $seenCors = $true; "CORS_ORIGINS=$origins" }
  elseif ($line -match '^\s*ALLOWED_HOSTS=') { $seenHosts = $true; "ALLOWED_HOSTS=$allowedHosts" }
  else { $line }
}
if (-not $seenUrl) { $out += "PUBLIC_URL=$Url" }
if (-not $seenCors) { $out += "CORS_ORIGINS=$origins" }
if (-not $seenHosts) { $out += "ALLOWED_HOSTS=$allowedHosts" }
Set-Content -Path $envFile -Value $out -Encoding UTF8

Write-Host "PUBLIC_URL set to $Url"
Write-Host "CORS_ORIGINS set to $origins"
Write-Host "ALLOWED_HOSTS set to $allowedHosts"

if (-not $NoRestart) {
  Push-Location $root
  try {
    $restart = docker compose up -d backend 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { Write-Host $restart; throw "backend restart failed" }
    $deadline = (Get-Date).AddMinutes(3)
    do {
      Start-Sleep -Seconds 3
      try { $r = Invoke-RestMethod -Uri 'http://127.0.0.1:8080/api/health' -TimeoutSec 10 } catch { $r = $null }
    } until ($r -or (Get-Date) -gt $deadline)
    if ($r) { Write-Host "Backend healthy: $($r.status) / db=$($r.database_connected)" }
    else { Write-Warning "Backend did not report healthy in time; check 'docker compose logs backend'." }
  } finally { Pop-Location }
}
Write-Host ""
Write-Host "Share this link: $Url"
