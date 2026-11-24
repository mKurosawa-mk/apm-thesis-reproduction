<#
    APM seed generation -> DABC coefficient improvement (J=3, L=12)

    Windows PowerShell 5.1 / PowerShell 7

    Quick start:
      .\run.ps1 -P 132 -D 12 -Workers 8
      .\run.ps1 -P 136 -D 14 -Workers 8 -MaxSeeds 100

    MaxSeeds=0 keeps trying independent seeds until the FIRST C-certified code is found.
    The run writes only one successful coefficient JSON into ../codes (a sibling of generate2).
    generated/ and runs/ contain internal checkpoints (not final code outputs).

    Edit the TWO default values in param() below to use .\run.ps1 alone.
    d is the requested lower bound, not an independently measured exact distance.
#>
param(
    # ====== EDIT HERE: requested P and distance lower bound d ======
    [int]$P = 132,
    [ValidateSet(10,12,14,16,18,20)][int]$D = 14,
    # ================================================================

    [ValidateSet('okada','legacy')][string]$StageA = 'okada',
    # 0 = no seed-count limit: stop only when one C-audited code is constructed
    [ValidateRange(0,2147483647)][int]$MaxSeeds = 20,
    [ValidateRange(1,256)][int]$Workers = 8,
    [int]$RngSeed = 20261107,
    [ValidateSet('balanced','diverse','half','quarter','uniform')]
    [string]$Strategy = 'balanced',
    [ValidateRange(1,1000000)][int]$GenerationBudget = 30000,
    [ValidateRange(1,1000000)][int]$DrawsPerSlope = 32,
    [ValidateRange(0,1000000)][int]$RootBatch = 12,
    [ValidateRange(0,2147483647)][int]$NodeLimit = 100000000,
    [ValidateRange(0,2147483647)][int]$SecondsLimit = 240,
    [ValidateRange(0,2147483647)][int]$MaxRounds = 0,
    [ValidateRange(0,2147483647)][int]$MaxComposedWords = 0, # 0=auto (W12 unlimited; W>=14 max 200000)
    [ValidateRange(0,2147483647)][int]$MaxRCombinations = 20000000, # 0=unbounded (not recommended)
    [string]$Out = '',
    [string]$CoefficientsDir = ''
)

$ErrorActionPreference = 'Stop'

if ($P -lt 12 -or $P -gt 384 -or (($P % 4) -ne 0)) {
    throw 'Supported P: 12,16,...,384 (divisible by four). Example: -P 384.'
}

if ($StageA -eq 'okada' -and (3 * ($P / 2)) -gt 576) {
    throw 'Okada Stage A supports P <= 384 (base rows <=576). Use -StageA legacy for larger P.'
}
$program = Join-Path $PSScriptRoot 'run_apm_seed_to_dabc.py'
if (-not (Test-Path -LiteralPath $program -PathType Leaf)) {
    throw "Missing Python entrypoint: $program. Place run.ps1 in the program folder."
}

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw 'Windows Python launcher (py) not found. Install Python 3.12 and ensure py is available.'
}

# Check the same interpreter version required by the existing project.
& py -3.12 -c 'import sys; assert sys.version_info[:2] == (3,12)'
if ($LASTEXITCODE -ne 0) {
    throw 'Python 3.12 is not available via py -3.12.'
}

if ($StageA -eq 'okada' -and -not (Get-Command g++ -ErrorAction SilentlyContinue)) {
    if (Test-Path 'C:\msys64\ucrt64\bin\g++.exe') {
        $env:Path = 'C:\msys64\ucrt64\bin;' + $env:Path
    } else {
        throw 'StageA=okada requires g++ (C++20). Install MSYS2 UCRT64 or pass -StageA legacy.'
    }
}

if ([string]::IsNullOrWhiteSpace($Out)) {
    $baseFolder = if ($StageA -eq 'okada') { 'APM_GENERAL_RUNS_OKADA' } else { 'APM_GENERAL_RUNS' }
    $Out = Join-Path $HOME "Downloads\$baseFolder\P${P}_D${D}"
}

# Default: main_algs/codes (the sibling of generate2), regardless of audit/.
# This only exports the first C-certified coefficient JSON; no audit is started.
# -CoefficientsDir explicitly overrides this default.
if ([string]::IsNullOrWhiteSpace($CoefficientsDir)) {
    $CoefficientsDir = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\codes'))
}

$arguments = @(
    '-3.12', '-u', $program,
    '--P', "$P",
    '--d', "$D",
    '--a-engine', $StageA,
    '--out', $Out,
    '--rng-seed', "$RngSeed",
    '--strategy', $Strategy,
    '--max-seeds', "$MaxSeeds",
    '--generation-budget', "$GenerationBudget",
    '--draws-per-slope', "$DrawsPerSlope",
    '--workers', "$Workers",
    '--root-batch', "$RootBatch",
    '--node-limit', "$NodeLimit",
    '--seconds-limit', "$SecondsLimit",
    '--max-rounds', "$MaxRounds"
)
if ($MaxComposedWords -gt 0) { $arguments += @('--max-composed-words', "$MaxComposedWords") }
$arguments += @('--max-r-combinations', "$MaxRCombinations")
$arguments += @('--coefficients-dir', $CoefficientsDir)

Write-Host "INPUT  J=3 L=12 P=$P target d>=$D  STAGE_A=$StageA"
Write-Host "OUTPUT $Out"
Write-Host "COEFFICIENTS OUTPUT (on C-certified success only): $CoefficientsDir"
$seedLimitLabel = if ($MaxSeeds -eq 0) { 'unlimited; stop after FIRST C-certified code' } else { "$MaxSeeds; stop after FIRST C-certified code" }
Write-Host "SEEDS  max=$seedLimitLabel workers=$Workers strategy=$Strategy"
Write-Host 'CHECKPOINT: rerun with identical P, D, RngSeed, Strategy, DrawsPerSlope and output folder to resume.'

$exitCode = 1
Push-Location -LiteralPath $PSScriptRoot
try {
    & py @arguments
    $exitCode = $LASTEXITCODE
}
finally {
    Pop-Location
}

if ($exitCode -ne 0) {
    Write-Warning "Run finished without a confirmed construction (exit code $exitCode). See output status/logs."
}
exit $exitCode
