param(
    [Parameter(Mandatory=$true)][int]$P,
    [Parameter(Mandatory=$true)][ValidateSet(10,12,14)][int]$D,
    [string]$OutRoot='',
    [string]$TaskName='',
    [int]$MaxSeeds=20,
    [int]$Workers=12,
    [int]$RngSeed=20261107
)
$ErrorActionPreference='Stop'
if ($P -lt 12 -or ($P % 4) -ne 0) { throw 'P must be a multiple of 4 and at least 12.' }
if (-not $OutRoot) { $OutRoot=Join-Path $HOME "Downloads\APM_GENERAL_RUNS\P${P}_D${D}" }
if (-not $TaskName) { $TaskName="APM_P${P}_D${D}" }
$existing=Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing -and $existing.State -eq 'Running') { throw "Task already running: $TaskName" }
$project=(Resolve-Path $PSScriptRoot).Path
$python=(& py -3.12 -c 'import sys;print(sys.executable)').Trim()
if (-not (Test-Path -LiteralPath $python)) { throw "Python 3.12 not found: $python" }
$driver=Join-Path $project 'run_apm_task.ps1'
$arg='-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{0}" -P {1} -D {2} -PythonExe "{3}" -ProjectDir "{4}" -OutRoot "{5}" -MaxSeeds {6} -Workers {7} -RngSeed {8}' -f $driver,$P,$D,$python,$project,$OutRoot,$MaxSeeds,$Workers,$RngSeed
$action=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg -WorkingDirectory $project
$settings=New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$principal=New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
Register-ScheduledTask -TaskName $TaskName -Action $action -Settings $settings -Principal $principal -Force | Out-Null
Start-ScheduledTask -TaskName $TaskName
Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName,State
Write-Host "TASK_LOG=$OutRoot\APM_TASK.log"
