param(
    [string]$PythonPath = "python"
)

$ErrorActionPreference = "Continue"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$LogDirectory = Join-Path $RepoRoot "logs"
New-Item -ItemType Directory -Force -Path $LogDirectory | Out-Null
$LogFile = Join-Path $LogDirectory "youtube-sync.log"

"[$(Get-Date -Format o)] Starting read-only YouTube sync" | Out-File -FilePath $LogFile -Append -Encoding utf8
& $PythonPath -m modules.production_manager.youtube_cli *>> $LogFile
$ExitCode = $LASTEXITCODE
"[$(Get-Date -Format o)] Sync exit code: $ExitCode" | Out-File -FilePath $LogFile -Append -Encoding utf8
exit $ExitCode
