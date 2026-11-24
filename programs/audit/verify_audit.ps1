param([Parameter(Mandatory=$true)][string]$Out)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
& py -3.12 .\audit.py verify --out $Out
if ($LASTEXITCODE -ne 0) { throw "検算不合格: exit code=$LASTEXITCODE" }
