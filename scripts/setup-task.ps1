# One-shot helper: register the daily run as a Windows Scheduled Task.
# Run this from an ELEVATED PowerShell window once.
$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path "$PSScriptRoot\..").Path
$dailyScript = Join-Path $repoRoot "scripts\daily.ps1"

if (-not (Test-Path $dailyScript)) {
    throw "daily.ps1 not found at $dailyScript"
}

$taskName = "AEC-AI-Tracker-Daily"

# Remove any prior registration so re-running this script is safe
$existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existing) {
    Write-Host "Removing existing task '$taskName' to re-register..."
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
}

$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$dailyScript`"" `
    -WorkingDirectory $repoRoot

# 07:00 KST every day
$trigger = New-ScheduledTaskTrigger -Daily -At 7am

$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -DontStopOnIdleEnd `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
    -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName $taskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description "Daily AEC+AI GitHub trending tracker (runs tracker daily, then publishes to gh-pages)." `
    -RunLevel Limited | Out-Null

Write-Host ""
Write-Host "Registered scheduled task: $taskName"
Write-Host "  Trigger: Daily at 07:00"
Write-Host "  Script:  $dailyScript"
Write-Host ""
Write-Host "To run it now (as a smoke test):"
Write-Host "  Start-ScheduledTask -TaskName '$taskName'"
Write-Host ""
Write-Host "To remove later:"
Write-Host "  Unregister-ScheduledTask -TaskName '$taskName' -Confirm:`$false"
