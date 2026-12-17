param([switch]$NoTunnel)
# Docker writes warnings to stderr; with 'Stop' that aborts the script before the
# exit code is checked, so errors are handled explicitly below.
$ErrorActionPreference = 'Continue'
$root = $PSScriptRoot
$total = 0
function Step($msg) { $script:total++; Write-Host "[$script:total] $msg" -ForegroundColor Cyan }

Step "Checking Docker Desktop"
function Test-Engine { docker info --format '{{.ServerVersion}}' 2>$null | Out-Null; return ($LASTEXITCODE -eq 0) }
if (-not (Test-Engine)) {
  Write-Host "   engine not running, starting Docker Desktop..."
  Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"
  $deadline = (Get-Date).AddMinutes(5)
  while (-not (Test-Engine)) {
    if ((Get-Date) -gt $deadline) {
      throw "Docker Desktop's engine is not running. Open 'Docker Desktop' from the Start menu, wait until it says 'Engine running', then re-run this script."
    }
    Start-Sleep -Seconds 6
  }
}
Write-Host "   engine up"

Step "Starting the stack (db, redis, backend, frontend)"
Push-Location $root
$upLog = docker compose up -d --wait 2>&1 | Out-String
$upExit = $LASTEXITCODE
Pop-Location
if ($upExit -ne 0) { Write-Host $upLog; throw "docker compose up failed (exit $upExit)" }
Write-Host "   stack up"

Step "Waiting for the API readiness check"
# /ready fails (503) while the database is unreachable, /health answers 200 even
# then; gating on the readiness probe is what proves the app can serve requests.
$deadline = (Get-Date).AddMinutes(3); $health = $null
do {
  Start-Sleep -Seconds 3
  try { $health = Invoke-RestMethod 'http://127.0.0.1:8080/api/ready' -TimeoutSec 10 } catch { $health = $null }
} until ($health -or (Get-Date) -gt $deadline)
if (-not $health) { throw "API did not become healthy. Run: docker compose logs backend" }
Write-Host "   status=$($health.status) database=$($health.database_connected) redis=$($health.redis_connected)"

if ($NoTunnel) { Write-Host "`nLocal only: http://localhost:8080"; exit 0 }

Step "Restarting the public tunnel"
docker rm -f stefab-tunnel 2>$null | Out-Null
docker run -d --name stefab-tunnel --restart unless-stopped `
  --add-host=host.docker.internal:host-gateway `
  cloudflare/cloudflared:latest tunnel --url http://host.docker.internal:8080 --no-autoupdate | Out-Null

Step "Reading the new public URL"
$url = $null
for ($i = 0; $i -lt 30; $i++) {
  Start-Sleep -Seconds 2
  $logs = docker logs stefab-tunnel 2>&1 | Out-String
  $m = [regex]::Matches($logs, 'https://[a-z0-9-]+\.trycloudflare\.com')
  if ($m.Count -gt 0) { $url = $m[$m.Count - 1].Value; break }
}
if (-not $url) { throw "Tunnel started but no URL appeared. Check: docker logs stefab-tunnel" }

Step "Applying the URL and restarting the backend"
& (Join-Path $root 'scripts\set_public_url.ps1') -Url $url

Step "Verifying the public link"
try {
  $pub = Invoke-RestMethod "$url/api/ready" -TimeoutSec 45
  Write-Host "   public readiness: $($pub.status), database=$($pub.database_connected)"
} catch { Write-Warning "Public readiness check failed yet; the tunnel can need ~20s to propagate." }

Write-Host ""
Write-Host "===============================================" -ForegroundColor Green
Write-Host " DEMO READY" -ForegroundColor Green
Write-Host " Public link : $url" -ForegroundColor Green
Write-Host " Local link  : http://localhost:8080" -ForegroundColor Green
Write-Host " Accounts    : DEMO_ACCOUNTS.local.md" -ForegroundColor Green
Write-Host "===============================================" -ForegroundColor Green
