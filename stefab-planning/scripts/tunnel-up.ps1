param(
  [string]$Hostname,
  [switch]$NoRestart
)
# Starts the permanent (named) Cloudflare Tunnel connector from docker-compose.
#
# Prerequisites, done once by whoever owns the Cloudflare account:
#   1. Zero Trust -> Networks -> Tunnels -> Create a tunnel (Cloudflared).
#   2. Add a public hostname, e.g. planning.stefab.in -> http://frontend:80
#   3. Copy the connector token into stefab-planning/.env as
#      CLOUDFLARE_TUNNEL_TOKEN=... (never commit it, never paste it in chat)
#
# The token is only checked for presence here; it is never printed.
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $root '.env'
if (!(Test-Path $envFile)) { throw "Missing $envFile" }

$token = ((Get-Content $envFile | Where-Object { $_ -match '^\s*CLOUDFLARE_TUNNEL_TOKEN=' }) -replace '^\s*CLOUDFLARE_TUNNEL_TOKEN=', '').Trim()
if ([string]::IsNullOrWhiteSpace($token)) {
  throw "CLOUDFLARE_TUNNEL_TOKEN is not set in .env. Create the tunnel in Cloudflare Zero Trust and copy the connector token into .env first."
}

Push-Location $root
try {
  Write-Host "Starting the named tunnel connector ..."
  $up = docker compose --profile tunnel up -d tunnel 2>&1 | Out-String
  if ($LASTEXITCODE -ne 0) { Write-Host $up; throw "docker compose could not start the tunnel service." }

  # cloudflared logs "Registered tunnel connection" once it has a live edge connection.
  $registered = $false
  for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 2
    $logs = docker compose logs tunnel 2>&1 | Out-String
    if ($logs -match 'Registered tunnel connection') { $registered = $true; break }
    if ($logs -match 'Unauthorized|Invalid tunnel secret|failed to unmarshal') {
      Write-Host $logs
      throw "Cloudflare rejected the connector token. Re-copy it from the tunnel's install page."
    }
  }
  if (-not $registered) {
    Write-Warning "The connector has not reported a registered connection yet. Check: docker compose logs tunnel"
  } else {
    Write-Host "Tunnel connector registered."
  }

  if ($Hostname) {
    $url = "https://$($Hostname.Trim().TrimEnd('/'))"
    & (Join-Path $root 'scripts\set_public_url.ps1') -Url $url -NoRestart:$NoRestart
  } else {
    Write-Host "Pass -Hostname planning.example.com to apply the public URL to CORS/ALLOWED_HOSTS automatically."
  }
} finally {
  Pop-Location
}
