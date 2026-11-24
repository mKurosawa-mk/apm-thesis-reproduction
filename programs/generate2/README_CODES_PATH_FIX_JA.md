# generate2 保存先修正（main_algs/codes）

## 変更内容

`main_algs/generate2/run.ps1` と `run_apm_seed_to_dabc.py` のデフォルトを、
`main_algs/audit/codes` から `main_algs/codes` へ修正しました。
`-CoefficientsDir` / `--coefficients-dir` による明示指定は引き続き優先されます。
C監査PASSした最初の符号1個だけを保存し、失敗seed・部分結果は正式出力しません。
既存のログ・結果・チェックポイントは変更しません。

## 差分の適用（PowerShell）

**実行中のgenerate2を終了してから適用**してください。

```powershell
$project = Join-Path $HOME 'Research\main_algs\generate2'
$patch = Join-Path $HOME 'Downloads\APM_GENERATE2_CODES_PATH_FIX'
Copy-Item (Join-Path $project 'run.ps1') (Join-Path $project 'run.ps1.bak') -Force
Copy-Item (Join-Path $project 'run_apm_seed_to_dabc.py') (Join-Path $project 'run_apm_seed_to_dabc.py.bak') -Force
Get-ChildItem $patch -File | Where-Object Name -ne 'README_CODES_PATH_FIX_JA.md' | Copy-Item -Destination $project -Force
Set-Location $project
py -3.12 .\test_one_code_driver.py
.\run.ps1 -P 132 -D 12 -Workers 8
```

## 既にaudit/codesへ保存した成功ファイル

以前の出力を勝手に削除・移動しません。例えば次のように、**必要な1ファイルだけ**
衝突がなければコピーできます。

```powershell
$root = Join-Path $HOME 'Research\main_algs'
$src = Join-Path $root 'audit\codes\P136_D14_P136_SEED_0003_30b8436ae3ac.json'
$dstFolder = Join-Path $root 'codes'
New-Item -ItemType Directory -Path $dstFolder -Force | Out-Null
$dst = Join-Path $dstFolder (Split-Path $src -Leaf)
if ((Test-Path -LiteralPath $src -PathType Leaf) -and -not (Test-Path -LiteralPath $dst)) {
    Copy-Item -LiteralPath $src -Destination $dst
    Write-Host "COPIED: $dst"
} elseif (Test-Path -LiteralPath $dst) {
    Write-Host "ALREADY EXISTS: $dst (not overwritten)"
} else {
    Write-Host "SOURCE NOT FOUND: $src"
}
```

既存のチェックポイントから再実行して再エクスポートする場合は、二重実行を避け、
同じP・D・乱数設定・Outを使用してください。
