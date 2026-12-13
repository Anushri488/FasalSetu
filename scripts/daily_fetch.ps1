# Fetches today's mandi prices (plus the last 3 days, to fill any days the
# laptop was off) into the database configured in backend/.env.
# Must run on a machine in India: data.gov.in blocks foreign IPs.
# Registered in Windows Task Scheduler by scripts/install_daily_task.ps1.
$ErrorActionPreference = 'Stop'
$backend = Join-Path $PSScriptRoot '..\backend'
$log = Join-Path $backend 'daily_fetch.log'
Set-Location $backend
"==== $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ====" | Out-File -Append -Encoding utf8 $log
& .\.venv\Scripts\python.exe manage.py run_daily --catch-up-days 3 --skip-geocode --skip-forecast *>> $log
"exit code: $LASTEXITCODE" | Out-File -Append -Encoding utf8 $log
