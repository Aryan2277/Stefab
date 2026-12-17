param(
  [string]$BackupDir = "$env:USERPROFILE\stefab-backups",
  [string]$DumpFile,
  [int]$ScratchPort = 55440,
  [string]$PostgresImage = 'postgres:18-alpine'
)
# Proves a backup can actually be restored, without touching the live database.
#
# The drill restores into a throwaway PostgreSQL container (never into the live
# server, and never into a scratch database on the live instance) and compares
# row counts with the running database. Works the same for the bundled database
# and for an external one, because the counts are read through the URL the API
# itself uses.
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$compose = Join-Path $repo '..\stefab-planning\docker-compose.yml'

if (-not $DumpFile) {
  $DumpFile = (Get-ChildItem $BackupDir -Filter 'stefab_local_*.dump' -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
}
if (-not $DumpFile -or -not (Test-Path $DumpFile)) { throw "No backup dump found in $BackupDir" }
$DumpFile = (Resolve-Path $DumpFile).Path
$BackupDir = Split-Path -Parent $DumpFile

function Redact([string]$text) {
  if (-not $text) { return $text }
  return ($text -replace '://[^:@/\s]+:[^@/\s]*@', '://***@')
}

$backend = (docker compose -f $compose ps -q backend 2>$null | Out-String).Trim()
if (-not $backend) { throw "Backend container is not running. Start the stack first (start-demo.ps1)." }
$dbUrl = (docker exec $backend printenv DATABASE_URL | Out-String).Trim()
if ([string]::IsNullOrWhiteSpace($dbUrl)) { throw "The backend container has no DATABASE_URL." }

$dbContainer = (docker compose -f $compose ps -q db 2>$null | Out-String).Trim()
$networkRef = if ($dbContainer) { $dbContainer } else { $backend }
$network = (docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}' $networkRef | Out-String).Trim()
if ([string]::IsNullOrWhiteSpace($network)) { throw "Could not determine the compose network." }

$query = "select 'orders='||(select count(*) from orders)||', users='||(select count(*) from users)||', forecast_results='||(select count(*) from forecast_results)||', inventory_levels='||(select count(*) from inventory_levels)||', branches='||(select count(*) from branches);"

$drill = "stefab-restore-drill-$((Get-Date).ToString('HHmmss'))"
$drillPort = $ScratchPort
$drillPassword = [guid]::NewGuid().ToString('N')

# The client container is called WITHOUT a shell: Windows PowerShell 5.1 strips
# the quotes inside a `sh -c` string, so psql used to receive the query split on
# spaces. psql reads the connection from PG* variables instead, and the query is
# passed as a single argv element.
$pgUri = [uri]$dbUrl
$pgUserInfo = $pgUri.UserInfo -split ':', 2
$env:PGHOST = $pgUri.Host
$env:PGPORT = if ($pgUri.Port -gt 0) { $pgUri.Port } else { 5432 }
$env:PGUSER = [uri]::UnescapeDataString($pgUserInfo[0])
$env:PGPASSWORD = if ($pgUserInfo.Count -gt 1) { [uri]::UnescapeDataString($pgUserInfo[1]) } else { '' }
$env:PGDATABASE = $pgUri.AbsolutePath.TrimStart('/')

try {
  Write-Host "Reading row counts from the live database ..."
  $live = (docker run --rm --network $network `
    -e PGHOST -e PGPORT -e PGUSER -e PGPASSWORD -e PGDATABASE `
    --entrypoint psql $PostgresImage -tAc $query 2>&1 | Out-String).Trim()
  $liveCode = $LASTEXITCODE
  if ($liveCode -ne 0) { throw "Could not read live counts (exit $liveCode): $(Redact $live)" }

  Write-Host "Starting a disposable PostgreSQL container for the drill on 127.0.0.1:$drillPort ..."
  docker run -d --rm --name $drill `
    -e POSTGRES_PASSWORD=$drillPassword `
    -p "127.0.0.1:${drillPort}:5432" `
    $PostgresImage | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "Could not start the drill container (is port $drillPort free?)." }

  $ready = $false
  for ($i = 0; $i -lt 60; $i++) {
    docker exec $drill pg_isready -U postgres -d postgres 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { $ready = $true; break }
    Start-Sleep -Seconds 2
  }
  if (-not $ready) { throw "The drill database did not start in time." }

  Write-Host "Restoring $(Split-Path -Leaf $DumpFile) into the drill database ..."
  docker cp $DumpFile "${drill}:/tmp/drill.dump" | Out-Null
  $restoreOut = docker exec $drill pg_restore -U postgres -d postgres --no-owner --no-privileges /tmp/drill.dump 2>&1 | Out-String
  $restoreCode = $LASTEXITCODE
  if ($restoreCode -ne 0) {
    Write-Warning "pg_restore reported issues (comparing counts anyway): $restoreOut"
  }

  $drilled = (docker exec $drill psql -U postgres -d postgres -tAc $query 2>&1 | Out-String).Trim()

  Write-Host "live  : $live"
  Write-Host "drill : $drilled"
  if ($live -eq $drilled) {
    Write-Host "RESTORE_DRILL=PASS (counts identical)"
  } else {
    Write-Warning "RESTORE_DRILL=FAIL (counts differ)"
    exit 1
  }
} finally {
  'PGHOST', 'PGPORT', 'PGUSER', 'PGPASSWORD', 'PGDATABASE' | ForEach-Object {
    Remove-Item "Env:$_" -ErrorAction SilentlyContinue
  }
  docker rm -f $drill 2>$null | Out-Null
  Write-Host "Drill container removed; the live database was never modified."
}
