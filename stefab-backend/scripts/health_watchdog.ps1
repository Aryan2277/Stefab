param(
  [string]$HealthUrl = 'http://127.0.0.1:8080/api/health',
  [int]$IntervalSeconds = 300,
  [string]$LogFile = "$env:USERPROFILE\stefab-backups\health.log",
  [switch]$Once
)
$ErrorActionPreference = 'Continue'
$dir = Split-Path -Parent $LogFile
if ($dir -and !(Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }

while ($true) {
  $ts = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
  try {
    $r = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 15
    $ok = ($r.status -eq 'healthy') -and $r.database_connected
    if ($ok) {
      "$ts OK status=$($r.status) db=$($r.database_connected) redis=$($r.redis_connected)" |
        Out-File -FilePath $LogFile -Append -Encoding UTF8
    } else {
      "$ts FAIL status=$($r.status) db=$($r.database_connected) redis=$($r.redis_connected)" |
        Out-File -FilePath $LogFile -Append -Encoding UTF8
    }
  } catch {
    "$ts FAIL unreachable: $($_.Exception.Message)" | Out-File -FilePath $LogFile -Append -Encoding UTF8
  }
  if ($Once) { break }
  Start-Sleep -Seconds $IntervalSeconds
}
