param(
    [Parameter(Mandatory=$true)][int]$P,
    [Parameter(Mandatory=$true)][ValidateSet(10,12,14)][int]$D,
    [Parameter(Mandatory=$true)][string]$PythonExe,
    [Parameter(Mandatory=$true)][string]$ProjectDir,
    [Parameter(Mandatory=$true)][string]$OutRoot,
    [int]$MaxSeeds=20,
    [int]$Workers=12,
    [int]$RngSeed=20261107
)
$ErrorActionPreference='Stop'
New-Item -Path $OutRoot -ItemType Directory -Force | Out-Null
Set-Location $ProjectDir
& $PythonExe -u (Join-Path $ProjectDir 'run_apm_seed_to_dabc.py') `
  --P $P --d $D --out $OutRoot --rng-seed $RngSeed --strategy balanced `
  --max-seeds $MaxSeeds --generation-budget 30000 --draws-per-slope 32 `
  --workers $Workers --root-batch 12 --node-limit 3000000 `
  --seconds-limit 120 --max-rounds 0 `
  2>&1 | Tee-Object -FilePath (Join-Path $OutRoot 'APM_TASK.log') -Append
exit $LASTEXITCODE
