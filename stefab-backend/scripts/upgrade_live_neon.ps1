<#
.SYNOPSIS
  Guarded live database upgrade for Stefab.

  inspect -> backup -> rehearse on a throwaway Postgres container -> explicit
  confirmation -> upgrade live -> verify. The database URL is never printed.

.DESCRIPTION
  Uses the host PostgreSQL client tools when present and otherwise falls back to
  the postgres:16-alpine image through Docker, so a Docker-only workstation works.

.PARAMETER LiveDatabaseUrl
  Live URL. Defaults to $env:STEFAB_LIVE_DATABASE_URL so it stays out of history.

.PARAMETER RehearsalOnly
  Runs inspect + backup + rehearsal only; live is never touched.

.PARAMETER ConfirmToken
  Non-interactive confirmation. Must equal exactly "UPGRADE LIVE <database-name>".
  Without it the script prompts and requires the same text typed by a human.
#>
param(
  [string]$LiveDatabaseUrl = $env:STEFAB_LIVE_DATABASE_URL,
  [string]$BackupDir = (Join-Path (Get-Location) "backups"),
  [switch]$RehearsalOnly,
  [string]$ConfirmToken,
  [string]$RehearsalContainer = "stefab-neon-rehearsal",
  [int]$RehearsalPort = 0, # 0 = pick a free host port automatically
  [string]$PostgresImage = "postgres:18-alpine"
)

# Native tools (alembic, pg_dump, psql, docker) log to stderr, which PowerShell
# treats as a terminating error under 'Stop'. Every native call is followed by an
# explicit exit-code check instead.
$ErrorActionPreference = 'Continue'
$script:AlembicIni = (Resolve-Path (Join-Path $PSScriptRoot "..\alembic.ini")).Path
$venv = Join-Path $PSScriptRoot "..\venv\Scripts\python.exe"
$script:Python = if (Test-Path $venv) { (Resolve-Path $venv).Path } else { "python" }
$script:HasPsql = [bool](Get-Command psql -ErrorAction SilentlyContinue)
$script:HasDump = [bool](Get-Command pg_dump -ErrorAction SilentlyContinue)

function Fail($msg, $hint) {
  Write-Host "ABORTED: $msg" -ForegroundColor Red
  if ($hint) { Write-Host "  hint: $hint" -ForegroundColor Yellow }
  exit 1
}

function Mask($url) {
  $u = $url -replace '(?i)(://[^:/@]+):[^@]*@', '$1:***@'
  $u -replace '(?i)([?&](password|sslpassword)=)[^&]*', '$1***'
}

function Use-DockerUrl($url) {
  # A container cannot see the host's 127.0.0.1; route loopback targets through
  # the host gateway so the Docker client fallback still connects.
  $url -replace '(@)(127\.0\.0\.1|localhost)([:/])', '$1host.docker.internal$3'
}

function Run-InPostgresImage([string[]]$jobs) {
  & docker run --rm --add-host=host.docker.internal:host-gateway @jobs
}

function Run-Alembic($url, [string[]]$jobs) {
  $oldDb = $env:DATABASE_URL; $oldMig = $env:MIGRATION_DATABASE_URL
  $env:DATABASE_URL = $url; $env:MIGRATION_DATABASE_URL = $url
  try {
    $out = (& $script:Python -m alembic -c $script:AlembicIni @jobs 2>&1 | Out-String)
    Write-Host $out.TrimEnd()
    return $LASTEXITCODE
  }
  finally { $env:DATABASE_URL = $oldDb; $env:MIGRATION_DATABASE_URL = $oldMig }
}

function Get-Revision($url) {
  $oldDb = $env:DATABASE_URL; $oldMig = $env:MIGRATION_DATABASE_URL
  $env:DATABASE_URL = $url; $env:MIGRATION_DATABASE_URL = $url
  try { $out = (& $script:Python -m alembic -c $script:AlembicIni current 2>&1 | Out-String) }
  finally { $env:DATABASE_URL = $oldDb; $env:MIGRATION_DATABASE_URL = $oldMig }
  $line = ($out -split "`n" | Where-Object { $_ -match '^[0-9a-z_]+' } | Select-Object -Last 1)
  if ($line) { $line.Trim() } else { "unknown" }
}

# Dynamic SQL: tables introduced by later revisions report -1 instead of failing.
function Get-Counts($url) {
  $sql = @'
DROP TABLE IF EXISTS _c;
CREATE TEMP TABLE _c(tbl text, n bigint);
DO $$
DECLARE t text; n bigint;
BEGIN
  FOREACH t IN ARRAY ARRAY['users','branches','machines','components','orders',
      'audit_logs','stock_movements','forecast_results','inventory_levels',
      'component_stock','login_attempts'] LOOP
    IF to_regclass('public.' || t) IS NULL THEN
      INSERT INTO _c VALUES (t, -1);
    ELSE
      EXECUTE format('SELECT count(*) FROM %I', t) INTO n;
      INSERT INTO _c VALUES (t, n);
    END IF;
  END LOOP;
END $$;
SELECT tbl || '=' || n FROM _c ORDER BY tbl;
'@
  $dir = Join-Path $env:TEMP ("stefab_counts_" + [guid]::NewGuid())
  New-Item -ItemType Directory -Force -Path $dir | Out-Null
  $file = Join-Path $dir "counts.sql"
  Set-Content -Path $file -Value $sql -Encoding utf8
  try {
    if ($script:HasPsql) {
      $rows = & psql $url -Atq -v ON_ERROR_STOP=1 -f $file
    } else {
      $rows = Run-InPostgresImage @("--volume", "${dir}:/sql", $PostgresImage,
        "psql", (Use-DockerUrl $url), "-Atq", "-v", "ON_ERROR_STOP=1", "-f", "/sql/counts.sql")
    }
    if ($LASTEXITCODE -ne 0) { Fail "could not read table counts" "check connectivity and credentials" }
    @($rows | Where-Object { $_ -match '=' })
  } finally { Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue }
}

function Assert-Same($before, $after, $label) {
  foreach ($row in $before) {
    $name, $value = $row -split '=', 2
    if ($value -eq '-1') { continue }
    $hit = $after | Where-Object { $_ -like "$name=*" }
    if (-not $hit) { Fail "$label lost table '$name'" }
    $now = ($hit -split '=', 2)[1]
    if ([int64]$now -ne [int64]$value) { Fail "$label changed '$name' count $value -> $now" }
  }
}

# ---------------------------------------------------------------- preflight
if (-not $LiveDatabaseUrl) { Fail "no live database URL" 'set $env:STEFAB_LIVE_DATABASE_URL' }
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Fail "docker not found on PATH" }
if (-not $script:HasPsql -or -not $script:HasDump) {
  Write-Host "using the $PostgresImage image for pg_dump/psql (no host client tools; it must match the server major version)" -ForegroundColor DarkGray
}
$dbName = if ($LiveDatabaseUrl -match '/([^/?]+)(\?|$)') { $Matches[1] } else { "database" }

Write-Host "=== Stefab guarded live upgrade ===" -ForegroundColor Cyan
Write-Host "target : $(Mask $LiveDatabaseUrl)"
Write-Host "alembic: $script:AlembicIni"
$revBefore = Get-Revision $LiveDatabaseUrl
Write-Host "revision: $revBefore"
if ($revBefore -match '\(head\)') {
  Write-Host "Already at head - nothing to upgrade." -ForegroundColor Green
  exit 0
}
$countsBefore = Get-Counts $LiveDatabaseUrl
Write-Host ("counts : " + ($countsBefore -join ", "))

# ---------------------------------------------------------------- backup
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$name = "stefab_live_" + (Get-Date -Format "yyyyMMdd_HHmmss") + ".dump"
$backup = Join-Path (Resolve-Path $BackupDir).Path $name
Write-Host "`n[1/4] backing up live..." -ForegroundColor Cyan
if ($script:HasDump) {
  & pg_dump $LiveDatabaseUrl -Fc --no-owner --no-privileges -f $backup
} else {
  Run-InPostgresImage @("--volume", "$((Resolve-Path $BackupDir).Path):/backup", $PostgresImage,
    "pg_dump", (Use-DockerUrl $LiveDatabaseUrl), "-Fc", "--no-owner", "--no-privileges",
    "-f", "/backup/$name")
}
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $backup)) { Fail "pg_dump failed" "live untouched" }
$size = (Get-Item $backup).Length
if ($size -lt 1024) { Fail "backup too small ($size bytes)" "live untouched" }
$hash = (Get-FileHash -Algorithm SHA256 $backup).Hash
Set-Content "$backup.sha256" $hash -Encoding ascii
Write-Host "backup: $backup ($size bytes, sha256 $hash)" -ForegroundColor Green

# ---------------------------------------------------------------- rehearsal
Write-Host "`n[2/4] rehearsing on throwaway copy..." -ForegroundColor Cyan
& docker rm -f $RehearsalContainer 2>$null | Out-Null
$portMap = if ($RehearsalPort -gt 0) { "127.0.0.1:${RehearsalPort}:5432" } else { "127.0.0.1::5432" }
& docker run -d --name $RehearsalContainer -e POSTGRES_PASSWORD=rehearsal `
  -e POSTGRES_DB=stefab_rehearsal -p $portMap $PostgresImage | Out-Null
if ($LASTEXITCODE -ne 0) { Fail "could not start rehearsal container" "is Docker running?" }

# pg_isready also answers during initdb, so only accept a real query.
$ready = $false
for ($i = 0; $i -lt 45; $i++) {
  Start-Sleep 2
  & docker exec $RehearsalContainer psql -U postgres -d stefab_rehearsal -c "SELECT 1" *> $null
  if ($LASTEXITCODE -eq 0) { $ready = $true; break }
}
if (-not $ready) { & docker rm -f $RehearsalContainer | Out-Null; Fail "rehearsal DB not ready" "live untouched" }

& docker cp $backup "${RehearsalContainer}:/tmp/pre_upgrade.dump" | Out-Null
$restored = $false
for ($try = 1; $try -le 3; $try++) {
  & docker exec $RehearsalContainer pg_restore -U postgres -d stefab_rehearsal `
    --no-owner --no-privileges /tmp/pre_upgrade.dump *> $null
  if ($LASTEXITCODE -eq 0) { $restored = $true; break }
  Start-Sleep 5
}
if (-not $restored) {
  & docker exec $RehearsalContainer pg_restore -U postgres -d stefab_rehearsal `
    --no-owner --no-privileges /tmp/pre_upgrade.dump 2>&1 | Select-Object -Last 5 | Write-Host
  & docker rm -f $RehearsalContainer | Out-Null
  Fail "restore into rehearsal failed" "live untouched"
}

if ($RehearsalPort -le 0) {
  $mapping = (& docker port $RehearsalContainer 5432/tcp | Select-Object -First 1)
  if (-not ($mapping -match ':([0-9]+)$')) { & docker rm -f $RehearsalContainer | Out-Null; Fail "could not determine rehearsal port" "live untouched" }
  $RehearsalPort = [int]$Matches[1]
}
$rUrl = "postgresql://postgres:rehearsal@127.0.0.1:$RehearsalPort/stefab_rehearsal"
Assert-Same $countsBefore (Get-Counts $rUrl) "rehearsal restore"

if ((Run-Alembic $rUrl @("upgrade", "head")) -ne 0) {
  & docker rm -f $RehearsalContainer | Out-Null
  Fail "alembic upgrade failed on rehearsal copy" "live untouched; inspect the copy"
}
$rRev = Get-Revision $rUrl
$rCounts = Get-Counts $rUrl
Assert-Same $countsBefore $rCounts "rehearsal upgrade"
Write-Host "rehearsal OK: $rRev" -ForegroundColor Green
Write-Host ("counts : " + ($rCounts -join ", "))
& docker rm -f $RehearsalContainer | Out-Null

if ($RehearsalOnly) {
  Write-Host "`n-RehearsalOnly: stopping. Live untouched." -ForegroundColor Yellow
  exit 0
}

# ---------------------------------------------------------------- confirmation
Write-Host "`n[3/4] confirmation" -ForegroundColor Cyan
$expected = "UPGRADE LIVE $dbName"
if ($ConfirmToken) {
  if ($ConfirmToken -cne $expected) { Fail "confirmation mismatch" "expected exactly: $expected" }
  Write-Host "confirmed via -ConfirmToken" -ForegroundColor Green
} else {
  Write-Host "Type exactly: $expected"
  if ((Read-Host "confirm") -cne $expected) { Fail "confirmation mismatch" "live untouched" }
}

# ---------------------------------------------------------------- apply
Write-Host "`n[4/4] upgrading live..." -ForegroundColor Cyan
if ((Run-Alembic $LiveDatabaseUrl @("upgrade", "head")) -ne 0) {
  Fail "alembic upgrade failed on live" "restore: pg_restore --clean --if-exists -d <db> `"$backup`""
}
Write-Host "live revision now: $(Get-Revision $LiveDatabaseUrl)" -ForegroundColor Green
$countsAfter = Get-Counts $LiveDatabaseUrl
Assert-Same $countsBefore $countsAfter "live upgrade"
Write-Host ("counts : " + ($countsAfter -join ", "))
Write-Host "`nUpgrade complete." -ForegroundColor Green
Write-Host "rollback: pg_restore --clean --if-exists -d <db> `"$backup`" (sha256 in `"$backup.sha256`")"
