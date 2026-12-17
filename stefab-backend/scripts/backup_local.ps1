param(
  [string]$BackupDir = "$env:USERPROFILE\stefab-backups",
  [int]$RetentionDays = 30,
  [string]$PostgresImage = 'postgres:18-alpine'
)
# Backs up the database the API is ACTUALLY connected to.
#
# The old version dumped the bundled `db` container unconditionally, so in
# external-database mode it produced a backup of a database nobody was using.
# Here the connection URL is read from the running backend container, and the
# dump runs in a throwaway client container (correct major version, and joined
# to the compose network so a bundled `db` hostname resolves). The URL is never
# printed.
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$compose = Join-Path $repo '..\stefab-planning\docker-compose.yml'

if (!(Test-Path $BackupDir)) { New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null }
$BackupDir = (Resolve-Path $BackupDir).Path

function Redact([string]$text) {
  if (-not $text) { return $text }
  return ($text -replace '://[^:@/\s]+:[^@/\s]*@', '://***@')
}

# --- 1. Which database is the API using? -------------------------------------
$backend = (docker compose -f $compose ps -q backend 2>$null | Out-String).Trim()
if (-not $backend) {
  throw "Backend container is not running. Start the stack first (start-demo.ps1)."
}
$dbUrl = (docker exec $backend printenv DATABASE_URL | Out-String).Trim()
if ([string]::IsNullOrWhiteSpace($dbUrl)) {
  throw "The backend container has no DATABASE_URL; refusing to guess which database to back up."
}

# --- 2. A network the throwaway client can reach the database on -------------
$dbContainer = (docker compose -f $compose ps -q db 2>$null | Out-String).Trim()
$networkRef = if ($dbContainer) { $dbContainer } else { $backend }
$network = (docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}' $networkRef | Out-String).Trim()
if ([string]::IsNullOrWhiteSpace($network)) { throw "Could not determine the compose network for the backup client." }

$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$name = "stefab_local_$stamp.dump"
$file = Join-Path $BackupDir $name

# --- 3. Dump -----------------------------------------------------------------
Write-Host "Backing up the database the API is connected to ..."
$env:STEFAB_DUMP_URL = $dbUrl
$env:STEFAB_DUMP_NAME = $name
try {
  $out = docker run --rm --network $network `
    -e STEFAB_DUMP_URL -e STEFAB_DUMP_NAME `
    -v "${BackupDir}:/backups" `
    --entrypoint sh $PostgresImage -c 'pg_dump "$STEFAB_DUMP_URL" --format=custom --no-owner --no-privileges --file="/backups/$STEFAB_DUMP_NAME"' 2>&1 | Out-String
  $code = $LASTEXITCODE
  if ($code -ne 0) { throw "pg_dump failed (exit $code): $(Redact $out)" }

  # A dump that cannot even be listed is not a backup.
  $check = docker run --rm `
    -e STEFAB_DUMP_NAME `
    -v "${BackupDir}:/backups" `
    --entrypoint sh $PostgresImage -c 'pg_restore --list "/backups/$STEFAB_DUMP_NAME" > /dev/null' 2>&1 | Out-String
  $checkCode = $LASTEXITCODE
  if ($checkCode -ne 0) { throw "The new dump is not readable by pg_restore (exit $checkCode): $(Redact $check)" }
} finally {
  Remove-Item Env:STEFAB_DUMP_URL -ErrorAction SilentlyContinue
  Remove-Item Env:STEFAB_DUMP_NAME -ErrorAction SilentlyContinue
}

# --- 4. Verify, checksum, retain --------------------------------------------
if (!(Test-Path $file)) { throw "Backup file was not created: $file" }
$size = (Get-Item $file).Length
if ($size -le 0) { throw "Backup file is empty: $file" }

$sha = (Get-FileHash -Path $file -Algorithm SHA256).Hash
"$sha  $name" | Set-Content "$file.sha256"
Write-Host "Backup: $file ($size bytes) sha256=$sha"

$cutoff = (Get-Date).AddDays(-$RetentionDays)
Get-ChildItem $BackupDir -Filter 'stefab_local_*.dump' |
  Where-Object { $_.LastWriteTime -lt $cutoff } |
  ForEach-Object {
    Remove-Item $_.FullName -Force
    Remove-Item "$($_.FullName).sha256" -Force -ErrorAction SilentlyContinue
    Write-Host "Pruned: $($_.Name)"
  }
Write-Host "Retention: $RetentionDays days, folder: $BackupDir"
