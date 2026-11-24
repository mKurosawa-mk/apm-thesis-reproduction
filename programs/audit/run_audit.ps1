param(
  [Parameter(Mandatory=$true)][string]$Seed,
  [Parameter(Mandatory=$true)][string]$Out,
  [ValidateSet(6,8,10,12,14)][int]$Target = 14,
  [switch]$Exact,
  [double]$Budget = 300,
  [ValidateRange(1,64)][int]$Workers = 8,
  [int]$ChunkRoots = 0,
  [string]$Witnesses = '',
  [string]$Compiler = 'g++'
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$arguments = @('-3.12', '.\audit.py', 'all', '--seed', $Seed, '--out', $Out,
               '--target', "$Target", '--budget', "$Budget", '--workers', "$Workers", '--compiler', $Compiler)
if ($Exact) { $arguments += '--exact' }
if ($ChunkRoots -gt 0) { $arguments += @('--chunk-roots', "$ChunkRoots") }
if ($Witnesses -ne '') { $arguments += @('--witnesses', $Witnesses) }
& py @arguments
if ($LASTEXITCODE -ne 0) {
  throw "監査はPASSではありません。exit code=$LASTEXITCODE。REPORT_JA.mdを確認してください。"
}
