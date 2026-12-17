param(
  [string]$TaskName = 'Stefab Planning Autostart',
  [int]$DelayMinutes = 2,
  [switch]$Uninstall
)
# Registers a per-user Task Scheduler job that brings the stack back after a
# Windows sign-in.
#
# Why a logon task and not a Windows service: Docker Desktop's engine only runs
# inside a signed-in session, so nothing can start containers before that. This
# task does the most that is possible without an automatic sign-in or a Linux
# host (see section 7 of DEPLOYMENT.md).
#
# The task runs start-demo.ps1, which also recreates the quick tunnel and writes
# the new PUBLIC_URL. With a quick tunnel the hostname changes on every restart;
# with the named tunnel (scripts/tunnel-up.ps1) the hostname is stable, and this
# task should then call that script instead.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$entry = Join-Path $root 'scripts\autostart-run.ps1'
$logDir = Join-Path $root 'logs'
$log = Join-Path $logDir 'autostart.log'

if ($Uninstall) {
  $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  if (-not $existing) { Write-Host "Task '$TaskName' is not registered; nothing to remove."; exit 0 }
  Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
  Write-Host "Removed scheduled task '$TaskName'."
  exit 0
}

if (-not (Test-Path $entry)) { throw "Missing $entry" }
if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }

# Absolute paths and a runner file: Task Scheduler does not resolve
# 'powershell.exe' from PATH, and nested -Command quoting fails silently.
$ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
if (-not (Test-Path $ps)) { throw "PowerShell not found at $ps" }
$runner = Join-Path $PSScriptRoot 'autostart-run.ps1'
if (-not (Test-Path $runner)) { throw "Missing $runner" }
$action = New-ScheduledTaskAction -Execute $ps `
  -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$runner`"" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User ($env:USERNAME)
$trigger.Delay = "PT${DelayMinutes}M"
$settings = New-ScheduledTaskSettingsSet `
  -StartWhenAvailable `
  -AllowStartIfOnBatteries `
  -DontStopIfGoingOnBatteries `
  -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" `
  -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
  -Settings $settings -Principal $principal -Force | Out-Null

$task = Get-ScheduledTask -TaskName $TaskName
Write-Host "Registered '$($task.TaskName)' (state=$($task.State))."
Write-Host "  trigger : at sign-in of $env:USERNAME, +${DelayMinutes} min"
Write-Host "  action  : $ps -File $entry"
Write-Host "  log     : $log"
Write-Host ""
Write-Host "Caveats: Docker Desktop must be set to 'Start Docker Desktop when you sign in',"
Write-Host "and nothing runs until someone signs in to Windows (DEPLOYMENT.md section 7)."
