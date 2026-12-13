# Creates a Windows scheduled task "FasalSetu Daily Fetch" that runs
# scripts/daily_fetch.ps1 every day at 19:30. If the laptop is off at that
# time, it runs as soon as the laptop is next on (and online).
# Run once:  powershell -ExecutionPolicy Bypass -File scripts\install_daily_task.ps1
$script = Join-Path $PSScriptRoot 'daily_fetch.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`""
$trigger = New-ScheduledTaskTrigger -Daily -At 7:30pm
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 2)
Register-ScheduledTask -TaskName 'FasalSetu Daily Fetch' -Action $action -Trigger $trigger -Settings $settings -Description 'Fetch mandi prices from data.gov.in into FasalSetu DB' -Force | Out-Null
Write-Host "Scheduled task 'FasalSetu Daily Fetch' created (daily 19:30, catches up if missed)."
