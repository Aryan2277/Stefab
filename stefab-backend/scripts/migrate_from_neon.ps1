param(
  [Parameter(Mandatory=$true)][string]$SourceDatabaseUrl,
  [Parameter(Mandatory=$true)][string]$TargetDatabaseUrl
)
$ErrorActionPreference = 'Stop'
$pgDump = (Get-Command pg_dump -ErrorAction SilentlyContinue)
$psql = (Get-Command psql -ErrorAction SilentlyContinue)
if (!$pgDump -or !$psql) {
  Write-Error "pg_dump and psql are required. Install PostgreSQL client tools and re-run."
  exit 1
}
$tmp = Join-Path $env:TEMP ("stefab_migrate_" + [guid]::NewGuid().ToString() + ".sql")
Write-Host "Exporting source database..."
& pg_dump "$SourceDatabaseUrl" --no-owner --no-privileges -f "$tmp"
Write-Host "Restoring into target database..."
& psql "$SourceDatabaseUrl" -c "SELECT 1" > $null 2>&1
& psql "$TargetDatabaseUrl" -f "$tmp"
Remove-Item $tmp -ErrorAction SilentlyContinue
Write-Host "Copy complete. Run Alembic migrations on the target if needed: alembic upgrade head"
