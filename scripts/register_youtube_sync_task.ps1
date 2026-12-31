param(
    [string]$TaskName = "AI Director YouTube Read-only Sync",
    [string]$StartTime = "09:00"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$PythonCommand = Get-Command python -ErrorAction Stop
$PythonPath = $PythonCommand.Source
$Runner = Join-Path $PSScriptRoot "run_youtube_sync.ps1"

$ActionArguments = '-NoProfile -ExecutionPolicy Bypass -File "' + $Runner + '" -PythonPath "' + $PythonPath + '"'
$Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $ActionArguments -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -Daily -At $StartTime
$Principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1)

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Description "Daily read-only YouTube analytics and public comment sync for AI Director." -Force | Out-Null
Write-Host "Scheduled '$TaskName' daily at $StartTime for the current interactive user."
Write-Host "Log: $RepoRoot\logs\youtube-sync.log"
Write-Host "Remove with: Unregister-ScheduledTask -TaskName '$TaskName' -Confirm:$false"
