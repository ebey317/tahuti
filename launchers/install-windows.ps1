# Write the Tahuti Task Scheduler XML for logon inside WSL.
# This only writes a file. It does NOT register or start the scheduled task.
param([string]$Out = $env:TAHUTI_LAUNCHER_OUT)

$ErrorActionPreference = "Stop"
if (-not $Out) { $Out = "$env:USERPROFILE\tahuti\launchers" }
$repo = Split-Path -Parent $PSScriptRoot
$env:PYTHONPATH = "$repo;$env:PYTHONPATH"
New-Item -ItemType Directory -Force -Path $Out | Out-Null
python -m tahuti.launchers --os windows --out $Out
Write-Host "Wrote $Out\tahuti-voice.xml. Not registered — registering the task is your call."
