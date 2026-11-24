<#
.SYNOPSIS
  Independent fixed-matrix distance audit using a filename from ../codes/.
.EXAMPLE
  .\run.ps1 -Seed "P140_001_SEED_0001.json" -D 14 -Workers 8
.NOTES
  Default runs exact-distance attempt at weight D. Use -LowerBoundOnly to
  check d>=D without searching for weight-D upper-bound witnesses.
  Results are NEW immutable directories under results/<seed stem>/<timestamp>/.
  Historical audit2 results are retained under results/_legacy_runs/.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true, Position=0)]
    [ValidateNotNullOrEmpty()][string]$Seed,
    [ValidateSet(6,8,10,12,14,16)][int]$D = 14,
    [ValidateRange(1,64)][int]$Workers = 8,
    [switch]$LowerBoundOnly,
    [switch]$Exact,
    [double]$Budget = 600,
    [int]$ChunkRoots = 0,
    [string]$Compiler = '',
    [string]$Out = ''
)
$ErrorActionPreference = 'Stop'
$codeDir = Join-Path (Split-Path -Parent $PSScriptRoot) 'codes'
$candidates = @($Seed)
if (-not [System.IO.Path]::IsPathRooted($Seed)) {
    $candidates += (Join-Path $PSScriptRoot $Seed)
    $candidates += (Join-Path $codeDir $Seed)
}
$seedPath = $null
foreach ($candidate in $candidates) {
    if (Test-Path -LiteralPath $candidate -PathType Leaf) {
        $seedPath = (Resolve-Path -LiteralPath $candidate).ProviderPath
        break
    }
}
if (-not $seedPath) { throw "Input not found: $Seed (put JSON in $codeDir)" }
if ([System.IO.Path]::GetExtension($seedPath).ToLowerInvariant() -ne '.json') {
    throw 'Seed must be a .json file'
}
if ($LowerBoundOnly -and $Exact) { throw '-LowerBoundOnly and -Exact are mutually exclusive' }
$cliArgs = @('.\scripts\run_cli.py', '--seed', $seedPath, '--target', "$D", '--workers', "$Workers", '--L', '12', '--budget', "$Budget")
if (-not $LowerBoundOnly) { $cliArgs += '--exact' }
if ($ChunkRoots -gt 0) { $cliArgs += @('--chunk-roots', "$ChunkRoots") }
if ($Compiler -ne '') { $cliArgs += @('--compiler', $Compiler) }
if ($Out -ne '') { $cliArgs += @('--out', $Out) }
$gccDir = 'C:\msys64\ucrt64\bin'
if (Test-Path -LiteralPath (Join-Path $gccDir 'g++.exe') -PathType Leaf) {
    $env:Path = $gccDir + ';' + $env:Path
}
Write-Host "AUDIT2 INPUT=$seedPath D=$D WORKERS=$Workers EXACT=$(-not $LowerBoundOnly)"
Push-Location -LiteralPath $PSScriptRoot
try {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3.12 @cliArgs
    } elseif (Get-Command python -ErrorAction SilentlyContinue) {
        & python @cliArgs
    } else { throw 'Python 3.12 is required' }
    $code = $LASTEXITCODE
} finally { Pop-Location }
if ($code -ne 0) { Write-Warning "audit2 exited with code $code; inspect results/" }
exit $code
